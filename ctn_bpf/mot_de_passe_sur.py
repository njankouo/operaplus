# =====================================================================================================
#  ctn_bpf/mot_de_passe_sur.py — MOT DE PASSE OUBLIÉ, version sécurisée (module à part)
#  recup_password · verify_otp · set_new_password · save_password
#  Ces fonctions REMPLACENT les doublons de views.py grâce aux 3 lignes à coller à la FIN de views.py.
#  Réponse neutre (on ne révèle pas qui est inscrit), 5 essais maximum, page du nouveau mot de passe
#  seulement après un code validé, connexion automatique puis /institution/.
# =====================================================================================================
import os
import time
from functools import lru_cache

from django.conf import settings
from django.contrib import messages as dj_messages
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.shortcuts import redirect, render


@lru_cache(maxsize=None)
def _gabarit(nom):
    """Retrouve le chemin réel d'un gabarit (ex. 'new_password.html') dans vos dossiers de templates,
    pour ne pas avoir à deviner le sous-dossier. Renvoie une liste de candidats (Django prend le 1er qui existe)."""
    from django.template import engines
    from django.template.utils import get_app_template_dirs
    trouves = []
    for moteur in engines.all():
        dossiers = list(getattr(moteur.engine, 'dirs', []) or [])
        if getattr(moteur.engine, 'app_dirs', False):
            dossiers += list(get_app_template_dirs('templates'))
        for dossier in dossiers:
            dossier = os.path.abspath(str(dossier))
            for racine, _, fichiers in os.walk(dossier):
                if nom in fichiers:
                    trouves.append(os.path.relpath(os.path.join(racine, nom), dossier).replace(os.sep, '/'))
    trouves.sort(key=lambda c: (c.count('/'), c))
    return [nom] + [c for c in trouves if c != nom]


