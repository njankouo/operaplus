"""
Page « Sans institution » + demande de création d'une PREMIÈRE institution (module ajouté).

Parcours :
  1. La personne connectée sans institution remplit le formulaire (/sans-institution/).
  2. La demande est enregistrée ; les administrateurs de la plateforme reçoivent un e-mail ;
     le demandeur reçoit un accusé de réception.
  3. Un administrateur (superutilisateur) valide dans l'admin Django :
     l'institution est créée avec la même mise en place que save_institution
     (niveaux Projet > Tâche, rôle Administrateur, structure principale), le demandeur en devient
     l'administrateur et reçoit un e-mail. Au clic sur « Réessayer », il entre dans son espace.
  Aucune institution n'est créée sans validation humaine (fail closed).

À brancher :
  1. models.py  : coller DemandeInstitution (models_ajout.py), puis makemigrations / migrate.
  2. admin.py   : rien à faire — la fenêtre d'administration est enregistrée par ce module (importé par urls.py).
  3. urls.py    : from . import premiere_institution
                  path('sans-institution/premiere-institution/', premiere_institution.envoyer_demande, name='premiere_institution'),
                  path('sans-institution/annuler-demande/', premiere_institution.annuler_demande, name='annuler_demande_institution'),
     (ces adresses commencent par /sans-institution/ : le SansInstitutionMiddleware les laisse passer.)
  4. views.py   : dans sans_institution, remplacer le return render(...) par :  return premiere_institution.page(request)
  5. settings.py (facultatif) : OPERAPLUS_EMAILS_DEMANDES = ['equipe@operaplus.org']  — sinon : superutilisateurs + ADMINS.
"""
import logging

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import URLValidator
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (DemandeInstitution, EntityType, InsitutionEntities, Institution, OperaFile, Personnel,
                     Personnel_Function, Personnel_Structure, Role, Structure)

journal = logging.getLogger(__name__)

GABARIT = 'sans_institution.html'
URL_PAGE = '/sans-institution/'
URL_DECONNEXION = '/log/1/'            # même adresse que dans views.py

TYPES = ["ONG internationale", "ONG nationale ou association", "Administration publique / ministère",
         "Agence des Nations unies", "Bailleur ou fondation", "Bureau d'études / cabinet", "Entreprise", "Autre"]
TAILLES = ["1 à 5", "6 à 20", "21 à 50", "Plus de 50"]
DOMAINES = ["Santé", "Éducation", "Eau, hygiène et assainissement", "Sécurité alimentaire", "Protection",
            "Gouvernance", "Environnement et climat", "Moyens de subsistance", "Autre"]
CHAMPS = ('nom', 'sigle', 'type_structure', 'pays', 'ville', 'site_web', 'taille_equipe', 'fonction_demandeur', 'besoin')


# ------------------------------------------------------------------ outils
def _pays():
    from django_countries import countries
    return [(code, str(nom)) for code, nom in countries]


def _nom_pays(code):
    from django_countries import countries
    return str(dict(countries).get(code, code))


def _personnel(user):
    return Personnel.objects.filter(bd_user=user).first()


def _destinataires_admin():
    liste = list(getattr(settings, 'OPERAPLUS_EMAILS_DEMANDES', []) or [])
    if not liste:
        liste = list(get_user_model().objects.filter(is_superuser=True, is_active=True).exclude(email='')
                     .values_list('email', flat=True))
        liste += [e for _, e in getattr(settings, 'ADMINS', [])]
    return sorted({e.strip().lower() for e in liste if e and '@' in e})


def _envoyer(sujet, corps, destinataires):
    if not destinataires:
        journal.warning("Demande d'institution : aucun destinataire pour « %s »", sujet)
        return False
    try:
        send_mail(sujet, corps, settings.DEFAULT_FROM_EMAIL, destinataires, fail_silently=False)
        return True
    except Exception:
        journal.exception("Envoi impossible : %s", sujet)
        return False


