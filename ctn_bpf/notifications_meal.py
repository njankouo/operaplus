# -*- coding: utf-8 -*-
# =====================================================================================================
#  ctn_bpf/notifications_meal.py — moteur des notifications des opérations (OperaPlus · MEAL)
#
#  • CATALOGUE            : tous les types de notification, rangés par famille, avec leur réglage par défaut.
#  • notifier(...)        : envoi instantané (soumission, validation, rejet, jalon déclaré…), appelé par les vues.
#  • executer_planifies() : contrôles datés (échéances, retards, relances, escalades, écarts, inactivité, fiches),
#                           lancés par la commande « python manage.py notifications_meal » (cron toutes les 15 min).
#  • envoyer_resumes()    : résumé quotidien et synthèse hebdomadaire.
#
#  Tant que les modèles ne sont pas migrés, tout ici renvoie « rien » sans jamais faire échouer une vue.
# =====================================================================================================
import datetime
import logging
import re
from decimal import Decimal

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Q, Max
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import escape, strip_tags

from . import models as M

logger = logging.getLogger(__name__)

RegleNotification = getattr(M, 'RegleNotification', None)
Notification = getattr(M, 'Notification', None)
PreferenceNotification = getattr(M, 'PreferenceNotification', None)
INSTALLE = None not in (RegleNotification, Notification, PreferenceNotification)

ROLES = {
    'R': ("Responsable", "Celui qui réalise l'opération"),
    'A': ("Approbateur", "Celui qui valide"),
    'C': ("Consulté", "Celui qui vérifie et conseille"),
    'I': ("Informé", "Celui qui suit les résultats"),
    'G': ("Gestionnaires", "Propriétaire et managers de l'institution"),
}

FAMILLES = [
    ('cycle', "Cycle de l'opération", "Attribution, soumission et décision sur les rapports."),
    ('echeances', "Échéances et retards", "Rappels avant l'échéance, retards, relances et escalade."),
    ('jalons', "Jalons", "Chaque étape planifiée : rappels, déclarations, décisions, échanges."),
    ('etapes', "Étapes", "Le plan d'étapes d'une opération : rappels, retards, déclarations, décisions."),
    ('donnees', "Données et écarts", "Fiches de collecte à remplir, écarts au planifié et au budget."),
    ('syntheses', "Synthèses", "Le résumé du jour et la synthèse de la semaine."),
]

