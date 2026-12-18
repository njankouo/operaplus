"""
Journal des modifications (module ajouté) : qui a créé, modifié ou supprimé quelle donnée, quand,
avec les valeurs avant / après — pour les audits et les bailleurs.

Enregistrement AUTOMATIQUE (signaux Django) pour tous les modèles de l'application ctn_bpf
(+ comptes utilisateurs : seul le fait « mot de passe modifié » est noté, jamais sa valeur), et les connexions.
Limite à connaître : les mises à jour « en masse » (QuerySet.update(), bulk_create) ne passent pas par les signaux.

À brancher :
  1. models.py   : coller JournalModification (models_journal_ajout.py) puis makemigrations / migrate
  2. settings.py : MIDDLEWARE, après AuthenticationMiddleware :  'ctn_bpf.journal_modifications.JournalRequeteMiddleware',
  3. apps.py     : dans la classe de configuration de ctn_bpf :
                       def ready(self):
                           from . import journal_modifications  # active l'enregistrement
     (ou, à défaut, importer le module en bas de models.py)
  4. urls.py     : from . import journal_modifications
                   path('journal/', journal_modifications.page_journal, name='journal'),
  5. gabarit     : journal.html (à côté de index.html)
"""
import contextvars
import csv
import datetime
import decimal
import logging

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.signals import user_logged_in
from django.core.paginator import Paginator
from django.db import models
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils import timezone

journal = logging.getLogger('operaplus.journal')

APP = 'ctn_bpf'
PERMISSION_JOURNAL = 100          # niveau de rôle minimal pour consulter le journal (100 = administrateur / propriétaire)
NON_SUIVIS = {'JournalModification', 'IndicateursJour', 'ConsultationLog', 'Session'}
CHAMPS_IGNORES = {'date_creation', 'date_modification', 'last_login', 'updated_at', 'maj', 'date_maj'}
SENSIBLES = ('password', 'mot_de_passe', 'token', 'secret', 'otp', 'cle_api', 'api_key')
_requete = contextvars.ContextVar('journal_requete', default=None)
LIBELLES = {'Operation': 'Opération', 'User': 'Compte', 'Entity': 'Entité', 'Indicateur': 'Indicateur', 'IndicateurValeur': "Valeur d'indicateur",
            'Personnel': 'Personnel', 'Structure': 'Structure', 'DataSet': 'Formulaire', 'DataElement': 'Élément de données',
            'DataSetValue': 'Saisie de formulaire', 'Periode': 'Période', 'PeriodeOk': 'Période ouverte', 'Role': 'Rôle',
            'Personnel_Function': 'Fonction', 'Institution': 'Institution', 'HistoricRACI': 'Validation RACI',
            'OperationRapport': "Rapport d'opération", 'Tache': 'Tâche', 'Etape': 'Étape', 'Actualite': 'Actualité',
            'Archive': 'Archive', 'ActionCorrective': 'Action corrective', 'ModeleRapport': 'Modèle de rapport',
            'DemandeInstitution': "Demande d'institution", 'Personnel_Structure': 'Affectation à une structure'}


# ------------------------------------------------------------------ contexte de la requête (qui, d'où)
class JournalRequeteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        jeton = _requete.set(request)
        try:
            return self.get_response(request)
        finally:
            _requete.reset(jeton)


def _ip(request):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (fwd.split(',')[0].strip() if fwd else '') or request.META.get('REMOTE_ADDR') or None


def _auteur():
    r = _requete.get()
    u = getattr(r, 'user', None) if r is not None else None
    if u is not None and getattr(u, 'is_authenticated', False):
        nom = (u.get_full_name() or u.get_username()) + (f" <{u.email}>" if u.email else '')
        return r, u, nom
    return r, None, ('Système' if r is None else 'Visiteur non connecté')


# ------------------------------------------------------------------ valeurs lisibles
def _valeur(instance, champ):
    if any(s in champ.name.lower() for s in SENSIBLES):
        return '••••'
    if isinstance(champ, models.ForeignKey):
        return getattr(instance, champ.attname)
    v = getattr(instance, champ.attname, None)
    if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    if hasattr(v, 'name') and not isinstance(v, str):          # fichiers
        return v.name or ''
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    s = str(v)
    return s if len(s) <= 500 else s[:497] + '…'


def _instantane(instance):
    return {f.name: _valeur(instance, f) for f in instance._meta.concrete_fields
            if f.name not in CHAMPS_IGNORES and not f.primary_key}


def _libelle(instance):
    try:
        s = str(instance)
    except Exception:
        s = ''
    return (s or f"{instance._meta.verbose_name} #{instance.pk}")[:255]