def _lien_admin(request, demande):
    try:
        return request.build_absolute_uri(reverse(f'admin:{demande._meta.app_label}_demandeinstitution_change', args=[demande.id]))
    except NoReverseMatch:
        return request.build_absolute_uri('/admin/')


# ------------------------------------------------------------------ page
def page(request, erreurs=None, valeurs=None, status=200):
    """Rend la page « Sans institution » (appelée par la vue sans_institution existante)."""
    personnel = _personnel(request.user)
    demande = DemandeInstitution.objects.filter(demandeur=request.user).exclude(statut=DemandeInstitution.ANNULEE).first()
    if valeurs is None:
        valeurs = {'fonction_demandeur': getattr(personnel, 'fonction', '') or '', 'pays': getattr(personnel, 'country', '') or '',
                   'domaines': []}
    ouvrir = bool(erreurs) or request.GET.get('creer') == '1'
    ctx = {
        'personnel': personnel,
        'lien_deconnexion': URL_DECONNEXION,
        'courriel_support': getattr(settings, 'DEFAULT_FROM_EMAIL', ''),
        'demande': demande,
        'demande_pays': _nom_pays(demande.pays) if demande else '',
        'pays': _pays(), 'types': TYPES, 'tailles': TAILLES, 'domaines': DOMAINES,
        'en_examen': bool(demande and demande.statut == DemandeInstitution.EN_ATTENTE),
        'valeurs': valeurs, 'erreurs': erreurs or {}, 'ouvrir_formulaire': ouvrir,
    }
    return render(request, GABARIT, ctx, status=status)


# ------------------------------------------------------------------ envoi de la demande
@login_required
@require_POST
def envoyer_demande(request):
    personnel = _personnel(request.user)
    if personnel is not None and personnel.actual_institution_id:
        return redirect('/')
    if DemandeInstitution.objects.filter(demandeur=request.user, statut=DemandeInstitution.EN_ATTENTE).exists():
        messages.info(request, "Votre demande est déjà en cours d'examen.")
        return redirect(URL_PAGE)

    cle = f"demande-institution:{request.user.pk}"
    if cache.get(cle, 0) >= 5:
        return page(request, {'general': "Trop de demandes aujourd'hui. Réessayez demain ou écrivez au support."}, None, 429)

    p = request.POST
    v = {k: (p.get(k) or '').strip() for k in CHAMPS}
    v['sigle'] = v['sigle'].upper()
    v['pays'] = v['pays'].upper()
    v['domaines'] = [d for d in p.getlist('domaines') if d in DOMAINES]
    err = {}

    if len(v['nom']) < 3:
        err['nom'] = "Indiquez le nom complet de l'institution."
    elif Institution.objects.filter(nom__iexact=v['nom']).exists():
        err['nom'] = "Une institution porte déjà ce nom sur OperaPlus : demandez plutôt à son administrateur de vous ajouter."
    if not v['sigle'] or len(v['sigle']) > 20:
        err['sigle'] = "Indiquez un sigle de 20 caractères au plus."
    if v['type_structure'] not in TYPES:
        err['type_structure'] = "Choisissez le type de structure."
    if v['pays'] not in dict(_pays()):
        err['pays'] = "Choisissez le pays du siège."
    if v['site_web']:
        if not v['site_web'].startswith(('http://', 'https://')):
            v['site_web'] = 'https://' + v['site_web']
        try:
            URLValidator()(v['site_web'])
        except ValidationError:
            err['site_web'] = "Cette adresse de site n'est pas valide."
    if v['taille_equipe'] and v['taille_equipe'] not in TAILLES:
        err['taille_equipe'] = "Choisissez une taille."
    if not v['fonction_demandeur']:
        err['fonction_demandeur'] = "Indiquez votre fonction dans l'institution."
    if len(v['besoin']) < 30:
        err['besoin'] = "Décrivez en quelques lignes vos projets et ce que vous voulez suivre (30 caractères au moins)."
    if p.get('mandat') != 'on':
        err['mandat'] = "Confirmez que vous agissez au nom de cette institution."

    if err:
        return page(request, err, v, 400)

    cache.set(cle, cache.get(cle, 0) + 1, 86400)
    donnees = {k: v[k] for k in CHAMPS}
    with transaction.atomic():
        demande = DemandeInstitution.objects.create(demandeur=request.user, domaines=', '.join(v['domaines']), **donnees)

    nom_demandeur = (f"{getattr(personnel, 'prenom', '') or ''} {getattr(personnel, 'nom', '') or ''}".strip()
                     or request.user.get_full_name() or request.user.get_username())
    corps_admin = (
        f"Nouvelle demande de création d'institution sur OperaPlus\n\n"
        f"Institution : {demande.nom} ({demande.sigle})\nType : {demande.type_structure}\n"
        f"Pays : {_nom_pays(demande.pays)}{' — ' + demande.ville if demande.ville else ''}\n"
        f"Site : {demande.site_web or '—'}\nÉquipe : {demande.taille_equipe or '—'}\nDomaines : {demande.domaines or '—'}\n\n"
        f"Demandeur : {nom_demandeur} <{request.user.email}> — {demande.fonction_demandeur}\n\n"
        f"Projets et besoins :\n{demande.besoin}\n\n"
        f"Examiner et valider : {_lien_admin(request, demande)}\n"
        f"(Action « Valider et créer l'institution » : le demandeur en deviendra l'administrateur.)\n"
    )
    corps_user = (
        f"Bonjour {nom_demandeur},\n\n"
        f"Nous avons bien reçu votre demande de création de l'institution « {demande.nom} » ({demande.sigle}) sur OperaPlus.\n"
        f"L'équipe l'examine ; vous recevrez un e-mail dès que votre espace sera prêt. "
        f"Vous en serez l'administrateur : vous pourrez alors créer vos projets, vos indicateurs et inviter votre équipe.\n\n"
        f"L'équipe OperaPlus"
    )
    transaction.on_commit(lambda: (
        _envoyer(f"[OperaPlus] Nouvelle demande d'institution : {demande.nom} ({demande.sigle})", corps_admin, _destinataires_admin()),
        _envoyer("OperaPlus — demande de création d'institution reçue", corps_user, [request.user.email] if request.user.email else []),
    ))
    messages.success(request, "Demande envoyée ! Vous recevrez un e-mail dès que votre institution sera prête.")
    return redirect(URL_PAGE)


