# -*- coding: utf-8 -*-
# =====================================================================================================
#  ctn_bpf/vues_notifications.py — pages des notifications
#   /notifications/                       centre de notifications (chacun) + ses préférences
#   /notifications/reglages/              réglages de l'institution (administrateurs)
#   /api/notifications/                   cloche : nombre non lu + dernières notifications (JSON)
# =====================================================================================================
import datetime
import json
from decimal import Decimal

from django.contrib import messages as dj_messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Operation, Institution
from . import notifications_meal as moteur


# basis et _est_admin sont lus dans views.py AU MOMENT DE L'APPEL, jamais au chargement :
# aucune boucle d'imports possible, quel que soit l'ordre dans lequel urls.py et views.py se chargent.
def basis(request):
    from .views import basis as _basis
    return _basis(request)


def _est_admin(request, context):
    from . import views as _v
    f = getattr(_v, '_est_admin', None)
    if f is not None:
        return f(request, context)
    return request.user.is_superuser or context.get('permissions') == 100

Notification = moteur.Notification
PreferenceNotification = moteur.PreferenceNotification

EXEMPLE = {'operation': "Sensibilisation des ménages à Mbalmayo", 'code': "P2-A3-T1", 'responsable': "A. Mballa",
           'approbateur': "C. Ngo Bassa", 'echeance': "15/01/2027", 'institution': "Votre institution", 'jalon': "Collecte de base",
           'prevu': "40", 'date_jalon': "08/01/2027", 'acteur': "A. Mballa", 'taux': "35", 'taux_valide': "25", 'taux_fin': "62",
           'ecart': "18", 'jours': "3", 'motif': "Pièces justificatives manquantes", 'commentaire': "Liste de présence jointe.",
           'formulaire': "Fiche de suivi ménages", 'date': "", 'retards': "4", 'attente': "2", 'valides': "7"}

VARIABLES = [('operation', "nom de l'opération"), ('code', "code"), ('responsable', "responsable (R)"),
             ('approbateur', "approbateur (A)"), ('echeance', "date d'échéance"), ('jours', "jours restants / de retard"),
             ('jalon', "nom du jalon"), ('etape', "nom de l'étape"), ('prevu', "% prévu"), ('date_jalon', "date du jalon ou fin d'étape"), ('taux', "% déclaré"),
             ('taux_valide', "% validé"), ('taux_fin', "% du budget dépensé"), ('ecart', "points d'écart"),
             ('acteur', "auteur de l'action"), ('motif', "motif du rejet"), ('commentaire', "commentaire"),
             ('formulaire', "fiche de collecte"), ('institution', "institution")]


def _contexte(request):
    context = basis(request)
    return context, context.get('actual_institution'), getattr(request.user, 'personnel', None)


def _json(request):
    if request.content_type == 'application/json':
        try:
            return json.loads(request.body or b'{}')
        except ValueError:
            return {}
    d = request.POST.dict()
    if 'destinataires' in request.POST:
        d['destinataires'] = request.POST.getlist('destinataires')
    return d


def _regle_json(evenement, r):
    seuil = r.get('seuil')
    return dict({k: r.get(k) for k in moteur.CHAMPS_REGLE if k != 'seuil'},
                seuil=float(seuil) if seuil is not None else None, evenement=evenement,
                enregistree=bool(r.get('enregistree')))


