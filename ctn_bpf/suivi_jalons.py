"""
ctn_bpf/suivi_jalons.py — jalons des opérations : génération, replanification, suivi, statut.

Deux étages :
  1. Fonctions PURES (dates et nombres, sans base de données) : faciles à tester, utilisables partout.
       planifier(...)          → liste de jalons (date, taux planifié cumulé)
       verifier_jalons_manuels → contrôle d'un plan saisi à la main
       taux_prevu(...)         → taux prévu à une date (interpolé entre deux jalons)
       evaluer(...)            → statut, écart et SPI d'une opération à une date
       verifier_realise(...)   → contrôle d'une saisie de réalisé
       avancement_pondere(...) → avancement d'une tâche à partir de ses opérations
  2. Fonctions BASE DE DONNÉES (JalonOperation) : creer_jalons, replanifier, suspendre, statut_operation.

Tous les cas couverts sont listés dans CAS_COUVERTS, en bas du fichier, et testés dans tests_jalons.py.
"""
import calendar
import datetime
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('100.00')
ZERO = Decimal('0.00')

FREQUENCES = {
    'unique': None,                     # un seul jalon, à l'échéance
    'quotidienne': ('jours', 1),
    'hebdomadaire': ('jours', 7),
    'quinzaine': ('jours', 14),
    'mensuelle': ('mois', 1),
    'bimestrielle': ('mois', 2),
    'trimestrielle': ('mois', 3),
    'semestrielle': ('mois', 6),
    'annuelle': ('mois', 12),
}
FORMES = ('lineaire', 'lent_au_debut', 'rapide_au_debut', 'en_s')
MAX_JALONS = 400


class JalonsInvalides(ValueError):
    """Plan de jalons impossible ; le message est prêt à être montré à l'utilisateur."""


def _q(x):
    return Decimal(x).quantize(Decimal('0.01'), ROUND_HALF_UP)


def _date(x):
    if x is None or x == '':
        return None
    if isinstance(x, datetime.datetime):
        return x.date()
    if isinstance(x, datetime.date):
        return x
    try:
        return datetime.datetime.strptime(str(x).strip(), '%Y-%m-%d').date()
    except ValueError:
        raise JalonsInvalides(f"Date illisible : « {x} ». Format attendu : AAAA-MM-JJ.")


# ---------------------------------------------------------------- 1. dates des jalons

def _ajouter_mois(d, n, jour_ancre, fin_de_mois):
    mois = d.month - 1 + n
    annee, mois = d.year + mois // 12, mois % 12 + 1
    dernier = calendar.monthrange(annee, mois)[1]
    jour = dernier if fin_de_mois else min(jour_ancre, dernier)      # 31 janvier + 1 mois → 28 (ou 29) février
    return datetime.date(annee, mois, jour)


def _jour_ouvre(d, plancher):
    """Samedi ou dimanche → vendredi précédent, sans passer avant le jalon précédent."""
    while d.weekday() >= 5 and d > plancher:
        d -= datetime.timedelta(days=1)
    return d


def _lire_frequence(frequence, pas_jours):
    """Accepte un nom (« mensuelle »), un nombre de jours (ancien champ « frequence » : « 7 »), ou pas_jours."""
    if pas_jours:
        p = int(pas_jours)
        if p <= 0:
            raise JalonsInvalides("Le nombre de jours entre deux jalons doit être positif.")
        return ('jours', p)
    f = (str(frequence).strip().lower() if frequence is not None else '') or 'unique'
    if f.isdigit():
        if int(f) <= 0:
            raise JalonsInvalides("Le nombre de jours entre deux jalons doit être positif.")
        return ('jours', int(f))
    if f not in FREQUENCES:
        raise JalonsInvalides(f"Fréquence inconnue : « {frequence} ». Choix possibles : {', '.join(FREQUENCES)}, ou un nombre de jours.")
    return FREQUENCES[f]