# parametres : réglages qui ont un sens pour l'événement (et leur libellé dans la page)
P_DELAI_AVANT = ('delai', "jours avant l'échéance")
CATALOGUE = {
    # ---------------- Cycle de l'opération ----------------
    'operation_attribuee': dict(
        famille='cycle', libelle="Opération attribuée", quand='instant',
        description="Une opération est confiée à une personne (création, changement de responsable).",
        defaut=dict(destinataires=['R'], gravite='info'),
        sujet="Nouvelle opération : {operation}",
        message="On vous a confié l'opération « {operation} », à réaliser avant le {echeance}."),
    'rapport_soumis': dict(
        famille='cycle', libelle="Rapport soumis", quand='instant',
        description="Le responsable soumet le rapport d'exécution : l'approbateur doit décider.",
        defaut=dict(destinataires=['A', 'C'], gravite='attention', canal_email=False),
        note_email="Votre circuit envoie déjà un e-mail à la soumission : l'e-mail est coupé par défaut pour éviter les doublons.",
        sujet="Rapport à valider : {operation}",
        message="{acteur} a soumis le rapport de « {operation} » : {taux} % d'exécution déclarée. Il attend votre décision."),
    'rapport_valide': dict(
        famille='cycle', libelle="Rapport validé", quand='instant',
        description="L'approbateur valide le rapport.",
        defaut=dict(destinataires=['R', 'I'], gravite='info', canal_email=False),
        note_email="Votre circuit envoie déjà un e-mail à la validation : l'e-mail est coupé par défaut pour éviter les doublons.",
        sujet="Rapport validé : {operation}",
        message="Le rapport de « {operation} » est validé par {acteur} : {taux_valide} % d'exécution confirmée."),
    'rapport_rejete': dict(
        famille='cycle', libelle="Rapport invalidé", quand='instant',
        description="L'approbateur invalide le rapport : le validé est retiré, le responsable doit reprendre.",
        defaut=dict(destinataires=['R'], gravite='attention'),
        sujet="Rapport invalidé : {operation}",
        message="{acteur} a invalidé le rapport de « {operation} ». Motif : {motif}"),
    'rapport_renvoye': dict(
        famille='cycle', libelle="Rapport renvoyé pour correction", quand='instant',
        description="Le consulté renvoie le rapport avant validation.",
        defaut=dict(destinataires=['R'], gravite='attention'),
        sujet="Rapport à corriger : {operation}",
        message="{acteur} vous renvoie le rapport de « {operation} » pour correction. {motif}"),

    # ---------------- Échéances et retards ----------------
    'echeance_proche': dict(
        famille='echeances', libelle="Échéance proche", quand='planifie',
        description="Rappel avant la date d'échéance d'une opération pas encore validée.",
        parametres=[P_DELAI_AVANT],
        defaut=dict(destinataires=['R'], gravite='attention', delai_jours=3),
        sujet="Échéance dans {jours} jour(s) : {operation}",
        message="« {operation} » arrive à échéance le {echeance}, dans {jours} jour(s). Pensez à soumettre votre rapport."),
    'echeance_depassee': dict(
        famille='echeances', libelle="Opération en retard", quand='planifie',
        description="L'échéance est passée et l'opération n'est pas validée. Relances, puis escalade aux gestionnaires.",
        parametres=[('relance', "relancer tous les … jours"), ('escalade', "escalader aux gestionnaires après … jours")],
        defaut=dict(destinataires=['R', 'A'], gravite='critique', relance_jours=3, escalade_jours=7),
        sujet="En retard de {jours} jour(s) : {operation}",
        message="« {operation} » devait être terminée le {echeance}. Elle a {jours} jour(s) de retard."),
    'attente_validation': dict(
        famille='echeances', libelle="Validation en attente", quand='planifie',
        description="Un rapport soumis attend une décision depuis trop longtemps.",
        parametres=[('delai', "jours d'attente avant l'alerte"), ('relance', "relancer tous les … jours"),
                    ('escalade', "escalader aux gestionnaires après … jours")],
        defaut=dict(destinataires=['A'], gravite='attention', delai_jours=3, relance_jours=2, escalade_jours=7),
        sujet="Décision attendue depuis {jours} jour(s) : {operation}",
        message="Le rapport de « {operation} » attend votre décision depuis {jours} jour(s)."),
    'sans_activite': dict(
        famille='echeances', libelle="Opération sans activité", quand='planifie',
        description="Une opération commencée n'a reçu aucune mise à jour depuis longtemps.",
        parametres=[('delai', "jours sans mise à jour")],
        defaut=dict(destinataires=['R'], gravite='info', delai_jours=14),
        sujet="Aucune mise à jour depuis {jours} jours : {operation}",
        message="« {operation} » n'a reçu aucune mise à jour depuis {jours} jours. Où en êtes-vous ?"),

    # ---------------- Jalons ----------------
    'jalon_proche': dict(
        famille='jalons', libelle="Jalon proche", quand='planifie',
        description="Rappel avant la date d'un jalon pas encore déclaré.",
        parametres=[('delai', "jours avant le jalon")],
        defaut=dict(destinataires=['R'], gravite='info', delai_jours=2),
        sujet="Jalon dans {jours} jour(s) : {operation}",
        message="Le jalon « {jalon} » de « {operation} » ({prevu} % prévu) tombe le {date_jalon}."),
    'jalon_depasse': dict(
        famille='jalons', libelle="Jalon dépassé", quand='planifie',
        description="La date du jalon est passée sans déclaration, ou après un rejet.",
        parametres=[('relance', "relancer tous les … jours"), ('escalade', "escalader aux gestionnaires après … jours")],
        defaut=dict(destinataires=['R', 'A'], gravite='critique', relance_jours=3, escalade_jours=10),
        sujet="Jalon en retard de {jours} jour(s) : {operation}",
        message="Le jalon « {jalon} » de « {operation} » était attendu le {date_jalon} ({prevu} % prévu). Rien n'est déclaré."),
    'jalon_declare': dict(
        famille='jalons', libelle="Jalon déclaré", quand='instant',
        description="Le responsable déclare le réalisé d'un jalon : il est verrouillé jusqu'à la décision.",
        defaut=dict(destinataires=['A'], gravite='attention'),
        sujet="Jalon à valider : {operation}",
        message="{acteur} a déclaré {taux} % sur le jalon « {jalon} » de « {operation} » (prévu {prevu} %). {commentaire}"),
    'jalon_valide': dict(
        famille='jalons', libelle="Jalon validé", quand='instant',
        description="L'approbateur valide le réalisé d'un jalon.",
        defaut=dict(destinataires=['R'], gravite='info'),
        sujet="Jalon validé : {operation}",
        message="Votre jalon « {jalon} » de « {operation} » est validé : {taux} %. {commentaire}"),
    'jalon_rejete': dict(
        famille='jalons', libelle="Jalon rejeté", quand='instant',
        description="L'approbateur rejette le réalisé d'un jalon : il faut le corriger.",
        defaut=dict(destinataires=['R'], gravite='attention'),
        sujet="Jalon à corriger : {operation}",
        message="Le jalon « {jalon} » de « {operation} » est rejeté. Motif : {motif}"),
    'jalon_commentaire': dict(
        famille='jalons', libelle="Demande de précision", quand='instant',
        description="Un échange est ajouté sur un jalon (question, précision).",
        defaut=dict(destinataires=['R', 'A'], gravite='info'),
        sujet="Nouveau message sur un jalon : {operation}",
        message="{acteur} : « {commentaire} » (jalon « {jalon} »)"),

    # ---------------- Étapes d'une opération (table EtapeOperation) ----------------
    'etape_proche': dict(
        famille='etapes', libelle="Fin d'étape proche", quand='planifie',
        description="Rappel avant la fin prévue d'une étape pas encore réalisée.",
        parametres=[('delai', "jours avant la fin de l'étape")],
        defaut=dict(destinataires=['R'], gravite='info', delai_jours=2),
        sujet="Étape à terminer dans {jours} jour(s) : {operation}",
        message="L'étape « {etape} » de « {operation} » doit être terminée le {date_jalon} ({prevu} % visé)."),
    'etape_depassee': dict(
        famille='etapes', libelle="Étape en retard", quand='planifie',
        description="La fin prévue de l'étape est passée et elle n'est pas déclarée réalisée.",
        parametres=[('relance', "relancer tous les … jours"), ('escalade', "escalader aux gestionnaires après … jours")],
        defaut=dict(destinataires=['R', 'A'], gravite='critique', relance_jours=3, escalade_jours=10),
        sujet="Étape en retard de {jours} jour(s) : {operation}",
        message="L'étape « {etape} » de « {operation} » devait être terminée le {date_jalon}. Elle a {jours} jour(s) de retard."),
    'etape_realisee': dict(
        famille='etapes', libelle="Étape déclarée réalisée", quand='instant',
        description="Le responsable déclare une étape réalisée : l'approbateur doit décider.",
        defaut=dict(destinataires=['A'], gravite='attention'),
        sujet="Étape à valider : {operation}",
        message="{acteur} déclare réalisée l'étape « {etape} » de « {operation} » ({prevu} % visé). {commentaire}"),
    'etape_validee': dict(
        famille='etapes', libelle="Étape validée", quand='instant',
        description="L'approbateur valide une étape.",
        defaut=dict(destinataires=['R'], gravite='info', canal_email=False),
        sujet="Étape validée : {operation}",
        message="L'étape « {etape} » de « {operation} » est validée par {acteur}."),
    'etape_rejetee': dict(
        famille='etapes', libelle="Étape rejetée", quand='instant',
        description="L'approbateur rejette une étape : elle est à reprendre.",
        defaut=dict(destinataires=['R'], gravite='attention'),
        sujet="Étape à reprendre : {operation}",
        message="L'étape « {etape} » de « {operation} » est rejetée. Motif : {motif}"),

    # ---------------- Données et écarts ----------------
    'formulaire_a_remplir': dict(
        famille='donnees', libelle="Fiche de collecte à remplir", quand='planifie',
        description="Un formulaire rattaché à un jalon proche n'est pas encore rempli.",
        parametres=[('delai', "jours avant le jalon")],
        defaut=dict(destinataires=['R'], gravite='attention', delai_jours=3),
        sujet="Fiche à remplir : {formulaire}",
        message="La fiche « {formulaire} » du jalon « {jalon} » ({operation}) n'est pas remplie. Le jalon tombe le {date_jalon}."),
    'ecart_planifie': dict(
        famille='donnees', libelle="Écart au planifié", quand='planifie',
        description="L'avancement validé est en dessous de ce que le plan de jalons prévoyait à ce jour.",
        parametres=[('seuil', "points d'écart déclenchant l'alerte"), ('relance', "rappeler tous les … jours")],
        defaut=dict(destinataires=['R', 'A'], gravite='attention', seuil=Decimal('15'), relance_jours=7),
        sujet="Écart de {ecart} points sur le planifié : {operation}",
        message="« {operation} » est à {taux_valide} % validé alors que le plan prévoyait {prevu} % à ce jour : {ecart} points d'écart."),
    'ecart_financier': dict(
        famille='donnees', libelle="Dépenses en avance sur l'exécution", quand='planifie',
        description="Le taux de dépense déclaré dépasse l'avancement physique : décaissement à justifier.",
        parametres=[('seuil', "points d'écart déclenchant l'alerte"), ('relance', "rappeler tous les … jours")],
        defaut=dict(destinataires=['A', 'G'], gravite='attention', seuil=Decimal('20'), relance_jours=7),
        sujet="Dépenses à justifier : {operation}",
        message="« {operation} » a dépensé {taux_fin} % de son budget pour {taux} % d'exécution : {ecart} points d'écart."),

    # ---------------- Synthèses ----------------
    'resume_quotidien': dict(
        famille='syntheses', libelle="Résumé quotidien", quand='resume',
        description="Un seul e-mail par jour qui regroupe les notifications réglées « dans le résumé ». L'heure est celle de l'institution.",
        defaut=dict(destinataires=[], gravite='info'),
        sujet="Votre résumé OperaPlus du {date}", message=""),
    'synthese_hebdo': dict(
        famille='syntheses', libelle="Synthèse hebdomadaire", quand='resume',
        description="Chaque lundi, l'état du portefeuille pour les gestionnaires : retards, validations en attente, validé de la semaine.",
        defaut=dict(destinataires=['G'], gravite='info'),
        sujet="Synthèse de la semaine : {institution}",
        message="{retards} opération(s) en retard, {attente} rapport(s) en attente de décision, {valides} validé(s) cette semaine."),
}

