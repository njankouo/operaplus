"""
Recopie les étapes enregistrées dans IndicateurValeur (operation + etape) vers la table EtapeOperation.

À lancer ENTRE les deux migrations (quand les deux tables existent encore) :
    python manage.py transferer_etapes --essai      # montre ce qui serait fait, n'écrit rien
    python manage.py transferer_etapes              # recopie (idempotent : relancer ne duplique rien)
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from ctn_bpf.models import IndicateurValeur, EtapeOperation, EvenementEtape


class Command(BaseCommand):
    help = "Recopie les étapes d'opérations d'IndicateurValeur vers EtapeOperation."

    def add_arguments(self, parser):
        parser.add_argument('--essai', action='store_true', help="n'écrit rien, affiche seulement le bilan")

    def handle(self, *args, essai=False, **kw):
        champs = {f.name for f in IndicateurValeur._meta.get_fields()}
        if not {'operation', 'etape'} <= champs:
            self.stdout.write(self.style.WARNING("IndicateurValeur n'a plus les champs operation/etape : rien à transférer "
                                                 "(la 2e migration est déjà passée)."))
            return
        lignes = (IndicateurValeur.objects.filter(operation__isnull=False, etape__isnull=False)
                  .select_related('operation', 'etape').order_by('operation_id', 'date_enregistrement', 'id'))
        crees = deja = ignores = 0
        ordre, debut = {}, {}
        with transaction.atomic():
            for iv in lignes:
                op = iv.operation
                if EtapeOperation.objects.filter(operation=op, etape=iv.etape).exists():
                    deja += 1
                    continue
                fin = iv.date_enregistrement.date() if hasattr(iv.date_enregistrement, 'date') else iv.date_enregistrement
                fin = fin or op.date_echeance
                if fin is None:
                    ignores += 1
                    continue
                ordre[op.id] = ordre.get(op.id, 0) + 1
                statut = (EtapeOperation.VALIDEE if iv.etat_validation else
                          EtapeOperation.REALISEE if iv.etat else EtapeOperation.A_FAIRE)
                if not essai:
                    eo = EtapeOperation.objects.create(
                        operation=op, etape=iv.etape, institution=iv.institution or op.m_institution, ordre=ordre[op.id],
                        intitule=(iv.etape.intitule or iv.nom or f"Étape {ordre[op.id]}")[:255],
                        progression_prevue=min(max(iv.valeur or 0, 0), 100), duree_prevue=iv.duree if (iv.duree or 0) > 0 else None,
                        date_debut_prevue=debut.get(op.id) or op.date_debut, date_fin_prevue=fin,
                        responsable=iv.personnel or op.personnel, statut=statut, commentaire=iv.commentaire or '')
                    EvenementEtape.objects.create(etape_operation=eo, action='creation', statut_apres=statut,
                                                  commentaire="Repris de l'ancien enregistrement (IndicateurValeur).")
                debut[op.id] = fin
                crees += 1
            if essai:
                transaction.set_rollback(True)
        verbe = "seraient créées" if essai else "créées"
        self.stdout.write(self.style.SUCCESS(f"{crees} étape(s) {verbe} · {deja} déjà présente(s) · {ignores} sans date de fin (ignorées)."))
        if not essai and crees:
            self.stdout.write("Vérifiez quelques opérations, puis passez à la 2e migration (suppression des anciens champs).")
