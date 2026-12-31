# -*- coding: utf-8 -*-
# =====================================================================================================
#  ctn_bpf/import_etapes_natures.py — import des NATURES D'OPÉRATION et des ÉTAPES depuis un fichier Excel.
#
#   GET  /parametres/import-etapes-natures/modele/   → modèle .xlsx (pré-rempli avec le référentiel commun)
#   POST /parametres/import-etapes-natures/          → mode=apercu : vérifie le fichier, ne change rien (JSON)
#                                                      mode=importer : enregistre les lignes valides (JSON)
#
#  Règles (les mêmes que save_etape et add_nature_operation) :
#   • natures et étapes forment un RÉFÉRENTIEL COMMUN à toutes les institutions ; une création garde l'institution
#     de son auteur (traçabilité), jamais une institution donnée par le fichier ou le formulaire ;
#   • une nature est reconnue par son intitulé (sans tenir compte des majuscules ni des accents) ;
#   • une étape est reconnue par son intitulé + sa nature ;
#   • déjà existante : ignorée, ou mise à jour si l'option est cochée ;
#   • une ligne en erreur est ignorée, les autres sont importées ; tout se fait en une seule transaction.
# =====================================================================================================
import csv
import io
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_POST

from .models import Etape, NatureOperation

TAILLE_MAX = 5 * 1024 * 1024          # 5 Mo
LIGNES_MAX = 2000                     # par feuille


# basis / _est_admin lus dans views.py au moment de l'appel (aucune boucle d'imports)
def _basis(request):
    from .views import basis
    return basis(request)


def _admin(request, context):
    from . import views as v
    f = getattr(v, '_est_admin', None)
    return f(request, context) if f else (request.user.is_superuser or context.get('permissions') == 100)