CHAMPS_REGLE = ('actif', 'canal_app', 'canal_email', 'regroupement', 'destinataires', 'delai_jours', 'relance_jours',
                'escalade_jours', 'seuil', 'gravite', 'sujet', 'message')


# -----------------------------------------------------------------------------------------------------
#  Règles
# -----------------------------------------------------------------------------------------------------
def regle_par_defaut(evenement):
    c = CATALOGUE[evenement]
    d = dict(actif=True, canal_app=True, canal_email=True, regroupement='immediat', destinataires=[], delai_jours=0,
             relance_jours=0, escalade_jours=0, seuil=None, gravite='info', sujet=c.get('sujet', ''), message=c.get('message', ''))
    d.update(c.get('defaut', {}))
    return d


def regles(institution):
    """{evenement: dict du réglage} — enregistré pour l'institution, sinon le défaut du catalogue."""
    res = {e: regle_par_defaut(e) for e in CATALOGUE}
    if institution is not None:
        # sans réglage enregistré, la synthèse du lundi suit le champ existant de l'institution
        res['synthese_hebdo']['actif'] = bool(getattr(institution, 'report_hebdo_active', False))
    if not INSTALLE or institution is None:
        return res
    try:
        for r in RegleNotification.objects.filter(institution=institution, evenement__in=list(CATALOGUE)):
            res[r.evenement] = {c: getattr(r, c) for c in CHAMPS_REGLE}
            res[r.evenement]['enregistree'] = True
    except Exception:                                        # table absente (migration pas faite)
        logger.warning("Règles de notification illisibles", exc_info=True)
    return res


