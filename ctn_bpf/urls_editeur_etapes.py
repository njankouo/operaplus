# Éditeur des étapes — à inclure dans ctn_bpf/urls.py :
#     path('', include('ctn_bpf.urls_editeur_etapes')),
from django.urls import path
from . import editeur_etapes as E

urlpatterns = [
    path('etapes/editeur/donnees/', E.donnees_editeur, name='etapes-editeur-donnees'),
    path('etapes/editeur/champ/<int:id>/', E.modifier_champ, name='etapes-editeur-champ'),
    path('etapes/editeur/ordre/', E.reordonner, name='etapes-editeur-ordre'),
    path('etapes/editeur/ajouter/', E.ajouter, name='etapes-editeur-ajouter'),
    path('etapes/editeur/supprimer/<int:id>/', E.supprimer, name='etapes-editeur-supprimer'),
]
