# =====================================================================================================
#  save_jalons — vue qui enregistre UNIQUEMENT les jalons d'une opération existante.
#  Fichier autonome : ctn_bpf/vue_save_jalons.py (avec suivi_jalons.py dans ctn_bpf/).
#
#  Adresse, dans urls.py :
#      from .vue_save_jalons import save_jalons
#      path('save_jalons/', save_jalons, name='save_jalons')
#
#  Champs reçus (POST) :
#    operation      identifiant de l'opération (obligatoire)
#    frequence      « hebdomadaire », « mensuelle »…, ou un nombre de jours ; sinon celle de l'opération
#    forme          lineaire (défaut) · lent_au_debut · rapide_au_debut · en_s
#    jours_ouvres   « on » pour éviter les samedis et dimanches
#    date_jalon / taux_jalon   (listes, facultatif) : plan saisi à la main au lieu du calcul automatique
#
#  Règles :
#    · Première fois : le plan est créé (version 1).
#    · Opération qui a déjà des jalons : les jalons passés ou déjà saisis sont gardés,
#      les jalons futurs sont remplacés par une nouvelle version (jamais supprimés).
#    · Tout ou rien : en cas d'erreur, aucun jalon n'est modifié.
# =====================================================================================================
import datetime

from django.contrib import messages as dj_messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect

from .models import JalonOperation, Operation
from .suivi_jalons import (JalonsInvalides, creer_jalons, planifier, replanifier, verifier_jalons_manuels)


def enregistrer_jalons_operation(operation, institution, frequence=None, forme='lineaire', jours_ouvres=False,
                                 jalons_manuels=None, aujourd_hui=None):
    """Procédure réutilisable : crée (ou remplace) les jalons d'une opération. Renvoie la liste créée."""
    aujourd_hui = aujourd_hui or datetime.date.today()
    debut, echeance = operation.date_debut, operation.date_echeance
    if not echeance:
        raise JalonsInvalides("L'opération n'a pas d'échéance : renseignez-la avant de planifier les jalons.")
    frequence = (frequence or operation.frequence or 'unique')

    with transaction.atomic():
        existants = JalonOperation.objects.select_for_update().filter(operation=operation, actif=True)

        if jalons_manuels:                                    # plan saisi à la main
            plan = verifier_jalons_manuels(debut, echeance, jalons_manuels)
            figes = existants.filter(taux_realise__isnull=False)
            if figes.exists():
                raise JalonsInvalides("Des avancements sont déjà saisis sur ces jalons : modifiez le plan par une replanification, pas par une saisie manuelle complète.")
            version = (JalonOperation.objects.filter(operation=operation).order_by('-version_plan').values_list('version_plan', flat=True).first() or 0) + 1
            existants.update(actif=False)
            return creer_jalons(operation, plan, institution, operation.personnel, version=version)

        if not existants.exists():                            # première planification
            plan = planifier(debut, echeance, frequence, forme=forme, jours_ouvres=jours_ouvres)
            return creer_jalons(operation, plan, institution, operation.personnel, version=1)

        # déjà planifiée : on garde le passé et le saisi, on remplace le futur
        return replanifier(operation, debut, echeance, aujourd_hui, frequence, forme=forme,
                           institution=institution, personnel=operation.personnel, jours_ouvres=jours_ouvres)


def save_jalons(request):
    is_ajax = request.headers.get('Accept') == 'application/json'
    # ce fichier n'est pas surveillé par la garde de cloisonnement : on vérifie la connexion ici
    if not request.user.is_authenticated:
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': 'Connexion requise.'}, status=401)
        return redirect('/log_account/')

    from .views import basis              # importé ici pour éviter une boucle d'imports avec views.py
    context = basis(request)
    actual_institution = context.get('actual_institution')

    def repondre(ok, message, statut=200, **extra):
        if is_ajax:
            return JsonResponse({'status': 'success' if ok else 'error', 'message': message, **extra}, status=statut)
        (dj_messages.success if ok else dj_messages.error)(request, message)
        return redirect(request.META.get('HTTP_REFERER', '/'))

    if request.method != 'POST':
        return repondre(False, "Envoyez le formulaire pour enregistrer les jalons.", 405)

    operation_id = (request.POST.get('operation') or '').strip()
    if not operation_id.isdigit():
        return repondre(False, "Opération non précisée.", 400)
    operation = Operation.objects.filter(id=int(operation_id)).first()
    # cloisonnement : l'opération doit être celle de l'institution active (sauf superutilisateur)
    if operation is None or (not request.user.is_superuser and operation.m_institution_id != getattr(actual_institution, 'id', None)):
        return repondre(False, "Opération introuvable.", 404)

    manuels = None
    dates, taux = request.POST.getlist('date_jalon'), request.POST.getlist('taux_jalon')
    if any(d.strip() for d in dates):
        if len(dates) != len(taux):
            return repondre(False, "Chaque jalon saisi doit avoir une date et un taux.", 400)
        manuels = [(d, t) for d, t in zip(dates, taux) if d.strip()]

    try:
        jalons = enregistrer_jalons_operation(
            operation, actual_institution,
            frequence=request.POST.get('frequence', '').strip() or None,
            forme=request.POST.get('forme', '').strip() or 'lineaire',
            jours_ouvres=request.POST.get('jours_ouvres') == 'on',
            jalons_manuels=manuels,
        )
    except JalonsInvalides as e:
        return repondre(False, str(e), 400)

    detail = [{'date': j.date_delais.isoformat(), 'taux': str(j.taux_planifiee)} for j in jalons]
    return repondre(True, f"{len(jalons)} jalon(s) enregistré(s) pour « {operation.nom} ».", jalons=detail)