def enregistrer_regle(institution, evenement, donnees, auteur=None):
    """Valide et enregistre un réglage. Renvoie (regle_dict, erreurs)."""
    if evenement not in CATALOGUE:
        return None, ["Type de notification inconnu."]
    base, erreurs = regles(institution)[evenement], []
    val = dict(base)
    for c in ('actif', 'canal_app', 'canal_email'):
        if c in donnees:
            val[c] = bool(donnees[c]) and donnees[c] not in ('0', 'false', 'False', '')
    if donnees.get('regroupement') in ('immediat', 'quotidien'):
        val['regroupement'] = donnees['regroupement']
    if donnees.get('gravite') in ('info', 'attention', 'critique'):
        val['gravite'] = donnees['gravite']
    if 'destinataires' in donnees:
        d = donnees['destinataires']
        d = d if isinstance(d, (list, tuple)) else str(d).split(',')
        val['destinataires'] = [x for x in ROLES if x in {str(y).strip().upper() for y in d}]
    for c, maxi in (('delai_jours', 365), ('relance_jours', 90), ('escalade_jours', 365)):
        if c in donnees:
            try:
                n = int(str(donnees[c]).strip() or 0)
                if not 0 <= n <= maxi:
                    raise ValueError
                val[c] = n
            except ValueError:
                erreurs.append(f"« {c.replace('_jours', '')} » : un nombre de jours entre 0 et {maxi}.")
    if 'seuil' in donnees:
        try:
            s = str(donnees['seuil']).replace(',', '.').strip()
            val['seuil'] = Decimal(s) if s else None
            if val['seuil'] is not None and not Decimal('0') <= val['seuil'] <= Decimal('100'):
                raise ValueError
        except Exception:
            erreurs.append("Seuil : un nombre de points entre 0 et 100.")
    for c, maxi in (('sujet', 200), ('message', 2000)):
        if c in donnees:
            t = str(donnees[c] or '').strip()
            if len(t) > maxi:
                erreurs.append(f"Le {c} dépasse {maxi} caractères.")
            val[c] = t or CATALOGUE[evenement].get(c, '')
    q = CATALOGUE[evenement].get('quand')
    if q in ('instant', 'planifie') and val['actif'] and not val['destinataires']:
        erreurs.append("Choisissez au moins un destinataire.")
    if q in ('instant', 'planifie') and val['actif'] and not (val['canal_app'] or val['canal_email']):
        erreurs.append("Choisissez au moins un canal : la cloche ou l'e-mail.")
    if erreurs:
        return val, erreurs
    if INSTALLE:
        RegleNotification.objects.update_or_create(
            institution=institution, evenement=evenement,
            defaults=dict({c: val[c] for c in CHAMPS_REGLE}, maj_par=auteur))
    return val, []


def reinitialiser_regle(institution, evenement):
    if INSTALLE:
        RegleNotification.objects.filter(institution=institution, evenement=evenement).delete()
    return regle_par_defaut(evenement)


# -----------------------------------------------------------------------------------------------------
#  Destinataires
# -----------------------------------------------------------------------------------------------------
def gestionnaires(institution):
    """Propriétaire de l'institution + personnes dont le rôle est « Manager » (comme Role.permission())."""
    res = set()
    if institution is None:
        return res
    owner = getattr(institution, 'owner', None)
    if owner is not None and owner.m_user_id:
        res |= set(M.Personnel.objects.filter(bd_user_id=owner.m_user_id))
    niveaux = M.InsitutionEntities.objects.filter(m_institution=institution).aggregate(n=Max('m_hierachie'))['n']
    seuil = (niveaux + 1) if niveaux is not None else 0
    for f in (M.Personnel_Function.objects.filter(m_institution=institution, m_role__permissions__gt=seuil)
              .select_related('m_personnel')):
        if f.m_personnel is not None:
            res.add(f.m_personnel)
    return res


def personnes_du_role(operation, role, institution=None):
    if operation is None:
        return gestionnaires(institution) if role == 'G' else set()
    res = set()
    if role == 'R':
        res |= {operation.personnel} if operation.personnel_id else set()
        res |= {r.m_personnel for r in M.OperationRole.objects.filter(m_operation=operation).select_related('m_personnel')
                if r.m_personnel is not None and r.role_racis() == 'R'}
    elif role == 'A':
        res |= {operation.accountable} if operation.accountable_id else set()
    elif role == 'C':
        res |= {operation.consulted} if operation.consulted_id else set()
        res |= {p.consulted for p in M.PersonnelConsulted.objects.filter(operation=operation).select_related('consulted') if p.consulted}
    elif role == 'I':
        res |= {operation.informed} if operation.informed_id else set()
        res |= {p.informed for p in M.PersonnelInformed.objects.filter(operation=operation).select_related('informed') if p.informed}
    elif role == 'G':
        res |= gestionnaires(institution or operation.m_institution)
    return {p for p in res if p is not None}


def destinataires(operation, roles, institution=None, sauf=None):
    """{personne: [rôles]} pour les rôles demandés, sans l'auteur de l'action."""
    res = {}
    for role in roles:
        for p in personnes_du_role(operation, role, institution):
            if sauf is not None and p.id == getattr(sauf, 'id', None):
                continue
            res.setdefault(p, []).append(role)
    return res


# -----------------------------------------------------------------------------------------------------
#  Texte des messages
# -----------------------------------------------------------------------------------------------------
_VAR = re.compile(r'\{(\w+)\}')


def _fmt_nombre(x):
    if x is None or x == '':
        return '—'
    try:
        d = Decimal(str(x)).quantize(Decimal('0.1'))
        return f"{d.normalize():f}".replace('.', ',')
    except Exception:
        return str(x)


def _fmt_date(x):
    if not x:
        return '—'
    if isinstance(x, datetime.datetime):
        x = timezone.localtime(x).date() if timezone.is_aware(x) else x.date()
    return x.strftime('%d/%m/%Y') if hasattr(x, 'strftime') else str(x)