def dates_jalons(debut, echeance, frequence='hebdomadaire', pas_jours=None, fin_de_mois=False,
                 jours_ouvres=False, fusion_reliquat=Decimal('0.3')):
    """Dates des jalons, de debut (exclu) à echeance (incluse, toujours le dernier jalon)."""
    regle = _lire_frequence(frequence, pas_jours)
    if regle is None or debut >= echeance:
        return [echeance]
    unite, n = regle
    dates, i = [], 1
    while True:
        d = debut + datetime.timedelta(days=n * i) if unite == 'jours' else _ajouter_mois(debut, n * i, debut.day, fin_de_mois)
        if d >= echeance:
            break
        dates.append(d)
        i += 1
        if len(dates) > MAX_JALONS:
            raise JalonsInvalides(f"Plus de {MAX_JALONS} jalons : choisissez une fréquence moins serrée pour une opération aussi longue.")
    # dernier intervalle trop court (ex. 2 jours sur une semaine) : on le fusionne avec le précédent
    if dates and fusion_reliquat:
        precedent = dates[-2] if len(dates) > 1 else debut
        periode = (dates[-1] - precedent).days or 1
        if Decimal((echeance - dates[-1]).days) / periode < Decimal(fusion_reliquat):
            dates.pop()
    if jours_ouvres:
        ajustees, plancher = [], debut
        for d in dates:
            d = _jour_ouvre(d, plancher + datetime.timedelta(days=1))
            if d > plancher:
                ajustees.append(d)
                plancher = d
        dates = ajustees
    return dates + [echeance]                        # l'échéance n'est jamais déplacée


# ---------------------------------------------------------------- 2. taux planifiés

def _courbe(f, forme):
    if forme == 'lineaire':
        return f
    if forme == 'lent_au_debut':
        return f * f
    if forme == 'rapide_au_debut':
        return 1 - (1 - f) * (1 - f)
    if forme == 'en_s':
        return f * f * (3 - 2 * f)
    raise JalonsInvalides(f"Forme de courbe inconnue : « {forme} ». Choix possibles : {', '.join(FORMES)}.")


def taux_pour_dates(debut, dates, forme='lineaire', taux_depart=ZERO):
    """Taux cumulés (2 décimales), toujours croissants, le dernier exactement à 100."""
    if not dates:
        return []
    total = (dates[-1] - debut).days
    depart = Decimal(taux_depart)
    taux, precedent = [], depart
    for d in dates:
        f = Decimal(1) if total <= 0 else Decimal((d - debut).days) / total
        t = max(_q(depart + (CENT - depart) * _courbe(f, forme)), precedent)     # jamais de recul après arrondi
        taux.append(t)
        precedent = t
    taux[-1] = CENT
    return taux


def planifier(debut, echeance, frequence='hebdomadaire', pas_jours=None, forme='lineaire',
              fin_de_mois=False, jours_ouvres=False, fusion_reliquat=Decimal('0.3')):
    """Plan complet : [(date, taux), …]. Lève JalonsInvalides avec un message clair si c'est impossible."""
    debut, echeance = _date(debut), _date(echeance)
    if echeance is None:
        raise JalonsInvalides("L'échéance est obligatoire pour planifier des jalons.")
    if debut is None:
        return [(echeance, CENT)]                    # sans date de début : un seul jalon, à l'échéance
    if debut > echeance:
        raise JalonsInvalides(f"La date de début ({debut:%d/%m/%Y}) est après l'échéance ({echeance:%d/%m/%Y}).")
    dates = dates_jalons(debut, echeance, frequence, pas_jours, fin_de_mois, jours_ouvres, fusion_reliquat)
    return list(zip(dates, taux_pour_dates(debut, dates, forme)))


def verifier_jalons_manuels(debut, echeance, jalons):
    """Plan saisi à la main : [(date, taux), …]. Renvoie le plan nettoyé ou lève JalonsInvalides."""
    debut, echeance = _date(debut), _date(echeance)
    if not jalons:
        raise JalonsInvalides("Ajoutez au moins un jalon.")
    propres = []
    for d, t in jalons:
        d = _date(d)
        try:
            t = _q(t)
        except Exception:
            raise JalonsInvalides(f"Taux illisible : « {t} ».")
        if d is None:
            raise JalonsInvalides("Chaque jalon doit avoir une date.")
        if not (ZERO <= t <= CENT):
            raise JalonsInvalides(f"Le jalon du {d:%d/%m/%Y} a un taux de {t} % : il doit être entre 0 et 100.")
        if debut and d < debut:
            raise JalonsInvalides(f"Le jalon du {d:%d/%m/%Y} est avant le début de l'opération ({debut:%d/%m/%Y}).")
        if echeance and d > echeance:
            raise JalonsInvalides(f"Le jalon du {d:%d/%m/%Y} est après l'échéance ({echeance:%d/%m/%Y}).")
        propres.append((d, t))
    propres.sort()
    for (d1, t1), (d2, t2) in zip(propres, propres[1:]):
        if d1 == d2:
            raise JalonsInvalides(f"Deux jalons tombent le même jour ({d1:%d/%m/%Y}).")
        if t2 < t1:
            raise JalonsInvalides(f"Le taux recule entre le {d1:%d/%m/%Y} ({t1} %) et le {d2:%d/%m/%Y} ({t2} %) : un taux planifié cumulé ne peut que monter.")
    if echeance and propres[-1][0] != echeance:
        propres.append((echeance, CENT))             # l'échéance est toujours un jalon à 100 %
    elif propres[-1][1] != CENT:
        raise JalonsInvalides(f"Le dernier jalon ({propres[-1][0]:%d/%m/%Y}) doit être à 100 %.")
    return propres