def _institution_id(instance, requete):
    for attr in ('m_institution_id', 'institution_id', 'actual_institution_id'):
        v = getattr(instance, attr, None)
        if v:
            return v
    if instance._meta.model_name == 'institution':
        return instance.pk
    if instance.__class__ is get_user_model():                   # événements de compte : institution de la personne
        v = getattr(getattr(instance, 'personnel', None), 'actual_institution_id', None)
        if v:
            return v
    for chemin in ('operation', 'structure', 'm_structure', 'tache', 'indicateur', 'm_indicateur'):
        lien = getattr(instance, chemin, None) if hasattr(instance, chemin + '_id') else None
        if lien is not None:
            v = getattr(lien, 'm_institution_id', None) or getattr(lien, 'institution_id', None)
            if v:
                return v
    u = getattr(requete, 'user', None)                          # à défaut : l'institution active de l'auteur
    if u is not None and getattr(u, 'is_authenticated', False):
        p = getattr(u, 'personnel', None)
        return getattr(p, 'actual_institution_id', None)
    return None


def _suivi(sender):
    return (sender._meta.app_label == APP and sender.__name__ not in NON_SUIVIS) or sender is get_user_model()


def _ecrire(action, instance, changements, auteur=None):
    try:
        Journal = apps.get_model(APP, 'JournalModification')
        r, u, nom = _auteur()
        inst_id = None
        if auteur is not None:                                    # connexion : l'auteur est le compte qui se connecte
            u, nom = auteur, (auteur.get_full_name() or auteur.get_username()) + (f" <{auteur.email}>" if auteur.email else '')
            inst_id = getattr(getattr(auteur, 'personnel', None), 'actual_institution_id', None)
        Journal.objects.create(
            institution_id=inst_id or _institution_id(instance, r), utilisateur=u, nom_utilisateur=nom[:255], action=action,
            modele=instance.__class__.__name__, objet_id=str(instance.pk or '')[:64], objet_libelle=_libelle(instance),
            changements=changements, adresse_ip=_ip(r) if r is not None else None, chemin=(r.path[:255] if r is not None else ''))
    except Exception:                                            # le journal ne doit jamais empêcher l'enregistrement
        journal.exception("Journal : écriture impossible (%s)", instance.__class__.__name__)


# ------------------------------------------------------------------ signaux
@receiver(pre_save, dispatch_uid='journal_pre_save')
def _avant(sender, instance, raw=False, **kw):
    if raw or not _suivi(sender) or instance.pk is None:
        return
    try:
        ancien = sender._default_manager.filter(pk=instance.pk).first()
        instance._journal_avant = _instantane(ancien) if ancien is not None else None
    except Exception:
        instance._journal_avant = None


@receiver(post_save, dispatch_uid='journal_post_save')
def _apres(sender, instance, created=False, raw=False, **kw):
    if raw or not _suivi(sender):
        return
    apres = _instantane(instance)
    if sender is get_user_model():                               # comptes : seuls la création et le changement de mot de passe
        if created:
            _ecrire('creation', instance, {'compte': [None, instance.get_username()]})
        elif getattr(instance, '_journal_mdp_change', False):     # empreintes comparées, jamais les mots de passe
            _ecrire('modification', instance, {'mot de passe': ['••••', 'modifié']})
        return
    if created:
        _ecrire('creation', instance, {k: [None, v] for k, v in apres.items() if v not in (None, '', [], {})})
        return
    avant = getattr(instance, '_journal_avant', None)
    if avant is None:
        return
    diff = {k: [avant.get(k), v] for k, v in apres.items() if avant.get(k) != v}
    if diff:
        _ecrire('modification', instance, diff)


@receiver(pre_save, dispatch_uid='journal_mdp')
def _mdp(sender, instance, **kw):
    if sender is get_user_model() and instance.pk:
        ancien = sender._default_manager.filter(pk=instance.pk).values_list('password', flat=True).first()
        instance._journal_mdp_change = ancien is not None and ancien != instance.password


@receiver(post_delete, dispatch_uid='journal_post_delete')
def _suppression(sender, instance, **kw):
    if _suivi(sender):
        _ecrire('suppression', instance, {k: [v, None] for k, v in _instantane(instance).items() if v not in (None, '')})


@receiver(user_logged_in, dispatch_uid='journal_connexion')
def _connexion(sender, request, user, **kw):
    jeton = _requete.set(request)
    try:
        _ecrire('connexion', user, {}, auteur=user)
    finally:
        _requete.reset(jeton)


