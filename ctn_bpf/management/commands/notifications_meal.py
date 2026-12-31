# ctn_bpf/management/commands/notifications_meal.py
# Contrôles datés des notifications (échéances, retards, relances, escalades, écarts, fiches) + résumés.
# À lancer toutes les 15 minutes (cron, tâche planifiée de l'hébergeur ou Celery beat) :
#   */15 * * * *  cd /chemin/du/projet && python manage.py notifications_meal >> logs/notifications.log 2>&1
# Sans risque de doublon : chaque cas porte une clé, il n'est notifié qu'une fois (puis à chaque relance réglée).
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from ctn_bpf.models import Institution
from ctn_bpf import notifications_meal as moteur


class Command(BaseCommand):
    help = "Envoie les notifications planifiées des opérations et les résumés."

    def add_arguments(self, parser):
        parser.add_argument('--institution', type=int, help="Une seule institution (id).")
        parser.add_argument('--essai', action='store_true', help="Calcule sans rien enregistrer ni envoyer.")
        parser.add_argument('--resumes-maintenant', action='store_true', help="Envoie le résumé et la synthèse sans attendre l'heure.")

    def handle(self, *args, **o):
        if not moteur.INSTALLE:
            self.stderr.write("Les modèles de notification ne sont pas encore migrés (voir modele_notifications.py).")
            return
        institutions = Institution.objects.all()
        if o.get('institution'):
            institutions = institutions.filter(id=o['institution'])
        total = 0
        for inst in institutions:
            try:
                with transaction.atomic():
                    compte = moteur.executer_planifies(inst)
                    mails = moteur.envoyer_resumes(inst, forcer=o.get('resumes_maintenant'))
                    if o.get('essai'):
                        transaction.set_rollback(True)
            except Exception as e:                       # une institution en erreur n'arrête pas les autres
                self.stderr.write(f"{inst} : {e}")
                continue
            n = sum(compte.values())
            total += n
            if n or mails:
                detail = ", ".join(f"{k} {v}" for k, v in sorted(compte.items()) if v)
                self.stdout.write(f"{inst} : {n} notification(s) [{detail}] · {mails} résumé(s)")
        self.stdout.write(self.style.SUCCESS(f"{timezone.localtime():%d/%m/%Y %H:%M} · {total} notification(s){' (essai, rien gardé)' if o.get('essai') else ''}"))