# -----------------------------------------------------------------------------------------------------
#  Lecture du fichier
# -----------------------------------------------------------------------------------------------------
def cle(texte):
    """« Achat de Fournitures » et « achat de fournitures » sont la même nature."""
    t = unicodedata.normalize('NFD', str(texte or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9%]+', ' ', t.lower())).strip()


COLONNES = {
    'natures': {
        'intitule': ('intitule', 'nature', 'nom', 'libelle', 'nature operation', 'nature de l operation'),
        'description': ('description', 'details', 'commentaire'),
    },
    'etapes': {
        'numero_ordre': ('numero ordre', 'numero d ordre', 'n d ordre', 'n ordre', 'no d ordre', 'n de l ordre', 'ordre', 'n', 'no', 'num', 'numero', 'rang'),
        'intitule': ('intitule', 'etape', 'nom', 'libelle', 'intitule etape'),
        'nature': ('nature', 'nature operation', 'nature de l operation', 'type'),
        'progression': ('progression', 'progression %', 'progression en %', 'avancement', 'avancement %', '%'),
        'duree_faible': ('duree faible', 'duree faible jours', 'duree minimale', 'duree min', 'faible'),
        'duree_moyenne': ('duree moyenne', 'duree moyenne jours', 'duree normale', 'moyenne'),
        'duree_grande': ('duree grande', 'duree grande jours', 'duree maximale', 'duree max', 'grande'),
        'description': ('description', 'details', 'commentaire'),
    },
}


# Le fichier de référence (celui que donne « Télécharger le modèle »). Le fichier importé doit lui correspondre :
# mêmes feuilles, mêmes titres de colonnes (majuscules, accents et « (jours) » / « (%) » ne comptent pas).
REFERENCE = {
    'natures': {'feuille': 'Natures', 'colonnes': [
        ('intitule', 'Intitulé', True, "le nom de la nature, ex. « Achat de fournitures »"),
        ('description', 'Description', False, "texte libre (facultatif)"),
    ]},
    'etapes': {'feuille': 'Etapes', 'colonnes': [
        ('numero_ordre', "N° d'ordre", True, "1, 2, 3… : l'ordre de l'étape dans sa nature"),
        ('intitule', 'Intitulé', True, "le nom de l'étape, ex. « Demande de cotation »"),
        ('nature', 'Nature', True, "une nature de la feuille « Natures » ou déjà dans OperaPlus"),
        ('progression', 'Progression (%)', True, "nombre entier de 0 à 100, cumulé : il augmente d'une étape à l'autre"),
        ('duree_faible', 'Durée faible (jours)', False, "nombre de jours, intensité faible"),
        ('duree_moyenne', 'Durée moyenne (jours)', False, "nombre de jours, intensité moyenne"),
        ('duree_grande', 'Durée grande (jours)', False, "nombre de jours, intensité grande"),
        ('description', 'Description', False, "texte libre (facultatif)"),
    ]},
}
FEUILLES_IGNOREES = ('lisez moi', 'lisezmoi', 'aide', 'listes', 'corrections')
LIBELLES = {'natures': 'natures', 'etapes': 'étapes'}


def _titre_cle(h):
    """« Durée moyenne (jours) », « duree moyenne » et « DUREE MOYENNE (J) » se valent."""
    k = cle(h)
    k = re.sub(r'\b(jours?|j|en jours)\b', '', k) if 'duree' in k else k
    return re.sub(r'\s+', ' ', k.replace('%', ' ')).strip()


def lettre(i):
    """0 → A, 25 → Z, 26 → AA"""
    s, i = '', i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def probleme(niveau, ou, quoi, faire, feuille=None, cellule=None):
    return {'niveau': niveau, 'ou': ou, 'probleme': quoi, 'correction': faire, 'feuille': feuille, 'cellule': cellule}


def _type_feuille(nom, entetes):
    n = cle(nom)
    if n.startswith('nature'):
        return 'natures'
    if n.startswith('etape'):
        return 'etapes'
    return None


def _deviner_type(entetes):
    e = {_titre_cle(x) for x in entetes if x}
    ref_e = {_titre_cle(t) for _, t, _, _ in REFERENCE['etapes']['colonnes']}
    if len(e & (ref_e - {'intitule', 'description'})) >= 1:
        return 'etapes'
    if e & {'intitule'}:
        return 'natures'
    return None


def _correspondance(entetes, sorte):
    """{champ: index de colonne} d'après les titres de la 1re ligne (titres du modèle, ou alias connus)."""
    res = {}
    for i, h in enumerate(entetes):
        h = _titre_cle(h)
        for champ, alias in COLONNES[sorte].items():
            if champ not in res and h in {_titre_cle(a) for a in alias}:
                res[champ] = i
                break
    return res


def controler_entetes(titre, entetes, sorte, csv_=False):
    """Compare la ligne de titres au modèle. -> ({champ: index}, [problèmes])"""
    ref = REFERENCE[sorte]
    nom_feuille = 'Fichier CSV' if csv_ else f"Feuille « {titre} »"
    attendus = {_titre_cle(t): (champ, t) for champ, t, _, _ in ref['colonnes']}
    cols, pbs, vus = {}, [], set()
    for i, h in enumerate(entetes):
        brut = str(h or '').strip()
        if not brut:
            continue
        k, ou = _titre_cle(brut), f"{nom_feuille}, colonne {lettre(i)}"
        if k in attendus:
            champ, t = attendus[k]
            if champ in vus:
                pbs.append(probleme('bloquant', ou, f"La colonne « {t} » apparaît deux fois.",
                                    "Supprimez la colonne en double.", titre, f"{lettre(i)}1"))
                continue
            cols[champ] = i; vus.add(champ)
            continue
        alias = _correspondance([brut], sorte)
        if alias:
            champ = next(iter(alias)); t = next(tt for c, tt, _, _ in ref['colonnes'] if c == champ)
            if champ not in vus:
                cols[champ] = i; vus.add(champ)
                pbs.append(probleme('attention', ou, f"Titre « {brut} » : compris comme « {t} », mais ce n'est pas le titre du modèle.",
                                    f"Renommez la colonne « {t} » pour éviter toute confusion.", titre, f"{lettre(i)}1"))
                continue
        import difflib
        proche = difflib.get_close_matches(k, list(attendus), n=1, cutoff=0.6)
        conseil = (f"Si c'est la colonne « {attendus[proche[0]][1]} », renommez-la exactement ainsi ; sinon supprimez-la."
                   if proche and attendus[proche[0]][0] not in vus else "Supprimez cette colonne : elle n'existe pas dans le modèle.")
        pbs.append(probleme('bloquant', ou, f"Colonne « {brut} » non prévue par le modèle.", conseil, titre, f"{lettre(i)}1"))
    for champ, t, obligatoire, aide in ref['colonnes']:
        if champ not in cols:
            if obligatoire:
                pbs.append(probleme('bloquant', nom_feuille, f"Il manque la colonne obligatoire « {t} ».",
                                    f"Ajoutez une colonne titrée « {t} » en ligne 1 ({aide}).", titre, None))
            else:
                pbs.append(probleme('attention', nom_feuille, f"La colonne facultative « {t} » est absente.",
                                    f"Rien de bloquant ; ajoutez-la si vous voulez renseigner : {aide}.", titre, None))
    return cols, pbs


def _lignes_xlsx(contenu):
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)   # data_only : valeurs, jamais de formule
    for ws in wb.worksheets:
        if getattr(ws, 'sheet_state', 'visible') != 'visible' or cle(ws.title) in FEUILLES_IGNOREES:
            continue
        yield ws.title, list(ws.iter_rows(values_only=True))
    wb.close()


def _lignes_csv(contenu):
    texte = None
    for enc in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            texte = contenu.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    dialecte = csv.Sniffer().sniff(texte[:4096], delimiters=';,\t') if texte.strip() else csv.excel
    yield 'csv', [tuple(r) for r in csv.reader(io.StringIO(texte), dialecte)]


