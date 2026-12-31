"""
Recopie sur chaque étape l'accountable de son opération (à lancer une fois après la migration qui ajoute le champ).
    python manage.py synchroniser_accountable_etapes
Ensuite, c'est automatique : à chaque enregistrement d'une étape et à chaque changement d'accountable d'une opération.
"""
from django.core.management.base import BaseCommand
from django.db.models import F, OuterRef, Subquery

from ctn_bpf.models import EtapeOperation, Operation


class Command(BaseCommand):
    help = "Aligne l'accountable de chaque étape sur celui de son opération."

    def handle(self, *args, **kw):
        n = (EtapeOperation.objects
             .exclude(accountable_id=F('operation__accountable_id'))
             .update(accountable_id=Subquery(Operation.objects.filter(id=OuterRef('operation_id')).values('accountable_id')[:1])))
        n += EtapeOperation.objects.filter(accountable__isnull=False, operation__accountable__isnull=True).update(accountable=None)
        self.stdout.write(self.style.SUCCESS(f"{n} étape(s) réalignée(s) sur l'accountable de leur opération."))