def nom_personne(p):
    """Nom lisible d'une personne (Personnel.__str__ renvoie une espace quand le prénom manque)."""
    if p is None:
        return ''
    nom = " ".join(x for x in (getattr(p, 'prenom', None), getattr(p, 'nom', None)) if x).strip()
    return nom or getattr(p, 'mail', None) or f"Personne {p.id}"


def variables(operation=None, jalon=None, acteur=None, extra=None):
    v = {'operation': '', 'code': '', 'responsable': '', 'approbateur': '', 'echeance': '—', 'institution': '',
         'jalon': '', 'etape': '', 'prevu': '—', 'date_jalon': '—', 'acteur': nom_personne(acteur) or 'Quelqu\'un',
         'taux': '—', 'taux_valide': '—', 'taux_fin': '—', 'ecart': '—', 'jours': '—', 'motif': 'non précisé', 'commentaire': '',
         'formulaire': '', 'date': _fmt_date(timezone.localdate())}
    if operation is not None:
        v.update(operation=operation.nom or f"Opération {operation.id}", code=operation.code or '',
                 responsable=nom_personne(operation.personnel) or '—', approbateur=nom_personne(operation.accountable) or '—',
                 echeance=_fmt_date(operation.date_echeance), institution=str(operation.m_institution or ''),
                 taux=_fmt_nombre(operation.niveau_execution), taux_valide=_fmt_nombre(operation.niveau_execution_valide))
    if jalon is not None:
        v.update(jalon=jalon.nom or f"du {_fmt_date(jalon.date_delais)}", prevu=_fmt_nombre(jalon.taux_planifiee),
                 date_jalon=_fmt_date(jalon.date_delais))
        if jalon.taux_realise is not None:
            v['taux'] = _fmt_nombre(jalon.taux_realise)
    for k, x in (extra or {}).items():
        if k == 'motif' and not x:
            continue                                     # garde « non précisé »
        v[k] = _fmt_nombre(x) if isinstance(x, (Decimal, float, int)) and not isinstance(x, bool) else (
            _fmt_date(x) if isinstance(x, (datetime.date, datetime.datetime)) else ('' if x is None else str(x)))
    return v


def remplir(modele, v):
    """Remplace {variable} ; une variable inconnue reste telle quelle (jamais d'erreur sur un texte saisi)."""
    return _VAR.sub(lambda m: v.get(m.group(1), m.group(0)), modele or '').strip()


def lien_par_defaut(evenement, operation=None, jalon=None):
    if operation is None:
        return '/notifications/'
    if evenement in ('rapport_soumis', 'attente_validation'):
        return f'/accountable/?examiner={operation.id}'
    if evenement.startswith('jalon_') or evenement == 'formulaire_a_remplir':
        return f'/detail-gantt/{operation.id}/#plan-jalons'
    if evenement.startswith('etape_'):
        try:
            from django.urls import reverse
            return reverse('details-etapes', args=[operation.id])
        except Exception:
            return f'/details-etapes/{operation.id}/'
    return f'/detail-gantt/{operation.id}/'


# -----------------------------------------------------------------------------------------------------
#  Préférences et envoi
# -----------------------------------------------------------------------------------------------------
def preferences(personnel):
    if not INSTALLE or personnel is None:
        return {}
    try:
        return {p.evenement: p for p in PreferenceNotification.objects.filter(personnel=personnel)}
    except Exception:
        return {}


def _mode_email(regle, pref):
    """'immediat' | 'quotidien' | None, en tenant compte de la préférence personnelle."""
    if not regle.get('canal_email'):
        return None
    mode = getattr(pref, 'email', 'regle') if pref is not None else 'regle'
    if mode == 'jamais':
        return None
    if mode in ('immediat', 'quotidien'):
        return mode
    return regle.get('regroupement') or 'immediat'


def site_url():
    return (getattr(settings, 'SITE_URL', '') or 'https://operaplus.org').rstrip('/')


def _envoyer_mail(destinataire, sujet, texte, html):
    adresse = getattr(destinataire, 'mail', None) or getattr(getattr(destinataire, 'bd_user', None), 'email', None)
    if not adresse:
        return False
    try:
        mail = EmailMultiAlternatives(sujet, texte, getattr(settings, 'DEFAULT_FROM_EMAIL', None), [adresse])
        if html:
            mail.attach_alternative(html, 'text/html')
        mail.send(fail_silently=False)
        return True
    except Exception:
        logger.warning("E-mail de notification non envoyé à %s", adresse, exc_info=True)
        return False


def _html_mail(notifs, titre, intro=''):
    ctx = {'titre': titre, 'intro': intro, 'site': site_url(),
           'notifs': [{'titre': n.titre, 'message': n.message, 'gravite': n.gravite, 'lien': site_url() + (n.lien or '/notifications/')}
                      for n in notifs]}
    try:
        return render_to_string('notifications/mail.html', ctx)
    except Exception:                                    # gabarit absent : un HTML minimal et sûr
        lignes = ''.join(f"<p><b>{escape(n['titre'])}</b><br>{escape(n['message'])}<br><a href=\"{escape(n['lien'])}\">Ouvrir</a></p>"
                         for n in ctx['notifs'])
        return f"<div style='font-family:Arial,sans-serif'><h2>{escape(titre)}</h2>{lignes}</div>"


def envoyer_mail_immediat(notif_ids):
    """Envoie les e-mails 'a_envoyer' (appelé après l'enregistrement : une panne de mail ne bloque rien)."""
    if not INSTALLE:
        return 0
    n = 0
    for notif in Notification.objects.filter(id__in=notif_ids, email_statut='a_envoyer').select_related('destinataire'):
        ok = _envoyer_mail(notif.destinataire, notif.titre,
                           f"{notif.message}\n\n{site_url()}{notif.lien}\n\n— OperaPlus · notifications",
                           _html_mail([notif], notif.titre))
        Notification.objects.filter(id=notif.id).update(email_statut='envoye' if ok else 'echec',
                                                        email_envoye_le=timezone.now() if ok else None)
        n += ok
    return n