def lire_fichier(fichier, avec_rapport=False):
    """{'natures': [(n° de ligne, {champ: valeur}, feuille)], 'etapes': [...], '_cols': {feuille: {champ: lettre}}}, erreurs
    Le fichier est comparé au modèle : un écart bloquant arrête tout et dit quoi changer (rapport de conformité)."""
    nom = (fichier.name or '').lower()
    rapport = []

    def fin(res, msgs):
        return (res, msgs, rapport) if avec_rapport else (res, msgs)

    if fichier.size > TAILLE_MAX:
        rapport.append(probleme('bloquant', 'Fichier', f"Le fichier pèse {fichier.size // 1024} Ko : la limite est 5 Mo.",
                                "Retirez les lignes inutiles ou découpez le fichier en deux imports."))
        return fin(None, ["Le fichier dépasse 5 Mo."])
    contenu = fichier.read()
    csv_ = nom.endswith('.csv')
    try:
        if nom.endswith('.xlsx') or nom.endswith('.xlsm'):
            feuilles = list(_lignes_xlsx(contenu))
        elif csv_:
            feuilles = list(_lignes_csv(contenu))
        elif nom.endswith('.xls'):
            rapport.append(probleme('bloquant', 'Fichier', "Ancien format Excel (.xls).",
                                    "Dans Excel : Fichier › Enregistrer sous › « Classeur Excel (.xlsx) », puis réimportez."))
            return fin(None, ["Ancien format .xls : enregistrez le fichier en .xlsx (Fichier › Enregistrer sous) puis réessayez."])
        else:
            rapport.append(probleme('bloquant', 'Fichier', f"Format « {nom.rsplit('.', 1)[-1] if '.' in nom else 'inconnu'} » non accepté.",
                                    "Téléchargez le modèle et enregistrez votre travail dedans (.xlsx)."))
            return fin(None, ["Format non reconnu : envoyez un fichier .xlsx (ou .csv)."])
    except Exception:
        rapport.append(probleme('bloquant', 'Fichier', "Le classeur n'a pas pu être ouvert.",
                                "Vérifiez qu'il n'est pas protégé par un mot de passe ni endommagé, ou repartez du modèle."))
        return fin(None, ["Le fichier n'a pas pu être lu. Vérifiez qu'il s'agit bien d'un classeur Excel non protégé."])

    res, erreurs = {'natures': [], 'etapes': [], '_cols': {}}, []
    trouvees = set()
    for titre, lignes in feuilles:
        brutes = list(lignes)
        while brutes and not any(c not in (None, '') for c in (brutes[-1] or ())):
            brutes.pop()
        if not brutes:
            continue
        entetes = [str(c if c is not None else '') for c in brutes[0]]
        sorte = _deviner_type(entetes) if csv_ else _type_feuille(titre, entetes)
        if sorte is None:
            devine = _deviner_type(entetes)
            # titres plus bas que la ligne 1 ?
            plus_bas = next((n for n, l in enumerate(brutes[1:10], start=2) if _deviner_type([str(c or '') for c in l])), None)
            if csv_:
                rapport.append(probleme('bloquant', 'Fichier CSV', "La première ligne ne contient pas les titres du modèle.",
                                        "Mettez en ligne 1 les titres de la feuille « Etapes » ou « Natures » du modèle."))
            elif devine:
                rapport.append(probleme('bloquant', f"Feuille « {titre} »", f"Le nom de feuille « {titre} » n'est pas prévu.",
                                        f"Renommez la feuille « {REFERENCE[devine]['feuille']} » (elle semble contenir des {LIBELLES[devine]}).", titre, None))
                rapport.extend(controler_entetes(titre, entetes, devine)[1])     # tous les écarts d'un coup, pas un par import
            elif plus_bas:
                rapport.append(probleme('bloquant', f"Feuille « {titre} »", f"Les titres de colonnes sont en ligne {plus_bas}, pas en ligne 1.",
                                        f"Supprimez les lignes 1 à {plus_bas - 1} pour que les titres soient en ligne 1, puis renommez la feuille « Natures » ou « Etapes ».", titre, None))
            else:
                rapport.append(probleme('bloquant', f"Feuille « {titre} »", f"Feuille « {titre} » non prévue par le modèle.",
                                        "Le modèle n'a que « Natures » et « Etapes » : déplacez son contenu dans l'une d'elles, ou supprimez-la.", titre, None))
            continue
        if sorte in trouvees:
            rapport.append(probleme('bloquant', f"Feuille « {titre} »", f"Deux feuilles contiennent des {LIBELLES[sorte]}.",
                                    f"Regroupez toutes les lignes dans une seule feuille « {REFERENCE[sorte]['feuille']} ».", titre, None))
            continue
        trouvees.add(sorte)
        cols, pbs = controler_entetes(titre, entetes, sorte, csv_)
        rapport.extend(pbs)
        res['_cols'][titre] = {c: lettre(i) for c, i in cols.items()}
        if len(brutes) - 1 > LIGNES_MAX:
            rapport.append(probleme('bloquant', f"Feuille « {titre} »", f"{len(brutes) - 1} lignes : la limite est {LIGNES_MAX} par feuille.",
                                    "Découpez le fichier en plusieurs imports.", titre, None))
        for n, l in enumerate(brutes[1:LIGNES_MAX + 1], start=2):
            if not l or not any(c not in (None, '') for c in l):
                continue
            res[sorte].append((n, {c: (l[i] if i < len(l) else None) for c, i in cols.items()}, titre))
    if not trouvees and not any(p['niveau'] == 'bloquant' for p in rapport):
        rapport.append(probleme('bloquant', 'Fichier', "Aucune feuille « Natures » ni « Etapes » n'a été trouvée.",
                                "Téléchargez le modèle et recopiez vos lignes dans ses deux feuilles."))
    if trouvees and not res['natures'] and not res['etapes']:
        rapport.append(probleme('bloquant', 'Fichier', "Les feuilles sont là, mais aucune ligne n'est remplie sous les titres.",
                                "Remplissez au moins une ligne à partir de la ligne 2."))
    bloquants = [p for p in rapport if p['niveau'] == 'bloquant']
    if bloquants:
        return fin(None, [f"{p['ou']} : {p['probleme']} {p['correction']}" for p in bloquants])
    erreurs = [f"{p['ou']} : {p['probleme']} {p['correction']}" for p in rapport]
    return fin(res, erreurs)