# ------------------------------------------------------------------ page /journal/
def _peut_consulter(request, contexte):
    if request.user.is_superuser:
        return True
    try:
        return int(contexte.get('permissions') or 0) >= PERMISSION_JOURNAL
    except (TypeError, ValueError):
        return False


@login_required
def page_journal(request):
    from .views import basis                                    # import ici : évite une importation circulaire
    contexte = basis(request)
    institution = contexte.get('actual_institution')
    if institution is None:
        return redirect('/sans-institution/')
    if not _peut_consulter(request, contexte):
        return HttpResponseForbidden("Le journal des modifications est réservé aux administrateurs de l'institution.")

    Journal = apps.get_model(APP, 'JournalModification')
    qs = Journal.objects.filter(institution=institution).select_related('utilisateur')     # jamais une autre institution
    g = request.GET
    f = {k: (g.get(k) or '').strip() for k in ('du', 'au', 'qui', 'action', 'type', 'q')}
    try:
        if f['du']:
            qs = qs.filter(date__date__gte=datetime.date.fromisoformat(f['du']))
        if f['au']:
            qs = qs.filter(date__date__lte=datetime.date.fromisoformat(f['au']))
    except ValueError:
        pass
    if f['qui'].isdigit():
        qs = qs.filter(utilisateur_id=int(f['qui']))
    if f['action'] in dict(Journal.ACTIONS):
        qs = qs.filter(action=f['action'])
    if f['type']:
        qs = qs.filter(modele=f['type'])
    if f['q']:
        qs = qs.filter(models.Q(objet_libelle__icontains=f['q']) | models.Q(nom_utilisateur__icontains=f['q']) | models.Q(objet_id=f['q']))

    if g.get('export') == 'csv':
        reponse = HttpResponse(content_type='text/csv; charset=utf-8')
        reponse['Content-Disposition'] = f'attachment; filename="journal-{institution.sigle}-{timezone.localdate():%Y%m%d}.csv"'
        reponse.write('\ufeff')
        w = csv.writer(reponse, delimiter=';')
        w.writerow(['Date', 'Auteur', 'Action', "Type d'objet", 'Identifiant', 'Objet', 'Champ', 'Avant', 'Après', 'Adresse IP'])
        for e in qs[:20000]:
            lignes = e.changements.items() if e.changements else [('', ['', ''])]
            for champ, (avant, apres) in lignes:
                w.writerow([timezone.localtime(e.date).strftime('%d/%m/%Y %H:%M:%S'), e.nom_utilisateur, e.get_action_display(),
                            e.modele, e.objet_id, e.objet_libelle, champ, '' if avant is None else avant, '' if apres is None else apres, e.adresse_ip or ''])
        return reponse

    base = Journal.objects.filter(institution=institution)
    page = Paginator(qs, 50).get_page(g.get('page'))
    for e in page.object_list:
        e.jour_local = timezone.localtime(e.date).date()            # regroupement par jour à l'heure locale
        e.libelle_modele = LIBELLES.get(e.modele, e.modele)
    contexte.update({
        'entrees': page, 'filtres': f,
        'auteurs': base.exclude(utilisateur=None).values('utilisateur_id', 'nom_utilisateur').distinct().order_by('nom_utilisateur')[:300],
        'types': [(m, LIBELLES.get(m, m)) for m in base.values_list('modele', flat=True).distinct().order_by('modele')],
        'actions': Journal.ACTIONS,
        'total_7j': base.filter(date__gte=timezone.now() - datetime.timedelta(days=7)).count(),
        'total': base.count(),
        'requete_sans_page': '&'.join(f"{k}={v}" for k, v in f.items() if v),
    })
    return render(request, 'journal.html', contexte)


# ------------------------------------------------------------------ administration (lecture seule)
from django.contrib import admin  # noqa: E402


def _enregistrer_admin():
    if not apps.is_installed('django.contrib.admin'):
        return
    try:
        Journal = apps.get_model(APP, 'JournalModification')
    except LookupError:
        return

    class JournalAdmin(admin.ModelAdmin):
        list_display = ('date', 'institution', 'nom_utilisateur', 'action', 'modele', 'objet_id', 'objet_libelle')
        list_filter = ('action', 'modele', 'institution')
        search_fields = ('nom_utilisateur', 'objet_libelle', 'objet_id')
        date_hierarchy = 'date'

        def has_add_permission(self, request):
            return False

        def has_change_permission(self, request, obj=None):
            return False

        def has_delete_permission(self, request, obj=None):
            return False                                          # un journal ne se modifie pas

    if not admin.site.is_registered(Journal):
        admin.site.register(Journal, JournalAdmin)


_enregistrer_admin()