def notifier(evenement, operation=None, jalon=None, acteur=None, institution=None, extra=None, cle='',
             roles=None, gravite=None, lien=None, personnes=None, test=False):
    """Crée les notifications d'un événement selon le réglage de l'institution. Renvoie la liste créée.
    Ne lève jamais d'exception : une notification ne doit pas faire échouer une soumission ou une validation."""
    if not INSTALLE or evenement not in CATALOGUE:
        return []
    try:
        with transaction.atomic():                       # point de sauvegarde : une erreur ici n'abîme pas la vue
            return _notifier(evenement, operation, jalon, acteur, institution, extra, cle, roles, gravite, lien, personnes, test)
    except Exception:
        logger.exception("Notification « %s » non créée", evenement)
        return []


def _notifier(evenement, operation, jalon, acteur, institution, extra, cle, roles, gravite, lien, personnes, test):
    institution = institution or getattr(operation, 'm_institution', None) or getattr(jalon, 'institution', None)
    if institution is None:
        return []
    regle = regles(institution)[evenement]
    if not regle['actif'] and not test:
        return []
    v = variables(operation, jalon, acteur, extra)
    titre = remplir(regle['sujet'], v)[:255] or CATALOGUE[evenement]['libelle']
    message = remplir(regle['message'], v)
    gravite = gravite or regle['gravite']
    lien = lien or lien_par_defaut(evenement, operation, jalon)
    cibles = personnes if personnes is not None else destinataires(operation, roles or regle['destinataires'], institution, sauf=acteur)
    if isinstance(cibles, (set, list, tuple)):
        cibles = {p: [] for p in cibles}
    creees, a_envoyer = [], []
    for p, _roles in cibles.items():
        if p is None:
            continue
        if cle and Notification.objects.filter(destinataire=p, cle=cle).exists():
            continue                                     # déjà prévenu pour ce cas
        prefs = preferences(p)
        pref = prefs.get(evenement) or prefs.get('*')
        voit_app = regle['canal_app'] and (gravite == 'critique' or pref is None or pref.app)
        mode = _mode_email(regle, pref)
        if not voit_app and mode is None and not test:
            continue
        n = Notification.objects.create(
            institution=institution, destinataire=p, evenement=evenement, gravite=gravite, titre=titre, message=message,
            lien=lien, operation=operation, jalon=jalon, acteur=acteur, cle=cle,
            archivee=not voit_app,                       # e-mail seul : pas dans la cloche
            email_statut={'immediat': 'a_envoyer', 'quotidien': 'resume'}.get(mode, ''))
        creees.append(n)
        if mode == 'immediat':
            a_envoyer.append(n.id)
    if a_envoyer:
        transaction.on_commit(lambda ids=tuple(a_envoyer): envoyer_mail_immediat(ids))
    return creees


# -----------------------------------------------------------------------------------------------------
#  Contrôles planifiés (commande « notifications_meal »)
# -----------------------------------------------------------------------------------------------------
def _jour(x):
    if isinstance(x, datetime.datetime):
        return timezone.localtime(x).date() if timezone.is_aware(x) else x.date()
    return x


def _fenetre(jours_ecoules, relance):
    """Numéro de la relance en cours : 0 au premier jour, puis +1 tous les « relance » jours (0 = jamais)."""
    return (max(jours_ecoules, 1) - 1) // relance if relance else 0


def _ops_actives(institution):
    return (M.Operation.objects.filter(m_institution=institution).filter(Q(is_deleted=False) | Q(is_deleted__isnull=True))
            .exclude(etat='2').select_related('personnel', 'accountable', 'consulted', 'informed', 'm_institution'))


