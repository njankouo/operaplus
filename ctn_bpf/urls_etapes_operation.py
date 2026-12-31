# Circuit des étapes d'une opération — à inclure dans ctn_bpf/urls.py :
#     path('', include('ctn_bpf.urls_etapes_operation')),
from django.urls import path
from . import views

urlpatterns = [
    path('etapes-operation/<int:id>/action/', views.action_etape_operation, name='action-etape-operation'),
]
