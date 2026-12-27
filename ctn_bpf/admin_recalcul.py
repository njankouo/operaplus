# =====================================================================================================
#  À AJOUTER dans ctn_bpf/admin.py : action « Recalculer l'avancement » sur la liste des institutions.
#  Si Institution est déjà enregistrée avec un ModelAdmin, ajoutez seulement la fonction et
#  « actions = [recalculer_avancement] » dans sa classe (ne l'enregistrez pas deux fois).
# =====================================================================================================
from django.contrib import admin, messages

from .models import Institution
from .views import recalculer_institution


@admin.action(description="Recalculer l'avancement (opérations → niveaux → institution)")
def recalculer_avancement(modeladmin, request, queryset):
    for inst in queryset:
        r = recalculer_institution(inst)
        modeladmin.message_user(
            request, f"{inst} : {r['operations']} opérations, {r['entites']} entités · validé "
                     f"{r['avant'][1]:.2f} % → {r['apres'][1]:.2f} %", messages.SUCCESS)


# Cas 1 — Institution n'est pas encore dans l'admin :
# @admin.register(Institution)
# class InstitutionAdmin(admin.ModelAdmin):
#     actions = [recalculer_avancement]
#
# Cas 2 — elle y est déjà : ajoutez « actions = [recalculer_avancement] » à sa classe existante.