def executer_planifies(institution, aujourd_hui=None):
    """Évalue tous les contrôles datés de l'institution. Idempotent : chaque cas a une clé, jamais deux fois."""
    if not INSTALLE or institution is None:
        return {}
    auj = aujourd_hui or timezone.localdate()
    R = regles(institution)
    compte = {}

    def go(ev, *a, **k):
        compte[ev] = compte.get(ev, 0) + len(notifier(ev, *a, institution=institution, **k))

    ops = list(_ops_actives(institution))

    # Échéance proche
    r = R['echeance_proche']
    if r['actif'] and r['delai_jours']:
        for o in ops:
            if o.date_echeance and 0 <= (o.date_echeance - auj).days <= r['delai_jours'] and o.etat != '1':
                go('echeance_proche', o, extra={'jours': (o.date_echeance - auj).days}, cle=f"echeance_proche:{o.id}:{o.date_echeance}")

    # Opération en retard (+ relances, + escalade)
    r = R['echeance_depassee']
    if r['actif']:
        for o in ops:
            if o.date_echeance and o.date_echeance < auj:
                d = (auj - o.date_echeance).days
                go('echeance_depassee', o, extra={'jours': d}, cle=f"echeance_depassee:{o.id}:{o.date_echeance}:{_fenetre(d, r['relance_jours'])}")
                if r['escalade_jours'] and d >= r['escalade_jours']:
                    go('echeance_depassee', o, extra={'jours': d}, roles=['G'], gravite='critique',
                       cle=f"echeance_depassee:{o.id}:{o.date_echeance}:escalade")

    # Validation en attente
    r = R['attente_validation']
    if r['actif']:
        for o in ops:
            soumis = _jour(o.date_rapported) or _jour(o.date_realisation)
            if o.etat == '1' and soumis:
                d = (auj - soumis).days
                if d >= max(r['delai_jours'], 1):
                    go('attente_validation', o, extra={'jours': d},
                       cle=f"attente_validation:{o.id}:{soumis}:{_fenetre(d - r['delai_jours'] + 1, r['relance_jours'])}")
                    if r['escalade_jours'] and d >= r['escalade_jours']:
                        go('attente_validation', o, extra={'jours': d}, roles=['G'], cle=f"attente_validation:{o.id}:{soumis}:escalade")

    # Sans activité (Operation.date_creation est mis à jour à chaque enregistrement : c'est la dernière activité)
    r = R['sans_activite']
    if r['actif'] and r['delai_jours']:
        for o in ops:
            derniere = _jour(o.date_creation)
            if o.etat == '0' and derniere and (not o.date_debut or o.date_debut <= auj) and (auj - derniere).days >= r['delai_jours']:
                go('sans_activite', o, extra={'jours': (auj - derniere).days}, cle=f"sans_activite:{o.id}:{derniere}")

    # Jalons
    J = M.JalonOperation
    jalons = list(J.objects.filter(operation__in=ops, actif=True).select_related('operation', 'operation__m_institution',
                                                                                'operation__personnel', 'operation__accountable'))
    non_faits = [j for j in jalons if j.taux_realise is None or j.statut_validation == J.REJETE]
    r = R['jalon_proche']
    if r['actif'] and r['delai_jours']:
        for j in non_faits:
            if j.date_delais and 0 <= (j.date_delais - auj).days <= r['delai_jours'] and j.taux_realise is None:
                go('jalon_proche', j.operation, jalon=j, extra={'jours': (j.date_delais - auj).days}, cle=f"jalon_proche:{j.id}:{j.date_delais}")
    r = R['jalon_depasse']
    if r['actif']:
        for j in non_faits:
            if j.date_delais and j.date_delais < auj:
                d = (auj - j.date_delais).days
                go('jalon_depasse', j.operation, jalon=j, extra={'jours': d}, cle=f"jalon_depasse:{j.id}:{j.date_delais}:{_fenetre(d, r['relance_jours'])}")
                if r['escalade_jours'] and d >= r['escalade_jours']:
                    go('jalon_depasse', j.operation, jalon=j, extra={'jours': d}, roles=['G'], gravite='critique',
                       cle=f"jalon_depasse:{j.id}:{j.date_delais}:escalade")

    # Étapes (table EtapeOperation, si elle est installée)
    E = getattr(M, 'EtapeOperation', None)
    if E is not None:
        etapes = list(E.objects.filter(operation__in=ops, statut__in=(E.A_FAIRE, E.EN_COURS, E.REJETEE))
                      .select_related('operation', 'operation__m_institution', 'operation__personnel', 'operation__accountable'))
        r = R['etape_proche']
        if r['actif'] and r['delai_jours']:
            for e in etapes:
                j = (e.date_fin_prevue - auj).days
                if 0 <= j <= r['delai_jours']:
                    go('etape_proche', e.operation, extra={'etape': e.intitule, 'jours': j, 'prevu': e.progression_prevue,
                                                           'date_jalon': e.date_fin_prevue},
                       cle=f"etape_proche:{e.id}:{e.date_fin_prevue}")
        r = R['etape_depassee']
        if r['actif']:
            for e in etapes:
                if e.date_fin_prevue < auj:
                    d = (auj - e.date_fin_prevue).days
                    x = {'etape': e.intitule, 'jours': d, 'prevu': e.progression_prevue, 'date_jalon': e.date_fin_prevue}
                    go('etape_depassee', e.operation, extra=x, cle=f"etape_depassee:{e.id}:{e.date_fin_prevue}:{_fenetre(d, r['relance_jours'])}")
                    if r['escalade_jours'] and d >= r['escalade_jours']:
                        go('etape_depassee', e.operation, extra=x, roles=['G'], gravite='critique',
                           cle=f"etape_depassee:{e.id}:{e.date_fin_prevue}:escalade")

    # Fiches de collecte à remplir avant un jalon
    r = R['formulaire_a_remplir']
    if r['actif'] and r['delai_jours'] and hasattr(M, 'DataSetJalon'):
        for f in (M.DataSetJalon.objects.filter(jalon__in=non_faits, count_write=0, soumis=False, valide=False)
                  .select_related('jalon', 'jalon__operation', 'dataset')):
            j = f.jalon
            if j.date_delais and 0 <= (j.date_delais - auj).days <= r['delai_jours']:
                go('formulaire_a_remplir', j.operation, jalon=j,
                   extra={'formulaire': getattr(f.dataset, 'm_name', None) or 'Formulaire', 'jours': (j.date_delais - auj).days},
                   cle=f"formulaire:{f.id}:{j.date_delais}")

    # Écart au planifié : prévu à ce jour (dernier jalon échu) − validé
    r = R['ecart_planifie']
    if r['actif'] and r['seuil'] is not None:
        prevu = {}
        for j in jalons:
            if j.date_delais and j.date_delais <= auj and j.taux_planifiee is not None:
                prevu[j.operation_id] = max(prevu.get(j.operation_id, Decimal('0')), j.taux_planifiee)
        for o in ops:
            if o.id in prevu:
                ecart = prevu[o.id] - Decimal(str(o.niveau_execution_valide or 0))
                if ecart >= r['seuil']:
                    go('ecart_planifie', o, extra={'prevu': prevu[o.id], 'ecart': ecart, 'jours': 0},
                       cle=f"ecart_planifie:{o.id}:{auj.toordinal() // max(r['relance_jours'], 1) if r['relance_jours'] else 'une'}")

    # Dépenses en avance sur l'exécution physique
    r = R['ecart_financier']
    if r['actif'] and r['seuil'] is not None:
        for o in ops:
            budget = Decimal(str(o.montant_total_source_financement or 0))
            if budget > 0:
                taux_fin = Decimal(str(o.montant_declare or 0)) * 100 / budget
                ecart = taux_fin - Decimal(str(o.niveau_execution or 0))
                if ecart >= r['seuil']:
                    go('ecart_financier', o, extra={'taux_fin': taux_fin, 'ecart': ecart},
                       cle=f"ecart_financier:{o.id}:{auj.toordinal() // max(r['relance_jours'], 1) if r['relance_jours'] else 'une'}")

    # repère des alertes déjà envoyées sur les jalons (champs existants de JalonOperation)
    maintenant = timezone.now()
    ids_rappel = [j.id for j in non_faits if j.date_delais and 0 <= (j.date_delais - auj).days <= R['jalon_proche']['delai_jours'] and not j.rappel_envoye_le]
    ids_alerte = [j.id for j in non_faits if j.date_delais and j.date_delais < auj and not j.alerte_envoyee_le]
    if compte.get('jalon_proche') and ids_rappel:
        J.objects.filter(id__in=ids_rappel).update(rappel_envoye_le=maintenant)
    if compte.get('jalon_depasse') and ids_alerte:
        J.objects.filter(id__in=ids_alerte).update(alerte_envoyee_le=maintenant)
    return compte