# -----------------------------------------------------------------------------------------------------
#  Vérification (mêmes contrôles en aperçu et à l'import)
# -----------------------------------------------------------------------------------------------------
def _texte(v, maxi=None):
    t = '' if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)).strip()
    return t[:maxi] if maxi else t


def _entier(v, nom, mini=0, maxi=None, obligatoire=False):
    """(valeur, (problème, correction) | None, avertissement)"""
    if v is None or str(v).strip() == '':
        return None, ((f"{nom} vide.", f"Saisissez un nombre entier de {mini} à {maxi}.") if obligatoire else None), None
    s = str(v).replace('%', '').replace(',', '.').replace('\u00a0', '').replace(' ', '').strip()
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None, (f"{nom} : « {v} » n'est pas un nombre.", f"Remplacez par un nombre entier de {mini} à {maxi}, sans texte ni unité."), None
    if isinstance(v, float) and 0 < v <= 1 and nom == 'Progression' and s != '1':
        d = d * 100                                      # cellule au format pourcentage : 0,4 → 40 %
    n = int(d.to_integral_value())
    aver = f"{nom} arrondie à {n}." if d != n else None
    if n < mini or (maxi is not None and n > maxi):
        return None, (f"{nom} : {n} est hors des limites.", f"Mettez une valeur entre {mini} et {maxi}."), None
    return n, None, aver


