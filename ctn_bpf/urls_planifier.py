from django.urls import path

from . import planifier_taches

urlpatterns = [
    path('planifier/', planifier_taches.planifier_taches, name='planifier-taches'),
    path('planifier/jalons/<int:tache_id>/', planifier_taches.planifier_jalons, name='planifier-jalons'),
    path('planifier/etapes/<int:tache_id>/', planifier_taches.planifier_etapes, name='planifier-etapes'),
]