# -----------------------------------------------------------------------------------------------------
#  Réglages de l'institution
# -----------------------------------------------------------------------------------------------------
@login_required(login_url='/log_account')
def reglages_notifications(request):
    context, institution, moi = _contexte(request)
    if institution is None:
        return redirect('/no_institution/')
    if not _est_admin(request, context):
        dj_messages.error(request, "Seuls les administrateurs de l'institution règlent les notifications.")
        return redirect('/notifications/')
    R = moteur.regles(institution)
    envois = {}
    if moteur.INSTALLE:
        depuis = timezone.now() - datetime.timedelta(days=30)
        try:
            envois = dict(Notification.objects.filter(institution=institution, cree_le__gte=depuis)
                          .values_list('evenement').annotate(n=Count('id')))
        except Exception:
            envois = {}
    familles = []
    for cle, nom, description in moteur.FAMILLES:
        evts = []
        for ev, c in moteur.CATALOGUE.items():
            if c['famille'] != cle:
                continue
            evts.append({'cle': ev, 'libelle': c['libelle'], 'description': c['description'], 'quand': c['quand'],
                         'parametres': c.get('parametres', []), 'note_email': c.get('note_email', ''),
                         'regle': R[ev], 'envois': envois.get(ev, 0)})
        familles.append({'cle': cle, 'nom': nom, 'description': description, 'evenements': evts,
                         'actifs': sum(1 for e in evts if e['regle']['actif'])})
    catalogue_js = {ev: {'libelle': c['libelle'], 'quand': c['quand'], 'famille': c['famille'],
                         'parametres': c.get('parametres', []), 'note_email': c.get('note_email', ''),
                         'defaut': _regle_json(ev, moteur.regle_par_defaut(ev))}
                    for ev, c in moteur.CATALOGUE.items()}
    exemple = dict(EXEMPLE, date=timezone.localdate().strftime('%d/%m/%Y'), institution=str(institution))
    context.update({
        'menu': 'notif', 'installe': moteur.INSTALLE, 'familles': familles, 'roles': moteur.ROLES,
        'variables': VARIABLES, 'total_actifs': sum(f['actifs'] for f in familles),
        'total_envois': sum(envois.values()), 'total_types': len(moteur.CATALOGUE),
        'regles_json': {ev: _regle_json(ev, r) for ev, r in R.items()},
        'catalogue_json': catalogue_js, 'exemple_json': exemple, 'roles_json': {k: v[0] for k, v in moteur.ROLES.items()},
        'resume_actif': R['resume_quotidien']['actif'], 'hebdo_actif': R['synthese_hebdo']['actif'],
        'heure_resume': (institution.daily_digest_hour.strftime('%H:%M')
                         if hasattr(institution.daily_digest_hour, 'strftime') else str(institution.daily_digest_hour or '08:00')[:5]),
    })
    return render(request, 'notifications/parametres.html', context)


@login_required(login_url='/log_account')
@require_POST
def enregistrer_regle_notification(request, evenement):
    context, institution, moi = _contexte(request)
    if institution is None or not _est_admin(request, context):
        return JsonResponse({'ok': False, 'erreurs': ["Accès réservé aux administrateurs."]}, status=403)
    if not moteur.INSTALLE:
        return JsonResponse({'ok': False, 'erreurs': ["Faites d'abord la migration des modèles de notification."]}, status=400)
    regle, erreurs = moteur.enregistrer_regle(institution, evenement, _json(request), moi)
    if regle is None:
        return JsonResponse({'ok': False, 'erreurs': erreurs}, status=404)
    if erreurs:
        return JsonResponse({'ok': False, 'erreurs': erreurs}, status=400)
    return JsonResponse({'ok': True, 'regle': _regle_json(evenement, regle)})


@login_required(login_url='/log_account')
@require_POST
def reinitialiser_regle_notification(request, evenement):
    context, institution, moi = _contexte(request)
    if institution is None or not _est_admin(request, context) or evenement not in moteur.CATALOGUE:
        return JsonResponse({'ok': False}, status=403)
    return JsonResponse({'ok': True, 'regle': _regle_json(evenement, moteur.reinitialiser_regle(institution, evenement))})


@login_required(login_url='/log_account')
@require_POST
def tester_notification(request, evenement):
    """Envoie à l'administrateur lui-même un exemple, avec une vraie opération de l'institution si possible."""
    context, institution, moi = _contexte(request)
    if institution is None or moi is None or not _est_admin(request, context) or evenement not in moteur.CATALOGUE:
        return JsonResponse({'ok': False, 'message': "Test impossible."}, status=403)
    if not moteur.INSTALLE:
        return JsonResponse({'ok': False, 'message': "Faites d'abord la migration des modèles de notification."}, status=400)
    op = Operation.objects.filter(m_institution=institution).order_by('-date_creation').first()
    extra = {k: v for k, v in EXEMPLE.items() if k in ('jours', 'motif', 'commentaire', 'ecart', 'taux_fin', 'formulaire',
                                                         'retards', 'attente', 'valides')}
    creees = moteur.notifier(evenement, op, institution=institution, acteur=moi, extra=extra, personnes=[moi], test=True,
                             cle=f"test:{evenement}:{timezone.now():%Y%m%d%H%M%S%f}")
    if not creees:
        return JsonResponse({'ok': False, 'message': "Aucune notification créée : vérifiez vos préférences personnelles."})
    par_mail = creees[0].email_statut in ('a_envoyer', 'envoye')
    return JsonResponse({'ok': True, 'message': "Test envoyé : regardez la cloche" + (" et votre boîte mail." if par_mail else ".")})