def analyser(institution, donnees, mettre_a_jour=False, creer_natures=True):
    """Calcule ce que ferait l'import. Ne modifie rien. Renvoie (plan, résumé).
    Chaque ligne à revoir porte ses « corrections » : où (cellule), ce qui ne va pas, ce qu'il faut changer."""
    # ← référentiel commun : une nature ou une étape existe déjà si une institution, quelle qu'elle soit, l'a créée
    existantes = {}
    for n in NatureOperation.objects.all().order_by('id'):
        if n.intitule:
            existantes.setdefault(cle(n.intitule), n)
    etapes_ex = {}
    for e in Etape.objects.all().order_by('id'):
        if e.intitule:
            etapes_ex.setdefault((cle(e.intitule), e.nature_id), e)
    plan = {'natures': [], 'etapes': []}
    vues_natures, natures_du_fichier = set(), {}
    lettres = donnees.get('_cols', {})

    def ligne3(x):
        return x if len(x) == 3 else (x[0], x[1], None)

    def corr(l, feuille, champ, n, quoi, faire, niveau='erreur'):
        col = lettres.get(feuille, {}).get(champ)
        l.setdefault('corrections', []).append({'niveau': niveau, 'feuille': feuille, 'cellule': f"{col}{n}" if col else f"ligne {n}",
                                                'probleme': quoi, 'correction': faire})

    def message(l):
        return ' '.join(f"{c['cellule']} : {c['probleme']} → {c['correction']}" for c in l.get('corrections', []))

    for x in donnees['natures']:
        n, d, feuille = ligne3(x)
        intitule, desc = _texte(d.get('intitule'), 255), _texte(d.get('description'))
        l = {'ligne': n, 'feuille': feuille, 'intitule': intitule, 'description': desc[:255]}
        k = cle(intitule)
        if not intitule:
            corr(l, feuille, 'intitule', n, "Intitulé vide.", "Écrivez le nom de la nature, ou supprimez la ligne.")
            l['statut'] = 'erreur'
        elif k in vues_natures:
            corr(l, feuille, 'intitule', n, f"« {intitule} » est déjà plus haut dans la feuille.", "Supprimez ce doublon.")
            l['statut'] = 'erreur'
        else:
            vues_natures.add(k)
            if len(desc) > 255:
                corr(l, feuille, 'description', n, "Description de plus de 255 caractères.", "Raccourcissez-la (sinon elle sera coupée).", 'attention')
            ex = existantes.get(k)
            if ex is None:
                l['statut'] = 'nouveau'
                natures_du_fichier[k] = intitule
            elif mettre_a_jour and (ex.description or '') != desc[:255] and desc:
                l.update(statut='maj', id=ex.id)
            else:
                l.update(statut='ignore', id=ex.id)
                l.setdefault('info', "Existe déjà.")
        l['message'] = message(l) or l.get('info', '')
        plan['natures'].append(l)

    vues_etapes, ordres = set(), {}
    for x in donnees['etapes']:
        n, d, feuille = ligne3(x)
        intitule, nature_txt = _texte(d.get('intitule'), 255), _texte(d.get('nature'), 255)
        l = {'ligne': n, 'feuille': feuille, 'intitule': intitule, 'nature': nature_txt, 'description': _texte(d.get('description'))}
        if not intitule:
            corr(l, feuille, 'intitule', n, "Intitulé de l'étape vide.", "Écrivez le nom de l'étape, ou supprimez la ligne.")
        kn = cle(nature_txt)
        nature_ex = existantes.get(kn)
        if not nature_txt:
            corr(l, feuille, 'nature', n, "Nature vide.", "Choisissez une nature de la feuille « Natures » (liste déroulante du modèle).")
        elif nature_ex is None and kn not in natures_du_fichier:
            if creer_natures:
                natures_du_fichier[kn] = nature_txt
                plan['natures'].append({'ligne': n, 'feuille': feuille, 'intitule': nature_txt, 'description': '', 'statut': 'nouveau',
                                        'message': "Créée car citée par une étape.", 'auto': True})
            else:
                corr(l, feuille, 'nature', n, f"La nature « {nature_txt} » n'existe ni dans le fichier ni dans OperaPlus.",
                     "Ajoutez-la dans la feuille « Natures », corrigez l'orthographe, ou cochez « Créer les natures citées ».")
        for champ, nom, mini, maxi, oblig in (('numero_ordre', "N° d'ordre", 1, 9999, True), ('progression', 'Progression', 0, 100, True),
                                              ('duree_faible', 'Durée faible', 0, 3650, False), ('duree_moyenne', 'Durée moyenne', 0, 3650, False),
                                              ('duree_grande', 'Durée grande', 0, 3650, False)):
            v, e, a = _entier(d.get(champ), nom, mini, maxi, oblig)
            l[champ] = v
            if e:
                corr(l, feuille, champ, n, e[0], e[1])
            if a:
                corr(l, feuille, champ, n, a, "Utilisez un nombre entier.", 'attention')
        df, dm, dg = l.get('duree_faible'), l.get('duree_moyenne'), l.get('duree_grande')
        vals = [x for x in (df, dm, dg) if x is not None]
        if vals != sorted(vals):
            corr(l, feuille, 'duree_moyenne', n, f"Durées dans le désordre ({' / '.join(str(v) for v in (df, dm, dg))}).",
                 "Il faut : faible ≤ moyenne ≤ grande.", 'attention')
        k = (cle(intitule), kn)
        if intitule and nature_txt and k in vues_etapes:
            corr(l, feuille, 'intitule', n, f"« {intitule} » existe déjà plus haut pour la nature « {nature_txt} ».", "Supprimez ce doublon.")
        if l.get('numero_ordre') is not None and nature_txt:
            ordres.setdefault(kn, []).append(l)
        bloque = any(c['niveau'] == 'erreur' for c in l.get('corrections', []))
        if bloque:
            l['statut'] = 'erreur'
        else:
            vues_etapes.add(k)
            ex = etapes_ex.get((cle(intitule), nature_ex.id)) if nature_ex else None
            if ex is None:
                l['statut'] = 'nouveau'
            elif mettre_a_jour:
                l.update(statut='maj', id=ex.id)
            else:
                l.update(statut='ignore', id=ex.id)
                l['info'] = "Existe déjà."
        plan['etapes'].append(l)

    # cohérence d'une nature : n° d'ordre uniques, progression cumulée qui ne recule pas, dernière étape à 100 %
    for kn, liste in ordres.items():
        liste.sort(key=lambda l: (l['numero_ordre'], l['ligne']))
        vus, max_prog, prec = {}, None, None
        for l in liste:
            f, n = l['feuille'], l['ligne']
            if l['numero_ordre'] in vus:
                corr(l, f, 'numero_ordre', n, f"N° d'ordre {l['numero_ordre']} déjà utilisé ligne {vus[l['numero_ordre']]} pour la même nature.",
                     "Donnez à chaque étape d'une nature un numéro différent (1, 2, 3…).")
                l['statut'] = 'erreur'
            vus.setdefault(l['numero_ordre'], n)
            p = l.get('progression')
            if p is not None:
                if max_prog is not None and p < max_prog:
                    corr(l, f, 'progression', n, f"Progression {p} % plus basse que l'étape n° {prec['numero_ordre']} (ligne {prec['ligne']}, {max_prog} %).",
                         f"La progression est cumulée : mettez au moins {max_prog} %, ou corrigez les n° d'ordre.")
                    l['statut'] = 'erreur'
                elif max_prog is not None and p == max_prog:
                    corr(l, f, 'progression', n, f"Même progression ({p} %) que l'étape précédente.",
                         "Cette étape ne fait pas avancer l'opération : augmentez la valeur si ce n'est pas voulu.", 'attention')
                if max_prog is None or p >= max_prog:
                    max_prog, prec = p, l
        dern = liste[-1]
        if prec is not None and max_prog is not None and max_prog < 100 and len(liste) > 1 and dern.get('progression') is not None:
            corr(dern, dern['feuille'], 'progression', dern['ligne'], f"La dernière étape de « {dern['nature']} » s'arrête à {max_prog} %.",
                 "La dernière étape d'une nature est normalement à 100 %.", 'attention')

    for l in plan['etapes']:
        l['message'] = message(l) or l.get('info', '')
    resume = {s: {k: sum(1 for x in plan[s] if x['statut'] == k) for k in ('nouveau', 'maj', 'ignore', 'erreur')} for s in plan}
    return plan, resume


