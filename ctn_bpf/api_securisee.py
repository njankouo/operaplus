"""
API REST sécurisée (module ajouté) — remplace les 4 ViewSets de views.py.

Avant : /api/personnel/, /api/indicateur/, /api/institution/ étaient ouverts à TOUT LE MONDE sans connexion,
en lecture ET en écriture (création, modification, suppression), pour toutes les institutions ;
/api/operation/ exigeait une connexion mais renvoyait les opérations de toutes les institutions.
Maintenant : connexion obligatoire (jeton JWT ou session) et données limitées aux institutions de la personne.
Personnel et institutions sont en lecture seule par l'API.

À brancher dans urls.py :
    from . import api_securisee
    router.register('operation', api_securisee.OperationViewSet, basename='operation')
    router.register('personnel', api_securisee.PersonnelViewSet, basename='personnel')
    router.register('indicateur', api_securisee.IndicateurViewSet, basename='indicateur')
    router.register('institution', api_securisee.InstitutionViewSet, basename='institution')
et dans settings.py, REST_FRAMEWORK :
    'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',),
"""
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from .models import IndicateurValeur, Institution, Operation, Personnel, Personnel_Function, Personnel_Structure
from .serializers import IndicateurValeurSerializer, InstitutionSerializer, OperationSerializer, PersonnelSerializer


def institutions_de(user):
    perso = Personnel.objects.filter(bd_user=user).values('id', 'actual_institution_id').first()
    if not perso:
        return set()
    ids = {perso['actual_institution_id']} if perso['actual_institution_id'] else set()
    ids.update(i for i in Personnel_Function.objects.filter(m_personnel_id=perso['id']).values_list('m_institution_id', flat=True) if i)
    return ids


class _Cloisonne:
    permission_classes = [IsAuthenticated]
    champ_institution = None            # chemin vers l'institution, pour filtrer et contrôler les écritures

    def mes_institutions(self):
        if not hasattr(self, '_mes'):
            self._mes = institutions_de(self.request.user)
        return self._mes

    def _controle_ecriture(self, serializer):
        if self.request.user.is_superuser or not self.champ_institution:
            return
        inst = serializer.validated_data.get(self.champ_institution)
        inst_id = getattr(inst, 'id', inst)
        if inst_id is None and serializer.instance is not None:
            inst_id = getattr(serializer.instance, self.champ_institution + '_id', None)
        if inst_id not in self.mes_institutions():
            raise PermissionDenied("Cette institution n'est pas la vôtre.")

    def perform_create(self, serializer):
        self._controle_ecriture(serializer)
        serializer.save()

    def perform_update(self, serializer):
        self._controle_ecriture(serializer)
        serializer.save()


class OperationViewSet(_Cloisonne, ModelViewSet):
    serializer_class = OperationSerializer
    champ_institution = 'm_institution'

    def get_queryset(self):
        qs = Operation.objects.filter(etat=0)                      # même sélection qu'avant
        return qs if self.request.user.is_superuser else qs.filter(m_institution_id__in=self.mes_institutions())


class IndicateurViewSet(_Cloisonne, ModelViewSet):
    serializer_class = IndicateurValeurSerializer
    champ_institution = 'institution'

    def get_queryset(self):
        qs = IndicateurValeur.objects.all()
        return qs if self.request.user.is_superuser else qs.filter(institution_id__in=self.mes_institutions())


class PersonnelViewSet(_Cloisonne, ReadOnlyModelViewSet):
    serializer_class = PersonnelSerializer

    def get_queryset(self):
        qs = Personnel.objects.all()
        if self.request.user.is_superuser:
            return qs
        mes = self.mes_institutions()
        membres = set(Personnel_Function.objects.filter(m_institution_id__in=mes).values_list('m_personnel_id', flat=True))
        membres |= set(Personnel_Structure.objects.filter(m_structure__institution_id__in=mes).values_list('m_personnel_id', flat=True))
        return qs.filter(id__in=membres) | qs.filter(actual_institution_id__in=mes)


class InstitutionViewSet(_Cloisonne, ReadOnlyModelViewSet):
    serializer_class = InstitutionSerializer

    def get_queryset(self):
        qs = Institution.objects.all()
        return qs if self.request.user.is_superuser else qs.filter(id__in=self.mes_institutions())