@login_required(login_url='/log_account')
@require_POST
def reglages_generaux_notifications(request):
    context, institution, moi = _contexte(request)
    if institution is None or not _est_admin(request, context):
        return JsonResponse({'ok': False}, status=403)
    d, champs = _json(request), []
    if 'daily_digest_active' in d:
        institution.daily_digest_active = d['daily_digest_active'] in (True, 'true', '1', 'on'); champs.append('daily_digest_active')
    if 'report_hebdo_active' in d:
        institution.report_hebdo_active = d['report_hebdo_active'] in (True, 'true', '1', 'on'); champs.append('report_hebdo_active')
    if d.get('daily_digest_hour'):
        try:
            institution.daily_digest_hour = datetime.time.fromisoformat(str(d['daily_digest_hour'])[:5])
            champs.append('daily_digest_hour')
        except ValueError:
            return JsonResponse({'ok': False, 'erreurs': ["Heure invalide (format HH:MM)."]}, status=400)
    if champs:
        institution.save(update_fields=champs)
    # le résumé quotidien et la synthèse suivent aussi l'interrupteur de leur règle
    if moteur.INSTALLE:
        if 'daily_digest_active' in champs:
            moteur.enregistrer_regle(institution, 'resume_quotidien', {'actif': institution.daily_digest_active}, moi)
        if 'report_hebdo_active' in champs:
            moteur.enregistrer_regle(institution, 'synthese_hebdo', {'actif': institution.report_hebdo_active}, moi)
    return JsonResponse({'ok': True})


# -----------------------------------------------------------------------------------------------------
#  Centre de notifications (chacun)
# -----------------------------------------------------------------------------------------------------
def _mes_notifs(moi):
    return Notification.objects.filter(destinataire=moi, archivee=False).select_related('operation', 'institution', 'acteur')


def _item(n, maintenant):
    delta = maintenant - n.cree_le
    if delta.days >= 1:
        quand = f"il y a {delta.days} j" if delta.days < 7 else timezone.localtime(n.cree_le).strftime('%d/%m/%Y')
    elif delta.seconds >= 3600:
        quand = f"il y a {delta.seconds // 3600} h"
    elif delta.seconds >= 60:
        quand = f"il y a {delta.seconds // 60} min"
    else:
        quand = "à l'instant"
    return {'id': n.id, 'titre': n.titre, 'message': n.message, 'gravite': n.gravite, 'evenement': n.evenement,
            'famille': moteur.CATALOGUE.get(n.evenement, {}).get('famille', ''), 'lue': n.lue_le is not None,
            'quand': quand, 'lien': f"/notifications/{n.id}/ouvrir/", 'institution': str(n.institution) if n.institution_id else ''}


@login_required(login_url='/log_account')
def centre_notifications(request):
    context, institution, moi = _contexte(request)
    if moi is None:
        return redirect('/')
    context['menu'] = 'notif'
    context['installe'] = moteur.INSTALLE
    context['familles'] = moteur.FAMILLES
    context['peut_regler'] = institution is not None and _est_admin(request, context)
    if not moteur.INSTALLE:
        return render(request, 'notifications/centre.html', context)
    filtre = request.GET.get('filtre', 'toutes')
    qs = _mes_notifs(moi)
    compteurs = qs.aggregate(toutes=Count('id'), non_lues=Count('id', filter=Q(lue_le__isnull=True)),
                             critiques=Count('id', filter=Q(gravite='critique', lue_le__isnull=True)))
    if filtre == 'non_lues':
        qs = qs.filter(lue_le__isnull=True)
    elif filtre == 'critiques':
        qs = qs.filter(gravite='critique')
    elif filtre in {f[0] for f in moteur.FAMILLES}:
        qs = qs.filter(evenement__in=[e for e, c in moteur.CATALOGUE.items() if c['famille'] == filtre])
    page = Paginator(qs, 30).get_page(request.GET.get('page'))
    maintenant, auj = timezone.now(), timezone.localdate()
    groupes, courant = [], None
    for n in page:
        jour = timezone.localtime(n.cree_le).date()
        libelle = "Aujourd'hui" if jour == auj else "Hier" if jour == auj - datetime.timedelta(days=1) else (
            "Cette semaine" if (auj - jour).days < 7 else "Plus tôt")
        if courant is None or courant['libelle'] != libelle:
            courant = {'libelle': libelle, 'items': []}
            groupes.append(courant)
        courant['items'].append(_item(n, maintenant))
    prefs = moteur.preferences(moi)
    context.update({'groupes': groupes, 'page': page, 'filtre': filtre, 'compteurs': compteurs,
                    'evenements_prefs': [{'cle': ev, 'libelle': c['libelle'], 'famille': c['famille'],
                                          'app': getattr(prefs.get(ev), 'app', True), 'email': getattr(prefs.get(ev), 'email', 'regle')}
                                         for ev, c in moteur.CATALOGUE.items() if c['quand'] != 'resume'],
                    'modes_email': PreferenceNotification.MODES})
    return render(request, 'notifications/centre.html', context)


