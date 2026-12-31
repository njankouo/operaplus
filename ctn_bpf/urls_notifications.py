# ctn_bpf/urls_notifications.py — routes des notifications.
# Dans votre urls.py principal, UNE de ces deux façons (pas les deux) :
#   path('', include('ctn_bpf.urls_notifications')),
# ou bien :  from ctn_bpf.urls_notifications import urlpatterns as routes_notifications ; urlpatterns += routes_notifications
from django.urls import path
from . import vues_notifications

urlpatterns = [
    path('notifications/', vues_notifications.centre_notifications, name='notifications'),
    path('notifications/<int:id>/ouvrir/', vues_notifications.ouvrir_notification, name='ouvrir-notification'),
    path('notifications/marquer/', vues_notifications.marquer_notifications, name='marquer-notifications'),
    path('notifications/preferences/', vues_notifications.preferences_notifications, name='preferences-notifications'),
    path('notifications/reglages/', vues_notifications.reglages_notifications, name='reglages-notifications'),
    # « generaux » AVANT « <str:evenement> » : l'ordre compte
    path('notifications/reglages/generaux/', vues_notifications.reglages_generaux_notifications, name='reglages-generaux-notifications'),
    path('notifications/reglages/<str:evenement>/', vues_notifications.enregistrer_regle_notification, name='regle-notification'),
    path('notifications/reglages/<str:evenement>/defaut/', vues_notifications.reinitialiser_regle_notification, name='regle-notification-defaut'),
    path('notifications/reglages/<str:evenement>/test/', vues_notifications.tester_notification, name='regle-notification-test'),
    path('api/notifications/', vues_notifications.api_notifications, name='api-notifications'),
]

urlpatterns_notifications = urlpatterns        # ancien nom, gardé pour compatibilité
