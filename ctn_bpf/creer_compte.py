"""
Création de compte OPERAPLUS (page publique) — module ajouté, rien d'existant modifié.

Parcours : la personne crée son compte -> elle est connectée -> elle arrive sur /sans-institution/
où elle demande l'accès à son institution. Un administrateur valide : aucune donnée d'institution
n'est ouverte à l'inscription (fail closed).

À brancher :
  1. Copier ce fichier à côté de views.py (ctn_bpf/creer_compte.py).
  2. urls.py :  from . import creer_compte
                path('creer-compte/', creer_compte.creer_compte, name='creer_compte'),
  3. Copier creer_compte.html dans le dossier des gabarits (à côté de presentation.html).
"""
import gettext
import secrets

import pycountry
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Personnel

GABARIT = 'creer_compte.html'
APRES_INSCRIPTION = '/sans-institution/'
TENTATIVES_PAR_HEURE = 20


def _liste_pays():
    """[(code, nom en français)] triés ; repli sur les noms anglais si la traduction manque."""
    try:
        fr = gettext.translation('iso3166-1', pycountry.LOCALES_DIR, languages=['fr']).gettext
    except Exception:
        fr = lambda s: s
    return sorted(((p.alpha_2, fr(p.name)) for p in pycountry.countries), key=lambda x: x[1].lower())


PAYS = _liste_pays()
CODES_PAYS = {c for c, _ in PAYS}


def _ip(request):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (fwd.split(',')[0].strip() if fwd else '') or request.META.get('REMOTE_ADDR', '')


def _identifiant_libre(User):
    while True:
        nom = f"user_{secrets.token_hex(4)}"
        if not User.objects.filter(username=nom).exists():
            return nom


@require_http_methods(['GET', 'POST'])
def creer_compte(request):
    if request.user.is_authenticated:
        return redirect('/institution/')

    User = get_user_model()
    ctx = {'pays': PAYS, 'valeurs': {}, 'erreurs': {}}
    if request.method == 'GET':
        return render(request, GABARIT, ctx)

    p = request.POST
    v = {k: (p.get(k) or '').strip() for k in ('prenom', 'nom', 'sexe', 'email', 'tel', 'fonction', 'pays')}
    v['email'] = v['email'].lower()
    ctx['valeurs'] = v
    err = ctx['erreurs']

    if p.get('site_web'):                                   # champ piège invisible : rempli = robot
        return redirect('/')

    cle = f"creer-compte:{_ip(request)}"
    essais = cache.get(cle, 0)
    if essais >= TENTATIVES_PAR_HEURE:
        err['general'] = "Trop de tentatives depuis cette connexion. Réessayez dans une heure."
        return render(request, GABARIT, ctx, status=429)
    cache.set(cle, essais + 1, 3600)

    if not v['prenom']:
        err['prenom'] = "Indiquez votre prénom."
    if not v['nom']:
        err['nom'] = "Indiquez votre nom."
    if v['sexe'] not in ('H', 'F'):
        err['sexe'] = "Choisissez une option."
    try:
        validate_email(v['email'])
    except ValidationError:
        err['email'] = "Cette adresse e-mail n'est pas valide."
    else:
        if User.objects.filter(email__iexact=v['email']).exists() or Personnel.objects.filter(mail__iexact=v['email']).exists():
            err['email'] = "Un compte existe déjà avec cette adresse. Connectez-vous, ou utilisez « Mot de passe oublié »."
    if v['tel'] and sum(ch.isdigit() for ch in v['tel']) < 8:
        err['tel'] = "Numéro trop court : indiquez l'indicatif du pays."
    if not v['fonction']:
        err['fonction'] = "Indiquez votre fonction."
    if v['pays'] not in CODES_PAYS:
        err['pays'] = "Choisissez votre pays."

    mdp, mdp2 = p.get('mot_de_passe') or '', p.get('confirmation') or ''
    if mdp != mdp2:
        err['confirmation'] = "Les deux mots de passe ne sont pas identiques."
    try:
        validate_password(mdp, user=User(username='', email=v['email'], first_name=v['prenom'], last_name=v['nom']))
    except ValidationError as e:
        err['mot_de_passe'] = ' '.join(e.messages)
    if p.get('accord') != 'on':
        err['accord'] = "Cochez cette case pour continuer."

    if err:
        return render(request, GABARIT, ctx, status=400)

    with transaction.atomic():
        user = User.objects.create_user(username=_identifiant_libre(User), email=v['email'], password=mdp,
                                        first_name=v['prenom'], last_name=v['nom'])
        Personnel.objects.create(bd_user=user, nom=v['nom'], prenom=v['prenom'], mail=v['email'], tel=v['tel'] or None,
                                 sexe=v['sexe'], fonction=v['fonction'], country=v['pays'],
                                 date_enregistrement=timezone.localdate())

    cache.delete(cle)
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    messages.success(request, f"Bienvenue {v['prenom']} ! Dernière étape : demandez l'accès à votre institution.")
    return redirect(APRES_INSCRIPTION)