def envoyer_resumes(institution, maintenant=None, forcer=False):
    """Résumé quotidien (à l'heure de l'institution) et synthèse du lundi. Renvoie le nombre d'e-mails envoyés."""
    if not INSTALLE or institution is None:
        return 0
    maintenant = timezone.localtime(maintenant or timezone.now())
    auj, R, envoyes = maintenant.date(), regles(institution), 0
    heure = getattr(institution, 'daily_digest_hour', None) or datetime.time(8, 0)
    if isinstance(heure, str):
        try:
            heure = datetime.time.fromisoformat(heure)
        except ValueError:
            heure = datetime.time(8, 0)
    l_heure = forcer or maintenant.time() >= heure

    # Résumé quotidien : toutes les notifications en attente de résumé, une fois par jour et par personne
    if R['resume_quotidien']['actif'] and l_heure:
        en_attente = (Notification.objects.filter(institution=institution, email_statut='resume')
                      .select_related('destinataire').order_by('destinataire_id', '-gravite', '-cree_le'))
        par_personne = {}
        for n in en_attente:
            par_personne.setdefault(n.destinataire, []).append(n)
        sujet = remplir(R['resume_quotidien']['sujet'], {'date': _fmt_date(auj), 'institution': str(institution)})
        for p, liste in par_personne.items():
            cle = f"resume:{auj}"
            if Notification.objects.filter(destinataire=p, cle=cle).exists():
                continue
            texte = "\n\n".join(f"• {n.titre}\n  {n.message}\n  {site_url()}{n.lien}" for n in liste)
            ok = _envoyer_mail(p, sujet, texte + "\n\n— OperaPlus", _html_mail(liste, sujet, f"{len(liste)} notification(s) depuis hier."))
            Notification.objects.filter(id__in=[n.id for n in liste]).update(
                email_statut='envoye' if ok else 'echec', email_envoye_le=timezone.now() if ok else None)
            Notification.objects.create(institution=institution, destinataire=p, evenement='resume_quotidien', titre=sujet,
                                        message=f"{len(liste)} notification(s) regroupée(s).", cle=cle, archivee=True,
                                        email_statut='envoye' if ok else 'echec')
            envoyes += ok

    # Synthèse hebdomadaire : le lundi, aux gestionnaires
    if R['synthese_hebdo']['actif'] and (forcer or (auj.weekday() == 0 and l_heure)):
        ops = M.Operation.objects.filter(m_institution=institution).filter(Q(is_deleted=False) | Q(is_deleted__isnull=True))
        debut = auj - datetime.timedelta(days=7)
        chiffres = {'retards': ops.exclude(etat='2').filter(date_echeance__lt=auj).count(),
                    'attente': ops.filter(etat='1').count(),
                    'valides': ops.filter(etat='2', date_validation__date__gte=debut).count()
                    if 'date_validation' in {f.name for f in M.Operation._meta.get_fields()} else ops.filter(etat='2').count()}
        envoyes += len(notifier('synthese_hebdo', institution=institution, extra=chiffres, lien='/',
                                cle=f"synthese_hebdo:{auj.isocalendar()[0]}-{auj.isocalendar()[1]}",
                                personnes=gestionnaires(institution)))
    return envoyes


# -----------------------------------------------------------------------------------------------------
#  Attribution d'une opération (signal : fonctionne quel que soit l'écran qui crée ou réattribue l'opération)
# -----------------------------------------------------------------------------------------------------
def _avant_enregistrement(sender, instance, **kwargs):
    instance._responsable_avant = (M.Operation.objects.filter(pk=instance.pk).values_list('personnel_id', flat=True).first()
                                   if instance.pk else None)


def _apres_enregistrement(sender, instance, created, **kwargs):
    avant = getattr(instance, '_responsable_avant', None)
    if instance.personnel_id and instance.personnel_id != avant and not instance.is_deleted:
        notifier('operation_attribuee', instance, roles=['R'], cle=f"attribuee:{instance.id}:{instance.personnel_id}")


if INSTALLE:
    from django.db.models.signals import pre_save, post_save
    pre_save.connect(_avant_enregistrement, sender=M.Operation, dispatch_uid='notif_meal_avant')
    post_save.connect(_apres_enregistrement, sender=M.Operation, dispatch_uid='notif_meal_apres')