@login_required(login_url='/log_account')
def api_notifications(request):
    moi = getattr(request.user, 'personnel', None)
    if moi is None or not moteur.INSTALLE:
        return JsonResponse({'non_lues': 0, 'critiques': 0, 'items': [], 'installe': moteur.INSTALLE})
    try:
        qs = _mes_notifs(moi)
        non_lues = qs.filter(lue_le__isnull=True)
        maintenant = timezone.now()
        return JsonResponse({'non_lues': non_lues.count(), 'critiques': non_lues.filter(gravite='critique').count(),
                             'items': [_item(n, maintenant) for n in qs[:8]], 'installe': True})
    except Exception:
        return JsonResponse({'non_lues': 0, 'critiques': 0, 'items': [], 'installe': False})


@login_required(login_url='/log_account')
def ouvrir_notification(request, id):
    moi = getattr(request.user, 'personnel', None)
    n = Notification.objects.filter(id=id, destinataire=moi).first() if (moi and moteur.INSTALLE) else None
    if n is None:
        return redirect('/notifications/')
    if n.lue_le is None:
        Notification.objects.filter(id=n.id).update(lue_le=timezone.now())
    lien = n.lien or '/notifications/'
    if not lien.startswith('/') or lien.startswith('//'):     # jamais de redirection vers un autre site
        lien = '/notifications/'
    return redirect(lien)


@login_required(login_url='/log_account')
@require_POST
def marquer_notifications(request):
    """ids=… (ou tout=1) ; action=lue | non_lue | archiver."""
    moi = getattr(request.user, 'personnel', None)
    if moi is None or not moteur.INSTALLE:
        return JsonResponse({'ok': False}, status=400)
    d = _json(request)
    qs = _mes_notifs(moi)
    if not d.get('tout'):
        ids = d.get('ids') or request.POST.getlist('ids')
        ids = [int(i) for i in (ids if isinstance(ids, list) else str(ids).split(',')) if str(i).isdigit()]
        qs = qs.filter(id__in=ids)
    action = d.get('action', 'lue')
    if action == 'archiver':
        n = qs.update(archivee=True)
    elif action == 'non_lue':
        n = qs.update(lue_le=None)
    else:
        n = qs.filter(lue_le__isnull=True).update(lue_le=timezone.now())
    if request.headers.get('x-requested-with') != 'XMLHttpRequest' and request.content_type != 'application/json':
        return redirect(request.META.get('HTTP_REFERER') or '/notifications/')
    return JsonResponse({'ok': True, 'n': n, 'non_lues': _mes_notifs(moi).filter(lue_le__isnull=True).count()})


@login_required(login_url='/log_account')
@require_POST
def preferences_notifications(request):
    moi = getattr(request.user, 'personnel', None)
    if moi is None or not moteur.INSTALLE:
        return JsonResponse({'ok': False}, status=400)
    d = _json(request)
    ev = d.get('evenement')
    if ev not in moteur.CATALOGUE:
        return JsonResponse({'ok': False, 'erreur': "Type inconnu."}, status=400)
    modes = {m for m, _ in PreferenceNotification.MODES}
    pref, _ = PreferenceNotification.objects.get_or_create(personnel=moi, evenement=ev)
    if 'app' in d:
        pref.app = d['app'] in (True, 'true', '1', 'on')
    if d.get('email') in modes:
        pref.email = d['email']
    pref.save()
    return JsonResponse({'ok': True, 'app': pref.app, 'email': pref.email})
