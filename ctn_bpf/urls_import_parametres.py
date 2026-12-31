# ctn_bpf/urls_import_parametres.py — import Excel des natures d'opération et des étapes.
# Dans votre urls.py principal :   path('', include('ctn_bpf.urls_import_parametres')),
from django.urls import path
from . import import_etapes_natures

urlpatterns = [
    path('parametres/import-etapes-natures/', import_etapes_natures.importer_etapes_natures, name='import-etapes-natures'),
    path('parametres/import-etapes-natures/modele/', import_etapes_natures.modele_etapes_natures, name='modele-etapes-natures'),
]
