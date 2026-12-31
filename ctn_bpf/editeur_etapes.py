# -*- coding: utf-8 -*-
# =====================================================================================================
#  ctn_bpf/editeur_etapes.py — éditeur des étapes (référentiel commun), modification « douce » champ par champ.
#
#   GET  /etapes/editeur/donnees/               → natures + étapes (JSON)
#   POST /etapes/editeur/champ/<id>/            → champ=…, valeur=…  : enregistre UN champ, renvoie l'étape + remarques
#   POST /etapes/editeur/ordre/                 → nature=…, ids=1,4,2 : renumérote 1, 2, 3… dans la nature
#   POST /etapes/editeur/ajouter/               → nature, intitule (+ progression, durées, description, numero_ordre)
#   POST /etapes/editeur/supprimer/<id>/        → refusé si l'étape sert déjà dans une opération
#
#  Réservé aux administrateurs. Les étapes forment un référentiel COMMUN à toutes les institutions.
# =====================================================================================================
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .models import Etape, NatureOperation

CHAMPS_ENTIERS = {'progression': (0, 100), 'duree_faible': (0, 3650), 'duree_moyenne': (0, 3650),
                  'duree_grande': (0, 3650), 'numero_ordre': (1, 9999)}
CHAMPS_TEXTE = {'intitule': 255, 'description': 5000}
LIBELLES = {'progression': 'La progression', 'duree_faible': 'La durée faible', 'duree_moyenne': 'La durée moyenne',
            'duree_grande': 'La durée grande', 'numero_ordre': "Le n° d'ordre", 'intitule': "L'intitulé", 'description': 'La description'}


def _contexte(request):
    from .views import basis
    context = basis(request)
    from . import views as v
    f = getattr(v, '_est_admin', None)
    admin = f(request, context) if f else (request.user.is_superuser or context.get('permissions') == 100)
    return context, admin


def _refus(message, statut=403):
    return JsonResponse({'ok': False, 'message': message}, status=statut)


def _usages(ids):
    """{etape_id: nombre d'opérations qui l'utilisent}"""
    res = {}
    try:
        from .models import EtapeOperation
        for e in EtapeOperation.objects.filter(etape_id__in=ids).values('etape_id').annotate(n=Count('id')):
            res[e['etape_id']] = e['n']
    except Exception:
        pass
    try:
        from .models import Operation
        for e in Operation.objects.filter(etape_id__in=ids).values('etape_id').annotate(n=Count('id')):
            res[e['etape_id']] = res.get(e['etape_id'], 0) + e['n']
    except Exception:
        pass
    return res


def _dict(e, usages):
    return {'id': e.id, 'nature': e.nature_id, 'numero_ordre': e.numero_ordre, 'intitule': e.intitule or '',
            'progression': e.progression, 'duree_faible': e.duree_faible, 'duree_moyenne': e.duree_moyenne,
            'duree_grande': e.duree_grande, 'description': e.description or '',
            'institution': (getattr(e.institution, 'sigle', None) or getattr(e.institution, 'nom', None) or '') if e.institution_id else '',
            'utilisee': usages.get(e.id, 0)}


def remarques_nature(nature_id):
    """Contrôles d'une nature : n° d'ordre en double, progression qui baisse, dernière étape < 100 %, durées en désordre.
    -> {etape_id: [remarques]}"""
    etapes = list(Etape.objects.filter(nature_id=nature_id).order_by('numero_ordre', 'id'))
    res, vus, max_prog, prec = {}, {}, None, None
    for e in etapes:
        r = res.setdefault(e.id, [])
        if e.numero_ordre is not None:
            if e.numero_ordre in vus:
                r.append(f"N° d'ordre {e.numero_ordre} déjà pris par « {vus[e.numero_ordre]} ».")
            vus.setdefault(e.numero_ordre, e.intitule)
        if e.progression is not None:
            if max_prog is not None and e.progression < max_prog:
                r.append(f"Progression plus basse que « {prec.intitule} » ({max_prog} %) : la progression est cumulée.")
            if max_prog is None or e.progression >= max_prog:
                max_prog, prec = e.progression, e
        d = [x for x in (e.duree_faible, e.duree_moyenne, e.duree_grande) if x is not None]
        if d != sorted(d):
            r.append("Durées dans le désordre : faible ≤ moyenne ≤ grande.")
    if etapes and len(etapes) > 1 and etapes[-1].progression is not None and etapes[-1].progression < 100:
        res.setdefault(etapes[-1].id, []).append(f"Dernière étape à {etapes[-1].progression} % : normalement 100 %.")
    return {k: v for k, v in res.items() if v}


@login_required(login_url='/log_account')
@require_GET
def donnees_editeur(request):
    context, admin = _contexte(request)
    if not admin:
        return _refus("Réservé aux administrateurs.")
    natures = list(NatureOperation.objects.all().order_by('intitule').values('id', 'intitule'))
    etapes = list(Etape.objects.select_related('institution').order_by('nature__intitule', 'numero_ordre', 'id'))
    usages = _usages([e.id for e in etapes])
    remarques = {}
    for nid in {e.nature_id for e in etapes if e.nature_id}:
        remarques.update(remarques_nature(nid))
    return JsonResponse({'ok': True, 'natures': natures, 'etapes': [_dict(e, usages) for e in etapes],
                         'remarques': {str(k): v for k, v in remarques.items()}})