# ---------------------------------------------------------------- 3. suivi

def taux_prevu(debut, jalons, jour, taux_depart=ZERO):
    """Taux prévu à une date : 0 avant le début, 100 après le dernier jalon, interpolé entre deux jalons."""
    jour, debut = _date(jour), _date(debut)
    jalons = sorted((_date(d), Decimal(t)) for d, t in jalons if d is not None and t is not None)
    if not jalons:
        return ZERO
    point_d, point_t = (debut or jalons[0][0]), Decimal(taux_depart)
    if jour <= point_d:
        return _q(point_t) if debut else _q(jalons[0][1] if jour >= jalons[0][0] else ZERO)
    for d, t in jalons:
        if jour <= d:
            duree = (d - point_d).days
            if duree <= 0:
                return _q(t)
            return _q(point_t + (t - point_t) * Decimal((jour - point_d).days) / duree)
        point_d, point_t = d, t
    return CENT


def evaluer(debut, echeance, jalons, jour, realise=None, date_realise=None, delai_saisie_jours=3,
            tolerance=Decimal('5'), seuil_retard=Decimal('15'), suspendue=False, annulee=False):
    """Situation d'une opération à une date.

    realise / date_realise : dernier réalisé VALIDÉ (None si aucun).
    Statuts possibles, du plus prioritaire au moins prioritaire :
      annulee · suspendue · termine · non_commencee · hors_delai · saisie_manquante
      · en_avance · dans_les_temps · a_surveiller · en_retard
    """
    debut, echeance, jour, date_realise = _date(debut), _date(echeance), _date(jour), _date(date_realise)
    prevu = taux_prevu(debut, jalons, jour)
    reel = _q(realise) if realise is not None else ZERO
    ecart = _q(reel - prevu)
    spi = (reel / prevu).quantize(Decimal('0.01')) if prevu > 0 else None
    res = {'prevu': prevu, 'realise': reel, 'ecart': ecart, 'spi': spi, 'statut': None, 'jalon_sans_saisie': None}

    # jalon passé (au-delà du délai de saisie) sans réalisé validé constaté à cette date ou après
    limite = jour - datetime.timedelta(days=delai_saisie_jours)
    passes = [_date(d) for d, _ in jalons if _date(d) <= limite]
    if passes and (date_realise is None or date_realise < max(passes)):
        res['jalon_sans_saisie'] = max(passes)

    if annulee:
        res['statut'] = 'annulee'
    elif suspendue:
        res['statut'] = 'suspendue'
    elif reel >= CENT:
        res['statut'] = 'termine'
    elif debut and jour < debut:
        res['statut'] = 'non_commencee'
    elif echeance and jour > echeance:
        res['statut'] = 'hors_delai'
    elif res['jalon_sans_saisie']:
        res['statut'] = 'saisie_manquante'
    elif ecart > tolerance:
        res['statut'] = 'en_avance'
    elif ecart >= -tolerance:
        res['statut'] = 'dans_les_temps'
    elif ecart >= -seuil_retard:
        res['statut'] = 'a_surveiller'
    else:
        res['statut'] = 'en_retard'
    return res


LIBELLES_STATUT = {
    'annulee': 'Annulée', 'suspendue': 'Suspendue', 'termine': 'Terminée', 'non_commencee': 'Pas encore commencée',
    'hors_delai': 'Échéance dépassée', 'saisie_manquante': 'Avancement non saisi', 'en_avance': 'En avance',
    'dans_les_temps': 'Dans les temps', 'a_surveiller': 'À surveiller', 'en_retard': 'En retard',
}