@transaction.atomic
def appliquer(institution, plan):
    """Enregistre le plan (natures d'abord, puis étapes). Renvoie le nombre de lignes créées / mises à jour."""
    faits = {'natures_creees': 0, 'natures_maj': 0, 'etapes_creees': 0, 'etapes_maj': 0}
    natures = {}
    for n in NatureOperation.objects.all().order_by('id'):          # référentiel commun ; la plus ancienne fait foi
        if n.intitule:
            natures.setdefault(cle(n.intitule), n)
    for l in plan['natures']:
        k = cle(l['intitule'])
        if l['statut'] == 'nouveau' and k not in natures:
            natures[k] = NatureOperation.objects.create(intitule=l['intitule'], description=l['description'] or None, institution=institution)
            faits['natures_creees'] += 1
        elif l['statut'] == 'maj':
            NatureOperation.objects.filter(id=l['id']).update(description=l['description'] or None)
            faits['natures_maj'] += 1
    champs = ('progression', 'duree_faible', 'duree_moyenne', 'duree_grande', 'numero_ordre')
    for l in plan['etapes']:
        if l['statut'] not in ('nouveau', 'maj'):
            continue
        valeurs = {c: l[c] for c in champs}
        valeurs['description'] = l['description'] or None
        if l['statut'] == 'nouveau':
            Etape.objects.create(intitule=l['intitule'], nature=natures[cle(l['nature'])], institution=institution, **valeurs)
            faits['etapes_creees'] += 1
        else:
            Etape.objects.filter(id=l['id']).update(**valeurs)
            faits['etapes_maj'] += 1
    return faits