def _valeur(champ, brut):
    """(valeur, erreur)"""
    brut = (brut or '').strip()
    if champ in CHAMPS_TEXTE:
        if champ == 'intitule' and not brut:
            return None, "L'intitulé ne peut pas être vide."
        return brut[:CHAMPS_TEXTE[champ]], None
    if champ == 'nature':
        if not brut.isdigit() or not NatureOperation.objects.filter(id=int(brut)).exists():
            return None, "Nature introuvable."
        return int(brut), None
    mini, maxi = CHAMPS_ENTIERS[champ]
    if brut == '':
        if champ in ('progression', 'numero_ordre'):
            return None, f"{LIBELLES[champ]} est obligatoire."
        return None, None
    try:
        n = int(round(float(brut.replace(',', '.').replace('%', ''))))
    except ValueError:
        return None, f"« {brut} » n'est pas un nombre."
    if not mini <= n <= maxi:
        return None, f"{LIBELLES[champ]} doit être entre {mini} et {maxi}."
    return n, None


@login_required(login_url='/log_account')
@require_POST
def modifier_champ(request, id):
    context, admin = _contexte(request)
    if not admin:
        return _refus("Réservé aux administrateurs.")
    e = Etape.objects.filter(id=id).first()
    if e is None:
        return _refus("Cette étape n'existe plus : rechargez la liste.", 404)
    champ = request.POST.get('champ', '')
    if champ not in CHAMPS_ENTIERS and champ not in CHAMPS_TEXTE and champ != 'nature':
        return _refus("Champ inconnu.", 400)
    valeur, erreur = _valeur(champ, request.POST.get('valeur'))
    if erreur:
        return _refus(erreur, 400)
    ancienne_nature = e.nature_id
    if champ == 'nature':
        e.nature_id = valeur
        e.numero_ordre = (Etape.objects.filter(nature_id=valeur).exclude(id=e.id).order_by('-numero_ordre')
                          .values_list('numero_ordre', flat=True).first() or 0) + 1      # va en fin de la nouvelle nature
        e.save(update_fields=['nature', 'numero_ordre'])
    else:
        setattr(e, champ, valeur)
        e.save(update_fields=[champ])
    rem = remarques_nature(e.nature_id)
    if champ == 'nature' and ancienne_nature:
        rem.update(remarques_nature(ancienne_nature))
    return JsonResponse({'ok': True, 'etape': _dict(e, _usages([e.id])), 'remarques': {str(k): v for k, v in rem.items()},
                         'natures_touchees': [n for n in {e.nature_id, ancienne_nature} if n]})


@login_required(login_url='/log_account')
@require_POST
def reordonner(request):
    context, admin = _contexte(request)
    if not admin:
        return _refus("Réservé aux administrateurs.")
    nature = request.POST.get('nature', '')
    ids = [int(x) for x in (request.POST.get('ids') or '').split(',') if x.strip().isdigit()]
    if not nature.isdigit() or not ids:
        return _refus("Ordre illisible.", 400)
    etapes = {e.id: e for e in Etape.objects.filter(id__in=ids, nature_id=int(nature))}
    if len(etapes) != len(ids):
        return _refus("La liste a changé entre-temps : rechargez.", 409)
    with transaction.atomic():
        for i, eid in enumerate(ids, start=1):
            if etapes[eid].numero_ordre != i:
                Etape.objects.filter(id=eid).update(numero_ordre=i)
    return JsonResponse({'ok': True, 'ordre': {str(eid): i for i, eid in enumerate(ids, start=1)},
                         'remarques': {str(k): v for k, v in remarques_nature(int(nature)).items()}})


@login_required(login_url='/log_account')
@require_POST
def ajouter(request):
    context, admin = _contexte(request)
    if not admin:
        return _refus("Réservé aux administrateurs.")
    nature, err = _valeur('nature', request.POST.get('nature'))
    if err:
        return _refus(err, 400)
    donnees = {}
    for champ in ('intitule', 'description', 'progression', 'duree_faible', 'duree_moyenne', 'duree_grande', 'numero_ordre'):
        brut = request.POST.get(champ)
        if brut is None or (brut.strip() == '' and champ in ('progression', 'numero_ordre')):
            continue
        v, err = _valeur(champ, brut)
        if err:
            return _refus(err, 400)
        donnees[champ] = v
    if not donnees.get('intitule'):
        return _refus("Donnez un intitulé à l'étape.", 400)
    derniere = Etape.objects.filter(nature_id=nature).order_by('-numero_ordre').first()
    donnees.setdefault('numero_ordre', (derniere.numero_ordre or 0) + 1 if derniere else 1)
    donnees.setdefault('progression', 100 if derniere is None else min(100, max(derniere.progression or 0, 0)))
    e = Etape.objects.create(nature_id=nature, institution=context.get('actual_institution'), **donnees)
    return JsonResponse({'ok': True, 'etape': _dict(e, {}),
                         'remarques': {str(k): v for k, v in remarques_nature(nature).items()}})


@login_required(login_url='/log_account')
@require_POST
def supprimer(request, id):
    context, admin = _contexte(request)
    if not admin:
        return _refus("Réservé aux administrateurs.")
    e = Etape.objects.filter(id=id).first()
    if e is None:
        return JsonResponse({'ok': True, 'deja': True})
    n = _usages([e.id]).get(e.id, 0)
    if n:
        return _refus(f"Cette étape sert déjà dans {n} opération{'s' if n > 1 else ''} : elle ne peut pas être supprimée. "
                      "Renommez-la ou modifiez-la plutôt.", 409)
    copie = _dict(e, {})
    nature = e.nature_id
    e.delete()
    return JsonResponse({'ok': True, 'copie': copie,
                         'remarques': {str(k): v for k, v in remarques_nature(nature).items()} if nature else {}})