def verifier_realise(taux, date_constat, aujourd_hui, debut=None, realise_precedent=None, commentaire=''):
    """Contrôle d'une saisie de réalisé. Renvoie la liste des erreurs (vide si tout va bien)."""
    erreurs = []
    try:
        t = _q(taux)
    except Exception:
        return [f"Taux illisible : « {taux} »."]
    d, aujourd_hui, debut = _date(date_constat), _date(aujourd_hui), _date(debut)
    if not (ZERO <= t <= CENT):
        erreurs.append("Le taux réalisé doit être entre 0 et 100 %.")
    if d is None:
        erreurs.append("Indiquez la date du constat.")
    else:
        if d > aujourd_hui:
            erreurs.append("La date du constat ne peut pas être dans le futur.")
        if debut and d < debut:
            erreurs.append(f"La date du constat est avant le début de l'opération ({debut:%d/%m/%Y}).")
    if realise_precedent is not None and t < Decimal(realise_precedent) and not (commentaire or '').strip():
        erreurs.append(f"Le réalisé baisse ({_q(realise_precedent)} % → {t} %) : expliquez pourquoi dans le commentaire.")
    return erreurs


def avancement_pondere(lignes):
    """Avancement d'une tâche : lignes = [(taux, ponderation), …]. Les pondérations sont ramenées à 100."""
    lignes = [(Decimal(t or 0), Decimal(p or 0)) for t, p in lignes]
    total = sum(p for _, p in lignes)
    if not lignes:
        return ZERO
    if total <= 0:                                   # aucune pondération saisie : toutes égales
        return _q(sum(t for t, _ in lignes) / len(lignes))
    return _q(sum(t * p for t, p in lignes) / total)


# ---------------------------------------------------------------- 4. base de données

def _modele():
    from .models import JalonOperation
    return JalonOperation


def creer_jalons(operation, plan, institution=None, personnel=None, version=1, premier_ordre=1):
    """Enregistre un plan [(date, taux), …] pour une opération."""
    J = _modele()
    return J.objects.bulk_create([
        J(operation=operation, date_delais=d, taux_planifiee=t, institution=institution, personnel=personnel,
          ordre=premier_ordre + i, version_plan=version, actif=True)
        for i, (d, t) in enumerate(plan)
    ])


def replanifier(operation, debut, nouvelle_echeance, jour, frequence='hebdomadaire', pas_jours=None, forme='lineaire',
                institution=None, personnel=None, **options):
    """Nouvelle échéance (prolongée ou avancée) ou nouvelle fréquence.

    · Les jalons passés (date ≤ jour) et ceux qui ont déjà un réalisé sont CONSERVÉS tels quels.
    · Les jalons futurs sont désactivés (actif=False), jamais supprimés : le plan d'origine reste consultable.
    · Le nouveau plan repart du dernier jalon conservé et de son taux, jusqu'à la nouvelle échéance.
    """
    from django.db import transaction
    from django.db.models import Max, Q
    J = _modele()
    jour, debut, nouvelle_echeance = _date(jour), _date(debut), _date(nouvelle_echeance)
    with transaction.atomic():
        actifs = J.objects.select_for_update().filter(operation=operation, actif=True)
        # gardés : ceux qui ont un réalisé saisi, et les jalons passés qui ne sont pas l'ancienne fin à 100 %
        # (une opération en retard dont l'échéance est prolongée garde ses étapes passées, pas son ancienne fin)
        figes = list(actifs.filter(Q(taux_realise__isnull=False) | Q(date_delais__lte=jour, taux_planifiee__lt=CENT)).order_by('date_delais'))
        base_d = figes[-1].date_delais if figes else debut
        base_t = Decimal(figes[-1].taux_planifiee or 0) if figes else ZERO
        if base_d and nouvelle_echeance < base_d:
            raise JalonsInvalides(f"La nouvelle échéance ({nouvelle_echeance:%d/%m/%Y}) est avant le dernier jalon déjà passé ou saisi ({base_d:%d/%m/%Y}).")
        if nouvelle_echeance < jour:
            raise JalonsInvalides(f"La nouvelle échéance ({nouvelle_echeance:%d/%m/%Y}) est déjà passée : choisissez une date à venir.")
        if base_t >= CENT:
            raise JalonsInvalides("Un avancement de 100 % est déjà saisi : l'opération est terminée, il n'y a plus rien à replanifier.")
        actifs.exclude(pk__in=[j.pk for j in figes]).update(actif=False)
        version = (J.objects.filter(operation=operation).aggregate(v=Max('version_plan'))['v'] or 1) + 1
        # le nouveau plan part du dernier jalon gardé, ou d'aujourd'hui si celui-ci est déjà passé
        depart = max(base_d, jour) if base_d else None
        if depart is None or depart >= nouvelle_echeance:
            plan = [(nouvelle_echeance, CENT)]
        else:
            dates = dates_jalons(depart, nouvelle_echeance, frequence, pas_jours, **options)
            plan = list(zip(dates, taux_pour_dates(depart, dates, forme, taux_depart=base_t)))
        return creer_jalons(operation, plan, institution, personnel, version, premier_ordre=len(figes) + 1)