def fichier_annote(fichier, rapport, plan):
    """Le fichier de la personne, avec les cellules à corriger surlignées et un commentaire « problème → correction »."""
    from openpyxl import load_workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import PatternFill
    wb = load_workbook(io.BytesIO(fichier.read()))
    rouge, orange = PatternFill('solid', fgColor='FDE2E1'), PatternFill('solid', fgColor='FEF0C7')
    feuilles = {ws.title: ws for ws in wb.worksheets}
    synthese = []

    def marquer(feuille, cellule, niveau, texte):
        ws = feuilles.get(feuille)
        if ws is None or not cellule or not re.match(r'^[A-Z]+\d+$', cellule):
            return
        c = ws[cellule]
        c.fill = rouge if niveau in ('bloquant', 'erreur') else orange
        ancien = c.comment.text + "\n" if c.comment else ''
        c.comment = Comment((ancien + texte)[:2000], 'OperaPlus')

    for p in rapport:
        marquer(p.get('feuille'), p.get('cellule'), p['niveau'], f"{p['probleme']}\n→ {p['correction']}")
        synthese.append(('Bloquant' if p['niveau'] == 'bloquant' else 'À vérifier', p['ou'], p['probleme'], p['correction']))
    for sorte in ('natures', 'etapes'):
        for l in plan.get(sorte, []):
            for c in l.get('corrections', []):
                marquer(c['feuille'], c['cellule'], c['niveau'], f"{c['probleme']}\n→ {c['correction']}")
                synthese.append(('À corriger' if c['niveau'] == 'erreur' else 'À vérifier',
                                 f"Feuille « {c['feuille']} », {c['cellule']}", c['probleme'], c['correction']))
    if 'Corrections' in feuilles:
        del wb['Corrections']
    ws = wb.create_sheet('Corrections', 0)
    from openpyxl.styles import Font, Alignment
    ws.append(['Gravité', 'Où', 'Ce qui ne va pas', 'Ce qu\'il faut changer'])
    for c in ws[1]:
        c.font = Font(bold=True, color='FFFFFF', name='Arial'); c.fill = PatternFill('solid', fgColor='123A37')
    for r in synthese or [('—', '—', 'Aucun problème trouvé.', 'Vous pouvez importer ce fichier.')]:
        ws.append(list(r))
    for col, w in zip('ABCD', (13, 34, 60, 70)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical='top'); c.font = Font(name='Arial')
    ws.freeze_panes = 'A2'
    sortie = io.BytesIO()
    wb.save(sortie)
    base = re.sub(r'[^A-Za-z0-9_-]+', '-', (fichier.name or 'import').rsplit('.', 1)[0]).strip('-') or 'import'
    r = HttpResponse(sortie.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    r['Content-Disposition'] = f'attachment; filename="{base}-a-corriger.xlsx"'
    return r


# -----------------------------------------------------------------------------------------------------
#  Vues
# -----------------------------------------------------------------------------------------------------
def _vrai(v):
    return str(v).lower() in ('1', 'true', 'on', 'oui')


@login_required(login_url='/log_account')
@require_POST
def importer_etapes_natures(request):
    context = _basis(request)
    institution = context.get('actual_institution')
    if institution is None or not _admin(request, context):
        return JsonResponse({'ok': False, 'erreurs': ["Réservé aux administrateurs de l'institution."]}, status=403)
    fichier = request.FILES.get('fichier')
    if fichier is None:
        return JsonResponse({'ok': False, 'erreurs': ["Choisissez un fichier."]}, status=400)
    donnees, erreurs, rapport = lire_fichier(fichier, avec_rapport=True)
    if donnees is None and request.POST.get('mode') == 'annoter' and (fichier.name or '').lower().endswith(('.xlsx', '.xlsm')):
        fichier.seek(0)
        return fichier_annote(fichier, rapport, {'natures': [], 'etapes': []})
    if donnees is None:
        # le fichier ne correspond pas au modèle : on dit précisément quoi changer, rien n'est lu ni enregistré
        return JsonResponse({'ok': False, 'conforme': False, 'erreurs': erreurs, 'conformite': rapport,
                             'annotable': (fichier.name or '').lower().endswith(('.xlsx', '.xlsm'))}, status=400)
    plan, resume = analyser(institution, donnees, _vrai(request.POST.get('mettre_a_jour')), _vrai(request.POST.get('creer_natures', '1')))
    if request.POST.get('mode') == 'annoter':
        fichier.seek(0)
        return fichier_annote(fichier, rapport, plan)
    if request.POST.get('mode') != 'importer':
        return JsonResponse({'ok': True, 'mode': 'apercu', 'plan': plan, 'resume': resume, 'avertissements': erreurs,
                             'conformite': rapport, 'annotable': (fichier.name or '').lower().endswith(('.xlsx', '.xlsm'))})
    faits = appliquer(institution, plan)
    from django.contrib import messages
    total = sum(faits.values())
    messages.success(request, f"Import terminé : {faits['natures_creees']} nature(s) et {faits['etapes_creees']} étape(s) créée(s)"
                              f"{', ' + str(faits['natures_maj'] + faits['etapes_maj']) + ' mise(s) à jour' if faits['natures_maj'] + faits['etapes_maj'] else ''}.")
    return JsonResponse({'ok': True, 'mode': 'importer', 'faits': faits, 'total': total, 'resume': resume})


@login_required(login_url='/log_account')
def modele_etapes_natures(request):
    """Modèle .xlsx pré-rempli avec le référentiel commun (natures et étapes de toutes les institutions) : à compléter puis réimporter."""
    context = _basis(request)
    institution = context.get('actual_institution')
    if institution is None or not _admin(request, context):
        return HttpResponse("Réservé aux administrateurs de l'institution.", status=403)
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    tete = PatternFill('solid', fgColor='123A37')
    blanc = Font(bold=True, color='FFFFFF', name='Arial')
    normal, gris = Font(name='Arial'), Font(name='Arial', italic=True, color='667085')

    def entete(ws, titres, largeurs):
        ws.append(titres)
        for i, c in enumerate(ws[1], start=1):
            c.fill, c.font, c.alignment = tete, blanc, Alignment(vertical='center', wrap_text=True)
            ws.column_dimensions[c.column_letter].width = largeurs[i - 1]
        ws.row_dimensions[1].height = 30
        ws.freeze_panes = 'A2'

    natures = list(NatureOperation.objects.all().order_by('intitule'))          # ← référentiel commun
    ws = wb.active
    ws.title = 'Natures'
    entete(ws, [t for _, t, _, _ in REFERENCE['natures']['colonnes']], [40, 70])           # titres = la référence
    for n in natures:
        ws.append([n.intitule, n.description or ''])
    if not natures:
        ws.append(['Achat de fournitures', 'Exemple : remplacez ou supprimez cette ligne'])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = normal

    ws2 = wb.create_sheet('Etapes')
    entete(ws2, [t for _, t, _, _ in REFERENCE['etapes']['colonnes']],
           [11, 38, 32, 15, 16, 17, 16, 50])
    etapes = list(Etape.objects.all().select_related('nature').order_by('nature__intitule', 'numero_ordre'))   # ← référentiel commun
    for e in etapes:
        ws2.append([e.numero_ordre, e.intitule, e.nature.intitule if e.nature else '', e.progression, e.duree_faible, e.duree_moyenne, e.duree_grande, e.description or ''])
    if not etapes:
        nom_ex = natures[0].intitule if natures else 'Achat de fournitures'
        for r in ([1, "Expression du besoin", nom_ex, 20, 2, 5, 10, "Exemple"], [2, "Demande de cotation", nom_ex, 50, 5, 10, 20, "Exemple"],
                  [3, "Livraison et réception", nom_ex, 100, 3, 7, 15, "Exemple"]):
            ws2.append(r)
    for row in ws2.iter_rows(min_row=2):
        for c in row:
            c.font = normal
    dv_nature = DataValidation(type='list', formula1='=Natures!$A$2:$A$1000', allow_blank=False, showErrorMessage=False,
                               promptTitle='Nature', prompt="Choisissez une nature de la feuille « Natures » (ou écrivez-en une nouvelle).")
    dv_pct = DataValidation(type='whole', operator='between', formula1='0', formula2='100', showErrorMessage=True,
                            errorTitle='Progression', error='Un nombre entier entre 0 et 100.')
    dv_jours = DataValidation(type='whole', operator='between', formula1='0', formula2='3650', showErrorMessage=True,
                              errorTitle='Durée', error='Un nombre de jours entier (0 ou plus).')
    for dv, plage in ((dv_nature, 'C2:C2000'), (dv_pct, 'D2:D2000'), (dv_jours, 'E2:G2000')):
        ws2.add_data_validation(dv)
        dv.add(plage)

    ws3 = wb.create_sheet('Lisez-moi')
    for col, w in zip('ABCD', (16, 26, 14, 80)):
        ws3.column_dimensions[col].width = w
    ws3.append(["Import des natures d'opération et des étapes — référentiel commun à toutes les institutions"])
    ws3['A1'].font = Font(name='Arial', bold=True, size=13)
    ws3.append(["Le fichier importé doit garder exactement ces feuilles et ces titres de colonnes (en ligne 1). "
                "Ne renommez pas les feuilles, n'ajoutez pas de colonnes. Sinon OperaPlus vous dit précisément quoi corriger."])
    ws3['A2'].font = gris
    ws3.append([])
    ws3.append(['Feuille', 'Colonne (titre exact)', 'Obligatoire', 'Ce qu\'il faut y mettre'])
    for c in ws3[4]:
        c.fill, c.font = tete, blanc
    for sorte in ('natures', 'etapes'):
        for _, t, oblig, aide in REFERENCE[sorte]['colonnes']:
            ws3.append([REFERENCE[sorte]['feuille'], t, 'Oui' if oblig else 'Non', aide])
    ws3.append([])
    for t in ("Règles vérifiées à l'import :",
              "• dans une même nature, chaque étape a un n° d'ordre différent (1, 2, 3…) ;",
              "• la progression est cumulée : elle ne baisse jamais d'une étape à la suivante, et la dernière est normalement à 100 % ;",
              "• les durées sont en jours, avec faible ≤ moyenne ≤ grande ;",
              "• une étape déjà présente (même intitulé et même nature) est ignorée, sauf si vous cochez « Mettre à jour les éléments existants ».",
              "Avant tout enregistrement, OperaPlus affiche un aperçu ligne par ligne ; s'il y a des erreurs, vous pouvez télécharger "
              "votre fichier annoté (cellules en rouge, avec le commentaire de correction)."):
        ws3.append([t])
    for row in ws3.iter_rows(min_row=5):
        for c in row:
            if c.font is None or not c.font.bold:
                c.font = normal

    sortie = io.BytesIO()
    wb.save(sortie)
    nom = re.sub(r'[^A-Za-z0-9_-]+', '-', cle(institution.sigle or institution.nom or 'institution')).strip('-') or 'institution'
    r = HttpResponse(sortie.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    r['Content-Disposition'] = f'attachment; filename="etapes-natures-{nom}.xlsx"'
    return r