@login_required
@require_POST
def annuler_demande(request):
    n = DemandeInstitution.objects.filter(demandeur=request.user, statut=DemandeInstitution.EN_ATTENTE).update(
        statut=DemandeInstitution.ANNULEE, date_traitement=timezone.now())
    if n:
        messages.info(request, "Demande annulée. Vous pouvez en envoyer une nouvelle.")
    return redirect(URL_PAGE)


# ------------------------------------------------------------------ validation (administrateurs de la plateforme)
def creer_institution(demande, par=None):
    """Crée l'institution avec la même mise en place que save_institution et en fait le demandeur l'administrateur."""
    with transaction.atomic():
        demande = DemandeInstitution.objects.select_for_update().get(pk=demande.pk)
        if demande.statut != DemandeInstitution.EN_ATTENTE:
            return None
        personnel = Personnel.objects.filter(bd_user=demande.demandeur).first()
        if personnel is None:
            personnel = Personnel.objects.create(bd_user=demande.demandeur, mail=demande.demandeur.email,
                                                 nom=demande.demandeur.last_name or demande.demandeur.get_username(),
                                                 prenom=demande.demandeur.first_name, fonction=demande.fonction_demandeur)

        institution = Institution(sigle=demande.sigle, nom=demande.nom, purpose=demande.besoin, link=demande.site_web or None,
                                  nature=demande.type_structure, is_active=True)
        defaut = OperaFile.objects.filter(m_name="IDF").first()          # image par défaut, comme save_institution
        if defaut is not None:
            institution.img = defaut.m_file
        institution.save()

        for rang, nom, champs, is_tache in ((0, "Projet", "Nom du Projet|Objectif du Projet|", False),
                                           (1, "Tache", "Nom de la Tache|Objectif de la Tache|", True)):
            et = EntityType(m_nom=nom)
            et.is_tache = is_tache
            et.m_fields = champs
            et.m_type_fields = "text|text|"
            et.m_fields_rapported = "Commentaires|"
            et.m_type_fields_rapp = "text|"
            et.save()
            InsitutionEntities.objects.create(m_hierachie=rang, m_entity_type=et, m_institution=institution)

        role_admin = Role.objects.create(nom="Administrateur " + str(institution), description="Supervise la Plateforme",
                                         actual_institution=institution, permissions=100)
        Personnel_Function.objects.create(m_institution=institution, m_personnel=personnel, m_role=role_admin)
        Role.objects.create(nom=" " + str(institution), description="", actual_institution=institution, permissions=0)

        structure = Structure.objects.create(nom=institution.sigle, designation=institution.nom, institution=institution)
        Personnel_Structure.objects.create(m_personnel=personnel, m_structure=structure)

        personnel.actual_institution = institution
        personnel.save(update_fields=['actual_institution'])

        demande.statut = DemandeInstitution.VALIDEE
        demande.institution = institution
        demande.traitee_par = par
        demande.date_traitement = timezone.now()
        demande.save()

    _envoyer(f"OperaPlus — votre institution {institution.sigle} est prête",
             f"Bonjour,\n\nBonne nouvelle : l'institution « {institution.nom} » ({institution.sigle}) a été créée sur OperaPlus "
             f"et vous en êtes l'administrateur.\n\nConnectez-vous pour créer votre premier projet, définir vos indicateurs "
             f"et inviter votre équipe.\n\nL'équipe OperaPlus",
             [demande.demandeur.email] if demande.demandeur.email else [])
    return institution


