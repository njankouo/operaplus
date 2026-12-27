# -*- coding: utf-8 -*-
"""
Recalcule l'avancement enregistré (déclaré et validé) : opérations → tâches → niveaux → Institution.process / process_valid.

    python manage.py recalculer_avancement                 # toutes les institutions
    python manage.py recalculer_avancement --institution 3 # une seule
    python manage.py recalculer_avancement --essai         # montre ce qui changerait, n'écrit rien

À placer dans ctn_bpf/management/commands/ (avec les deux __init__.py vides).
À lancer une fois juste après la migration décimale, puis quand vous voulez (filet de sécurité).
"""
from django.core.management.base import BaseCommand, CommandError

from ctn_bpf.models import Institution
from ctn_bpf.views import calculer_avancement, recalculer_institution


class Command(BaseCommand):
    help = "Recalcule l'avancement de chaque institution à partir des jalons (et des rapports d'opération déjà validés)."

    def add_arguments(self, parser):
        parser.add_argument('--institution', type=int, help="id de l'institution (par défaut : toutes)")
        parser.add_argument('--essai', action='store_true', help="calcule et affiche, sans rien enregistrer")

    def handle(self, *args, **opts):
        institutions = Institution.objects.all().order_by('id')
        if opts['institution']:
            institutions = institutions.filter(id=opts['institution'])
            if not institutions.exists():
                raise CommandError(f"Institution {opts['institution']} introuvable.")
        for inst in institutions:
            nom = getattr(inst, 'sigle', None) or getattr(inst, 'nom', None) or inst.id
            if opts['essai']:
                d = calculer_avancement(inst, valide=False)['total']
                v = calculer_avancement(inst, valide=True)['total']
                self.stdout.write(f"[essai] {nom} : déclaré {inst.process} → {d:.2f} · validé {inst.process_valid:.2f} → {v:.2f}")
                continue
            r = recalculer_institution(inst)
            self.stdout.write(self.style.SUCCESS(
                f"{nom} : {r['operations']} opérations, {r['entites']} entités · "
                f"déclaré {r['avant'][0]} → {r['apres'][0]} · validé {r['avant'][1]:.2f} → {r['apres'][1]:.2f}"))
