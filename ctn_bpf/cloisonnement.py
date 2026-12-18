"""
Garde de cloisonnement entre institutions (middleware, module ajouté).

Pour chaque requête qui vise une vue d'OperaPlus (ctn_bpf.views, views_iso, forms_views, views0) :
  1. Vues désactivées (restorepass, verify_code, message) : redirigées, jamais exécutées.
  2. Connexion obligatoire, sauf pour les VUES_PUBLIQUES listées (+ VUES_PUBLIQUES_EN_PLUS, dont la page d'accueil).
     Les visiteurs non connectés sont envoyés sur PAGE_CONNEXION (/log_account/), jamais sur l'écran OAuth.
  3. Objet désigné dans l'adresse (…/<id>/) : il doit appartenir à l'une des institutions de la personne,
     sinon « page introuvable » (404 : on ne confirme même pas qu'il existe).
  4. Vues qui modifient des données sur un simple lien (GET), et vues sans protection CSRF :
     refusées si la demande vient d'un autre site (lien piégé, formulaire caché).
Les autres applications (site vitrine, collecte, archivage, PWA, API REST, GraphQL) ne sont pas concernées.
Les superutilisateurs ne sont pas limités par le point 3.

Brancher dans settings.py, MIDDLEWARE, juste APRÈS AuthenticationMiddleware :
    'ctn_bpf.cloisonnement.GardeInstitutionMiddleware',
Journal : logger « operaplus.securite » (chaque refus y est noté : qui, quoi, pourquoi).
"""
import logging
from urllib.parse import urlencode, urlparse

from django.apps import apps
from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponseRedirect, JsonResponse

from .tables_cloisonnement import MODIFIENT_SUR_GET, OBJETS, SANS_CSRF, VUES_PUBLIQUES

journal = logging.getLogger('operaplus.securite')

MODULES_PROTEGES = {'ctn_bpf.views', 'ctn_bpf.views_iso', 'ctn_bpf.forms_views', 'ctn_bpf.views0'}

# Pages ouvertes à tous EN PLUS de la liste générée (VUES_PUBLIQUES) :
#   « index » = la page d'accueil « / » : elle montre elle-même la présentation aux visiteurs
#   et le tableau de bord aux personnes connectées.
# Pour en ajouter d'autres sans toucher à ce fichier, dans settings.py :
#   OPERAPLUS_VUES_PUBLIQUES = ['tarifs', 'contact']
VUES_PUBLIQUES_EN_PLUS = {'index'} | set(getattr(settings, 'OPERAPLUS_VUES_PUBLIQUES', ()))

# Page de connexion d'OperaPlus. Volontairement PAS settings.LOGIN_URL : celui-ci peut valoir
# « /accounts/login/ » (django-allauth, connexion OAuth), qui n'est pas la connexion de la plateforme.
PAGE_CONNEXION = getattr(settings, 'OPERAPLUS_LOGIN_URL', '/log_account/')
VUES_DESACTIVEES = {                       # failles connues : on ne les exécute plus
    'restorepass': '/recup_password/',     # changeait le mot de passe de n'importe qui avec la seule adresse e-mail
    'verify_code': '/recup_password/',     # ancien parcours de récupération
    'message': '/',                        # identifiants Gmail écrits en clair dans le code
}


def _nom_vue(view_func):
    cible = getattr(view_func, 'view_class', None) or getattr(view_func, 'cls', None) or view_func
    return getattr(cible, '__name__', ''), getattr(cible, '__module__', '') or getattr(view_func, '__module__', '')


def _est_api(view_func):
    """Vues DRF / GraphQL : elles authentifient elles-mêmes (jetons) — traitées par api_securisee."""
    return hasattr(view_func, 'cls') or getattr(getattr(view_func, 'view_class', None), '__name__', '') == 'GraphQLView'


def _veut_json(request):
    return (request.headers.get('x-requested-with') == 'XMLHttpRequest'
            or 'application/json' in request.headers.get('accept', '')
            or request.content_type == 'application/json')


def _institutions_de(request):
    """Institutions auxquelles appartient la personne connectée (mise en cache pour la requête)."""
    if hasattr(request, '_gx_institutions'):
        return request._gx_institutions
    ids = set()
    Personnel = apps.get_model('ctn_bpf', 'Personnel')
    perso = Personnel.objects.filter(bd_user=request.user).values('id', 'actual_institution_id').first()
    if perso:
        if perso['actual_institution_id']:
            ids.add(perso['actual_institution_id'])
        PF = apps.get_model('ctn_bpf', 'Personnel_Function')
        ids.update(i for i in PF.objects.filter(m_personnel_id=perso['id']).values_list('m_institution_id', flat=True) if i)
    request._gx_institutions = ids
    request._gx_personnel_id = perso['id'] if perso else None
    return ids