def suspendre(operation, debut, echeance, jour, jours_suspension, **kwargs):
    """Suspension de N jours : l'échéance est repoussée d'autant et les jalons futurs sont replanifiés."""
    echeance = _date(echeance) + datetime.timedelta(days=int(jours_suspension))
    return replanifier(operation, debut, echeance, jour, **kwargs)


def statut_operation(operation, debut, echeance, jour, **options):
    """evaluer(...) à partir des jalons actifs et du dernier réalisé validé en base."""
    J = _modele()
    jalons = list(J.objects.filter(operation=operation, actif=True).values_list('date_delais', 'taux_planifiee'))
    dernier = (J.objects.filter(operation=operation, statut_validation=J.VALIDE, taux_realise__isnull=False)
               .order_by('-date_constat', '-date_delais').values('taux_realise', 'date_constat').first())
    return evaluer(debut, echeance, jalons, jour,
                   realise=dernier['taux_realise'] if dernier else None,
                   date_realise=dernier['date_constat'] if dernier else None, **options)


CAS_COUVERTS = """
GÉNÉRATION
  1. Fréquences : unique, quotidienne, hebdomadaire, quinzaine, mensuelle, bimestrielle, trimestrielle, semestrielle, annuelle,
     un nombre de jours (« 10 »), ou l'ancien champ « frequence » en jours.
  2. Le dernier jalon tombe TOUJOURS sur l'échéance, à 100 %.
  3. Mensuel au même jour (31 janvier → 28 ou 29 février → 31 mars) ou en fin de mois.
  4. Dernier intervalle trop court (moins de 30 % d'une période) : fusionné avec le précédent.
  5. Opération plus courte que la fréquence, ou d'un seul jour : un jalon unique à 100 %.
  6. Sans date de début : un jalon unique à l'échéance.
  7. Sans échéance, début après l'échéance, date illisible, fréquence inconnue, pas ≤ 0 : refus avec un message clair.
  8. Trop de jalons (plus de 400) : refus.
  9. Jours ouvrés : un jalon tombant un samedi ou un dimanche passe au vendredi (l'échéance ne bouge pas).
 10. Courbes : linéaire, lente au début, rapide au début, en S. Les taux ne reculent jamais, même après arrondi.
 11. Plan saisi à la main : dates dans la période, pas de doublon, taux entre 0 et 100 et jamais en recul, 100 % à l'échéance.
SUIVI
 12. Prévu à une date : 0 avant le début, interpolé entre deux jalons, exact sur un jalon, 100 après l'échéance.
 13. Statuts : annulée, suspendue, terminée, pas encore commencée, échéance dépassée, avancement non saisi,
     en avance, dans les temps, à surveiller, en retard (tolérance et seuil réglables).
 14. Seul le réalisé VALIDÉ compte ; un jalon passé depuis plus de 3 jours sans saisie est signalé.
 15. SPI = réalisé ÷ prévu (vide quand le prévu vaut 0).
 16. Saisie du réalisé : entre 0 et 100, date du constat ni future ni avant le début, une baisse exige un commentaire.
REPLANIFICATION
 17. Échéance prolongée ou avancée, nouvelle fréquence : jalons passés ou déjà saisis conservés, jalons futurs désactivés
     (jamais supprimés), nouveau plan numéroté (version), repartant du dernier taux conservé.
 18. Opération EN RETARD prolongée : l'ancienne fin à 100 % est remplacée, le nouveau plan part d'aujourd'hui.
     Refus : nouvelle échéance avant un jalon déjà passé ou saisi, nouvelle échéance déjà passée, 100 % déjà saisi.
 19. Suspension de N jours : l'échéance et les jalons futurs sont décalés d'autant.
AGRÉGATION
 20. Avancement d'une tâche pondéré par ses opérations ; pondérations ramenées à 100 ; toutes égales si aucune n'est saisie.
"""