def refuser(demande, motif, par=None):
    n = DemandeInstitution.objects.filter(pk=demande.pk, statut=DemandeInstitution.EN_ATTENTE).update(
        statut=DemandeInstitution.REFUSEE, motif_refus=motif, traitee_par=par, date_traitement=timezone.now())
    if n:
        _envoyer("OperaPlus — votre demande d'institution",
                 f"Bonjour,\n\nVotre demande de création de l'institution « {demande.nom} » n'a pas pu être acceptée.\n\n"
                 f"Motif : {motif or 'non précisé'}\n\nVous pouvez corriger et envoyer une nouvelle demande depuis votre espace.\n\n"
                 f"L'équipe OperaPlus",
                 [demande.demandeur.email] if demande.demandeur.email else [])
    return bool(n)


@admin.register(DemandeInstitution)
class DemandeInstitutionAdmin(admin.ModelAdmin):
    list_display = ('nom', 'sigle', 'type_structure', 'pays', 'demandeur', 'statut', 'date_demande')
    list_filter = ('statut', 'type_structure', 'pays')
    search_fields = ('nom', 'sigle', 'demandeur__email', 'demandeur__username')
    readonly_fields = ('demandeur', 'statut', 'institution', 'traitee_par', 'date_demande', 'date_traitement')
    actions = ['valider', 'refuser_action']

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser
    has_delete_permission = has_change_permission

    @admin.action(description="Valider et créer l'institution")
    def valider(self, request, qs):
        ok = 0
        for d in qs.filter(statut=DemandeInstitution.EN_ATTENTE):
            if creer_institution(d, request.user):
                ok += 1
        self.message_user(request, f"{ok} institution(s) créée(s) ; les demandeurs en sont administrateurs et ont été prévenus.")

    @admin.action(description="Refuser (envoie le « motif du refus » saisi dans la demande)")
    def refuser_action(self, request, qs):
        ok = sum(1 for d in qs.filter(statut=DemandeInstitution.EN_ATTENTE) if refuser(d, d.motif_refus, request.user))
        self.message_user(request, f"{ok} demande(s) refusée(s) ; les demandeurs ont été prévenus.", messages.WARNING)