def recup_password(request):
    import difflib
    import logging
    import secrets
    import socket
    from django.core.cache import cache
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    gabarit = _gabarit('recup_password.html')
    if request.method != "POST":
        return render(request, gabarit)

    email = (request.POST.get('email') or '').strip().lower()
    ctx = {'valeur_email': email}

    def alerte(titre, texte, status=400, correction=None):
        ctx['alerte'] = {'titre': titre, 'texte': texte, 'correction': correction}
        return render(request, gabarit, ctx, status=status)

    ip = (request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', ''))
    cle_ip = f"recup-ip:{ip}"
    if cache.get(cle_ip, 0) >= 10:
        return alerte("Trop de demandes", "Plus de 10 demandes en une heure depuis cette connexion. Patientez une heure avant de réessayer.", 429)
    cache.set(cle_ip, cache.get(cle_ip, 0) + 1, 3600)

    # --- erreurs qui ne révèlent rien sur les comptes ---
    if not email:
        return alerte("Adresse manquante", "Saisissez l'adresse e-mail de votre compte.")
    try:
        validate_email(email)
    except ValidationError:
        return alerte("Adresse invalide", f"« {email} » n'est pas une adresse e-mail valide. Exemple attendu : prenom.nom@organisation.org")

    nom, domaine = email.rsplit('@', 1)
    connus = ['gmail.com', 'yahoo.fr', 'yahoo.com', 'hotmail.com', 'hotmail.fr', 'outlook.com', 'outlook.fr', 'live.fr', 'icloud.com']
    if domaine not in connus:
        proche = difflib.get_close_matches(domaine, connus, n=1, cutoff=0.8)
        if proche:
            return alerte("Faute de frappe probable", f"Le domaine « {domaine} » ressemble à « {proche[0]} ». "
                          f"Vouliez-vous écrire {nom}@{proche[0]} ?", correction=f"{nom}@{proche[0]}")
        try:
            socket.getaddrinfo(domaine, None)
        except socket.gaierror as e:
            if e.errno in (getattr(socket, 'EAI_NONAME', -2), getattr(socket, 'EAI_NODATA', -5)):   # domaine réellement inconnu
                return alerte("Domaine inexistant", f"Le domaine « {domaine} » n'existe pas : cette adresse ne peut pas recevoir d'e-mail. Vérifiez l'orthographe.")
        except Exception:
            pass                                                   # panne DNS du serveur : on ne bloque personne

    expediteur = (getattr(settings, 'DEFAULT_FROM_EMAIL', '') or getattr(settings, 'EMAIL_HOST_USER', '') or '').strip()
    if not expediteur:
        return alerte("Envoi d'e-mails non configuré", "Le serveur ne peut pas envoyer d'e-mails pour le moment. Prévenez l'administrateur de la plateforme.", 503)

    cle_adr = f"recup-adr:{email}"                                  # compté pour toute adresse, inscrite ou non
    if cache.get(cle_adr, 0) >= 3:
        return alerte("Trop de demandes pour cette adresse", "3 demandes ont déjà été faites pour cette adresse dans l'heure. "
                      "Utilisez le dernier code reçu (pensez aux courriers indésirables), ou patientez une heure.", 429)
    cache.set(cle_adr, cache.get(cle_adr, 0) + 1, 3600)

    # --- même suite, que l'adresse ait un compte ou non ---
    for k in ('reset_otp', 'reset_ok', 'otp_essais'):
        request.session.pop(k, None)
    request.session['reset_email'] = email
    request.session['otp_timestamp'] = time.time()
    request.session['otp_essais'] = 0
    cache.delete(f"otp-essais:{email}")        # nouveau code = nouveau compteur (les demandes restent limitées à 3 par heure)

    if User.objects.filter(email__iexact=email, is_active=True).exists():
        otp_code = 100000 + secrets.randbelow(900000)
        try:
            send_mail("OperaPlus — votre code de récupération",
                      f"Bonjour,\n\nVotre code de réinitialisation OperaPlus est : {otp_code}\n\nIl est valable 5 minutes. "
                      f"Si vous n'avez rien demandé, ignorez ce message : votre mot de passe actuel reste valable.\n\nL'équipe OperaPlus",
                      expediteur, [email], fail_silently=False)
            request.session['reset_otp'] = otp_code
        except Exception:
            logging.getLogger('operaplus').exception("Code de récupération non envoyé à %s", email)   # cause précise : journaux du serveur
            return alerte("Service d'e-mail indisponible", "Le code n'a pas pu être envoyé pour le moment. Réessayez dans quelques minutes.", 503)

    dj_messages.success(request, "Si un compte existe pour cette adresse, un code vient d'y être envoyé.")
    return redirect('/verify_otp_page/')


def verify_otp(request):
    from django.utils.crypto import constant_time_compare

    email = request.session.get('reset_email')
    otp_time = request.session.get('otp_timestamp')
    session_otp = request.session.get('reset_otp')                 # absent si l'adresse n'a pas de compte : aucun code ne marchera
    duree_validite = 300

    if not email or not otp_time:
        dj_messages.error(request, "Session expirée. Veuillez redemander un code.")
        return redirect('/recup_password/')

    reste = int(duree_validite - (time.time() - otp_time))
    if reste <= 0:
        for k in ('reset_otp', 'otp_timestamp', 'otp_essais', 'reset_ok'):
            request.session.pop(k, None)
        dj_messages.error(request, "Le code a expiré (5 minutes). Demandez-en un nouveau.")
        return redirect('/recup_password/')

    nom, _, dom = email.partition('@')
    contexte = {'reste': reste, 'email_masque': nom[:1] + '•' * max(len(nom) - 2, 1) + nom[-1:] + '@' + dom}

    if request.method == "POST":
        from django.core.cache import cache
        # Le compteur est AUSSI gardé dans le cache : si la page plante ou si la session n'est pas
        # enregistrée, les essais comptent quand même (sinon on pourrait essayer sans limite).
        cle_essais = f"otp-essais:{email}"
        essais = max(request.session.get('otp_essais', 0), cache.get(cle_essais, 0)) + 1
        cache.set(cle_essais, essais, duree_validite + 60)
        request.session['otp_essais'] = essais
        user_otp = ''.join(ch for ch in (request.POST.get('otp') or '') if ch.isdigit())

        if session_otp and len(user_otp) == 6 and constant_time_compare(user_otp, str(session_otp)):
            for k in ('reset_otp', 'otp_timestamp', 'otp_essais'):
                request.session.pop(k, None)
            cache.delete(cle_essais)
            request.session['reset_ok'] = time.time()
            request.session.cycle_key()
            return redirect('/new-password/')

        if essais >= 5:
            for k in ('reset_otp', 'otp_timestamp', 'otp_essais', 'reset_ok'):
                request.session.pop(k, None)
            dj_messages.error(request, "Trop d'essais. Par sécurité, demandez un nouveau code.")
            return redirect('/recup_password/')
        restants = 5 - essais
        contexte['erreur_code'] = f"Code incorrect. Encore {restants} essai{'s' if restants > 1 else ''}."

    return render(request, _gabarit('verify_otp.html'), contexte)


def _changer_mot_de_passe(request, gabarit):
    """Commun à set_new_password et save_password : exige un code validé il y a moins de 10 minutes,
    change le mot de passe, CONNECTE la personne et l'envoie sur /institution/."""
    import logging
    from django.contrib.auth import login as connecter
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    from django.db.models import F

    ok, email = request.session.get('reset_ok'), request.session.get('reset_email')
    comptes = list(User.objects.filter(email__iexact=email, is_active=True)) if email else []
    if not ok or not comptes or time.time() - ok > 600:
        for k in ('reset_ok', 'reset_otp', 'otp_timestamp', 'otp_essais'):
            request.session.pop(k, None)
        dj_messages.error(request, "Validez d'abord le code reçu par e-mail.")
        return redirect('/recup_password/')

    nom, _, dom = email.partition('@')
    contexte = {'email_masque': nom[:1] + '•' * max(len(nom) - 2, 1) + nom[-1:] + '@' + dom}
    if request.method != "POST":
        return render(request, gabarit, contexte)

    password = request.POST.get('password') or ''
    confirmation = request.POST.get('confirm_password') or request.POST.get('retyppassword') or ''
    if password != confirmation:                                    # toutes les erreurs sont signalées en même temps
        contexte['erreur_confirmation'] = "Les deux mots de passe ne sont pas identiques."
    try:
        validate_password(password, user=comptes[0])
    except ValidationError as e:
        contexte['erreur_mot_de_passe'] = ' '.join(e.messages)
    if 'erreur_confirmation' in contexte or 'erreur_mot_de_passe' in contexte:
        return render(request, gabarit, contexte, status=400)

    for u in comptes:                                              # tous les comptes actifs de cette boîte e-mail
        u.set_password(password)
        u.save(update_fields=['password'])

    # compte à ouvrir : comme à la connexion, d'abord celui rattaché à une institution
    compte = (User.objects.filter(id__in=[u.id for u in comptes])
              .order_by(F('personnel__actual_institution').desc(nulls_last=True), F('personnel').desc(nulls_last=True), '-last_login', '-id')
              .first())
    for k in ('reset_ok', 'reset_email', 'reset_otp', 'otp_timestamp', 'otp_essais'):
        request.session.pop(k, None)
    connecter(request, compte, backend='django.contrib.auth.backends.ModelBackend')   # nouvelle session (clé renouvelée)

    expediteur = (getattr(settings, 'DEFAULT_FROM_EMAIL', '') or getattr(settings, 'EMAIL_HOST_USER', '') or '').strip()
    if expediteur:
        try:
            send_mail("OperaPlus — votre mot de passe a été modifié",
                      "Bonjour,\n\nLe mot de passe de votre compte OperaPlus vient d'être modifié.\n\n"
                      "Si c'est vous, il n'y a rien à faire. Sinon, utilisez immédiatement « Mot de passe oublié » "
                      "et prévenez l'administrateur de votre institution.\n\nL'équipe OperaPlus",
                      expediteur, [compte.email], fail_silently=False)
        except Exception:
            logging.getLogger('operaplus').exception("Alerte « mot de passe modifié » non envoyée à %s", compte.email)

    dj_messages.success(request, "Mot de passe modifié : vous êtes connecté.")
    return redirect('/institution/')


GABARIT_NOUVEAU_MDP = 'new_password.html'   # retrouvé automatiquement dans vos dossiers de gabarits


def set_new_password(request):
    return _changer_mot_de_passe(request, _gabarit(GABARIT_NOUVEAU_MDP))


def save_password(request):
    return _changer_mot_de_passe(request, _gabarit(GABARIT_NOUVEAU_MDP))