def _institutions_objet(modele, champ, valeur, chaines):
    """Institutions de l'objet visé ; None s'il n'existe pas (la vue renverra elle-même son erreur)."""
    Modele = apps.get_model('ctn_bpf', modele)
    qs = Modele.objects.filter(**{champ: valeur})
    if not qs.exists():
        return None
    if chaines == '__personnel__':
        ids = set()
        for p in qs.values('id', 'actual_institution_id'):
            if p['actual_institution_id']:
                ids.add(p['actual_institution_id'])
            PF = apps.get_model('ctn_bpf', 'Personnel_Function')
            ids.update(i for i in PF.objects.filter(m_personnel_id=p['id']).values_list('m_institution_id', flat=True) if i)
            PS = apps.get_model('ctn_bpf', 'Personnel_Structure')
            ids.update(i for i in PS.objects.filter(m_personnel_id=p['id']).values_list('m_structure__institution_id', flat=True) if i)
        return ids
    ids = set()
    for ch in chaines:
        ids.update(i for i in qs.values_list(ch, flat=True) if i)
    return ids


def _meme_site(request):
    sfs = request.headers.get('sec-fetch-site')
    if sfs:
        return sfs in ('same-origin', 'none')            # « none » : adresse tapée ou favori
    ref = request.headers.get('referer')
    return bool(ref) and urlparse(ref).netloc == request.get_host()


class GardeInstitutionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def _refus(self, request, nom, raison, statut):
        journal.warning("Refus %s : %s %s — vue %s — compte %s — IP %s", raison, request.method, request.path, nom,
                        getattr(request.user, 'pk', None), request.META.get('REMOTE_ADDR'))

    def process_view(self, request, view_func, view_args, view_kwargs):
        nom, module = _nom_vue(view_func)
        if module not in MODULES_PROTEGES or _est_api(view_func):
            return None

        # 1. vues désactivées
        if nom in VUES_DESACTIVEES:
            self._refus(request, nom, 'vue désactivée', 410)
            return HttpResponseRedirect(VUES_DESACTIVEES[nom])

        # 4. demandes venues d'un autre site
        if (nom in MODIFIENT_SUR_GET and request.method == 'GET') or (nom in SANS_CSRF and request.method == 'POST'):
            if not _meme_site(request):
                self._refus(request, nom, 'demande venue d\'un autre site', 403)
                msg = "Action refusée : cette demande vient d'un autre site. Ouvrez OperaPlus et refaites l'action depuis la plateforme."
                return JsonResponse({'erreur': msg}, status=403) if _veut_json(request) else HttpResponse(msg, status=403, content_type='text/plain; charset=utf-8')

        if nom in VUES_PUBLIQUES or nom in VUES_PUBLIQUES_EN_PLUS:
            return None

        # 2. connexion obligatoire
        if not request.user.is_authenticated:
            if _veut_json(request) or request.method != 'GET':
                return JsonResponse({'erreur': 'Connexion requise.'}, status=401)
            return HttpResponseRedirect(f"{PAGE_CONNEXION}?{urlencode({'next': request.get_full_path()})}")

        # 3. objet d'une autre institution
        if request.user.is_superuser:
            return None
        regles = OBJETS.get(nom)
        if regles:
            mes_inst = _institutions_de(request)
            for param, (modele, champ, chaines) in regles.items():
                valeur = view_kwargs.get(param)
                if valeur in (None, '', 0, '0', -1, '-1'):
                    continue
                try:
                    siennes = _institutions_objet(modele, champ, valeur, chaines)
                except (ValueError, TypeError, LookupError):
                    continue
                if siennes is None or not siennes:               # objet absent, ou commun à toute la plateforme
                    continue
                if modele == 'Personnel' and request._gx_personnel_id is not None and \
                        apps.get_model('ctn_bpf', 'Personnel').objects.filter(**{champ: valeur}, id=request._gx_personnel_id).exists():
                    continue                                     # sa propre fiche
                if not (siennes & mes_inst):
                    self._refus(request, nom, f'{modele} {champ}={valeur} d\'une autre institution', 404)
                    if _veut_json(request):
                        return JsonResponse({'erreur': 'Introuvable.'}, status=404)
                    raise Http404("Introuvable")
        return None