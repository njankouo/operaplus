# -*- coding: utf-8 -*-
# =====================================================================================================
#  OPERAPLUS — vues.
#  Le suivi des opérations se fait par JALONS (plus de « transactions ») : tout ce qui les concerne est
#  regroupé dans la section « JALONS » à la fin de ce fichier (planification, saisie du réalisé,
#  validation, retards, relances, page de pilotage, formulaires de collecte).
#  Les compteurs du menu (opérations et jalons en retard, réalisés à valider) sont calculés une seule
#  fois dans basis() → compteurs_jalons() : inutile de les recalculer dans chaque vue.
# =====================================================================================================
# Imports « * » en PREMIER : models.py exporte aussi « datetime » (la classe) ; les imports nommés
# qui suivent doivent garder le dernier mot, comme dans le fichier d'origine (datetime = le module).
from .serializers import *
from .models import *
from . import notifications_meal as notif_meal   # ← ajout : notifications des opérations
from django.utils.dateparse import parse_time
from ctn_bpf.tasks import (
    import_data_to_database,
    send_expert_registration_email,
    send_operation_mail,
    trigger_analytics_calculation,
    async_register_sources_financement,
    send_notifications,
)
from .services.ai import suggerer_commentaire_tache
import pycountry
from dateutil.relativedelta import relativedelta
from . import views_iso, forms_views, utils
import decimal
import unicodedata
from asgiref.sync import sync_to_async
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.contrib.auth.decorators import login_required
from .utilities import get_period_values, set_pv_tp, subperiods_value, transform_to_plannify
from django.utils.html import strip_tags
import hashlib
from django.core.mail import send_mail, send_mass_mail, EmailMessage, EmailMultiAlternatives
import imaplib
import email
from django.contrib.auth.hashers import make_password, PBKDF2PasswordHasher
from requests.auth import HTTPBasicAuth
import mimetypes
from io import BytesIO
from django.template import loader, TemplateDoesNotExist
import re
from openpyxl import load_workbook
from .valeurs import normaliser, ValeurInvalide
from django.views import View
from django.middleware.csrf import get_token
from collections import defaultdict
from itertools import groupby
from operator import attrgetter
from rest_framework.viewsets import ModelViewSet
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.views import TokenRefreshView, TokenObtainPairView
from rest_framework import status
from django.db.models import F
from rest_framework.response import Response
from django.urls import reverse
from django.http import HttpResponseForbidden, HttpResponseNotAllowed
from .serializers import PersonnelEmailTokenObtainPairSerializer
from rest_framework.exceptions import PermissionDenied
from django.template.loader import render_to_string, get_template
from xhtml2pdf import pisa
import datetime
from django_countries import countries
import random
from django.contrib.auth.models import User
from django.utils.crypto import get_random_string
import requests
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
import secrets
import string
from django.core.validators import validate_email
from asteval import Interpreter
import csv
import io
import pandas as pd
import calendar as calendrier
import os
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.files.base import ContentFile
from celery.result import AsyncResult
from .models import (
    HistoricRACI,
    OperationRapport,
    Operation,
    IndicateurValeur,
    PeriodeOk,
    DSet_DElt,
    DataElement,
    Structure,
    GroupeElement,
    Faq,
    Personnel,
    Etape,
    Periode,
    Structure_Hierachy,
)
import anthropic
import jwt
import time
from django.core.exceptions import ValidationError, ObjectDoesNotExist, FieldDoesNotExist
from urllib.parse import urlencode
from datetime import timedelta, date
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models.functions import Coalesce, TruncMonth
from django.http import (
    FileResponse,
    HttpResponse,
    HttpResponseRedirect,
    JsonResponse,
    HttpResponseBadRequest,
    StreamingHttpResponse,
    QueryDict,
    Http404,
)
from django.db import OperationalError, transaction as db_transaction, IntegrityError, models
from django.utils import timezone
from django.contrib import messages as dj_messages
from django.db.models import (
    ProtectedError,
    Sum,
    Avg,
    Q,
    Count,
    F,
    Prefetch,
    Max,
    Min,
    Exists,
    OuterRef,
    Case,
    CharField,
    IntegerField,
    Value,
    When,
)
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.text import slugify
from django.views.decorators.http import require_POST, require_http_methods
import json
from decimal import Decimal, InvalidOperation, getcontext, ROUND_HALF_UP
import logging
from django.views.decorators.cache import cache_page, cache_control, never_cache
import re as _re
from django_countries import countries
from . import vues_notifications
from .vue_save_jalons import save_jalons, enregistrer_jalons_operation   # fonctions des jalons (module ctn_bpf/vue_save_jalons.py)
def save_institution(request):
    lien = request.POST['lien']
    groupe=request.POST['groupe']
    nom = request.POST["nom"]

    date_debut = request.POST.get('date_debut') or None
    date_fin = request.POST.get('date_fin') or None

    baniere = request.POST['baniere']
    response = redirect("/")

    try:
        code = request.POST["code"]
    except:
        code = nom
    try:
        image = request.FILES["file"]
    except:
        image = OperaFile.objects.filter(m_name="IDF").first().m_file  # Instituti Defaut FIle
    try:
        desc = request.POST['desc']
    except:
        desc = " "
    try:
        app_code = request.POST['app_code']
    except:
        app_code = "#"
    # Informations Savers

    owner = Owner.objects.filter(m_code=app_code).first()
    if owner == None:
        response = specific_log(request, 2)
    else:
        nb_institutions = owner.nb_institutions()
        if (owner.m_bought == False and nb_institutions == 0) or (
                owner.m_bought == True and nb_institutions <= owner.m_type):
            institution = Institution(sigle=code, nom=nom, img=image,link=lien,groupe_id=groupe,baniere_id=baniere, date_debut=date_debut, date_fin=date_fin)
            institution.owner = owner
            institution.save()
            # owner.m_user.personnel.actual_institution = institution
            # owner.m_user.personnel.save()
            try:
                check_mail = request.POST['check_mail']
            except:
                check_mail = False
            if check_mail == True:
                owner.m_mail_notified = True
                owner.save()
            # owner.save()
            if request.user.is_authenticated == False:
                user = owner.m_user
                login(request, user)

            # tache hierachy modifier
            entity = EntityType(m_nom="Projet")
            entity.m_fields = "Nom du Projet|Objectif du Projet|"
            entity.m_type_fields = "text|text|"
            entity.m_fields_rapported = "Commentaires|"
            entity.m_type_fields_rapp = "text|"
            entity.save()
            type_entity = InsitutionEntities(m_hierachie=0)
            type_entity.m_entity_type = entity
            type_entity.m_institution = institution
            type_entity.save()

            # Tache Launcher
            entity = EntityType(m_nom="Tache")
            entity.is_tache = True
            entity.m_fields = "Nom de la Tache|Objectif de la Tache|"
            entity.m_type_fields = "text|text|"
            entity.m_fields_rapported = "Commentaires|"
            entity.m_type_fields_rapp = "text|"
            entity.save()
            type_entity = InsitutionEntities(m_hierachie=1)
            type_entity.m_entity_type = entity
            type_entity.m_institution = institution
            type_entity.save()

            personnel = Personnel.objects.get(bd_user__id=request.user.id)
            role = Role(nom="Administrateur " + str(institution), description="Supervise la Plateforme",
                        actual_institution=institution, permissions=100)
            role.save()
            function = Personnel_Function(m_institution=institution, m_personnel=personnel, m_role=role)
            function.save()
            role = Role(
                nom=" " + str(
                    institution),
                description="",
                actual_institution=institution, permissions=0)
            role.save()

            # Initialisation des Structures
            structure = Structure(nom=institution.sigle, designation=institution.nom)
            structure.institution = institution
            structure.save()
            pers_struc = Personnel_Structure(m_personnel=personnel, m_structure=structure)
            pers_struc.save()

            # Initialisation des Periodes
            # configurations_periodes = Periode.objects.filter(m_initial=True)
            # for p in configurations_periodes:
            #     per = Institution_Periodes(m_periode=p, m_institution=institution, m_default=True)
            #     per.save()
            # institution.default_period = configurations_periodes.last()
            # institution.default_subperiod = institution.default_period.sub_periods().first()
            institution.save()
        else:
            request.session['too_much_ins'] = 1
            response = redirect('/log_account/')
    return response


def structures(request):
    template = "structure.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if not actual_institution:
        return redirect('/no_institution/')

    # Récupérer uniquement les niveaux de cette institution, triés par rang
    hierachie = Structure_Hierachy.objects.filter(
        m_institution=actual_institution
    ).order_by('rang')

    # Récupérer les structures racines (celles qui n'ont pas de parent)
    # On utilise prefetch_related pour optimiser le chargement des enfants
    lines = Structure.objects.filter(
        institution=actual_institution, 
        parent__isnull=True
    ).prefetch_related('children')
    context['all_structures'] = Structure.objects.filter(institution=actual_institution).select_related('hierachy').order_by('hierachy__rang', 'nom')

    context['hierachie'] = hierachie
    context['lines'] = lines
    
    return render(request, template, context)


def users_simples(request, search=None):
    template = "roles.html"
    fields_personnel = ['', 'Nom', 'Prenom', 'Adresse Mail', 'Structure', 'Fonction', 'sexe']
    fields_roles = ['Role', 'Description', 'Entite']
    personnel = Personnel.objects.filter()
    context = basis(request)
    roles = Role.objects.filter(actual_institution=context['actual_institution'], is_simple_user=1).select_related(
        'actual_institution')

    if search != None:
        roles = roles.filter(nom__contains=search)
    context['entity'] = 'Utilisateur Simple'
    context['fields1'] = fields_personnel
    context['personnel'] = personnel
    context['fields'] = fields_roles
    context['lines'] = roles
    context['g_v'] = 'r'
    context['g_vs'] = 'u2'

    return render(request, template, context)


def personnel_id(request, perso_id):
    context = basis(request)
    template = "profile.html"
    personnel = Personnel.objects.get(id=perso_id)
    context["personnel"] = personnel
    context["prenom"] = personnel.prenom
    context["nom"] = personnel.nom
    context["role"] = personnel.get_function(context["actual_institution"].id)
    operation=Operation.objects.filter(m_institution_id=context['actual_institution'], etat="0")
    context['operation']=operation
    perso=Personnel.objects.filter(actual_institution=context['actual_institution'])
    context['perso']=perso
    operation_historic=HistoricRACI.objects.all()
    context['operation_historic']=operation_historic
    return render(request, template, context)


"""
def roles(request):
	template = "personnel_roles.html"
	context = basis(request)
	context['lines'] = Role.objects.filter(institution=context['actual_institution'])
	context['menu'] = 'g'
	return render(request,template,context)
"""


logger = logging.getLogger(__name__)


def save_gestion(request):
    context = basis(request)
    generator = request.POST['generator']
    edit_or_create = request.POST['edit_or_create']
    try:
        r_redirect = request.POST['redirect']
    except:
        pass
    if generator == 'i':
        r_sigle = request.POST['sigle']
        r_nom = request.POST['nom']
        r_image = request.FILES['image']
        institution = Institution(sigle=r_sigle, nom=r_nom, img=r_image)
        institution.save()
        response = "/gestionnaire/i/"
    
    elif generator == 'a0':
        r_user = User.objects.get(id=int(request.POST['user']))
        r_message = request.POST['message']
        a = Assistance(m_user=r_user, m_message=r_message)
        a.save()
        request.session['assistance'] = 1
        response = "/assistance/"
    elif generator == "str":
        actual_institution = context['actual_institution']
        r_value = request.POST['value']
        actual_institution.default_struc_name = r_value
        actual_institution.save()
        response = "/structures/"
    
    elif generator == "r":  # Role
        r_nom = request.POST['nom']
        r_description = request.POST['description']
        r_permission = request.POST['permission']
        r_institution = Institution.objects.get(id=int(request.POST['institution']))
        r_ros_click = request.POST["ros_click"]

        if int(r_ros_click) in [1, 2]:
            r_permission = "-1"

        if r_permission == '-1':
            r_permission = 0
        else:
            permissions_hierachie = InsitutionEntities.objects.filter(m_institution=r_institution).last().m_hierachie
            if (permissions_hierachie + 1) >= int(r_permission):
                r_permission = 0  # (permissions_hierachie+1) - int(r_permission)
            else:
                r_permission = int(r_permission)
        if edit_or_create == 'c':
            role = Role(actual_institution=r_institution, nom=r_nom, description=r_description,
                        permissions=r_permission)
        else:
            edit_id = request.POST['edit_id']
            role = Role.objects.get(id=int(edit_id))
            role.nom = r_nom
            role.description = r_description
            role.permissions = r_permission
        if int(r_ros_click) == 1:
            r_entity_administr = request.POST["permission_entity"]
            eH = InsitutionEntities.objects.filter(id=int(r_entity_administr)).first().m_entity_type
            role.m_simple_auth = eH
            entities = list()
            """
			for e in r_entity_administr.split("#")[:-1]:
				entities.append(Entity.objects.get(id=int(e)))
			"""
            role.save()
            # role.m_entities.set(entities)
            role.m_nature = "1"
        elif int(r_ros_click) == 2:
            role.permissions = -100
            user_simple_entity = request.POST['user_simple_entity']
            role.is_simple_user = 1
            role.m_simple_auth = EntityType.objects.get(id=int(user_simple_entity))
        role.save()
        response = "/personnels/"
        dj_messages.success(request,'Enregistrement Reussi 👍')
    elif generator == "s":
        try:
            r_pic = request.FILES["logo"]
        except:
            r_pic = None
        r_nom = request.POST['nom']
        r_designation = request.POST['designation']
        r_institution = request.POST['Institution']
        r_institution = Institution.objects.filter(id=int(r_institution)).first()
        try:
            r_responsable = Personnel.objects.filter(id=int(request.POST['responsable'])).first()
        except:
            r_responsable = None
        if edit_or_create == 'e':
            edit_id = int(request.POST['edit_id'])
            structure = Structure.objects.get(id=int(edit_id))
            structure.photo = r_pic
            structure.nom = r_nom
            structure.designation = r_designation
            structure.institution = r_institution
        else:
            structure = Structure(nom=r_nom, designation=r_designation,
                                  institution=r_institution)  # ,responsable=r_responsable
            if r_pic != None:
                structure.photo = r_pic
        structure.save()

        if r_responsable != None:
            if edit_or_create == 'c':
                sR = StructureResponsable(m_structure=structure, m_responsable=r_responsable)
            else:
                edit_id = int(request.POST['edit_id'])
                structure = Structure.objects.get(id=int(edit_id))
                sR = StructureResponsable.objects.filter(m_structure=structure).first()
                if sR == None:
                    sR = StructureResponsable(m_structure=structure, m_responsable=r_responsable)
                else:
                    sR.m_responsable = r_responsable
            sR.save()
        response = "/structures/"
    elif generator == 'd_s_1':
        if edit_or_create == "c":
            dS = DataSet()
            dS.save()
            response = "/data_sets/design/" + str(dS.id) + "/"
            form_part = False
        else:
            edit_id = request.POST["edit_id"]
            dS = DataSet.objects.get(id=int(edit_id))

            try:
                form_html = request.POST["form_design"]
                response = "/forms/"
                form_part = True
                for v in dS.m_dataelements.filter():
                    form_html = form_html.replace("dE$" + str(v.id) + "$",
                                                  "<div class='variableSelector'>  <div><input class='form-control' name='D0elt" + str(
                                                      v.id) + "' type='text'></div> </div>")  # <div><label><small>"+str(v)+"</small></label></div>
                for v in dS.m_indicateurs.filter():
                    form_html = form_html.replace("dI$" + str(v.id) + "$",
                                                  "<div class='indicSelector' data-id='" + str(v.id) + "'> </div>")
                dS.m_formulaire = form_html
            except:
                response = "/data_sets/design/" + str(dS.id) + "/"
                form_part = False
        if not form_part:
            form_name = request.POST["form_name"]
            if form_name not in [None, ""]:
                dS.m_name = form_name
            dS.m_periode = request.POST["periode"]
            dS.m_sub_periode = request.POST["sub_periode"]

            """
			r_indicateur = Indicateur.objects.get(id=int(request.POST["indicateur"]))
			dS.m_indicateur = r_indicateur
			"""
            dS.m_institution = context["actual_institution"]
            # ephoxVariables_input = request.POST["ephoxVariables_input"]
            variables_list = request.POST["variables_list"].split("#")
            indicateurs_list = request.POST["indicateurs_list"].split("#")
            variables_set = set()
            indicateurs_set = set()

            for v in variables_list[:-1]:
                dE = DataElement.objects.get(id=int(v))
                variables_set.add(dE)

            for v in indicateurs_list[:-1]:
                dI = Indicateur.objects.get(id=int(v))
                indicateurs_set.add(dI)

            """
			if ephoxVariables_input != "#":
				id_insert = 1
				ephoxVar = ephoxVariables_input.split("#")
				for v in ephoxVar[1:-1]:
					dE = DataElement.objects.get(id=int(v))
					dS.m_formulaire = dS.m_formulaire.replace("de$"+str(v)+"$","<div class='variableSelector'> <div><label><small>"+str(dE)+"</small></label></div> <div><input class='form-control' name='"+str(id_insert)+"' type='text'></div> </div>")
					id_insert += 1
					variables_set.add(dE)
				dS.save()
			"""
            variables_set = list(variables_set)
            indicateurs_set = list(indicateurs_set)
            dS.m_dataelements.set(variables_set)
            dS.m_indicateurs.set(indicateurs_set)

            r_structure = request.POST["structures_list"].split("$")
            structures_set = list()
            for r in r_structure[:-1]:
                structures_set.append(Structure.objects.get(id=int(r)))
            dS.m_structures.set(structures_set)

            r_role = request.POST["roles_list"].split("$")
            roles_set = list()
            for r in r_role[:-1]:
                roles_set.append(Role.objects.get(id=int(r)))
            dS.m_roles.set(roles_set)

        dS.save()
   
    elif generator == 'w':
        r_nom = request.POST['nom']
        r_prenom = request.POST['prenom']
        r_mail = request.POST['mail']
        r_password = request.POST['password']
        r_username = User.objects.count() + 1
        try:
            r_user = User(username=r_username, email=r_mail)
            r_user.set_password(r_password)
            r_user.save()
        except:
            r_user = User(username='ngb' + str(r_username + 1000), email=r_mail)
            r_user.set_password(r_password)
            r_user.save()

        # Code generator
        code = ""
        import random
        for i in range(6):
            code += str(random.randint(0, 9))
        # code = "000111"
        owner = Owner(m_user=r_user, m_code=code)
        owner.save()
        personnel = Personnel(nom=r_nom, prenom=r_prenom, mail=r_mail, bd_user=r_user)
        personnel.photo = OperaFile.objects.filter(m_name="USR").first().m_file
        personnel.save()
        subject = "d'une Institution Opera +"
        message = " Bonjour, utilisez ce code pour renseigner une Institution au sein d'Opera " + str(code)
        email = r_mail
        email_from = settings.EMAIL_HOST_USER
        recipient_list = [email, ]
        try:
            send_mail(subject, message, email_from, recipient_list, fail_silently=False)
        except:
            pass  # No cconnexion
        response = "/log_account/"
        request.session['new_user'] = 1
    elif generator == "i2":
        id_e = int(request.POST["entity_id"])
        entity = Entity.objects.get(id=id_e)
        for i in entity.get_indicateurs():
            tmp_per = request.POST["period" + str(i.id)]
            tmp_num = request.POST["numer" + str(i.id)]
            tmp_field = request.POST["id" + str(i.id)]
            tmp_field = DataElement.objects.filter(id=int(tmp_field)).first()
            # i.m_values = str(tmp_per)+"#"+str(tmp_num)+"\n" + str(i.m_values)
            iV = IndicateurVal(m_indicateur=i, m_periode=tmp_per, m_valeur=tmp_num, m_numerateur=tmp_field)
            iV.save()

        entity.is_rapported = True
        entity.save()
        response = "/chaine_indicateurs/"
        context['indique'] = True
    elif generator == "dSv":
        r_dataset = DataSet.objects.get(id=int(request.POST["dSv_id"]))
        r_user = request.user.personnel
        r_variables = r_dataset.m_dataelements
        r_values = request.POST["variables_value"].split("#")
        r_values_names = request.POST["variables_names"].split("#")
        r_values_dict = dict()

        for v in r_variables.filter():
            r_values_dict["D0elt" + str(v.id)] = None

        for i in range(len(r_values)):
            r_values_dict[r_values_names[i]] = r_values[i]

        r_structures = request.POST.get("struc_selec",'')
        r_period1 = request.POST.get("period1_saisie",'')
        r_period2 = request.POST.get("period2_saisie",'')
        structure = request.POST.get('struc_selec','')

        if not r_structures or not r_period1 or not r_period2:
            dj_messages.info(request,'Renseignez Les Champs Obligatoires')


        # indicateur_id = request.POST['indicateur_id']
        entity = DataSetValue(m_dataset=r_dataset, m_user=r_user, m_period_value=r_period1,
                              m_sub_period_value=r_period2)
        entity.save()
        indicator_values = json.loads(request.POST.get('indicator-values', '[]'))
        indicator_ids = json.loads(request.POST.get('indicator-ids', '[]'))
        for indicator_id in indicator_ids:
            indicator_value = indicator_values.get(indicator_id, None)
            if indicator_value is not None:
                indicateur_value = IndicateurValeur.objects.create(
                type_donnee="valeur_form",
                indicateur_id=indicator_id,
                periode_ok_id=r_period2,
                valeur=indicator_value,structure_id=structure,institution_id=context['actual_institution'].id)
                indicateur_value.save()
                dj_messages.success(request,'Informations Renseignées Avec Succes')

        i = 0
        for v in r_variables.filter():
            dt = DSet_DElt(m_dataelement=v, m_dataset_value=entity,periode_id=r_period2,m_structure_id=structure,
                           m_value=r_values_dict["D0elt" + str(v.id)])  # r_values[i])
            dt.save()
            i += 1
        # for v in r_structures:
        #     stru = Structure.objects.get(id=int(v))
        #     entity.m_structures.add(stru)
        # entity.save()
        response = "/data_form/" + str(r_dataset.id) + "/" + str(0) + "/"
    elif generator == "ieD":
        formula = request.POST["formule"]
        indicateur = Indicateur.objects.get(id=int(request.POST["indicateur"]))
        indicateur.m_datalets_calcul = formula
        indicateur.save()
        response = "/dataelts/indic/"
    elif generator == "pass":
        password = request.POST["password"]
        user = request.user
        user.set_password(password)
        user.save()
        response = "/profile/"
    elif generator == "ind_va":
        entity = EntityType.objects.get(id=int(request.POST["entity_ind_id"]))
        entity.indicateur_fields = request.POST["ind_val"]
        entity.save()
        response = "/configurations/"
    elif generator == "cOi":
        entity = Tache.objects.get(id=request.POST["configOp_id"])
        tA = TacheAggregate.objects.filter(m_tache=entity).first()
        if tA == None:
            tA = TacheAggregate(m_tache=entity)
        i = 1
        for i1 in context["actual_institution"].operations_modules().fields():
            if request.POST["fiel1" + str(i)] not in ["#", "", " "]:
                tA.m_values1 += request.POST["fiel1" + str(
                    i)] + ""
            else:
                tA.m_values1 += "#" + ""
        i = 1
        for i1 in context["actual_institution"].operations_modules().fill_fields_rapp():
            if request.POST["fiel2" + str(i)] not in ["#", "", " "]:
                tA.m_values2 += request.POST["fiel2" + str(
                    i)] + ""
            else:
                tA.m_values2 += "#" + ""
            i += 1
        tA.save()
        response = "/taches/" + str(entity.id)
    if request.POST['matrice'] == 'is_matrix':
        return redirect('/matrix-raci/')
    return redirect(response)


@login_required(login_url='/log_account')
def alert_notifs(request, search=None, tree=None, report=0):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    template = "alert_notifs.html"
    perso = request.user.personnel

    # Opérations à afficher selon le rôle RACI, dans TOUTES les institutions où la personne est rattachée.
    # Chaque institution garde son propre mode (repeat_mode). « 100 » (toutes les opérations) reste limité à l'institution active.
    if report == 100:
        mes_institutions = {actual_institution.id}
    else:
        mes_institutions = institutions_du_personnel(perso) | {actual_institution.id}
    a_repetition = set(Institution.objects.filter(id__in=mes_institutions, repeat_mode=True).values_list('id', flat=True))
    sans_repetition = mes_institutions - a_repetition

    filtres_details = {1: {'m_operation__accountable': perso.id, 'etat': '1'},
                       2: {'m_operation__consulted': perso.id, 'etat': '1'},
                       3: {'m_operation__informed': perso.id, 'etat': '2'},
                       100: {}}.get(report)
    filtres_ops = {0: {'personnel': perso.id, 'etat': '0'},
                   1: {'accountable': perso.id, 'etat': '1'},
                   2: {'consulted': perso.id, 'etat': '0'},
                   3: {'informed': perso.id, 'etat': '2'},
                   100: {}}.get(report)
    choix = Q(pk__in=[])
    if report != 0 and filtres_details is not None and a_repetition:
        ids = OperationDetails.objects.filter(**filtres_details).values('m_operation_id')
        choix |= Q(id__in=ids, m_institution_id__in=a_repetition)
    institutions_simples = sans_repetition | (a_repetition if report == 0 else set())
    if filtres_ops is not None and institutions_simples:
        choix |= Q(**filtres_ops) & Q(m_institution_id__in=institutions_simples)
    main_operations = Operation.objects.filter(choix)

    # Répartition par institution (pastilles de filtre), puis filtre ?inst= éventuel
    repartition = list(main_operations.values('m_institution_id', 'm_institution__nom', 'm_institution__sigle')
                       .annotate(n=Count('id', distinct=True)).order_by('m_institution__nom'))
    context['institutions_alertes'] = [
        {'id': r['m_institution_id'], 'nom': r['m_institution__sigle'] or r['m_institution__nom'] or 'Institution',
         'n': r['n'], 'active': r['m_institution_id'] == actual_institution.id} for r in repartition]
    context['nb_operations_toutes'] = sum(r['n'] for r in repartition)
    inst_choisie = request.GET.get('inst', '')
    if inst_choisie.isdigit() and int(inst_choisie) in mes_institutions:
        main_operations = main_operations.filter(m_institution_id=int(inst_choisie))
        context['inst_choisie'] = int(inst_choisie)
    main_operations = (main_operations.select_related('m_institution').distinct().order_by('-date_creation'))

    if tree == '1' and request.POST.get('entHidden'):
        main_operations = main_operations.filter(code__contains=request.POST['entHidden'])

    # Pagination sur la requête (plus de list() de toutes les opérations)
    paginator_o = Paginator(main_operations, 10)
    elements_page = paginator_o.get_page(request.GET.get('page'))
    ids_page = [o.id for o in elements_page]

    # Jalons par opération de la page : en attente de validation, total et validés
    aujourd_hui = timezone.localdate()
    jalons = (JalonOperation.objects.filter(operation_id__in=ids_page, actif=True)
              .values('operation_id')
              .annotate(attente=Count('id', filter=Q(statut_validation=JalonOperation.EN_ATTENTE, taux_realise__isnull=False)),
                        total=Count('id'),
                        valides=Count('id', filter=Q(statut_validation=JalonOperation.VALIDE, taux_realise__isnull=False)),
                        retard=Count('id', filter=Q(date_delais__lt=aujourd_hui) & _non_realise()),
                        rejetes=Count('id', filter=Q(statut_validation=JalonOperation.REJETE))))
    par_op = {j['operation_id']: j for j in jalons}
    context['counts_dict'] = {i: j['attente'] for i, j in par_op.items()}

    # Formulaires rattachés aux jalons : par opération, chaque formulaire avec ses fiches remplies / à remplir
    fiches = (DataSetJalon.objects.filter(jalon__operation_id__in=ids_page, jalon__actif=True)
              .values('jalon__operation_id', 'dataset_id', 'dataset__m_name')
              .annotate(fiches=Count('id'), remplies=Count('id', filter=Q(count_write__gt=0) | Q(soumis=True) | Q(valide=True)))
              .order_by('dataset__m_name'))
    formulaires_jalons = {}
    for f in fiches:
        formulaires_jalons.setdefault(f['jalon__operation_id'], []).append(
            {'id': f['dataset_id'], 'nom': f['dataset__m_name'] or 'Formulaire sans nom', 'fiches': f['fiches'], 'remplies': f['remplies']})

    # Liste des jalons de chaque opération, avec leurs fiches à remplir et l'état en clair
    MOIS_COURTS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
    fiches_par_jalon = {}
    for f in (DataSetJalon.objects.filter(jalon__operation_id__in=ids_page, jalon__actif=True)
              .select_related('dataset').order_by('dataset__m_name')):
        fiches_par_jalon.setdefault(f.jalon_id, []).append({
            'nom': f.dataset.m_name if f.dataset else 'Formulaire',
            'remplie': bool(f.count_write or f.soumis or f.valide),
            'lien': f"/detail-formulaire/{{op}}/{f.dataset_id}/?jalon={f.jalon_id}",
        })
    jalons_par_op = {}
    for j in (JalonOperation.objects.filter(operation_id__in=ids_page, actif=True)
              .order_by('operation_id', 'date_delais', 'ordre')):
        liste = jalons_par_op.setdefault(j.operation_id, [])
        statut = j.statut_validation if j.taux_realise is not None else 'vide'
        jours = (j.date_delais - aujourd_hui).days if j.date_delais else 0
        if statut == JalonOperation.VALIDE:
            etat = 'valide'
        elif statut == JalonOperation.EN_ATTENTE:
            etat = 'en_attente'
        elif statut == JalonOperation.REJETE:
            etat = 'rejete'
        elif jours < 0:
            etat = 'retard'
        elif jours == 0:
            etat = 'a_soumettre'
        else:
            etat = 'avenir'
        fiches = [dict(f, lien=f['lien'].replace('{op}', str(j.operation_id))) for f in fiches_par_jalon.get(j.id, [])]
        liste.append({
            'id': j.id, 'n': len(liste) + 1, 'nom': j.nom or '', 'date': j.date_delais.isoformat() if j.date_delais else '',
            'date_fr': j.date_delais.strftime('%d/%m/%Y') if j.date_delais else '',
            'jour': j.date_delais.strftime('%d') if j.date_delais else '–',
            'mois': MOIS_COURTS[j.date_delais.month - 1] if j.date_delais else '',
            'prevu': float(j.taux_planifiee or 0),
            'realise': float(j.taux_realise) if j.taux_realise is not None else None,
            'date_constat': j.date_constat.isoformat() if j.date_constat else '',
            'statut': statut, 'etat': etat, 'jours': jours, 'retard_j': -jours if jours < 0 else 0,
            'motif': j.motif_rejet or '', 'commentaire': j.commentaire or '',
            # un jalon peut être soumis à tout moment, SAUF une fois déclaré : il est verrouillé jusqu'à la décision
            'ouvert': etat not in ('en_attente', 'valide'), 'verrouille': etat == 'en_attente', 'fiches': fiches,
            'fiches_a_remplir': sum(1 for f in fiches if not f['remplie']),
        })

    def prochaine_etape(jalons):
        """Le jalon sur lequel l'utilisateur doit agir maintenant (ou le prochain à venir)."""
        for voulu in (('rejete',), ('retard',), ('a_soumettre',)):
            for x in jalons:
                if x['etat'] in voulu:
                    return x
        return next((x for x in jalons if x['etat'] == 'avenir'), None)

    etapes_par_op = etapes_des_operations(ids_page, aujourd_hui)          # ← ajout
    for operation in elements_page:
        stats = par_op.get(operation.id, {})
        operation.autre_institution = operation.m_institution_id != actual_institution.id
        operation.jalons_liste = jalons_par_op.get(operation.id, [])
        operation.prochain_jalon = prochaine_etape(operation.jalons_liste)
        # ← ajout : opération détaillée par étapes (IndicateurValeur) → « chemin d'étapes », à côté des jalons
        operation.etapes_liste = etapes_par_op.get(operation.id, [])
        operation.par_etapes = bool(operation.etapes_liste)
        operation.etape_courante = chemin_etapes(operation.etapes_liste) if operation.par_etapes else None
        operation.nb_etapes = len(operation.etapes_liste)
        operation.nb_etapes_validees = sum(1 for x in operation.etapes_liste if x['etat'] == 'valide')
        operation.jalons_en_validation = sum(1 for x in operation.jalons_liste if x['etat'] == 'en_attente')
        operation.has_dataset = operation.dataset.exists()
        operation.nb_total = stats.get('total', 0)
        operation.nb_completed = stats.get('valides', 0)
        operation.nb_jalons = stats.get('total', 0)
        operation.nb_jalons_retard = stats.get('retard', 0)
        operation.nb_jalons_a_valider = stats.get('attente', 0)
        operation.nb_jalons_rejetes = stats.get('rejetes', 0)
        operation.pct_jalons_valides = round(operation.nb_completed * 100 / operation.nb_jalons) if operation.nb_jalons else 0
        operation.formulaires_jalons = formulaires_jalons.get(operation.id, [])

    # Formulaires liés : seulement ceux des opérations de la page
    context['dataset_operation'] = (DataSetOperation.objects.filter(operation_id__in=ids_page)
                                    .select_related('dataset'))

    context['report'] = report
    context['menu'] = 'aN'
    context['pages_o'] = elements_page
    context['lines'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['nb_operations'] = paginator_o.count
    context['page_range'] = paginator_o.page_range
    return render(request, template, context)


def save_rapport(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    with db_transaction.atomic():

        r_operation = Operation.objects.get(
            id=int(request.POST['operation_id'])
        )
        # ← ajout : l'opération peut venir d'une autre institution de la personne ; les calculs se font sur la SIENNE
        if not peut_agir_sur_operation(request, r_operation):
            dj_messages.error(request, "Cette opération n'appartient à aucune de vos institutions.")
            return redirect('/alert_notifs/0/0/')
        actual_institution = r_operation.m_institution or actual_institution

        # -------- Lecture des inputs --------
        date_realisation = request.POST.get('date_realisation')

        niveau = Decimal(request.POST.get('niveau', '0') or 0)

        total_financement = Decimal(
            request.POST.get('total_financement', '0').replace(',', '.') or 0
        )

        # -------- Calcul opération --------
        ponderation = Decimal(str(r_operation.ponderation or 0))

        total_operation = (ponderation * niveau) / Decimal('100')

        r_operation.niveau_execution = niveau
        r_operation.resultat_niveau_execution = total_operation
        r_operation.date_realisation = date_realisation
        r_operation.montant_declare = total_financement
        r_operation.etat_echeance = True
        r_operation.save()

      


        

       

        # -------- Tâche de l'opération --------
        tache = r_operation.tache
        operations_tache = Operation.objects.filter(tache=tache)

        total_tache = sum(
            (op.resultat_niveau_execution or Decimal('0'))
            for op in operations_tache
        )

        montant_financement_declare = sum(
            (op.montant_declare or Decimal('0'))
            for op in operations_tache
        )

        som_montant_planifie = sum(
            (op.montant_total_source_financement or Decimal('0'))
            for op in operations_tache
        )

        tache.resultat_niveau_execution = total_tache
        tache.montant_declare = montant_financement_declare

        if som_montant_planifie > 0:
            tache.taux_financier = (
                montant_financement_declare / som_montant_planifie
            )
        else:
            tache.taux_financier = Decimal('0')

        # -------- Déclaration par source --------
        for source_id in request.POST.getlist('source_financement'):

            source = FinancementOperation.objects.filter(
                source_financement_id=int(source_id),
                operation=r_operation,
            ).first()

            if not source:
                continue

            montant_key = f'montant_source_{source_id}'
            montant_str = (request.POST.get(montant_key, '0') or '0').strip()

            try:
                montant_saisi = Decimal(
                    montant_str.replace(',', '.') or '0'
                )
            except InvalidOperation:
                montant_saisi = Decimal('0')

            montant_attribue = Decimal(str(source.montant_attribue or 0))

            source.montant_declare = montant_saisi
            source.montant_restant_declare = (
                montant_attribue - montant_saisi
            )
            source.save()

        tache.save()

        # -------- Hiérarchie --------
        # -------- Hiérarchie --------
        def update_parent_entities(current_entity):
            parent_relations = EntityHierachie.objects.filter(
                m_sub_entity=current_entity
            )

            for relation in parent_relations:
                parent_entity = relation.m_sup_entity
                entite = parent_entity.m_type_entity

                child_relations = EntityHierachie.objects.filter(
                    m_sup_entity=parent_entity
                )

                # --- CORRECTION : Filtrer uniquement les relations qui ont un sous-entité non nulle ---
                valid_child_relations = [rel for rel in child_relations if rel.m_sub_entity is not None]

                total_parent = sum(
                    (
                        Decimal(str(rel.m_sub_entity.resultat_niveau_execution or 0))
                        *
                        Decimal(str(rel.m_sub_entity.ponderation or 0))
                    ) / Decimal('100')
                    for rel in valid_child_relations  # Sécurisé ici
                )

                som_planifiee = sum(
                    (rel.m_sub_entity.montant_planifiee or Decimal('0'))
                    for rel in valid_child_relations  # Sécurisé ici
                )

                som_declare = sum(
                    (rel.m_sub_entity.montant_declare or Decimal('0'))
                    for rel in valid_child_relations  # Sécurisé ici
                )

                parent_entity.resultat_niveau_execution = total_parent
                parent_entity.montant_declare = som_declare

                if som_planifiee > 0:
                    parent_entity.taux_financier = (
                        som_declare / som_planifiee
                    )
                else:
                    parent_entity.taux_financier = Decimal('0')

                parent_entity.save()

                # ----- Institution -----
                institution_entities = InsitutionEntities.objects.filter(
                    m_entity_type=entite,
                    m_institution=actual_institution,
                    m_hierachie=0,
                )

                if institution_entities.exists():

                    related_entities = Entity.objects.filter(
                        m_type_entity=entite
                    ).distinct()

                    total_institution = sum(
                        (
                            Decimal(str(entity.resultat_niveau_execution or 0))
                            *
                            Decimal(str(entity.ponderation or 0))
                        ) / Decimal('100')
                        for entity in related_entities
                    )

                    sum_montant_declare = sum(
                        (entity.montant_declare or Decimal('0'))
                        for entity in related_entities
                    )

                    actual_institution.montant_declare = sum_montant_declare
                    actual_institution.process = total_institution

                    actual_institution.taux_financier_declare = sum(
                        (entity.taux_financier or Decimal('0'))
                        for entity in related_entities
                    )

                    actual_institution.save()

                update_parent_entities(parent_entity)

        update_parent_entities(tache)

    

    r_operation.etat = "1"
    # ← corrigé : la soumission ne valide rien. Avant : niveau_execution_valide = niveau, donc le déclaré était
    #   compté comme validé, et une nouvelle soumission écrasait le dernier chiffre validé.

    if request.POST.get('finances', 0):
        try:
            r_operation.montant3 = float(request.POST['finances']) if float(request.POST['finances']) else 0
        except ValueError:
            r_operation.montant3 = 0
    else:
        r_operation.montant3 = 0

    r_operation.save()


    if request.method == "POST":
        operation_comm = request.POST.get('operation_comm')

        responsable_commentaire = r_operation.personnel.nom

       
        operation_raci = HistoricRACI.objects.create(m_commentaire=operation_comm,
                                                     m_operation_id=request.POST['operation_id'], m_role=responsable_commentaire, etat_transaction=False)
        operation_raci.save()
        # ← ajout : historique daté (taux et montant déclarés) + jalons de l'opération achevés automatiquement
        apres_soumission_operation(r_operation, getattr(request.user, 'personnel', None), operation_comm or '', historique=operation_raci)
        if context["actual_institution"].repeat_mode == True:
            r_operation = OperationDetails(m_operation=r_operation)
            r_operation.personnel = request.user.personnel
            r_operation.m_institution_id = actual_institution
            r_operation.save()
            fil_class = OperationDetailsFile
   
        r_operation.etat = '1'
        r_operation.date_rapported = datetime.datetime.now()
        r_operation.m_commentaire = operation_comm
        r_operation.save()
    rapport = OperationRapport(
            operation_id=request.POST['operation_id'],
            commentaire=request.POST.get('commentaire', ''),
            type_rapport=request.POST.get('type_rapport', 'c')
    )
    # On sauvegarde une première fois pour obtenir l'ID (nécessaire pour les fichiers)
    rapport.save()

    fields = FieldsTaks.objects.filter(institution=actual_institution)
    donnees_collectees = {}

    for field in fields:
        key = f'data_{field.id}'
        
        if field.type == 'file':
            files = request.FILES.getlist(key) # getlist permet de gérer plusieurs fichiers si besoin
            for f in files:
                # Sauvegarde dans la table dédiée
                RapportFichier.objects.create(
                    rapport=rapport,
                    fichier=f,
                    nom_champ=field.name
                )
        else:
            valeur = request.POST.get(key)
            if valeur:
                donnees_collectees[field.name] = valeur

    rapport.details_dynamiques = donnees_collectees
    rapport.save()

    request.session['new_rapport'] = 1
    try:
        operation = r_operation
        peA = None
        tmps = [operation.accountable, operation.consulted]
        message_context1 = {
            'operation': operation,
            'role': 'A',
            'commentaires': r_commentaire,
            'lien': "/decision/o/" + str(operation.id) + "/",
            'institution': operation.institution()
        }
        message_context2 = {
            'operation': operation,
            'role': 'C',
            'commentaires': r_commentaire,
            'lien': "/decision/o/" + str(operation.id) + "/",
            'institution': operation.institution()
        }

        subject = str(operation) + " - attente de validation"
        message1 = render_to_string('mails/rapport_operation.html', message_context1)
        message2 = render_to_string('mails/rapport_operation.html', message_context2)
        recipient_list1 = [operation.accountable.bd_user.email, ]
        if operation.consulted != None:
            recipient_list2 = [operation.consulted.bd_user.email, ]
        else:
            recipient_list2 = list()
        email_from = settings.EMAIL_HOST_USER
        msg1 = EmailMessage(subject, message1, email_from, recipient_list1)
        msg1.content_subtype = 'html'
        msg2 = EmailMessage(subject, message2, email_from, recipient_list2)
        msg2.content_subtype = 'html'
        try:
            if r_fichier != None:
                msg1.attach(r_fichier.name, r_fichier.read(), r_fichier.content_type)
                msg2.attach(r_fichier.name, r_fichier.read(), r_fichier.content_type)
            msg1.send()
            msg2.send()
        except:
            pass
    except:
        pass
    dj_messages.success(request, 'Rapport Soumit avec succes')
    response = redirect('/alert_notifs/0/0/')
    return response


def valid_rapport(request):
    try:
        # Vérification que la requête est POST
        if request.method != 'POST':
            raise ValueError("Méthode non autorisée")
        numero = request.POST.get('numero')
        
        # 1. Récupération des données de base avec vérifications
        opera_valider_id = request.POST.get('opera_valider_id')
        if not opera_valider_id:
            raise ValueError("ID d'opération manquant")
        
        try:
            operation = Operation.objects.get(id=int(opera_valider_id))
        except Operation.DoesNotExist:
            raise ValueError(f"Opération avec ID {opera_valider_id} non trouvée")
        except ValueError:
            raise ValueError("ID d'opération invalide")
        
        context = basis(request)
        actual_institution = context.get('actual_institution')
        if not actual_institution:
            raise ValueError("Institution actuelle non trouvée dans le contexte")
        # ← ajout : validation possible depuis une autre institution de la personne ; calculs sur celle de l'opération
        if not peut_agir_sur_operation(request, operation):
            raise ValueError("Cette opération n'appartient à aucune de vos institutions.")
        actual_institution = operation.m_institution or actual_institution
        
        # 2. Récupération des données du rapport
        operation_rapport_id = request.POST.get("operation_rapport")
        if not operation_rapport_id:
            raise ValueError("ID de détail d'opération manquant")
        
        try:
            niveau_execution = float(request.POST.get('niveau', 0))
            if not (0 <= niveau_execution <= 100):
                raise ValueError("Niveau d'exécution doit être entre 0 et 100")
        except (ValueError, TypeError):
            raise ValueError("Niveau d'exécution invalide")
        
        try:
            operation_rapport = OperationDetails.objects.get(id=int(operation_rapport_id))
        except OperationDetails.DoesNotExist:
            raise ValueError(f"Détail d'opération avec ID {operation_rapport_id} non trouvé")

       
        operation_informed = PersonnelInformed.objects.filter(operation=int(opera_valider_id)).first()
      
        operation_consulted = PersonnelConsulted.objects.filter(operation=int(opera_valider_id)).first()
       

        

        commentaire_accountable = operation.accountable.nom

        historic = None   # ← l'historique de la validation est écrit après la mise à jour (apres_validation_operation), avec taux et montant validés
        
        # 3. Mise à jour du détail d'opération
        operation_rapport.etat = "2"
        operation_rapport.m_institution = actual_institution
        operation_rapport.save()
        if operation_informed:
            operation_informed.etat=2
       

            operation_informed.save()
        if operation_consulted:
            operation_consulted.etat=2

            operation_consulted.save()
        
        # 4. Mise à jour de l'opération principale
        operation.montant2 = request.POST.get('montant2', 0) or 0
        
        # Conversion des montants avec gestion d'erreurs
        try:
            montant_financement = request.POST.get('total_financement', '0')
            operation.montant_valide = float(montant_financement) if montant_financement and montant_financement.strip() else 0
        except (ValueError, TypeError):
            operation.montant_valide = 0
        
        operation.etat = '2'
        operation.niveau_execution_valide = niveau_execution
        operation.statut = '1'
        if hasattr(operation, 'date_validation'):
            operation.date_validation = timezone.now()        # ← ajout : sert au recalcul « à une date »
        
        # Calcul du résultat d'exécution
        total_operation = (operation.ponderation * niveau_execution) / 100
        operation.resultat_niveau_execution_valide = total_operation
        operation.save()
        # ← ajout : historique daté de la validation + jalons achevés validés avec l'opération
        apres_validation_operation(operation, getattr(request.user, 'personnel', None), request.POST.get('opera_valider_comment') or '')

        # 5. Mise à jour des sources de financement
        source_financement_ids = request.POST.getlist('source_financement', [])
        for source_id in source_financement_ids:
            try:
                if not source_id:
                    continue
                    
                source = FinancementOperation.objects.filter(
                    source_financement_id=int(source_id),
                    operation=operation
                ).first()
                
                if source:
                    montant_key = f'montant_source_{source_id}'
                    montant_str = request.POST.get(montant_key, '0').strip()
                    
                    # Conversion du montant saisi
                    montant_saisi = Decimal('0')
                    if montant_str and montant_str != '':
                        montant_str = montant_str.replace(',', '.')
                        try:
                            montant_saisi = Decimal(montant_str)
                        except (ValueError, InvalidOperation):
                            montant_saisi = Decimal('0')
                    
                    source.montant_valide = montant_saisi
                    source.save()
                    
            except (ValueError, FinancementOperation.DoesNotExist, InvalidOperation) as e:
                logger.error(f"Erreur source {source_id}: {e}")
                continue

        # 6. Mise à jour de la tâche
        tache = operation.tache
        if not tache:
            raise ValueError("Tâche non trouvée pour cette opération")
            
        operations_tache = Operation.objects.filter(tache=tache)

        # Calculs avec gestion des valeurs None
        montant_financement_valide = sum(
            op.montant_valide or 0 for op in operations_tache 
        )
        
        som_montant_planifie = sum(
            op.montant_total_source_financement or 0 for op in operations_tache 
        )

        # Prévention d'une division par zéro
        taux = (montant_financement_valide / som_montant_planifie) if som_montant_planifie else 0

        total_tache = sum(
            op.resultat_niveau_execution_valide or 0
            for op in operations_tache
        )

        tache.taux_financier_valide = taux
        tache.montant_valide = montant_financement_valide
        tache.resultat_niveau_execution_valide = total_tache
        tache.save()

        # 7. Propagation dans la hiérarchie - version simplifiée et sécurisée
        try:
            # Définir les fonctions au même niveau pour éviter de reconstruire la fonction en boucle
            def update_institutional_entities(entity, inst):
                try:
                    entite_type = entity.m_type_entity
                    institution_entities = InsitutionEntities.objects.filter(
                        m_entity_type=entite_type,
                        m_institution=inst,
                        m_hierachie=0
                    )

                    if institution_entities.exists():
                        related_entities = Entity.objects.filter(m_type_entity=entite_type).distinct()
                        
                        # Sécurité : On exclut les entités None de la liste
                        valid_entities = [e for e in related_entities if e is not None]
                        
                        total_inst = sum(
                            Decimal(str(e.resultat_niveau_execution_valide or 0)) * Decimal(str(e.ponderation or 0)) / Decimal(100)
                            for e in valid_entities
                        )

                        sum_montant_valide = sum(Decimal(str(e.montant_valide or 0)) for e in valid_entities)
                        sum_montant_planifiee = sum(Decimal(str(e.montant_planifiee or 0)) for e in valid_entities)
                        
                        # Mettre à jour l'institution
                        inst.process_valid = total_inst
                        inst.montant_valide = Decimal(sum_montant_valide)
                        inst.taux_financier_valide = (
                            sum_montant_valide / sum_montant_planifiee
                        ) if sum_montant_planifiee else Decimal(0)
                        inst.save()
                        
                except Exception as e:
                    logger.error(f"Erreur dans update_institutional_entities: {e}")

            def update_hierarchy(current_entity, institution):
                try:
                    parent_relations = EntityHierachie.objects.filter(m_sub_entity=current_entity)
                    
                    if not parent_relations.exists():
                        return  # Fin de la hiérarchie

                    for relation in parent_relations:
                        parent_entity = relation.m_sup_entity
                        if not parent_entity:
                            continue
                        
                        # Récupérer tous les enfants du parent
                        child_relations = EntityHierachie.objects.filter(m_sup_entity=parent_entity)
                        
                        # --- PROTECTION : On filtre STRICTEMENT pour ignorer les sous-entités Null/None ---
                        child_entities = [rel.m_sub_entity for rel in child_relations if rel.m_sub_entity is not None]

                        # Calculer les totaux pour le parent en toute sécurité
                        total_parent = sum(
                            Decimal(str(entity.resultat_niveau_execution_valide or 0)) * Decimal(str(entity.ponderation or 0)) / Decimal(100)
                            for entity in child_entities
                        )

                        som_planifiee = sum(Decimal(str(entity.montant_planifiee or 0)) for entity in child_entities)
                        som_valide = sum(Decimal(str(entity.montant_valide or 0)) for entity in child_entities)

                        # Mettre à jour le parent
                        parent_entity.resultat_niveau_execution_valide = total_parent
                        parent_entity.montant_valide = Decimal(som_valide)
                        taux_financier_valide = (som_valide / som_planifiee) if som_planifiee else 0
                        parent_entity.taux_financier_valide = Decimal(taux_financier_valide)
                        parent_entity.save()

                        # Mise à jour institutionnelle
                        update_institutional_entities(parent_entity, institution)

                        # Continuer récursivement
                        update_hierarchy(parent_entity, institution)
                        
                except Exception as e:
                    logger.error(f"Erreur dans update_hierarchy: {e}")
                    raise

            # Appeler la fonction interne racine
            update_hierarchy(tache, actual_institution)

        except Exception as global_e:
            logger.error(f"Erreur générale : {global_e}")

                #return JsonResponse({'success': True, 'message': 'Rapport validé avec succès'})
        
    except Exception as e:
        logger.error(f"Erreur dans valid_rapport: {str(e)}", exc_info=True)
        
      
    index = 0
    if request.method == "POST":
        m_commentaire = request.POST.get('opera_valider_comment')
        file = request.POST.get('file')
        # date_realisation = date.today()
        # date_realisation = datetime.today().date()
        save_historic = HistoricRACI.objects.create(m_commentaire=m_commentaire,
                                                    m_operation_id=request.POST['opera_valider_id'], m_role='A', etat_transaction=False)
        save_historic.save()
        operation_rapports=OperationRapport.objects.create(piece_jointe=file,operation_id=request.POST['opera_valider_id'])
        operation_rapports.save()
        
       
        dj_messages.success(request,'Feed-back Retourne avec Succes')
        return redirect('/accountable/')
      
    try:
        periode = operation.periodes()
        desc_tmp = periode.desc_split()
        desc_tmp.append("")
        for i in desc_tmp:
            if i in ['9', '0']:
                pass
            elif i == '1':
                desc_tmp[index] = '2'
                request.session['validation_done'] = 1
                break
            index += 1
        desc_tmp = "_".join(desc_tmp)
        periode.m_desc_realisation = desc_tmp
        periode.save()
    except:
        pass
    operation.save()

    subject = " Evolution " + str(operation)
    message_context = {
        'operation': operation,
    }
    message = render_to_string('mails/inform_evolution.html', message_context)

    email_from = settings.EMAIL_HOST_USER
    recipient_list = [operation.personnel.bd_user.email, ]
    if operation.informed != None:
        recipient_list.append(operation.informed.bd_user.email)
    msg = EmailMessage(subject, message, email_from, recipient_list)
    msg.content_subtype = 'html'
    try:
        msg.send()
        send = '0'
    except:
        send = '1'

    return redirect('/operations/')


def _dec(x):
    """None, float, int, Decimal, texte → Decimal (0 si vide ou invalide). Évite les mélanges Decimal / float."""
    try:
        return Decimal(str(x if x not in (None, '') else 0))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(0)


def _email_de(personnel):
    """Adresse e-mail d'une fiche personnel, ou None (pas de plantage si la fiche ou le compte manque)."""
    if personnel is None:
        return None
    for attr in ('bd_user', 'm_user'):
        compte = getattr(personnel, attr, None)
        if compte is not None and getattr(compte, 'email', ''):
            return compte.email
    return getattr(personnel, 'mail', None) or None


def _recalculer_hierarchie_validee(depart, institution):
    """Remonte la hiérarchie et recalcule les valeurs VALIDÉES de chaque parent (une fois chacun, sans boucle)."""
    vus, a_traiter = set(), [depart]
    while a_traiter:
        courante = a_traiter.pop()
        for relation in EntityHierachie.objects.filter(m_sub_entity=courante).select_related('m_sup_entity__m_type_entity'):
            parent = relation.m_sup_entity
            if parent is None or parent.pk in vus:
                continue
            vus.add(parent.pk)

            enfants = [r.m_sub_entity for r in EntityHierachie.objects.filter(m_sup_entity=parent).select_related('m_sub_entity') if r.m_sub_entity]
            som_planifiee = sum((_dec(e.montant_planifiee) for e in enfants), Decimal(0))
            som_valide = sum((_dec(e.montant_valide) for e in enfants), Decimal(0))
            parent.resultat_niveau_execution_valide = sum((_dec(e.resultat_niveau_execution_valide) * _dec(e.ponderation) / 100 for e in enfants), Decimal(0))
            parent.montant_valide = som_valide
            parent.taux_financier_valide = (som_valide / som_planifiee) if som_planifiee else Decimal(0)
            parent.save()

            type_entite = parent.m_type_entity
            if InsitutionEntities.objects.filter(m_entity_type=type_entite, m_institution=institution, m_hierachie=0).exists():
                # ⚠ À vérifier : ce filtre prend les entités de ce type dans TOUTES les institutions.
                entites = list(Entity.objects.filter(m_type_entity=type_entite).distinct())
                s_valide = sum((_dec(e.montant_valide) for e in entites), Decimal(0))
                s_planif = sum((_dec(e.montant_planifiee) for e in entites), Decimal(0))
                institution.process_valid = sum((_dec(e.resultat_niveau_execution_valide) * _dec(e.ponderation) / 100 for e in entites), Decimal(0))
                institution.montant_valide = s_valide
                institution.taux_financier_valide = (s_valide / s_planif) if s_planif else Decimal(0)
                institution.save()

            a_traiter.append(parent)


@login_required
def in_valid_rapport(request):
    if request.method != 'POST':
        dj_messages.error(request, "Méthode non autorisée.")
        return redirect('/accountable/')

    try:
        # ---- 1. Contrôles : rien n'est modifié tant qu'ils ne passent pas ----
        opera_invalider_id = (request.POST.get('opera_invalider_id') or '').strip()
        if not opera_invalider_id.isdigit():
            raise ValueError("Opération introuvable.")
        operation = Operation.objects.select_related('tache', 'accountable', 'personnel', 'informed').filter(id=int(opera_invalider_id)).first()
        if operation is None:
            raise ValueError("Opération introuvable.")

        context = basis(request)
        actual_institution = context.get('actual_institution')
        if not actual_institution:
            raise ValueError("Institution actuelle introuvable.")
        if not peut_agir_sur_operation(request, operation):
            raise ValueError("Cette opération n'appartient à aucune de vos institutions.")
        actual_institution = operation.m_institution or actual_institution

        # Seul l'approbateur (A) de l'opération, ou un superutilisateur, peut invalider
        moi = getattr(request.user, 'personnel', None)
        if not request.user.is_superuser and (operation.accountable_id is None or moi is None or operation.accountable_id != moi.id):
            raise PermissionError("Seul l'approbateur de cette opération peut invalider son rapport.")

        tache = operation.tache
        if tache is None:
            raise ValueError("Cette opération n'est rattachée à aucune tâche.")

        m_commentaire = (request.POST.get('opera_invalider_comment') or '').strip()
        if not m_commentaire:
            raise ValueError("Indiquez le motif de l'invalidation : l'agent en a besoin pour corriger.")

        # ---- 2. Écritures : tout ou rien ----
        with db_transaction.atomic():
            operation_rapport_id = (request.POST.get('operation_rapport') or '').strip()
            if operation_rapport_id.isdigit():
                OperationDetails.objects.filter(id=int(operation_rapport_id)).update(etat=0)

            operation.etat = '0'
            operation.statut = '0'
            operation.niveau_execution_valide = 0
            operation.resultat_niveau_execution_valide = 0
            operation.montant_valide = 0
            if hasattr(operation, 'date_validation'):
                operation.date_validation = None
            operation.save()

            ids_sources = [int(x) for x in request.POST.getlist('source_financement') if str(x).strip().isdigit()]
            if ids_sources:
                FinancementOperation.objects.filter(operation=operation, source_financement_id__in=ids_sources).update(montant_valide=Decimal('0'))

            ops = list(Operation.objects.filter(tache=tache))
            montant_valide = sum((_dec(op.montant_valide) for op in ops), Decimal(0))
            montant_planifie = sum((_dec(op.montant_total_source_financement) for op in ops), Decimal(0))
            tache.taux_financier_valide = (montant_valide / montant_planifie) if montant_planifie else Decimal(0)
            tache.montant_valide = montant_valide
            tache.resultat_niveau_execution_valide = sum((_dec(op.resultat_niveau_execution_valide) for op in ops), Decimal(0))
            tache.save()

            _recalculer_hierarchie_validee(tache, actual_institution)   # une erreur ici annule TOUT (plus de demi-invalidation)

            # ← historique daté du rejet + jalons remis dans leur état d'avant la soumission (même transaction)
            apres_rejet_operation(operation, moi, m_commentaire, action='rejet',
                                  role=getattr(operation.accountable, 'nom', '') or getattr(moi, 'nom', ''))

            

            # ---- 3. E-mail : envoyé seulement si tout a été enregistré ----
            destinataires = [e for e in {_email_de(operation.personnel), _email_de(operation.informed)} if e]
            if destinataires:
                html = render_to_string('mails/operation_invalid.html', {'operation': operation, 'commentaire': m_commentaire})
                sujet = "Rapport non validé - " + str(operation)

                def _envoyer():
                    try:
                        msg = EmailMessage(sujet, html, settings.EMAIL_HOST_USER, destinataires)
                        msg.content_subtype = 'html'
                        msg.send()
                    except Exception:
                        logger.exception("in_valid_rapport : e-mail non envoyé (opération %s)", operation.id)

                db_transaction.on_commit(_envoyer)

        dj_messages.success(request, 'Rapport invalidé. L’agent a été prévenu.' if destinataires else 'Rapport invalidé (aucune adresse e-mail pour prévenir l’agent).')
        return redirect('/accountable/')

    except (ValueError, PermissionError) as e:
        dj_messages.error(request, str(e))
        return redirect('/accountable/')
    except Exception:
        logger.exception("Erreur dans in_valid_rapport")
        dj_messages.error(request, "L'invalidation a échoué. Rien n'a été modifié ; réessayez ou contactez l'administrateur.")
        return redirect('/accountable/')


def profile(request):
    template = "profile.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay


    if not actual_institution:
        return redirect('/no_institution/')
    context["personnel"] = request.user.personnel
    return render(request, template, context)


def operations_details(request, operation_id):
    template = "operations_details.html"
    # ← ajout : opération d'une autre institution de la personne → bascule, puis réaffichage ; hors de ses institutions → refus
    _op = Operation.objects.filter(id=operation_id).first()
    if _op is None or not peut_agir_sur_operation(request, _op):
        dj_messages.error(request, "Cette opération n'appartient à aucune de vos institutions.")
        return redirect('/alert_notifs/0/0/')
    if basculer_vers_operation(request, _op):
        return redirect(request.get_full_path())
    context = basis(request)
    operations_details_file=OperationFile.objects.all()
    context['operations_details_file']=operations_details_file
    dataset=DataSet.objects.filter(m_institution_id=context['actual_institution'])
    context['dataset'] = dataset
    periode=Periode.objects.all()
    context['periode']=periode
    periode_ok=PeriodeOk.objects.all()
    context['periode_ok']=periode_ok
    structure_s=Structure.objects.all()
    context['structure_s']=structure_s
    operation = Operation.objects.get(id=operation_id)
    actual_institution = context['actual_institution']
    context['devise'] = Devise.objects.filter(institution=actual_institution)
    financement_operation = FinancementOperation.objects.filter(operation = operation_id)
    context['financement_operation'] = financement_operation
    maintenant = timezone.now()
    context['fields'] = FieldsTaks.objects.filter(institution=actual_institution)

    operation_dataset = DataSetOperation.objects.filter(operation_id=operation_id).count()
    context['operation_dataset'] = operation_dataset

    context['operation_dataset_brouillon'] = DataSetOperation.objects.filter(operation_id=operation_id, statut='BROUILLON').count()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay


    linked_dataset = operation.dataset.all()
    context['linked_dataset'] = linked_dataset
    if operation.institution() != context['actual_institution']:
        request.user.personnel.actual_institution = operation.institution()
        request.user.personnel.save()
        context = basis(request)
    lines = list()

    tache = operation.tache
    if actual_institution.default_options != True:
        try:
            i = 0
            for th in actual_institution.operations_modules().fill_fields_rapp():
                a = th
                if a["type"] == "choix":
                    a["extras"] = operation.get_value(a["field"])
                lines.append(a)
            aggs2 = tache.aggregates2()
            for a in aggs2:
                lines[i]["field"] = a
                i += 1
        except:
            pass
    context["lines"] = lines

    tache = operation.tache
    context['operation'] = operation
    context['tache'] = tache
    context['institutions'] = Institution.objects.filter()
    context['menu'] = 'o'
    return render(request, template, context)


def history(request, dates="#"):
    template = "history.html"
    context = basis(request)
    operation_rapport=OperationRapport.objects.all()
    context['operation_rapport']=operation_rapport
    operation=Operation.objects.filter(m_institution_id=context['actual_institution'],etat="2")
    context['operation']=operation

    personnel=Personnel.objects.filter(actual_institution_id=context['actual_institution'])
    context['personnel']=personnel
    categorie = Categorie.objects.filter(institution_id=context['actual_institution'])
    context['categorie']=categorie

    sous_categorie= Sous_categorie.objects.filter(institution_id=context['actual_institution'])
    context['sous_categorie'] = sous_categorie
    entity = InsitutionEntities.objects.filter(m_institution=context['actual_institution']).select_related(
        'm_institution').last().m_entity_type
    tasks = entity.lines()
    if context['actual_institution'].default_options == True:
        context['fields'] = [entity.m_nom, 'Operation', 'Personnel', 'Rapport Technique', 'Date']
        unsorted_results = list()
        for t in tasks:
            for o in t.operations():
                aka = OperationRapport.objects.filter(operation__id=o.id)
                for o2 in aka:
                    unsorted_results.append(o2)
    else:
        if context["actual_institution"].repeat_mode == True:
            template = "history_rapport.html"
            tasks = context["actual_institution"].taches()
            context["taches"] = tasks

            context['menu'] = 'h'
            # context['dates'] = dates
            paginator_o = Paginator(tasks, 10)
            page_number_o = request.GET.get('page')
            elements_page = paginator_o.get_page(page_number_o)
            # oeuvres_date
            context['pages_o'] = elements_page
            context['num_pages'] = paginator_o.num_pages
            context['page_range'] = paginator_o.page_range
            """
			paginator_o = Paginator(sorted_result,10)
			page_number_o = request.GET.get('page')
			elements_page = paginator_o.get_page(page_number_o)
			#oeuvres_date
			context['pages_o']=elements_page
			context['num_pages']=paginator_o.num_pages
			context['page_range']=paginator_o.page_range
			"""
        else:
            tmpas = context['actual_institution'].operations_modules().fill_fields_rapp()
            aggregates = list()
            for t in tmpas:
                if t['type'] == 'choix':
                    aggregates.append(t['extras'])
                else:
                    aggregates.append(t['field'])
            context['fields'] = [entity.m_nom, context['actual_institution'].operations_name] + aggregates + [
                'Personnel', 'Date']

            unsorted_results = list()
            for t in tasks:
                for o in t.operations():
                    unsorted_results.append(o)

            sorted_result = sorted(unsorted_results, key=lambda t: t.date_creation)
            if dates != "#":
                start_date = request.POST['start_date']
                end_date = request.POST['end_date']
                context['start_date'] = start_date
                context['end_date'] = end_date

                start_date = start_date.split("-")
                end_date = end_date.split("-")
                start_date = [int(elt) for elt in start_date]
                end_date = [int(elt) for elt in end_date]

                result = list()
                for t in sorted_result:
                    start_date_cmp = start_date == list() or (
                                t.date_creation.year > start_date[0] or t.date_creation.year == start_date[
                            0] and t.date_creation.month > start_date[1] or t.date_creation.year == start_date[
                                    0] and t.date_creation.month == start_date[1] and t.date_creation.day >= start_date[
                                    2])
                    end_date_cmp = end_date == list() or (
                                t.date_creation.year < end_date[0] or t.date_creation.year == end_date[
                            0] and t.date_creation.month < end_date[1] or t.date_creation.year == end_date[
                                    0] and t.date_creation.month == end_date[1] and t.date_creation.day <= end_date[2])

                    if start_date_cmp and end_date_cmp:
                        result.append(t)
            sorted_result = result

            context['lines'] = sorted_result
            context['nb_lines'] = len(sorted_result)
            context['institutions'] = Institution.objects.filter()
            context['menu'] = 'h'
            context['dates'] = dates
            paginator_o = Paginator(sorted_result, 10)
            page_number_o = request.GET.get('page')
            elements_page = paginator_o.get_page(page_number_o)
            # oeuvres_date
            context['pages_o'] = elements_page
            context['num_pages'] = paginator_o.num_pages
            context['page_range'] = paginator_o.page_range
    return render(request, template, context)


@login_required(login_url='/log_account')
def decision(request, nature="#", operation_id=0, operation_rapport_id=None):
    context = basis(request)

    if nature == "o":
        template = "decision_rapport.html"
        operation = Operation.objects.get(id=operation_id)

        if operation.institution() != context["actual_institution"]:
            # ← corrigé : la bascule n'a lieu que vers une institution de la personne (avant : n'importe laquelle)
            if not basculer_vers_operation(request, operation):
                dj_messages.error(request, "Cette opération n'appartient à aucune de vos institutions.")
                return redirect('/alert_notifs/0/0/')
            context = basis(request)

        if context["actual_institution"].repeat_mode == True:
            template = "decision_rapport.html"
            operation_historic = HistoricRACI.objects.filter(m_operation_id=operation)
            context['operation_historic'] = operation_historic
            dataset=DataSet.objects.all()
            context['dataset']=dataset
            data_operations=operation.dataset.all()
            context['data_operations'] = data_operations
            structure = Structure.objects.all()
            context['structure'] = structure
            periode = Periode.objects.all()
            context['periode'] = periode
            periode_ok = PeriodeOk.objects.all()
            nature_operation = NatureOperation.objects.all()
            context['nature_operation'] = nature_operation
            categorie_operation = CategorieOperation.objects.filter(institution=context['actual_institution'])
            context['categorie_operation'] = categorie_operation
            context['periode_ok'] = periode_ok
            financement_operation = FinancementOperation.objects.filter(operation = operation)
            context['devise'] = Devise.objects.filter(institution=context['actual_institution'])
            
            rapport= OperationRapport.objects.filter(operation=operation)
            context['rapport_fichier'] = RapportFichier.objects.filter(rapport__in=rapport)
            context['financement_operation'] = financement_operation
           
            if operation_rapport_id == None:
                operation_rapport = operation.get_operation_details_invalid().last()
                context["operation_rapport"] = operation_rapport

        context['operation'] = operation
        context['tache'] = operation.tache
    else:
        context["entity"] = Entity.objects.get(id=int(element_id))
        template = "decision_plus.html"

    return render(request, template, context)


def assistance(request):
    template = "assistance.html"
    return render(request, template)    


@login_required(login_url='/log_account')
def evaluer(request, hierachie="0", gest_id=0, search=None, specifi_id=None):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    hierachie = int(hierachie)
    if specifi_id == None:
        if hierachie != -1:
            inst_entity_obj = InsitutionEntities.objects.filter(
                m_hierachie=hierachie,
                m_institution=context['actual_institution']
            ).first()
            if not inst_entity_obj:
                context['error_type'] = "Niveau hiérarchique inexistant"
                context['gest_id'] = hierachie
                return render(request, "entity_not_found.html", context)
            entity = inst_entity_obj.m_entity_type
        else:
            entity = InsitutionEntities.objects.filter(m_institution=context['actual_institution']).last().m_entity_type
        context['entity'] = entity
        context['hierachie'] = hierachie
        context['hierachy'] = hierachie
        if gest_id == 0:
            elements = entity.lines()
        else:
            get_e = Entity.objects.get(id=int(gest_id))
            context['base_val'] = get_e
            elements = list(get_e.sub_entities())
            context['sup_hierachy'] = list()
            for t in get_e.sup_hierachie():
                context['sup_hierachy'].append(t)
            context['sup_hierachy'].append(get_e)

        if search != None:
            tmp = elements
            elements = list()
            for t in tmp:
                if search in t.m_value_fields:
                    elements.append(t)
    else:
        a_entity = Entity.objects.get(id=specifi_id)
        entity = a_entity.m_type_entity
        context['entity'] = entity
        context['hierachie'] = hierachie
        context['hierachy'] = hierachie
        elements = [a_entity]

    paginator_o = Paginator(elements, 10)
    elements_page = paginator_o.get_page(request.GET.get('page'))

    dataelts = DataElement.objects.filter(m_institution=context["actual_institution"])
    context["indi_options"] = entity.indicateurs
    try:
        context["indi_options"][0] == None
        context["no_secund"] = False
    except:
        context["no_secund"] = None

    context['menu'] = 'g'
    context['g_v'] = 'i2'
    context['gest_id'] = gest_id
    context['gest_val'] = hierachie
    context['gest_val_1'] = hierachie + 1
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    context['dataelts'] = dataelts
    context['dataelts2'] = dataelts.exclude(m_default_value=None)
    context['periode_ok'] = PeriodeOk.objects.all()
    context['periode'] = Periode.objects.all()
    context['structure'] = Structure.objects.filter(institution_id=actual_institution)

    indicateur_valeur = IndicateurValeur.objects.filter(institution_id=actual_institution, type_donnee='valeur_form')
    indicateur = Indicateur.objects.filter(m_institution_id=actual_institution)

    # 1. Total déclaré par indicateur : une seule requête
    somme_valeurs = dict(
        indicateur_valeur.values_list('indicateur_id').annotate(total=Sum('valeur'))
    )

    context['indicateur_valeur'] = indicateur_valeur
    context['somme_valeurs'] = somme_valeurs

    # 2. Liste paginée des indicateurs : paramètre à part (?page_ind=)
    paginator = Paginator(indicateur, 6)
    try:
        indicateurs_page = paginator.page(request.GET.get('page_ind'))
    except PageNotAnInteger:
        indicateurs_page = paginator.page(1)
    except EmptyPage:
        indicateurs_page = paginator.page(paginator.num_pages)
    context['indicateur'] = indicateurs_page
    context['groupe_indicateur'] = GroupeIndicateur.objects.only('libelle')

    return render(request, "evaluer.html", context)


def duplicate_institution(request):
     if request.method == 'POST':
         try:
             institution_duplicate = request.POST.get('institution_duplicate')


             institution = Institution.objects.get(id=int(institution_duplicate))
             institution.save()
             dj_messages.succes(request, 'duplication reussie')
         except Exception as e:
             dj_messages.error(request,f'erreur survenue aucours de la duplication')
             return redirect(request.META.get('HTTP_REFERER','/'))
     return redirect(request.META.get('HTTP_REFERER','/'))


@login_required(login_url='/log_account')
def dataelts_edit(request, elt_id):
    template = "dataelts_edit.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    indicateurs = Indicateur.objects.filter()
    dataelts = DataElement.objects.filter(id=elt_id).first()
    context['indicateurs'] = indicateurs
    context['dataelts'] = dataelts
    periode = PeriodeOk.objects.all().distinct('nom')
    data_elts = DataElement.objects.filter(m_institution = actual_institution)
    context['periode'] = periode
    context['data_elts'] = data_elts
    return render(request, template, context)


def ajax_form(request):
    dF = DataSet.objects.get(id=int(request.GET.get("id_dataset")))
    # dF = indicateur.dataset()
    structures = list()
    structure_id = list()
    for s in dF.m_structures.filter():
        structures.append(str(s))
        structure_id.append(s.id)
    data = {
        'periode': dF.periodicite_id,
        'subperiode': dF.m_sub_periode,
        'structures': structures,
        'structures_id': structure_id,
        'form': dF.m_formulaire,
        'm_start_date': dF.m_start_date

    }
    return JsonResponse(data, safe=False)


def search_tache(request):
    template = "tache_non.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    liste_operation = Operation.objects.filter(m_institution_id=actual_institution)

    if request.method == 'POST':
        operation = Operation.objects.filter(m_institution=actual_institution)

        date = request.POST.get('echeance', '')
        personnel_id = request.POST.get('personnel', 'all')
        operation_id = request.POST.get('operation', 'all')

        if date:
            operation = operation.filter(date_echeance=date)
        if personnel_id != 'all':
            operation = operation.filter(personnel__id=personnel_id)
        if operation_id != 'all':
            operation = operation.filter(id=operation_id)

        context.update({
            'operation': operation,
            'actual_institution': actual_institution,
            'liste_operation':liste_operation
        })


    personnel = Personnel.objects.filter(actual_institution=actual_institution)


    return render(request, template, context)


def Avis_informed(request, id=0):
    context = basis(request)
    template = "avis_informed.html"
    operation = Operation.objects.get(id=int(id))
    context['operation'] = operation
    operation_historic = HistoricRACI.objects.all()
    context['operation_historic'] = operation_historic
    operation_rapport = OperationRapport.objects.all()

    context["operation_rapport"] = operation_rapport
    return render(request, template, context)


def tache_consulted(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')

    operation_personnel_consulted = PersonnelConsulted.objects.filter(etat=0, consulted=request.user.personnel) | PersonnelConsulted.objects.filter(etat=1, consulted=request.user.personnel)
    context['operation_personnel_consulted'] = operation_personnel_consulted
    personnel=Personnel.objects.filter(actual_institution=actual_institution.id)
    context['personnel']=personnel
    template = "tache_consulted.html"
    return render(request, template, context)


def edit_data(request, id):
    if request.method != "POST":
        return redirect('../dataelts')

    data_element = get_object_or_404(DataElement, pk=id)

    # récupération
    nom_donnee = request.POST.get('nom_donne')
    data_eltype = request.POST.get('data_eltype')
    aggregation = request.POST.get('aggregation')
    nature_donne = request.POST.get('nature_donne')
    default_value = request.POST.get('default_value')

    # ✅ checkbox FIX
    is_cumul = request.POST.get('null_conserv') is not None

    periode_debut_id = request.POST.get('periode_debut')
    periode_fin_id = request.POST.get('periode_fin')
    association = request.POST.get('association')

    # ✅ validation cumul
    if is_cumul:
        if not periode_debut_id or not periode_fin_id:
            dj_messages.error(request, "Veuillez sélectionner les périodes.")
            return redirect(f'/edit_data/{id}')

    # conversion valeur
    try:
        default_value = int(default_value) if default_value else None
    except:
        default_value = None

    # update champs
    data_element.m_name = nom_donnee
    data_element.m_value_type = data_eltype
    data_element.m_aggregation_type = aggregation
    data_element.m_default_value = default_value
    data_element.m_domain_type = nature_donne
    data_element.is_zero_collect = is_cumul
    data_element.is_calcul = request.POST.get('is_calcul') is not None

    # logique cumul
    if is_cumul:
        data_element.periode_debut = get_object_or_404(PeriodeOk, pk=int(periode_debut_id))
        data_element.periode_fin = get_object_or_404(PeriodeOk, pk=int(periode_fin_id))
        data_element.define = True

        if association:
            data_element.parent = get_object_or_404(DataElement, pk=int(association))
        else:
            data_element.parent = None

    else:
        data_element.periode_debut = None
        data_element.periode_fin = None
        data_element.parent = None
        data_element.define = False


    data_element.save()

    dj_messages.success(request, "Modification réussie")
    return redirect('/dataelts/')


def count_persos(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    perso = request.user.personnel.id

    count_persos = Operation.objects.filter(m_institution_id=actual_institution, etat="2",is_deleted=False).count()
    return JsonResponse({'count_persos': count_persos})


def count_accountable(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    perso = request.user.personnel.id
    operation = Operation.objects.all()
    m_operation_consulted = Operation.objects.filter(m_institution_id=actual_institution, etat="1").count()
    return JsonResponse({'m_operation_consulted': m_operation_consulted})


def roles(request, search=None):
    template = "roles.html"
    fields_personnel = ['Photos', 'Nom', 'Prenom', 'Adresse Mail', 'Structure', 'Fonction', '']
    fields_roles = ['Role', 'Description', 'Permissions',
                    'Entite']
    personnel = Personnel.objects.filter()
    context = basis(request)
    roles = Role.objects.filter(actual_institution=context['actual_institution']).select_related('actual_institution')
    if search != None:
        roles = roles.filter(nom__contains=search)
    context[
        'entity'] = 'Role'
    context['fields1'] = fields_personnel
    context['personnel'] = personnel
    context['fields'] = fields_roles
    context['lines'] = roles
    context['g_v'] = 'r'
    context['g_vs'] = 'r2'
    return render(request, template, context)


def consult_oper(request):
    if request.method != "POST":
        dj_messages.error(request, "Invalid request method. Please use POST.")
        return redirect("/error_page/")  # Redirect to operations page on error

    try:
        operation_id = int(request.POST["operation"])
        operation = Operation.objects.get(pk=operation_id)  # Use primary key (pk) for safety

        observations = request.POST["observations"]
        file = request.FILES.get('file', None)  # Handle optional file

        oC = OperationConsulted(m_operation=operation, m_observations=observations, file=file)
        oC.save()

        save_avis = HistoricRACI.objects.create(
            m_commentaire=observations,  # Use 'observations' for consistency
            m_role="C",
            m_operation_id=operation_id,
            file=file
        )
        save_avis.save()

        dj_messages.success(request, "Operation successfully consulted and rapport created!")

    except (ValueError, Operation.DoesNotExist):
        dj_messages.error(request, "Invalid operation ID or operation not found.")

    return redirect("/operations/")


# ---------- Outils (← ajout) ----------
def code_sexe(valeur):
    """'F', 'Femme', 'féminin', 'female'… → 'F' ; 'M', 'Homme', 'Masculin', 'male'… → 'M' ; vide ou autre → 'N'."""
    t = unicodedata.normalize('NFD', str(valeur or '')).encode('ascii', 'ignore').decode().strip().lower()
    if t[:1] == 'f':
        return 'F'
    if t[:1] in ('m', 'h'):
        return 'M'
    return 'N'


def compte_sexes(qs):
    """{'F', 'M', 'N', 'total'} : chaque personne comptée une seule fois (même rattachée à plusieurs structures)."""
    c = {'F': 0, 'M': 0, 'N': 0}
    for l in Personnel.objects.filter(id__in=qs.values('id')).values('sexe').annotate(n=Count('id')):
        c[code_sexe(l['sexe'])] += l['n']
    c['total'] = c['F'] + c['M'] + c['N']
    return c


def filtre_sexe(qs, code):
    """Garde un genre, quelle que soit l'écriture en base (F, Femme, féminin…)."""
    valeurs = [v for v in set(qs.values_list('sexe', flat=True)) if v is not None and code_sexe(v) == code]
    filtre = Q(sexe__in=valeurs)
    if code == 'N':
        filtre |= Q(sexe__isnull=True)
    return qs.filter(filtre)


def photo_reelle(personnel, image_generique):
    """La photo de l'agent, ou None s'il n'en a pas (ou s'il a seulement l'ancienne image générique « USR »).
    Sans photo, la page affiche le logo de l'institution."""
    photo = getattr(personnel, 'photo', None)
    if not photo or (image_generique and photo.name == image_generique):
        return None
    return photo


def personnels(request, name=None, lis_peros=None):
    template = "roles.html"
    context = basis(request)

    institution = context.get('actual_institution')
    if not institution:
        return render(request, template, context)

    # =========================
    # 🔎 BASE QUERYSET & SEARCH
    # =========================
    # Tous les personnels de l'institution (via les structures), sans doublons
    base_personnels_qs = Personnel.objects.filter(
        personnel_structure__m_structure__institution=institution
    ).distinct()

    # Recherche dans TOUT le registre : ?q=… (champ de recherche de la page) ou name (votre URL)   ← corrigé
    q = (request.GET.get('q') or name or '').strip()[:100]
    personnels_qs = base_personnels_qs
    for mot in q.split()[:5]:                      # « Jean Dupont » : chaque mot doit être trouvé
        personnels_qs = personnels_qs.filter(
            Q(prenom__icontains=mot) | Q(nom__icontains=mot) | Q(mail__icontains=mot) | Q(tel__icontains=mot)
        )

    # Filtre de genre sur tout le registre : ?sexe=F / M / N   ← ajout
    sexe = request.GET.get('sexe') if request.GET.get('sexe') in ('F', 'M', 'N') else ''
    compte_liste = compte_sexes(personnels_qs)     # chiffres des boutons Tous / Femmes / Hommes (avec la recherche)
    if sexe:
        personnels_qs = filtre_sexe(personnels_qs, sexe)

    personnels_qs = personnels_qs.order_by('nom', 'prenom', 'id')   # ← corrigé : pages stables

    # =========================
    # 📄 PAGINATION (Database Level)
    # =========================
    # Ancienne image générique copiée dans les fiches sans photo : traitée comme « pas de photo »   ← ajout
    generique = OperaFile.objects.filter(m_name="USR").first()
    image_generique = generique.m_file.name if generique and generique.m_file else None

    paginator = Paginator(personnels_qs, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # Construction des lignes pour la page courante
    lines = []
    for personnel in page_obj:
        lines.append({
            'id': personnel.id,
            'photo': photo_reelle(personnel, image_generique),   # ← corrigé : None → logo de l'institution
            'prenom': personnel.prenom,
            'nom': personnel.nom,
            'tel': personnel.tel,
            'mail': personnel.mail,
            'sexe': code_sexe(getattr(personnel, 'sexe', '')),   # ← corrigé : 'F', 'M' ou 'N', même règle que les chiffres
            'genre': getattr(personnel, 'genre', ''),
            'nationalite': getattr(personnel, 'nationalite', ''),
            'get_function': personnel.get_function(institution.id),
            'get_structure': personnel.get_structure(institution.id)
        })

    context.update({
        'entity': 'Personnel',
        'fields': ['', 'Nom', 'Prenom', 'Telephone', 'Email', 'Fonction', 'Structures'],
        'personnel_filter': page_obj,
        'num_pages': paginator.num_pages,
        'page_range': paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1),   # ← corrigé : 1 … 4 5 6 … 20
        'lines': lines,
        'q': q,                                    # ← ajout
        'sexe': sexe,                              # ← ajout
        'compte_liste': compte_liste,              # ← ajout
    })

    # =========================
    # 📊 STATS (OPTIMISÉ)
    # =========================
    now = timezone.now()

    context['operations_delay'] = Operation.objects.filter(
        date_echeance__lt=now,
        m_institution=institution,
        etat=0
    ).count()


    # =========================
    # 🎯 UI STATE & FILTERS
    # =========================
    roles_qs = Role.objects.filter(actual_institution=institution)
    structures_qs = Structure.objects.filter(institution=institution)

    context.update({
        'menu': 'g',
        'g_v': 'p2',
        'g_vs': 'p2',
        'roles': roles_qs,
        'searches': [
            {
                'label': 'Fonction',
                'values': roles_qs
            },
            {
                'label': 'Structure',
                'values': structures_qs
            }
        ]
    })

    # =========================
    # 💾 EXACT COUNTS & SESSION FLASH
    # =========================
    perso_id = request.session.get('perso_saved')

    # ← corrigé : même règle partout (avant : « féminin », « f », « Masculin »… n'étaient comptés nulle part)
    total = compte_sexes(base_personnels_qs)
    context.update({
        'members_count': total['total'],
        'country_members_female': total['F'],
        'country_members_male': total['M'],
        'country_members_non_renseigne': total['N'],   # ← ajout : genre vide, affiché au lieu de disparaître
    })

    # Nationalités sur tout l'effectif (← ajout ; avant : les 10 agents de la page)
    try:
        rep = list(Personnel.objects.filter(id__in=base_personnels_qs.values('id'))
                   .values('nationalite').annotate(n=Count('id')).order_by('-n'))
        nat = [[(r['nationalite'] or '').strip() or 'Non renseignée', r['n']] for r in rep[:4]]
        if len(rep) > 4:
            nat.append(['Autres', sum(r['n'] for r in rep[4:])])
        context['nationalites'] = nat
    except Exception:                              # pas de champ nationalite : la page se replie sur la page affichée
        context['nationalites'] = None

    if perso_id:
        try:
            context['perso_saved'] = True
            context['perso_get'] = perso = Personnel.objects.get(id=perso_id)
            # ← ajout : de quoi remplir la fenêtre « fiche de l'agent » ouverte après l'enregistrement
            context['perso_statut'] = request.session.get('perso_statut') or 'nouveau'
            context['perso_f'] = code_sexe(getattr(perso, 'sexe', '')) == 'F'          # accords : ajouté / ajoutée
            context['perso_fonction'] = perso.get_function(institution.id)
            context['perso_structure'] = perso.get_structure(institution.id)
            context['perso_photo'] = photo_reelle(perso, image_generique)                # None → logo de l'institution
        except Personnel.DoesNotExist:
            pass
        request.session['perso_saved'] = None
        request.session['perso_statut'] = None

    return render(request, template, context)


def duplicate(request):
    generator_d = request.POST['generator_d']
    response = ""
    if generator_d == 'e':
        value = request.POST['dup_id']
        entity = Entity.objects.get(id=int(value))
        link = request.POST['link']
        response = redirect(link)
        # new = int(request.POST['new_dup'])
        new = 0
        try:
            name = request.POST['nom_dup']
            if name in [None, '']:
                name = "#"
        except:
            name = "#"
        try:
            relogic_dup = int(request.POST['relogic_dup'])
        except:
            relogic_dup = 0

        if relogic_dup == 0:
            duplicate_entity(entity, name)
        else:
            duplicate_entity_logic(entity, name)

    elif generator_d == 'o':
        value = request.POST['dup_id']
        entity = Operation.objects.get(id=int(value))
        link = request.POST['link']
        response = redirect(link)  # redirect("/taches/"+str(operation.m_tache.id))
        try:
            name = request.POST['nom_dup']
            if name in [None, '']:
                name = "#"
        except:
            name = "#"
        o2 = duplicate_operation(entity, name)
        o2.tache = entity.tache
        try:
            relogic_dup = (request.POST['reraci_dup'])
            r_personnel = Personnel.objects.get(id=int(request.POST["perso"]))
            r_accountable = Personnel.objects.get(id=int(request.POST["accountable"]))
            r_consulted = Personnel.objects.get(id=int(request.POST["consulted"]))
            r_informed = Personnel.objects.get(id=int(request.POST["informed"]))
            o2.personnel = r_personnel
            o2.accountable = r_accountable
            o2.consulted = r_consulted
            o2.informed = r_informed
        except:
            relogic_dup = 0
        o2.save()

    elif generator_d == 'i':
        values = request.POST['values_d'].split("|")
        response = redirect("/institution/")
        try:
            entity_dup = request.POST['entity_dup']
        except:
            entity_dup = "0"
        for v in values[:-1]:
            ins = Institution.objects.get(id=int(v))
            tmp = ins
            tmp.id = None
            tmp.save()

            # entity Institutions
            ins_entities = InsitutionEntities.objects.filter(m_institution__id=int(v))
            for i in ins_entities:
                tmp11 = i.m_entity_type
                tmp11.id = None
                tmp11.save()
                tmp1 = InsitutionEntities(m_institution=tmp, m_hierachie=i.m_hierachie, m_entity_type=tmp11)
                tmp1.save()
                if entity_dup == '1':
                    for i2 in tmp11.lines():
                        tmp2 = i2
                        tmp2.m_type_entity = tmp11
                        if tmp11.is_tache:
                            tmp3 = Tache.objects.get(id=tmp2.id)
                            tmp3.m_type_entity = tmp11
                        tmp2.id = None
                        tmp3.id = None
                        tmp2.save()
                        tmp3.save()

            # structures
            structures = Structure.objects.filter(institution__id=int(v))
            for i in structures:
                tmp2 = i
                tmp2.id = None
                tmp2.institution = ins
                tmp2.save()

            # aggregates
            aggregates = Aggregate.objects.filter(m_institution__id=int(v)).first()
            if aggregates != None:
                tmp3 = aggregates
                tmp3.id = None
                tmp3.m_institution = ins
                tmp3.save()

            # roles
            roles = Role.objects.filter(actual_institution__id=int(v))
            for r in roles:
                tmp4 = r
                tmp4.id = None
                tmp4.actual_institution = ins
                tmp4.save()
        request.session['new_ins'] = 1
    return response


def _semaine_du_mois(jour):
    """← ajout : n° de la semaine dans le mois (semaines du lundi au dimanche ; la 1re contient le 1er du mois)."""
    premier = jour.replace(day=1)
    return (jour.day + premier.weekday() - 1) // 7 + 1


def compteurs_jalons(institution, aujourd_hui=None):
    """Compteurs du menu (page de base), calculés une seule fois dans basis() pour toutes les pages."""
    aujourd_hui = aujourd_hui or timezone.localdate()
    jalons = JalonOperation.objects.filter(operation__m_institution=institution, actif=True)
    return {
        'operations_delay': Operation.objects.filter(m_institution=institution, date_echeance__lt=aujourd_hui, etat=0).count(),
        'jalons_delay': jalons.filter(_non_realise(), date_delais__lt=aujourd_hui).count(),   # un rejet repasse en retard
        'jalons_a_valider': jalons.filter(taux_realise__isnull=False, statut_validation=JalonOperation.EN_ATTENTE).count(),
    }


def basis(request):
    permissions = list()
    actual_institution = None
    animate = None
    animate2 = None
    context = dict()

    # ← corrigé : request.session.get(...) au lieu de try / except nu (qui cachait aussi les vraies erreurs)
    if request.session.get('logged') == 1:
        request.session['logged'] = 0
        animate = 0
    nouveau_rapport = request.session.get('new_rapport')
    if nouveau_rapport == 1:
        request.session['new_rapport'] = 0
        animate2 = 0
    elif nouveau_rapport == 2:
        request.session['new_rapport'] = 0
        animate2 = 1

    user = getattr(request, 'user', None)
    # ← corrigé : un compte sans fiche personnel (admin, compte de service) faisait planter TOUTES les pages
    personnel = getattr(user, 'personnel', None) if user is not None and user.is_authenticated else None
    # ← corrigé : un personnel sans institution active faisait aussi planter (actual_institution.id sur None)
    actual_institution = getattr(personnel, 'actual_institution', None) if personnel is not None else None

    if personnel is not None and actual_institution is not None:
        programmes = list()  # request.user.personnel.get_programmes()
        nb_programmes = 0

        prenom = personnel.prenom
        nom = personnel.nom
        role = personnel.get_function(actual_institution.id)
        picture = personnel.photo
        functi = role
        entity_manage = None
        role_fonction = getattr(functi, 'm_role', None)               # ← ajout : une fonction sans rôle ne plante plus

        if actual_institution.owner != None and actual_institution.owner.m_user == user:
            permissions = 100
        elif functi == None or role_fonction is None:                 # ← corrigé : sans rôle = utilisateur simple
            permissions = 10
        else:
            permissions = role_fonction.permissions
            if role_fonction.m_nature == "1":
                eRACI = personnel.RACI_manage()
                if eRACI != None and eRACI[0] != None:
                    entity_manage = eRACI[0]
            elif permissions < 0:
                entity_manage = functi.m_entity

        context = {
            'actual_institution': actual_institution,
            'animate': animate,
            'animate2': animate2,
            'prenom': prenom,
            'role': role,
            'nom': nom,
            'picture': picture,
            'permissions': permissions,
            'programmes': programmes,
            'nb_programmes': nb_programmes,
            'entity_manage': entity_manage
        }
        if entity_manage != None:
            context["my_entities"] = personnel.RACI_list()
            context["no_simple_user"] = context["my_entities"] != []
            context["type_ents"] = entity_manage.m_type_entity
            context["hierachie_ent"] = entity_manage.m_type_entity.hierachie()

        context['default_struc_name'] = actual_institution.default_struc_name
        context['this_period'] = datetime.datetime.now()
        context['operations_name'] = actual_institution.operations_name
        context['insti_structures'] = actual_institution.structures()
        context['default_period'] = actual_institution.default_period

        get_entities = actual_institution.get_entities()
        context['get_entities'] = get_entities
        context['get_entities2'] = list(get_entities)[:-1]

        context['top_entity'] = actual_institution.top_entity()       # ← corrigé : les « bool(...) » seuls ne servaient à rien
        context['last_entity'] = actual_institution.last_entity()

        if actual_institution.finan_options != None:
            context["finances"] = actual_institution.finances()
            context["real_finances"] = 0
            context["finan_options"] = actual_institution.finan_options
            context["depenses_eff"] = actual_institution.depenses_eff

        # ← corrigé : l'ancien calcul donnait de mauvais numéros de semaine (ex. mercredi 18/11/2026 → semaine 3 au lieu de 4)
        context['this_week'] = _semaine_du_mois(context['this_period'])
        context['operations_modules'] = Aggregate.objects.filter(
            m_institution__id=actual_institution.id).select_related('m_institution').first()
        context.update(compteurs_jalons(actual_institution))     # opérations et jalons en retard, réalisés à valider
        context['etapes_a_valider'] = etapes_a_valider_de(getattr(request.user, 'personnel', None))   # ← ajout
        context.update(contexte_periode(request, actual_institution, context))   # ← ajout : période observée (capsule du haut)

    else:
        context["institution"] = None
        if personnel is not None:                                     # ← ajout : connecté mais sans institution active
            context['actual_institution'] = None
            context['prenom'] = personnel.prenom
            context['nom'] = personnel.nom
            context['permissions'] = 10
    return context


def log(request, out=False):
    if out == False:
        response = "/log_account/"
        result = False

        try:
            request.session['bad_log'] += 1
            if request.session['bad_log'] > 0:
                response = "/bad_auth/"
        except:
            request.session['bad_log'] = 1
            request.session['try_log'] = True

        r_email = request.POST.get('email')
        r_password = request.POST.get('password')

        # ← corrigé : plusieurs comptes peuvent avoir le même e-mail (ex. compte créé à la main + compte Google).
        # Avant, on prenait le DERNIER créé, souvent celui sans fiche Personnel ni institution → /no_institution/.
        # On essaie désormais d'abord les comptes rattachés à une institution, puis ceux qui ont une fiche Personnel.
        users = User.objects.filter(email__iexact=(r_email or '').strip(), is_active=True).order_by(
            F('personnel__actual_institution').desc(nulls_last=True),
            F('personnel').desc(nulls_last=True),
            '-last_login', '-id')
        r_username = users.first()

        if r_username is not None:
            r_username = r_username.username
            user = authenticate(username=r_username, password=r_password)

            if user:
                login(request, user)
                request.session['logged'] = 1
                request.session['bad_log'] = None

                # MODIFICATION ICI : On ajoute le tag "premiere_connexion" pour le JS
                dj_messages.success(request, "premiere_connexion")
                return redirect("/institution/")

            else:
                if users.count() > 1:
                    for u in users:
                        user = authenticate(username=u.username, password=r_password)
                        if user:
                            login(request, user)
                            # MODIFICATION ICI AUSSI (pour le multi-compte)
                            dj_messages.success(request, "premiere_connexion")
                            return redirect("/institution/")

                dj_messages.error(request, "Email ou mot de passe incorrect ")

        else:
            dj_messages.error(request, "Aucun compte trouvé avec cet email ")

        return redirect(response)

    else:
        logout(request)
        dj_messages.success(request, "Déconnexion réussie ")
        return redirect("/")


def count_operations(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    count = Operation.objects.filter(m_institution_id=actual_institution, etat="0").count()
    return JsonResponse({'count': count})


@login_required(login_url='/log_account')
def admin_institution(request):
    template = "institution_admin.html"
    groupe=Groupe_institution.objects.all()
    baniere = Baniere.objects.all()
    context = {
        'edit': 0,
        'groupe':groupe,
        'baniere':baniere
    }
    return render(request, template, context)


@login_required(login_url='/log_account')
def contact(request):
    template = "contact.html"
    context = {
        'edit': 0
    }
    return render(request, template, context)


def edit_institution(request, institution_id):
    template = "institution_admin.html"
    groupe=Groupe_institution.objects.all()
    baniere = Baniere.objects.all()

    context = {
        'edit': 1,
        'institution': Institution.objects.get(id=int(institution_id)),
        'groupe':groupe,
        'baniere':baniere
    }
    return render(request, template, context)


def save_edit_institution(request):
    nom = request.POST["nom"]
    code = request.POST["code"]
    baniere = request.POST['baniere']
    groupe = request.POST['groupe']
    date_debut = request.POST.get('date_debut') or None
    date_fin =request.POST.get('date_fin') or None
    try:
        file = request.FILES["file"]
    except:
        file = None

    insti_id = int(request.POST['insti_id'])
    institution = Institution.objects.get(id=insti_id)
    institution.sigle = code
    institution.nom = nom
    institution.groupe_id = groupe
    institution.baniere_id = baniere
    institution.date_debut = date_debut
    institution.date_fin = date_fin
    if file != None:
        institution.img = file
    institution.save()
    return redirect('/')


def set_default_period(request, period=0, sub_period="#"):
    # r_institution = request.COOKIES['institution']
    r_institution = request.user.personnel.actual_institution
    if int(period) != 0:
        r_periode = Periode.objects.get(id=int(period))
        r_institution.default_period = r_periode
        r_institution.default_subperiod = r_periode.sub_periods().last()
    if sub_period != "#":
        r_sub_period = SubPeriode.objects.get(id=int(sub_period))
        r_institution.default_subperiod = r_sub_period
    r_institution.save()
    return redirect('/configurations/')


def authorized_institutions(request):
    if request.user.is_staff:
        institutions = Institution.objects.filter()
    else:
        institutions = [request.user.personnel.get_institution]
    return institutions


def agenda(request):
    template = "agenda_week.html"
    context = basis(request)
    return render(request, template, context)


def log_account(request):
    template = "login.html"
    context = dict()
    try:
        if request.session['too_much_ins'] == 1:
            context['too_much_ins'] = True
            request.session['too_much_ins'] = None
    except:
        pass
    try:
        if request.session['new_user'] == 1:
            # request.session['new_user'] = 0
            animate = 1
            context['new_user'] = animate
            request.session['new_user'] = 0
    except:
        pass
    try:
        context['bad_log'] = (request.session['bad_log'] != None and request.session['try_log'] != None)
        request.session['try_log'] = None
    except:
        pass
    return render(request, template, context)


# @cache_page(60 * 15)
def index_log(request, nature):

    if True:
        context = basis(request)
        actual_institution = context.get('actual_institution')
        if not actual_institution:
            return redirect('/no_institution/')     
        total_operations = Operation.objects.filter(m_institution=actual_institution).count()

    # Calcul du nombre d'opérations validées et planifiées
        operations_validated = Operation.objects.filter(m_institution=actual_institution, etat=2).count()
        operations_planned = Operation.objects.filter(m_institution=actual_institution, etat=0).count()

    # Calcul du pourcentage de réalisation
        if total_operations > 0:
            operations_calcul = (operations_validated / total_operations) * 100
        else:
            operations_calcul = 0.0  # Assurez-vous que c'est un float

    # Returning the result as JSON
        operation_m = Operation.objects.all()
        context['operation_m'] = operation_m
        operation_details = OperationDetails.objects.all()
        context['countries']= countries
        context['operation_details'] = operation_details
        context['devise'] = Devise.objects.filter(institution = actual_institution)
        context['today']=date.today()
        context['menu'] = 'i'
        context['operations_calcul'] = operations_calcul
        elements = list()
        top_entity = context['top_entity']
        maintenant = timezone.now()

        operations_delay = Operation.objects.filter(
            date_echeance__lt = maintenant, 
            # personnel=request.user.personnel,
            m_institution = actual_institution,
            etat = 0
        ).count()
        context['operations_delay'] = operations_delay


        planified = Operation.objects.filter(m_institution = actual_institution).count()
        context['planified'] = planified

        declared = Operation.objects.filter(m_institution = actual_institution, etat = 1).count()
        context['declared'] = declared

        valited = Operation.objects.filter(m_institution = actual_institution, etat = 2).count()
        context['valited'] = valited

        urgent = Operation.objects.filter(m_institution = actual_institution, etat = 0, date_echeance__lt = maintenant).count()

        context['urgent'] = urgent

        archive = Operation.objects.filter(m_institution_id = actual_institution, etat = "2",is_deleted=True).count()

        context['archive'] = archive

        
       

        tops = top_entity.lines()
        bool(tops)

        context['lvl'] = nature

        if nature == -1 and context['permissions'] >= 0:
            nature = 0

        if context['permissions'] == 0:
            nature = InsitutionEntities.objects.filter(m_institution=context['actual_institution']).select_related(
                'm_institution').last().m_hierachie
            bool(nature)

        context['nature'] = nature
        context['next_nature'] = nature + 1
        # If any Tops have been created, redirection

        if tops.first() == None:
            template = "index_empty.html"
            context['type_entity'] = InsitutionEntities.objects.filter(m_hierachie=nature, m_institution=context[
                'actual_institution']).select_related('m_institution').first().m_entity_type
            tmp_lines = list()
        else:
            if context["entity_manage"] != None:
                hierachy = context["entity_manage"].m_type_entity.hierachie()
                hierachi_id = context["entity_manage"].id
                return redirect("gestionnaire/" + str(hierachy) + "/" + str(hierachi_id) + "/")
            else:
                template = "operations_home.html"
            nb_elements = 0
            for t in tops:
                elements.append({'entity': t, 'values': t.levels(nature, context['actual_institution'])})

            context['elements'] = elements
            context['type_entity'] = InsitutionEntities.objects.filter(m_hierachie=nature, m_institution=context[
                'actual_institution']).select_related('m_institution').first()
            if context['type_entity'] != None:
                context["type_entity"] = context["type_entity"].m_entity_type
                tmp_lines = context['type_entity'].lines()
            else:
                tmp_lines = list()
        # Moyenne de Progression
        nb_elt = 0
        progress = 0
        """
		for elt in tmp_lines:
			progress += elt.progression()
			nb_elt += 1
		if nb_elt > 0:
			progress /= nb_elt
		"""

        progress = context['actual_institution'].progression()
        context['actual_progression'] = round(progress, 2)
        paginator_o = Paginator(elements, 20)
        page_number_o = request.GET.get('page')
        elements_page = paginator_o.get_page(page_number_o)
        # oeuvres_date
        context['pages_o'] = elements_page
        context['num_pages'] = paginator_o.num_pages
        context['page_range'] = paginator_o.page_range
        context['menu'] = 'l'
        context['top_entities'] = actual_institution.top_entity().lines()
        context['this_entities'] = entites_chaine(request, actual_institution)   # ← chaîne de résultats : valeurs de la période observée

         # ✅ TOUTES les EntityType tâches de l'institution + leurs Entity
        task_entity_types = EntityType.objects.filter(
            is_tache=True,
            insitutionentities__m_institution=actual_institution  # Jointure
        ).distinct()
        
        # Toutes les Entity liées à ces EntityType tâches
        task_entities = Entity.objects.filter(
            m_type_entity__in=task_entity_types
        ).select_related('m_type_entity')

        context.update({
        'operation': Operation.objects.filter(m_institution = actual_institution),
        'task_entity_types': task_entity_types,
        'task_entities': task_entities,
        'personnels':  Personnel.objects.filter(actual_institution=actual_institution),
        'members':  Personnel.objects.filter(actual_institution=actual_institution),

        'operations': Operation.objects.filter(m_institution=actual_institution, etat=2).count(),
        'operation_en_cours': Operation.objects.filter(m_institution=actual_institution, etat=1).count(),
        'total_operations': Operation.objects.filter(m_institution=actual_institution).count(),
 

    })

        # ← ajout : chiffres de la PÉRIODE observée (choisie dans la capsule du haut, gérée par basis()).
        context.update(indicateurs_periode(actual_institution, context.get('periode_choisie'), date_obs=context.get('date_observee')))   # archive, planified, declared, valited, urgent…
        r = resultats_periode(request, actual_institution)
        if r is not None:                                    # tableau de bord des gestionnaires : valeurs à la date de la période
            appliquer_periode([e['entity'] for e in elements], r)
        context['rien_a_cette_date'] = bool(r is not None and not r['declare']['total'] and not r['declare']['fin_total'][0])


    return render(request, template, context)


def index(request, nature=-1):
    # --- CAS 1 : UTILISATEUR CONNECTÉ ---
    if request.user.is_authenticated:
        # On vérifie si l'utilisateur est lié à une institution via le modèle Personnel
        # (Adaptez 'user=request.user' selon votre structure de base de données)
        user_has_institution = Personnel.objects.filter(bd_user=request.user).exists()
        
        if user_has_institution:
            return index_log(request, nature)
        else:
            # Rediriger vers une page d'attente ou d'erreur si pas d'institution liée
            # Assurez-vous d'avoir une URL nommée 'page_sans_institution' dans vos urls.py
            return render(request, "no_institution.html", {
                "message": "Votre compte n'est lié à aucune institution. Veuillez contacter l'administrateur."
            })

    # --- CAS 2 : UTILISATEUR NON CONNECTÉ (Visiteur) ---
    context = dict()
    
    # Gestion des paramètres de configuration institutionnelle
    try:
        personnel_opera = settings.PERSONNAL_OPERA
        context["personnel_opera"] = personnel_opera
        if personnel_opera:
            context['actual_institution_name'] = settings.PERSONNAL_INSTITUTION
    except AttributeError:
        personnel_opera = None

    template = "presentation.html"
    
    # Récupération des données pour la page d'accueil publique
    context['institution_count'] = Institution.objects.filter(is_active = False).count()
    context['projet_count'] = 0
    
    # Institutions (les 8 dernières)
    context['institution'] = Institution.objects.filter(is_active = False)
    
 
  
    
    context['total_countries'] = Personnel.objects.values('country').distinct().count()
    
 
    context['faq'] = Faq.objects.all()

    

    personnel = Personnel.objects.count()

    # Récupération du nombre total de membres par pays
    country_counts = Personnel.objects.values('country') \
                                       .annotate(total=Count('id')) \
                                       .order_by('country')

    # Création d'un dictionnaire des pays avec leur code et le nombre de membres
    country_data = {
        country['country']: {
            'total': country['total'],
            'name': country['country'],  # Le nom du pays est simplement le code dans ce cas
        }
        for country in country_counts
    }

    # Nombre total de pays distincts
    total_countries = Personnel.objects.values('country').distinct().count()

    context['total_countries'] = total_countries
    


    return render(request, template, context)


def bad_auth(request):
    template = "bad_auth.html"
    context = {
        'error': "Erreur au niveau de l'Adresse/Mot de Passe"
    }
    return render(request, template, context)


def main(request, menu_main=0):
    template = "main.html"
    if menu_main == 1:
        template = "presentation_framework.html"
    elif menu_main == 2:
        template = "presentation_documentation.html"
    docus = OperaFile.objects.filter(m_category="DOC")
    apps = OperaApp.objects.filter()
    context = {
        "docus": docus,
        "apps": apps
    }
    return render(request, template, context)


def gestionnaire_search(request):
    generator = request.POST['generator']
    name = request.POST['search']
    if generator == '0':
        hierachy = int(request.POST['hierachy'])
        gest = int(request.POST['gest'])
        response = gestionnaire(request, hierachy, gest, name)
    elif generator == 'o':
        gest = int(request.POST['gest'])
        response = ges_taches(request, gest, None, name)
    elif generator == 's':
        response = structures(request, name)
    elif generator == 'r':
        response = roles(request)
    elif generator == 'p':
        response = personnels(request, name)
    elif generator == 'i2':
        hierachy = int(request.POST['hierachy'])
        gest = int(request.POST['gest'])
        response = evaluer(request, hierachy, gest, name)
    elif generator == "ex":
        response = extra(request, name)
    elif generator == "dSV":
        pass
    return response


# @cache_page(60 * 15)
@login_required(login_url='/log_account')
def gestionnaire(request, gest_val, gest_id=0, name=None, structure=None, periode=None, enums="#"):
    tmp_gest_val = gest_val
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    bool(actual_institution)
    
    champvalue = ChampValue.objects.all()
    context['champvalue'] = champvalue

    context['base_img_val'] = context['actual_institution'].img.url

    dataset_settings = DataSet.objects.filter(m_institution=actual_institution)
    context['dataset_settings'] = dataset_settings
    
    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   

        
        
    
    champs_rapportes = Champ.objects.filter(institution= actual_institution)
    
    context ['champs_rapportes'] = champs_rapportes

    structure_raci = Structure.objects.filter(institution = actual_institution)

    context['structure_raci'] = structure_raci

    if int(gest_val) == -1:
        gest_val = InsitutionEntities.objects.filter(m_institution=actual_institution).select_related(
            'm_institution').last().m_hierachie
        bool(gest_val)
        tmp_gest_val = gest_val

    try:
        entity = InsitutionEntities.objects.filter(m_hierachie=gest_val,
                                                   m_institution=actual_institution).select_related(
            'm_institution').first().m_entity_type
    except:
        entity = InsitutionEntities.objects.filter(m_institution=actual_institution).select_related(
            'm_institution').last().m_entity_type

    is_tache = False
    context['is_sub_tache'] = False
    context['detail_g_v'] = False
    context['sup_hierachy'] = list()
    if gest_id != 0:
        # gest_val = str(int(gest_val) + 1)
        # entity = InsitutionEntities.objects.filter(m_hierachie=gest_val,m_institution=context['actual_institution']).first().m_entity_type
        sup_entity = Entity.objects.filter(id=gest_id).first()
        # ===== Correctif (ajout) : élément introuvable (supprimé, mauvais lien, autre institution) =====
        # Avant : AttributeError 'NoneType' object has no attribute 'sup_hierachie' (erreur 500).
        # Maintenant : retour propre à la liste du niveau, avec un message.
        if sup_entity is None:
            from django.contrib import messages
            messages.warning(request, "Cet élément est introuvable : il a peut-être été supprimé ou déplacé.")
            return redirect('/gestionnaire/' + str(gest_val) + '/')
        if sup_entity != None:
            lines = sup_entity.sub_entities()
        else:
            lines = list()
        tmp_gest_val = str(int(gest_val) + 1)
        sub_type = InsitutionEntities.objects.filter(m_hierachie=tmp_gest_val,
                                                     m_institution=context['actual_institution']).select_related(
            'm_institution').first()

        if context["permissions"] <= 0 and sup_entity in context["my_entities"]:
            context["autoE"] = 1
        elif context["permissions"] <= 0:
            for t in sup_entity.sup_hierachie():
                if t in context["my_entities"]:
                    context["autoE"] = 1
                    break
        if sub_type != None:  # Ce n'est pas une tache
            sub_type = sub_type.m_entity_type
            fields = sub_type.fields()
            context['is_sub_tache'] = sub_type.is_tache
            context['sub_entity'] = sub_type
            context['base_val'] = sup_entity
            context['sub_entities'] = sup_entity.sub_entities()
            context['gest_id'] = gest_id
            context['objects_field'] = sub_type.objects_field()
            context['calculates_field'] = sub_type.calculates_field()
            if sup_entity != None:
                if sup_entity.m_type_entity.is_pic_represented == True and sup_entity.m_pic_represented != None:
                    all_dataset = sup_entity.dataset.all()
                    context['all_dataset'] = all_dataset

                    try:
                        context['base_img_val'] = sup_entity.m_pic_represented.url
                    except:
                        pass
            actu_entity = sub_type
        else:
            is_tache = True
            fields = list()
            actu_entity = entity
        context['detail_g_v'] = True
    else:
        actu_entity = entity
        enmPT = actu_entity.enum_fields()['result']
        """
        test_PT = dict()
        for e in enmPT:
            test_PT[e['name']] = e['lines']
        """
        lines = entity.lines()
        is_tache = entity.is_tache
        fields = entity.fields()
        context['objects_field'] = entity.objects_field()
        context['calculates_field'] = entity.calculates_field()


    if name != None:
        tmp = list()
        for l in lines:
            if name in l.get_name():
                tmp.append(l)
        lines = tmp

    if structure != None:
        tmp = list()
        for l in lines:
            if l.structure == structure:
                tmp.append(l)
        lines = tmp

    if periode != None:
        tmp = list()
        for l in lines:
            if periode in l.plannification():
                tmp.append(l)
        lines = tmp

    context['is_tache'] = is_tache
    context['hierachy'] = int(tmp_gest_val)
    context['next_hierachy'] = int(tmp_gest_val) + 1
    context['gest_val'] = int(gest_val)
    context['entity'] = entity
    context['actu_entity'] = actu_entity
    context['sup_zone'] = entity.sup_entity(actual_institution.id)
    context['fields'] = fields
    # context['lines'] = lines
    context['menu'] = 'g'
    paginator_o = Paginator(list(lines), 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # ← ajout : période observée → entités ET sous-éléments affichés avec leurs valeurs à la date de la période
    r_periode = resultats_periode(request, actual_institution)
    if r_periode is not None:
        appliquer_periode(elements_page, r_periode, sous_elements=True)
        context['rien_a_cette_date'] = not r_periode['declare']['total'] and not r_periode['declare']['fin_total'][0]
        if context.get('base_val') is not None:
            appliquer_periode([context['base_val']], r_periode)
    # oeuvres_date
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range


    if int(tmp_gest_val) > 0 and gest_id != 0 and sup_entity is not None:  # correctif (ajout) : garde-fou
        context['sup_hierachy'] = sup_entity.sup_hierachie()

    if (int(tmp_gest_val) - 1 > 0) and InsitutionEntities.objects.filter(m_hierachie=(int(tmp_gest_val) - 1),
                                                                         m_institution=context[
                                                                             'actual_institution']).select_related(
            'm_institution').first() == None:
        context['none_search'] = True
    else:
        context['first_sup_search'] = True

    if tmp_gest_val == '0' and entity.m_enum_values in ["", None]:
        context['none_search'] = True
    context['searches'] = list(InsitutionEntities.objects.filter(m_hierachie=(int(tmp_gest_val) - 1),
                                                                 m_institution=context[
                                                                     'actual_institution']).select_related(
        'm_institution'))
    """
    if is_tache or context['is_sub_tache']:
        context['searches'].append({'label':'Structure','code':'s','values':context['structures']})
    """
    try:
        if context['base_val'] != None:
            taches = list()  # context['base_val'].taches()
            struc = set()
            for t in taches:
                struc.add(t.structure)

            context['structures_not_null'] = struc
    except:
        pass
    try:

        if context["entity_manage"] != None:
            context["not_add"] = 1
            entityd = Entity.objects.get(id=context['base_val'].id)


    # Optionnel : afficher les datasets pour vérification


            if entityd in context["my_entities"]:

                if context["role"].m_role.permissions >= 0:
                    context["permissions"] = 0
                if context["permissions"] >= 0:
                    request.session["permissions_valider"] = True
            else:
                if request.session["permissions_valider"] == True:
                    pass  # context["permissions"] = -100
    except:
        pass
    if context['permissions'] < 0:
        template = "entities_simple_user.html"
        try:
            if context['base_val'].id == context['entity_manage'].id:
                context["auto_simple"] = 1
        except:
            pass
    else:
        if is_tache or context['is_sub_tache'] == True:
            template = "taches.html"
            context['structures'] = Structure.objects.filter(institution=context['actual_institution']).select_related(
                'institution')
        else:
            template = "entities.html"

    if enums != "#":
        context['da_enums'] = enums
    if is_tache and gest_id != 0:
        response = redirect('/taches/' + str(gest_id) + '/')
    else:
        response = render(request, template, context)
    return response


@login_required(login_url='/log_account')
def messengers(request):
    context = basis(request)
    template = "messengers.html"
    return render(request, template, context)


def ges_taches(request, tache_id, arg_period=None, search=None):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    base_val = Tache.objects.get(id=int(tache_id))
    lines = Operation.objects.filter(tache=base_val).select_related('tache')
    lines_tache = lines
    context['sup_hierachy'] = base_val.sup_hierachie()

    if search != None:
        tmp = lines
        lines = list()
        for l in tmp:
            if search in str(l):
                lines.append(l)
    context['arg_period'] = arg_period
    if arg_period != None:
        periodes = base_val.plan_months()
        prd = periodes[(arg_period - 1)]
        context['periodes'] = prd
        lines = lines.filter(m_tache_plannification=prd)
        context['test'] = list()
       
        week = list()
        for t in actual_institution.default_subperiod.decoup_desc_slip2():
            week.append({'per': t, 'val': list()})
        for l in lines:
            ps = l.periodes()
            t_ps = ps.desc_split()
            i_p = 0
            for t in t_ps:
                if int(t) == 0:
                    week[i_p]['val'].append(l)
                    break
                i_p += 1
        context['test'] = week

    context['none_search'] = True
    context['entity'] = base_val.m_type_entity
    context['base_val'] = base_val
    context['sub_entity'] = context['actual_institution'].operations_name
    actual_institution=context['actual_institution']
    personnel_obj = Personnel.objects.filter(personnel_structure__m_structure__institution=actual_institution).distinct()
  
    personnels = []
    for personnel in personnel_obj:
        personnels.append({
            'id': personnel.id,
         
            'full_name': f"{personnel.prenom} {personnel.nom}".strip()
            
        })
    context['personnels'] = personnels
    
    nature=NatureOperation.objects.all()
    context['nature']=nature
    personne=  Personnel.objects.filter(actual_institution_id=actual_institution.id)
    context['personne'] = personne
    dataset=DataSet.objects.filter(m_institution_id=actual_institution.id)
    context['dataset'] = dataset
    categorie_operation=CategorieOperation.objects.filter(institution_id=actual_institution.id)
    context['categorie_operation']=categorie_operation
    source_financement = SourceFinancement.objects.filter(institution = actual_institution.id)
    context['source_financement'] = source_financement
  
 
    context['date_du_jour'] = date.today().strftime('%Y-%m-%d')
   
    structure = Structure.objects.filter(institution_id=actual_institution.id)
    context['structure'] = structure
    all_dataset = base_val.dataset.all()
    financement_operation = FinancementOperation.objects.all()
    context['financement_operation'] = financement_operation
    context['all_dataset'] = all_dataset

    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   


    context['roles'] = Role.objects.filter(actual_institution=context['actual_institution']).select_related(
        'actual_institution')
    plan = base_val.plannification()
    if plan != None:
        context['searches'] = [{'label': '', 'values': base_val.plannification().table(), 'not_filter': True}]
    else:
        context['searches'] = [{'label': '', 'values': ["Aucune Valeur"], 'not_filter': True}]
    context['g_v'] = 'o'
    context['menu'] = 'go'
    base_valE = Entity.objects.get(id=base_val.id)

    if context["permissions"] <= 0 and base_valE in context["my_entities"]:
        context["autoE"] = 1
    elif context["permissions"] <= 0:
        for t in base_val.sup_hierachie():
            if t in context["my_entities"]:
                context["autoE"] = 1
                break

    if context['permissions'] < 0:
        template = "operations_simple_user.html"
        if context['base_val'].id == context['entity_manage'].id:
            context["auto_simple"] = 1
            lines = lines_tache
    else:
        if arg_period is None:
            template = "operations.html"
        else:
            template = "operations_periodes.html"

    paginator_o = Paginator(lines, 200)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    context['lines'] = elements_page
    operations_dataset=DataSet.objects.filter(m_institution=context['actual_institution'])
    context['operations_dataset'] = operations_dataset
    # return HttpResponse(elements_page)


    # operations_dataset = lines.dataset.all()
    # context['operations_dataset'] = operations_dataset
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    # context['roles_RACI'] =
    try:
        if request.session["permissions_valider"] == True:
            context["permissions"] = 0
            context["not_add"] = 1
    except:
        pass
    return render(request, template, context)


def structure_hie(request):
    return structures(request, None, 1)


def structure_details(request, structure_id=0):
    template = "structure_details.html"
    context = basis(request)
    structure = Structure.objects.get(id=int(structure_id))
    entity = context['actual_institution'].last_entity()
    lines = Tache.objects.filter(structure=structure).select_related('structure')

    paginator_o = Paginator(lines, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    fields = entity.fields()

    context['structure'] = structure
    context['base_val'] = structure
    # context['gest_id']=gest_id
    context['entity'] = entity
    context['sub_entity'] = entity
    context['objects_field'] = entity.objects_field()
    context['fields'] = fields
    context['is_tache'] = True
    return render(request, template, context)


def filter_perso(request, structure_id=0, role_id=0):
    if structure_id == 0:
        structure = request.POST["Structure"]
        tds = structure
        if str(structure) != '0':
            structure = Structure.objects.get(id=int(structure))
    else:
        structure = Structure.objects.get(id=structure_id)

    if role_id == 0:
        role = int(request.POST["Fonction"])
        if str(role) != '0':
            role = Role.objects.get(id=role)
    else:
        role = Role.objects.get(id=role_id)
    personnel = Personnel.objects.filter()
    context = basis(request)
    result = list()
    if structure != '0':
        for p in personnel:
            if p.get_structure() != None and p.get_structure().m_structure == structure:
                result.append(p)
    if role != '0':

        if structure == '0':
            tmp = personnel
        else:
            tmp = result
        result = list()
        for p in tmp:

            if p.get_function() != None and p.get_function().m_role == role:
                result.append(p)
    return personnels(request, None, result)


def gestionnaire_id(request, gest_val, gest_id):
    pass


def specific_log(request, type_view=0):
    template = "specific_log.html"
    context = {

    }
    if type_view == 2:
        context['specific'] = 0  # Not Code
    return render(request, template, context)


def save_champs_dynamiques(request, entity_id):
    instance_entity = Entity.objects.get(id=int(entity_id))
    saved_count = 0
    for key, value in request.POST.items():
        if key.startswith('champ_'):
            champ_id = int(key.split('_')[1])
            champ = Champ.objects.get(id=champ_id)
            
            # ✅ UPDATE (respecte la contrainte unique)
            ChampValue.objects.update_or_create(
                champ=champ,
                entities=instance_entity,
                defaults={'value': value or None}
            )
            saved_count += 1
    
    dj_messages.success(request, f'{saved_count} champs mis à jour')
    return saved_count


def save_entity_value(request):
   
    try:
        institution_id = int(request.POST['institution'])
        hierarchie_id = int(request.POST['hierachie'])
        fields_value = request.POST['fields']
        edit_or_create = request.POST['edit_or_create']
        is_tache = request.POST.get('is_tache') == 'True'
        sup_entity_id = request.POST.get('sup_entity')
        
        # 1. Récupération des valeurs du formulaire. 'None' est la valeur par défaut si le champ n'existe pas.
        accountable = request.POST.get('accountable')
        responsible = request.POST.get('perso')
        consulted = request.POST.get('consulted')
        informed = request.POST.get('informed')

        # Initialisation des variables à None pour s'assurer qu'elles existent, même si elles sont vides.
        instance_structure_responsible = None
        instance_structure_accountable = None
        instance_structure_consulted = None
        instance_structure_informed = None

       

        # --- Traitement de 'responsible' (ou 'perso') ---
        if responsible:  # Vérifie si la variable n'est pas None ET n'est pas une chaîne vide ('')
            try:
                instance_structure_responsible = Structure.objects.get(id=int(responsible))
            except (ValueError, ObjectDoesNotExist):
                # Ici, vous pouvez logger l'erreur ou ignorer simplement (ce que vous avez demandé)
                pass 

        # --- Traitement de 'accountable' ---
        if accountable:
            try:
                instance_structure_accountable = Structure.objects.get(id=int(accountable))
            except (ValueError, ObjectDoesNotExist):
                pass

        # --- Traitement de 'consulted' ---
        if consulted:
            try:
                instance_structure_consulted = Structure.objects.get(id=int(consulted))
            except (ValueError, ObjectDoesNotExist):
                pass

        # --- Traitement de 'informed' ---
        if informed:
            try:
                instance_structure_informed = Structure.objects.get(id=int(informed))
            except (ValueError, ObjectDoesNotExist):
                pass

        # Les variables 'instance_structure_...' contiendront soit l'objet Structure, soit None.
        # Le reste de votre code peut maintenant utiliser ces variables en toute sécurité.


    except KeyError as e:
        # Gérer le cas où une clé POST est manquante
        return HttpResponseBadRequest(f"Champs manquant dans le formulaire: {e}")

    dataset_ids = request.POST.getlist("dataset_id")
    instance_institution = get_object_or_404(Institution, id=institution_id)

    # 2. Détermination du type d'entité
    if hierarchie_id != -1:
        # S'il y a une hiérarchie spécifiée, on trouve le type d'entité correspondant.
        inst_entity = get_object_or_404(InsitutionEntities, m_hierachie=hierarchie_id, m_institution=instance_institution)
    else:
        # Sinon, on prend le dernier type d'entité de l'institution.
        inst_entity = InsitutionEntities.objects.filter(m_institution=instance_institution).last()
        if not inst_entity:
            # Gérer le cas où aucune entité n'est trouvée pour l'institution
            dj_messages.error(request, "Aucun type d'entité trouvé pour cette institution.")
            return redirect('/gestionnaire/') # Redirection vers une page par défaut

    type_entity = inst_entity.m_entity_type

    # 3. Traitement des Tâches ou des Entités standard
    if is_tache:
        # Bloc de code pour la création ou l'édition d'une Tâche
        # ... (le code pour la gestion des Tâches que vous avez fourni, avec des ajustements)
        try:
            sup_entity = Entity.objects.get(id=int(sup_entity_id)) if sup_entity_id else None
        except (ValueError, Entity.DoesNotExist):
            sup_entity = None

        if sup_entity:
            # Cas avec parent
            existing_children = EntityHierachie.objects.filter(m_sup_entity=sup_entity)
            children_count = existing_children.count()
            new_ponderation = 100 / (children_count + 1)

            # Création de la nouvelle tâche (qui est aussi une Entity)
            entity = Tache(
                m_value_fields=fields_value,
                m_type_entity=type_entity,
                ponderation=new_ponderation,
                structure_responsable = instance_structure_responsible,
                structure_accountable = instance_structure_accountable,
                structure_consulted = instance_structure_consulted,
                structure_informed = instance_structure_informed,
                
                m_nom = request.POST.get('nom',''),
                objectif = request.POST.get('objectif',''),
                observation = request.POST.get('observation',''),
            )
            entity.save()


            if children_count > 0:
                existing_children_ids = existing_children.values_list('m_sub_entity_id', flat=True)
                Entity.objects.filter(id__in=existing_children_ids).update(ponderation=new_ponderation)

            EntityHierachie.objects.create(m_sup_entity=sup_entity, m_sub_entity=entity)
        
        else:
            # Gérer le cas où une tâche sans entité parente est créée
            entity = Tache.objects.create(m_value_fields=fields_value, m_type_entity=type_entity)

        # Mettre à jour les champs spécifiques de la tâche
        try:
            entity.montant = float(request.POST.get("finances", 0))
        except (ValueError, TypeError):
            entity.montant = 0
        entity.save()
        
        

        # Gestion des structures et rôles
        structures_list = request.POST['structures_list'].split('|')[:-1]
        structures_roles = request.POST['structures_roles'].split('\n')
        
        if edit_or_create == 'e':
            # Supprimer les structures existantes lors de l'édition
            entity.structures.all().delete()
        
        tmp_struc = sorted(list(set(structures_list)))
        
        for i, s_id in enumerate(tmp_struc):
            try:
                if s_id.strip() != '':
                    structure = Structure.objects.get(id=int(s_id))
                    role = structures_roles[i] if i < len(structures_roles) else ''
                    r_str = StructureRole(m_structure=structure, m_role=role)
                    r_str.save()
                    entity.structures.add(r_str)
            except (ValueError, Structure.DoesNotExist, IndexError):
                # Gérer les IDs invalides ou les rôles manquants
                continue
        
        entity.save() # Pour sauvegarder la relation ManyToMany
        
        # Gestion de la planification (TachePlannify)
        calendar = request.POST.get('calendar_selected')
        if calendar and calendar != "#":
            periode = get_object_or_404(Periode, id=int(request.POST['calendar_periode']))
            if edit_or_create == 'e':
                TachePlannify.objects.filter(m_tache=entity).delete()
            
            plani_tche = TachePlannify(m_tache=entity, m_planify=calendar, m_periode=periode)
            plani_tche.save()
            set_pv_tp(plani_tche)

    else:
        # Bloc de code pour la création ou l'édition d'une Entité standard
        if edit_or_create == 'e':
            edit_id = request.POST['edit_id']
            entity = get_object_or_404(Entity, id=int(edit_id))
            entity.m_value_fields = fields_value
            entity.m_type_entity = type_entity
        else:
            try:
                sup_entity = Entity.objects.get(id=int(sup_entity_id)) if sup_entity_id else None
            except (ValueError, Entity.DoesNotExist):
                sup_entity = None

            if sup_entity:
                # Cas avec parent
                existing_children = EntityHierachie.objects.filter(m_sup_entity=sup_entity)
                children_count = existing_children.count()
                new_ponderation = 100 if children_count == 0 else 100 / (children_count + 1)
                
                entity = Entity.objects.create(
                    m_value_fields=fields_value,
                    m_type_entity=type_entity,
                    structure_responsable = instance_structure_responsible,
                    structure_accountable = instance_structure_accountable,
                    structure_consulted = instance_structure_consulted,
                    structure_informed = instance_structure_informed,
                    ponderation=new_ponderation,
                    
                    m_nom = request.POST.get('nom',''),
                    objectif = request.POST.get('objectif',''),
                    observation = request.POST.get('observation',''),
                )

                print(f'entite: {entity}')


                if children_count > 0:
                    Entity.objects.filter(id__in=existing_children.values_list('m_sub_entity_id', flat=True)).update(ponderation=new_ponderation)

                # La création de la relation est gérée plus bas
            else:
                # Cas sans parent
                all_entities = Entity.objects.filter(m_type_entity=type_entity)
                new_count = all_entities.count() + 1
                new_ponderation = 100 / new_count

                entity = Entity.objects.create(
                    m_value_fields=fields_value,
                    m_type_entity=type_entity,
                    ponderation=new_ponderation,
                    structure_responsable = instance_structure_responsible,
                    structure_accountable = instance_structure_accountable,
                    structure_consulted = instance_structure_consulted,
                    structure_informed = instance_structure_informed,
                    
                    m_nom = request.POST.get('nom',''),
                    objectif = request.POST.get('objectif',''),
                    observation = request.POST.get('observation',''),
                )


                
                all_entities.update(ponderation=new_ponderation)
                
          
                
            
        
        # Gestion des Datasets
        manage_datasets(entity, dataset_ids)

        # Gérer la relation hiérarchique si une entité parente a été trouvée
        if sup_entity_id:
            try:
                sup_entity = Entity.objects.get(id=int(sup_entity_id))
                if edit_or_create == 'e':
                    # Supprimer l'ancienne relation si elle existe
                    EntityHierachie.objects.filter(m_sub_entity=entity).delete()
                
                EntityHierachie.objects.create(m_sub_entity=entity, m_sup_entity=sup_entity)
            except (ValueError, Entity.DoesNotExist):
                pass
        
    # 4. Gestion des fichiers et images (commun aux deux cas)
    try:
        if "cover_img" in request.FILES:
            entity.m_pic_represented = request.FILES["cover_img"]
            entity.save()
    except (IntegrityError, IOError):
        # Gérer les erreurs de fichier
        pass

    fields_name = entity.m_type_entity.fields()
    for i, f_type in enumerate(entity.m_type_entity.type_fields()):
        if f_type in ['file', 'image']:
            field_name = fields_name[i]
            if field_name in request.FILES:
                eF = EntityFile.objects.create(m_entity=entity, m_field=field_name, m_file=request.FILES[field_name])
                entity.set_value(field_name, str(eF.id))
            else:
                entity.set_value(field_name, "Aucun Fichier")
    
    entity.save()
    save_champs_dynamiques(request, entity.id)
   
                    
    base_val = request.POST.get("base_val")
    if base_val and base_val not in [' ', '0']:
        response_url = f"/gestionnaire/{hierarchie_id - 1}/{base_val}/"
    else:
        response_url = f"/gestionnaire/{hierarchie_id}/"

    dj_messages.success(request, 'Enregistrement réussi !')
    return redirect(response_url)


def manage_datasets(entity, dataset_ids):
    """Gère l'association de l'entité aux datasets."""
    # Efface les datasets existants pour éviter les doublons ou les incohérences
    entity.dataset.clear()
    
    datasets_to_add = []
    for d_id in set(dataset_ids):
        try:
            datasets_to_add.append(DataSet.objects.get(id=int(d_id)))
        except (ValueError, DataSet.DoesNotExist):
            continue
    entity.dataset.add(*datasets_to_add)


def planifier2(request, period_id=0):
    template = "plannifier.html"
    annees = set()
    context = basis(request)
    entity = InsitutionEntities.objects.filter(m_institution=context['actual_institution']).last().m_entity_type
    tasks = entity.lines()

    # actual_period =

    context['searches'] = list()
    context['g_v'] = '1'
    context['institution'] = Institution.objects.last()
    if period_id != 0:
        context['actual_period'] = Institution_Periodes.objects.get(id=int(period_id))
    else:
        period = request.user.personnel.actual_institution.default_period
        institutionPe = Institution_Periodes.objects.filter(m_institution=request.user.personnel.actual_institution,
                                                            m_periode=period).first()
        context['actual_period'] = institutionPe
    context['taches'] = tasks
    context['ranges'] = ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11']
    return render(request, template, context)


def repartir_tache(request):
    r_tache = request.POST['tache']
    r_roles_tache = request.POST['roles_tache']
    r_personnel_tache = request.POST['personnel_tache']
    roles = r_roles_tache.split("_")
    personnels = r_personnel_tache.split("_")
    r_roles = list()
    r_persos = list()
    for r in roles:
        if r != '':
            r_roles.append(Role.objects.get(id=int(r)))
    for p in personnels:
        if p != '':
            r_persos.append(Personnel.objects.get(id=int(p)))
    tache = Tache.objects.get(id=int(r_tache))
    subject = "Attribution de la Tache"
    message = " Vous avez une Tache "
    email = r_persos[0].mail
    email_from = settings.EMAIL_HOST_USER
    recipient_list = [email, ]
    # send_mail( subject, message, email_from, recipient_list, fail_silently=False)

    repartition = TacheRepartition(m_tache=tache)
    repartition.save()
    repartition.m_personnels.set(r_persos)
    repartition.m_roles.set(r_roles)
    repartition.save()
    return redirect("/gestionnaire/t/")


def modify(request, arg_val=""):
    r_personnel_id = request.POST['personnel']
    r_role_id = request.POST['role']
    personnel = Personnel.objects.get(id=int(r_personnel_id))
    role = Role.objects.get(id=int(r_role_id))
    r_institution = Institution.objects.get(id=int(request.POST['institution']))
    p_f = Personnel_Function(m_personnel=personnel, m_role=role, m_institution=r_institution)
    p_f.save()
    return redirect('/personnels/')


def save_plannify(request):
    tache_id = request.POST['calendar_tache']
    calendar = request.POST['calendar_selected']
    periode = Periode.objects.get(id=int(request.POST['calendar_periode']))
    tache = Tache.objects.get(id=int(tache_id))
    try:
        plani_tche = TachePlannify.objects.filter(m_tache__id=int(tache_id)).first()
        plani_tche.m_planify = calendar
        plani_tche.m_periode = periode
    except:
        plani_tche = TachePlannify(m_tache=tache, m_planify=calendar, m_periode=periode)
    plani_tche.save()
    institutionPe = Institution_Periodes.objects.filter(m_institution=request.user.personnel.actual_institution,
                                                        m_periode=periode)
    return redirect("/planifier/" + str(institutionPe.first().id) + "/")


# @cache_page(60 * 15)
def operations_home(request, lvl=-1, arg_structure="#", periode="#", search="#", only_not=0):
    template = "index.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    if lvl == -1:
        entity = InsitutionEntities.objects.filter(m_institution=context['actual_institution']).last().m_entity_type
    else:
        entity = InsitutionEntities.objects.filter(m_institution=context['actual_institution'],
                                                   m_hierachie=lvl).last().m_entity_type
    lines = entity.lines()
    tache_lvl = entity.is_tache
    if arg_structure not in ["#", '0']:
        tmp_structure = Structure.objects.get(id=int(arg_structure))
        try:
            tmp = list()
            for l in lines:
                if l.structure == tmp_structure:
                    tmp.append(l)
                else:
                    pass
            lines = tmp
            context['arg_structure'] = int(arg_structure)
        except:
            pass
    if periode not in ["#", '0']:
        try:
            tmp = list()
            for t in lines:
                if periode in t.plannification().table():
                    tmp.append(t)
            lines = tmp
        except:
            pass
    if search != "#":
        tmp = list()
        for t in lines:
            if search in t.get_name():
                tmp.append(t)
        lines = tmp
    context['entity'] = entity
    context['sup_entity'] = entity.sup_entity(context['actual_institution'].id)
    context['lines'] = lines
    context['fields'] = entity.fields()
    context['operation'] = 1
    context['personnel'] = Personnel.objects.filter()
    context['menu'] = 'o'
    context['lvl'] = lvl
    context['g_v'] = 'o'
    context['periode'] = periode
    context["tache_lvl"] = tache_lvl
    # On récupère les indicateurs de l'institution
    indicateurs = Indicateur.objects.filter(m_institution=context['actual_institution'])

    performance_data = []

    for ind in indicateurs:
        # On récupère toutes les valeurs liées à cet indicateur
        valeurs = IndicateurValeur.objects.filter(indicateur=ind)
        
        cible = valeurs.filter(reference_cible=True).first() # La valeur cible
        # On imagine que la valeur réelle est la plus récente qui n'est pas une cible
        reelle = valeurs.filter(reference_cible=False).order_by('-date_saisie').first() 

        if cible and reelle and cible.valeur != 0:
            # Calcul du taux d'atteinte
            taux = (reelle.valeur / cible.valeur) * 100
            
            # Détermination du statut (Vivant / ERP style)
            if taux >= 100:
                statut = "Atteint"
                color = "success"
            elif taux >= 80:
                statut = "En bonne voie"
                color = "warning"
            else:
                statut = "Critique"
                color = "danger"
                
            performance_data.append({
                'nom': ind.m_name,
                'cible': cible.valeur,
                'reelle': reelle.valeur,
                'taux': round(taux, 2),
                'statut': statut,
                'color': color
            })

    context['performances'] = performance_data


    paginator_o = Paginator(lines, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # oeuvres_date
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        personnel=request.user.personnel,
        etat = 0,
        m_institution = context['actual_institution'],
    ).count()
    context['operations_delay'] = operations_delay

     # ✅ TOUTES les EntityType tâches de l'institution + leurs Entity
    task_entity_types = EntityType.objects.filter(
        is_tache=True,
        insitutionentities__m_institution=actual_institution  # Jointure
    ).distinct()
    
    # Toutes les Entity liées à ces EntityType tâches
    task_entities = Entity.objects.filter(
        m_type_entity__in=task_entity_types
    ).select_related('m_type_entity')

    context['task_entity_types'] = task_entity_types
    context['task_entities'] = task_entities
    operation = Operation.objects.filter(m_institution=actual_institution)
    context['operation'] = operation
    planified = Operation.objects.filter(m_institution = actual_institution).count()
    context['planified'] = planified


   

    return render(request, template, context)


@login_required(login_url='/log_account')
def notifications(request):
    template = "index.html"
    context = basis(request)
    entity = InsitutionEntities.objects.filter(m_institution=context['actual_institution']).select_related(
        'm_institution').last().m_entity_type
    lines = list()
    for l in entity.lines():
        if l.progression() < 100:
            operations = l.operations()
            appd = False
            for o in operations:
                if o.personnel == request.user.personnel:
                    lines.append(l)
                    break
    context['notif'] = True
    context['entity'] = entity

    # context['lines'] = lines
    paginator_o = Paginator(lines, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # oeuvres_date
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range

    context['fields'] = entity.fields()
    context['personnel'] = Personnel.objects.filter()
    context['menu'] = 'o'
    context['g_v'] = 'o'
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        personnel=request.user.personnel,
        etat = 0,
        m_institution = context['actual_institution'],
    ).count()
    context['operations_delay'] = operations_delay


    return render(request, template, context)


def assign_supervisor(request):
    tache = Tache.objects.get(id=int(request.POST["assign"]))
    supervisor = Personnel.objects.get(id=int(request.POST['perso']))
    tache.superviseur = supervisor
    tache.save()
    return redirect('/gestionnaire/t/')


def delete(request):
    id_entity = request.POST['id_entity']
    generator = request.POST['generator']
    try:
        force = False
        if generator == 'o':
            entity = Operation.objects.get(id=int(id_entity))
            response = redirect('/taches/' + str(entity.tache.id) + '/')
        elif generator == 'eD':
            entity = DataElement.objects.get(id=int(id_entity))
            response = redirect('/dataelts/')
        elif generator == 'p2':
            entity = Personnel.objects.get(id=int(id_entity))
            response = redirect('/personnels/')
        elif generator == 'r':
            entity = Role.objects.get(id=int(id_entity))
            response = redirect('/roles/')
        elif generator == 's':
            entity = Structure.objects.get(id=int(id_entity))
            response = redirect('/structures/')
        elif generator == 'e':
            entity = InsitutionEntities.objects.get(id=int(id_entity))
            hierachie = entity.m_hierachie
            institution = entity.m_institution
            to_decaler = InsitutionEntities.objects.filter(m_hierachie__gte=hierachie, m_institution=institution)
            for d in to_decaler:
                d.m_hierachie -= 1
                d.save()
            response = redirect('/configurations/')
            entity = entity.m_entity_type
        elif generator == 'i2':
            entity = Indicateur.objects.get(id=int(id_entity))
            response = redirect('/evaluer/' + str(entity.m_enti.m_type_entity.hierachie()))
        elif generator == 'iF3':
            entity = IndicateurVal.objects.get(id=int(id_entity))
            sup = entity.m_indicateur.m_enti
            try:
                s_sup = sup.sup_entity().id
                sup_hierachie = sup.m_type_entity.hierachie()

                response = redirect('/data_form/' + str(sup_hierachie) + '/' + str(s_sup) + '/')
            except:
                response = redirect('/data_form/-1/0/')
        elif generator == 'y':
            entity = Institution_Periodes.objects.get(id=int(id_entity))
            response = redirect('/configurations/')
        elif generator == 'z':
            entity = SubPeriode.objects.get(id=int(id_entity))
            response = redirect('/configurations/')
        elif generator == 'p2_RACI':
            entity = PersonnelRACI.objects.get(id=int(id_entity))
            response = redirect('/personnels_raci/')
        elif generator == "dSV":
            entity = DataSet.objects.get(id=int(id_entity))
            response = redirect("/data_form/-1/0/")
        else:
            hierachie = int(request.POST['hierachy'])
            try:
                base_val = int(request.POST["base_val"])
            except:
                base_val = "0"
            if base_val not in ['', '0', None]:
                response = "/gestionnaire/" + str(hierachie - 1) + "/" + str(base_val) + "/"
            else:
                response = "/gestionnaire/" + str(hierachie) + "/"

            entity = Entity.objects.get(id=int(id_entity))
            response = redirect(response)
        entity.delete()
    except ProtectedError:
        # render the template with your message in the context
        # or you can use the messages framework to send the message:
        template = "error_delete.html"
        context = basis(request)
        entity = Entity.objects.filter(id=int(id_entity)).first()
        if entity != None:
            context["entity"] = entity
            tmp_hierachie = entity.m_type_entity.hierachie()
            context['hierachie'] = tmp_hierachie
            if entity.m_type_entity.is_tache == True:
                subs = context["actual_institution"].operations_name
            else:
                tmp_hierachie += 1
                subs = InsitutionEntities.objects.filter(m_institution=context["actual_institution"],
                                                         m_hierachie=tmp_hierachie).first()
            context['subs'] = subs
            context['element'] = 1
        response = render(request, template, context)
    return response


def ajax_lines(request):
    type_search = request.GET.get('type_search')
    value_search = request.GET.get('value_search')
    sub_search = request.GET.get('sub_search')
    results = list()
    lines = list()
    progressions = list()
    lines_count = 0

    if value_search != "|":
        results = objets[type_search].objects.filter(nom__contains=value_search)
    else:
        pass

    if type_search == 'o':
        for r in results:
            progressions.append(r.progression())
            lines.append(r.nom + "|" + str(r.personnel) + "|" + str(r.montant) + "|" + r.semaines + "|")

    lines_count = results.count()
    data = {
        'progressions': progressions,
        'lines': lines,
        'lines_count': lines_count
    }
    return JsonResponse(data, safe=False)


@login_required(login_url='/log_account')
def configurations(request):
    template = "configurations.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if not actual_institution:
        return redirect('/no_institution/')

    if not actual_institution.date_debut or not actual_institution.date_fin:
        return redirect('/define-periode/')
    context['institution'] = request.user.personnel.actual_institution
    context['menu'] = 'c'
    context['g_v'] = 'e'
   
    dataset = DataSet.objects.filter(m_institution = actual_institution)
    champ = Champ.objects.filter(institution= actual_institution)
    context['champ'] = champ
    context['dataset'] = dataset
    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

    periodes_a_saisir = actual_institution.get_periodes_disponibles()    

    context['periodes_a_saisir'] = periodes_a_saisir
   
    return render(request, template, context)


def champs_par_entite(request):
    entity_id = request.GET.get('entity_id')
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if not actual_institution:
        return redirect('/no_institution/')

    

    print("DB RAW :", list(
        Champ.objects.values('id', 'name', 'entity_id', 'institution_id')
    ))

    print("PAR ENTITY :", Champ.objects.filter(entity_id=entity_id).count())
    print("PAR INSTITUTION :", Champ.objects.filter(institution=actual_institution).count())

    champs = Champ.objects.filter(
        entity_id=entity_id,
        institution=actual_institution
    )

    print("FILTRE FINAL :", champs.count())
    print("DATA JSON :", list(champs.values('id','name','type')))
    print("====================================\n")

    return JsonResponse(list(champs.values('id','name','type')), safe=False)


def DynamicInput(request, id):
  
    entity = InsitutionEntities.objects.get(id=int(id))
    entitytype = entity.m_entity_type  # Récupère via relation
    
    template = 'editdynamicinput.html'
  
    context = basis(request)
    context['entity'] = entity  # ← Objet complet
    context['entitytype'] = entitytype
    context['actual_institution'] = entity.m_institution
    
    champs = Champ.objects.filter(entity_id=entitytype)
    context['champs'] = champs
    context['menu'] = 'c'
    context['g_v'] = 'e'
    return render(request, template, context)


def deleteChamp(request, id):
    champ =  Champ.objects.get(id=int(id))
    champ.delete()
    dj_messages.success(request, "Champ d'information Retire")
    return redirect(request.META.get('HTTP_REFERER','/'))


def filter_op_search(request):
    search = request.POST['search']
    return filter_op(request, search)


def filter_op(request, search="#"):
    try:
        niveau = int(request.POST['niveau'])
        periode = request.POST['periode']
        structure = request.POST['structure']
    except:
        niveau = -1
        periode = "#"
        structure = "#"
    try:
        only_not = int(request.POST["only_not"])
    except:
        only_not = 0
    return operations_home(request, niveau, structure, periode, search, only_not)


def notifs(request):
    user_id = request.GET.get('value')
    insti_id = request.GET.get('institution')
    actual_institution = Institution.objects.get(id=int(insti_id))
    perso = Personnel.objects.get(bd_user__id=int(user_id))
    if actual_institution.repeat_mode == False:
        operations1 = list()
        operations = Operation.objects.filter(personnel=perso)
        operations_report = Operation.objects.filter(accountable=perso, etat='1')
        count_is_consulted = Operation.objects.filter(consulted=perso, etat='1').count()
        count_is_informed = Operation.objects.filter(informed=perso, etat='2',is_deleted=False).count()


    else:
        operations1 = Operation.objects.filter(personnel=perso)
        operations = OperationDetails.objects.filter(m_operation__personnel=perso)
        operations_report = OperationDetails.objects.filter(m_operation__accountable=perso, etat='1')
        count_is_consulted = OperationDetails.objects.filter(m_operation__consulted=perso, etat='1').count()
        count_is_informed = OperationDetails.objects.filter(m_operation__informed=perso, etat='2',is_deleted=False).count()

    # General_Results
    nb_taches = 0
    nb_have_rapported = 0
    nb_is_done = 0
    nb_have_to_do = 0
    nb_observations = 0

    nb_have_rapported2 = 0
    nb_is_done2 = 0
    nb_have_to_do2 = 0
    nb_observations2 = 0
    if True:
        for o in operations1:
            if o.etat == '0':
                nb_have_to_do += 1
                nb_taches += 1
                if o.institution() == actual_institution:
                    nb_have_to_do2 += 1
        for o in operations:
            if o.etat == '1':
                nb_have_rapported += 1
                if o.institution() == actual_institution:
                    nb_have_rapported2 += 1
            else:
                nb_is_done += 1
                if o.institution() == actual_institution:
                    nb_is_done2 += 1

        for o in operations_report:
            nb_observations += 1
            if o.institution() == actual_institution:
                nb_observations2 += 1

    data = {
        'result': nb_taches,
        'have_to_done': nb_have_to_do,
        'is_done': nb_is_done,
        'have_rapported': nb_have_rapported,
        'have_to_done2': nb_have_to_do2,
        'is_done2': nb_is_done2,
        'have_rapported2': nb_have_rapported2,
        'nb_observations': nb_observations,
        'nb_observations2': nb_observations2,
        'count_is_consulted': count_is_consulted,
        'count_is_informed': count_is_informed
    }
    # entities = institution.get_entities()
    indicateurs_all = Indicateur.objects.filter(m_institution=actual_institution).count()
    data["indi_total"] = indicateurs_all
    return JsonResponse(data)


def indicateurs_ajax(request):
    actual_institution = request.GET.get("institution")
    actual_year = request.GET.get("actual_year")

    try:
        entity_type = int(request.GET.get("entity_type"))
        type_indic = request.GET.get("type_indic")
    except:
        entity_type = None

    try:
        id_entity = int(request.GET.get("id_entity"))
        id_entity = Entity.objects.get(id=id_entity)
    except:
        id_entity = None

    if entity_type == None:
        if id_entity != None:
            indicateurs_all = Indicateur.objects.filter(m_enti=id_entity)
        else:
            indicateurs_all = Indicateur.objects.filter(m_institution=actual_institution)
        nb_all = indicateurs_all.count()
        indicateurs_renseignes = list()
        nb_renseignes = 0

        for i in indicateurs_all:
            if i.actu_value != None:
                indicateurs_renseignes.append(i)
                nb_renseignes += 1

        indicateurs_values = list()
        cibles = list()
        for i in indicateurs_renseignes:
            cibles.append(i.get_cibles(actual_year))
            indicateurs_values.append(i.actu_value())
        data = {
            'all': nb_all,
            'nb_renseignes': nb_renseignes,
            'cibles': cibles,
            'indicateurs_values': indicateurs_values
        }
    elif type_indic == "F":
        if id_entity == None:
            eT = EntityType.objects.filter(id=entity_type).first()
            entities = eT.lines()
        else:
            eT = id_entity.m_type_entity
            entities = id_entity.sub_entities()
        resul1 = list()
        resul2 = list()
        for e in entities:
            try:  # it may be Operation
                operations = e.operations()
                if eT.is_tache == False:
                    taches = e.taches()
                else:
                    taches = [e]
                tmp = 0
                tmp2 = 0
                for t in taches:
                    if t.montant != None:
                        tmp += int(t.montant)
                for o in operations:
                    tmp2 += int(o.montant2)
                resul1.append(tmp)
                resul2.append(tmp2)
            except:
                pass

        data = {
            'list_montant1': resul1,
            'list_montant2': resul2
        }
        entq = list()
        entq_id = list()
        for e in entities:
            entq.append(str(e))
            entq_id.append(str(e.id))
        data['entities'] = entq
        data["entities_id"] = entq_id
    else:
        if id_entity == None:
            eT = EntityType.objects.filter(id=entity_type).first()
            entities = eT.lines()
        else:
            entities = [id_entity]
        indicateurs_all = Indicateur.objects.filter(m_enti__in=entities)
        ens = dict()
        ens_good = dict()
        ens_bad = dict()
        nbE = indicateurs_all.count()
        for i in entities:
            ens[str(i.id)] = 0
            ens_good[str(i.id)] = 0
            ens_bad[str(i.id)] = 0

        for i in indicateurs_all:
            ens[str(i.m_enti.id)] += 1
            try:
                if int(i.get_cibles(actual_year)) > int(i.actu_value()):
                    ens_bad[str(i.m_enti.id)] += 1
                else:
                    ens_good[str(i.m_enti.id)] += 1
            except:
                pass

        if nbE > 0:
            for i in entities:
                ens[str(i.id)] = ens[str(i.id)]  # *100/nbE
                ens_good[str(i.id)] = ens_good[str(i.id)]  # *100/nbE
                ens_bad[str(i.id)] = ens_bad[str(i.id)]  # *100/nbE

        list_ens = list()
        list_ens_good = list()
        list_ens_bad = list()
        for i in entities:
            list_ens.append(ens[str(i.id)])
            list_ens_good.append(ens_good[str(i.id)])
            list_ens_bad.append(ens_bad[str(i.id)])
        data = {
            'list_ens': list_ens,
            'list_ens_good': list_ens_good,
            'list_ens_bad': list_ens_bad
        }
        entq = list()
        entq_id = list()
        for e in entities:
            entq.append(str(e))
            entq_id.append(str(e.id))
        data['entities'] = entq
        data["entities_id"] = entq_id
    return JsonResponse(data, safe=False)


def institutions(request, search=None):
    template = "institution.html"

    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
        
    context['groupe'] = Groupe_institution.objects.all()
    context['baniere'] = Baniere.objects.all()
    context['other_projects'] = Institution.objects.filter(is_active=True)
    
    institutions1 = list()
    
    # Correction : ajout de la vérification s.m_structure et s.m_structure.institution
    structures = Personnel_Structure.objects.filter(m_personnel=request.user.personnel)
    for s in structures:
        if s.m_structure and s.m_structure.institution:
            if s.m_structure.institution not in institutions1:
                institutions1.append(s.m_structure.institution)
                
    # Ajout des institutions dont l'utilisateur est propriétaire
    for i in Institution.objects.filter(owner__m_user__id=request.user.id):
        if i not in institutions1:
            institutions1.append(i)
            
    # Filtrage par recherche
    if search:
        institutions1 = [i for i in institutions1 if (i.nom and search.lower() in i.nom.lower()) or (i.sigle and search.lower() in i.sigle.lower())]

    institutions1 = [i for i in institutions1 if i is not None]
    institutions1 = sorted(institutions1, key=lambda t: t.sigle or "")
    
    paginator_o = Paginator(institutions1, 2500)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    
    context['institutions1'] = elements_page
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    context['menu'] = 'i'
    
    maintenant = timezone.now()

    context['operations_delay'] = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        m_institution=actual_institution, 
        etat=0
    ).count()


    return render(request, template, context)


def set_institution(request, institution_id):
    institution = Institution.objects.get(id=institution_id)
    request.user.personnel.actual_institution = institution
    request.user.personnel.save()
    return redirect("/")


def operations_details_list(request, operation_id):
    template = "operations_details_list.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    operation = Operation.objects.get(id=operation_id)
    operation_heritage = Operation.objects.filter(parent_id=operation_id,m_institution=actual_institution)
    context["operation"] = operation
    context['operation_heritage'] = operation_heritage
    return render(request, template, context)


def save_period(request):
    institution = request.POST['institution']
    periode = request.POST['periode']
    decoupage = request.POST['decoupage']
    edit_or_create = request.POST['edit_or_create']
    try:
        big_period = request.POST["big_periode"]
        sub_period = 0
    except:
        sub_period = None
    if sub_period != None:
        r_big_period = Periode.objects.get(id=int(big_period))
        sub_period = request.POST["sub_period"]
        details = request.POST["details"]
        if edit_or_create != 'e':
            r_sub_period = SubPeriode(m_periode=r_big_period, m_sub_value=periode, m_decoupage=decoupage,
                                      m_decoupage_description=details)
        else:
            edit_id = request.POST['edit_id']
            r_sub_period = SubPeriode.objects.get(id=int(edit_id))
            r_sub_period.m_periode = r_big_period
            r_sub_period.m_sub_value = periode
            r_sub_period.m_decoupage = decoupage
            r_sub_period.m_decoupage_description = details
        r_sub_period.save()
    else:
        if edit_or_create != 'e':
            r_period = Periode(m_value=periode, m_decoupage=decoupage)
        else:
            edit_id = request.POST['edit_id']
            r_period = Periode.objects.get(id=int(edit_id))
            r_period.m_value = periode
            r_period.m_decoupage = decoupage
        r_period.save()
        if edit_or_create != 'e':
            institution = Institution.objects.get(id=int(institution))
            i_periode = Institution_Periodes(m_institution=institution, m_periode=r_period)
            i_periode.save()
    return redirect("/configurations/")


def ajax_graphiques(request):
    data = dict()
    id_tache = int(request.GET.get('id_graph'))
    type_graph = request.GET.get('type_graph')
    nature_graph = int(request.GET.get('nature_graph'))
    inst_graph = Institution.objects.get(id=int(request.GET.get('inst_graph')))
    actual_config = inst_graph.default_options

    if nature_graph != -1:
        element = InsitutionEntities.objects.filter(m_institution=inst_graph,
                                                    m_hierachie=nature_graph).first().m_entity_type
    else:
        element = InsitutionEntities.objects.filter(m_institution=inst_graph).last().m_entity_type

    if element.is_tache:
        entity = Tache.objects.get(id=id_tache)
        operations = entity.operations()
        nb_operations = len(operations)
    else:
        entity = Entity.objects.get(id=id_tache)

    if type_graph == 'eT':
        if element.is_tache:
            tache_tmp = Tache.objects.get(id=entity.id)
            plansT = list()
            for p in tache_tmp.plannification().table():
                plansT.append(p)
            x_abcisses = list()
            for p in plansT:
                for xi in inst_graph.default_subperiod.decoup_desc_slip2():
                    x_abcisses.append(str(p) + "-" + str(xi))

            # Matrice des mois
            result = list()

            x_interval = tache_tmp.plannification().table()
            operations = tache_tmp.operations()
            nb_operations = operations.count()
            tmp_sum = 0
            nb_x_abcisses = 0
            tmp_dict = list()
            for x in x_interval:
                # tmp_sum = 0
                operations_2 = operations.filter(m_tache_plannification=x)
                all_dict = list()
                for op in operations_2:
                    x_dict = list()
                    for t in op.periodes().desc_split():
                        x_dict.append(0)
                    i_x_d = 0

                    for t in op.periodes().desc_split():
                        if actual_config == True:
                            if t == '2':
                                tmp_val = 100
                            else:
                                tmp_val = 0
                        else:
                            if t != '9':
                                ds = {'0': 0, '1': 0, '2': 100}
                                tmp_val = ds[op.etat]
                            else:
                                tmp_val = 0

                        x_dict[i_x_d] += tmp_val
                        i_x_d += 1
                    all_dict.append(x_dict)
                # all_dict contient la matrice d'un mois i)

                tmp_dict_result = list()
                if operations_2.first() != None:
                    for t in operations_2[0].periodes().desc_split():
                        tmp_dict_result.append(0)
                    for a_dict in all_dict:
                        ia = 0
                        for a in a_dict:
                            tmp_dict_result[ia] += a
                            ia += 1
                tmp_dict += tmp_dict_result
            result_tmp = 0
            result = list()
            for t in tmp_dict:
                result_tmp += t
                result.append((result_tmp / nb_operations))
        else:
            x_abcisses = inst_graph.default_period.decoup_slip()
            tmp = list()
            taches = entity.taches()
            discovered = list()
            index_tmp = 0
            nb_taches = len(taches)
            for x in x_abcisses:
                tmp.append(0)
                for t in taches:
                    if x in t.plannification().table() and t not in discovered:
                        tmp[index_tmp] += t.progression()
                        discovered.append(t)
                index_tmp += 1
            y_abcisses = list()
            for y in range(index_tmp):
                if nb_taches > 0:
                    y_abcisses.append((tmp[y] / nb_taches))
                else:
                    y_abcisses.append(0)
            result = list()
            rst = 0
            for y in y_abcisses:
                rst += y
                result.append(rst)
    elif type_graph == 'p':
        x_abcisses = set()
        result_x = list()
        y_abcisses = list()
        for o in operations:
            x_abcisses.add(o.personnel)
        for perso in x_abcisses:
            y_abcisses.append(perso.progression_taches(inst_graph))
        for x in x_abcisses:
            result_x.append(str(x))
        x_abcisses = result_x
        result = y_abcisses
    elif type_graph == 't':
        x_abcisses = list()
        result = list()
        subs = entity.sub_entities()
        try:
            sub_name = str(subs[0].m_type_entity)
        except:
            sub_name = " "
        i = 0
        for x in subs:
            result.append(x.progression())
            x_abcisses.append(str(x))
            i += 1
        data['nb_sub'] = i
        data['sub_names'] = sub_name
    data['x_abcisses'] = x_abcisses
    data['y_abcisses'] = result
    return JsonResponse(data, safe=False)


def get_elements(request):
    # Elements can be Entity, Forms
    if True:  # try:
        other_limk = request.GET.get("other")
        institution = Institution.objects.get(id=int(request.GET.get('institution')))
        if other_limk == "dS":
            dSs = DataSet.objects.filter(m_institution=institution)
            data = {
                "datasets": list(),
                "datasets_id": list()
            }
            for d in dSs:
                data["datasets"].append(str(d))
                data["datasets_id"].append(str(d.id))
        elif other_limk == "dE_code":
            data = dict()
            codes = request.GET.get("codes").split("#")
            result = list()
            codes_replace = list()
            for code in codes[:-1]:
                res = list()
                j = 0
                n = len(code)
                while j < n:
                    if code[j] == "$":
                        j += 1
                        k = j
                        while code[j] != "$":
                            j += 1

                        res.append(code[k:j])
                        j += 2
                    else:
                        j += 1
                tmp_res = list()
                tmp_res2 = list()
                for r in res:
                    tmp_res.append(str(DataElement.objects.get(id=int(r))))
                    tmp_res2.append(r)
                result.append(tmp_res)
                codes_replace.append(tmp_res2)
            data["data_elts"] = result
            data["codes_replace"] = codes_replace
        elif other_limk == "dI_formula":
            values = request.GET.get("value").split("#")
            data_elts = DataSet.objects.get(id=int(request.GET.get("dataset")))
            result_formula = list()
            for v in values[:-1]:
                ind = Indicateur.objects.get(id=int(v))
                result_formula.append(ind.m_numerateur)
            data = dict()
            data["data_elts"] = data_elts.join_dataelts()
            data["formulas"] = result_formula
    else:  # except:
        value = int(request.GET.get('value'))
        nature = int(request.GET.get('nature'))
        institution = Institution.objects.get(id=int(request.GET.get('institution')))
        entity_type = InsitutionEntities.objects.filter(m_hierachie=nature, m_institution=institution).select_related(
            'm_institution').first().m_entity_type
        # entity to upload
        entity = Entity.objects.get(id=value)
        default_fields = entity_type.fields()
        default_fields_type = entity_type.type_fields()
        default_fields_values = entity.values()
        # Default Values to putt
        expected_fields = entity_type.fields_rapported()
        expected_types_type = entity_type.type_fields_rapported()
        results = list()
        data = {
            'entity': str(entity),
            'default_fields': default_fields,
            'default_fields_type': default_fields_type,
            'default_fields_values': default_fields_values,
            'expected_fields': expected_fields,
            'expected_types_type': expected_types_type
        }
    return JsonResponse(data, safe=False)


def get_elements_hierachy(request):
    nature = int(request.GET.get('nature'))
    institution = Institution.objects.get(id=int(request.GET.get('institution')))
    if nature == -100:
        type_entity = request.GET.get('type_entity')
        role = Role.objects.get(id=int(type_entity))
        entity_type = role.m_simple_auth
    elif nature != -1:
        entity_type = InsitutionEntities.objects.filter(m_hierachie=nature,
                                                        m_institution=institution).first().m_entity_type
    else:
        entity_type = InsitutionEntities.objects.filter(m_institution=institution).last().m_entity_type
    try:
        big_entity = int(request.GET.get('big_entity'))
        ent = Entity.objects.get(id=int(big_entity))
        lines = ent.sub_entities()
    except:
        lines = entity_type.lines()
    tmp = list()
    ids = list()
    for l in lines:
        tmp.append(str(l))
        ids.append(l.id)
    data = {
        'lines': tmp,
        'ids': ids
    }
    return JsonResponse(data, safe=False)


def get_entities_subsequency(request):
    pass


def get_elements_subsequency_true(request):
    nature = int(request.GET.get('nature'))
    entity = int(request.GET.get('entity'))
    report = int(request.GET.get('report'))
    try:
        institution = int(request.GET.get("institution"))
    except:
        institution = None
    if entity != -1:
        try:
            entity = Entity.objects.get(id=entity)
        except:
            entity = 0
        elts = entity.child_trees()
    else:
        elts = [Institution.objects.get(id=institution).top_entity().lines()]

    data_names = list()
    data_ids = list()
    for elt in elts:
        tmp_id = list()
        tmp_name = list()
        for e in elt:
            tmp_id.append(e.id)
            tmp_name.append(str(e))
        data_names.append(tmp_name)
        data_ids.append(tmp_id)

    data = {
        'data_ids': data_ids,
        'data_names': data_names
    }
    return JsonResponse(data, safe=False)


def get_elements_subsequency(request):
    nature = int(request.GET.get('nature'))
    entity = int(request.GET.get('entity'))
    report = int(request.GET.get('report'))
    try:
        institution = int(request.GET.get("institution"))
    except:
        institution = None
    try:
        entity = Entity.objects.get(id=entity)
    except:
        entity = 0

    if report == 0:
        operations = Operation.objects.filter(etat='0', personnel=request.user.personnel).values('code')
    elif report == 1:
        operations = Operation.objects.filter(etat='1', accountable=request.user.personnel).values('code')
    elif report == 2:
        operations = Operation.objects.filter(etat='1', consulted=request.user.personnel).values('code')
    elif report == 3:
        operations = Operation.objects.filter(etat='2', informed=request.user.personnel).values('code')
    else:
        operations = Operation.objects.filter().values('code')

    if institution != None:
        institution = Institution.objects.get(id=institution)
        operations = operations.filter(m_institution=institution)

    bool(operations)
    result = list()
    if entity != 0:
        for o in operations:
            try:
                if o['code'] not in ["", None] and o['code'].split("#")[nature] == str(entity.id):
                    result.append(o)
            except:
                pass
    else:
        pre_hierachie = int(request.GET.get("pre_hierachy"))
        if pre_hierachie not in [0, -1]:
            for o in operations:
                if o['code'] not in ["", None] and o['code'].split("#")[(nature - 1)] == str(pre_hierachie):
                    result.append(o)
        elif nature == 0:
            result = list(operations)
    steps = list()

    k = 0
    if True:
        if report != 100:
            for i in operations[0]['code'].split("#"):
                steps.append(set())
                k += 1
        else:
            for i in list(operations)[-1]['code'].split("#"):
                steps.append(set())
                k += 1
    else:
        pass

    # Recuperer les Operations
    i = 0
    for o in result:
        i = 0
        for j in range(k):
            if o['code'] not in [None, "", " "]:
                steps[i].add(o['code'].split("#")[j])
                i += 1

    # Transformer en Liste
    ajax_steps = list()
    for s in steps:
        ajax_steps.append("#".join(list(s)))

    ajax_steps2 = list()
    for s in steps:
        s3 = list(s)
        s2 = list()
        for t in s3:
            if t not in ['', None]:
                s2.append(int(t))
        a = Entity.objects.filter(id__in=list(s2))
        a2 = [str(t) for t in list(a)]
        ajax_steps2.append("#".join(a2))

    data = {
        'operations': result,
        'ajax_steps': ajax_steps,
        'ajax_steps2': ajax_steps2
    }
    return JsonResponse(data, safe=False)


def save_valid_rapport(request):
    nature = request.POST['nature']
    resultat = request.POST['resultat_realise']
    institution = Institution.objects.get(id=int(request.POST['institution']))
    entity_type = InsitutionEntities.objects.filter(m_hierachie=nature, m_institution=institution).first().m_entity_type
    entity = Entity.objects.get(id=int(request.POST['value']))
    entity.is_rapported = True
    entity.save()
    tR = EntityRapport(m_entity=entity, m_resultat_realise=resultat)
    tR.save()
    return redirect('/' + nature + '/')


def filter_entities(request):
    institution = Institution.objects.get(id=int(request.POST['institution']))
    sub_value = request.POST['sub_value']
    hierachie = int(request.POST['hierachie'])
    tmp_hierachie = hierachie - 1
    if hierachie <= 0:
        hierachie = 0
        value = '0'
    else:
        entity_type = InsitutionEntities.objects.filter(m_institution=institution,
                                                        m_hierachie=(hierachie - 1)).first().m_entity_type
        entity_type_actual = InsitutionEntities.objects.filter(m_institution=institution,
                                                               m_hierachie=(hierachie)).first().m_entity_type
        enums_list = list()
        enums = entity_type_actual.enum_fields()['result']
        if entity_type_actual.m_enum_values not in ['', None]:
            for val in enums:
                enums_list.append(request.POST["enum_" + val['name']])
        if enums_list != list():
            enums_list = "||".join(enums_list)
        value = request.POST[str(entity_type)]
    # gestionnaire(request,gest_val,gest_id=0,name=None,structure=None,periode=None)
    if value != '0':
        element = Entity.objects.get(id=int(value))
        if enums_list != list():
            response = redirect('/gestionnaire/' + str(tmp_hierachie) + '/' + str(element.id) + '/')
        else:
            response = gestionnaire(request, str(tmp_hierachie), str(element.id), None, None, None, enums_list)
    else:
        response = redirect('/gestionnaire/' + str(hierachie) + '/')
    return response


def search(request):
    if request.user.is_authenticated == True:
        template = "search.html"
        val = request.POST['search']
        context = basis(request)
        searches = list()
        entities = context['actual_institution'].get_entities()
        for e in entities:
            lines = e.m_entity_type.lines()
            hierachie = e.m_hierachie
            def_color = '#00a2c3'
            if e.m_entity_type.is_tache:
                def_color = 'orange'
            for l in lines:
                if val in str(l):
                    searches.append({'nature': 'e', 'label': e, 'value': l, 'hierachie': hierachie, 'color': def_color})

        for s in Structure.objects.filter(nom__contains=val, institution=context['actual_institution']):
            searches.append({'nature': 's', 'label': 'Structure', 'value': s, 'color': '#9012a1'})

        for s in Personnel.objects.filter(nom__contains=val):
            searches.append({'nature': 'p', 'label': 'Personnel', 'value': str(s), 'color': '#12c304'})

        context['searches'] = searches
    else:
        return redirect("/")
    return render(request, template, context)


def search2(request, menu):
    search = request.POST["search"]
    if menu == 'i':
        response = institutions(request, search)
    elif menu == 'p2':
        response = personnels(request, search)
    elif menu == 'p2_RACI':
        response = personnels_raci(request, search)
    elif menu == 'r':
        response = roles(request, search)
    elif menu == 'aN':
        response = alert_notifs(request, search)
    return response


@login_required(login_url='/log_account')
def messages(request):
    template = "search.html"
    context = basis(request)
    context['msg_view'] = True
    results = list()
    personnel = request.user.personnel
    accounted = personnel.operations_accounted()
    bool(accounted)
    """
	for o in Operation.objects.filter():
		if  o.rapported() not in [None,'0'] and o.progression()<100 and context['permissions'] > 0:
			results.append({'value':o,'name':'Operation','link':'o','nature':'r'})
	"""
    for o in accounted:
        if o.rapported() not in [None, '0'] and o.progression() < 100:
            # and context['permissions'] > 0
            results.append({'value': o, 'name': 'Operation', 'link': 'o', 'nature': 'r'})
    entities_type = context['actual_institution'].get_entities()
    nb_observations = 0
    """
	for e in entities_type:
		lines = e.m_entity_type.lines()
		for l in lines :
			if l.is_rapported != True and l.progression() == 100:
				results.append({'value':l,'name':str(l.m_type_entity),'link':'o','nature':'o'})
	"""
    context['msgs'] = True
    paginator_o = Paginator(results, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # oeuvres_date
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    return render(request, template, context)


def bad_pass(request):
    mail = request.POST['mail']
    sent = False
    try:
        subject = "Restauration de Mot de Passe"
        code = ""
        import random
        for i in range(0, 6):
            code += str(random.randint(0, 9))
        # r_bd_user.set_password('User'+password)
        message = " Entrez ce code pour restaurer votre Compte "
        email = r_perso.mail
        email_from = settings.EMAIL_HOST_USER
        recipient_list = [email, ]
        send_mail(subject, message, email_from, recipient_list, fail_silently=False)
        sent = True
    except:
        pass
    data = {
        'sent': sent
    }
    if sent == True:
        data['code'] = code
    return JsonResponse(data)


def notifs_rapp(request):
    user_id = request.GET.get('value')
    insti_id = request.GET.get('institution')
    insti_id = Institution.objects.get(id=int(insti_id))
    # perso = Personnel.objects.get(bd_user__id=int(user_id))
    operations = Operation.objects.filter(personnel=request.user.personnel)
    # General_Results
    nb_is_rapported = 0
    nb_have_to_report = 0
    nb_observations = 0

    nb_is_rapported2 = 0
    nb_have_to_report2 = 0
    nb_observations2 = 0

    actual_institution = insti_id

    context = basis(request)
    perso = request.user.personnel
    for o in operations:
        if o.etat == '0':
            nb_have_to_report += 1
            if o.institution() == actual_institution:
                nb_have_to_report2 += 1
        elif o.etat == '1':
            nb_is_rapported += 1
            if o.institution() == actual_institution:
                nb_is_rapported2 += 1
    entities_type = insti_id.get_entities()

    nb_observations = Operation.objects.filter(etat='1', accountable=perso).count()

    for e in entities_type:
        lines = e.m_entity_type.lines()
        for l in lines:
            if l.is_rapported != True and l.progression() == 100:
                nb_observations += 1

    personnel = request.user.personnel
    # for o in operations
    """
	for o in accounted:#o.institution() in context['personnel'].all_institutions() and
		if o.progression() < 100 and o.rapported() not in ['0',None]:
			# and context['permissions'] > 0
			nb_observations += 1
	"""
    data = {
        'nb_have_to_report': nb_have_to_report,
        'nb_is_rapported': nb_is_rapported,
        'nb_observations': nb_observations,
        'nb_have_to_report2': nb_have_to_report2,
        'nb_is_rapported2': nb_is_rapported2,
        'nb_observations2': nb_observations2
    }
    return JsonResponse(data)


def valid_observations(request):
    element_id = request.POST["element_id"]
    valid_attributes = request.POST['attributes']

    element = Entity.objects.get(id=int(element_id))
    is_tache = element.m_type_entity.is_tache
    if is_tache:
        element = Tache.objects.get(id=int(element_id))
    element.is_rapported = True
    element.m_reported_fields = valid_attributes
    element.save()
    return redirect('/operations/')


def print_mail_file(request):
    owners = Owner.objects.filter()
    mail_lists = list()
    for o in owners:
        mail_lists.append(o.m_user.email)
    context = {
        'mail_lists': mail_lists
    }
    template = "csv_template.html"
    return render(request, template, context)


def ajax_restore(request):
    import random
    r_mail = request.GET.get('mail')
    code = ""
    for i in range(6):
        code += str(random.randint(0, 9))
    message_context = {
        'code': code,
    }
    subject = " "
    message = render_to_string('mails/new_code.html', message_context)
    email = r_mail
    email_from = settings.EMAIL_HOST_USER
    recipient_list = [email, ]
    msg = EmailMessage(subject, message, email_from, recipient_list)
    msg.content_subtype = 'html'
    try:
        msg.send()
        send = '0'
    except:
        send = '1'
    data = {
        'code': code,
        'send': send
    }
    return JsonResponse(data)


def restorepass(request):
    mail = request.POST['restore']
    password = request.POST['password']
    user = User.objects.filter(email=mail).first()
    user.set_password(password)
    user.save()
    login(request, user)
    return redirect('/')


def documentation(request):
    document = OperaFile.objects.filter(m_name="DOCU").first().m_file.url
    return redirect(document)


# New Updates
@login_required(login_url='/log_account')
def chaine_indicateurs(request):
    template = "chaine_resultat.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    context['menu'] = 'l'
    context['top_entities'] = actual_institution.top_entity().lines()
    context['this_entities'] = entites_chaine(request, actual_institution)   # ← idem : la page chaîne de résultats suit la période
    return render(request, template, context)


def get_indicateur_value(request):
    indicateur = Indicateur.objects.get(id=int(request.GET.get('id_indicateur')))
    fields = indicateur.m_fields
    periodicite = indicateur.m_periodicite
    final_cible = indicateur.m_final_cible
    if final_cible == None:
        final_cible = ""
    cibles = indicateur.m_cibles
    data_verification = indicateur.m_data_verification

    verification_indi = indicateur.m_verification_indi

    data = {
        'obj': indicateur.m_objectif_indi,
        'indicateur': indicateur.m_name,
        'fields': fields,
        'periodicite': periodicite,
        'final_cible': final_cible,
        'cibles': cibles,
        'verification_indi': verification_indi,
        'data_verification': data_verification,
        "data_verificationind": "#",
        'others': "#"
    }
    tmp_verifi = data_verification.split("#")
    if tmp_verifi[0] == "1":
        ind_ve = DataSet.objects.get(id=int(tmp_verifi[1]))
        data["data_verificationind"] = str(ind_ve)
        data["data_verificationind_url"] = "/data_form/" + str(ind_ve.id) + "/0/"
    if indicateur.m_others not in [None, ""]:
        data["others"] = indicateur.m_others
    return JsonResponse(data, safe=False)


def ajax_institution(request):
    sens = request.GET.get('sens')
    devise = request.GET.get('devise')
    institution = request.GET.get('institution')
    institution = Institution.objects.get(id=int(institution))
    if int(sens) == 1:
        institution.default_options = False
    elif int(sens) == 0:
        institution.default_options = True
    elif int(sens) == 3:
        institution.finan_options = None
    elif int(sens) == 2:
        institution.finan_options = devise
    institution.save()
    data = {
        'nada': True
    }
    return JsonResponse(data, safe=False)


def evaluer_detail(request, gest_id=0):
    return evaluer(request, "0", 0, None, gest_id)


def indic_plus(request, indic_id):
    context = basis(request)
    entity = Entity.objects.get(id=int(indic_id))
    template = "indic_plus.html"
    context['entity'] = entity
    return render(request, template, context)


def data_elements(request, indic_id=None):
    context = basis(request)
    indic_id = indic_id or request.GET.get('indic_id')   # corrigé : indic_id n'était pas défini
    entity = get_object_or_404(Entity, id=int(indic_id or 0))
    template = "indic_plus.html"
    context['entity'] = entity
    return render(request, template, context)


@login_required(login_url='/log_account')
def dataelts(request, elt_id=0, elt_str=0):
    context = basis(request)
    context['g_v'] = 'eD'
    if elt_id == 0:
        template = "dataelts.html"
        actual_institution = context.get('actual_institution')
        indicateurs = Indicateur.objects.filter()
        dataelts = DataElement.objects.filter(m_institution=context["actual_institution"])
        context['indicateurs'] = indicateurs
        context['dataelts'] = dataelts
        groupe_element=GroupeElement.objects.all()
        context['groupe_element']=groupe_element
        periode = actual_institution.get_periodes_actif()
        context['periode'] = periode
        cummul_data = DSet_DElt.objects.all()
        context['cummul_data'] = cummul_data
    else:
        template = "data_element_id.html"
        dataelt = DataElement.objects.get(id=int(elt_id))
        context["dataelt"] = dataelt
        context["structures"] = Structure.objects.filter(institution=context["actual_institution"])
        if elt_str == 0:
            context["actu_struc"] = context["structures"].first()
        else:
            context["actu_struc"] = Structure.objects.get(id=int(elt_str))
        # lines = dataelt
        tmps = dataelt.element_values(context["actu_struc"])
        periods_tmp = dict()
        p_tmps = list()

        class DEL:
            def __init__(self, e1, e2, e3=0):
                self.sup_period = e1
                self.period = e2
                self.value = e3

            def __repr__(self):
                return self.sup_period

        for t in tmps:
            a = t.m_dataset_value.m_period_value + "-" + t.m_dataset_value.m_sub_period_value
            if a in p_tmps:
                if t.m_value not in ["", None]:
                    periods_tmp[a].value += float(t.m_value)
            else:
                elts = DEL(t.m_dataset_value.m_sub_period_value, t.m_dataset_value.m_period_value, 0)
                if t.m_value not in ["", None]:
                    elts.value = float(t.m_value)
                else:
                    elts.value = 0
                periods_tmp[a] = elts
                p_tmps.append(a)
        context["values"] = list()
        for p in p_tmps:
            context["values"].append(periods_tmp[p])
    # context["values"].group_by = ['designation']
    return render(request, template, context)


@login_required(login_url='/log_account')
def dataelts_indic(request):
    template = "dataelts_indic.html"
    context = basis(request)
    context['is_indi'] = True
    context['indicateurs'] = list()
    tmps_is = Indicateur.objects.filter()
    dataelts = DataElement.objects.filter()
    for i in tmps_is:
        enti = i.m_enti
        if enti != None:
            if enti.m_type_entity.get_institution(context['actual_institution']) != None:
                context['indicateurs'].append(i)
    context['dataelts'] = dataelts
    return render(request, template, context)


def ajax_progression(request):
    plannify = request.GET.get("plannify")
    periode = Periode.objects.get(id=int(request.GET.get("periode")))

    year = request.GET.get("year")
    institution = request.GET.get("institution")
    institution = Institution.objects.get(id=int(institution))
    sub_period = institution.default_subperiod

    try:
        mods = request.GET.get("mods")
    except:
        mods = None

    try:
        entity = request.GET.get("entity")
    # entity_type =  request.GET.get("entity_type")
    except:
        entity = None

    progression = 0
    t_plannify = list()

    """
	for t in taches:
		t_plannify.append(t.plannification())
	"""
    result = list()
    if plannify != "#":
        cumulate = int(request.GET.get("cumul1"))  # 1 #Mettre une variable
        nb_ops = 0
        ops = list()
        if entity == None:
            operations = Operation.objects.filter(m_institution=institution)
        else:
            operations = Entity.objects.get(id=int(entity)).operations()
        bool(operations)
        for o in operations:
            ops.append(o)

        try:
            tmp_val = get_period_values(periode, plannify + "_")[0]
        except:
            tmp_val = None

        if tmp_val != None:
            result.append(tmp_val)
            for o in ops:
                if o.m_tache_plannification != None:
                    v = get_period_values(periode, o.m_tache_plannification + "_")
                    cond1 = (cumulate == 0) and int(v[0]) == int(tmp_val)
                    cond2 = (cumulate == 1) and int(v[0]) <= int(tmp_val)
                    if len(v) > 0:
                        if cond1 or cond2:
                            progression += o.progression()
                            nb_ops += 1
                else:
                    pass
        glob_ops = int(request.GET.get("cumul2"))  # 1
        if glob_ops == 1:
            nb_ops = operations.count()
        if nb_ops > 0:
            progression /= nb_ops
    else:
        if mods in [None, "0"]:
            prs = list()
            tops = institution.top_entity().lines()
            plannify_all = request.GET.get("plannify_all")
            plannify_all = plannify_all.split("#")[:-1]
            t_plannify2 = t_plannify
            t_plannify = subperiods_value(periode, year)
            mrd_t = list()
            i_t = 0
            for t in tops:
                mrd_t.append(list())
                for p in t_plannify:
                    mrd_t[i_t].append(0)
                i_t += 1

            i_t = 0

            for to in tops:
                nb_jT = 0
                if to.m_type_entity.is_tache == False:
                    tach = to.taches()
                else:
                    tach = [to]
                ops = list()
                for t in tach:
                    ops += t.operations()
                t_plannify2 = list()
                for a in tach:
                    a = Tache.objects.get(id=a.id)
                    t_plannify2.append(a.plannification())
                j_t = 0
                for p in t_plannify:
                    progression = 0
                    nb_jT = 0
                    nb_ops = 0
                    if p != None:
                        for o in ops:
                            try:
                                v = get_period_values(periode, o.m_tache_plannification + "_")
                                if len(v) > 0:
                                    if int(v[0]) == int(p):
                                        progression += o.progression()
                                    nb_ops += 1
                            except:
                                pass
                        if nb_ops != 0:
                            mrd_t[i_t][j_t] = round(progression / nb_ops, 2)
                        j_t += 1
                i_t += 1
            prs = list()
            j = 0
            for t in mrd_t:
                tmp = ""
                for s in t:
                    tmp += str(s) + "#"
                prs.append(tmp)
        else:
            prs = list()
            tops = institution.top_entity().lines()
            for t in tops:
                result = list()
                operations = t.operations()
                nb_x = len(institution.default_period.decoup_slip()) * len(
                    institution.default_subperiod.decoup_desc_slip())
                if institution.default_period.m_logic_type == 3:
                    chronogrs = ["0_9_9_9_9_", "9_0_9_9_9_", "9_9_0_9_9_", "9_9_9_0_9_", "9_9_9_9_0_"]
                    year = request.GET.get("year")
                    TP1 = subperiods_value(institution.default_period, int(year))
                    TP2 = list()
                    dic_ops = dict()
                    for t in TP1:
                        a = transform_to_plannify(t)
                        TP2.append(a)
                        for c in chronogrs:
                            dic_ops[a + "-" + c] = {
                                "progress": 0,
                                "nb_ops": 0
                            }
                    # operations = operations.filter(m_tache_plannification__in=TP2)

                    for o in operations:
                        dic_ops[o.m_tache_plannification + "-" + o.periodes().m_desc_realisation][
                            "progress"] += o.progression()
                        dic_ops[o.m_tache_plannification + "-" + o.periodes().m_desc_realisation]["nb_ops"] += 1
                    for a in TP2:
                        for c in chronogrs:
                            if dic_ops[a + "-" + c]["nb_ops"] > 0:
                                tmp = str(dic_ops[a + "-" + c]["progress"] / dic_ops[a + "-" + c]["nb_ops"])
                            else:
                                tmp = "0"
                            result.append(tmp)
                    prs.append("#".join(result))
    # progression /= len(taches)
    data = {
        'plannify': plannify,
        'result': result,
        'progression': round(progression, 2)
    }
    if plannify == "#":
        data['progressions'] = prs
    return JsonResponse(data)


def ajax_calcul_date(request):
    plannify = request.GET.get('plannify')
    periode = Periode.objects.get(id=int(request.GET.get("periode")))
    tmp_val = get_period_values(periode, plannify + "_")[0]

    ta1 = datetime.date(int(tmp_val[:4]), int(tmp_val[4:6]), int(tmp_val[6:8]))
    ta2 = datetime.date(int(tmp_val[8:12]), int(tmp_val[12:14]), int(tmp_val[14:16]))
    ta3 = ta2
    test = ta2.isoweekday()
    if test > 1:
        ta2 -= datetime.timedelta(test - 1)
        ta3 += datetime.timedelta(7 - test)
    test_dates = list()
    for i in range(5):
        test_dates.append("Du " + str(ta2) + " Au " + str(ta3))
        ta2 += datetime.timedelta(7)
        ta3 += datetime.timedelta(7)
    bumps1 = [int(tmp_val[:4]), int(tmp_val[4:6]) - 1, int(tmp_val[6:8])]
    bumps2 = [int(tmp_val[8:12]), int(tmp_val[12:14]) - 1, int(tmp_val[14:16])]
    data = {
        'tmp_val': tmp_val,
        'test_dates': test_dates,
        'ta1': str(ta2),
        'result': tmp_val
    }
    return JsonResponse(data)


def delete_mul(request):
    entities = request.POST["multi_values"]
    hierachy = int(request.POST['hierachy'])
    g_v = request.POST['g_v']
    try:
        g_v_2 = request.POST['g_v_2']
    except:
        g_v_2 = None

   
    if g_v != "o":
        delete_entities(entities)
        response = '/gestionnaire/' + str(hierachy)
        if g_v_2 is not None:
            response = '/gestionnaire/' + str(hierachy - 1)
            response += '/' + str(g_v_2) + '/'
    else:
        a = delete_operations(entities)
        response = '/taches/' + str(a.id) + '/'
    return redirect(response)


@login_required(login_url='/log_account')
def data_form(request, nature=-1, elt_id=0):
    template = "data_form.html"
    context = basis(request)
    nature = int(nature)
    context["nature"] = nature
    context["elt_id"] = elt_id
    periode_ok = PeriodeOk.objects.all().distinct('annee')
    context['periode_ok'] = periode_ok
    if nature != -1:
        template = "data_form_plus.html"
        dataform = DataSet.objects.filter(id=nature, m_institution=context["actual_institution"]).first()
        context["element"] = dataform
        if dataform != None:
            next_nature = nature + 1
            lines = dataform.dS_values()
        else:
            lines = list()
    else:
        next_nature = 1
        lines = DataSet.objects.filter(m_institution=context["actual_institution"])
        try:
            if context["permissions"] == 0 or context["no_simple_user"] == False:
                # role
                role = request.user.personnel.get_function(context["actual_institution"].id).m_role
                lines = lines.filter(m_roles=role)
        except:
            pass
    paginator_o = Paginator(lines, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # oeuvres_date
    context["g_v"] = "dSV"
    context["menu"] = "h"
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range

    return render(request, template, context)


def extra(request, name=""):
    context = basis(request)
    if request.user.is_authenticated:
        template = "extra.html"
        files = OperaFile.objects.filter(m_institution=context["actual_institution"]).select_related("m_institution")
        bool(files)
        try:
            personnel_opera = settings.PERSONNAL_OPERA
            context["personnel_opera"] = personnel_opera
            if personnel_opera:
                context['actual_institution_name'] = settings.PERSONNAL_INSTITUTION
        except:
            personnel_opera = None
    else:
        try:
            personnel_opera = settings.PERSONNAL_OPERA
            context["personnel_opera"] = personnel_opera
            if personnel_opera:
                context['actual_institution_name'] = settings.PERSONNAL_INSTITUTION
        except:
            personnel_opera = None
        template = "extra.html"
        files = OperaFile.objects.filter(is_public=1)
        bool(files)
    if name != None:
        tmp1 = files.filter(m_name__contains=name)
        tmp2 = list()  # files.filter(m_file__url__contains=name)
        files = list()
        for t in tmp1:
            files.append(t)
        for t in tmp2:
            files.append(t)
    paginator_o = Paginator(files, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # oeuvres_date
    context["g_v"] = "ex"
    context["menu"] = "x"
    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    return render(request, template, context)


def get_progressions(request):
    list_ids = request.GET.get('list_ids').split("#")[:-1]
    list_ids = [int(i) for i in list_ids]
    entities = Entity.objects.filter(id__in=list_ids)

    result = list()
    data_ids = list()
    type_Progression = request.GET.get("type_progression")
    if type_Progression == "P":
        for i in entities:
            result.append(i.progression())
            data_ids.append(str(i.id))
    elif type_Progression == "T":
        for i in entities:
            result.append(i.technical_progression())
            data_ids.append(str(i.id))
    elif type_Progression == "F":
        for i in entities:
            result.append(i.finan_progression())
            data_ids.append(str(i.id))
    data = {
        'result': result,
        'ids': data_ids
    }
    return JsonResponse(data, safe=False)


def get_indi_data(request):
    data_id = request.GET.get('indi_id')
    ind = Indicateur.objects.get(id=int(data_id))
    nums = list()
    ids = list()
    for i in ind.indi_numerateur():
        nums.append(str(i))
        ids.append(i.id)
    denums = list()
    for i in ind.indi_denum():
        denums.append(str(i))

    period = ind.m_periodicite
    sub_period = ind.m_sub_periodicite
    cibles = ind.m_cibles
    data = {
        'nom': str(ind),
        'nums': nums,
        'denums': denums,
        'ids': ids
    }
    return JsonResponse(data, safe=False)


@login_required(login_url='/log_account')
def personnels_raci(request, name=None):
    template = "persos_raci.html"
    context = basis(request)
    context['g_vs'] = 'p2'
    context['g_v'] = 'p2_RACI'

    context['searches'] = []
    context['searches'].append({'label': 'Fonction', 'values': Role.objects.filter(
        actual_institution=context['actual_institution']).select_related('actual_institution')})
    context['searches'].append({'label': 'Structure', 'values': Structure.objects.filter(
        institution=context['actual_institution']).select_related('institution')})

    ents = list()
    ieS = list(context['actual_institution'].get_entities())
    bool(ieS)
    # n = ieS.count()
    j = 0

    for i in ieS[:-2]:
        if True:
            tmp = {
                "hierachie": i.m_hierachie,
                "label": str(i),
                'entities': list()
            }
            if j == 0:
                tmp["entities"] = ieS[0].m_entity_type.lines()
            ents.append(tmp)
            j += 1
        else:
            pass
    context['ents'] = ents

    # context['matieres'] = ies[-2].lines()

    elements = list()
    tmps = Personnel.objects.filter()
    for t in tmps:
        if context['actual_institution'] in t.all_institutions():
            elements.append(t)

    akas = list()
    tmp_perso = Personnel.objects.filter()
    # pFs = Personnel_Function.objects.filter(m_institution=context["actual_institution"]).values("m_personnel")

    if True:
        for t in tmp_perso:
            if context['actual_institution'] in t.all_institutions():
                atmp = {
                    'id': t.id,
                    'prenom': t.prenom,
                    'nom': t.nom,
                    'photo': t.photo,
                    'get_function': t.get_function(context['actual_institution'].id),
                    'RACI_entities': t.RACI_entities()
                }
                akas.append(atmp)
            # lines2.add(t)
    else:
        context['lines'] = lis_peros

    if name != None:
        name = name.lower()
        tmps = akas
        akas = list()
        context['lines'] = list()
        for tt in tmps:
            ta = (tt["prenom"].lower() + tt["nom"].lower()).split(" ")
            for t in ta:
                if name in str(t):
                    akas.append(tt)
                    break

    paginator_o = Paginator(akas, 10)
    page_number_o = request.GET.get('page')
    elements_page = paginator_o.get_page(page_number_o)
    # oeuvres_date

    context['pages_o'] = elements_page
    context['num_pages'] = paginator_o.num_pages
    context['page_range'] = paginator_o.page_range
    return render(request, template, context)


def data_sets(request, indi_id=0):
    context = basis(request)
    # data_set = DataSet.objects.get(id=indi_id)
    # context['data_set']=data_set
    actual_institution = context.get('actual_institution')
    periode = Periode.objects.all()
    context['periode'] = periode
    indicateurs = Indicateur.objects.filter(m_institution=context["actual_institution"])
    template = "data_sets.html"
    context["dataelts"] = DataElement.objects.filter(m_institution=context["actual_institution"])
    context["indicateurs"] = indicateurs
    context['structures'] = Structure.objects.filter(institution = actual_institution)
    context["menu"] = "h"
    # if indi_id != 0:
    # 	dataset = DataSet.objects.get(id=int(indi_id))
    # 	context["dataset"] = dataset
    """
	context["indicateur"] = indicateur
	context["element"]= indicateur.m_enti
	context["indi_id"] = indi_id
	"""
    return render(request, template, context)


def data_sets_design(request, dS_id):
    data_set = DataSet.objects.get(id=dS_id)
    template = "data_sets_design.html"
    context = basis(request)
    context["dataset"] = data_set
    context["design"] = 1
    return render(request, template, context)


def ajax_hiera_struc(request):
    institution = request.GET.get("institution")
    logic_strc = request.GET.get("logic_strc")
    m_institution = Institution.objects.get(id=int(institution))
    elt_logic = ""
    for e in logic_strc.split("|")[:-1]:
        a = e.split("#")
        if len(a) > 1:
            elt_logic += a[1] + "|"
        else:
            elt_logic += a[0] + "|"
    structures = Structure.objects.filter(institution=m_institution, values_hierachy__contains=elt_logic)
    data = {
        'ids': list(),
        'names': list()
    }
    data["nb_s"] = elt_logic
    for s in structures:
        data["ids"].append(s.id)
        data["names"].append(str(s))
    return JsonResponse(data, safe=False)


def ajax_RACI_user(request):
    type_RACI = request.GET.get("type_RACI")
    perso = request.GET.get("perso")
    institution = request.GET.get("institution")
    entity_filter = request.GET.get("entity_filter")

    data = dict()
    if type_RACI == "1":
        personnel = Personnel.objects.get(id=int(perso))
        rEL = list()
        data["elts"] = list()
        data["elts_id"] = list()
        data["elts_hierachy"] = list()

        if entity_filter not in ["0", None]:
            entity_filter = int(entity_filter)
            pR = PersonnelRACI.objects.get(id=entity_filter)
            data["elt_actu_id"] = str(pR.m_entity)
            data["elt_actu"] = pR.m_entity.id
        else:
            data["elt_actu_id"] = "#"
            data["elt_actu"] = "#"

        for p in personnel.get_function(institution).m_role.entity_levels():
            rEL.append(str(p))
            data["elts_hierachy"].append(p.m_hierachie)
            tmp_elt = list()
            tmp_id = list()
            for p2 in p.m_entity_type.lines():
                tmp_elt.append(str(p2))
                tmp_id.append(int(p2.id))
            data["elts"].append(tmp_elt)
            data["elts_id"].append(tmp_id)
        data["roles"] = rEL
    # data["test_rEL"] = rEL
    return JsonResponse(data, safe=False)


def ajax_RACI_user_manage(request):
    menu = request.GET.get("menu")
    # entity = Entity.objects.get(id=int(request.GET.get("entity")))
    if menu == "o":
        tache = Tache.objects.get(id=int(request.GET.get("entity")))
        perRACI = tache.personnelRACI()
        data = {
            "responsable": perRACI["responsable"],
            "accounted": perRACI["accounted"],
            "consulted": perRACI["consulted"],
            "informed": perRACI["informed"],
            "test": ""
        }
        allis = ["responsable", "accounted", "consulted", "informed"]
        for s in tache.sup_hierachie():
            all_none = False
            perRACI = s.personnelRACI()
            for al in allis:
                data["test"] += str(perRACI[al]) + "#"
                if data[al] == [None]:
                    all_none = True
                    if perRACI[al] != [None]:
                        data[al] = perRACI[al][1].id
                if all_none == False:
                    break
    return JsonResponse(data, safe=False)


def assign_RACI(request):
    personnel = Personnel.objects.get(id=int(request.POST["perso_assign"]))
    values_assign = request.POST["values_assign"].split("$")
    try:
        operations_check = request.POST["operations_recursive"]
    except:
        operations_check = None
    for v in values_assign[:-1]:
        # entity = Entity.objects.get(id=int(v.split("#")[0]))
        entity = int(v.split("#")[0].replace("'", ""))
        entity = Entity.objects.get(id=entity)
        raci_role = v.split("#")[1]
        if "1" in raci_role:
            if operations_check != None:
                operations = entity.operations()
                rs = raci_role.split("|")
                for o in operations:
                    if rs[0] == "1":
                        o.personnel = personnel
                    if rs[1] == "1":
                        o.accountable = personnel
                    if rs[2] == "1":
                        o.consulted = personnel
                    if rs[3] == "1":
                        o.informed = personnel
                    o.save()
            pR = PersonnelRACI(m_personnel=personnel, m_entity=entity, m_roles=raci_role)

            pR.save()
    return redirect("/personnels_raci/")


def print_pdf(request):
    name_pdf = request.GET.get("name_pdf")
    html = request.GET.get("html")
    html = html.replace("<table", "<table border='1' width='100%' cellpadding='5px'")
    html = html.replace("<td", "<td width='100' ")
    html = html.replace("<th", "<th width='100' ")

    data = dict()
    from fpdf import FPDF, HTMLMixin   # corrigé : import manquant (local, pour ne pas bloquer le module si fpdf manque)

    class MyFPDF(FPDF, HTMLMixin):
        pass

    pdf = MyFPDF()
    pdf.add_page()
    pdf.write_html(html)
    pdf.output('html3.pdf', 'F')
    return JsonResponse(data, safe=False)


@login_required(login_url='/log_account')
def List(request):
    template = "tache_non.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    personnel=Personnel.objects.filter(actual_institution_id=actual_institution)
    context['personnel']=personnel
    operation = Operation.objects.filter(m_institution_id = actual_institution, etat = "0")
    count = Operation.objects.count()
    operation_historic = HistoricRACI.objects.all()
    context['operation_historic'] = operation_historic
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        personnel=request.user.personnel,
        etat = 0,
        m_institution = context['actual_institution'],
    ).count()
    context['operations_delay'] = operations_delay
    context["operation"] = operation
    context["count"] = count
    return render(request, template, context)


def taches_effectuee(request):
    template = "tache_effectuee.html"
    operation_historic = HistoricRACI.objects.all()
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    operation = Operation.objects.filter(m_institution_id=actual_institution)
    operation = restreindre_a_la_vue(request, actual_institution, operation)   # ← ajout : période / date de la vue

    #operation_historic = IndicateurValeur.objects.order_by('date_enregistrement').filter(type_donnee="PREVISION")

    context['operation_historic'] = operation_historic
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        personnel=request.user.personnel,
        etat = 0,
        m_institution = context['actual_institution'],
    ).count()
    context['operations_delay'] = operations_delay


    

    context['operation'] = operation  # Utilisation des résultats paginés
    context['operation_historic'] = operation_historic
    personnel=Personnel.objects.filter(actual_institution_id = actual_institution)
    context['personnel']=personnel

    return render(request, template, context)


def Avis(request, id):
    #  template="avis_raci.html"
    operation_historic = HistoricRACI.objects.all()
    operation = Operation.objects.get(id=id)
    context = basis(request)
    context['operation_historic'] = operation_historic
    operation_rapport = operation.get_operation_details_invalid().last()
    context["operation_rapport"] = operation_rapport
    try:
        operation = Operation.objects.get(id=id)
        context['operation'] = operation
    except Operation.DoesNotExist:
        context['error_message'] = "operation n'existe pas."
    return render(request, "avis_raci.html", context)


def recuperer_personnel(request):
    result = Personnel.objects.filter(id=request.POST.get('mail')).values('nom', 'prenom', 'tel').first()
    if result is not None:
        return JsonResponse(result)
    else:
        return JsonResponse({'error': 'Aucun enregistrement trouve'})


def design_form(request):
    context = basis(request)
    if request.method == "POST":
        form_name = request.POST['form_name']
        elements = request.POST.getlist('element')
        indicateurs = request.POST.getlist('indicateur')
        periode = request.POST.get('periode')
        sub_periode = request.POST.get('sub_periode')

        actual_institution = context.get('actual_institution').id
        if not actual_institution:
            return redirect('/no_institution/')
        role = request.POST.getlist('role')
        structure = request.POST.getlist('structure')
        # double = request.POST.get('double','')
        # print("role:",role)
        # print("structure:",structure)
        # print("indicateur:",indicateurs)
        dS = DataSet.objects.create(m_name=form_name, periodicite_id=periode, m_sub_periode=sub_periode,
                                    m_institution_id=actual_institution)

        dS.save()
        dS.m_indicateurs.set(indicateurs)
        dS.m_dataelements.set(elements)
        dS.m_roles.set(role)
        dS.m_indicateurs.set(indicateurs)
        dS.m_structures.set(structure)
        responsemndjn = "/data_sets/design/" + str(dS.id) + "/"
        return redirect(responsemndjn)


def modif_form(request, id):
    context = basis(request)
    if request.method == "POST":
        form_name = request.POST['form_name']
        elements = request.POST.getlist('element')
        indicateurs = request.POST.getlist('indicateur')

        #periode = request.POST['periode']
        #sub_periode = request.POST['sub_periode']
        actual_institution = context['actual_institution'].id
        role = request.POST.getlist('role')
        structure = request.POST.getlist('structure')


        dS = DataSet.objects.get(pk=id)
        dS.m_name = form_name
        #dS.m_periode = periode
        #dS.m_sub_periode = sub_periode
        dS.m_institution_id = actual_institution

        dS.m_indicateurs.set(indicateurs)
        dS.m_dataelements.set(elements)
        dS.m_roles.set(role)
        dS.m_structures.set(structure)

        dS.save()

        response_url = "/data_sets/design/" + str(dS.id) + "/"
        return redirect(response_url)


def edit_dataset(request, id):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    data_set = DataSet.objects.get(id=id)
    context['data_set'] = data_set

    # Récupérer toutes les structures de l'institution actuelle
    all_structures = Structure.objects.filter(institution_id=context["actual_institution"])
    context['all_structures'] = all_structures

    # Récupérer les structures liées au DataSet
    linked_structures = data_set.m_structures.all()
    context['linked_structures'] = linked_structures

    # Récupérer les structures non liées
    unlinked_structures = all_structures.exclude(id__in=linked_structures.values_list('id', flat=True))
    context['unlinked_structures'] = unlinked_structures

    element_donnee = data_set.m_dataelements.all()
    context['element_donnee'] = element_donnee

    # Récupérer les indicateurs de l'institution actuelle
    indicateurs = Indicateur.objects.filter(m_institution=context["actual_institution"])
    context['indicateurs'] = indicateurs

    # Récupérer les éléments de données
    dataelts = DataElement.objects.filter(m_institution=context["actual_institution"])
    context['dataelts']=dataelts
     # Récupérer les éléments de donneequi n'appartiennent pas aux datasets
    unlinked_element = dataelts.exclude(id__in=element_donnee.values_list('id',flat=True))
    context['unlinked_element']=unlinked_element
    valeur_indicateur = data_set.m_indicateurs.all()
    context['valeur_indicateur'] = valeur_indicateur
    unlinked_indicateur = indicateurs.exclude(id__in=valeur_indicateur.values_list('id', flat=True))
    context['unlinked_indicateur'] = unlinked_indicateur
    context["menu"] = "h"

    if id != 0:
        dataset = DataSet.objects.get(id=int(id))
        context["dataset"] = dataset

    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   
    template = "data_sets_edit.html"
    return render(request, template, context)


def count_tache_consulted(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    perso = request.user.personnel.id
    count_tache_consulted = Operation.objects.filter(perso=personnel_id, etat="0").count()
    return JsonResponse({'count_tache_consulted': count_tache_consulted})


def count_consult(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    personnel=request.user.personnel
    count_consult = Operation.objects.filter(request.user.personnel == personnel.consulted, etat="0").count()

    return JsonResponse({'count_consult': count_consult})


def count_effectuee(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    perso = request.user.personnel.id
    operation = Operation.objects.all()
    count_effect = Operation.objects.filter(m_institution_id=actual_institution).count()
    return JsonResponse({'count_effect': count_effect})


def regroup_consulted(request):
    context = basis(request)  # Assuming this provides institution data
    actual_institution = context.get('actual_institution', None)  # Handle potential absence

    if not actual_institution:
        # Handle case where no institution is found (e.g., return empty data or an error message)
        return JsonResponse({'message': 'No institution found in context'})

    perso = request.user.personnel.id  # Assuming 'personnel' relates to user's personnel ID

    # Combine filters using Q objects for clarity and efficiency
    operations_to_consult = PersonnelConsulted.objects.filter(
        Q(etat=0) | Q(etat=1),  # Operations in states 0 or 1
        consulted=perso
    )

    # Count the filtered operations
    operation_count = operations_to_consult.count()

    return JsonResponse({'regroup_consulted': operation_count})


def tach_valid(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
                                     
    operation_historic=HistoricRACI.objects.all()
    context['operation_historic'] = operation_historic
    operation_details_file=OperationFile.objects.all()
    context['operation_details_file'] = operation_details_file
    operation_detail = Operation.objects.filter(m_institution_id = actual_institution, etat = "2",is_deleted=False)
    operation_detail = restreindre_a_la_vue(request, actual_institution, operation_detail, statut='2',   # ← ajout : validées à la date de la vue
                                            base=Operation.objects.filter(m_institution_id=actual_institution, is_deleted=False))
    context['operation_detail'] = operation_detail
    operation=Operation.objects.all()
    context['operation']=operation
    operation_rapport=OperationRapport.objects.all()
    context['operation_rapport']=operation_rapport
    personnel=Personnel.objects.filter(actual_institution_id = actual_institution)
    context['personnel']=personnel
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        personnel=request.user.personnel,
        etat = 0,
        m_institution = context['actual_institution'],
    ).count()
    context['operations_delay'] = operations_delay
    template = "tache_valide.html"
    return render(request,template,context)


def archive(request,id):
    operation_detail = Operation.objects.get(id=id)
    operation_detail.is_deleted = True
    operation_detail.save()
    return redirect('../tache_valide')


def restore(request,id):
    operation_detail = Operation.objects.get(id=id)
    operation_detail.is_deleted = False
    operation_detail.save()
    return redirect('../tache_archive')


def archive_list(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    operation_detail = Operation.objects.filter(m_institution_id = actual_institution, etat = "2",is_deleted=True)
    operation_detail = restreindre_a_la_vue(request, actual_institution, operation_detail, statut='2',
                                            base=Operation.objects.filter(m_institution_id=actual_institution, is_deleted=True))
    context['operation_detail']=operation_detail
    operation_historic=HistoricRACI.objects.all()
    context['operation_historic'] = operation_historic
    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   

    template="tache_archive.html"
    return render(request,template,context)


def error_page(request):
    context=basis(request)
    template="error_page.html"
    return render(request,template,context)


def count_restored(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    perso = request.user.personnel.id
    operation = Operation.objects.all()
    count_restore = Operation.objects.filter(m_institution_id=actual_institution, etat="2", is_deleted=True).count()
    return JsonResponse({'count_restore': count_restore})


def send_email(subject, message_plain, message_html, recipient_list):
    mail = EmailMultiAlternatives(subject, message_plain, settings.EMAIL_HOST_USER, recipient_list)
    mail.attach_alternative(message_html, 'text/html')
    mail.send()


logger = logging.getLogger(__name__)


def save_comment(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    if request.method != "POST":
        return redirect('/')

    try:
        # 1. Récupération et validation
        operation_id = request.POST.get('operation_id')
        commentaire = request.POST.get('commentaire')
        destinataire_email = request.POST.get('email')
        role = request.POST.get('role')

        if not commentaire or not operation_id or not destinataire_email:
            dj_messages.error(request, "Tous les champs obligatoires ne sont pas remplis.")
            return redirect(request.META.get('HTTP_REFERER', '/'))

        operation = Operation.objects.get(id=int(operation_id))
        
        # 2. Gestion des fichiers multiples
        # Note: Dans ton HTML c'est name="file[]"
        files = request.FILES.getlist('file[]') 

        # 3. Enregistrement dans l'historique
        # On enregistre le premier fichier ou on adapte selon ton modèle
        historic = HistoricRACI.objects.create(
            mail=destinataire_email,
            m_date_realisation=datetime.datetime.now(),
            m_commentaire=commentaire,
            m_operation_id=operation_id,
            m_role=role,
            file=files[0] if files else None, # Enregistre le 1er fichier dans le champ file
            institution=actual_institution
        )

        # 4. Préparation et Envoi de l'e-mail
        subject = f"Suivi d'opération : {operation.nom}"
        body = f"""
        Bonjour,

        Un nouveau commentaire a été ajouté pour l'opération : {operation.nom}
        
        Rôle : {role}
        Commentaire : {commentaire}
        
        Cordialement,
        L'équipe {actual_institution}
        """
        
        email = EmailMessage(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [destinataire_email],
        )

        # Attacher tous les fichiers au mail
        for f in files:
            email.attach(f.name, f.read(), f.content_type)

        email.send(fail_silently=False)

        dj_messages.success(request, "Commentaire enregistré et e-mail envoyé avec succès.")
        return redirect(request.META.get('HTTP_REFERER', '/'))

    except Exception as e:
        dj_messages.error(request, f"Erreur : {str(e)}")
        return redirect(request.META.get('HTTP_REFERER', '/'))


def _nb(x):
    """None, Decimal, int, float, texte → float (0 si vide ou invalide)."""
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def file(request,id):
    upload_file=HistoricRACI.objects.get(id=id)
    response =HttpResponse(upload_file.file,content_type="application/force-download")
    response['Content-Disposition'] = f'attachment; filename="{upload_file.file.name}"'

    return response


def Avis_Informed(request):
    if request.method == "POST":
        operation_id = request.POST['operation']
        nb_stars = request.POST.get("nb_stars")
        observations = request.POST["observations"]
        email1= request.POST['email1']
        email2 = request.POST['email2']
        email3 = request.POST['email3']
        email4 = request.POST['email4']


        if not operation_id.isdigit():
            return HttpResponse("Identifiant d'operation invalide.")

        operation = Operation.objects.get(id=operation_id)

        oCo = OperationConsulted.objects.create(email2=email2, email3=email3, email4=email4, email1=email1, m_operation_id=operation_id, m_observations=observations)

        subject = f"Accusee De Reception pour l'operation '{operation.nom}'"
        message_html = render_to_string('email/Avis.html', {'observations': oCo.m_observations,'nb_stars':nb_stars,'email1':email1})
        message_plain = strip_tags(message_html)
        email_from = settings.EMAIL_HOST_USER
        recipient_list = [oCo.email1, oCo.email2, oCo.email3]  # Liste des destinataires

        send_mail(
            subject,
            message_plain,
            email_from,
            recipient_list,
            html_message=message_html
        )

        return redirect('/operations')


def edit_personnel(request,id):
    context=basis(request)
    fields_personnel = ['', 'Nom', 'Prenom', 'Adresse Mail', 'Structure', 'Fonction', 'sexe']
    fields_roles = ['Role', 'Description', 'Entite']
    personnel=Personnel.objects.get(id=id)
    context['personnel']=personnel
    actual_institution = context['actual_institution']
    roles = Role.objects.filter(actual_institution=context['actual_institution'], is_simple_user=1).select_related(
        'actual_institution')

    if search != None:
        roles = roles.filter(nom__contains=search)
    context['entity'] = 'Utilisateur Simple'
    context['fields1'] = fields_personnel
    context['personnel'] = personnel
    context['fields'] = fields_roles
    context['lines'] = roles
    context['g_v'] = 'r'
    context['g_vs'] = 'u2'
    context['searches'] = []
    context['searches'].append({'label': 'Fonction', 'values': Role.objects.filter(
        actual_institution=context['actual_institution']).select_related('actual_institution')})
    context['searches'].append({'label': 'Structure', 'values': Structure.objects.filter(
        institution=context['actual_institution']).select_related('institution')})

    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   

    template="personnel_edit.html"
    return render(request,template,context)


def edit_form(request, id):
    context = basis(request)

    if not context.get('actual_institution'):
        dj_messages.error(request, "Aucune institution active")
        return redirect('/no_institution/')

    personnel = Personnel.objects.filter(pk=id).first()

    if not personnel:
        dj_messages.error(request, "Personnel introuvable")
        return redirect('/personnels/')

    if request.method == "POST":
        personnel.nom = request.POST.get('nom', '')
        personnel.prenom = request.POST.get('prenom', '')
        personnel.tel = request.POST.get('tel', '')
        personnel.mail = request.POST.get('mail', '')
        personnel.fonction = request.POST.get('poste', '')

        # Gestion image propre
        if request.FILES.get('file'):
            file = request.FILES['file']

            if personnel.photo and os.path.isfile(personnel.photo.path):
                os.remove(personnel.photo.path)

            personnel.photo = file

        personnel.save()

      

        dj_messages.success(request, "Profil Mise A JOUR")
        return redirect('/personnels/')


def NewPassword(request):
    template = 'verify/verify.html'
    return render(request, template)

def verify(request,email):
    context=basis(request)
    template="verify.html"
    return render(request,template,context,)


def verify_code(request):
    context = basis(request)
    template= "new_password.html"
    if request.method == "POST":
        code = request.POST['code']
        try:
            user = User.objects.get(first_name=code)
            return redirect('/new_password')
        except User.DoesNotExist:
            return redirect('/')


def new_password(request):
    context = basis(request)
    template = "new_password.html"
    return render(request,template,context)


def import_from_excel(request):
    if request.method == 'POST':
        excel_file = request.FILES['excel_file']
        wb = load_workbook(excel_file)
        ws = wb.active
        context=basis(request)
        actual_institution = context['actual_institution'].id
        for row in ws.iter_rows(min_row=2, values_only=True):
            nom, prenom, email,tel = row
            Personnel.objects.create(nom=nom, prenom=prenom, mail=email,tel=tel,actual_institution_id=actual_institution)

        return redirect('/personnels/')


def tache_attente(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')

    operation_historic = HistoricRACI.objects.all()
    operation = Operation.objects.filter(m_institution_id=actual_institution, etat="1")
    operation = restreindre_a_la_vue(request, actual_institution, operation, statut='1',      # ← ajout : soumises à la date de la vue
                                     base=Operation.objects.filter(m_institution_id=actual_institution))
    personnel=Personnel.objects.filter(actual_institution_id=actual_institution)
    template = "tache_attente.html"

    context['operation_historic'] = operation_historic  # Ajout des données de historic_raci au contexte
    context['operation'] = operation
    personnel=Personnel.objects.filter(actual_institution=actual_institution.id)
    context['personnel']=personnel
    return render(request, template, context)


def historique(request):
    template="history.html"
    context=basis(request)
    actual_institution = context['actual_institution']
    operation_file=OperationFile.objects.all()
    context['operation_file']=operation_file
    operation_rapport=OperationRapport.objects.all()
    context['operation_rapport']=operation_rapport
    operation_historic=HistoricRACI.objects.all()
    context['operation_historic']=operation_historic
    operation=Operation.objects.filter(etat="2",m_institution_id=actual_institution)
    personnel=Personnel.objects.filter(actual_institution_id = actual_institution)
    context['personnel']=personnel
    context['operation']=operation
    return render(request,template,context)


def message(request):
    # Remplacez 'votre_adresse_email@gmail.com' par votre adresse e-mail Gmail
    username = 'dairounjankouo2019@gmail.com'

    # Remplacez 'votre_mot_de_passe' par votre mot de passe Gmail
    password = 'jpkoslmepqidixqr'

    mail = imaplib.IMAP4_SSL('imap.gmail.com')
    mail.login(username, password)
    mail.select('inbox')

    typ, data = mail.search(None, '(FROM "operaplusbeinfos@gmail.com")')
    emails = []
    for num in data[0].split()[-5:]:  # Limiter à récupérer seulement les 5 derniers messages
        typ, data = mail.fetch(num, '(RFC822)')
        raw_email = data[0][1]
        msg = email.message_from_bytes(raw_email)

        # Récupération des informations de l'e-mail
        sujet = msg['Subject']
        expéditeur = msg['From']
        date = msg['Date']

        # Ajouter les informations de l'e-mail à la liste d'e-mails
        emails.append({
            'sujet': sujet,
            'expéditeur': expéditeur,
            'date': date
        })

    mail.close()
    mail.logout()

    context=basis(request)

    template = "messages.html"
    return render(request, template, context)


def View_file(request, id):
    try:
        upload_file = OperationRapport.objects.get(id=id)

        if not upload_file.piece_jointe:
            dj_messages.error(request, "Aucun fichier associé à cet objet.")
            return redirect('/historique/')

        # Lire le contenu du fichier
        file_content = upload_file.piece_jointe.read()

        # Déterminer le type de contenu en fonction de l'extension du fichier
        content_type, _ = mimetypes.guess_type(upload_file.piece_jointe.name)

        # Si le type de contenu n'est pas déterminé, définir un type de contenu par défaut
        if not content_type:
            content_type = 'application/octet-stream'

        # Créer une réponse pour afficher le contenu du fichier
        response = HttpResponse(file_content, content_type=content_type)

        return response
    except OperationRapport.DoesNotExist:
        dj_messages.error(request, "Le fichier demandé n'a pas été trouvé.")
        return redirect('/historique/')


def rejet_rapport(request, id):
    if request.method == 'POST':
        try:
            new_etat = 0
            operation = get_object_or_404(Operation, id=id)
            if not peut_agir_sur_operation(request, operation):      # ← ajout : jamais l'opération d'une autre institution
                dj_messages.error(request, "Cette opération n'appartient à aucune de vos institutions.")
                return redirect('/')
            operation.etat = new_etat
            operation.save()

            operation_details = OperationDetails.objects.filter(m_operation_id=operation)
            for detail in operation_details:
                detail.etat = new_etat
                detail.save()

            operation_rapport = OperationRapport.objects.filter(operation_id=operation)
            operation_rapport.delete()

            # ← historique daté du renvoi + jalons remis dans leur état d'avant la soumission
            apres_rejet_operation(operation, getattr(request.user, 'personnel', None), request.POST.get('commentaire') or '', action='renvoi', role='C')

        except ObjectDoesNotExist as e:
            # Gérer l'exception ObjectDoesNotExist
            dj_messages.error(request,'Erreur Survenue Dans le systeme')

        except Exception as e:
            # Gérer d'autres exceptions non prévues
            dj_messages.error(request,'Erreur Survenue Dans le systeme')

        return redirect('/')


def View_file_operation(request, id):
    try:
        upload_file = OperationFile.objects.get(id=id)

        if not upload_file.m_file:
            dj_messages.error(request, "Aucun fichier associé à cet objet.")
            return redirect('/historique/')

        # Lire le contenu du fichier
        file_content = upload_file.m_file.read()

        # Déterminer le type de contenu en fonction de l'extension du fichier
        content_type, _ = mimetypes.guess_type(upload_file.m_file.name)

        # Si le type de contenu n'est pas déterminé, définir un type de contenu par défaut
        if not content_type:
            content_type = 'application/octet-stream'

        # Créer une réponse pour afficher le contenu du fichier
        response = HttpResponse(file_content, content_type=content_type)

        return response
    except OperationRapport.DoesNotExist:
        dj_messages.error(request, "Le fichier demandé n'a pas été trouvé.")
        return redirect('/historique/')


def download_files(request,id):
    try:
        upload_file = HistoricRACI.objects.get(id=id)

        if not upload_file.file:
            dj_messages.error(request, "Aucun fichier associé à cet objet.")
            return redirect('/tache_effectuee/')

        # Lire le contenu du fichier
        file_content = upload_file.file.read()

        # Déterminer le type de contenu en fonction de l'extension du fichier
        content_type, _ = mimetypes.guess_type(upload_file.file.name)

        # Si le type de contenu n'est pas déterminé, définir un type de contenu par défaut
        if not content_type:
            content_type = 'application/octet-stream'

        # Créer une réponse pour afficher le contenu du fichier
        response = HttpResponse(file_content, content_type=content_type)

        return response
    except OperationRapport.DoesNotExist:
        dj_messages.error(request, "Le fichier demandé n'a pas été trouvé.")
        return redirect('/tache_effectuee/')


def load_file(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    if request.method == 'POST':
        try:
            excel_file = request.FILES['file']
            ins = request.POST['institution']
            wb = load_workbook(excel_file)
            ws = wb.active

            errors = []
            for row in ws.iter_rows(min_row=2, values_only=True):
                try:
                    nom, designation = row  # Unpack fields
                    Structure.objects.create(nom=nom, designation=designation, institution_id=ins)
                except ValueError as e:
                    errors.append(f"Row {row[0]}: {e}")  # Append error message

            if errors:
                dj_messages.error(request, "Errors found in Excel file:")
                for error in errors:
                    dj_messages.error(request, error)
                return redirect('/structures/')  # Redirect with error messages

            dj_messages.success(request, "Toute Les Structures ont ete chargés avec succes!")
            return redirect('/structures/')

        except Exception as e:  # Catch general errors
            dj_messages.error(request, f"Erreur Veuillez Uploader un fichier compatible: {e}")
            return redirect('/structures/')

    return redirect('/structures/')


def load_entity(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    if request.method == 'POST':
        try:
            excel = request.FILES['file']
            entity = request.POST['entity']
            wb = load_workbook(excel)
            ws = wb.active

            errors = []
            for row in ws.iter_rows(min_row=2, values_only=True):
                try:
                    nom = row # Unpack fields
                    Entity.objects.create(m_value_fields=nom, m_type_entity_id=entity)
                except ValueError as e:
                    errors.append(f"Row {row[0]}: {e}")  # Append error message

            if errors:
                dj_messages.error(request, "Errors found in Excel file:")
                for error in errors:
                    dj_messages.error(request, error)
                return redirect('/gestionnaire/0/')  # Redirect with error messages

            dj_messages.success(request, "Toute Les Entite ont ete chargés avec succes!")
            return redirect('/gestionnaire/0/')

        except Exception as e:  # Catch general errors
            dj_messages.error(request, f"Erreur Veuillez Uploader un fichier compatible: {e}")
            return redirect('/gestionnaire/0/')

    return redirect('gestionnaire/0/')


def licences(request):
    abonnement = Abonnement.objects.all()
    template="licence.html"
    context= {
    'abonnement_actif': Abonnement.objects.filter(est_actif=True).count(),
    'abonnement_inactif': Abonnement.objects.filter(est_actif=False).count(),
    'abonnement':abonnement
    }
    return render(request,template,context)


def add_license(request):
    if request.method == "POST":
        date_expiration = request.POST['date_expiration']
        date_debut = request.POST['date_debut']
        id_user = request.POST['id_utilisateur']
        nbre_institution = request.POST['nbre_institution']

        # Générer un code de licence aléatoire de 9 chiffres
        code = ''.join(random.choices(string.digits, k=9))

        # Enregistrer le code de licence en base de données
        owner = Owner.objects.create(m_code=code, m_type=nbre_institution, m_user_id=id_user)
        owner.save()

        dj_messages.success(request, 'La licence a été générée avec succès')
        return redirect('/licences/')


def add_users(request):
    if request.method == "POST":
        email = request.POST['email']
        nom = request.POST['nom']
        prenom = request.POST['prenom']
        password = request.POST['password']

        try:
            hasher = PBKDF2PasswordHasher()
            hashed_password = hasher.hash_password(password)

            user = User.objects.create(password=hashed_password, first_name=nom, last_name=prenom, email=email)
            user.save()
            dj_messages.info(request, "Utilisateur créé avec succès")
            return redirect('/')
        except ValidationError as e:
            dj_messages.error(request, e.messages)
            return render(request, 'error_page.html', {'errors': e.messages})
        except IntegrityError as e:
            if "unique_email" in e.args[0]:
                dj_messages.error(request, "L'email est déjà utilisé.")
            else:
                dj_messages.error(request, "Une erreur est survenue lors de la création de l'utilisateur.")
            return render(request, 'error_page.html')
        except Exception as e:
            dj_messages.error(request, "Une erreur est survenue lors de la création de l'utilisateur.")
            return render(request, 'error_page.html')

    return render(request, '/')


def archive_doc(request):
    template='archive.html'
    context=basis(request)
    actual_institution=context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    categorie=Categorie.objects.filter(institution_id=actual_institution)
    context['categorie']=categorie
    archive=Archive.objects.filter(
        institution_id=actual_institution)
    context['archive']=archive
    personnel=Personnel.objects.filter(actual_institution_id = actual_institution)
    sous_categorie= Sous_categorie.objects.filter(institution_id=actual_institution)
    context['sous_categorie']=sous_categorie
    context['personnel'] = personnel

    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   

    return render(request,template,context)


def add_categorie(request):

    if request.method =="POST":
        nom = request.POST['nom']
        context=basis(request)
        actual_institution=context['actual_institution']

        add_categorie=Categorie.objects.create(nom=nom,institution_id=actual_institution.id)
        add_categorie.save()
        return redirect('/archive_doc/')


def add_archive(request):
    context = basis(request)  # Assurez-vous que la fonction basis est correctement définie
    if request.method == "POST":
        titre = request.POST.get('titre')
        auteur = request.POST.get('auteur')
        categorie_id = request.POST.get('categorie_id')
        format_document = request.POST.get('format')
        upload_file = request.FILES.get('upload_file')  # Utilisez request.FILES.get pour les fichiers
        description = request.POST.get('description')
        sous_categorie_id = request.POST.get('sous_categorie')
        provenance = request.POST.get('provenance')
        source_financement = request.POST.get('source_financement')
        is_public = request.POST.get('is_public')

        # categorie = Categorie.objects.get(pk=categorie_id)
        # sous_categorie= Sous_categorie.objects.get(pk=sous_categorie_id)
        categorie = Categorie.objects.get(pk=categorie_id)


        categorie_nom = categorie.nom


        if not categorie_id:
            dj_messages.error(request, 'Veuillez renseigner le champ "categorie"')
            return render(request, 'archive.html', context)

        taille = upload_file.size if upload_file else 0
        unite = 'Mo' if taille < 1048576 else 'Go'
        taille = taille / 1048576 if unite == 'Go' else taille / 1024

        actual_institution = context['actual_institution'].id  # Assurez-vous que context est défini
        date_enregistrement = datetime.date.today()
        index_value = f"{date_enregistrement}_{source_financement}_{provenance} {description}_{provenance}_{categorie_nom}_"
        save_archive = Archive.objects.create(
            titre=titre,
            auteur=auteur,
            categorie_id=categorie_id,
            format_fichier=format_document,
            description=description,
            institution_id=actual_institution,
            date_enregistrement=date_enregistrement,
            taille=taille,
            unite=unite,
            sous_categorie_id=sous_categorie_id,
            provenance= provenance,
            source_financement=source_financement,
            index = index_value,
            is_public= True


        )

        if upload_file:
            save_archive.file = upload_file

        save_archive.save()
        dj_messages.success(request, 'Document archivé avec succès')
        return redirect('/archive_doc/')  # Utilisez return pour renvoyer la réponse

    return render(request, 'archive.html', context)  # Assurez-vous de renvoyer le contexte approprié à votre template


def convert_word_to_pdf(file_path):
    """Convertit un fichier Word en PDF avec Zamzar et enregistre le PDF généré localement."""

    ZAMZAR_API_KEY = "408eb9b83748cda610d5430a42d6c2b5c6e9eba9"
    ZAMZAR_ENDPOINT = "https://api.zamzar.com/v1/jobs"

    headers = {
        "Authorization": "Bearer " + ZAMZAR_API_KEY,
    }
    files = {
        "source_file": open(file_path, "rb"),
    }
    data = {
        "target_format": "pdf",
    }

    response = requests.post(ZAMZAR_ENDPOINT, headers=headers, files=files, data=data)

    if response.status_code == 201:
        # Récupérer l'ID de la tâche à partir de la réponse
        job_id = response.json()["id"]

        # Attendre que la conversion soit terminée
        while True:
            job_response = requests.get(f"https://api.zamzar.com/v1/jobs/{job_id}", headers=headers)
            if job_response.json()["status"] == "successful":
                download_url = None
                for target_file in job_response.json()["target_files"]:
                    if target_file["format"] == "pdf":
                        download_url = target_file["download_url"]
                        break
                if download_url:
                    # Télécharger le fichier PDF localement
                    local_filename = "C://nom_du_fichier.pdf"  # Spécifiez le chemin et le nom du fichier local
                    with requests.get(download_url, stream=True) as r:
                        r.raise_for_status()
                        with open(local_filename, 'wb') as f:
                            for chunk in r.iter_content(chunk_size=8192):
                                if chunk:
                                    f.write(chunk)
                    return "Conversion réussie. Le fichier PDF a été enregistré localement sur le disque C."
                else:
                    raise Exception("Aucun fichier PDF trouvé dans la réponse de la tâche de conversion.")
            elif job_response.json()["status"] == "failed":
                raise Exception("La conversion a échoué.")
            else:
                time.sleep(5)  # Attendre 5 secondes avant de vérifier à nouveau le statut de la conversion
    else:
        # Erreur de conversion
        raise Exception("Erreur de conversion Zamzar: " + str(response.status_code))


def convert_to_pdf(request):
    if request.method == "POST":
        uploaded_file = request.FILES['file']
        fs = FileSystemStorage()
        file_name = fs.save(uploaded_file.name, uploaded_file)
        file_path = fs.path(file_name)

        zamzar_id = convert_word_to_pdf(file_path)

        # Gérer la conversion et afficher les résultats à l'utilisateur
        dj_messages.success(request,'fichier converti avec succes')

    return render(request, 'archive.html')


def download(request,id):
    try:
        upload_file = Archive.objects.get(id=id)

        if not upload_file.file:
            dj_messages.error(request, "Aucun fichier associé à cet objet.")
            return redirect('/archive_doc/')

        # Lire le contenu du fichier
        file_content = upload_file.file.read()

        # Déterminer le type de contenu en fonction de l'extension du fichier
        content_type, _ = mimetypes.guess_type(upload_file.file.name)

        # Si le type de contenu n'est pas déterminé, définir un type de contenu par défaut
        if not content_type:
            content_type = 'application/octet-stream'

        # Créer une réponse pour afficher le contenu du fichier
        response = HttpResponse(file_content, content_type=content_type)
        if request.user.is_authenticated:
            user_id = request.user.id
        consultation_entry = ConsultationLog.objects.create(
        document_id=upload_file.id,
        user_ip=request.META.get('REMOTE_ADDR'),
        user_id_id=user_id,
        consultation_datetime=timezone.now()
    )
        return response
    except Archive.DoesNotExist:
        dj_messages.error(request, "Le fichier demandé n'a pas été trouvé.")
        return redirect('/archive_doc/')


def ma_vue(request):
  if request.method == "POST":
    url = request.POST["url"]

    try:
      response = requests.get(url, stream=True)  # Définir stream=True pour les fichiers volumineux
      response.raise_for_status()

      # Obtenir le nom du fichier à partir des en-têtes de la réponse (si disponible)
      filename = response.headers.get('Content-Disposition', None)
      if filename:
        filename = filename.split('filename=')[-1].strip('"')  # Extraire le nom du fichier de l'en-tête

      # Créer un StreamingHttpResponse pour une gestion efficace du téléchargement
      file_response = StreamingHttpResponse(response.content, content_type=response.headers['Content-Type'])
      if filename:
        # Définir l'en-tête Content-Disposition avec le nom du fichier extrait pour les navigateurs
        file_response['Content-Disposition'] = f'attachment; filename="{filename}"'
      return file_response

    except requests.exceptions.RequestException as e:
      # Gérer les erreurs de téléchargement de manière élégante
      return render(request, "archive.html", {"error_message": str(e)})

  else:
    # Afficher le formulaire
    return render(request, "archive.html")


def drop_categorie(request, id):
    categorie = get_object_or_404(Categorie, id=id)
    archives = Archive.objects.filter(categorie_id=categorie)

    if archives.exists():
        dj_messages.error(request,'cette categorie contient des archives dont ne peut etre retiré')
        return redirect('/archive_doc/')
    else:
        categorie.delete()
        dj_messages.success(request,'Categorie Retiré Avec succès')
        return redirect('/archive_doc/')


def edit_categorie(request, id):
    template = "sous-categorie.html"
    context = basis(request)
    
    # 1. Récupérer la catégorie cliquée
    categorie = Categorie.objects.get(id=int(id))
    context['categorie'] = categorie
    
    # 2. Récupérer l'institution actuelle (déjà présente dans ton context via basis(request))
    actual_institution = context.get('actual_institution')
    
    # 3. Récupérer toutes les sous-catégories liées à cette catégorie et à cette institution
    # Remplace 'SousCategorie' par le nom exact de ton modèle Django
    # Remplace 'm_categorie' et 'm_institution' par les noms exacts de tes clés étrangères (ForeignKeys)
    if actual_institution:
        sous_categories = Sous_categorie.objects.filter(
            categorie=categorie,
            institution=actual_institution
        ).order_by('nom') # Optionnel : trié par ordre alphabétique
    else:
        # Sécurité au cas où actual_institution n'est pas dans le contexte basis
        sous_categories = Sous_categorie.objects.filter(categorie=categorie).order_by('nom')
        
    # 4. Injecter la liste dans le contexte pour le tableau du template
    context['sous_categories'] = sous_categories
    
    return render(request, template, context)


def add_souscategory(request):
    if request.method == "POST":
        actual_institution=request.POST['institution_id']
        sous_categorie = request.POST['sous_categorie']
        categorie_id = request.POST['categorie_id']
        sous_categorie= Sous_categorie.objects.create(nom=sous_categorie,categorie_id=categorie_id,institution_id=actual_institution)
        sous_categorie.save
        dj_messages.success(request,'Sous-Categorie Ajoute Avec Succes')
        return redirect(request.META.get('HTTP_REFERER','/'))


def get_categorie(request):
    selected_id = request.GET.get('id')  # Récupérer l'ID de la période sélectionnée depuis la requête

    # Récupérer les informations de la table periodeok en fonction de l'ID de la période sélectionnée
    sous_categorie = Sous_categorie.objects.filter(categorie_id=selected_id).values('id', 'nom')  # Remplacez 'champ1', 'champ2' par les noms de vos champs

    return JsonResponse(list(sous_categorie), safe=False)  # Retourner les informations sous forme de données JSON


def drop_sous_categorie(request, id):
    # Récupérer l'instance de la sous-catégorie à supprimer
    sous_categorie = Sous_categorie.objects.get(id=int(id))

    # Vérifier si des archives sont associées à cette sous-catégorie
    archives = Archive.objects.filter(sous_categorie_id=sous_categorie)
    if archives.exists():
        dj_messages.error(request, 'Cette sous-catégorie contient des archives.')
        return redirect('/archive_doc/')  # Rediriger vers une page appropriée

    # Vérifier si des catégories sont associées à cette sous-catégorie

    # Si la sous-catégorie ne contient ni archives ni catégories, la supprimer
    sous_categorie.delete()
    dj_messages.success(request, 'Sous-catégorie retirée avec succès.')
    return redirect('/archive_doc/')  # Rediriger vers une page appropriée


def add_archive_operation(request,operation_id):
    operation_rapport = OperationRapport.objects.get(pk=int(operation_id))

    if request.method == "POST":
        titre = request.POST.get('titre')

        auteur = request.POST.get('auteur')

        description = request.POST.get('description')

        provenance = request.POST.get('provenance')

        source_financement = request.POST.get('source_financement')

        categorie_id = request.POST.get('categorie_id')

        format= request.POST.get('format')

        sous_categorie = request.POST.get('sous_categorie')
        date_enregistrement=datetime.date.today()
        piece_jointe = operation_rapport.piece_jointe

        index_value = f"{date_enregistrement}_{source_financement}_{provenance} {description}_{provenance}_"

        destination_obj = Archive(file=piece_jointe,index=index_value,sous_categorie_id=sous_categorie,categorie_id=categorie_id,source_financement=source_financement,provenance=provenance,auteur=auteur,titre=titre,description=description,format_fichier=format,date_enregistrement=date_enregistrement)

        destination_obj.save()
        operation_rapport.etat=1
        operation_rapport.save()
        dj_messages.success(request,'Fichier Archivé Avec Succes')

        return redirect('/archive_doc/')


def edit_sous_categorie(request,id):
    sous_categorie = Sous_categorie.objects.get(id=int(id))
    context = basis(request)
    context['sous_categorie']=sous_categorie
    template = "edit-sous_categorie.html"

    return render(request,template,context)


def edit_souscategory(request,sous_categorie_id):
    sous_categorie=Sous_categorie.objects.get(id=int(sous_categorie_id))

    if request.method == "POST":
        nom = request.POST.get('sous_categorie')


        sous_categorie.nom = nom

        sous_categorie.save()

        dj_messages.success(request,'mise a Jour Realisé Avec Succes')

        return redirect('/archive_doc/')


def get_periodeok_informations(request):
    selected_id = request.GET.get('id')  # Récupérer l'ID de la période sélectionnée depuis la requête

    # Récupérer les informations de la table periodeok en fonction de l'ID de la période sélectionnée
    informations = PeriodeOk.objects.filter(periodicite_id=selected_id).values('id', 'nom')  # Remplacez 'champ1', 'champ2' par les noms de vos champs

    return JsonResponse(list(informations), safe=False)  # Retourner les informations sous forme de données JSON


def recuperer_donnees_pour_graphique(request, id):
    if IndicateurValeur.objects.filter(indicateur_id=int(id), type_donnee__in=['cible','valeur_form']).exists():
        indicateur_valeurs = IndicateurValeur.objects.filter(indicateur_id=int(id), type_donnee__in=['cible','valeur_form'])

        donnees = {}
        for iv in indicateur_valeurs:
            periode = PeriodeOk.objects.get(id=iv.periode_ok_id)
            if periode.annee not in donnees:
                donnees[periode.annee] = {
                    'periode': periode.annee,  # Utiliser le champ 'annee' pour l'année
                    'nom': periode.nom,
                    'numero_ordre': periode.numero_ordre,  # Utiliser le champ 'numero_ordre' pour le numéro d'ordre
                    'cible': iv.valeur if iv.type_donnee == 'cible' else None,  # Ajouter la valeur de cible si c'est le type de donnée cible, sinon None
                    'valeur_form': iv.valeur if iv.type_donnee == 'valeur_form' else None  # Ajouter la valeur de valeur_form si c'est le type de donnée valeur_form, sinon None
                }
            else:
                if iv.type_donnee == 'cible':
                    donnees[periode.annee]['cible'] = iv.valeur
                elif iv.type_donnee == 'valeur_form':
                    donnees[periode.annee]['valeur_form'] = iv.valeur

        # Convertir le dictionnaire en liste
        donnees = list(donnees.values())

        # Trier les données par année et numéro d'ordre en ordre croissant
        donnees = sorted(donnees, key=lambda x: (x['periode'], x['numero_ordre']))

        return JsonResponse(donnees, safe=False)
    else:
        return JsonResponse({'error': 'Aucune donnée de type "cible" ou "valeur_form" disponible pour cet indicateur'}, status=404)


@csrf_exempt
def add_cible_ajax(request):
    if request.method == "POST":
        context = basis(request)
        actual_institution = context['actual_institution'].id
        
        id_indicateur = request.POST.get('id_indicateur')
        type_donnee = request.POST.get('type_donnee')
        structure_id = request.POST.get('structure')
        periode_id = request.POST.get('periode')
        cible_valeur = request.POST.get('cible')
        
        # LOGIQUE POUR LA RÉFÉRENCE :
        # On vérifie si la clé existe dans POST. 
        # Si cochée, le navigateur envoie souvent "on" ou la valeur définie.
        is_referent = request.POST.get('is_referent') is not None
        
        date_enregistrement = datetime.date.today()
        
        # Création de l'objet
        add_cible = IndicateurValeur(
            valeur=cible_valeur, 
            type_donnee=type_donnee, 
            indicateur_id=id_indicateur, 
            periode_ok_id=periode_id, 
            structure_id=structure_id, 
            date_enregistrement=date_enregistrement, 
            institution_id=actual_institution, 
            reference_cible=is_referent # Sera True si coché, sinon False
        )
        add_cible.save()
        
        dj_messages.success(request, 'Cible définie avec succès')
        return redirect(request.META.get('HTTP_REFERER', '/'))


def view_cible(request,id):

    template = "def_cible.html"
    context = basis(request)
    periode_ok = PeriodeOk.objects.all()

    context['periode_ok']=periode_ok
    periode = Periode.objects.all()
    context['periode']=periode
    actual_institution=context['actual_institution']
    structure=Structure.objects.filter(institution_id=actual_institution)
    context['structure']=structure

    indicateur_valeur = IndicateurValeur.objects.filter(institution_id=actual_institution, type_donnee='cible')
    
    
   
                    
                    

    context ['indicateur_valeur']=indicateur_valeur
    ind = Indicateur.objects.get(id=int(id))
    context['ind']=ind
    return render(request,template,context)


def search_dataelement(request):

    if request.method == 'POST':
        try:
            pass
        except Exception as e:
            pass


@require_POST
def update_indicateur_valeur(request):
    indicateur_valeur_id = request.POST.get('indicateurValeurId')
    new_value = request.POST.get('newValue')

    try:
        indicateur_valeur = IndicateurValeur.objects.get(pk=indicateur_valeur_id)
        indicateur_valeur.valeur = new_value
        indicateur_valeur.save()
        return JsonResponse({'success': True})
    except IndicateurValeur.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'IndicateurValeur does not exist'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


def delete_cible(request,id):
    indicateur = IndicateurValeur.objects.get(id=int(id))

    indicateur.delete()

    dj_messages.success(request,'Cible Retiré Avec Success')


    return redirect(request.META.get('HTTP_REFERER','/'))


# from auditlog.models import LogEntry
def journalisation(request):
    template = "journalisation.html"
    context = basis(request)
    from auditlog.models import LogEntry   # corrigé : l'import était en commentaire
    historique = LogEntry.objects.all().order_by('-timestamp')[:10]  # Exemple : Récupérer les 10 dernières entrées
    context['historique']=historique
    return render(request,template,context)


def stat_doc(request,id):
    archive = Archive.objects.get(id=int(id))
    context = basis(request)
    context['archive']=archive
    consultation_log = ConsultationLog.objects.all()
    context['consultation_log'] = consultation_log
    template = 'stat_doc.html'
    return render(request,template,context)


def count_views_document(request,document_id):
    # Vue pour récupérer le nombre de personnes ayant visualisé le document

    # Utiliser Django ORM pour compter le nombre de consultations distinctes

    number_of_views = ConsultationLog.objects.filter(document_id=document_id).values('user_id_id').distinct().count()

    # Retourner les données au format JSON
    return JsonResponse({'count_persos': number_of_views})


def recuperer_periodes_par_id(request):
    if 'periode_id' in request.GET:
        periode_id = request.GET['periode_id']
        # Récupérer les données des périodes à partir de la base de données en fonction de l'identifiant de période spécifique
        periodes = PeriodeOk.objects.filter(id=periode_id).values('id', 'nom')  # Remplacez les colonnes par celles que vous souhaitez récupérer

        # Convertir les données des périodes en une liste de dictionnaires
        periodes_list = list(periodes)

        # Renvoyer les données au format JSON
        return JsonResponse(periodes_list, safe=False)
    else:
        # Gérer le cas où aucun identifiant de période n'est fourni dans la requête
        return JsonResponse({'error': 'Identifiant de période manquant dans la requête.'}, status=400)


def recuperer_periodes_mensuel(request):
    if request.method == 'GET':
        # Récupérer les périodes depuis la base de données
        periodes = PeriodeOk.objects.filter(periodicite_id=1).values('id','annee', 'nom')
        return JsonResponse(list(periodes), safe=False)
    else:
        return JsonResponse({'error': 'Méthode non autorisée'}, status=405)


def recuperer_periodes_trimestriel(request):
    if request.method == 'GET':
        # Récupérer les périodes depuis la base de données
        periodes = PeriodeOk.objects.filter(periodicite_id=3).values('id','annee', 'nom')
        return JsonResponse(list(periodes), safe=False)
    else:
        return JsonResponse({'error': 'Méthode non autorisée'}, status=405)


def recuperer_indicateurs(request):
    # Récupérer la liste des indicateurs depuis la base de données
    context = basis(request)
    actual_institution = context['actual_institution']
    indicateurs = Indicateur.objects.filter(m_institution_id=actual_institution)

    # Créer une liste de dictionnaires contenant les données des indicateurs
    data = [{'id': indicateur.id, 'nom': indicateur.m_name} for indicateur in indicateurs]

    # Renvoyer les données au format JSON en réponse à la requête AJAX
    return JsonResponse(data, safe=False)


@require_POST
def recuperer_nombre_consultations(request):
    if request.method == 'POST':
        document_id = request.POST.get('documentId')  # Récupérer l'identifiant du document depuis la requête POST
        # Effectuer une requête à la base de données pour compter le nombre de consultations pour le document donné
        nombre_de_consultations = ConsultationLog.objects.filter(document_id=document_id).count()
        return JsonResponse({'nombreDeConsultations': nombre_de_consultations})  # Renvoyer le nombre de consultations au format JSON
    else:
        return JsonResponse({'error': 'Méthode non autorisée'}, status=405)  # Renvoyer une réponse d'erreur si la méthode n'est pas autorisée


def actualite(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    actualite = Actualite.objects.filter(institution=context['actual_institution'].id)
    retards = "5 projets en retard en Finances, 2 en Process" 
    
   
    context['actualite']=actualite
    sous_rubrique =Sous_Rubrique.objects.all()
    context['sous_rubrique'] = sous_rubrique
    rubrique=Rubrique.objects.all()
    context['rubrique']=rubrique
    baniere=Baniere.objects.all()
    context['baniere']=baniere
    sous_actualite=SousActualite.objects.all()
    context['sous_actualite']=sous_actualite
    institutions = Institution.objects.all()
    context['institutions']=institutions
    faq = Faq.objects.all()
    context['faq'] = faq
    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   
    template ="actualite.html"

    return render(request,template,context)


def valid_actualite(request):
    # Il est préférable de vérifier la méthode dès le début
    if request.method != "POST":
        return redirect('/actualite/')

    try:
        # 1. Utilisation de .get() pour éviter un crash si un champ est manquant
        intitule = request.POST.get('intitule')
        description = request.POST.get('description')
        rubrique_id = request.POST.get('rubrique')
        sous_rubrique_id = request.POST.get('sous_rubrique')
        institution_id = request.POST.get('institution')
        
        # Récupération sécurisée du fichier
        photos = request.FILES.get('photos')

        # 2. Validation simple : s'assurer que les champs obligatoires sont là
        if not all([intitule, description, institution_id]):
            dj_messages.error(request, "Veuillez remplir tous les champs obligatoires.")
            return redirect('/actualite/')

        # 3. Bloc atomique : tout est enregistré, ou rien
        with db_transaction.atomic():
            # .create() sauvegarde déjà l'objet, le .save() suivant est inutile
            Actualite.objects.create(
                institution_id=institution_id,
                date=datetime.datetime.now(),
                intitule=intitule,
                description=description,
                photos=photos,
                rubrique_id=rubrique_id,
                sous_rubrique_id=sous_rubrique_id
            )

        dj_messages.success(request, 'Actualité enregistrée avec succès')

    except Exception as e:
        print(f'erreur de soumission:{e}')
        dj_messages.error(request, f"Une erreur est survenue lors de l'enregistrement.{e}")
        return redirect('/actualite/')

    return redirect('/actualite/')


def add_sousactualite(request):
    if request.method == "POST":
        nom= request.POST['nom']

        sous_rubrique= request.POST['sous_rubrique']

        save_sousrubrique =Sous_Rubrique.objects.create(nom=nom,rubrique_id=sous_rubrique)

        save_sousrubrique.save()

        dj_messages.success(request,'Sous-Rubrique enregistre Avec Succes')

        return redirect('/actualite/')


@require_POST
def AssociationCollaborator(request, id):
    """
    Associe ou désassocie intelligemment les collaborateurs pour un membre du personnel.
    """
    personnel = get_object_or_404(Personnel, id=id)

    # Récupère la liste des IDs cochés
    collaborateurs_ids = request.POST.getlist('collaborateurs')

    try:
        with db_transaction.atomic():  # assure que toutes les modifications passent ou échouent
            # IDs actuels
            actuels_ids = set(personnel.collaborateurs.values_list('id', flat=True))
            nouveaux_ids = set(map(int, collaborateurs_ids))

            # Calcul des ajouts et suppressions
            a_ajouter = nouveaux_ids - actuels_ids
            a_supprimer = actuels_ids - nouveaux_ids

            if a_ajouter:
                personnel.collaborateurs.add(*a_ajouter)
            if a_supprimer:
                personnel.collaborateurs.remove(*a_supprimer)

        dj_messages.success(
            request, 
            f"Collaborateurs mis à jour avec succès pour {personnel.nom}."
        )

    except Exception as e:
        dj_messages.error(
            request, 
            f"Erreur lors de la mise à jour des collaborateurs : {e}"
        )

    
    return redirect(request.META.get('HTTP_REFERER', '/'))


def Team(request):
   
    personnels = Personnel.objects.all()
    
    context = {
        'pages_o': personnels,
       
    }
    
    template = 'sites/team.html'
    return render(request, template, context)


def trash_sousactualite(request,id):
    sous_rubrique = Sous_Rubrique.objects.get(id=int(id))
    sous_rubrique.delete()
    dj_messages.success(request,'Sous-Rubrique Retiré Avec Succes')

    return redirect('/actualite/')


def delete_Rubrique(request, id):
    rubrique = Rubrique.objects.get(id=int(id))

    # Vérifier si la rubrique a des sous-rubriques
    has_sous_rubriques = Sous_Rubrique.objects.filter(rubrique_id=rubrique).exists()

    if has_sous_rubriques:
        dj_messages.error(request, 'Cette rubrique contient des sous-rubriques')
    else:
        rubrique.delete()
        dj_messages.success(request, 'Rubrique retirée avec succès')

    return redirect('/actualite/')


def search_rubrique(request):
    selected_id = request.GET.get('id')  # Récupérer l'ID de la période sélectionnée depuis la requête

    # Récupérer les informations de la table periodeok en fonction de l'ID de la période sélectionnée
    sous_rubrique = Sous_Rubrique.objects.filter(rubrique_id=selected_id).values('id', 'nom')  # Remplacez 'champ1', 'champ2' par les noms de vos champs

    return JsonResponse(list(sous_rubrique), safe=False)  # Retourner les informations sous forme de données JSON


def add_rubrique(request):
    if request.method == "POST":
        nom=request.POST['nom']
        add_rubrique=Rubrique.objects.create(nom=nom)
        add_rubrique.save()
        dj_messages.success(request,'Rubrique Ajouté Avec Succes')

        return redirect('/actualite/')


def view_actualite(request, id):
    actualite = get_object_or_404(Actualite, id=int(id))

    if not actualite.documents:
        dj_messages.error(request, "Aucun fichier associé à cet objet.")
        return redirect('/')

    file_content = actualite.documents.read()
    content_type, _ = mimetypes.guess_type(actualite.documents.name)

    if not content_type:
        content_type = 'application/octet-stream'

    response = HttpResponse(file_content, content_type=content_type)
    response['Content-Disposition'] = 'attachment; filename="{}"'.format(actualite.documents.name)

    return response


def all_actuality(request):
    # 1. Récupération du contexte de base (basis)
    

    # 3. À ce stade, 'context' est un dictionnaire avec 'actual_institution'
    # On ajoute nos données supplémentaires directement dedans
    context={
        'actualite': Actualite.objects.all(),
        'archive': Archive.objects.all(),
        'categorie': Categorie.objects.annotate(
            total_sous_categorie = Count('sous_categories')

            ),
        'sous_categorie': Sous_categorie.objects.annotate(

            total_archive_sous_categorie = Count('archives')

            ),
        'count_archive': Archive.objects.count(),
    }

    # 4. Définition du template
    template = "all_actuality.html"

    # 5. On renvoie le dictionnaire unique 'context'
    return render(request, template, context)


def filters_sous_categorie(request):
    cat_id = request.GET.get('cat')

    if cat_id:
        souscategories = Sous_categorie.objects.filter(categorie_id=cat_id)
    else:
        souscategories = Sous_categorie.objects.annotate(
            total_archive_sous_categorie = Count('archives')

        )
   

    return render(
        request,
        'sites/sous_categorie.html',
        {'souscategories': souscategories}
    )


def institution_list(request):
    context = basis(request)
    institution = Institution.objects.all()
    context['institution']=institution
    template ="all_institution.html"

    return render(request,template,context)


def filtrer_archives(request):
    souscat_id = request.GET.get('souscat')

    archive = Archive.objects.filter(sous_categorie_id=souscat_id)

    return render(
        request,
        'sites/mediatheque.html',
        {'archive': archive}
    )


def send_messages(request):
    # ✅ CORRECTION : Vérification HTMX NATIVE Django
    is_htmx = request.headers.get('HX-Request') == 'true'
    
    if request.method == 'POST':
        nom = request.POST.get('nom', '').strip()
        organisation = request.POST.get('organisation', '').strip()
        email = request.POST.get('email', '').strip()
        message = request.POST.get('message', '').strip()
        
        # Validation basique
        if not all([nom, email, message]):
            if is_htmx:
                return render(request, 'errors.html', {
                    'error': 'Tous les champs obligatoires doivent être remplis.'
                })
            return JsonResponse({'error': 'Champs manquants'}, status=400)
        
        if '@' not in email or '.' not in email:
            if is_htmx:
                return render(request, 'errors.html', {
                    'error': 'Email invalide.'
                })
            return JsonResponse({'error': 'Email invalide'}, status=400)
        
        # Contenu de l'email
        sujet = f"Nouvelle demande MEAL - {nom} ({organisation})"
        contenu = f"""
Nouvelle demande de contact reçue:

NOM: {nom}
ORGANISATION: {organisation}
EMAIL: {email}
MESSAGE: {message}

---
Envoyé depuis Opera+ Contact Form
        """
        
        try:
            send_mail(
                sujet,
                contenu,
                settings.DEFAULT_FROM_EMAIL,
                [
                    'henockmfouapon3@gmail.com',
                    'dairounjankouo2019@gmail.com'
                ],
                fail_silently=False,
            )
            
            if is_htmx:
                return render(request, 'partials/form_success.html')
            return JsonResponse({'success': 'Email envoyé !'})
            
        except Exception as e:
            logger.error(f"Erreur envoi email: {e}")
            if is_htmx:
                return render(request, 'errors.html', {
                    'error': 'Erreur lors de l\'envoi. Réessayez.'
                })
            return JsonResponse({'error': 'Erreur serveur'}, status=500)
    
    return JsonResponse({'error': 'Méthode non autorisée'}, status=405)


def archive_operation_rapports(request,id):
    context=basis(request)
    operation_rapport = OperationRapport.objects.get(id=int(id))
    context['operation_rapport']=operation_rapport
    categorie=Categorie.objects.all()
    context['categorie']=categorie
    sous_categorie=Sous_categorie.objects.all()
    context['sous_categorie'] = sous_categorie
    operation = Operation.objects.all()
    context['operation'] = operation
    template = "archive_rapport.html"

    return render(request,template,context)


def all_actuality_site(request):
    template= "site.html"
    
    actualite = Actualite.objects.all().order_by('-id')
    context ={
        'actualite': actualite,
        'sous_actualite': SousActualite.objects.all().order_by('-id')
        
        } 
    
    
    return render(request,template,context)


def recuperer_periodes(request):
    if request.method == 'GET':
        # Récupérer les périodes depuis la base de données
        periodes = PeriodeOk.objects.filter(periodicite_id=4).values('id','annee', 'nom')
        return JsonResponse(list(periodes), safe=False)
    else:
        return JsonResponse({'error': 'Méthode non autorisée'}, status=405)


def search_period(request):
    selected_id = request.GET.get('id')


    periode_ok_id = PeriodeOk.objects.filter(id=selected_id).values('id','nom')

    return JsonResponse(list(periode_ok_id), safe=False)


def add_sub_structure(request):
    if request.method == 'POST':
        try:
            # Récupération des données du formulaire
            nom = request.POST.get('nom')
            designation = request.POST.get('designation')
            parent_id = request.POST.get('parent_id')
            
            # On peut recevoir soit le rang (calculé), soit l'ID du niveau (choisi)
            target_rank = request.POST.get('target_rank')
            level_id = request.POST.get('level_id') 
            
            context = basis(request)
            actual_institution = context.get('actual_institution')

            if not actual_institution:
                dj_messages.error(request, "Erreur : Aucune institution active détectée.")
                return redirect('/structures/')

            # 1. Identification du niveau hiérarchique
            hierachy_level = None
            if level_id:
                # Si l'utilisateur a choisi explicitement le niveau dans la liste
                hierachy_level = Structure_Hierachy.objects.get(id=level_id, m_institution=actual_institution)
            elif target_rank:
                # Si on se base sur le rang calculé par le JS
                hierachy_level = Structure_Hierachy.objects.get(rang=target_rank, m_institution=actual_institution)

            if not hierachy_level:
                raise ValueError("Le niveau hiérarchique est manquant ou invalide.")

            # 2. Nettoyage du parent_id (si vide string '' -> devient None)
            clean_parent_id = int(parent_id) if parent_id and parent_id.strip() else None

            # 3. Création de la structure
            Structure.objects.create(
                nom=nom,
                designation=designation,
                parent_id=clean_parent_id,
                hierachy=hierachy_level,
                institution=actual_institution
            )
            
            dj_messages.success(request, f"L'unité '{nom}' a été créée avec succès au niveau {hierachy_level.nom}.")

        except Structure_Hierachy.DoesNotExist:
            dj_messages.error(request, "Le niveau hiérarchique cible n'est pas encore configuré pour cette institution.")
        except ValueError as ve:
            dj_messages.error(request, str(ve))
        except Exception as e:
            dj_messages.error(request, f"Une erreur inattendue est survenue : {e}")

    return redirect('/structures/')


def count_informed(request):
    context = basis(request)

    actual_institution = context['actual_institution']

    personnel = request.user.personnel.id
    count_informed = PersonnelInformed.objects.filter(etat = 2,informed_id=personnel).count()
    return JsonResponse({'count_informed': count_informed})


def view_file(request, id):
    try:
        archive = get_object_or_404(Archive, id=int(id))
        if not archive.file:
            dj_messages.error(request, "Aucun fichier associé à cet objet.")
            return redirect('/')
        file_content = archive.file.read()
        content_type, _ = mimetypes.guess_type(archive.file.name)
        if not content_type:
            content_type = 'application/octet-stream'
        response = HttpResponse(file_content, content_type=content_type)
        response['Content-Disposition'] = 'attachment; filename="{}"'.format(archive.file.name)
        return response
    except Exception as e:
        dj_messages.error(request, f"Une erreur est survenue : {str(e)}")
        return redirect('/')


def add_baniere(request):
    if request.method == "POST":
        logo=request.FILES['logo']
        nom = request.POST['nom']


        baniere = Baniere.objects.create(nom=nom,logo=logo)
        baniere.save()
        dj_messages.success(request,'Baniere Crée Avec Succes')
        return redirect('/institution/')


def groupe_institution(request):
    if request.method == "POST":
        nom=request.POST['nom']
        description=request.POST['description']
        icone = request.FILES['icone']
        groupe_institution=Groupe_institution.objects.create(nom=nom,description=description,icone=icone)
        groupe_institution.save()
        dj_messages.success(request,'Groupe Crée Avec Succes')
        return redirect('/institution/')


def edit_group_institution(request,id):
    if request.method == "POST":
        groupe = request.POST['groupe']
        groupe_save = Institution.objects.get(id=int(id))
        groupe_save.groupe_id=groupe
        groupe_save.save()
        dj_messages.success(request,'Association Reussit Avec Succes')
        return redirect('/institution/')


def delete_group(request, id):
    """
    Deletes a group and handles potential related institutions gracefully.

    Args:
        request (HttpRequest): The incoming HTTP request.
        id (int): The ID of the group to be deleted.

    Returns:
        HttpResponseRedirect: Redirects to the institution list view on success,
                             or displays an error message on failure.

    Raises:
        Http404: If the group with the specified ID is not found.
    """

    groupe = get_object_or_404(Groupe_institution, pk=id)  # Use pk for primary key

    # Check for related institutions before deletion
    related_institutions = groupe.institution_set.all()  # Use related manager

    if related_institutions.exists():
        dj_messages.error(request, 'ce group ne peut etre supprimé.')
        return redirect('/institution/')  # Redirect to institution list on failure

    groupe.delete()
    dj_messages.success(request, 'Groupe Supprimé .')
    return redirect('/institution/')  # Redirect to institution list on success


def delete_baners(request,id):
    baners = Baniere.objects.get(id=int(id))
    baners.delete()
    dj_messages.success(request,'Baniere Supprimé')
    return redirect('/institution/')


def groupe_link(request,id):
    context=basis(request)
    groupe = Groupe_institution.objects.get(id=int(id))
    context['groupe'] = groupe
    institution = Institution.objects.all()
    context['institution'] = institution
    template = "groupe_institution.html"
    return render(request,template,context)


def invoices(request):
    context = basis(request)
    template="rapport.html"
    structure = Structure.objects.filter(institution_id=context['actual_institution'].id)
    context['structure'] = structure
    periode_ok= PeriodeOk.objects.all().distinct('annee')
    context['periode_ok'] = periode_ok
    return render(request,template,context)


def invoice_fosa(request, context_dict={}):
    if request.method == "POST":
        periode = request.POST['periode']
        structure = request.POST['structure']

    template_path = "invoice.html"  # Assuming template path is a string

    try:
        template = get_template(template_path)
    except TemplateDoesNotExist:
        print(f"Error: Template '{template_path}' not found.")
        return None  # Handle missing template gracefully

    # Fetch DSet_DElt data (modify to filter if needed)
    dset_delt_list = DSet_DElt.objects.filter(periode_id=periode,m_structure_id=structure)

    # Prepare context
    context = basis(request)
    groupe_element=GroupeElement.objects.all()
    context.update({'dset_delt_list': dset_delt_list,'groupe_element':groupe_element})

    # Render the template with the context
    html = template.render(context)

    # Create a BytesIO object to hold the PDF content
    result = io.BytesIO()

    # Convert HTML to PDF using pisaDocument
    try:
        pdf = pisa.pisaDocument(io.BytesIO(html.encode("ISO-8859-1")), result)
        if not pdf.err:
            return HttpResponse(result.getvalue(), content_type='application/pdf')
            return render_pdf(template, context)
    except Exception as e:
        print(f"Error generating PDF: {e}")  # Log the error for debugging
        return None  # Handle PDF generation errors

    return None  # If no errors occur but no PDF is generated


def groupe_element(request):
    if request.method == "POST":
        element = request.POST['element']
        cu = request.POST['cu']
        qte_declare = request.POST['qte_declare']
        qte_valide = request.POST['qte_valide']

        try:

            groupe_element = GroupeElement.objects.get(dataelement_id=element)
            # GroupeElement already exists, so don't save a new record
            dj_messages.error(request, 'Cette information existe déjà dans le groupe')
            return redirect('/dataelts/')


        except GroupeElement.DoesNotExist:
            # Create a new GroupeElement object
            new_groupe_element = GroupeElement.objects.create(
                dataelement_id=element,
                cout_unitaire=cu,
                qte_declare=qte_declare,
                qte_valide=qte_valide,
            )
            new_groupe_element.save()
            dj_messages.success(request, 'Information créée avec succès!')
            return redirect('/dataelts/')


def generate_pdf_district(request):
    if request.method == "POST":
        periode = request.POST['periode']
        structure = request.POST['structure']

    template_path = "invoice_district.html"  # Assuming template path is a string

    try:
        template = get_template(template_path)
    except TemplateDoesNotExist:
        print(f"Error: Template '{template_path}' not found.")
        return None  # Handle missing template gracefully

    # Fetch DSet_DElt data (modify to filter if needed)
    indicateurvaleur = IndicateurValeur.objects.filter(periode_ok_id=periode,structure_id=structure)

    # Prepare context
    context = basis(request)

    context.update({'indicateurvaleur': indicateurvaleur})

    # Render the template with the context
    html = template.render(context)

    # Create a BytesIO object to hold the PDF content
    result = io.BytesIO()

    # Convert HTML to PDF using pisaDocument
    try:
        pdf = pisa.pisaDocument(io.BytesIO(html.encode("ISO-8859-1")), result)
        if not pdf.err:
            return HttpResponse(result.getvalue(), content_type='application/pdf')
    except Exception as e:
        print(f"Error generating PDF: {e}")  # Log the error for debugging
        return None  # Handle PDF generation errors

    return None  # If no errors occur but no PDF is generated


def edit_structure(request,id):
    if request.method == "POST":
        nom = request.POST['nom']
        designation= request.POST['designation']

        structure = Structure.objects.get(id=int(id))
        structure.nom=nom
        structure.designation=designation
        structure.save()
        dj_messages.success(request,'Mise a Jour Effectuee')
        return redirect('/structures/')


def delete_sub_line(request,id):
    structure = Structure.objects.get(id=int(id))


    structure.delete()
    dj_messages.success(request,'Element Supprime avec succes')
    return redirect('/structures/')


def presentation(request, id):
    context = basis(request)
    actualite = Actualite.objects.filter(institution__baniere_id = id )
    baniere = Baniere.objects.get(id=int(id))
    videos = Archive.objects.filter(institution__baniere_id=id,format_fichier = "video")
    archives_s = Archive.objects.filter(institution__baniere_id = id)
    context['archives_s']=archives_s
    institution = Institution.objects.filter(baniere_id = id)
    context['institution'] = institution
    context['videos'] = videos
    context['actualite'] = actualite
    context['baniere'] = baniere
    sous_actualite = SousActualite.objects.filter(institution__baniere_id = id)
    context['sous_actualite'] = sous_actualite
    template = "presentation_view.html"
    return render(request, template, context)


def actualites_del(request,id):
    actualite=Actualite.objects.get(id=int(id))
    actualite.delete()
    dj_messages.success(request,'Actualite Supprime avec succes')
    return redirect('/actualite/')


def baniere_actialite(request,id):

    if request.method == "POST":
        intitule = request.POST['intitule']
        description = request.POST['description']
        institution = request.POST['institution']
        actualite = Actualite.objects.get(id=int(id))
        actualite.institution_id=institution
        actualite.description= description
        actualite.intitule = intitule
        actualite.save()
        dj_messages.success(request,'Actualite Mise A Jour Avec Succes')
        return redirect('/actualite/')


def facturation(request):
    template = "backup.html"
    context=basis(request)
    actual_institution=context['actual_institution']
    master_groupe = MasterGroupe.objects.filter(institution_id=actual_institution)
    context['master_groupe']=master_groupe
    master=Master.objects.filter(institution_id=actual_institution)
    context['master']=master
    data_element = DataElement.objects.all()
    context['data_element']=data_element
    return render(request,template,context)


def delete_master_groupe(request,id):

    delete_master_groupe=MasterGroupe.objects.get(id=int(id))
    delete_master_groupe.delete()
    return redirect('/facturation/')


def add_master(request):
    if request.method =="POST":
        institution = request.POST['institution']
        master_grpe=request.POST['master_groupe']
        nom= request.POST['nom']
        master = Master.objects.create(nom=nom,institution_id=institution,master_groupe_id=master_grpe)
        master.save()
        return redirect('/facturation/')


def delete_master(request,id):
    master = Master.objects.get(id=int(id))
    master.delete()
    return redirect('/facturation/')


def add_master_element(request):
    if request.method == "POST":
        type = request.POST['type']
        data_element_ids = request.POST.getlist('data_element')  # Récupérez une liste d'identifiants de DataElement
        master_ids = request.POST.getlist('master')  # Récupérez une liste d'identifiants de Master

        new_master_element = MasterElement.objects.create(type=type)

        for data_element_id in data_element_ids:
            data_element = DataElement.objects.get(id=data_element_id)
            new_master_element.element.add(data_element)

        for master_id in master_ids:
            master = Master.objects.get(id=master_id)
            new_master_element.master.add(master)

        new_master_element.save()


        return redirect('/facturation/')


def add_nature(request,id):
    if request.method == "POST":
        nature = request.POST['nature']

        nature_institution= Institution.objects.get(id=int(id))
        nature_institution.nature=nature
        nature_institution.save()

        return redirect('/configurations/')


def configurations_admin(request):
    template ="configuration_admin.html"
    context=basis(request)
    actual_institution=context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    nature=NatureOperation.objects.all()
    context['nature']=nature
    categorie_operation=CategorieOperation.objects.filter(institution_id=actual_institution.id)
    context['categories']=categorie_operation
    periode_ok,dataset= PeriodeOk.objects.order_by('numero_ordre')[:20],DataSet.objects.filter(m_institution=actual_institution.id)
    context['periode_ok']=periode_ok
    periode = Periode.objects.all()
    context['periode'] = periode
    context['dataset'] = dataset
    etapes = Etape.objects.all().order_by('nature__intitule', 'numero_ordre', 'id')   # ← référentiel commun à toutes les institutions
    context['etapes'] = etapes
    devise = Devise.objects.all()
    context ['devise'] = devise
    context ['source_financement'] = SourceFinancement.objects.filter(institution = actual_institution.id)
    return render(request,template,context)


def activ_cat(request,id):
    if request.method == "POST":
        categorie=True


        institution_id=Institution.objects.get(id=int(id))
        institution_id.categorie_op=categorie
        institution_id.save()
        dj_messages.success(request,'Categorisation Active avec Succes')
        return redirect('/configurations_admin/')


def desactive_categorie(request,id):
    if request.method == "POST":
        categorie_id=Institution.objects.get(id=int(id))
        categorie=False
        categorie_id.categorie=categorie
        categorie_id.save()
        dj_messages.success(request,'Categorie Desactive')


def desactive_nature(request,id):
    if request.method == "POST":
        nature=Institution.objects.get(id=int(id))
        nature=False
        nature.nature=nature
        nature.save()
        dj_messages.success(request,'nature Desactive')


def api_count_operations_by_nature(request):
    context = basis(request)
    actual_institution = context['actual_institution'].id
    data = Operation.objects.filter(m_institution_id=actual_institution) \
        .values('nature_operation__intitule') \
        .annotate(count=models.Count('id')) \
        .order_by('-count')
    data_dict = {item['nature_operation__intitule']: item['count'] for item in data}
    #print("Données récupérées :", data_dict)
    return JsonResponse(data_dict)


def api_count_operations_by_categorie(request):
    context = basis(request)
    actual_institution = context['actual_institution'].id
    data = Operation.objects.filter(m_institution_id=actual_institution) \
        .values('categorie__intitule') \
        .annotate(count=models.Count('id')) \
        .order_by('-count')
    data_list = [{'name': item['categorie__intitule'], 'y': item['count']} for item in data]
    
    return JsonResponse(data_list, safe=False)


def _id_ou_none(valeur):
    return int(valeur) if str(valeur or '').isdigit() else None


def add_cat_nat(request, id):
    """Enregistre la modification d'une opération."""
    operation = get_object_or_404(Operation, id=int(id))
    tache_id_origine = getattr(operation, 'tache_id', None)
    retour_origine = f'/taches/{tache_id_origine}/' if tache_id_origine else '/'

    if getattr(operation, 'is_locked', False):
        dj_messages.error(request, "Opération verrouillée : modification impossible.")
        return redirect(retour_origine)

    if request.method != "POST":
        return redirect(retour_origine)

    context = basis(request)
    actual_institution = context.get('actual_institution')
    personnel_ok = set(Personnel.objects.filter(actual_institution=actual_institution).values_list('id', flat=True))

    def personne(valeur):
        pid = _id_ou_none(valeur)
        return pid if pid in personnel_ok else None

    try:
        with db_transaction.atomic():
            # 1. Tâche
            tache_pk = request.POST.get('tache_change')
            if not tache_pk:
                raise ValueError("L'entité / tâche est obligatoire.")
            instance_tache = get_object_or_404(Tache, id=int(tache_pk))
            ancienne_tache = operation.tache

            # 2. Montant total (calculé à partir des sources, plus sûr que le champ affiché)
            montants = {}
            for key, raw_val in request.POST.items():
                if key.startswith('finance_') and key.split('_', 1)[1].isdigit():
                    montants[int(key.split('_', 1)[1])] = _decimal(raw_val)
            nouveau_montant_total = sum(montants.values(), Decimal('0'))
            ancien_montant_operation = Decimal(operation.montant_total_source_financement or 0)
            differentiel = nouveau_montant_total - ancien_montant_operation

            # 3. Champs de l'opération
            consultes = [p for p in (personne(v) for v in request.POST.getlist('consulted')) if p]
            informes = [p for p in (personne(v) for v in request.POST.getlist('informed')) if p]

            operation.nom = request.POST.get('nom')
            operation.date_debut = request.POST.get('date_debut') or None
            operation.date_echeance = request.POST.get('date_fin') or None          # (et non date_fin)
            nombre_jour = request.POST.get('nombre_jour')
            operation.nombre_jour = int(nombre_jour) if str(nombre_jour).isdigit() else operation.nombre_jour
            operation.nature_operation_id = _id_ou_none(request.POST.get('nature'))
            operation.categorie_id = _id_ou_none(request.POST.get('categorie'))
            operation.structure_id = _id_ou_none(request.POST.get('structure'))
            if 'mois' in request.POST:                                             # ne pas effacer si absent du formulaire
                operation.periode_ok_id = _id_ou_none(request.POST.get('mois'))
            operation.notification = request.POST.get('notification') or operation.notification
            operation.personnel_id = personne(request.POST.get('personnel'))
            operation.accountable_id = personne(request.POST.get('accountable'))
            operation.participant_id = personne(request.POST.get('participant'))   # (participant_id, pas participant)
            operation.consulted_id = consultes[0] if consultes else None           # compatibilité ancien champ
            operation.informed_id = informes[0] if informes else None
            operation.tache = instance_tache
            operation.montant_total_source_financement = nouveau_montant_total
            operation.save()

            # 4. Consultés / informés (synchronisation des tables)
            for model, champ, voulus in ((PersonnelConsulted, 'consulted', set(consultes)),
                                         (PersonnelInformed, 'informed', set(informes))):
                actuels = set(model.objects.filter(operation=operation).values_list(f'{champ}_id', flat=True))
                model.objects.filter(operation=operation).exclude(**{f'{champ}_id__in': voulus}).delete()
                model.objects.bulk_create([model(operation=operation, **{f'{champ}_id': pid})
                                           for pid in voulus - actuels])

            # 5. Financements
            for source_id, montant in montants.items():
                if montant > 0:
                    FinancementOperation.objects.update_or_create(
                        operation=operation, source_financement_id=source_id,
                        defaults={'montant_attribue': montant, 'institution': actual_institution})
            FinancementOperation.objects.filter(operation=operation).exclude(
                source_financement_id__in=[s for s, m in montants.items() if m > 0]).delete()

            # 6. Hiérarchie : nouvelle tâche, et l'ancienne si l'opération a changé de tâche
            if differentiel != 0 or (ancienne_tache and ancienne_tache.id != instance_tache.id):
                update_hierarchy_recursive(instance_tache)
                if ancienne_tache and ancienne_tache.id != instance_tache.id:
                    update_hierarchy_recursive(ancienne_tache)

        dj_messages.success(request, "L'opération a été mise à jour avec succès.")
        return redirect(f'/taches/{instance_tache.id}/')

    except Exception as e:
        import traceback
        print(traceback.format_exc())
        dj_messages.error(request, f"Erreur technique : {e}")
        return redirect(retour_origine)


def update_hierarchy_recursive(entity):
    """
    Recalcule le montant total de l'entité en sommant ses opérations 
    et ses sous-tâches, puis propage le changement aux parents.
    """
    # 1. Somme des Opérations rattachées
    # Si 'operation_set' ne fonctionne pas, essayez de remplacer par le related_name défini dans votre modèle
    try:
        # Essai avec le related_name probable ou le set par défaut
        total_ops = entity.operation_set.aggregate(total=Sum('montant_total_source_financement'))['total'] or 0
    except AttributeError:
        # Si 'operation_set' est introuvable, essayez de filtrer directement sur la table Operation
        total_ops = Operation.objects.filter(tache=entity).aggregate(total=Sum('montant_total_source_financement'))['total'] or 0

    # 2. Somme des sous-tâches (via EntityHierachie)
    total_subs = EntityHierachie.objects.filter(m_sup_entity=entity).aggregate(
        total=Sum('m_sub_entity__montant_planifiee')
    )['total'] or 0

    # 3. Mise à jour de l'entité
    nouveau_total = Decimal(str(total_ops)) + Decimal(str(total_subs))
    entity.montant_planifiee = nouveau_total
    entity.save(update_fields=['montant_planifiee'])
    
    # 4. Remonter aux parents
    parents = EntityHierachie.objects.filter(m_sub_entity=entity)
    for rel in parents:
        update_hierarchy_recursive(rel.m_sup_entity)


def count_attente_operation(request):
    context = basis(request)
    actual_institution = context['actual_institution'].id
    perso = request.user.personnel.id

    attente = Operation.objects.filter(m_institution_id=actual_institution, etat="1").count()
    return JsonResponse({'attente': attente})


def activ_form(request,id):
    if request.method == "POST":

        formulaire=True
        institution=Institution.objects.get(id=int(id))
        institution.formulaire=formulaire

        institution.save()
        dj_messages.success(request,'Formulaire Active')
        return redirect('/configurations_admin/')


def add_sous_actualite(request):
    if request.method == "POST":

        institution = request.POST['institution']
        intitule = request.POST['intitule']
        description = request.POST['description']

        actualite= request.POST['actualite']
        photos = request.FILES['photos']
        documents = request.FILES['documents']
        photos = request.FILES.get('photos', None)
        documents = request.FILES.get('documents', None)
        sous_actualite = SousActualite.objects.create(institution_id = institution,actualite_id=actualite,intitule=intitule,description=description,photos=photos,documents=documents)
        sous_actualite.save()
        dj_messages.success(request,'sous-Actualite Ajoute Avec Succes')
        return redirect('/actualite/')


def delete_sous_actualite(request,id):
    sous_actualite=SousActualite.objects.get(id=int(id))
    sous_actualite.delete()
    dj_messages.success(request,'Sous-Actualite retiré Avec Succes!')
    return redirect('/actualite/')


def get_dataset(request, dataset_id):
    try:
        dataset = DataSet.objects.get(id=dataset_id)
        data = {
            'id': dataset.id,
            'content': dataset.m_formulaire,  # Adaptez cette ligne en fonction des attributs de votre modèle
        }
        return JsonResponse(data)
    except DataSet.DoesNotExist:
        return JsonResponse({'error': 'Dataset not found'}, status=404)


def edit_baniere_institution(request):
    baniere = request.POST['baniere']
    institution_id = request.POST.get('institution')
    if institution_id:

        institution = Institution.objects.get(id = institution_id)
        institution.baniere_id = baniere
        institution.save()
        dj_messages.success(request,'Baniere Associee Avec Succes!')
        return redirect('/institution/')


def actual(request,id):
    context = basis(request)
    actualite = Actualite.objects.filter(institution__baniere_id = id )
    baniere = Baniere.objects.get(id=int(id))

    context['actualite'] = actualite
    context['baniere'] = baniere
    sousactualite=SousActualite.objects.filter(institution__baniere_id = id)
    context['sousactualite'] = sousactualite
    template = "presentation_specific.html"
    return render(request, template, context)


def edit_sous_actualite(request,id):
    template ="edit_sous_actuality.html"
    context = basis(request)
    sous_actualite = SousActualite.objects.get(id = int(id))
    context['sous_actualite']=sous_actualite
    actualite = Actualite.objects.all()
    context['actualite'] = actualite
    institution = Institution.objects.all()
    context['institution'] = institution

    return render(request,template,context)


def update_sous_actuality(request,id):
    if request.method == "POST":
        intitule = request.POST['intitule']

        description = request.POST['description']
        institution = request.POST['institution']
        sous_actualite = SousActualite.objects.get(id = int(id))
        sous_actualite.intitule = intitule
        sous_actualite.description = description
        sous_actualite.institution_id = institution
        sous_actualite.save()
        dj_messages.success(request,'mise A Jour Effectuée')
        return redirect('/actualite/')


def edit_baniere(request,id):
    template = "edit_baniere.html"
    context = basis(request)
    baniere = Baniere.objects.get(id = int(id))
    context['baniere'] = baniere
    return render(request,template,context)


def edit_baniere_up(request, id):
    baniere = get_object_or_404(Baniere, id=int(id))

    if request.method == "POST":
        if request.FILES:
            # Vérifier si le logo existe avant de tenter de le supprimer
            if baniere.logo and os.path.exists(baniere.logo.path):
                try:
                    os.remove(baniere.logo.path)
                except FileNotFoundError:
                    # Journalisez l'erreur ou gérez-la selon vos besoins
                    dj_messages.error(request, "Le fichier logo existant n'a pas pu être supprimé.")

            # Mettre à jour le logo
            baniere.logo = request.FILES['logo']

        # Mettre à jour le nom
        baniere.nom = request.POST.get('nom', '')
        baniere.save()

        dj_messages.success(request, "Mise à jour réalisée avec succès !")
        return redirect('/institution/')

    return redirect('/institution/')


def delete_nature(request, id):


    try:
        nature = get_object_or_404(NatureOperation, id=int(id))
        nature.delete()
        dj_messages.success(request, 'Nature Retirée avec succès !')
        return JsonResponse({'message': 'Suppression réussie'}, status=200)

    except ValueError:
         
        return JsonResponse({'message': 'ID de ressource invalide.'}, status=400)
    
    return HttpResponse("Méthode non autorisée.", status=405)


def delete_categorie(request,id):
    categorie = CategorieOperation.objects.get(id=int(id))
    categorie.delete()
    dj_messages.success(request,'Categorie Retiré Avec Succes !')
    return redirect('/configurations_admin/')


def update_categorie(request,id):
    context=basis(request)
    template = "edit_categorie.html"
    categorie = CategorieOperation.objects.get(id=int(id))
    context['categorie']=categorie
    return render(request,template,context)


def edit_natures(request,id):
    context=basis(request)
    template = "edit_nature.html"
    nature = NatureOperation.objects.get(id=int(id))
    context['nature']=nature
    return render(request,template,context)


def edit_nature_up(request,id):

    if request.method == "POST":
        nom=request.POST['nom']
        nature = NatureOperation.objects.get(pk=int(id))
        nature.intitule=nom

        nature.save()

        dj_messages.success(request,'Mise A Jour Effectuée')
        return redirect('/configurations_admin/')


def edit_categorie_up(request,id):

    if request.method == "POST":
        nom = request.POST['nom']
        categorie = CategorieOperation.objects.get(pk=int(id))
        categorie.intitule=nom

        categorie.save()

        dj_messages.success(request,'Mise A Jour Effectuée')
        return redirect('/configurations_admin/')


def add_information_actualite(request,id):
    template = "add_informations.html"
    context=basis(request)
    actuality = Actualite.objects.get(pk=int(id))
    context['actuality'] = actuality
    rubrique = Rubrique.objects.all()
    context['rubrique'] = rubrique
    sous_rubrique = Sous_Rubrique.objects.all()
    context['sous_rubrique'] = sous_rubrique
    sous_actualite = SousActualite.objects.all()
    context['sous_actualite'] = sous_actualite
    return render(request,template,context)


def add_information_data(request, id):
    actualite = get_object_or_404(Actualite, pk=int(id))  # Utilisation de get_object_or_404 pour éviter des erreurs si l'actualite n'existe pas

    if request.method == "POST":
        # Récupérer les fichiers et les données du formulaire
        document = request.FILES.get('document', None)
        photo = request.FILES.get('photo', None)
        intitule = request.POST.get('intitule', '').strip()  # Utilisation de strip() pour enlever les espaces
        description = request.POST.get('description', '').strip()
        institution = request.POST.get('institution', '').strip()

        # Vous pouvez également vérifier si les champs requis sont remplis
        if not intitule or not description:
            dj_messages.error(request, 'L\'intitule et la description sont requis.')
            return redirect('/actualite/')  # Redirigez vers la même page ou une autre, si vous le souhaitez

        # Créer et sauvegarder une nouvelle instance de SousActualite
        sous_actualite = SousActualite(
            intitule=intitule,
            description=description,
            photos=photo if photo else None,
            documents=document if document else None,
            actualite=actualite,  # Utilisez l'objet actualite directement
            institution_id=institution
        )
        sous_actualite.save()

        dj_messages.success(request, 'Sous Actualité Sauvegardé')
        return redirect('/actualite/')

    # Si c'est une requête GET, vous pouvez renvoyer un formulaire (non inclus ici)
    return redirect('/actualite/')  # Optionnel, selon votre logique d'application


def get_dataset_accountable(request, id):
    try:
        dataset = get_object_or_404(DataSet, id=id)
        data = {
            'id': dataset.id,
            'content': dataset.m_formulaire,
        }
        return JsonResponse(data)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def load_data(request, structure_id, periode_id):
    try:
        champs = {f.name for f in DSet_DElt._meta.get_fields()}
        lignes = (DSet_DElt.objects
                  .filter(periode_id=periode_id, m_structure_id=structure_id, m_dataelement__isnull=False)
                  .order_by('m_dataelement_id', '-id'))
        if 'fichier_element' in champs:
            lignes = lignes.select_related('fichier_element')      # une seule requête, même avec des pièces jointes

        # Une seule valeur par élément : la saisie manuelle (comment vide) passe avant le cumul automatique,
        # puis la ligne la plus récente.
        retenues = {}
        for x in lignes:
            manuelle = not (x.comment or '').strip()
            deja = retenues.get(x.m_dataelement_id)
            if deja is None or (manuelle and not deja[1]):
                retenues[x.m_dataelement_id] = (x, manuelle)

        try:                                                         # application saisie_plus installée ?
            from saisie_plus.views import info_piece, peut_voir_piece
        except ImportError:
            info_piece = peut_voir_piece = None

        data_elements = []
        for x, _ in retenues.values():
            v = x.m_value
            if isinstance(v, float) and v.is_integer():
                v = int(v)                                   # 12.0 -> 12
            d = getattr(x, 'date_element', None)
            piece = getattr(x, 'fichier_element', None) if 'fichier_element' in champs else None
            data_elements.append({
                'id': x.m_dataelement_id,
                'content': v,                                # Number (oui/non = 1/0, choix = code, échelle = 1 à 5)
                'texte': getattr(x, 'texte_element', None),  # Text : texte, téléphone, GPS, heure, choix multiples « 1;3 »
                'date': d.isoformat() if d else None,        # Date : AAAA-MM-JJ
                'na': bool(getattr(x, 'est_na', False)),     # case « N/A » recochée au chargement
                'fichier': (info_piece(piece)                # File : {id, nom, taille, type, url, apercu}
                            if piece and info_piece and peut_voir_piece(request.user, piece) else None),
            })

        return JsonResponse({'data': data_elements, 'message': 'Data loaded successfully'}, status=200)

    except Exception as e:
        logger.exception("Erreur load_data")
        return JsonResponse({'error': 'Chargement impossible.'}, status=500)


def run_aggregation_engine(data_element_id, structure_id, periode_id):
    """
    Moteur d'agrégation OPERA+ (Logique DHIS2).
    Calcul les cumuls et les enregistre en base de données.
    """
    try:
        # 1. Récupération des objets
        source_de = DataElement.objects.get(id=data_element_id)
        periode_actuelle = PeriodeOk.objects.get(id=periode_id)
        
        # 2. Identification de la cible (Cumulative DE)
        target_de = DataElement.objects.filter(parent=source_de, define=True).first()
        if not target_de:
            return False, f"Aucun DataElement 'define=True' trouvé pour le parent {source_de.id}"

        if not target_de.periode_debut:
            return False, f"Période de début non configurée pour {target_de.m_name}"

        # 3. Calcul de la somme sur la fenêtre de temps
        queryset = DSet_DElt.objects.filter(
            m_dataelement=source_de,
            m_structure_id=structure_id,
            periode__numero_ordre__gte=target_de.periode_debut.numero_ordre,
            periode__numero_ordre__lte=periode_actuelle.numero_ordre
        )

        total = queryset.aggregate(s=Sum('m_value'))['s'] or 0

        # 4. Persistence (Update or Create)
        obj, created = DSet_DElt.objects.update_or_create(
            m_dataelement=target_de,
            periode=periode_actuelle,
            m_structure_id=structure_id,
            defaults={
                'm_value': int(total),
                'date_saisie': timezone.now().date(),
                'comment': f"Agrégation auto depuis {source_de.m_name}"
            }
        )
        return True, f"Succès : ID {obj.id}, Total {total}"

    except Exception as e:
        return False, str(e)


# Colonnes réellement présentes dans DSet_DElt (valeur_json est facultative)
_CHAMPS_DSET = None


def _champs_dset():
    global _CHAMPS_DSET
    if _CHAMPS_DSET is None:
        _CHAMPS_DSET = {f.name for f in DSet_DElt._meta.get_fields()} | {f.attname for f in DSet_DElt._meta.concrete_fields}
    return _CHAMPS_DSET


def _piece_autorisee(piece_id, user):
    try:
        from saisie_plus.models import PieceJointe
        from saisie_plus.views import peut_voir_piece
    except ImportError:
        return False
    p = PieceJointe.objects.filter(id=piece_id).first()
    return bool(p and peut_voir_piece(user, p))


def _pl(n, sing, plur=None):
    return f"{n} {sing if n <= 1 else (plur or sing + 's')}"


def _texte_recu(r):
    """« 9 valeurs enregistrées : 3 nouvelles, 5 modifiées, 1 inchangée · 2 pièces jointes · 0 ignorée »"""
    det = [x for x in (_pl(r['nouvelles'], 'nouvelle'), _pl(r['modifiees'], 'modifiée'), _pl(r.get('effacees', 0), 'effacée'), _pl(r['inchangees'], 'inchangée')) if not x.startswith('0 ')]
    t = _pl(r['ecrites'], 'valeur enregistrée', 'valeurs enregistrées') + (' : ' + ', '.join(det) if det else '')
    if r['na']:
        t += ' · ' + _pl(r['na'], 'non applicable', 'non applicables')
    if r['pieces']:
        t += ' · ' + _pl(r['pieces'], 'pièce jointe', 'pièces jointes')
    if r['indicateurs']:
        t += ' · ' + _pl(r['indicateurs'], 'indicateur', 'indicateurs')
    t += ' · ' + _pl(len(r['ignorees']), 'ignorée', 'ignorées')
    return t


def save_value(request):
    if request.method != "POST":
        return redirect(request.META.get('HTTP_REFERER', '/'))

    ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'   # page de saisie (enregistrement sans rechargement)
    context = basis(request)

    try:
        dataset_id = int(request.POST.get("dSv_id", 0))
        r_dataset = get_object_or_404(DataSet, id=dataset_id)
        r_period1 = request.POST.get("period1_saisie")
        r_period2 = request.POST.get("period2_saisie")
        structure_id = int(request.POST.get('struc_selec', 0))
        if not r_period2 or not structure_id:
            raise ValeurInvalide("Choisissez l'unité et la période avant d'enregistrer.")

        with db_transaction.atomic():
            # 1. Entité parente (une par enregistrement : sert d'historique)
            entity = DataSetValue.objects.create(
                m_dataset=r_dataset,
                m_user=request.user.personnel,
                m_period_value=r_period1,
                m_sub_period_value=r_period2,
            )

            # reçu d'enregistrement : ce qui a VRAIMENT été écrit en base
            recu = {'ecrites': 0, 'nouvelles': 0, 'modifiees': 0, 'inchangees': 0, 'effacees': 0, 'na': 0, 'pieces': 0,
                    'indicateurs': 0, 'ignorees': [], 'avertissements': []}
            # 2. Indicateurs (inchangé)
            # Fiche d'un JALON (lien « Remplir » du jalon : ?jalon=<id>) ou fiche de la TÂCHE
            jalon_id = request.POST.get('jalon_id') or ''
            if not jalon_id:                                    # formulaire ouvert depuis le lien du jalon
                from urllib.parse import urlparse, parse_qs
                jalon_id = (parse_qs(urlparse(request.META.get('HTTP_REFERER', '')).query).get('jalon') or [''])[0]
            fiche_jalon = (DataSetJalon.objects.filter(
                jalon_id=int(jalon_id), dataset_id=dataset_id,
                jalon__operation_id=request.POST.get('operation_id') or 0,
                jalon__operation__m_institution=context.get('actual_institution')).first()
                if str(jalon_id).isdigit() else None)
            if fiche_jalon:
                fiche_jalon.count_write += 1
                fiche_jalon.statut = StatutDataSet.BROUILLON
                fiche_jalon.date_creation = timezone.now()
                fiche_jalon.save(update_fields=['count_write', 'statut', 'date_creation'])
            else:
                updt_datasetop = DataSetOperation.objects.filter(
                    dataset_id=dataset_id,
                    operation_id=request.POST.get('operation_id'),
                ).first()
                if updt_datasetop:
                    updt_datasetop.count_write += 1
                    updt_datasetop.statut = "BROUILLON"
                    updt_datasetop.date_creation = datetime.datetime.now()
                    updt_datasetop.save()


            indicator_values = json.loads(request.POST.get('indicator-values', '{}') or '{}')
            for i_id in json.loads(request.POST.get('indicator-ids', '[]') or '[]'):
                val = indicator_values.get(str(i_id))
                if val is not None:
                    recu['indicateurs'] += 1
                    IndicateurValeur.objects.update_or_create(
                        indicateur_id=i_id,
                        periode_ok_id=r_period2,
                        structure_id=structure_id,
                        institution_id=context['actual_institution'].id,
                        defaults={'valeur': val, 'type_donnee': "valeur_form", 'date_saisie': timezone.now()}
                    )

            # 3. Data elements : rangés selon leur nature, normalisés, contrôlés
            element_values = json.loads(request.POST.get('elementsArea', '[]') or '[]')
            ids = [e.get('id') for e in element_values if e.get('id')]
            elements = {str(d.id): d for d in DataElement.objects.filter(id__in=ids)}   # 1 requête au lieu d'une par élément
            erreurs, a_calculer = [], []
            colonnes_valeur = [c for c in ('m_value', 'texte_element', 'date_element', 'fichier_element_id', 'valeur_json', 'est_na') if c in _champs_dset()]
            existants = {x.m_dataelement_id: x for x in DSet_DElt.objects.filter(
                periode_id=r_period2, m_structure_id=structure_id, comment__isnull=True,
                m_dataelement_id__in=[int(i) for i in ids if str(i).isdigit()])}

            for element in element_values:
                e_id, e_val = str(element.get('id') or ''), element.get('value')
                data_element = elements.get(e_id)
                if e_val is None:
                    continue
                if not data_element:
                    recu['ignorees'].append({'id': e_id, 'nom': f'Élément #{e_id}', 'raison': "élément de données introuvable (supprimé ?)"})
                    continue
                na = request.POST.get(f'op_na_D0elt{e_id}') == '1'      # case « N/A » cochée à la saisie
                try:
                    champs = normaliser(data_element.m_value_type, element.get('type', ''), e_val, na)
                except ValeurInvalide as err:
                    erreurs.append(f"{data_element.m_name} : {err}")
                    continue

                pj = champs.get('fichier_element_id')
                if pj and not _piece_autorisee(pj, request.user):   # on ne rattache que ses propres pièces jointes
                    erreurs.append(f"{data_element.m_name} : pièce jointe introuvable, renvoyez le fichier")
                    continue
                if 'fichier_element_id' in champs and 'fichier_element_id' not in _champs_dset():
                    # Colonne fichier_element pas encore ajoutée à DSet_DElt : on ne perd pas la pièce jointe,
                    # son identifiant est rangé dans texte_element (la page de saisie sait le relire).
                    logger.warning("DSet_DElt.fichier_element absent : pièce jointe %s rangée dans texte_element", champs['fichier_element_id'])
                    pj_id = champs.pop('fichier_element_id')
                    champs['texte_element'] = str(pj_id) if pj_id else None
                    if pj_id:
                        recu['pieces'] += 1
                        recu['avertissements'].append(f"{data_element.m_name} : pièce jointe rangée provisoirement en texte (colonne fichier_element à ajouter)")
                perdus = [k for k in champs if k not in _champs_dset() and k in ('m_value', 'texte_element', 'date_element', 'fichier_element_id') and champs[k] not in (None, '')]
                champs = {k: v for k, v in champs.items() if k in _champs_dset()}
                if perdus and not any(champs.get(k) not in (None, '', False) for k in colonnes_valeur):
                    recu['ignorees'].append({'id': e_id, 'nom': data_element.m_name, 'raison': f"colonne {perdus[0]} absente de la base"})
                    continue
                ex = existants.get(data_element.id)
                vide = not any(champs.get(k) not in (None, '', False) for k in colonnes_valeur)
                if vide and ex is None:
                    continue                                      # rien en base, rien à écrire : pas de ligne vide
                if vide:
                    champs.update({k: (False if k == 'est_na' else None) for k in colonnes_valeur})   # on efface tout, y compris un ancien identifiant rangé en texte
                    if any(getattr(ex, k, None) not in (None, '', False) for k in colonnes_valeur):
                        recu['effacees'] += 1                     # champ vidé par l'agent (ex. pièce jointe retirée)
                    else:
                        recu['inchangees'] += 1
                elif ex is None:
                    recu['nouvelles'] += 1
                elif any(getattr(ex, k, None) != champs.get(k, getattr(ex, k, None)) for k in colonnes_valeur):
                    recu['modifiees'] += 1
                else:
                    recu['inchangees'] += 1
                recu['ecrites'] += 1
                recu['na'] += 1 if champs.get('est_na') else 0
                recu['pieces'] += 1 if champs.get('fichier_element_id') else 0
                DSet_DElt.objects.update_or_create(
                    periode_id=r_period2,
                    m_structure_id=structure_id,
                    m_dataelement=data_element,
                    comment__isnull=True,                 # saisie manuelle (les cumuls automatiques ont un commentaire)
                    defaults={**champs, 'm_dataset_value': entity, 'date_saisie': timezone.now(),
                              'comment': None},          # jamais '' : sinon la ligne n'est plus retrouvée et un doublon naît à chaque enregistrement
                )
                if (data_element.m_value_type or 'Number') == 'Number' and 'fichier_element_id' not in champs:
                    a_calculer.append(data_element.id)

            if erreurs:                                   # tout ou rien : l'agent corrige puis renvoie
                raise ValeurInvalide(' ; '.join(erreurs))

            # 4. Calculs analytiques APRÈS l'écriture en base, seulement pour les nombres
            db_transaction.on_commit(lambda ids=tuple(a_calculer): [
                trigger_analytics_calculation.delay(i, structure_id, r_period2) for i in ids
            ])

        recu['heure'] = timezone.localtime().strftime('%H:%M')
        msg = _texte_recu(recu)
        if ajax:
            return JsonResponse({'ok': True, 'message': msg, 'recu': recu})
        dj_messages.success(request, msg)
        for x in recu['ignorees']:
            dj_messages.warning(request, f"Non enregistré : {x['nom']} ({x['raison']})")

    except ValeurInvalide as e:                           # erreur de saisie : message clair pour l'agent
        if ajax:
            return JsonResponse({'ok': False, 'error': str(e)}, status=400)
        dj_messages.error(request, str(e))
    except Exception as e:                                # erreur technique : détail dans les logs
        logger.exception("Erreur lors de la sauvegarde")
        if ajax:
            return JsonResponse({'ok': False, 'error': "Erreur du serveur pendant l'enregistrement. Réessayez ; si cela persiste, prévenez l'administrateur."}, status=500)
        dj_messages.error(request, f"Une erreur est survenue : {e}")

    return redirect(request.META.get('HTTP_REFERER', '/'))


def add_periode(request):
    if request.method == "POST":
        try:
            nom = request.POST['nom']
            annee = request.POST['annee']
            periode = request.POST['periodicite']
            numero = request.POST['numero']
            nicename = request.POST.get('nicename')
            # Vérifiez si tous les champs sont remplis
            if not all([nom, annee, periode, numero]):
                dj_messages.error(request, 'Renseignez tous les champs obligatoires.')
                return redirect('/configurations_admin/')

            # Créez l'objet
            save_data = PeriodeOk.objects.create(
                nom=nom,
                annee=annee,
                numero_ordre=numero,
                periodicite_id=periode,
                nicename = nicename,
                date_debut = request.POST.get('date_debut') or None,
                date_fin = request.POST.get('date_fin') or None,

            )

            dj_messages.success(request, 'Période renseignée avec succès!')

        except Exception as e:
            dj_messages.error(request, f'Erreur lors de l\'ajout de la période: {str(e)}')
            return redirect('/configurations_admin/')

    return redirect('/configurations_admin/')


def delete_periode(request,id):
    periodeok = PeriodeOk.objects.get(id=int(id))
    periodeok.delete()
    dj_messages.success(request,'Periode Retiré Avec Succes!')
    return redirect('/configurations_admin/')


def invoice_district(request):
    inherited_structures = []  # Initialiser la liste pour éviter les erreurs si la méthode n'est pas POST

    if request.method == "POST":
        periode = request.POST['period']
        structure_id = request.POST['structure']

        # Récupérer la structure sélectionnée
        selected_structure = Structure.objects.get(id=structure_id)

        # Récupérer les structures qui héritent de la structure sélectionnée
        inherited_structures = selected_structure.children.all()  # Cela récupère toutes les structures enfants

        # Fetch DSet_DElt data (modify to filter if needed)
        indicateur_valeur = IndicateurValeur.objects.filter(periode_ok_id=periode, structure_id=structure_id)

        # Generate a random invoice number
        invoice_number = random.randint(100000, 999999)  # Change the range as needed

        # Prepare context
        context = basis(request)  # Assurez-vous que cette fonction est définie ailleurs
        context.update({
            'indicateur_valeur': indicateur_valeur,
            'invoice_number': invoice_number,  # Add the random invoice number to the context
            'periode': periode,
            'structure': Structure.objects.all(),  # Pass all structures for the dropdown
            'inherited_structures': inherited_structures,  # Add inherited structures to context
        })

        template_path = "invoices_district.html"  # Assuming template path is a string

        try:
            template = get_template(template_path)
        except TemplateDoesNotExist:
            print(f"Error: Template '{template_path}' not found.")
            return None  # Handle missing template gracefully

        # Render the template with the context
        html = template.render(context)

        # Create a BytesIO object to hold the PDF content
        result = io.BytesIO()

        # Convert HTML to PDF using pisaDocument
        try:
            pdf = pisa.pisaDocument(io.BytesIO(html.encode("ISO-8859-1")), result)
            if not pdf.err:
                return HttpResponse(result.getvalue(), content_type='application/pdf')
        except Exception as e:
            print(f"Error generating PDF: {e}")  # Log the error for debugging
            return None  # Handle PDF generation errors

    return None  # If no errors occur but no PDF is generated


def search_period_id(request, id):
    # 1. Récupérer le dataset actuel
    dataset = get_object_or_404(DataSet, id=id)
    selected_annee = request.GET.get('annee')
    
    if not selected_annee or not dataset.periodicite:
        return JsonResponse([], safe=False)

    # 2. Filtrer les PeriodeOk :
    # - Qui appartiennent à la même Periode que le dataset
    # - Qui correspondent à l'année choisie
    periodes_ok = PeriodeOk.objects.filter(
        periodicite=dataset.periodicite,
        annee=selected_annee
    ).values('id', 'nom')
    
    return JsonResponse(list(periodes_ok), safe=False)


def checkout(request, slug):
    package = Package.objects.get(slug=slug)
    mode_paiement = ModePaiement.objects.all()
    context = {
    'package':package,
    'mode_paiement':mode_paiement
    }
    template ="checkout.html"
    return render(request, template, context)


def add_nature_indicateur(request):
    if request.method == 'POST':
        try:
            libelle = request.POST['libelle']
            save_nature = NatureIndicateur.objects.create(libelle=libelle)
            save_nature.save()
            dj_messages.success(request,'Enregistrement Reussi')
            return redirect('/evaluer/0/')
        except Exception as e:
            dj_messages.error(request,'Une Erreur est survenue')
            return redirect('/evaluer/0/')
    return redirect(request.META.get('HTTP_REFERER','/'))


def data_sets_duplicate(request, id):
    try:
        # Retrieve the original dataset
        instance_dataset = DataSet.objects.get(id=int(id))

        # Create a new instance with the same field values
        save_duplicate = DataSet(
            # Assuming you want to copy all non-ID fields
            m_name=instance_dataset.l,          # Example field

            # Add other fields here
        )

        # Save the duplicated instance
        save_duplicate.save()

        dj_messages.success(request, 'Duplication réussie')  # Success message
        return redirect(request.META.get('HTTP_REFERER', '/'))

    except DataSet.DoesNotExist:
        dj_messages.error(request, 'Le jeu de données demandé n\'existe pas.')
        # print(f'Dataset with id {id} does not exist.')
    except Exception as e:
        dj_messages.error(request, f'une erreur est survenue: {e}')
        # print(f'Error occurred: {e}')

    return redirect(request.META.get('HTTP_REFERER', '/'))


@require_POST
def delete_selected_operations(request):
    if request.method == 'POST':
        try:
            # Validate IDs (example using try-except)
            selected_ids = []
            for operation_id in request.POST.getlist('selected_id'):
                try:
                    int(operation_id)  # Check if ID is an integer
                    selected_ids.append(int(operation_id))
                except ValueError:
                    dj_messages.warning(request, 'Une erreur est survenue : ID invalide.')
                    return redirect(request.META.get('HTTP_REFERER', '/'))

            # Confirm deletion (example using JavaScript)
            if not selected_ids:
                dj_messages.warning(request, 'Aucune opération sélectionnée.')
                return redirect(request.META.get('HTTP_REFERER', '/'))
            # ... (implement confirmation using JavaScript, if desired)

            Operation.objects.filter(pk__in=selected_ids).delete()
            dj_messages.success(request, 'Suppression réussie.')
        except Exception as e:
            dj_messages.error(request, f'Une erreur est survenue : {e}')
    return redirect(request.META.get('HTTP_REFERER', '/'))


def view_reult(request, id):
    context = basis(request)  # Assurez-vous que cette fonction existe et est correcte.
    indicateur = get_object_or_404(Indicateur, id=int(id))
    template = 'view_result.html'

    # Utilisez 'aggregate' correctement pour calculer la somme
    indicateur_calcul = IndicateurValeur.objects.filter(indicateur_id=indicateur,type_donnee='valeur_form').aggregate(total_valeur=Sum('valeur'))

    # Access the correct key 'total_valeur'
    total = indicateur_calcul['total_valeur'] if indicateur_calcul['total_valeur'] is not None else 0

    # Mettre à jour le contexte
    context['indicateur'] = indicateur
    context['total'] = total
    return render(request, template, context)


@csrf_exempt  # Note: À utiliser avec précaution; vérifiez que vous utilisez le CSRF token dans vos requêtes AJAX pour la sécurité
def toggle_public(request):
    if request.method == 'POST':
        actualite_id = request.POST.get('id')
        is_public = request.POST.get('is_public') == 'true'  # Convertir la chaîne en booléen

        try:
            actualite = Actualite.objects.get(id=actualite_id)
            actualite.is_public = is_public
            actualite.save()
            response_data = {'success': True}
        except Actualite.DoesNotExist:
            response_data = {'success': False, 'error': 'Actualité introuvable'}

        return JsonResponse(response_data)


def delete_institution(request, id):
    context = basis(request)
    actual_institution_id = context['actual_institution'].id

    # Vérifie si le personnel est associé à l'institution actuelle
    # personnel = Personnel.objects.filter(actual_institution=actual_institution_id)

    # if personnel.exists():
    #     messages.info(request, 'Vous ne pouvez pas supprimer directement cette institution car vous y êtes associé.')
    # else:
    institution = get_object_or_404(Institution, id=int(id))
    institution.delete()
    dj_messages.success(request, 'Suppression réussie.')

    return redirect(request.META.get('HTTP_REFERER', '/'))


def dataset_load(request,operation_id, id):
    context = basis(request)  # Supposons que cette fonction setup le contexte de base
    template = 'load_dataset.html'

    # Récupérer l'opération par ID
    dataset = get_object_or_404(DataSet, id=int(id))  # Utilisation de get_object_or_404 pour gérer les erreurs
    operation = Operation.objects.get(id=int(operation_id))
    operations = Operation.objects.all()
    context['operation'] = operation

    context['dataset'] = dataset
    all_operation_dataset = operation.dataset.all()
    context['operations'] =operations
    context['all_operation_dataset'] = all_operation_dataset

    # Récupérer la période et la structure associées à l'opération
    context['periode'] = operation.periode_ok
    context['structure'] = operation.structure

    # Récupérer toutes les périodes et structures si nécessaire
    periode_ok = PeriodeOk.objects.all() # (si voulue)
    structure_s = Structure.objects.all() # (si voulue)
    context['periode_ok'] = periode_ok
    context['structure_s'] = structure_s
    return render(request, template, context)


def loaddata_set(request,id,operation_id):
    context = basis(request)  # Supposons que cette fonction setup le contexte de base
    template = 'load_accountable.html'

    # Récupérer l'opération par ID
    dataset = get_object_or_404(DataSet, id=int(id))  # Utilisation de get_object_or_404 pour gérer les erreurs
    operation = Operation.objects.get(id=int(operation_id))
    operations = Operation.objects.all()
    context['operation'] = operation

    context['dataset'] = dataset
    all_operation_dataset = operation.dataset.all()
    context['operations'] =operations
    context['all_operation_dataset'] = all_operation_dataset

    # Récupérer la période et la structure associées à l'opération
    context['periode'] = operation.periode_ok
    context['structure'] = operation.structure

    # Récupérer toutes les périodes et structures si nécessaire
    periode_ok = PeriodeOk.objects.all() # (si voulue)
    structure_s = Structure.objects.all() # (si voulue)
    context['periode_ok'] = periode_ok
    context['structure_s'] = structure_s
    return render(request, template, context)


def calendar(request):
    template ='calendar.html'
    context=basis(request)
    return render(request,template,context)


def get_operations(request):
    # Récupérer les opérations avec le nom du personnel grâce à select_related
    operations = Operation.objects.select_related('personnel').values(
        'nom',
        'date_echeance',
        'personnel__nom'  # Assuming 'nom' is the field for the personnel's name
    )

    operations_list = list(operations)

    # A ce stade, chaque operation contiendra le nom du personnel sous la clé 'personnel__nom'
    for operation in operations_list:
        operation['nom_personne'] = operation.pop('personnel__nom')  # Récupérer le nom du personnel et le remplacer sous une nouvelle clé

    return JsonResponse(operations_list, safe=False)


def file_duplik(request, id):
  
    template = 'operations_clone.html'
    context = basis(request)
    actual_institution = context['actual_institution']
    context = basis(request)
    operation = get_object_or_404(Operation, id=int(id))
    context['operation'] = operation

    # Retrieve all datasets
    datasets = DataSet.objects.filter(m_institution=actual_institution)
    context['datasets'] = datasets
    periode_ok = PeriodeOk.objects.distinct('annee','nom')
    context['periode_ok'] =periode_ok
    structure= Structure.objects.filter(institution=actual_institution)

    personne = Personnel.objects.filter(actual_institution=actual_institution)
    context['personne'] = personne
    # Retrieve datasets associated with the operation
    operation_dataset = operation.dataset.all()
    context['operation_dataset'] = operation_dataset
    context['structure'] = structure
    dataset_None_operation = datasets.exclude(id__in=operation_dataset.values_list('id',flat=True))
    context['dataset_None_operation'] = dataset_None_operation
    nature = NatureOperation.objects.all()
    context['nature'] = nature
    categorie_operation = CategorieOperation.objects.filter(institution=context['actual_institution'])
    context['categorie_operation'] = categorie_operation
    maintenant = timezone.now().date()
    operations_delay = Operation.objects.filter(
    date_echeance__lt = maintenant, 
      m_institution = actual_institution,
    etat = 0
    ).count()
    context['operations_delay'] = operations_delay


    # ✅ TOUTES les EntityType tâches de l'institution + leurs Entity
    task_entity_types = EntityType.objects.filter(
        is_tache=True,
        insitutionentities__m_institution=actual_institution  # Jointure
    ).distinct()
    
    # Toutes les Entity liées à ces EntityType tâches
    task_entities = Entity.objects.filter(
        m_type_entity__in=task_entity_types
    ).select_related('m_type_entity')  

    context['task_entity_types'] = task_entity_types
    context['task_entities'] = task_entities
    # 1. Récupérer TOUTES les sources de financement disponibles
    # On filtre généralement par institution si tes sources sont spécifiques
    toutes_les_sources = SourceFinancement.objects.filter(institution = actual_institution) 

    # 2. Récupérer les montants déjà saisis pour cette opération spécifique
    financements_existants = FinancementOperation.objects.filter(operation=operation)
    
    # 3. Créer un dictionnaire pour mapper {id_source: montant_attribue}
    # On utilise 'montant_attribue' car c'est le nom dans ta base de données
    dict_finances = {f.source_financement_id: f.montant_attribue for f in financements_existants}

    # 4. Construire une liste hybride pour le template
    finances_globales = []
    for source in toutes_les_sources:
        finances_globales.append({
            'id': source.id,
            'nom': source.nom, 
            'montant': dict_finances.get(source.id, 0), 
            'is_linked': source.id in dict_finances
        })

    context['finances_globales'] = finances_globales


    return render(request,template,context)


def grub_form(request,id):
    dataset = DataSet.objects.get(id=id)
    context=basis(request)
    structure = Structure.objects.filter(parent=None,institution=context['actual_institution'])
    periode_ok=PeriodeOk.objects.distinct('annee')
    context['dataset'] = dataset
    context['structure'] = structure
    context['periode_ok']=periode_ok
    all_dataset = DataSet.objects.filter(m_institution = context['actual_institution'])
    context['all_dataset'] = all_dataset
    context['sub_structures'] = {s.id: Structure.objects.filter(parent=s) for s in structure}
    template ='grub.html'
    return render(request,template,context)


def gantt_planification(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if not actual_institution:
        return redirect('/no_institution/')

    operations = (
        Operation.objects
        .filter(m_institution=actual_institution, statut=0)
        .values(
            'id',

            'nom',
            'date_debut',
            'date_echeance',
            'date_creation',
            'priorite',

            'personnel__nom',
            'personnel__prenom',

            'accountable__nom',
            'accountable__prenom',

            'consulted__nom',
            'consulted__prenom',

            'informed__nom',
            'informed__prenom',
            'frequence',
            'tache__m_nom',
            
        )
    )

    operation_list = []

    for op in operations:
        operation_list.append({
            'id': op['id'],
            'nom': op['nom'],
            'tache': op['tache__m_nom'] or "Sans Tâche",
           
            'date_debut': (op['date_debut'] or op['date_creation']).isoformat(),
            'date_echeance': op['date_echeance'].isoformat() if op['date_echeance'] else None,
            'priorite': op['priorite'],

            'personnel': f"{op['personnel__prenom']} {op['personnel__nom']}" if op['personnel__nom'] else "—",
            'accountable': f"{op['accountable__prenom']} {op['accountable__nom']}" if op['accountable__nom'] else "—",
            'consulted': f"{op['consulted__prenom']} {op['consulted__nom']}" if op['consulted__nom'] else "—",
            'informed': f"{op['informed__prenom']} {op['informed__nom']}" if op['informed__nom'] else "—",
        })

    return JsonResponse(operation_list, safe=False)


def gantt(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if not actual_institution:
        return redirect('/no_institution/')
    
    maintenant = timezone.now()

    # On utilise .update() pour ajouter plusieurs valeurs d'un coup sans effacer l'existant
    context.update({
        'operation': Operation.objects.filter(m_institution=actual_institution, etat=2).count(),
        'operation_en_cours': Operation.objects.filter(m_institution=actual_institution, etat=1).count(),
        'total_operations': Operation.objects.filter(m_institution=actual_institution).count(),
       
    })

    template = 'gantt.html'
    return render(request, template, context)


def line_delete_structure(request, id):
    # 1. Récupération de l'objet
    structure = get_object_or_404(Structure, id=int(id))
    
    # 2. Vérification des relations avec les autres entités métiers
    # On exclut Structure d'ici pour traiter son arborescence proprement après
    models_to_check = [Operation, IndicateurValeur]
    can_delete = True

    for model in models_to_check:
        if model.objects.filter(structure=structure).exists():
            can_delete = False
            break

    # 3. Vérification de l'arborescence (Si la structure est le PARENT d'autres sous-structures)
 
    if can_delete:
        has_children = Structure.objects.filter(parent=structure).exists()
        if has_children:
            can_delete = False
            dj_messages.error(
                request, 
                f"'{structure.nom}' ne peut pas être supprimée car elle est le parent d'autres sous-structures."
            )
            return redirect(request.META.get('HTTP_REFERER', '/'))

    # 4. Action de suppression ou message d'erreur général
    if can_delete:
        nom_structure = structure.nom  # Sauvegarde du nom avant suppression
        structure.delete()
        dj_messages.success(request, f"La structure '{nom_structure}' a été supprimée avec succès.")
    else:
        dj_messages.error(
            request, 
            f"Impossible de supprimer '{structure.nom}' : elle est liée à des opérations ou des valeurs d'indicateurs."
        )

    return redirect(request.META.get('HTTP_REFERER', '/'))


def forms_data(request):
    context=basis(request)
    actual_institution=context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    dataset = DataSet.objects.filter(m_institution=actual_institution)
    context['dataset'] = dataset
    indicateurs = Indicateur.objects.filter(m_institution = actual_institution)
    context['indicateurs'] = indicateurs
    periode = PeriodeOk.objects.all()
    structure = Structure.objects.all()
    context['periode'] = periode
    context['structure'] = structure
    template ='forms_data.html'
    return render(request,template,context)


def delete_indicateur(request, id):
    try:
        indicateur = Indicateur.objects.get(id=int(id))

        # Check for links to other entities for each model
        all_models = [DataSet]  # List of models to check against

        # Initialize a flag to check if the indicateur can be deleted
        can_delete = True

        for model in all_models:
            if model.objects.filter(m_indicateurs=indicateur).exists():
                can_delete = False
                break  # Exit the loop as we found a related entity

        if can_delete:
            indicateur.delete()
            dj_messages.success(request, 'Suppression réussie')
        else:
            dj_messages.info(request, 'Désolé, vous ne pouvez pas supprimer cet indicateur car il est lié à une entité')

    except Indicateur.DoesNotExist:
        dj_messages.warning(request, 'L\'indicateur demandé n\'existe pas')

    return redirect(request.META.get('HTTP_REFERER', '/'))


def Associer_groupe_indicateur(request,id):
    context=basis(request)
    template ='groupe_indicateur.html'
    actual_institution = context['actual_institution']
    groupe_indicateur = Indicateur.objects.get(id=int(id))
    groupe_indicateur_not_exists = groupe_indicateur.groupe_indicateur.all()
    indicateur = Indicateur.objects.filter(m_institution=actual_institution)
    unlinked_indicateur = indicateur.exclude(id__in=groupe_indicateur_not_exists.values_list('id', flat=True))
    context['unlinked_indicateur'] = unlinked_indicateur

    context['groupe_indicateur'] = groupe_indicateur
    context['groupe_indicateur_not_exists'] = groupe_indicateur_not_exists
    return render(request,template,context)


def duplicate_dataset(request, id):
    context = basis(request)
    data_set = DataSet.objects.get(id=id)
    context['data_set'] = data_set

    # Récupérer toutes les structures de l'institution actuelle
    all_structures = Structure.objects.filter(institution_id=context["actual_institution"])
    context['all_structures'] = all_structures

    # Récupérer les structures liées au DataSet
    linked_structures = data_set.m_structures.all()
    context['linked_structures'] = linked_structures

    # Récupérer les structures non liées
    unlinked_structures = all_structures.exclude(id__in=linked_structures.values_list('id', flat=True))
    context['unlinked_structures'] = unlinked_structures

    element_donnee = data_set.m_dataelements.all()
    context['element_donnee'] = element_donnee

    # Récupérer les indicateurs de l'institution actuelle
    indicateurs = Indicateur.objects.filter(m_institution=context["actual_institution"])
    context['indicateurs'] = indicateurs

    # Récupérer les éléments de données
    dataelts = DataElement.objects.filter(m_institution=context["actual_institution"])
    context['dataelts']=dataelts
     # Récupérer les éléments de donneequi n'appartiennent pas aux datasets
    unlinked_element = dataelts.exclude(id__in=element_donnee.values_list('id',flat=True))
    context['unlinked_element']=unlinked_element
    valeur_indicateur = data_set.m_indicateurs.all()
    context['valeur_indicateur'] = valeur_indicateur
    unlinked_indicateur = indicateurs.exclude(id__in=valeur_indicateur.values_list('id', flat=True))
    context['unlinked_indicateur'] = unlinked_indicateur
    context["menu"] = "h"

    if id != 0:
        dataset = DataSet.objects.get(id=int(id))
        context["dataset"] = dataset

    template = "data_sets_duplicate.html"
    return render(request, template, context)


def duplicate_form(request):
    context = basis(request)

    if request.method == "POST":
        form_name = request.POST.get('form_name')
        elements = request.POST.getlist('element')
        indicateurs = request.POST.getlist('indicateur')
        dataset=request.POST['dataset']

        # Récupération de l'institution actuelle depuis le contexte
        actual_institution = context['actual_institution'].id
        role = request.POST.getlist('role')
        structure = request.POST.getlist('structure')

        # Création d'une nouvelle instance de DataSet
        dS = DataSet.objects.create(m_formulaire=dataset,m_name=form_name, m_institution_id=actual_institution)

        # Établissement des relations avec les éléments, indicateurs, rôles et structures
        dS.m_indicateurs.set(indicateurs)
        dS.m_dataelements.set(elements)
        dS.m_roles.set(role)
        dS.m_structures.set(structure)

        # Sauvegarde de l'objet DataSet avec ses relations
        dS.save()
        dj_messages.success(request,'Duplication Reussie')

        # Redirection vers une URL définie
        return redirect('/configurations_admin/')  # Remplacez 'response_url' par une URL ou un nom d'URL réel


def add_groupe_structure(request):
    if request.method == 'POST':
        try:

            groupe= request.POST['groupe_structure']
            structure = request.POST.getlist('structure')

            save_groupe_structure = GroupeStructure.objects.create(
                nom =groupe
            )
            save_groupe_structure.save()
            for structures in structure:
                save_groupe_structure.structure.add(structures)
            dj_messages.success(request,'Enregistrement Reussie')
            return redirect(request.META.get('HTTP_REFERER','/'))
        except Exception as e:
            dj_messages.error(request, f'Erreur Survenue: {e}')
    return redirect(request.META.get('HTTP_REFERER','/'))


def data_element_group(request):
    template ='group_dataelement.html'
    context=basis(request)
    actual_institution = context['actual_institution']
    data_element = DataElement.objects.filter(m_institution = actual_institution)
    context['data_element'] = data_element
    save_groupe_dataelement = GroupeElement.objects.all()
    context['save_groupe_dataelement']=save_groupe_dataelement
    return render(request,template,context)


def add_groupe_dataelement(request):
    if request.method == 'POST':
        try:
            nom = request.POST['nom']

            save_groupe_dataelement = GroupeElement.objects.create(
                nom=nom
            )
            save_groupe_dataelement.save()
            dj_messages.success(request,'Enregistrement Reussi')
            return redirect(request.META.get('HTTP_REFERER','/'))
        except Exception as e:
            dj_messages.error(request,f'Erreur Survenue:{e}')
    return redirect(request.META.get('HTTP_REFERER','/'))


def add_all_group(request):
    if request.method == 'POST':
        try:
            dataelement_ids = request.POST.getlist('dataelement')  # Adjusted to handle list correctly
            groupe_name = request.POST.get('nom', '').strip()  # Use get to avoid KeyError

            if not groupe_name:
                dj_messages.error(request, 'Group name cannot be empty.')  # Handle empty group name
                return JsonResponse({'status': 'error', 'message': 'Group name cannot be empty.'}, status=400)

            # Create a new group
            save_groupe_data_element = GroupeElement.objects.create(nom=groupe_name)

            # Iterate over provided data elements' IDs and add them to the group
            for element_id in dataelement_ids:
                try:
                    instance_dataelement = DataElement.objects.get(id=int(element_id))  # Retrieve the DataElement instance
                    save_groupe_data_element.element.add(instance_dataelement)  # Add instance to the group
                except DataElement.DoesNotExist:
                    dj_messages.error(request, f'DataElement with ID {element_id} does not exist.')  # Log missing elements

            dj_messages.success(request, 'Enregistrement Réussi')  # Success message
            # return JsonResponse({'status': 'success', 'dataelement': dataelement_ids})

        except Exception as e:
            dj_messages.error(request, f'Erreur Survenue: {e}')  # Display error message
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)  # Return error response
        return redirect(request.META.get('HTTP_REFERER','/'))


def list_element(request,id):
    context = basis(request)
    actual_institution = context['actual_institution']
    groupe = GroupeElement.objects.get(id=int(id))
    dataelement = DataElement.objects.filter(m_institution=actual_institution)
    context['dataelement'] = dataelement
    context['groupe'] = groupe
    list_all_element_linked = groupe.element.all()
    context['list_all_element_linked'] = list_all_element_linked


    un_linked_data_element = dataelement.exclude(id__in=list_all_element_linked.values_list('id', flat=True))
    context['un_linked_data_element'] = un_linked_data_element
    template ='list_all_element_group.html'

    return render(request,template,context)


def add_all_group_indicateur(request):
    if request.method == 'POST':
        try:
            nom = request.POST['nom']
            indicateur = request.POST.getlist('indicateur')

            save_groupe_indicateur = GroupeIndicateur.objects.create(libelle=nom)
            save_groupe_indicateur.save()
            for indicateurs in indicateur:
                indicator = Indicateur.objects.get(id=int(indicateurs))
                save_groupe_indicateur.indicateur.add(indicator)
            dj_messages.success(request,'Enregistrement Reussi')
        except Exception as e:
            dj_messages.error(request,f'Erreur Survenue:{e}')
    return redirect(request.META.get('HTTP_REFERER','/'))


def list_indicator_group(request,id):
    context = basis(request)
    actual_institution = context['actual_institution']
    indicateur = Indicateur.objects.filter(m_institution = actual_institution)
    context['indicateur'] = indicateur
    template ='list_all_indicator.html'
    groupe_indicateur = GroupeIndicateur.objects.get(id=int(id))
    context['groupe_indicateur'] = groupe_indicateur
    linkend_indicateur = groupe_indicateur.indicateur.all()
    context['linkend_indicateur'] = linkend_indicateur
    un_linked_indicateur = indicateur.exclude(id__in=linkend_indicateur.values_list('id',flat=True))
    context['un_linked_indicateur'] = un_linked_indicateur
    return render(request,template,context)


def indicator_group(request):
    template ='indicator_group.html'
    context = basis(request)
    actual_institution =context['actual_institution']
    groupe_indicateur = GroupeIndicateur.objects.all()
    indicateur = Indicateur.objects.filter(m_institution =actual_institution )
    context['groupe_indicateur'] = groupe_indicateur
    context['indicateur'] = indicateur
    return render(request,template,context)


def delete_group_indicator(request,id):
    groupe_indicateur = GroupeIndicateur.objects.get(id=int(id))
    if groupe_indicateur.indicateur.exists():
        dj_messages.info(request,'Ce Groupe Ne Peut Etre Retire Car Contient Des Indicateurs')
    else:
        groupe_indicateur.delete()
        dj_messages.success(request,'Indicateur Retire Avec Succes')
    return redirect(request.META.get('HTTP_REFERER','/'))


def delete_groupe_element(request,id):
    groupe_element = GroupeElement.objects.get(id=int(id))
    if groupe_element.element.exists():
        dj_messages.info(request,'Ce Groupe Ne Peut Retire')
    else:
        groupe_element.delete()
        dj_messages.success(request,'Groupe Retire Avec Succes')
    return redirect(request.META.get('HTTP_REFERER','/'))


def dataelt(request,id):
    data_element = DataElement.objects.get(id=int(id))
    data_element.delete()
    dj_messages.success(request,'Supression Reussi')
    return redirect(request.META.get('HTTP_REFERER','/'))


def add_groupe_indicateur(request):
    if request.method == 'POST':
        try:
            nom= request.POST['nom']

            save_groupe_indicateur = GroupeIndicateur.objects.create(libelle=nom)
            save_groupe_indicateur.save()
            dj_messages.success(request,'Enregistrement Reussi')
            return redirect(request.META.get('HTTP_REFERER','/'))
        except Exception as e:
            dj_messages.error(request,f'erreur Suvenue:{e}')
    return redirect(request.META.get('HTTP_REFERER','/'))


def groupe_structure(request):
    template = 'groupe_structure.html'
    context = basis(request)

    # Récupère toutes les instances de GroupeStructure
    groupe_structure = GroupeStructure.objects.all()
    context['groupe_structure'] = groupe_structure

    # Obtient l'institution actuelle à partir du contexte
    actual_institution = context.get('actual_institution')

    # Récupère les structures de premier niveau (parent=None) liées à l'institution actuelle
    structure = Structure.objects.filter(institution=actual_institution, parent=None)
    context['structure'] = structure

    # Crée une liste pour contenir toutes les structures liées
    all_structure_linked = []

    # Rassemble toutes les structures liées pour chaque groupe
    for groupe in groupe_structure:
        all_structure_linked.extend(groupe.structure.all())

    context['all_structure_linked'] = all_structure_linked

    return render(request, template, context)


def add_forms(request,id):
    context= basis(request)
    entities = InsitutionEntities.objects.get(id=int(id))
    actual_institution=context['actual_institution']

    template= 'forms_entity.html'
    context['entities'] = entities

    dataset = DataSet.objects.filter(m_institution = actual_institution)

    context['dataset'] = dataset

    all_institutions_datasets = entities.dataset.all()

    context['all_institutions_datasets'] = all_institutions_datasets

    all_dataset = dataset.exclude(id__in=all_institutions_datasets.values_list('id',flat=True))
    context['all_dataset'] = all_dataset

    return render(request,template,context)


def add_dataset_institution(request, id):
    if request.method == 'POST':
        # Use get_object_or_404 for cleaner code and automatic 404 handling.
        dataset_entities = get_object_or_404(InsitutionEntities, id=int(id))

        # Retrieve the list of dataset IDs from the request.
        dataset_ids = request.POST.getlist('dataset', [])

        try:
            # Use bulk create to add multiple datasets efficiently if possible
            # If dataset is a ManyToManyField, you might want to use `add` method on the field directly.
            for dataset_id in dataset_ids:
                dataset_entities.dataset.add(dataset_id)  # Add dataset using id directly

            dj_messages.success(request, 'Formulaire Associe Avec Succes')
        except Exception as e:

            dj_messages.error(request, 'Une erreur s\'est produite lors de l\'ajout des datasets.')

        # Redirect the user back to the referring page
        return redirect(request.META.get('HTTP_REFERER', '/'))

    # If the request was not a POST, still redirect back
    return redirect(request.META.get('HTTP_REFERER', '/'))


def delete_entities(request,id):
    entities = Entity.objects.get(id=int(id))

    all_models =[EntityHierachie]

    for all_of_fames in all_models:
        if all_of_fames.objects.filter(m_sup_entity=entities).exists():
            dj_messages.info(request,'Cette Entite Ne Peut Etre Retire')

            return redirect(request.META.get('HTTP_REFERER','/'))

        else:
            entities.delete()
            dj_messages.success(request,'Entite Retire Avec Succes')
    return redirect(request.META.get('HTTP_REFERER','/'))


def delete_entities_operations(request, id):
    entities = Entity.objects.get(id=int(id))

    all_models =[Operation]

    for all_of_fames in all_models:
        if all_of_fames.objects.filter(tache_id=entities).exists():
            dj_messages.info(request,'Cette Entite Ne Peut Etre Retire')

            return redirect(request.META.get('HTTP_REFERER','/'))

        else:
            entities.delete()
            dj_messages.success(request,'Entite Retire Avec Succes')
    return redirect(request.META.get('HTTP_REFERER','/'))


def add_level(request):
    if request.method == 'POST':
        try:
            nom = request.POST.get('nom')
            rang = request.POST.get('rang')
            # Gestion du checkbox 'is_active'
            is_active = True if request.POST.get('is_active') == 'on' else False
            
            # Récupération de l'institution via votre fonction basis ou session
            from .views import basis # Importez votre fonction utilitaire
            context = basis(request)
            actual_institution = context['actual_institution']

            # Création du niveau
            level = Structure_Hierachy(
                nom=nom,
                rang=rang,
                is_active=is_active,
                m_institution=actual_institution
            )
            level.save()
            
            dj_messages.success(request, f"Le niveau '{nom}' a été configuré avec succès.")
        except Exception as e:
            dj_messages.error(request, f"Erreur lors de la configuration du niveau : {e}")
            
    return redirect('/structures/')


def edit_periode(request,id):
    template ='edit_periode.html'
    context = basis(request)
    periode = get_object_or_404(PeriodeOk, id=id)
    context['periode'] = periode
    periodicite = Periode.objects.all()
    context['periodicite'] = periodicite
    return render(request,template,context)


def edition_periode(request, id):
    periode = get_object_or_404(PeriodeOk, id=id)

    if request.method == 'POST':
        try:
            periode.nom = request.POST.get('nom')
            periode.annee = request.POST.get('annee')
            periode.numero_ordre = request.POST.get('numero')
            periode.periodicite_id = request.POST.get('periodicite')
            periode.nicename = request.POST.get('nicename')

            
            periode.date_debut = request.POST.get('date_debut') or None
            periode.date_fin = request.POST.get('date_fin') or None

            periode.save()

            dj_messages.success(request, "Édition réussie")
            return redirect('/configurations_admin/')

        except Exception as e:
            dj_messages.error(request, f"Erreur survenue : {e}")
            return redirect('/configurations_admin/')

    return redirect('/configurations_admin/')


def roles_personnels(request):
    context=basis(request)
    actual_institution=context['actual_institution']
    template ='roles_personnels.html'
    roles = Role.objects.filter(actual_institution=actual_institution)
    context['roles']=roles
    return render(request,template,context)


def add_sou_rubrique(request,id):
    context = basis(request)
    rubrique = Rubrique.objects.get(id=int(id))
    actual_institution = context['actual_institution']
    template ='add_sou_rubrique.html'
    context['rubrique'] = rubrique
    return render(request,template,context)


def deleted_personnel(request,id):
    personnel = Personnel.objects.get(id=int(id))
    all_models = [Operation]
    for all_of_fames in all_models:
        if all_of_fames.objects.filter(personnel=personnel).exists():
            dj_messages.info(request,'Imposible de supprimer ce personnel car contient des operations')
            return redirect(request.META.get('HTTP_REFERER','/'))
        else:
            personnel.delete()

            dj_messages.success(request,'Personnel Retire Avec Succes')
    return redirect(request.META.get('HTTP_REFERER','/'))


def calculators_operations(request):
    if request.method == 'POST':
        date_debut = request.POST.get('date_debut')
        date_fin = request.POST.get('date_fin')

        # Convert strings to date objects if necessary
        try:
            date_debut = timezone.datetime.strptime(date_debut, '%Y-%m-%d').date()
            date_fin = timezone.datetime.strptime(date_fin, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            return JsonResponse({'error': 'Invalid date format'}, status=400)

        context = basis(request)
        actual_institution = context['actual_institution']

        # Calcul du nombre total d'opérations dans la plage de dates
        total_operations = Operation.objects.filter(
            m_institution=actual_institution,
            date_creation__range=(date_debut, date_fin)  # Use date_creation for filtering
        ).count()

        # Calcul du nombre d'opérations validées et planifiées
        operations_validated = Operation.objects.filter(
            m_institution=actual_institution,
            etat=2,
            date_creation__range=(date_debut, date_fin)  # Use date_creation for filtering
        ).count()
        operations_planned = Operation.objects.filter(
            m_institution=actual_institution,
            etat=0,
            date_creation__range=(date_debut, date_fin)  # Use date_creation for filtering
        ).count()

        # Calcul du pourcentage de réalisation
        operations_calcul = (operations_validated / total_operations * 100) if total_operations > 0 else 0.0

        # Returning the result as JSON
        return JsonResponse({'operations_percentage': operations_calcul})

    return JsonResponse({'error': 'Invalid request method'}, status=405)


def api_count_operations(request):
    context = basis(request)
    actual_institution = context['actual_institution'].id
    data = Operation.objects.filter(m_institution_id=actual_institution,etat=2) \
        .values('categorie__intitule') \
        .annotate(count=models.Count('id')) \
        .order_by('-count')
    data_list = [{'name': item['categorie__intitule'], 'y': item['count']} for item in data]
    #print("Données récupérées Par Categorie:", data_list)
    return JsonResponse(data_list, safe=False)


def api_get_categories(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    categories_with_ops = Operation.objects.filter(m_institution=actual_institution).values('categorie').distinct()
    categories = CategorieOperation.objects.filter(id__in=categories_with_ops).values_list('intitule', flat=True)
    categories_list = list(categories)

    return JsonResponse(categories_list, safe=False)


journal = logging.getLogger('operaplus')


AGREGATIONS = ('Somme', 'Moyenne', 'Minimum', 'Maximum', 'Dernière valeur', 'Compteur')


NIVEAUX = ('Impact', 'Effet', 'Produit', 'Activité')


def entites_pour_rattachement(institution):
    """
    Éléments du cadre logique de l'institution, rangés par niveau (Objectif, Résultat…).
    Sert à la fois à remplir la liste ET à vérifier le choix envoyé : impossible de rattacher
    un indicateur à l'élément d'une autre institution.
    """
    groupes = []
    for niveau in InsitutionEntities.objects.filter(m_institution=institution).order_by('m_hierachie'):
        entites = [{'id': e.id, 'nom': getattr(e, 'm_nom', None) or str(e)} for e in niveau.m_entity_type.lines()]
        if entites:
            groupes.append({'niveau': str(niveau.m_entity_type), 'entites': entites})
    return groupes


@login_required(login_url='/log_account')
def edit_indicator(request, id):
    context = basis(request)
    actual_institution = context['actual_institution']
    # L'indicateur doit appartenir à l'institution active (avant : n'importe quel id était ouvert)
    indicator = get_object_or_404(Indicateur.objects.select_related('m_enti'), id=id, m_institution=actual_institution)

    context['indicator'] = indicator
    context['categories'] = CategorieOperation.objects.filter(institution=actual_institution)
    context['dataelts'] = DataElement.objects.filter(m_institution=actual_institution)
    context['entites_groupes'] = entites_pour_rattachement(actual_institution)    # ← ajout : changer d'objectif / d'entité
    context['champs_dynamiques'] = champs_disponibles(actual_institution)           # ← ajout : bibliothèque de champs
    context['champs_valeurs'] = valeurs_existantes(indicator)                       # ← ajout : valeurs déjà renseignées
    return render(request, 'edit_indicator.html', context)


@login_required(login_url='/log_account')
@require_POST
def editions_indicator(request, id):
    context = basis(request)
    actual_institution = context['actual_institution']
    indicator = get_object_or_404(Indicateur, id=id, m_institution=actual_institution)
    retour_page = f'/edit_indicator/{indicator.id}/'

    # --- 1. Lecture ---
    nom = (request.POST.get('nature_indicateur') or '').strip().upper()
    agregation = request.POST.get('type', '')
    niveau = _texte(request, 'niveau_pyramide')
    entite_id = (request.POST.get('entity_id') or '').strip()

    # --- 2. Vérifications ---
    if not nom:
        dj_messages.error(request, "Le nom de l'indicateur est obligatoire.")
        return redirect(retour_page)
    if agregation not in AGREGATIONS:
        dj_messages.error(request, "Choisissez un type d'agrégation dans la liste.")
        return redirect(retour_page)
    if niveau and niveau not in NIVEAUX:
        dj_messages.error(request, 'Niveau de la pyramide inconnu.')
        return redirect(retour_page)
    if (request.POST.get('cible') or '').strip() and _nombre(request, 'cible') is None:
        dj_messages.error(request, 'La cible doit être un nombre (ex. 500 ou 12,5).')
        return redirect(retour_page)

    autorisees = {e['id'] for g in entites_pour_rattachement(actual_institution) for e in g['entites']}
    if not entite_id.isdigit() or int(entite_id) not in autorisees:
        dj_messages.error(request, 'Élément du cadre logique introuvable : choisissez-le dans la liste.')
        return redirect(retour_page)
    nouvelle_entite = int(entite_id)
    deplace = nouvelle_entite != indicator.m_enti_id

    # --- 3. Enregistrement (tout ou rien) ---
    try:
        with db_transaction.atomic():
            indicator.m_name = nom
            indicator.nicename = (request.POST.get('nicename') or '').strip()
            indicator.m_enti_id = nouvelle_entite
            indicator.m_numerateur = (request.POST.get('numerateur') or '').strip()
            indicator.type_aggregation = agregation
            indicator.niveau_pyramide = niveau
            indicator.source_donnees = _texte(request, 'source')
            indicator.frequence_collecte = _texte(request, 'frequence')
            indicator.mecanisme_verification = _texte(request, 'mecanisme_verification')
            indicator.cible_contractuelle = _nombre(request, 'cible')
            indicator.save()

            erreurs_champs = enregistrer_champs_dynamiques(request, indicator, actual_institution)
    except Exception:
        journal.exception("Erreur lors de la modification de l'indicateur %s", indicator.id)
        dj_messages.error(request, "Les modifications n'ont pas pu être enregistrées. Réessayez.")
        return redirect(retour_page)

    if erreurs_champs:                       # l'indicateur est enregistré, certaines valeurs non : on reste sur la page
        for erreur in erreurs_champs:
            dj_messages.warning(request, erreur)
        return redirect(retour_page)

    texte = f'Indicateur « {indicator.nicename or nom} » modifié.'
    if deplace:
        texte += ' Il est maintenant rattaché à un autre élément du cadre logique.'
    dj_messages.success(request, texte)
    return redirect('/evaluer/0/')


def template_participant(request):
    try:
       
        operation_files = OperationFile.objects.all()
        context = basis(request)
        actual_institution = context.get('actual_institution')
        if not actual_institution:
            return redirect('/no_institution/')
        personnel = Personnel.objects.filter(actual_institution=actual_institution)
        operation = Operation.objects.filter(etat=0, participant=request.user.personnel).order_by('-id')
        context['operation'] = operation
        context['personnel'] = personnel
        context['operation_files'] = operation_files

        template = 'participant.html'

    except Exception as e:
        context = {'error': str(e)}
        template = 'errors.html'
    return render(request,template,context)


def count_participant(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    perso = request.user.personnel

    # Count operations where the personnel matches and etat is "0"
    count_participant = Operation.objects.filter(participant=perso, statut="0").count()

    return JsonResponse({'count_participant': count_participant})


def affecter_operation(request, id):
    try:
        operation = Operation.objects.get(id=int(id))

        if request.method == 'POST':
            responsable_id = request.POST.get('responsible')
            informed_id = request.POST.get('informed')
            accountable_id = request.POST.get('accountable')
            consulted_id = request.POST.get('consulted')
            date_debut = request.POST['date_debut']
            date_fin = request.POST['date_fin']
            commentaire = request.POST['commentaire']

            # Récupérer le personnel responsable, ajouter une vérification pour personnel responsable
            if not responsable_id:
                dj_messages.error(request, 'Le responsable est requis.')
                return redirect(request.META.get('HTTP_REFERER', '/'))

            personnel = Personnel.objects.get(id=int(responsable_id))

            # Récupérer le personnel accountable, vérifier et gérer les exceptions
            instance_accountable = Personnel.objects.get(id=int(accountable_id)) if accountable_id else None

            # Initialiser les instances pour informed et consulted
            instance_informed = None
            instance_consulted = None

            # Récupérer l'instance pour informed si fournie
            if informed_id:
                try:
                    instance_informed = Personnel.objects.get(id=int(informed_id))
                except Personnel.DoesNotExist:
                    instance_informed = None  # Si non trouvé, garder None

            # Récupérer l'instance pour consulted si fournie
            if consulted_id:
                try:
                    instance_consulted = Personnel.objects.get(id=int(consulted_id))
                except Personnel.DoesNotExist:
                    instance_consulted = None  # Si non trouvé, garder None

            # Mise à jour de l'opération
            operation.personnel = personnel
            operation.accountable = instance_accountable
            operation.statut = 1
            operation.date_debut = date_debut
            operation.date_echeance = date_fin
            operation.m_commentaire = commentaire

            # Si informed ou consulted est défini, les mettre à jour
            if instance_informed:
                operation.informed = instance_informed
            if instance_consulted:
                operation.consulted = instance_consulted

            operation.save()

            # Envoi d'e-mails aux personnels
            personnels_to_notify = {
                'responsible': (personnel, f'Monsieur {personnel.nom}, vous avez été désigné comme responsable de l\'opération {operation.nom}.'),
                'accountable': (instance_accountable, f'Monsieur {instance_accountable.nom}, vous avez été désigné comme accountable pour l\'opération {operation.nom}.'),
            }

            # Ajouter les notifications si les utilisateurs sont définis
            if instance_informed:
                personnels_to_notify['informed'] = (instance_informed, f'Monsieur {instance_informed.nom}, vous avez été désigné comme informed pour l\'opération {operation.nom}.')
            if instance_consulted:
                personnels_to_notify['consulted'] = (instance_consulted, f'Monsieur {instance_consulted.nom}, vous avez été désigné comme consulted pour l\'opération {operation.nom}.')

            for role, (p, message) in personnels_to_notify.items():
                if p and p.mail:  # Assurez-vous que l'utilisateur a une adresse e-mail
                    send_mail(
                        'Notification de désignation d\'opération',
                        message + f'\n\nDétails supplémentaires :\nDate de début : {date_debut}\nDate de fin : {date_fin}\nCommentaire : {commentaire}\n\nMerci.',
                        settings.DEFAULT_FROM_EMAIL,
                        [p.mail],
                        fail_silently=False,
                    )

            dj_messages.success(request, 'Affection réussie et notifications envoyées.')
    except Exception as e:
        dj_messages.error(request, f'Erreur survenue : {e}')

    return redirect(request.META.get('HTTP_REFERER', '/'))


def edit_role(request,id):
    if request.method == 'POST':
        try:

            nom = request.POST['nom']
            description = request.POST['description']

            role = Role.objects.get(id = int(id))
            role.nom  = nom
            role.description = description
            role.save()
            dj_messages.success(request,'Edition Reussie')
        except Exception as e:
            dj_messages.error(request,f'erreur survenue:{e}')

    return redirect(request.META.get('HTTP_REFERER','/'))


def delete_role(request,id):
    role = Role.objects.get(id=int(id))

    allmodels = [Personnel_Function]

    for allmodel in allmodels:
        if allmodel.objects.filter(m_role=role).exists():
            dj_messages.info(request,'Ce role ne peut etre supprime')
        else:
            role.delete()
            dj_messages.success(request,'Role supprime')
    return redirect(request.META.get('HTTP_REFERER','/'))


def view_actuality(request, slug):
    # 1. On récupère l'objet principal par son slug
    # Utiliser get_object_or_404 est crucial pour éviter les crashs
    actualities = get_object_or_404(Actualite, slug=slug)
    
    # 2. On filtre les sous-actualités liées
    sous_actualite = SousActualite.objects.filter(actualite=actualities)
    
    
    context={
        'actualities' : actualities,
        'sous_actualite':  sous_actualite
        
        }
  
    
  
    
    # 4. Définition du template
    template = 'details_actualite.html'
    
    # /!\ TRÈS IMPORTANT : Il faut retourner le render /!\
    return render(request, template, context)


def add_faq(request):
    if request.method == 'POST':
        try:
            intitule = request.POST.get('intitule', None)
            description = request.POST.get('description', None)
            file = request.FILES.get('file', None)

            # Check if file is None (it's optional)
            if file:
                newfaqs = Faq.objects.create(
                    intitule=intitule,
                    description=description,
                    logo=file
                )
            else:
                # Create without a file
                newfaqs = Faq.objects.create(
                    intitule=intitule,
                    description=description,
                    logo=None
                )

            dj_messages.success(request, 'Enregistrement réussi')
        except Exception as e:
            dj_messages.error(request, f"Erreur d'enregistrement : {e}")
            print(f'Erreur : {e}')
            return redirect(request.META.get('HTTP_REFERER', '/'))

    return redirect(request.META.get('HTTP_REFERER', '/'))


def sousActuality(request,slug):

    
    sous_actualite = SousActualite.objects.get(slug=slug)
    context={
        'sous_actualite':  sous_actualite
        
        }
    template = 'details_sous_actualite.html'
    return render(request,template,context)


class MonFormulaireView(View):
    def get(self, request):
        template = 'configuration_admin.html'
        context = basis(request)  # Assurez-vous que `basis` est défini
        actual_institution = context['actual_institution']
        return render(request, template, context)

    def post(self, request):
        # Créez une session pour gérer les cookies
        session = requests.Session()

        # Récupérez le token CSRF
        csrf_token = get_token(request)

        # Ajoutez le cookie CSRF à la session
        session.cookies['csrftoken'] = csrf_token

        # Récupérez les données du formulaire
        nom = request.POST.get('nom')

        # Définissez la mutation GraphQL
        mutation = f"""
            mutation {{
                createAnnee(nom: {json.dumps(nom)}) {{
                    annee {{
                id
                nom
            }}
                }}
            }}
        """

        # Affichez la mutation pour le débogage
        print("Mutation GraphQL:", mutation)

        # Envoyez la requête à votre API GraphQL
        try:
            response = session.post(
                'http://localhost:8000/graphql/',
                json={'query': mutation},
                headers={
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf_token  # Ajoutez le token CSRF dans les en-têtes
                },
                verify=False  # Désactive la vérification SSL
            )

            # Affichez la réponse pour le débogage
            print("Response Status Code:", response.status_code)
            print("Response Body:", response.json())

            # Traitez la réponse
            if response.status_code == 200:
                data = response.json()
                if 'errors' in data:
                    # Gérer les erreurs renvoyées par GraphQL
                    dj_messages.error(request, f"Erreur GraphQL: {data['errors']}")
                    return render(request, 'configuration_admin.html', {'errors': data['errors']})

                # Rediriger vers une page de succès ou afficher un message
                dj_messages.success(request, 'Enregistrement réussi')
                return redirect(request.META.get('HTTP_REFERER', '/'))

            # En cas d'erreur HTTP
            dj_messages.error(request, f"Erreur HTTP: {response.status_code}")
            return render(request, 'configuration_admin.html', {'error': 'Erreur lors de la soumission du formulaire.'})

        except requests.exceptions.RequestException as e:
            # En cas d'erreur de connexion
            dj_messages.error(request, f"Erreur de connexion: {str(e)}")
            return render(request, 'configuration_admin.html', {'error': 'Erreur de connexion au serveur.'})


def Deletes_periodes(request, id):
    periode = PeriodeOk.objects.get(id=int(id))

    define_all_model = [IndicateurValeur]

    # Vérifier si la période est utilisée
    for model in define_all_model:
        if model.objects.filter(periode_ok=periode).exists():
            dj_messages.info(request, "❌ Impossible de supprimer : période déjà utilisée")
            return redirect(request.META.get('HTTP_REFERER', '/'))

    # Sinon suppression
    periode.delete()
    dj_messages.success(request, "Période supprimée avec succès")

    return redirect(request.META.get('HTTP_REFERER', '/'))


def account(request,id):
    template = 'account.html'
    context = basis(request)
    institution = Institution.objects.get(id=int(id))
    context['institution'] = institution
    actualite = Actualite.objects.all()
    context['actualite'] = actualite
    return render(request,template,context)


def actualites_modif(request,id):
    context = basis(request)
    template = 'update_actualite.html'
    actualite = Actualite.objects.get(id=int(id))
    rubrique = Rubrique.objects.all()
    sous_rubrique = Sous_Rubrique.objects.all()
    context={
        'actualite':actualite,
        'rubrique': rubrique,
        'sous_rubrique':sous_rubrique

    }


    return render(request,template,context)


def edition_actualite(request,id):
    if request.method == 'POST':
        try:
            intitule = request.POST['intitule']
            description = request.POST['contenu']
            sous_rubrique = request.POST['sous_rubrique']
            rubrique = request.POST['rubrique']

            actualite = Actualite.objects.get(id=int(id))
            instance_sous_rubrique = Sous_Rubrique.objects.get(id=int(sous_rubrique))
            instance_rubrique = Rubrique.objects.get(id=int(rubrique))


            actualite.intitule = intitule
            actualite.description = description
            actualite.sous_rubrique = instance_sous_rubrique
            actualite.rubrique = instance_rubrique

            actualite.save()
            dj_messages.success(request,'Edition Reussie')
            return redirect('/actualite/')

        except Exception as error:
            dj_messages.error(request,f'erreur survenue :{error}')
            print(f'erreur survenue :{error}')
    return redirect('/actualite/')


def active(request, id):
    institution = get_object_or_404(Institution, id=int(id))
    institution.ponderation = True
    institution.save()

    # Retourne un fragment HTML au lieu d'un simple texte
    return HttpResponse("""
    <div class="alert alert-success alert-dismissible fade show" role="alert">
        <i class="fas fa-check-circle me-2"></i>
        Pondération activée avec succès pour {}.
        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
    </div>
    <button class="btn btn-success btn-lg d-flex align-items-center" disabled>
        <i class="fas fa-check-circle me-2"></i>
        Pondération Active
    </button>
    """.format(institution.nom))


def inactive(request,id):
    institution = get_object_or_404(Institution, id=int(id))
    institution.ponderation = False
    institution.save()

    # Retourne un fragment HTML au lieu d'un simple texte
    return HttpResponse("""
    <div class="alert alert-primary alert-dismissible fade show" role="alert">
        <i class="fas fa-check-circle me-2"></i>
        Pondération desactivée avec succès pour {}.
        <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
    </div>
    <button class="btn btn-success btn-lg d-flex align-items-center" disabled>
        <i class="fas fa-check-circle me-2"></i>
        Pondération desactivée avec succès
    </button>
    """.format(institution.nom))


def api_process(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    if not actual_institution:
        return JsonResponse({'error': 'Institution not found'}, status=404)

    try:
        # Récupération de la valeur process directement depuis l'institution
        # ← ajout : suit la période choisie sur l'accueil (recalcul à sa date), sinon la valeur enregistrée
        process_value = avancement_affiche(request, Institution.objects.get(id=actual_institution.id), valide=False)

        # Si process_value est None, on peut définir une valeur par défaut (0 par exemple)
        if process_value is None:
            process_value = 0

        # Assure que la valeur est bien un nombre et la limite entre 0 et 100
        try:
            process_value = float(process_value)
        except (TypeError, ValueError):
            process_value = 0

        process_value = max(0, min(100, process_value))

        return JsonResponse({
            'status': 'success',
            'data': process_value
        })

    except Institution.DoesNotExist:
        return JsonResponse({'error': 'Institution does not exist'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def api_process_valid(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    if not actual_institution:
        return JsonResponse({'error': 'Institution not found'}, status=404)

    try:
        # Récupération de la valeur process directement depuis l'institution
        # ← ajout : suit la période choisie sur l'accueil (recalcul à sa date), sinon la valeur enregistrée
        process_value = avancement_affiche(request, Institution.objects.get(id=actual_institution.id), valide=True)

        # Si process_value est None, on peut définir une valeur par défaut (0 par exemple)
        if process_value is None:
            process_value = 0

        # Assure que la valeur est bien un nombre et la limite entre 0 et 100
        try:
            process_value = float(process_value)
        except (TypeError, ValueError):
            process_value = 0

        process_value = max(0, min(100, process_value))

        return JsonResponse({
            'status': 'success',
            'data': process_value
        })

    except Institution.DoesNotExist:
        return JsonResponse({'error': 'Institution does not exist'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def taux_valide(request):
    context = basis(request)
    actual_institution = context['actual_institution']

    if not actual_institution:
        return JsonResponse({'error': 'Institution not found'}, status=404)

    try:
        # Récupération de la valeur process directement depuis l'institution
        process_value = Institution.objects.get(id=actual_institution.id).taux_financier_valide

        # Si process_value est None, on peut définir une valeur par défaut (0 par exemple)
        if process_value is None:
            process_value = 0

        # Assure que la valeur est bien un nombre et la limite entre 0 et 100
        try:
            process_value = float(process_value)
        except (TypeError, ValueError):
            process_value = 0

        process_value = max(0, min(100, process_value))

        return JsonResponse({
            'status': 'success',
            'data': process_value
        })

    except Institution.DoesNotExist:
        return JsonResponse({'error': 'Institution does not exist'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def color(request):
    if request.method == 'POST':
        try:
            color = request.POST['color']
            color_fond = request.POST['color_fond']
            personnel_id = request.POST.get('personnel_id')

            # Validation basique
            if not color or not personnel_id:
                dj_messages.error(request, "Données manquantes")
                return redirect(request.META.get('HTTP_REFERER', '/'))

            # Vérification que le personnel appartient bien à l'utilisateur
            personnel = Personnel.objects.get(id=int(personnel_id))
            personnel.color = color
            personnel.color_fond = color_fond
            personnel.save()

            dj_messages.success(request, "Couleur mise à jour avec succès!")

        except Personnel.DoesNotExist:
            dj_messages.error(request, "Profil personnel non trouvé")
        except ValueError:
            dj_messages.error(request, "ID invalide")
        except Exception as e:
            dj_messages.error(request, f"Erreur technique: {str(e)}")

    return redirect(request.META.get('HTTP_REFERER', '/'))


def upload_entity(request):
    if request.method == 'POST':
        try:
            file = request.FILES['file']
            tache = request.POST.get('tache')
            context = basis(request)
            actual_institution = context['actual_institution'].id

            # Lire le fichier Excel
            df = pd.read_excel(file)

            # Vérifier que les colonnes nécessaires existent
            required_columns = ['nom', 'ponderation']

            if not all(col in df.columns for col in required_columns):
                missing = [col for col in required_columns if col not in df.columns]
                raise ValueError(f"Colonnes manquantes dans le fichier Excel: {', '.join(missing)}")

            success_count = 0
            error_messages = []

            # Traitement ligne par ligne
            for index, row in df.iterrows():
                try:
                    # Fonction pour récupérer l'instance Personnel à partir de l'email
                   
                    # Récupérer les instances pour chaque rôle
                   
                    # Créer l'opération
                    Operation.objects.create(
                        nom=row['nom'],
                        ponderation=row['ponderation'],
                       
                        tache_id=tache,
                        m_institution_id=actual_institution
                    )
                    success_count += 1

                except Exception as e:
                    error_messages.append(f"Ligne {index + 2}: {str(e)}")
                    continue

            # Préparation du message de résultat
            result_message = f"{success_count} opération(s) créée(s) avec succès."
            if error_messages:
                result_message += f" {len(error_messages)} erreur(s) rencontrée(s)."
                dj_messages.warning(request, result_message)
                dj_messages.error(request, "Détails des erreurs : " + " | ".join(error_messages[:5]))  # Limite à 5 erreurs pour éviter la surcharge
            else:
                dj_messages.success(request, result_message)

        except Exception as e:
            dj_messages.error(request, f'Erreur lors du traitement du fichier: {str(e)}')

    return redirect(request.META.get('HTTP_REFERER', '/'))


def download_report(request, id):
    rapport = get_object_or_404(OperationRapport, id=id)
    file_path = rapport.piece_jointe.path
    response = FileResponse(open(file_path, 'rb'), content_type='application/octet-stream')
    response['Content-Disposition'] = f'attachment; filename="{rapport.piece_jointe.name}"'
    return response


MAX_CHAMPS = 50


TAILLE_MAX_FICHIER = 5 * 1024 * 1024


TYPES_FICHIER = ('image/jpeg', 'image/png', 'image/webp', 'application/pdf')


def champs_disponibles(institution):
    """Champs actifs de la bibliothèque, au format attendu par la page."""
    return list(ChampDynamique.objects.filter(institution=institution, actif=True)
                .order_by('libelle').values('id', 'libelle', 'type', 'unite', 'choix'))


def valeurs_existantes(indicateur):
    """Valeurs déjà renseignées (page de modification), dans l'ordre."""
    return [{'champ_id': v.champ_id, 'valeur': v.valeur_formulaire,
             'fichier_url': v.fichier.url if v.fichier else '', 'fichier_nom': v.fichier.name.rsplit('/', 1)[-1] if v.fichier else ''}
            for v in indicateur.valeurs_champs.select_related('champ').filter(champ__actif=True)]


# ---------------------------------------------------------------------
#  Votre vue elementEntity, complétée (même nom, même template) :
# ---------------------------------------------------------------------
def elementEntity(request, id):
    context = basis(request)
    entity = Entity.objects.get(id=int(id))

    actual_institution = context['actual_institution']

    template = 'forms_indicator.html'

    context['entity'] = entity

    dataelts = DataElement.objects.filter(m_institution=actual_institution)

    context['dataelts'] = dataelts
    context['champs_dynamiques'] = champs_disponibles(actual_institution)    # ← ajout : la bibliothèque de champs
    context['champs_valeurs'] = []                                           # ← création : rien n'est encore renseigné

    return render(request, template, context)


def _decimal(valeur):
    """'12,5' / '12.5' / 12 → Decimal ; None si ce n'est pas un nombre fini."""          # ← ajout
    try:
        d = Decimal(str(valeur).strip().replace(' ', '').replace(',', '.'))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return d if d.is_finite() else None


def add_ponderation(request):
    if request.method == 'POST':
        try:
            REQUIRED_TOTAL = 100.00
            entity_ids = request.POST.getlist('entity_ids')
            total_ponderation = 0
            updates = {}

            # Calculer le total et préparer les updates
            for entity_id in entity_ids:
                ponderation_key = f'ponderation_{entity_id}'
                ponderation_value = request.POST.get(ponderation_key, '0')

                try:
                    ponderation = float(ponderation_value)
                    total_ponderation += ponderation
                    updates[entity_id] = ponderation
                except ValueError:
                    dj_messages.error(request, f"Valeur invalide pour l'entité {entity_id}")
                    return redirect(request.META.get('HTTP_REFERER', '/'))

            # Vérifier la somme totale
            if not abs(total_ponderation - REQUIRED_TOTAL) < 0.01:
                dj_messages.error(
                    request,
                    f'La somme des pondérations doit être exactement égale à {REQUIRED_TOTAL} (actuellement: {total_ponderation:.2f})'
                )
                return redirect(request.META.get('HTTP_REFERER', '/'))

            # Mettre à jour les entités en base
            for entity_id, ponderation in updates.items():
                try:
                    entity = Entity.objects.get(id=entity_id)
                    entity.ponderation = ponderation
                    entity.save()
                except Entity.DoesNotExist:
                    dj_messages.error(request, f"Entité {entity_id} introuvable")
                    return redirect(request.META.get('HTTP_REFERER', '/'))

            dj_messages.success(request, "Toutes les pondérations ont été mises à jour avec succès!")
            return redirect(request.META.get('HTTP_REFERER', '/'))

        except Exception as e:
            dj_messages.error(request, f"Une erreur est survenue: {str(e)}")
            return redirect(request.META.get('HTTP_REFERER', '/'))

    return redirect(request.META.get('HTTP_REFERER','/'))


def validation_ponderation_operation(request):
    if request.method == 'POST':
        try:
            REQUIRED_TOTAL = 100.00
            entity_ids = request.POST.getlist('entity_ids')
            total_ponderation = 0
            updates = {}

            # Calculer le total et préparer les updates
            for entity_id in entity_ids:
                ponderation_key = f'ponderation_{entity_id}'
                ponderation_value = request.POST.get(ponderation_key, '0')

                try:
                    ponderation = float(ponderation_value)
                    total_ponderation += ponderation
                    updates[entity_id] = ponderation
                except ValueError:
                    dj_messages.error(request, f"Valeur invalide pour l'entité {entity_id}")
                    return redirect(request.META.get('HTTP_REFERER', '/'))

            # Vérifier la somme totale
            if not abs(total_ponderation - REQUIRED_TOTAL) < 0.01:
                dj_messages.error(
                    request,
                    f'La somme des pondérations doit être exactement égale à {REQUIRED_TOTAL} (actuellement: {total_ponderation:.2f})'
                )
                return redirect(request.META.get('HTTP_REFERER', '/'))

            # Mettre à jour les entités en base
            for entity_id, ponderation in updates.items():
                try:
                    entity = Operation.objects.get(id=entity_id)
                    entity.ponderation = ponderation
                    entity.save()
                except Ponderation.DoesNotExist:
                    dj_messages.error(request, f"Entité {entity_id} introuvable")
                    return redirect(request.META.get('HTTP_REFERER', '/'))

            dj_messages.success(request, "Toutes les pondérations ont été mises à jour avec succès!")
            return redirect(request.META.get('HTTP_REFERER', '/'))

        except Exception as e:
            dj_messages.error(request, f"Une erreur est survenue: {str(e)}")
            return redirect(request.META.get('HTTP_REFERER', '/'))

    return redirect(request.META.get('HTTP_REFERER','/'))


def count_operation_retard(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    maintenant = timezone.now()
    
    # Check if personnel exists to avoid 500 errors
    if not hasattr(request.user, 'personnel'):
        return JsonResponse({'data': 0})

    data = Operation.objects.filter(
        personnel=request.user.personnel,
        m_institution = actual_institution,
        date_echeance__lt=maintenant,
        etat_echeance=False
    ).count()

    return JsonResponse({'data': data})


def planification(request):
    template = 'micro_planification.html'
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    


    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   


    context['actual_institution']=actual_institution

    return render(request, template, context)


def structure_planification(request):
    try:
        context = basis(request)
        actual_institution = context['actual_institution']
        structure_list = Structure.objects.filter(institution=actual_institution.id)

        data = list(structure_list.values())

        return JsonResponse({'Vos Structures':data})

    except Exception as e:
        return JsonResponse({'erreur de recuperation des structure': str(e)}, status=500)


def planification_all_operations(request):
    try:
        # 1. Récupération de l'ID (gestion du POST et du GET pour la pagination)
        structure_id = request.POST.get('structures') or request.GET.get('structures')
        
        if not structure_id:
            return render(request, 'planification/results_fragment.html', {'operations': []})

        # Cloisonnement : une structure d'une autre institution n'est jamais lue (fail-closed)
        actual_institution = basis(request).get('actual_institution')
        if actual_institution is None:
            return render(request, 'planification/results_fragment.html', {'operations': []})
        structure = Structure.objects.get(id=int(structure_id), institution=actual_institution)

        # 2. Optimisation du QuerySet : 
        # - filter : on limite à la structure
        # - select_related : on récupère les FK liées en UNE SEULE requête
        # - only : on ne récupère que les colonnes nécessaires (gain mémoire énorme)
        operations_list = Operation.objects.filter(
            structure=structure, m_institution=actual_institution
        ).select_related('structure', 'personnel').order_by('id')

        # 3. Pagination (Obligatoire pour 9 millions de lignes)
        paginator = Paginator(operations_list, 10) # 50 opérations par page
        page_number = request.GET.get('page', 1)
        page_obj = paginator.get_page(page_number)


        # Jalons des seules opérations de la page (jamais de .all())
        operation_ids = [op.id for op in page_obj]
        jalons = JalonOperation.objects.filter(operation_id__in=operation_ids, actif=True).order_by('date_delais')

        context = {
            'structure': structure,
            'operations': page_obj, # On envoie l'objet page, pas le queryset brut
            'jalons': jalons,
            'responsables': Personnel.objects.filter(actual_institution=actual_institution)
        }

        return render(request, 'planification/results_fragment.html', context)

    except (Structure.DoesNotExist, ValueError):
        dj_messages.error(request, "Structure non trouvée ou ID invalide.")
        return render(request, 'planification/results_fragment.html', {'operations': []})


def save_source_financement(request):
    if request.method == 'POST':
        context = basis(request)
        actual_institution = context['actual_institution'].id
        institution = Institution.objects.get(id=actual_institution)
        libelle = request.POST['libelle']

        code = request.POST['code']
        description = request.POST['description']

        save_source_financement = SourceFinancement.objects.create(
            nom=libelle,
            description=description,

            sigle=code,
            institution = institution,
        )

        # Correction ici : sérialisez les données de l'objet en un dictionnaire
        data = {
            'id': save_source_financement.id,
            'nom': save_source_financement.nom,
           
            'description': save_source_financement.description,
            'sigle': save_source_financement.sigle
        }

        return JsonResponse({'message': 'Donnée enregistrée avec succès', 'data': data})

    return JsonResponse({'error': 'Méthode non autorisée'}, status=405)


def add_categorie_operation(request):
    # Ensure this view only responds to POST requests
    if request.method == "POST":
        try:
            intitule = request.POST.get('intitule')
            description = request.POST.get('description')
            institution_id = request.POST.get('institution')

         
            if not all([intitule, institution_id]):
                return HttpResponse("Missing required fields.", status=400)

        
            save_categorie_operation = CategorieOperation.objects.create(
                intitule=intitule,
                description=description,
                institution_id=institution_id
            )
            return render(request, 'list_categories.html', {'categories': [save_categorie_operation]})
        except Exception as e:
          
            return HttpResponse(f"An error occurred: {e}", status=500)
    return HttpResponseNotAllowed(['POST'])


def delete_source_financement(request, id):
    source_financement = SourceFinancement.objects.get(id=int(id))
    all_models = [Operation]
    for all_model in all_models:
        if all_model.objects.filter(source_financement = source_financement).exists():
            dj_messages.error(request, 'Vous ne pouvez supprimer la source de financement')
        
        else:
            source_financement.delete()
            dj_messages.success(request, ' Supression reussie')
    return redirect(request.META.get('HTTP_REFERER','/'))


def edit_source_fincement(request,id):
    context = basis(request)
    template = 'edit_source_financement.html'
    
    source_financement = SourceFinancement.objects.get(id=int(id))
    
    context['source_financement'] = source_financement
    
    return render(request, template, context)


def update_source_financement(request):
    if request.method == 'POST':
        try:
            sigle = request.POST['code']
            nom = request.POST['libelle']
            description = request.POST['description']

            source_financement = request.POST['id']
            source_financement = SourceFinancement.objects.get(id =int(source_financement))
            source_financement.nom = nom
            source_financement.sigle = sigle
            source_financement.description = description
            source_financement.save()
            dj_messages.success(request, 'Mise a jour reussie')
        except Exception as e:
            dj_messages.error(request, f'errur survenue aucour de la mise a jour:{e}')
    return redirect('/configurations_admin/')


TET_SELECTEURS = {                                  # sélecteur → (champ activé, message, page)
    'financial': ('is_finance', 'Suivi du TEF activé', None),
    'process':   ('is_process', 'Suivi du TEP activé', None),
    'technics':  ('is_technic', 'Suivi du TET activé', '/dashboard-technics/'),
}


@login_required(login_url='/log_account')
def gest_dashboard_data(request):
    if request.method == 'POST':
        selector = request.POST.get('selector', '')
        personnel = getattr(request.user, 'personnel', None)
        if personnel is None:
            dj_messages.error(request, "Votre compte n'est lié à aucun personnel.")
        elif selector not in TET_SELECTEURS:
            dj_messages.error(request, "Tableau de bord inconnu.")                     # ← ajout
        else:
            champ, texte, page = TET_SELECTEURS[selector]
            personnel.is_finance = champ == 'is_finance'
            personnel.is_process = champ == 'is_process'
            personnel.is_technic = champ == 'is_technic'
            personnel.save(update_fields=['is_finance', 'is_process', 'is_technic'])  # ← corrigé : enregistré AVANT la redirection
            dj_messages.success(request, texte)
            if page:
                return redirect(page)
    retour = request.META.get('HTTP_REFERER', '/')
    if '/dashboard-technics/' in retour:                               # ← ajout (v93) : on quitte le TET → retour à l'accueil
        retour = '/'
    return redirect(retour)


# ---------------------------------------------------------------------
#  Calculs du TET
# ---------------------------------------------------------------------
def _tet_date(d):
    return d.date() if d and hasattr(d, 'date') else d


def _tet_lib(obj, *champs):
    for c in champs + ('nicename', 'nom', 'm_nom', 'libelle', 'm_name'):
        v = getattr(obj, c, None)
        if v:
            return str(v)
    return str(obj) if obj else ''


# ← ajout (v102) : libellés courts pour la frise (« Semaine 43 (Jeudi 22 Octobre 2026 au …) » → « Sem. 43 »)
TET_MOIS = ('janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.')


def _tet_court(p):
    import re
    lib = _tet_lib(p)
    m = re.match(r'\s*semaine\s*n?°?\s*(\d+)', lib, re.IGNORECASE)
    if m:
        return 'Sem. ' + m.group(1)
    court = lib.split('(')[0].strip() or lib          # on enlève la parenthèse des dates
    return court if len(court) <= 16 else court[:15].rstrip() + '…'


def _tet_plage(p):
    """« 22–28 oct. » ou « 29 oct. – 4 nov. » (vide si les dates manquent)."""
    d, f = _tet_date(getattr(p, 'date_debut', None)), _tet_date(getattr(p, 'date_fin', None))
    if not d or not f:
        return ''
    if (d.year, d.month) == (f.year, f.month):
        return f'{d.day}–{f.day} {TET_MOIS[f.month - 1]}'
    return f'{d.day} {TET_MOIS[d.month - 1]} – {f.day} {TET_MOIS[f.month - 1]}'


def _tet_agreger(valeurs, mode):
    """valeurs = [(ordre_periode, nombre), …] → un total selon type_aggregation de l'indicateur."""
    if not valeurs:
        return None
    mode = (mode or '').lower()
    nombres = [v for _, v in valeurs]
    if 'moy' in mode or mode in ('avg', 'average'):
        return sum(nombres) / len(nombres)
    if 'dern' in mode or 'last' in mode:
        return sorted(valeurs, key=lambda x: x[0])[-1][1]
    if 'max' in mode:
        return max(nombres)
    if 'min' in mode:
        return min(nombres)
    return sum(nombres)                                               # Somme (par défaut), Compteur


def _tet_statut(taux):
    if taux is None:
        return 'sans'
    if taux >= 100:
        return 'atteint'
    if taux >= 75:
        return 'voie'
    if taux >= 50:
        return 'surveiller'
    return 'retard'


def _tet_moyenne(taux):
    taux = [min(t, 100) for t in taux if t is not None]
    return round(sum(taux) / len(taux), 1) if taux else None


def _tet_nom_personnel(p):
    """← ajout (v92b) : « Prénom Nom ». Personnel.__str__ renvoie la PHOTO : on ne l'utilise jamais pour un nom."""
    if p is None:
        return ''
    nom = ' '.join(x for x in ((p.prenom or '').strip(), (p.nom or '').strip()) if x)
    return nom or (p.mail or '').strip() or (p.code or '').strip() or f'Personnel n° {p.pk}'


def _tet_fr(n):
    """12.5 → « 12,5 » (affichage français)."""
    return ('%g' % n).replace('.', ',')


TET_NIVEAUX = ('Impact', 'Effet', 'Produit', 'Activité')              # chaîne des résultats (Indicateur.niveau_pyramide)


def _tet_niveau(ind):
    n = (getattr(ind, 'niveau_pyramide', '') or '').strip()
    for niv in TET_NIVEAUX:
        if n.lower() == niv.lower() or n.lower().rstrip('s') == niv.lower():
            return niv
    return 'Non précisé'


def _tet_chemin(entite, cache):
    """Chemin de l'objectif dans l'arbre du programme : [racine, …, entité] (via Entity.sup_hierachie)."""
    if entite is None:
        return []
    if entite.pk not in cache:
        try:
            ancetres = [e for e in entite.sup_hierachie() if e is not None and e.pk != entite.pk]
        except Exception:
            ancetres = []
        cache[entite.pk] = ancetres + [entite]
    return cache[entite.pk]


@login_required(login_url='/log_account')
def technics_dashboard(request):
    template = 'dashboard-technics.html'
    if request.method == 'POST':                                       # ← ajout (v93) : sélecteur Processus / Financier / Technique du bandeau
        return gest_dashboard_data(request)
    context = _tet_contexte(request)                                   # ← corrigé (v103) : calcul déplacé dans _tet_contexte
    if context is None:
        return redirect('/')
    return render(request, template, context)


def _tet_contexte(request):
    """← ajout (v103) : TOUS les chiffres du tableau de bord technique, pour la période ?periode=…
    Utilisé par technics_dashboard ET par les rapports bailleurs (mêmes chiffres partout).
    Renvoie None si l'utilisateur n'a pas d'institution active."""
    context = basis(request)
    inst = context.get('actual_institution')
    if not inst:
        return None
    aujourd_hui = datetime.date.today()

    # --- ← corrigé (v98) : PÉRIODES DE SUIVI de la mise en œuvre (au lieu de l'année) ---
    #   Toutes les périodes qui ont des cibles ou des déclarations pour l'institution, dans l'ordre chronologique.
    #   ?periode=<id> : la situation est calculée « à la fin de » cette période (son année, ses périodes jusqu'à elle).
    #   Sans choix : la période en cours aujourd'hui, sinon la dernière commencée.  ?annee= reste accepté.
    valeurs_inst = IndicateurValeur.objects.filter(institution=inst, periode_ok__isnull=False,
                                                   type_donnee__in=('valeur', 'valeur_form'))
    ids_suivi = set(valeurs_inst.values_list('periode_ok_id', flat=True).distinct())
    cle_chrono = lambda p: (p.annee or 0, _tet_date(p.date_debut) or datetime.date.min, p.numero_ordre or 0, p.id)
    periodes_suivi = sorted(PeriodeOk.objects.filter(id__in=ids_suivi), key=cle_chrono)
    choix = request.GET.get('periode', '')
    borne = next((p for p in periodes_suivi if choix.isdigit() and p.id == int(choix)), None)
    if borne is None and request.GET.get('annee', '').isdigit():
        dans_annee = [p for p in periodes_suivi if p.annee == int(request.GET['annee'])]
        commencees_a = [p for p in dans_annee if (_tet_date(p.date_debut) or datetime.date.min) <= aujourd_hui]
        borne = (commencees_a or dans_annee or [None])[-1]
    if borne is None:
        en_cours = [p for p in periodes_suivi if p.date_debut and p.date_fin
                    and _tet_date(p.date_debut) <= aujourd_hui <= _tet_date(p.date_fin)]
        commencees_t = [p for p in periodes_suivi if (_tet_date(p.date_debut) or datetime.date.min) <= aujourd_hui]
        borne = (en_cours or commencees_t or periodes_suivi or [None])[-1 if not en_cours else 0]
    annee = borne.annee if borne else aujourd_hui.year
    annees = sorted({p.annee for p in periodes_suivi if p.annee}, reverse=True)
    # date de situation = fin de la période choisie (ou aujourd'hui si elle n'est pas finie)
    fin_borne = _tet_date(borne.date_fin) if borne and borne.date_fin else None
    date_situation = min(fin_borne, aujourd_hui) if fin_borne and fin_borne <= aujourd_hui else (fin_borne or aujourd_hui)

    # --- données de l'année (une seule requête) ---
    lignes = (valeurs_inst.filter(periode_ok__annee=annee, valeur__isnull=False)
              .values('indicateur_id', 'structure_id', 'periode_ok_id', 'type_donnee', 'valeur', 'reference_cible', 'etat_validation'))
    periodes = {p.id: p for p in PeriodeOk.objects.filter(id__in={l['periode_ok_id'] for l in lignes})}
    ordre = {pid: (p.numero_ordre or 0, _tet_date(p.date_debut) or datetime.date.min, pid) for pid, p in periodes.items()}
    # ← corrigé (v98) : une période compte « à date » si elle commence au plus tard à la fin de la période choisie
    #   (comparaison par dates : fonctionne même si mois et trimestres coexistent ; sinon par numéro d'ordre)
    if borne is not None and borne.date_fin:
        commencee = {pid: (_tet_date(p.date_debut) or datetime.date.min) <= _tet_date(borne.date_fin) for pid, p in periodes.items()}
    elif borne is not None:
        commencee = {pid: (p.numero_ordre or 0) <= (borne.numero_ordre or 0) for pid, p in periodes.items()}
    else:
        commencee = {pid: (_tet_date(p.date_debut) or datetime.date.min) <= aujourd_hui for pid, p in periodes.items()}

    indicateurs = {i.id: i for i in Indicateur.objects.filter(m_institution=inst).select_related('m_enti')}
    structures = {s.id: s for s in Structure.objects.filter(institution=inst)}

    # cible / réalisé par indicateur, par période et par structure
    cible = defaultdict(list)          # ind → [(ordre, v)]
    reel = defaultdict(list)
    cible_p = defaultdict(float)       # (ind, période) → v
    reel_p = defaultdict(float)
    cible_s = defaultdict(float)       # (ind, structure) → v
    reel_s = defaultdict(float)
    # ← ajout (v95) : valeurs détaillées pour la fiche latérale (agrégées ensuite selon type_aggregation)
    cible_pl, reel_pl = defaultdict(list), defaultdict(list)          # (ind, période) → [(structure, v)]
    cible_sl, reel_sl = defaultdict(list), defaultdict(list)          # (ind, structure) → [(ordre, v)]
    nb_decl, nb_valid = 0, 0
    attendus, recus = set(), set()     # ← ajout (v90) : complétude = (indicateur, structure, période échue) ciblés et déclarés
    decl_s = defaultdict(lambda: [0, 0])                               # ← ajout (v92) : structure → [déclarations, validées]
    valeurs_decl = defaultdict(list)                                   # ← ajout (v92) : indicateur → [(structure, période, valeur)]
    for l in lignes:
        iid, pid = l['indicateur_id'], l['periode_ok_id']
        if iid not in indicateurs:
            continue
        v = float(l['valeur'] or 0)
        if l['type_donnee'] == 'valeur':
            cible[iid].append((ordre[pid], v, pid)); cible_p[(iid, pid)] += v
            if l['structure_id']: cible_s[(iid, l['structure_id'])] += v
            cible_pl[(iid, pid)].append((l['structure_id'] or 0, v))
            if commencee[pid]: cible_sl[(iid, l['structure_id'] or 0)].append((ordre[pid], v))
            if commencee[pid]: attendus.add((iid, l['structure_id'], pid))
        elif not l['reference_cible']:
            reel[iid].append((ordre[pid], v, pid)); reel_p[(iid, pid)] += v
            if l['structure_id']: reel_s[(iid, l['structure_id'])] += v
            reel_pl[(iid, pid)].append((l['structure_id'] or 0, v))
            reel_sl[(iid, l['structure_id'] or 0)].append((ordre[pid], v))
            nb_decl += 1
            nb_valid += 1 if l['etat_validation'] else 0
            recus.add((iid, l['structure_id'], pid))
            decl_s[l['structure_id']][0] += 1
            decl_s[l['structure_id']][1] += 1 if l['etat_validation'] else 0
            valeurs_decl[iid].append((l['structure_id'], pid, v))

    # ← ajout (v92) : LIGNE DE BASE = cible enregistrée sans période (page « Cibles », colonne Départ)
    base_brute = defaultdict(list)
    for l in IndicateurValeur.objects.filter(institution=inst, type_donnee='valeur', periode_ok__isnull=True,
                                             valeur__isnull=False, indicateur_id__in=list(indicateurs)).values('indicateur_id', 'valeur'):
        base_brute[l['indicateur_id']].append((0, float(l['valeur'])))

    # ← ajout (v92) : ANNÉE PRÉCÉDENTE, aux mêmes périodes (mêmes numéros d'ordre que les périodes déjà commencées)
    ordres = {periodes[p].numero_ordre for p in periodes if commencee[p] and periodes[p].numero_ordre is not None}
    reel_n1 = defaultdict(list)
    if ordres:
        for l in IndicateurValeur.objects.filter(institution=inst, type_donnee='valeur_form', reference_cible=False, valeur__isnull=False,
                                                 periode_ok__annee=annee - 1, periode_ok__numero_ordre__in=ordres,
                                                 indicateur_id__in=list(indicateurs)).values('indicateur_id', 'valeur', 'periode_ok__numero_ordre'):
            reel_n1[l['indicateur_id']].append((l['periode_ok__numero_ordre'] or 0, float(l['valeur'])))

    # --- par indicateur ---
    lignes_ind = []
    chemins = {}                                                       # ← ajout (v90) : cache des chemins d'objectifs
    for iid, ind in indicateurs.items():
        mode = getattr(ind, 'type_aggregation', '')
        c_an = _tet_agreger([(o, v) for o, v, _ in cible[iid]], mode)
        if not c_an and getattr(ind, 'cible_contractuelle', None):
            c_an = float(ind.cible_contractuelle)                       # pas de cible par période : cible de la fiche
        c_date = _tet_agreger([(o, v) for o, v, p in cible[iid] if commencee[p]], mode) if cible[iid] else c_an
        r = _tet_agreger([(o, v) for o, v, _ in reel[iid]], mode)
        taux_an = round(r * 100 / c_an, 1) if c_an and r is not None else (0.0 if c_an else None)
        taux_date = round(r * 100 / c_date, 1) if c_date and r is not None else (0.0 if c_date else None)

        # ← ajout (v92) : ligne de base et progrès réel depuis le départ
        cumul = not any(k in (mode or '').lower() for k in ('moy', 'dern', 'last', 'max', 'min', 'avg'))   # indicateur qui s'additionne
        #   base de toutes les structures : additionnée pour un indicateur cumulatif, moyenne pour un taux
        base = _tet_agreger(base_brute.get(iid, []), 'Somme' if cumul else 'Moyenne') if base_brute.get(iid) else None
        progres = round((r - base) * 100 / (c_date - base), 1) if (base is not None and r is not None and c_date is not None and c_date != base) else None

        # ← ajout (v92) : projection en fin d'année au rythme actuel
        p_tot = {p for _, _, p in cible[iid]}
        p_ech = {p for p in p_tot if commencee[p]}
        if r is None or not c_an:
            proj = None
        elif cumul and p_tot and p_ech:
            proj = r * len(p_tot) / len(p_ech)                         # même rythme sur les périodes restantes
        else:
            proj = r                                                   # taux, moyenne, dernière valeur : on garde le niveau actuel
        taux_proj = round(proj * 100 / c_an, 1) if proj is not None and c_an else None
        statut_proj = None if taux_proj is None else ('ok' if taux_proj >= 100 else 'risque' if taux_proj >= 75 else 'hors')

        # ← ajout (v92) : évolution par rapport à l'année précédente (mêmes périodes)
        r_n1 = _tet_agreger(reel_n1.get(iid, []), mode) if reel_n1.get(iid) else None
        evol_n1 = round((r - r_n1) * 100 / abs(r_n1), 1) if (r is not None and r_n1) else None

        lignes_ind.append({
            'id': iid, 'nom': ind.nicename or ind.m_name, 'code': ind.m_name,
            'objectif': _tet_lib(ind.m_enti, 'm_nom') if ind.m_enti_id else 'Sans objectif',
            'objectif_id': ind.m_enti_id or 0,
            'cible': c_an, 'cible_date': c_date, 'realise': r,
            'taux': taux_an, 'taux_date': taux_date, 'statut': _tet_statut(taux_date),
            'frequence': getattr(ind, 'frequence_collecte', '') or '',
            'niveau': _tet_niveau(ind),                                                 # ← ajout (v90)
            'chemin': [(e.pk, _tet_lib(e, 'm_nom')) for e in _tet_chemin(ind.m_enti, chemins)] if ind.m_enti_id else [],
            'a_donnees': r is not None,
            'base': base, 'progres': progres,                                           # ← ajout (v92)
            'projection': proj, 'taux_proj': taux_proj, 'statut_proj': statut_proj,
            'realise_n1': r_n1, 'evol_n1': evol_n1,
        })
    lignes_ind.sort(key=lambda x: (x['taux_date'] is None, x['taux_date'] if x['taux_date'] is not None else 0))

    # --- par objectif ---
    par_obj = defaultdict(list)
    for x in lignes_ind:
        par_obj[(x['objectif_id'], x['objectif'])].append(x)
    objectifs = sorted(({'nom': nom, 'nb': len(xs), 'tet': _tet_moyenne([x['taux_date'] for x in xs]),
                         'retard': sum(1 for x in xs if x['statut'] == 'retard')}
                        for (oid, nom), xs in par_obj.items()), key=lambda o: (o['tet'] is None, -(o['tet'] or 0)))

    # --- par période (TET de chaque période) ---
    evolution = []
    for pid in sorted(periodes, key=lambda p: ordre[p]):
        taux = [reel_p.get((iid, pid), 0) * 100 / cible_p[(iid, pid)] for iid in indicateurs if cible_p.get((iid, pid))]
        evolution.append({'periode': _tet_lib(periodes[pid]), 'court': _tet_court(periodes[pid]), 'tet': _tet_moyenne(taux), 'nb': len(taux),
                          'commencee': commencee[pid]})

    # --- par structure ---
    par_struct = []
    for sid, s in structures.items():
        taux = [reel_s.get((iid, sid), 0) * 100 / c for (iid, s2), c in cible_s.items() if s2 == sid and c]
        if taux:
            par_struct.append({'nom': _tet_lib(s), 'tet': _tet_moyenne(taux), 'nb': len(taux)})
    par_struct.sort(key=lambda s: -s['tet'])

    statuts = defaultdict(int)
    for x in lignes_ind:
        statuts[x['statut']] += 1
    avec_cible = [x for x in lignes_ind if x['taux_date'] is not None]

    # ===== v90 ← ajout =====
    # 1. Performance par niveau de la chaîne des résultats
    niveaux_presents = [n for n in TET_NIVEAUX + ('Non précisé',) if any(x['niveau'] == n for x in lignes_ind)]
    par_niveau = []
    for n in niveaux_presents:
        xs = [x for x in lignes_ind if x['niveau'] == n]
        par_niveau.append({'niveau': n, 'nb': len(xs), 'tet': _tet_moyenne([x['taux_date'] for x in xs]),
                           'atteint': sum(1 for x in xs if x['statut'] == 'atteint'),
                           'retard': sum(1 for x in xs if x['statut'] == 'retard')})

    # 2. Matrice composantes × chaîne des résultats (composante = premier niveau de l'arbre du programme)
    compo = defaultdict(list)
    for x in lignes_ind:
        racine = x['chemin'][0] if x['chemin'] else (0, 'Sans composante')
        compo[racine].append(x)
    matrice = []
    for (cid, cnom), xs in sorted(compo.items(), key=lambda kv: kv[0][1]):
        cellules = []
        for n in niveaux_presents:
            ys = [x for x in xs if x['niveau'] == n]
            cellules.append({'tet': _tet_moyenne([y['taux_date'] for y in ys]), 'nb': len(ys)})
        matrice.append({'composante': cnom, 'cellules': cellules, 'tet': _tet_moyenne([x['taux_date'] for x in xs]), 'nb': len(xs)})

    # 3. Arbre hiérarchique du programme : composante → … → objectif → indicateurs
    def noeud(nid, nom):
        return {'id': nid, 'nom': nom, 'enfants': {}, 'indicateurs': []}
    arbre = noeud(0, 'Programme')
    for x in lignes_ind:
        n = arbre
        for eid, enom in (x['chemin'] or [(0, 'Sans objectif')]):
            n = n['enfants'].setdefault(eid, noeud(eid, enom))
        n['indicateurs'].append({'id': x['id'], 'nom': x['nom'], 'taux': x['taux_date'], 'statut': x['statut'], 'niveau': x['niveau']})

    def finaliser(n):
        enfants = [finaliser(e) for e in sorted(n['enfants'].values(), key=lambda e: e['nom'])]
        taux = [i['taux'] for i in n['indicateurs']]
        for e in enfants:
            taux += e['_taux']
        return {'nom': n['nom'], 'enfants': enfants, 'indicateurs': n['indicateurs'], '_taux': taux,
                'tet': _tet_moyenne(taux), 'nb': len(taux)}
    arbre = finaliser(arbre)

    # 4. Complétude des données (périodes déjà commencées)
    completude = round(len(attendus & recus) * 100 / len(attendus), 1) if attendus else None
    manquants_p = defaultdict(int)
    for (iid, sid, pid) in attendus - recus:
        manquants_p[pid] += 1

    # 4 bis. ← ajout (v92) : QUALITÉ DES DONNÉES par structure
    #   valeur anormale = négative, ou plus de 4 fois la médiane des déclarations du même indicateur
    aberrantes = defaultdict(int)
    liste_aberrantes = []
    for iid, vals in valeurs_decl.items():
        positives = sorted(v for _, _, v in vals if v > 0)
        med = positives[len(positives) // 2] if len(positives) >= 4 else None
        for sid, pid, v in vals:
            if v < 0 or (med and v > 4 * med):
                aberrantes[sid] += 1
                liste_aberrantes.append({'indicateur': indicateurs[iid].nicename or indicateurs[iid].m_name,
                                         'structure': _tet_lib(structures[sid]) if sid in structures else '—',
                                         'periode': _tet_lib(periodes[pid]), 'valeur': v, 'mediane': med})
    periodes_echues = [p for p in sorted(periodes, key=lambda p: ordre[p]) if commencee[p]]
    qualite = []
    for sid, s in structures.items():
        att = {(i, p) for (i, s2, p) in attendus if s2 == sid}
        if not att and not decl_s.get(sid):
            continue
        rec = {(i, p) for (i, s2, p) in attendus & recus if s2 == sid}
        nd, nv = decl_s.get(sid, [0, 0])
        compl = round(len(rec) * 100 / len(att), 1) if att else None
        valid = round(nv * 100 / nd, 1) if nd else None
        pct_ab = round(aberrantes.get(sid, 0) * 100 / nd, 1) if nd else 0
        morceaux = [x for x in (compl, valid, 100 - pct_ab if nd else None) if x is not None]
        cellules = []
        for p in periodes_echues:
            a = sum(1 for (i, s2, p2) in attendus if s2 == sid and p2 == p)
            r_ = sum(1 for (i, s2, p2) in attendus & recus if s2 == sid and p2 == p)
            cellules.append(round(r_ * 100 / a) if a else None)
        qualite.append({'nom': _tet_lib(s), 'attendus': len(att), 'recus': len(rec), 'completude': compl,
                        'validation': valid, 'aberrantes': aberrantes.get(sid, 0), 'declarations': nd,
                        'score': round(sum(morceaux) / len(morceaux)) if morceaux else None, 'cellules': cellules})
    qualite.sort(key=lambda q: (q['score'] is None, q['score'] if q['score'] is not None else 0))
    score_qualite = round(sum(q['score'] for q in qualite if q['score'] is not None) / max(1, sum(1 for q in qualite if q['score'] is not None))) if qualite else None

    # 4 ter. ← ajout (v92) : ACTIONS CORRECTIVES (modèle ActionCorrective ; ignoré tant qu'il n'est pas migré)
    actions, nb_actions_retard, nb_actions_ouvertes, personnels = [], 0, 0, []
    Modele = globals().get('ActionCorrective')
    if Modele is not None:
        try:
            for a in (Modele.objects.filter(institution=inst).select_related('indicateur', 'structure', 'responsable')
                      .order_by('statut', 'echeance', '-id')[:200]):
                ouverte = a.statut in ('a_faire', 'en_cours')
                en_retard = bool(ouverte and a.echeance and a.echeance < aujourd_hui)
                nb_actions_ouvertes += 1 if ouverte else 0
                nb_actions_retard += 1 if en_retard else 0
                actions.append({'obj': a, 'ouverte': ouverte, 'en_retard': en_retard,
                                'responsable': _tet_nom_personnel(a.responsable) if a.responsable_id else ''})   # ← corrigé (v92b)
            actions.sort(key=lambda x: (not x['en_retard'], not x['ouverte'], x['obj'].echeance or datetime.date.max))
        except Exception:                                              # table pas encore créée (migration à faire)
            actions, Modele = [], None
        try:
            # ← corrigé (v92b) : comptes actifs d'abord, puis par nom ; « (inactif) » signalé
            personnels = [{'id': p.id, 'nom': _tet_nom_personnel(p) + ('' if p.is_active else ' (inactif)'), 'actif': p.is_active}
                          for p in Personnel.objects.filter(actual_institution=inst).order_by('-is_active', 'nom', 'prenom')]
        except Exception:
            personnels = []

    # 4 quater. ← ajout (v95) : FICHE DÉTAILLÉE de chaque indicateur (panneau latéral) + COMPARAISON ENTRE STRUCTURES
    ordre_periodes = sorted(periodes, key=lambda p: ordre[p])
    noms_struct = {sid: _tet_lib(st) for sid, st in structures.items()}
    statut_lib = {'a_faire': 'À faire', 'en_cours': 'En cours', 'terminee': 'Terminée', 'abandonnee': 'Abandonnée'}
    fiches = {}
    for x in lignes_ind:
        iid = x['id']
        mode = getattr(indicateurs[iid], 'type_aggregation', '')
        par_periode = 'Somme' if not any(k in (mode or '').lower() for k in ('moy', 'avg')) else 'Moyenne'   # plusieurs structures, une période
        serie = []
        for pid in ordre_periodes:
            c = _tet_agreger(cible_pl.get((iid, pid), []), par_periode)
            r_ = _tet_agreger(reel_pl.get((iid, pid), []), par_periode) if (iid, pid) in reel_pl else None
            if c is None and r_ is None:
                continue
            serie.append({'p': _tet_lib(periodes[pid]), 'c': c, 'r': r_, 'ok': commencee[pid]})
        # comparaison entre structures : taux à date de chaque structure ciblée
        comp = []
        for sid in {s_ for (i, s_) in cible_sl if i == iid} | {s_ for (i, s_) in reel_sl if i == iid}:
            c = _tet_agreger(cible_sl.get((iid, sid), []), mode)
            r_ = _tet_agreger(reel_sl.get((iid, sid), []), mode)
            comp.append({'nom': noms_struct.get(sid, 'Sans structure'), 'c': c, 'r': r_,
                         'taux': round((r_ or 0) * 100 / c, 1) if c else None})
        avec_taux = sorted((s_ for s_ in comp if s_['taux'] is not None), key=lambda s_: -s_['taux'])
        comp = avec_taux + sorted((s_ for s_ in comp if s_['taux'] is None), key=lambda s_: s_['nom'])
        taux_s = [s_['taux'] for s_ in avec_taux]
        mediane = None
        if taux_s:
            t = sorted(taux_s); n = len(t)
            mediane = round(t[n // 2] if n % 2 else (t[n // 2 - 1] + t[n // 2]) / 2, 1)
        fiches[str(iid)] = {
            'id': iid, 'nom': x['nom'], 'code': x['code'], 'objectif': x['objectif'], 'niveau': x['niveau'],
            'frequence': x['frequence'], 'statut': x['statut'], 'base': x['base'], 'progres': x['progres'],
            'cible': x['cible'], 'cible_date': x['cible_date'], 'realise': x['realise'], 'taux': x['taux_date'],
            'taux_an': x['taux'], 'taux_proj': x['taux_proj'], 'statut_proj': x['statut_proj'],
            'realise_n1': x['realise_n1'], 'evol_n1': x['evol_n1'],
            'serie': serie, 'structures': comp,
            'meilleure': avec_taux[0] if avec_taux else None,
            'plus_faible': avec_taux[-1] if len(avec_taux) > 1 else None,
            'mediane': mediane, 'ecart': round(taux_s[0] - taux_s[-1], 1) if len(taux_s) > 1 else None,
            'au_dessus': sum(1 for t in taux_s if mediane is not None and t >= mediane),
            'actions': [{'titre': a['obj'].titre, 'statut': statut_lib.get(a['obj'].statut, a['obj'].statut),
                         'echeance': a['obj'].echeance.strftime('%d/%m/%Y') if a['obj'].echeance else '',
                         'retard': a['en_retard'], 'ouverte': a['ouverte'], 'responsable': a['responsable']}
                        for a in actions if a['obj'].indicateur_id == iid],
        }

    # 4 quinquies. ← ajout (v98) : STATISTIQUES PAR TYPE D'INDICATEUR (Impact, Effet, Produit, Activité)
    niveau_de = {x['id']: x['niveau'] for x in lignes_ind}
    stats_types = []
    for n in niveaux_presents:
        xs = [x for x in lignes_ind if x['niveau'] == n]
        att_n = {a for a in attendus if niveau_de.get(a[0]) == n}
        stats_types.append({
            'niveau': n, 'nb': len(xs), 'part': round(len(xs) * 100 / len(lignes_ind), 1) if lignes_ind else 0,
            'avec_cible': sum(1 for x in xs if x['taux_date'] is not None),
            'atteint': sum(1 for x in xs if x['statut'] == 'atteint'), 'voie': sum(1 for x in xs if x['statut'] == 'voie'),
            'surveiller': sum(1 for x in xs if x['statut'] == 'surveiller'), 'retard': sum(1 for x in xs if x['statut'] == 'retard'),
            'sans': sum(1 for x in xs if x['statut'] == 'sans'), 'hors': sum(1 for x in xs if x['statut_proj'] == 'hors'),
            'tet': _tet_moyenne([x['taux_date'] for x in xs]), 'projection': _tet_moyenne([x['taux_proj'] for x in xs]),
            'completude': round(len(att_n & recus) * 100 / len(att_n), 1) if att_n else None,
        })

    # 4 sexies. ← ajout (v98) : CROISEMENT ENTITÉS × TYPES D'INDICATEURS
    #   une ligne par entité du cadre logique à laquelle des indicateurs sont rattachés, regroupée sous sa composante
    par_entite = defaultdict(list)
    for x in lignes_ind:
        ch = x['chemin'] or [(0, 'Sans objectif')]
        par_entite[(ch[0], ch[-1], len(ch))].append(x)
    croisement = []
    for compo_cle in sorted({k[0] for k in par_entite}, key=lambda c: c[1]):
        lignes_c = sorted(((k, xs) for k, xs in par_entite.items() if k[0] == compo_cle), key=lambda kv: kv[0][1][1])
        tous = [x for _, xs in lignes_c for x in xs]
        def cellules(xs):
            return [{'nb': sum(1 for x in xs if x['niveau'] == n), 'tet': _tet_moyenne([x['taux_date'] for x in xs if x['niveau'] == n])}
                    for n in niveaux_presents]
        croisement.append({'composante': compo_cle[1], 'cellules': cellules(tous), 'nb': len(tous),
                           'tet': _tet_moyenne([x['taux_date'] for x in tous]),
                           'entites': [{'nom': k[1][1], 'est_composante': k[1] == k[0], 'cellules': cellules(xs), 'nb': len(xs),
                                        'tet': _tet_moyenne([x['taux_date'] for x in xs])} for k, xs in lignes_c]})

    # 5. Points d'attention (calculés à partir des chiffres ci-dessus)
    alertes = []
    retards = [x for x in lignes_ind if x['statut'] == 'retard']
    if retards:
        alertes.append({'niveau': 'danger', 'titre': f"{len(retards)} indicateur{'s' if len(retards) > 1 else ''} en retard",
                        'texte': ', '.join(f"{x['nom']} ({_tet_fr(x['taux_date'])} %)" for x in retards[:3]) + ('…' if len(retards) > 3 else ''),
                        'filtre': 'retard'})
    sans_donnees = [x for x in lignes_ind if x['taux_date'] is not None and not x['a_donnees']]
    if sans_donnees:
        alertes.append({'niveau': 'danger', 'titre': f"{len(sans_donnees)} indicateur{'s' if len(sans_donnees) > 1 else ''} avec cible mais sans aucune donnée",
                        'texte': ', '.join(x['nom'] for x in sans_donnees[:3]) + ('…' if len(sans_donnees) > 3 else '')})
    if completude is not None and completude < 80:
        pire = max(manquants_p, key=manquants_p.get) if manquants_p else None
        alertes.append({'niveau': 'warn', 'titre': f"Seulement {_tet_fr(completude)} % des données attendues ont été reçues",
                        'texte': f"{len(attendus - recus)} saisie(s) manquante(s), les chiffres sont donc incomplets"
                                 + (f", surtout sur {_tet_lib(periodes[pire])} ({manquants_p[pire]})" if pire else '') + '.'})
    hauts = [p for p in par_niveau if p['niveau'] in ('Activité', 'Produit') and p['tet'] is not None]
    bas = [p for p in par_niveau if p['niveau'] in ('Effet', 'Impact') and p['tet'] is not None]
    if hauts and bas:
        h, b = max(hauts, key=lambda p: p['tet']), min(bas, key=lambda p: p['tet'])
        if h['tet'] - b['tet'] >= 25:
            alertes.append({'niveau': 'warn', 'titre': "Les actions avancent, mais les résultats ne suivent pas encore",
                            'texte': f"{h['niveau']} : {_tet_fr(h['tet'])} % contre {b['niveau']} : {_tet_fr(b['tet'])} %. "
                                     f"Vérifiez que les actions mènent bien aux changements attendus, ou que ces changements sont simplement plus lents à venir."})
    faibles = [s for s in par_struct if s['tet'] < 50]
    if faibles:
        alertes.append({'niveau': 'warn', 'titre': f"{len(faibles)} structure{'s' if len(faibles) > 1 else ''} sous 50 %",
                        'texte': ', '.join(f"{s['nom']} ({_tet_fr(s['tet'])} %)" for s in sorted(faibles, key=lambda s: s['tet'])[:3])})
    sans_cible = [x for x in lignes_ind if x['statut'] == 'sans']
    if sans_cible:
        alertes.append({'niveau': 'info', 'titre': f"{len(sans_cible)} indicateur{'s' if len(sans_cible) > 1 else ''} sans cible pour {annee}",
                        'texte': "Sans cible, on ne peut pas savoir s'ils avancent. Ajoutez leurs cibles depuis le registre des indicateurs.", 'filtre': 'sans'})
    if nb_decl and nb_valid * 100 / nb_decl < 70:
        alertes.append({'niveau': 'info', 'titre': f"{round(100 - nb_valid * 100 / nb_decl)} % des déclarations ne sont pas validées",
                        'texte': "Des chiffres non vérifiés sont comptés dans le taux : faites-les valider."})
    hors = [x for x in lignes_ind if x['statut_proj'] == 'hors']           # ← ajout (v92)
    if hors:
        alertes.insert(1, {'niveau': 'danger', 'titre': f"{len(hors)} indicateur{'s' if len(hors) > 1 else ''} risque{'nt' if len(hors) > 1 else ''} de ne pas atteindre {'leur' if len(hors) > 1 else 'sa'} cible cette année",
                           'texte': "Si le rythme continue : " + ', '.join(f"{x['nom']} (≈ {_tet_fr(x['taux_proj'])} %)" for x in sorted(hors, key=lambda x: x['taux_proj'])[:3]) + ('…' if len(hors) > 3 else ''),
                           'filtre': 'hors'})
    if nb_actions_retard:
        alertes.insert(0, {'niveau': 'danger', 'titre': f"{nb_actions_retard} action{'s' if nb_actions_retard > 1 else ''} corrective{'s' if nb_actions_retard > 1 else ''} en retard",
                           'texte': "Échéance dépassée sans clôture. Relancez les responsables.", 'onglet': 'actions'})
    if liste_aberrantes:
        alertes.append({'niveau': 'warn', 'titre': f"{len(liste_aberrantes)} valeur{'s' if len(liste_aberrantes) > 1 else ''} anormale{'s' if len(liste_aberrantes) > 1 else ''} à vérifier",
                        'texte': ', '.join(f"{a['indicateur']} · {a['structure']} ({_tet_fr(a['valeur'])})" for a in liste_aberrantes[:2]) + ('…' if len(liste_aberrantes) > 2 else ''),
                        'onglet': 'qualite'})
    if not alertes:
        alertes.append({'niveau': 'ok', 'titre': "Aucun point d'attention", 'texte': "Les indicateurs avancent conformément aux cibles."})

    # 6. Indicateurs : cibles et réalisations (graphique)
    cibles_real = [{'nom': x['nom'], 'cible': x['cible_date'], 'realise': x['realise'] or 0, 'taux': x['taux_date']}
                   for x in sorted(avec_cible, key=lambda x: x['nom'])]

    context.update({
        'annee': annee, 'annees': annees or [annee],
        'tet': _tet_moyenne([x['taux_date'] for x in avec_cible]),
        'tet_annuel': _tet_moyenne([x['taux'] for x in avec_cible]),
        'nb_indicateurs': len(lignes_ind), 'nb_avec_cible': len(avec_cible),
        'statuts': dict(statuts),
        'nb_declarations': nb_decl, 'pct_valide': round(nb_valid * 100 / nb_decl) if nb_decl else None,
        'indicateurs_tet': lignes_ind, 'objectifs_tet': objectifs, 'structures_tet': par_struct,
        'tet_json': {'evolution': evolution, 'statuts': dict(statuts), 'fiches': fiches,       # ← ajout (v95) : fiches
                     'structures': par_struct[:12], 'objectifs': objectifs,
                     'arbre': arbre, 'cibles_real': cibles_real},                 # ← ajout (v90)
        'par_niveau': par_niveau, 'niveaux_presents': niveaux_presents,         # ← ajout (v90)
        'matrice': matrice, 'alertes': alertes,
        'completude': completude, 'nb_attendus': len(attendus), 'nb_recus': len(attendus & recus),
        # ← ajout (v92)
        'tet_projection': _tet_moyenne([x['taux_proj'] for x in lignes_ind if x['taux_proj'] is not None]),
        'nb_hors': len(hors), 'nb_risque': sum(1 for x in lignes_ind if x['statut_proj'] == 'risque'),
        'avec_base': sum(1 for x in lignes_ind if x['base'] is not None),
        'avec_n1': sum(1 for x in lignes_ind if x['realise_n1'] is not None),
        'qualite': qualite, 'score_qualite': score_qualite, 'aberrantes': liste_aberrantes[:30],
        'periodes_echues': [_tet_lib(periodes[p]) for p in periodes_echues],
        'actions': actions, 'nb_actions_retard': nb_actions_retard, 'nb_actions_ouvertes': nb_actions_ouvertes,
        'actions_actives': Modele is not None, 'personnels': personnels,
        'structures_choix': [{'id': sid, 'nom': _tet_lib(s)} for sid, s in sorted(structures.items(), key=lambda kv: _tet_lib(kv[1]))],
        'aujourd_hui': aujourd_hui,
        'date_situation': date_situation,
        # ← ajout (v98) : frise des périodes de suivi
        'periode_choisie': borne, 'periode_choisie_lib': _tet_lib(borne) if borne else '',
        'periode_choisie_court': _tet_court(borne) if borne else '',          # ← ajout (v102)
        'periodes_suivi': [{'id': p.id, 'lib': _tet_lib(p), 'court': _tet_court(p), 'plage': _tet_plage(p), 'a_venir': bool(p.date_debut and _tet_date(p.date_debut) > aujourd_hui),   # ← ajout (v102)
                            'annee': p.annee, 'choisie': borne is not None and p.id == borne.id,
                            'passee': borne is not None and cle_chrono(p) <= cle_chrono(borne),
                            'en_cours': bool(p.date_debut and p.date_fin and _tet_date(p.date_debut) <= aujourd_hui <= _tet_date(p.date_fin))}
                           for p in periodes_suivi],
        'stats_types': stats_types, 'croisement': croisement,
        # ← ajout (v103) : pour les rapports bailleurs
        'par_niveau_tet': par_niveau, 'qualite_tet': qualite, 'evolution_tet': evolution,
    })
    return context


ACTION_STATUTS = ('a_faire', 'en_cours', 'terminee', 'abandonnee')


def _action_retour(request, onglet='actions'):
    """Retour au tableau de bord, sur l'onglet Actions."""
    retour = (request.META.get('HTTP_REFERER') or '/dashboard-technics/').split('#')[0]
    return redirect(retour + '#' + onglet)


@login_required(login_url='/log_account')
@require_POST
def action_creer(request):
    context = basis(request)
    inst = context.get('actual_institution')
    if not inst:
        return redirect('/')
    titre = (request.POST.get('titre') or '').strip()
    if not titre:
        dj_messages.error(request, "Donnez un titre à l'action corrective.")
        return _action_retour(request)

    def _id(nom):
        v = request.POST.get(nom, '')
        return int(v) if v.isdigit() else None

    # chaque lien est vérifié : uniquement des objets de l'institution active
    indicateur = Indicateur.objects.filter(id=_id('indicateur'), m_institution=inst).first() if _id('indicateur') else None
    structure = Structure.objects.filter(id=_id('structure'), institution=inst).first() if _id('structure') else None
    responsable = Personnel.objects.filter(id=_id('responsable'), actual_institution=inst).first() if _id('responsable') else None
    echeance = None
    try:
        if request.POST.get('echeance'):
            echeance = datetime.date.fromisoformat(request.POST['echeance'])
    except ValueError:
        dj_messages.warning(request, "Date d'échéance invalide : l'action est enregistrée sans échéance.")

    ActionCorrective.objects.create(
        institution=inst, indicateur=indicateur, structure=structure, titre=titre[:255],
        description=(request.POST.get('description') or '').strip(), responsable=responsable, echeance=echeance,
        cree_par=getattr(request.user, 'personnel', None))
    dj_messages.success(request, f"Action « {titre[:60]} » enregistrée.")
    return _action_retour(request)


@login_required(login_url='/log_account')
@require_POST
def action_statut(request, id):
    context = basis(request)
    inst = context.get('actual_institution')
    action = ActionCorrective.objects.filter(id=int(id), institution=inst).first()
    statut = request.POST.get('statut', '')
    if action is None:
        dj_messages.error(request, "Action introuvable dans votre institution.")
    elif statut not in ACTION_STATUTS:
        dj_messages.error(request, "Statut inconnu.")
    else:
        action.statut = statut
        action.save(update_fields=['statut', 'date_maj'])
        dj_messages.success(request, f"« {action.titre[:60]} » : {dict(ActionCorrective.STATUTS)[statut].lower()}.")
    return _action_retour(request)


def technicals(request):

    template = 'technicals.html'

    context = basis(request)

    return render(request, template, context)


def indicator_entities(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    
    # 1. Récupérer et trier la liste par m_enti
    # C'est CRUCIAL pour que groupby fonctionne correctement.
    tous_les_indicateurs = Indicateur.objects.filter(m_institution=actual_institution).order_by('m_enti')

    indicateurvaleur = IndicateurValeur.objects.filter(type_donnee='cible')

    objectifs = IndicateurValeur.objects.filter(type_donnee='valeur_form')

    # 2. Grouper les indicateurs par m_enti
    # La clé de regroupement est l'attribut 'm_enti'
    grouped_indicators = {}
    for key, group in groupby(tous_les_indicateurs, key=attrgetter('m_enti')):
        # key est la valeur de m_enti (l'entité)
        # group est la liste des indicateurs associés à cette entité
        grouped_indicators[key] = list(group)

      

    # 3. Mettre le dictionnaire groupé dans le contexte
    context['grouped_indicators'] = grouped_indicators

    context['indicateurvaleur'] = indicateurvaleur

    context['objectifs']  = objectifs


    # Les variables heure_actuelle et valeur_aleatoire sont inutiles ici, mais je les laisse commentées.
    # heure_actuelle = datetime.datetime.now().strftime("%H:%M:%S")
    # valeur_aleatoire = random.randint(100, 999)

    return render(request, 'indicator_entities.html', context)


def financement_budget(request):
   
    try:
        context= basis(request)
        actual_institution = context['actual_institution']

        data = FinancementOperation.objects.values('source_financement__nom').annotate(
            y=Sum('montant_attribue')
        ).filter(institution = actual_institution).order_by('source_financement__nom')


        chart_data = [
            {'name': item['source_financement__nom'], 'y': float(item['y'])}
            for item in data
        ]
        
        return JsonResponse(chart_data, safe=False)
    except Exception as e:
        # Handle potential errors and return a helpful message
        return JsonResponse({'error': str(e)}, status=500)


def repartition_financement_budget(request):
    
    try:
        context = basis(request)
        actual_institution = context['actual_institution']

        data = FinancementOperation.objects.values('source_financement__nom').annotate(
            montant_declare_sum=Sum('montant_attribue'),
            montant_valide_sum=Sum('montant_valide'),
            montant_planifie_sum=Sum('montant_declare')
        ).filter(institution = actual_institution).order_by('source_financement__nom')


        chart_data = [
            {
                'name': item['source_financement__nom'],
                'montant_declare': float(item['montant_declare_sum'] or 0),
                'montant_valide': float(item['montant_valide_sum'] or 0),
                'montant_planifie': float(item['montant_planifie_sum'] or 0),
            }
            for item in data
        ]

        return JsonResponse(chart_data, safe=False)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def budget_valid(request):
    context = basis(request)
    actual_institution = context['actual_institution']   # corrigé : variable non définie
    context['actual_institution'] = actual_institution

    institution = Institution.objects.values('taux_financier_valide').filter(id=getattr(actual_institution, 'id', actual_institution))
    data = list(institution.values())
    return JsonResponse({'data': data, 'success': True})


"""

// **************** IMPLEMENTATION DES API POUR MOBILE *****************//

// **************** IMPLEMENTATION DES API POUR MOBILE *****************//

// **************** IMPLEMENTATION DES API POUR MOBILE *****************//

"""


def changeStatus(request):
    """
    Met à jour le statut d'une institution en fonction des données du formulaire POST.
    """
    # Seules les requêtes POST sont traitées
    if request.method == 'POST':
        try:
            # Assurez-vous que la fonction 'basis' est correctement définie et accessible.
            context = basis(request)
            actual_institution_id = context['actual_institution'].id

            # Récupérer les valeurs des cases à cocher.
            # Si une case est cochée, 'get' renvoie la valeur 'on'.
            # Si elle n'est pas cochée, 'get' renvoie None.
            is_step = request.POST.get('is_step')
            is_frequency = request.POST.get('is_frequency')
            
            # Récupérer l'objet Institution en utilisant l'ID
            institution = Institution.objects.get(id=int(actual_institution_id))

            # Mettre à jour les attributs de l'objet en fonction des cases à cocher
            if is_step:
                institution.is_step = True
            else:
                institution.is_step = False

            if is_frequency:
                institution.is_frequency = True
            else:
                institution.is_frequency = False

            # Sauvegarder l'objet Institution mis à jour.
            # Cette ligne doit être en dehors des 'if/else' pour être toujours exécutée.
            institution.save()

            dj_messages.success(request, 'changement de status réalisé avec succès')
        except Exception as e:
            # Capturer et afficher les erreurs pour le débogage
            dj_messages.error(request, f'erreur survenue: {e}')
    
    # Rediriger l'utilisateur vers la page précédente
    return redirect(request.META.get('HTTP_REFERER', '/'))


@require_http_methods(["POST"])
def save_etape(request):
    context=basis(request)
  
    # Check for the 'HX-Request' header to detect an HTMX request
    if request.headers.get('HX-Request'):
        # Get data from the POST request
        intitule = request.POST.get('intitule')
        progression = request.POST.get('progression')
        duree_faible = request.POST.get('duree_faible')
        duree_moyenne = request.POST.get('duree_moyenne')
        duree_grande = request.POST.get('duree_grande')
        nature_id = request.POST.get('nature')
        institution = request.POST.get('institution','')

        description = request.POST.get('description',None)

        numero_ordre = request.POST.get('numero_ordre')

        institution_ids = Institution.objects.get(id=int(institution))
        
        # Get the related Nature object
        try:
            nature = NatureOperation.objects.get(pk=nature_id)
        except NatureOperation.DoesNotExist:
            # Handle the case where the Nature object is not found
            return HttpResponse("Erreur: Nature introuvable.", status=400)
        
        # Create and save the new Etape object
        try:
            new_etape = Etape.objects.create(
                intitule=intitule,
                progression=progression,
                duree_faible=duree_faible,
                duree_moyenne=duree_moyenne,
                duree_grande=duree_grande,
                nature=nature,
                institution = institution_ids,
                description = description,
                numero_ordre = numero_ordre
            
            )
        except Exception as e:
            # Handle potential database save errors
            return HttpResponse(f"Erreur lors de l'enregistrement : {e}", status=500)

        # Return a rendered template snippet for the new table row
        # This is the line you need to change 
        return render(request, 'etape.html', {'etapes': [new_etape]})
    
    # If not an HTMX request, return a simple response
    return HttpResponse(status=204) # 204 No Content


def add_nature_operation(request):
    if request.method == "POST":
     
        intitule = request.POST.get('intitule')
        description = request.POST.get('description')
        institution_id = request.POST.get('institution')

        # Basic validation to ensure required fields aren't empty
        if not intitule:
            return HttpResponse("L'intitulé est un champ obligatoire.", status=400)

        add_nature_operation = NatureOperation.objects.create(
            intitule=intitule,
            description=description,
            institution_id=institution_id
        )
        return render(request,
            'list_natures.html',
            {'nature': [add_nature_operation]}
        )

    return HttpResponse("Méthode non autorisée.", status=405)


@require_http_methods(["DELETE"])
def delete_etape(request, id):
    # Utiliser get_object_or_404 pour gérer le cas où l'objet n'existe pas
    etape = get_object_or_404(Etape, id=id)

    dependent_models = [Operation, EtapeOperation]   # ← ajout : une étape planifiée dans une opération ne se supprime pas

    # Vérifier si l'étape est utilisée dans l'un de ces modèles
    for model in dependent_models:
        if model.objects.filter(etape=etape).exists():
           
            return HttpResponseForbidden("Cette étape ne peut pas être supprimée car elle est utilisée ailleurs.")

  
    etape.delete()

   
    return HttpResponse(status=200)


def get_duree_field(intensite):
    """Retourne le nom du champ en base de données selon l'intensité."""
    mapping = {
        'FAIBLE': 'duree_faible',
        'MOYENNE': 'duree_moyenne',
        'GRANDE': 'duree_grande'
    }
    return mapping.get(intensite)


def sum_duree(request):
    intensite = request.GET.get('intensite')
    context = basis(request)
    
    field = get_duree_field(intensite)
    total_duree = 0
    
    if field:
        total_duree = Etape.objects.all().aggregate(total=Sum(field))['total'] or 0   # ← référentiel commun

    context['total_duree'] = total_duree
    return render(request, 'configuration_admin.html', context)


def get_etape_form(request, id):
    etape = get_object_or_404(Etape, id=id)
    context = basis(request)
    actual_institution = context['actual_institution']
    nature = NatureOperation.objects.all()
    context = {'etape': etape,'nature':nature}
    return render(request, 'etape_edit_form.html', context)


def update_etape(request, id):
    if request.method == "PUT":
        etape = get_object_or_404(Etape, id=id)

        # Manually parse the URL-encoded data from the request body
        data = QueryDict(request.body)

        # Get all fields
        intitule = data.get('intitule')
        progression = data.get('progression')
        duree_faible = data.get('duree_faible')
        duree_moyenne = data.get('duree_moyenne')
        duree_grande = data.get('duree_grande')
        nature_id = data.get('nature') # Get the ID from the select field
        description = data.get('description')

        numero_ordre = data.get('numero_ordre')


        entier = lambda v: int(v) if str(v or '').strip().lstrip('-').isdigit() else None   # ← corrigé : champ vide → None (plantait)
        etape.intitule = intitule or etape.intitule
        etape.progression = entier(progression) if entier(progression) is not None else etape.progression
        etape.duree_faible = entier(duree_faible)
        etape.duree_moyenne = entier(duree_moyenne)
        etape.duree_grande = entier(duree_grande)
        etape.description = description
        etape.numero_ordre = entier(numero_ordre) if entier(numero_ordre) is not None else etape.numero_ordre
        if nature_id:                                   # ← corrigé : « if nature_id is None » ne changeait jamais la nature
            etape.nature = get_object_or_404(NatureOperation, id=nature_id)

        etape.save()
        
        context = {'etape': etape}
        return render(request, 'etape_static_row.html', context)
    
    return HttpResponse(status=405)


def edit_structure_raci(request, id):
    if request.method == 'POST':
        try:
            # 1. Retrieve IDs from POST data, defaulting to None if key is missing/empty
            personnel_id = request.POST.get('perso')
            accountable_id = request.POST.get('accountable')
            consulted_id = request.POST.get('consulted')
            informed_id = request.POST.get('informed')

            # Initialize structure instances to None
            instance_structure_personnel = None
            instance_structure_accountable = None
            instance_structure_consulted = None
            instance_structure_informed = None

            # 2. Define a helper function to safely fetch the Structure instance
            def get_structure_instance(structure_id):
                if structure_id and structure_id.strip(): # Check if the ID is not None and not an empty string
                    try:
                        # Attempt to get the Structure object
                        return Structure.objects.get(id=int(structure_id))
                    except (ValueError, ObjectDoesNotExist):
                        # Catch if int() fails (not a number) or if object is not found
                        return None
                return None # Return None if the initial ID was empty or None

            # 3. Safely get the Structure instances
            instance_structure_personnel = get_structure_instance(personnel_id)
            instance_structure_accountable = get_structure_instance(accountable_id)
            instance_structure_consulted = get_structure_instance(consulted_id)
            instance_structure_informed = get_structure_instance(informed_id)

            # 4. Get the main Entity
            entity = Entity.objects.get(id=int(id))

            # 5. Assign the instances (can be None) to the entity fields
            entity.structure_responsable = instance_structure_personnel
            entity.structure_accountable = instance_structure_accountable
            entity.structure_consulted = instance_structure_consulted
            entity.structure_informed = instance_structure_informed

            # 6. Save the entity
            entity.save()

            dj_messages.success(request, 'Mise à jour réussie') # Successful update message

            return redirect(request.META.get('HTTP_REFERER','/'))
            
        except ObjectDoesNotExist as e:
            # Catch error if the main Entity doesn't exist
            dj_messages.error(request, f"Erreur de mise à jour: Entité non trouvée ou ID invalide.")
        except Exception as e:
            # Catch any other unexpected errors
            dj_messages.error(request, f'Erreur de mise à jour: {e}')
            
    # Redirect back if not a POST request or after an error/success
    return redirect(request.META.get('HTTP_REFERER','/'))


def edit_cible(request):
    if request.method == 'POST':
        try:
            indicateur_valeur = request.POST.get('indicateur_valeur')

            structure = request.POST.get('structure')

            cible = request.POST.get('cible')
            is_referent = request.POST.get('is_referent') is not None

            indicateurvaleur = IndicateurValeur.objects.get(id=int(indicateur_valeur))

            instance_structure = Structure.objects.get(id=int(structure))


            indicateurvaleur.valeur = cible

            indicateurvaleur.structure = instance_structure
            
            indicateurvaleur.reference_cible =is_referent

            indicateurvaleur.save()

            dj_messages.success(request,'Modification reussie')

        except Exception as e:

            dj_messages.error(request,f'erreur survenue:{e}')
    return redirect(request.META.get('HTTP_REFERER','/'))


class CustomLoginView(TokenObtainPairView):
    serializer_class = PersonnelEmailTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        # Cette ligne de code est fondamentale dans l'héritage de classe en Python et Django REST Framework.
        response = super().post(request, *args, **kwargs)

        if response.status_code == 200:
            # Extraction des tokens
            access_token = response.data.pop('access')
            refresh_token = response.data.pop('refresh')
            user_data = response.data.pop('user', 'mail')

          

            # Configuration des cookies
            response.set_cookie(
                key=settings.SIMPLE_JWT['AUTH_COOKIE'],
                value=access_token,
                max_age=settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds(),
                secure=settings.SIMPLE_JWT['AUTH_COOKIE_SECURE'],
                httponly=settings.SIMPLE_JWT['AUTH_COOKIE_HTTP_ONLY'],
                samesite=settings.SIMPLE_JWT['AUTH_COOKIE_SAMESITE'],
                path=settings.SIMPLE_JWT['AUTH_COOKIE_PATH'],
            )

            response.set_cookie(
                key=settings.SIMPLE_JWT['AUTH_COOKIE_REFRESH'],
                value=refresh_token,
                max_age=settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds(),
                secure=settings.SIMPLE_JWT['AUTH_COOKIE_SECURE'],
                httponly=settings.SIMPLE_JWT['AUTH_COOKIE_HTTP_ONLY'],
                samesite=settings.SIMPLE_JWT['AUTH_COOKIE_SAMESITE'],
                path=settings.SIMPLE_JWT['AUTH_COOKIE_PATH'],
            )

            if user_data:
                response.data.update({'user': user_data})

        return response


class LogoutView(APIView):
    
    permission_classes = [IsAuthenticated]  # Permettre à tout le monde de se déconnecter
    def post(self, request):
        logout(request)

        response = Response(
            {'message': 'Déconnexion réussie'},
            status=status.HTTP_200_OK
        )

        # Suppression des cookies
        response.delete_cookie(settings.SIMPLE_JWT['AUTH_COOKIE'])
        response.delete_cookie(settings.SIMPLE_JWT['AUTH_COOKIE_REFRESH'])

        return response


def MatrixRACI(request):
    template = 'matrice.html'
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')

    # Opérations et structures
    operation = Operation.objects.filter(m_institution=actual_institution)
    structure = Structure.objects.filter(institution=actual_institution)
    
    # ✅ TOUTES les EntityType tâches de l'institution + leurs Entity
    task_entity_types = EntityType.objects.filter(
        is_tache=True,
        insitutionentities__m_institution=actual_institution  # Jointure
    ).distinct()
    
    # Toutes les Entity liées à ces EntityType tâches
    task_entities = Entity.objects.filter(
        m_type_entity__in=task_entity_types
    ).select_related('m_type_entity')
    
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt=maintenant, 
        personnel=request.user.personnel,
        etat = 0,
        m_institution = context['actual_institution'],
    ).count()
    context['operations_delay'] = operations_delay
    
    

    # Personnel unique
    personnels = Personnel.objects.filter(actual_institution=actual_institution)

    context.update({
        'operation': operation,
        'structure': structure,
        'nature': NatureOperation.objects.all(),
        'etapes': Etape.objects.all().order_by('numero_ordre', 'id'),      # ← référentiel commun à toutes les institutions
        'personnels': personnels,
        'members': personnels,
        'source_financement': SourceFinancement.objects.filter(institution=actual_institution),
        'categorie_operation': CategorieOperation.objects.filter(institution=actual_institution),
        'period': PeriodeOk.objects.all(),
        
        # ✅ NOUVEAU : Toutes les tâches pour la matrice RACI
        'task_entity_types': task_entity_types,
        'task_entities': task_entities,
    })

    return render(request, template, context)


def DeleteOperation(request, id, id2):
    try:
        with db_transaction.atomic():
            # 1️⃣ Récupération de l'opération et de la tâche
            operation_to_delete = get_object_or_404(Operation, id=int(id))
            tache = get_object_or_404(Entity, id=int(id2))

            # 2️⃣ Récupération des autres opérations
            other_operations = Operation.objects.filter(tache=tache).exclude(id=operation_to_delete.id)
            count_others = other_operations.count()

            # 3️⃣ Redistribution complète vers un total de 100
            if count_others > 0:
                list_ops = list(other_operations)
                total_a_repartir = Decimal("100.00")
                
                # Calcul de la part équitable arrondie à 2 décimales
                share = (total_a_repartir / Decimal(count_others)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                
                cumul = Decimal("0.00")
                for i, op in enumerate(list_ops):
                    if i < count_others - 1:
                        op.ponderation = share
                        cumul += share
                    else:
                        # La dernière opération prend le reste pour faire pile 100.00
                        op.ponderation = total_a_repartir - cumul
                    op.save()
            
            # 4️⃣ Suppression physique
            operation_to_delete.delete()

            
            dj_messages.success(request, "Opération supprimée. Pondérations redistribuées à 100%.")

        return redirect(f'/taches/{id2}/')

    except Exception as e:
        dj_messages.error(request, f"Erreur lors de la suppression : {str(e)}")
        return redirect(f'/taches/{id2}/')


def GeneratePdfMatriceRaci(request):
    context = basis(request)

    actual_institution = context['actual_institution']
    operation = Operation.objects.filter(m_institution=actual_institution)

    roles = ['R', 'A', 'C', 'I']

    html = render_to_string(
        'pdf/matricepdf.html',
        {
            'operation': operation,
            'actual_institution': actual_institution,
            'roles': roles
        }
    )

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="Matrice_RACI.pdf"'

    pisa_status = pisa.CreatePDF(
        html,
        dest=response,
        encoding='UTF-8',
    )

    if pisa_status.err:
        return HttpResponse("Erreur lors de la génération du PDF")

    return response


def UpdateRACI(request, id):
    operation = Operation.objects.get(id=id)

    if request.POST.get('personnel'):
        operation.personnel = Personnel.objects.get(id=request.POST['personnel'])

    if request.POST.get('accountable'):
        operation.accountable = Personnel.objects.get(id=request.POST['accountable'])

    if request.POST.get('consulted'):
        operation.consulted = Personnel.objects.get(id=request.POST['consulted'])

    if request.POST.get('informed'):
        operation.informed = Personnel.objects.get(id=request.POST['informed'])

    operation.save()
    dj_messages.success(request, "Mise à jour réussie")

    return redirect(request.META.get('HTTP_REFERER','/'))


journal = logging.getLogger('operaplus')


def _niveau(entity, institution):
    """Niveau de l'élément dans le cadre logique de l'institution (0 = le plus haut), ou None s'il n'en fait pas partie."""
    ie = InsitutionEntities.objects.filter(m_institution=institution, m_entity_type=entity.m_type_entity).first()
    return ie.m_hierachie if ie else None


def parents_possibles(entity, institution):
    """(nom du niveau au-dessus, [{'id', 'nom'}]) — vide si l'élément est au niveau le plus haut."""
    niveau = _niveau(entity, institution)
    if not niveau:                                             # None ou 0 : pas de parent possible
        return None, []
    dessus = InsitutionEntities.objects.filter(m_institution=institution, m_hierachie=niveau - 1).first()
    if not dessus:
        return None, []
    lignes = [{'id': e.id, 'nom': getattr(e, 'm_nom', None) or str(e)} for e in dessus.m_entity_type.lines() if e.id != entity.id]
    return str(dessus.m_entity_type), lignes


def parent_actuel(entity):
    lien = EntityHierachie.objects.filter(m_sub_entity=entity).select_related('m_sup_entity').first()
    return lien.m_sup_entity if lien else None


def _repartir_ponderation(parent):
    """Pondération équitable entre les enfants d'un parent (même règle qu'à la création)."""
    if parent is None:
        return
    ids = list(EntityHierachie.objects.filter(m_sup_entity=parent).values_list('m_sub_entity_id', flat=True))
    if ids:
        Entity.objects.filter(id__in=ids).update(ponderation=100 / len(ids))


def changer_parent(entity, nouveau_id, institution):
    """
    Rattache l'élément à un autre parent du niveau au-dessus.
    Ses sous-éléments, tâches et indicateurs le suivent (ils restent attachés à lui).
    Renvoie un message d'erreur, ou '' si tout va bien (y compris « rien à changer »).
    """
    nouveau_id = (nouveau_id or '').strip()
    if not nouveau_id.isdigit():
        return ''                                              # champ absent (niveau le plus haut) : rien à faire
    _, possibles = parents_possibles(entity, institution)
    if int(nouveau_id) not in {p['id'] for p in possibles}:
        return "Élément parent introuvable : choisissez-le dans la liste."
    ancien = parent_actuel(entity)
    if ancien and ancien.id == int(nouveau_id):
        return ''
    nouveau = Entity.objects.get(id=int(nouveau_id))
    EntityHierachie.objects.filter(m_sub_entity=entity).delete()
    EntityHierachie.objects.create(m_sup_entity=nouveau, m_sub_entity=entity)
    _repartir_ponderation(ancien)                              # les frères restants se partagent 100 %
    _repartir_ponderation(nouveau)                             # idem chez le nouveau parent
    return ''


def _enregistrer_attributs(request, champ_values):
    """Attributs dynamiques (champ_<id>). Une case à cocher absente = « False »."""
    for cv in champ_values:
        nom = f'champ_{cv.champ.id}'
        if cv.champ.type == 'boolean':
            cv.value = 'True' if request.POST.get(nom) else 'False'
        elif nom in request.POST:
            cv.value = (request.POST.get(nom) or '').strip()
        else:
            continue
        cv.save()


@login_required(login_url='/log_account')
def Update_Entity(request, id):
    template = 'edit_entities.html'
    context = basis(request)
    actual_institution = context.get('actual_institution')
    context['actual_institution'] = actual_institution

    entity = Entity.objects.filter(id=id).select_related('m_type_entity').first()
    # L'élément doit appartenir au cadre logique de VOTRE institution
    if not entity or _niveau(entity, actual_institution) is None:
        dj_messages.error(request, "Élément introuvable dans le cadre logique de votre institution.")
        return redirect('/configurations/')

    champ_values = ChampValue.objects.filter(entities=entity).select_related('champ')

    if request.method == 'POST':
        nom = (request.POST.get('nom') or '').strip()
        if not nom:
            dj_messages.error(request, "Le nom est obligatoire.")
        else:
            try:
                with db_transaction.atomic():
                    entity.m_nom = nom[:255]
                    entity.objectif = (request.POST.get('objectif') or '').strip()
                    entity.observation = (request.POST.get('observation') or '').strip()
                    entity.save()
                    _enregistrer_attributs(request, champ_values)
                    ancien = parent_actuel(entity)
                    erreur = changer_parent(entity, request.POST.get('parent_id'), actual_institution)
                    if erreur:
                        raise ValueError(erreur)
                nouveau = parent_actuel(entity)
                if nouveau and (not ancien or ancien.id != nouveau.id):
                    dj_messages.success(request, f"« {nom} » est maintenant rattaché à « {getattr(nouveau, 'm_nom', nouveau)} ». "
                                              f"Ses sous-éléments et indicateurs le suivent ; les pondérations ont été réparties à parts égales.")
                else:
                    dj_messages.success(request, f"« {nom} » a été mis à jour.")
                return redirect(request.path)
            except ValueError as e:
                dj_messages.error(request, str(e))
            except Exception:
                journal.exception("Modification de l'élément %s", entity.id)
                dj_messages.error(request, "Les modifications n'ont pas pu être enregistrées. Réessayez.")

    niveau_parent, possibles = parents_possibles(entity, actual_institution)
    context.update({
        'entity': entity,
        'champ_values': champ_values,
        'niveau_parent': niveau_parent,                      # ← ajout
        'parents_possibles': possibles,                      # ← ajout
        'parent_actuel': parent_actuel(entity),              # ← ajout
        'nb_sous_elements': EntityHierachie.objects.filter(m_sup_entity=entity).count(),
    })
    return render(request, template, context)


# Ancienne vue d'affichage : même comportement (évite deux codes à maintenir)
Update_Entities = Update_Entity


@csrf_exempt
@require_http_methods(["POST"])
def devise_create(request):
    if request.headers.get('HX-Request'): 
        try:
            context = basis(request)
            actual_institution = context['actual_institution']
            code = request.POST.get('code').upper()
            symbole = request.POST.get('symbole')
            nom = request.POST.get('nom')
            taux = float(request.POST.get('taux', 1.0))
           
            
            devise = Devise.objects.create(
                code=code,
                symbole=symbole,
                nom=nom,
                taux_change=taux,
               
                institution = actual_institution
            )
            devise.save()
            message = 'Devise Enregistrée avec succès'
            return redirect(request.META.get('HTTP_REFERER','/'))
        except Exception as e:  
            return JsonResponse({'error': str(e)}, status=500)
        
            
            
           
           
         
    return JsonResponse({'error': 'Requête invalide'}, status=400)


def toggle_devise(request, id):
    devise = get_object_or_404(Devise, id=id)

    # récupérer l'institution connectée
    context = basis(request)
    actual_institution = context['actual_institution']

    message = None
    current = actual_institution.devise  # devise actuellement active

    # 🟢 CAS 1 — aucune devise active → on l'active
    if current is None:
        actual_institution.devise = devise
        actual_institution.save()
        message = "La devise a été activée avec succès."

    # 🟡 CAS 2 — il clique sur la même devise → rien à changer
    elif current == devise:
        message = "Cette devise est déjà active."

    # 🔵 CAS 3 — une autre devise est déjà active → on la remplace
    else:
        actual_institution.devise = devise
        actual_institution.save()
        message = "La devise active a été modifiée."

    return render(
        request,
        "partials/devise_switch.html",
        {
            "devises": devise,
            "message": message
        }
    )


def save_entity(request):
        try:
            institution = Institution.objects.get(id=int(request.POST['institution']))
        except:
            institution = basis(request)['actual_institution']
        try:
            operation_aggregate = request.POST['ope_aggregate']
        except:
            entity_nom = request.POST['entity_nom']
            entity_hierachy = request.POST['entity_hierachy']
            fields_name = request.POST['fields_name']
            fields_type = request.POST['fields_type']
            rapp_fields_name = request.POST['fields_name2']
            rapp_fields_type = request.POST['fields_type2']
            names = request.POST.getlist('field_name[]')
            types = request.POST.getlist('field_type[]')
            if request.POST['entity_image'] == '0':
                entity_image = False
            else:
                entity_image = True
            edit_or_create = request.POST['edit_or_create']
            operation_aggregate = None
            enum_fields = request.POST['enum_fields']
        if operation_aggregate is None:
            if edit_or_create == 'e':
                edit_id = request.POST['edit_id']
                institutionEntity = InsitutionEntities.objects.get(id=int(edit_id))
                entity = institutionEntity.m_entity_type
                actual_fields = entity.fields()
                actual_values = entity.lines()
                for l in actual_values:
                    value = l.m_value_fields
                    tmp = ""
                    for f in fields_name.split("|")[:-1]:
                        if f not in actual_fields:
                            tmp += " |"
                        else:
                            tmp += str(l.get_value(f)) + "|"
                    l.m_value_fields = tmp
                    l.save()
            else:
                entity = EntityType(m_nom=entity_nom)
            entity.is_pic_represented = entity_image
            entity.m_nom = entity_nom
            entity.m_fields = fields_name
            entity.m_type_fields = fields_type
            entity.m_fields_rapported = rapp_fields_name
            entity.m_type_fields_rapp = rapp_fields_type
            entity.m_enum_values = enum_fields
            entity.indicateur_fields = request.POST['indicateurs_field']
            entity.save()
            # tache hierachy modifier
            hierachie = int(entity_hierachy) + 1

            # Decalage des Relations
            if edit_or_create != 'e':

                to_decaler = InsitutionEntities.objects.filter(m_hierachie__gte=hierachie, m_institution=institution)
                for d in to_decaler:
                    d.m_hierachie += 1
                    d.save()
                institutionEntity = InsitutionEntities(m_hierachie=hierachie, m_entity_type=entity,
                                                       m_institution=institution)
                if to_decaler.first() == None:
                    institutionEntity.m_entity_type.is_tache = True
                    institutionEntity.m_entity_type.save()
            else:
                institutionEntity.m_hierachie = hierachie
            institutionEntity.save()
        else:
            edit_or_create = request.POST['edit_or_create_O']
            aggregate_name = request.POST['aggregate_name']
            aggregate_fields_name = request.POST['aggregate_fields_name']
            aggregate_fields_type = request.POST['aggregate_fields_type']
            aggregate_rap_fields_name = request.POST['aggregate_rap_fields_name']
            aggregate_rap_fields_type = request.POST['aggregate_rap_fields_type']

            # Aggregates launching
            aggregates = institution.operations_modules()
            # Aggregates launching

            if aggregates == None:
                aggregates = Aggregate(m_institution=institution)

            aggregates.m_nom = aggregate_name
            aggregates.m_fields = aggregate_fields_name
            aggregates.m_type_fields = aggregate_fields_type
            aggregates.m_fields_rapported = aggregate_rap_fields_name
            aggregates.m_type_fields_rapp = aggregate_rap_fields_type
            aggregates.save()
        return redirect('/configurations/')


def up_to_date_entity(request):
    context = basis(request)
    institution = context['actual_institution']
    
    try:
        institution = Institution.objects.get(id=int(request.POST['institution']))
    except:
        institution = context['actual_institution']
    
    # Récupération des données
    fields_name_raw = request.POST.get('fields_name', '')
    fields_type_raw = request.POST.get('fields_type', '')
    
    fields_name = [name.strip() for name in fields_name_raw.split('|')[:-1] if name.strip()] if fields_name_raw else []
    fields_type = [typ.strip() for typ in fields_type_raw.split('|')[:-1] if typ.strip()] if fields_type_raw else []
    
    if not fields_name or len(fields_name) != len(fields_type):
        dj_messages.error(request, "❌ Données champs invalides")
        return redirect(request.META.get('HTTP_REFERER','/'))
    
    entity_id = int(request.POST['entity_id'])
    entitytype = EntityType.objects.get(id=entity_id)
    
    # Récupérer TOUS les champs existants de cette entité
    existing_champs = {champ.name.lower(): champ for champ in entitytype.champs.all()}
    
    updated_count = 0
    created_count = 0
    
    for name, typ in zip(fields_name, fields_type):
        name_clean = name.strip()
        typ_clean = typ.strip()
        
        if name_clean and typ_clean:
            # 🔍 Recherche du champ existant PAR NOM EXACT
            champ = existing_champs.get(name_clean.lower())
            
            if champ:
                # ✅ MODIFICATION des champs name ET type
                champ.name = name_clean
                champ.type = typ_clean
                champ.institution = institution
                champ.save(update_fields=['name', 'type', 'institution'])
                updated_count += 1
                dj_messages.success(request, f"✅ '{name_clean}' → {typ_clean} (MAJ)")
            else:
                # ✅ NOUVEAU champ
                Champ.objects.create(
                    entity=entitytype,
                    name=name_clean,
                    type=typ_clean,
                    institution=institution,
                    obligatoire=False
                )
                created_count += 1
                dj_messages.success(request, f"✅ '{name_clean}' → {typ_clean} (créé)")
    

    total = updated_count + created_count
    dj_messages.success(request, f"💾 {total} champs: {updated_count} modifiés, {created_count} créés")
    
    return redirect(request.META.get('HTTP_REFERER','/'))


def edit_entity_type(request, id):
    context = basis(request)
    actual_institution = context['actual_institution']
    entitytype = get_object_or_404(EntityType, id=id)
    
    if request.method == 'POST':
        try:
            # 1. Mise à jour du nom de l'entité
            entity_nom = request.POST.get('entity_nom', '').strip()
            if entity_nom:
                entitytype.m_nom = entity_nom
                entitytype.save(update_fields=['m_nom'])
                dj_messages.success(request, f"✅ Nom EntityType mis à jour: '{entity_nom}'")
            
            # 2. Mise à jour hiérarchie (optionnelle)
            entity_hierachy = request.POST.get('entity_hierachy', '-1')
            if entity_hierachy != '-1':
                try:
                    parent_entity = Institution.objects.get(id=int(entity_hierachy))
                    entitytype.m_hierachie = entity_hierachy
                    entitytype.save(update_fields=['m_hierachie'])
                    dj_messages.success(request, f"✅ Hiérarchie mise à jour")
                except:
                    dj_messages.warning(request, "⚠️ Hiérarchie invalide ignorée")
            
            # 3. Collecte des champs (name|name2|name3|)
            fields_name_raw = request.POST.get('fields_name', '')
            fields_type_raw = request.POST.get('fields_type', '')
            
            if fields_name_raw and fields_type_raw:
                fields_name = [name.strip() for name in fields_name_raw.split('|')[:-1] if name.strip()]
                fields_type = [typ.strip() for typ in fields_type_raw.split('|')[:-1] if typ.strip()]
                
                if len(fields_name) == len(fields_type):
                    # Champs existants
                    existing_champs = {c.name.lower(): c for c in entitytype.champs.all()}
                    updated = 0
                    created = 0
                    
                    # Mise à jour/création
                    for name, typ in zip(fields_name, fields_type):
                        if name and typ:
                            champ = existing_champs.get(name.lower())
                            if champ:
                                # UPDATE
                                champ.name = name
                                champ.type = typ
                                champ.save(update_fields=['name', 'type'])
                                updated += 1
                                existing_champs.pop(name.lower())
                            else:
                                # CREATE
                                Champ.objects.create(
                                    entity=entitytype,
                                    name=name,
                                    type=typ,
                                    institution=actual_institution,
                                    obligatoire=False
                                )
                                created += 1
                    
                    # Suppression des champs orphelins
                    for champ in existing_champs.values():
                        champ.delete()
                    
                    dj_messages.success(request, 
                        f"💾 Champs: {updated} modifiés, {created} créés, "
                        f"{len(existing_champs)} supprimés")
                else:
                    dj_messages.error(request, "❌ Données champs invalides")
            
            return redirect(request.META.get('HTTP_REFERER','/'))  # ou votre URL de redirection
            
        except Exception as e:
            dj_messages.error(request, f"❌ Erreur: {str(e)}")
            return redirect(request.META.get('HTTP_REFERER', '/'))
    
    # GET: Affichage du formulaire
    context = {
        'entitytype': entitytype,
        'champs': entitytype.champs.all(),
        'actual_institution': actual_institution,
        'selected_hierarchy': getattr(entitytype, 'm_hierachie', -1)
    }
    return render(request, request.META.get('HTTP_REFERER','/'), context)


def fonctionnalite(request):
    template = 'sites/fonctionnalite.html'
    return render(request, template)


def temoignage(request):
    template = 'sites/temoignage.html'
    return render(request, template)


def objectifs(request):
    template = 'sites/objectif.html'
    return render(request, template)


def institutionsList(request):
    template = 'sites/institution.html'
    institution = Institution.objects.all()
    context= {
        'institution':institution
    }
    return render(request, template, context)


@login_required # Sécurité : assure que seul un utilisateur connecté peut changer de mot de passe
def changepassword(request, personnel_id=None):
    if request.method == 'POST':
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        
        # 1. Vérification des champs
        if not password1 or not password2:
            dj_messages.error(request, 'Veuillez remplir tous les champs.')
            return redirect(request.META.get('HTTP_REFERER', '/'))

        # 2. Vérification de la correspondance
        if password1 != password2:
            dj_messages.error(request, 'Les mots de passe ne correspondent pas.')
            return redirect(request.META.get('HTTP_REFERER', '/'))

        # 3. Récupération de l'utilisateur
        # Si vous éditez un employé via une administration, utilisez personnel_id
        # Sinon, pour l'utilisateur connecté, utilisez request.user
        try:
            # Remplacez 'Personnel' par le nom de votre modèle si nécessaire
            # Si vous changez le mot de passe de l'utilisateur lié au personnel :
            user = User.objects.get(email=request.user.email) 
            
            # 4. Mise à jour
            user.set_password(password1)
            user.save()
            
            dj_messages.success(request, 'Mot de passe mis à jour avec succès.')
            return redirect('/log_account/')
            
        except User.DoesNotExist:
            dj_messages.error(request, 'Utilisateur introuvable.')
            return redirect(request.META.get('HTTP_REFERER', '/'))

    return redirect('/log_account/')


def NotificationSystem(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    template = 'notifications/alert.html'

    
    return render(request, template, context)


def liste_operations_retard(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if not actual_institution:
        return redirect('/no_institution/')
    maintenant = timezone.now()
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    operation = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    )
    operation = restreindre_a_la_vue(request, actual_institution, operation, en_retard=True,   # ← ajout : en retard à la date de la vue
                                     base=Operation.objects.filter(m_institution=actual_institution))
    context['operation'] = operation
    context['operations_delay'] = operations_delay

   
    
    template = 'operations-retards.html'
    
    return render(request, template, context)


def suggerer_commentaire(request):
    nom = request.POST.get('nom')
    suggestion = suggerer_commentaire_tache(nom)
    return JsonResponse({'commentaire': suggestion})


def performance_technique(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    
    # 1. Récupérer tous les indicateurs
    indicateurs = Indicateur.objects.filter(m_institution=actual_institution)
    total_indicateurs = indicateurs.count()
    
    performance_data = []
    atteints_count = 0 # Compteur pour le score global

    for ind in indicateurs:
        valeurs = IndicateurValeur.objects.filter(indicateur=ind)
        cible = valeurs.filter(reference_cible=True).first()
        reelle = valeurs.filter(reference_cible=False).order_by('-date_enregistrement').first() 

        if cible and reelle and cible.valeur != 0:
            # Taux de l'indicateur individuel
            taux_ind = (float(reelle.valeur) / float(cible.valeur)) * 100
            
            if taux_ind >= 100:
                atteints_count += 1 # On incrémente si la cible est atteinte
                statut, color = "Atteint", "success"
            elif taux_ind >= 80:
                statut, color = "En bonne voie", "warning"
            else:
                statut, color = "Critique", "danger"
                
            performance_data.append({
                'nom': ind.m_name,
                'taux': round(taux_ind, 2),
                'statut': statut,
                'color': color
            })

    # 2. Calcul du score de performance global de l'institution
    score_global = (atteints_count / total_indicateurs * 100) if total_indicateurs > 0 else 0

    return JsonResponse({
        'score_global': round(score_global, 2),
        'total': total_indicateurs,
        'atteints': atteints_count,
        'details': performance_data
    })


def PerformanceEvolutive(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    
    indicateurs = Indicateur.objects.filter(m_institution=actual_institution)
    total_indicateurs = indicateurs.count()
    
   
    stats = {
        "Atteint": 0,
        "En bonne voie": 0,
        "Critique": 0
    }
    performance_data = []

    for ind in indicateurs:
        valeurs = IndicateurValeur.objects.filter(indicateur=ind)
        cible = valeurs.filter(reference_cible=True).first()
        reelle = valeurs.filter(reference_cible=False).order_by('-date_enregistrement').first() 

        if cible and reelle and cible.valeur != 0:
            taux_ind = (float(reelle.valeur) / float(cible.valeur)) * 100
            
            if taux_ind >= 100:
                statut = "Atteint"
                color = "success"
                stats["Atteint"] += 1
            elif taux_ind >= 80:
                statut = "En bonne voie"
                color = "warning"
                stats["En bonne voie"] += 1
            else:
                statut = "Critique"
                color = "danger"
                stats["Critique"] += 1
                
            performance_data.append({
                'nom': ind.m_name,
                'taux': round(taux_ind, 2),
                'statut': statut,
                'color': color
            })

    return JsonResponse({
        'total': total_indicateurs,
        'atteints': stats["Atteint"],
        'score_global': round((stats["Atteint"] / total_indicateurs * 100), 2) if total_indicateurs > 0 else 0,
        # Formatage des données spécifiquement pour Highcharts
        'chart_data': [
            {'name': 'Atteints', 'y': stats["Atteint"], 'color': '#28a745'},
            {'name': 'En bonne voie', 'y': stats["En bonne voie"], 'color': '#ffc107'},
            {'name': 'Critiques', 'y': stats["Critique"], 'color': '#dc3545'}
        ]
    })


def update_entity_performance(request):
    context = basis(request)
    actual_institution = context['actual_institution']
    entities = Entity.objects.all()
    
    entities_to_update = [] # Liste pour stocker les objets modifiés

    for entity in entities:
        indicateurs = Indicateur.objects.filter(m_institution=actual_institution, m_enti=entity)
        total = indicateurs.count()
        
        if total > 0:
            reached = 0
            for ind in indicateurs:
                # On récupère les valeurs pour le calcul
                valeurs = IndicateurValeur.objects.filter(indicateur=ind)
                cible = valeurs.filter(reference_cible=True).first()
                reelle = valeurs.filter(reference_cible=False).order_by('-date_enregistrement').first()

                if cible and reelle and cible.valeur != 0:
                    if (float(reelle.valeur) / float(cible.valeur)) >= 1.0: # 1.0 = 100%
                        reached += 1
            
            entity.tet = round((reached / total) * 100, 2)
        else:
            entity.tet = 0
        
        entities_to_update.append(entity)

    # Mise à jour massive en 1 seule requête
    Entity.objects.bulk_update(entities_to_update, ['tet'])
    
    return redirect(request.META.get('HTTP_REFERER','/'))


def IndicatorEntity(request):
    context = basis(request)
    actual_institution = context['actual_institution'] # ou votre logique de filtrage
    entities = Entity.objects.all()
    
    categories = []
    data_total = []
    data_atteints = []

    for entity in entities:
        indicateurs = Indicateur.objects.filter(m_institution=actual_institution, m_enti=entity)
        total = indicateurs.count()
        reached = 0
        
        for ind in indicateurs:
            valeurs = IndicateurValeur.objects.filter(indicateur=ind)
            cible = valeurs.filter(reference_cible=True).first()
            reelle = valeurs.filter(reference_cible=False).order_by('-date_enregistrement').first()
            
            if cible and reelle and cible.valeur != 0:
                if (float(reelle.valeur) / float(cible.valeur)) >= 1.0:
                    reached += 1
        
        categories.append(entity.m_nom)
        data_total.append(total)
        data_atteints.append(reached)

    return JsonResponse({
        'categories': categories,
        'series': [
            {'name': 'Total Indicateurs', 'data': data_total, 'color': '#495057'},
            {'name': 'Atteints', 'data': data_atteints, 'color': '#28a745'}
        ]
    })


def delete_personnel(request, id):
    try:
        personnel = Personnel.objects.get(id=id)
        all_models = [Operation]  # Ajouter d'autres modèles si nécessaire
        for model in all_models:
            related_count = model.objects.filter(personnel=personnel).count()
            if related_count > 0:
                dj_messages.error(request, f"Impossible de supprimer {personnel.nom}. Il est référencé dans {related_count} enregistrements de {model.__name__}.")
                return redirect(request.META.get('HTTP_REFERER', '/'))
        personnel.delete()
        dj_messages.success(request, f"Le personnel {personnel.nom} a été supprimé avec succès.")
    except Personnel.DoesNotExist:
        dj_messages.error(request, "Le personnel demandé n'existe pas.")
    return redirect(request.META.get('HTTP_REFERER', '/'))


def no_institution(request):
    template = 'no_institution.html'
    projects = Institution.objects.filter(is_active=True)
    context = {

    'projects':projects,
    'personnel': Personnel.objects.count(),
    'package': Package.objects.all()
    }
    return render(request, template, context)


def retard_personnel(request):
    context = basis(request)
    template = 'tache-retard.html'
    actual_institution = context['actual_institution']

    maintenant = timezone.now()

    operation_echeance = Operation.objects.filter(date_echeance__lt = maintenant, m_institution = actual_institution)

    context['operation_echeance'] = operation_echeance
   

    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
        # personnel=request.user.personnel,
        m_institution = actual_institution,
        etat = 0
    ).count()
    context['operations_delay'] = operations_delay

   
    return render(request, template, context)


def register(request):
    template = 'register.html'
    context = {
        'MEAL_STEPS': [
            ('M', 'Monitoring', 'Collecte de données en temps réel.'),
            ('E', 'Evaluation', "Analyse d'impact et redevabilité."),
            ('AL', 'Accountability & Learning', 'Apprentissage continu et transparence.'),
        ]
    }
    return render(request, template, context)


def organigramme(request):
    personnel_list = Personnel.objects.all().order_by('id') # Toujours ordonner pour une pagination stable
    
    # On définit le nombre d'éléments par page (ex: 10)
    paginator = Paginator(personnel_list, 8) 
    
    # On récupère le numéro de la page actuelle depuis l'URL (ex: ?page=2)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = basis(request)
    # On remplace 'personnel' par 'page_obj' qui contient les objets de la page actuelle
    context['personnel'] = page_obj 
    
    template = 'organigramme.html'
    return render(request, template, context)


def async_tache_retard(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    maintenant = timezone.now()
    operations_delay = Operation.objects.filter(
        date_echeance__lt = maintenant, 
     
        m_institution = actual_institution,
        etat = 0
    ).count()
    return JsonResponse({'data': operations_delay})


def custom_page_not_found_view(request, exception):
    return render(request, "errors/404.html", {}, status=404)


def custom_error_view(request, exception=None):
    # Avoid complex logic or database queries here, as the server is in an error state
    return render(request, "errors/500.html", {}, status=500)


def Search_Personnel(request):
    data = basis(request)
    actual_institution = data.get('actual_institution')
    query = request.GET.get('q', '').strip()
    
    # 1. On commence par filtrer par l'institution (Sécurité S&E)
    # On suppose que ton modèle Personnel a une relation vers Institution
    queryset = Personnel.objects.filter(actual_institution=actual_institution)

    if query:
        # 2. On applique le filtre de recherche Nom OU Prénom au sein de cette institution
        personnel_filter = queryset.filter(
            Q(nom__icontains=query) | 
            Q(prenom__icontains=query)
        ).distinct()
    else:
        # 3. Si pas de recherche, on affiche tout le personnel de l'institution
        personnel_filter = queryset

    context = {
        'personnel_filter': personnel_filter,
        'query': query,
    }
    
    # Ajoute les données de basis(request) au contexte si nécessaire
    context.update(data)
    
    return render(request, 'filter-personnel.html', context)


def soft_delete_institution(institution_id, request=None):
    # corrigé : « request » n'existait pas ; l'erreur annulait la désactivation (retour arrière du bloc atomique)
    try:
        with db_transaction.atomic():
            institution = Institution.objects.get(id=institution_id)
            institution.is_active = False
            institution.save()
        if request is not None:
            dj_messages.success(request, f"Institution {institution.nom} ({institution.id}) désactivée avec succès.")
        return True
    except Institution.DoesNotExist:
        if request is not None:
            dj_messages.error(request, f"Institution {institution_id} introuvable.")
        return False


def MealAfrique(request):
    # Total du personnel
    personnel = Personnel.objects.count()

    # Récupération du nombre total de membres par pays
    country_counts = Personnel.objects.values('country') \
                                       .annotate(total=Count('id')) \
                                       .order_by('country')

    # Création d'un dictionnaire des pays avec leur code et le nombre de membres
    country_data = {
        country['country']: {
            'total': country['total'],
            'name': country['country'],  
        }
        for country in country_counts
    }

    # Nombre total de pays distincts
    total_countries = Personnel.objects.values('country').distinct().count()

    # Passage des données au template
    context = {
        'personnel': personnel,
        'country_data': country_data,
        'members': Personnel.objects.all(),
        'total_countries': total_countries, 
        'countries': countries,
    }

    return render(request, 'inscription.html', context)


def memberscountry(request, country):
    template = 'details-country.html'
    
    country_upper = country.upper()
    
    # --- Récupération du nom complet ---
    # Recherche le pays par son code (alpha_2)
    country_obj = pycountry.countries.get(alpha_2=country_upper)
    # Si trouvé, on prend le nom, sinon on garde le code
    country_name = country_obj.name if country_obj else country_upper
    
    country_members = Personnel.objects.filter(country=country_upper)
    country_members_female = country_members.filter(sexe="F").count()
    country_members_male = country_members.filter(sexe="H").count()
    
    context = {
        'members_count': country_members.count(),
        'member': country_members,
        'pays_code': country_upper,       # Le code (ex: FR)
        'pays_nom': country_name,         # Le nom complet (ex: France)
        'country_members_female': country_members_female,
        'country_members_male': country_members_male
    }
    
    return render(request, template, context)


logger = logging.getLogger(__name__)


def register_expert(request):
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Méthode non autorisée"}, status=405)

    try:
        email = request.POST.get('email')
        fullname = request.POST.get('fullname')
        
        if not email:
            return JsonResponse({"status": "error", "message": "L'email est requis"}, status=400)

        # 1. Gestion de l'utilisateur
        generator_password = None
        user_obj = User.objects.filter(username=email).first()

        if user_obj:
            expert = user_obj
        else:
            generator_password = get_random_string(length=12)
            expert = User.objects.create_user(
                username=email,
                email=email,
                first_name=fullname,
                password=generator_password
            )

        # 2. Mise à jour ou création du profil Personnel
        # Utilisation d'un dictionnaire pour les données afin de garder le code lisible
        personnel_data = {
            'tel': request.POST.get('whatsapp'),
            'country': request.POST.get('country'),
            'sexe': request.POST.get('gender'),
            'mail': email,
            'photo': request.FILES.get('photo'),
            'nom': fullname,
            'nationalite': request.POST.get('nationalite'),
            'parcours_meal': request.POST.get('parcours_meal'),
            'fonction': request.POST.get('skill'),
            'date_enregistrement': timezone.now()
        }

        # Générer le code seulement si le profil est créé pour la première fois
        personnel, created = Personnel.objects.get_or_create(bd_user=expert, defaults=personnel_data)
        
        if created:
            random_part = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
            personnel.code = f"MEAL-AF-{personnel_data['country']}-{random_part}"
            personnel.save()
        else:
            # Mise à jour des champs si l'utilisateur existait déjà
            for key, value in personnel_data.items():
                setattr(personnel, key, value)
            personnel.save()

        # 3. Envoi au Broker (Celery)
        # On n'envoie le mot de passe que s'il a été généré
        if generator_password:
            send_expert_registration_email.delay({
                'fullname': fullname,
                'email': email,
                'password': generator_password
            })


        request.session['identification_user'] = expert.email
        request.session['identification_password'] = expert.password
        return JsonResponse({"status": "success"})

    except Exception as e:
        # En production, utilisez un logger au lieu de retourner l'erreur brute
        return JsonResponse({"status": "error", "message": f"Une erreur est survenue: {str(e)}"}, status=400)


def group_member_by_country(request):
    # Comptage des membres par code pays (alpha_2)
    personnel = Personnel.objects.filter(country__isnull=False)\
        .values('country')\
        .annotate(total=Count('id'))

    results = {}
    for data in personnel:
        alpha2 = data['country'].lower() 
        try:
            country_info = pycountry.countries.get(alpha_2=alpha2.upper())
            if country_info:
                num_code = country_info.numeric.zfill(3)
                results[num_code] = {
                    'total': data['total'],
                    'flag_code': alpha2,          
                    'name': country_info.name       
                }
        except Exception as e:
           
            continue

    return JsonResponse(results)


def count_male_and_female(request):
    data = Personnel.objects.aggregate(
        male=Count('id', filter=Q(sexe='H')),
        female=Count('id', filter=Q(sexe='F'))
    )

    return JsonResponse(data)


def organisation_detail(request, slug):
    organisations = Groupe_institution.objects.get(slug = slug)

    template = 'detail-organisation.html'


    valeurs = [
        {'title': 'Rigueur', 'icon': '🎯', 'desc': 'Mesurer correctement, analyser objectivement et décider sur la base de preuves.'},
        {'title': 'Transparence', 'icon': '🤝', 'desc': 'Documenter, partager et garantir l’accès aux informations.'},
        {'title': 'Impact', 'icon': '📈', 'desc': 'Générer un impact réel et mesurable sur les populations.'},
        {'title': 'Innovation', 'icon': '💡', 'desc': 'Utiliser les outils digitaux et nouvelles approches pour moderniser le SE.'},
        {'title': 'Collaboration', 'icon': '🌐', 'desc': 'Partager expériences et bonnes pratiques avec les partenaires.'},
        {'title': 'Apprentissage', 'icon': '🧠', 'desc': 'Capitaliser sur les expériences et former les professionnels.'},
        {'title': 'Redevabilité', 'icon': '📋', 'desc': 'Rendre compte des actions, ressources et résultats obtenus.'},
    ]
    total = len(valeurs)
    for i, v in enumerate(valeurs):
       
        v['angle'] = (i * 360 / total) - 90

    

    timeline_items = [
        {"icon":"fa-chalkboard-user","title":"Webinaires et masterclass",
         "desc":"Organisation de sessions animées par des experts du Suivi-Évaluation, de la data et de la digitalisation pour partager expériences et méthodologies.","color":"bg-blue-500"},
        {"icon":"fa-graduation-cap","title":"Formations en Suivi-Évaluation",
         "desc":"Renforcement des capacités à travers des formations pour professionnaliser les acteurs du développement et améliorer les systèmes de suivi-évaluation.","color":"bg-orange-500"},
        {"icon":"fa-laptop-code","title":"Développement d’outils digitaux",
         "desc":"Modernisation du Suivi-Évaluation avec tableaux de bord, plateformes de collecte de données et outils d’analyse pour la prise de décision.","color":"bg-blue-600"},
        {"icon":"fa-book-open","title":"Publications et guides MEAL",
         "desc":"Guides méthodologiques, manuels et études de cas pour diffuser les bonnes pratiques et renforcer les capacités des professionnels.","color":"bg-orange-400"},
        {"icon":"fa-users","title":"Communauté de pratique",
         "desc":"Espace d’échange et de collaboration regroupant professionnels, ONG et projets pour l’apprentissage collectif.","color":"bg-blue-500"},
        {"icon":"fa-hand-holding-hand","title":"Appui aux organisations et projets",
         "desc":"Support technique pour améliorer la performance, la transparence et l’impact des interventions.","color":"bg-orange-500"},
        {"icon":"fa-robot","title":"Innovation en MEAL digital",
         "desc":"Utilisation de nouvelles technologies, IA et plateformes numériques pour transformer les données en décisions stratégiques.","color":"bg-blue-600"},
    ]
  

    mission_items = [
        {"text": "Renforcer systèmes MEAL", "icon": "gear"},
        {"text": "Améliorer transparence & performance", "icon": "chart"},
        {"text": "Professionnalisation Suivi-Évaluation", "icon": "briefcase"},
        {"text": "Culture décision basée sur données", "icon": "database"},
        {"text": "Outils & frameworks adaptés Afrique", "icon": "tool"},
        {"text": "Renforcement des capacités professionnelles", "icon": "users"},
        {"text": "Partage d’expériences & apprentissage collectif", "icon": "share"},
        {"text": "Redevabilité & performance des projets", "icon": "shield"},
    ]

    

    vision_words = [
        {"text": "Moderne", "icon": "cpu"},
        {"text": "Prospère", "icon": "chart"},
        {"text": "Racines", "icon": "leaf"},
        {"text": "Données", "icon": "database"},
        {"text": "Apprentissage", "icon": "book"},
        {"text": "Impact", "icon": "target"},
    ]

   

    context={
    'organisations':organisations,
    'organisation': Groupe_institution.objects.all(),
    'institution': Institution.objects.filter(groupe = organisations.id),
    "timeline_items": timeline_items,
    "vision_words": vision_words,
    "mission_items": mission_items,
    "valeurs": valeurs,
    "total_countries": Personnel.objects.values('country').distinct().count(),
    "members": Personnel.objects.count(),
    "institution_count": Institution.objects.filter(groupe = organisations.id).count()

    }

    return render(request, template, context)


def myCard(request):

    user_id = request.session.get('identification_user')
    if user_id:
        personnel = Personnel.objects.filter(bd_user = user_id).first()

        context={
        'personnel':personnel
        }
    else:
        return HttpResponse('donnee obselete')
    template = 'carte-adhesion.html'
    return render(request, template, context)


@csrf_exempt  
def check_email_ajax(request):
    if request.method == "POST":
        import json
        try:
            data = json.loads(request.body)
            email = data.get("email", "").strip()
        except json.JSONDecodeError:
            return JsonResponse({"exists": False, "error": "Données invalides"})

        if not email:
            return JsonResponse({"exists": False, "error": "Email vide"})

        try:
            personne = Personnel.objects.filter(mail=email).first()
            
            return JsonResponse({"exists": True, "code": personne.code})
        except Personnel.DoesNotExist:
            return JsonResponse({"exists": False})

    return JsonResponse({"exists": False, "error": "Méthode non autorisée"})


def Information_members(request, code):
    template = 'infos-member.html'

    personnel = get_object_or_404(Personnel, code=code)

    context ={
    'personnel':personnel
    }

    return render(request, template, context)


def EditProfil(request, code):
    template = 'edit-profil.html'

    personnel = Personnel.objects.get(code=code)

    context ={
    'personnel':personnel,
    'countries': countries,
    }

    return render(request, template, context)


def Updateprofil(request):
    if request.method == 'POST':
        try:
           
            nom = request.POST.get('fullname')
            nationalite = request.POST.get('nationalite')
            country = request.POST.get('country')
            personnel_id = request.POST.get('personnel')
            parcours_meal = request.POST.get('parcours_meal')
            fonction = request.POST.get('skill')
            tel = request.POST.get('whatsapp')
            mail = request.POST.get('email')

            
            instance_personnel = Personnel.objects.get(id=personnel_id)

           
            instance_personnel.nom = nom
            instance_personnel.nationalite = nationalite
            instance_personnel.pays = country
            instance_personnel.parcours_meal = parcours_meal
            instance_personnel.fonction = fonction
            instance_personnel.tel = tel
            instance_personnel.mail = mail

            
            if request.FILES.get('photo'):
                instance_personnel.photo = request.FILES.get('photo')

            instance_personnel.save()

           
            dj_messages.success(request, "Votre profil a été mis à jour avec succès.")
            return redirect(f'/Information-members/{instance_personnel.code}/')  # Remplacez 'profile' par l'URL de la page de profil

        except ObjectDoesNotExist:
            # Si l'objet Personnel n'existe pas, afficher un message d'erreur
            dj_messages.error(request, "Le profil demandé n'existe pas.")
            return redirect(request.META.get('HTTP_REFERER','/'))  # Ou toute autre page de votre choix

        except Exception as e:
            # Gérer toute autre exception (par exemple des erreurs liées à la base de données)
            dj_messages.error(request, f"Une erreur s'est produite : {str(e)}")
            return redirect(request.META.get('HTTP_REFERER','/'))

    # Si la méthode n'est pas POST, on redirige vers la page de profil ou la page d'édition
    return redirect(request.META.get('HTTP_REFERER','/'))  # Remplacez par l'URL d'édition du profil


def CountMembers(request):
    personnel = Personnel.objects.count()
    return JsonResponse({'personnel':personnel})


def Vision(request):
    vision_words = [
        {"text": "Moderne", "icon": "cpu"},
        {"text": "Prospère", "icon": "chart"},
        {"text": "Racines", "icon": "leaf"},
        {"text": "Données", "icon": "database"},
        {"text": "Apprentissage", "icon": "book"},
        {"text": "Impact", "icon": "target"},
    ]

    return render(request, 'vision.conf/vision.html', {
        'vision_words': vision_words,
    })


def Mission(request):
    mission_items = [
        {"text": "Renforcer systèmes MEAL", "icon": "gear"},
        {"text": "Améliorer transparence & performance", "icon": "chart"},
        {"text": "Professionnalisation Suivi-Évaluation", "icon": "briefcase"},
        {"text": "Culture décision basée sur données", "icon": "database"},
        {"text": "Outils & frameworks adaptés Afrique", "icon": "tool"},
        {"text": "Renforcement des capacités professionnelles", "icon": "users"},
        {"text": "Partage d’expériences & apprentissage collectif", "icon": "share"},
        {"text": "Redevabilité & performance des projets", "icon": "shield"},
    ]

    template = 'mission.conf/mission.html'
    return render(request, template, {'mission_items': mission_items})


def Domaine(request):
    template = 'domaine.conf/domaine.html'
    return render(request, template)


def Activite(request):
    timeline_items = [
        {"icon":"fa-chalkboard-user","title":"Webinaires et masterclass",
         "desc":"Organisation de sessions animées par des experts du Suivi-Évaluation, de la data et de la digitalisation pour partager expériences et méthodologies.","color":"bg-blue-500"},
        {"icon":"fa-graduation-cap","title":"Formations en Suivi-Évaluation",
         "desc":"Renforcement des capacités à travers des formations pour professionnaliser les acteurs du développement et améliorer les systèmes de suivi-évaluation.","color":"bg-orange-500"},
        {"icon":"fa-laptop-code","title":"Développement d’outils digitaux",
         "desc":"Modernisation du Suivi-Évaluation avec tableaux de bord, plateformes de collecte de données et outils d’analyse pour la prise de décision.","color":"bg-blue-600"},
        {"icon":"fa-book-open","title":"Publications et guides MEAL",
         "desc":"Guides méthodologiques, manuels et études de cas pour diffuser les bonnes pratiques et renforcer les capacités des professionnels.","color":"bg-orange-400"},
        {"icon":"fa-users","title":"Communauté de pratique",
         "desc":"Espace d’échange et de collaboration regroupant professionnels, ONG et projets pour l’apprentissage collectif.","color":"bg-blue-500"},
        {"icon":"fa-hand-holding-hand","title":"Appui aux organisations et projets",
         "desc":"Support technique pour améliorer la performance, la transparence et l’impact des interventions.","color":"bg-orange-500"},
        {"icon":"fa-robot","title":"Innovation en MEAL digital",
         "desc":"Utilisation de nouvelles technologies, IA et plateformes numériques pour transformer les données en décisions stratégiques.","color":"bg-blue-600"},
    ]
    return render(request, "activite.conf/activite.html", {"timeline_items": timeline_items})


def Valeur(request):
    valeurs = [
        {'title': 'Rigueur', 'icon': '🎯', 'desc': 'Mesurer correctement, analyser objectivement et décider sur la base de preuves.'},
        {'title': 'Transparence', 'icon': '🤝', 'desc': 'Documenter, partager et garantir l’accès aux informations.'},
        {'title': 'Impact', 'icon': '📈', 'desc': 'Générer un impact réel et mesurable sur les populations.'},
        {'title': 'Innovation', 'icon': '💡', 'desc': 'Utiliser les outils digitaux et nouvelles approches pour moderniser le SE.'},
        {'title': 'Collaboration', 'icon': '🌐', 'desc': 'Partager expériences et bonnes pratiques avec les partenaires.'},
        {'title': 'Apprentissage', 'icon': '🧠', 'desc': 'Capitaliser sur les expériences et former les professionnels.'},
        {'title': 'Redevabilité', 'icon': '📋', 'desc': 'Rendre compte des actions, ressources et résultats obtenus.'},
    ]
    total = len(valeurs)
    for i, v in enumerate(valeurs):
       
        v['angle'] = (i * 360 / total) - 90
    
    return render(request, 'valeur.conf/valeur.html', {'valeurs': valeurs})


def AboutUse(request):
    template ='about-use.conf/about-use.html'
    members = Personnel.objects.count()
    context ={
    'members': members,
    'institution_count': Institution.objects.count(),
    'total_countries':   Personnel.objects.values('country').distinct().count()

    }
    return render(request, template, context)


def fallback_response(message):
    message = message.lower()

    # 🔥 règles simples intelligentes
    if "bonjour" in message or "salut" in message:
        return "👋 Salut ! Je suis là même sans connexion à l'IA."

    if "prix" in message or "coût" in message:
        return "💰 Nos services sont flexibles. Contacte-nous pour plus de détails."

    if "qui es-tu" in message:
        return "🤖 Je suis un assistant IA (mode hors ligne activé)."

    if "aide" in message:
        return "🆘 Je peux répondre aux questions simples même sans internet."

    # fallback générique
    return "⚠️ Je suis actuellement en mode hors ligne. Réessaie plus tard pour une réponse intelligente."


def AnalyseIa(request,id):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')

    context['actual_institution'] = actual_institution
    context['indicateurs'] = Indicateur.objects.get(id=int(id))
    template = "ia-analyse.html"
    return render(request, template, context)


def license(request):
    template = 'license.html'
    context = {
    'abonnement': Abonnement.objects.all()
    }
    return render(request, template, context)


@login_required(login_url='/log_account')
@require_POST
def _txt(request, nom, longueur=150):
    return (request.POST.get(nom) or '').strip()[:longueur]


def _id(valeur):
    """'12' → 12 ; vide, '0' ou texte → None (plus de plantage sur int('abc'))."""
    valeur = (valeur or '').strip()
    return int(valeur) if valeur.isdigit() and int(valeur) > 0 else None


def _sexe(valeur):
    v = (valeur or '').strip().upper()[:1]
    return v if v in ('F', 'M') else ''


def _mot_de_passe(longueur=12):
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(longueur))


def _envoyer(request, sujet, gabarit, contexte, destinataire, erreur):
    """Envoie un e-mail APRÈS l'enregistrement en base ; en cas d'échec, message clair (détail dans le journal)."""
    def envoi():
        try:
            mail = EmailMessage(sujet, render_to_string(gabarit, contexte), settings.EMAIL_HOST_USER, [destinataire])
            mail.content_subtype = 'html'
            mail.send()
        except Exception:
            journal.exception("E-mail non envoyé à %s", destinataire)
            dj_messages.warning(request, erreur)
    db_transaction.on_commit(envoi)


def est_dans_institution(personnel, institution):
    """L'agent fait-il déjà partie de l'équipe de cette institution ?"""
    return (Personnel_Function.objects.filter(m_personnel=personnel, m_institution=institution).exists()
            or Personnel_Structure.objects.filter(m_personnel=personnel, m_structure__institution=institution).exists())


def _lier_structure(personnel, institution, structure):
    """Une structure par agent ET par institution (avant : on écrasait la structure prise dans n'importe quelle institution)."""
    liens = list(Personnel_Structure.objects.filter(m_personnel=personnel, m_structure__institution=institution).order_by('-id'))
    if liens:
        lien = liens[0]
        if lien.m_structure_id != structure.id:
            lien.m_structure = structure
            lien.save(update_fields=['m_structure'])
        Personnel_Structure.objects.filter(id__in=[l.id for l in liens[1:]]).delete()      # doublons
    else:
        Personnel_Structure.objects.create(m_personnel=personnel, m_structure=structure)


def _lier_fonction(personnel, institution, role, entite=None):
    """
    Une fonction par agent ET par institution.
    Remplace update_or_create, qui plantait (MultipleObjectsReturned) dès qu'il existait des doublons :
    on garde la ligne la plus récente, on supprime les autres.
    """
    lignes = list(Personnel_Function.objects.select_for_update()
                  .filter(m_personnel=personnel, m_institution=institution).order_by('-id'))
    if lignes:
        pf = lignes[0]
        pf.m_role = role
        if entite is not None:
            pf.m_entity = entite
        pf.save()
        Personnel_Function.objects.filter(id__in=[l.id for l in lignes[1:]]).delete()
    else:
        valeurs = {'m_personnel': personnel, 'm_institution': institution, 'm_role': role}
        if entite is not None:
            valeurs['m_entity'] = entite
        Personnel_Function.objects.create(**valeurs)


# ---------------------------------------------------------------------
#  Vue
# ---------------------------------------------------------------------
@login_required(login_url='/log_account')
@require_POST
def save_personnel_institution(request):
    context = basis(request)
    inst_actuelle = context.get('actual_institution')
    if not inst_actuelle or request.POST.get('generator') != 'p2':
        return redirect('/personnels/')

    edition = request.POST.get('edit_or_create') == 'e'

    # ===== 1. Lecture et vérifications =====
    r_nom = _txt(request, 'nom')
    r_prenom = _txt(request, 'prenom')
    r_mail = _txt(request, 'mail', 254).lower()
    r_tel = _txt(request, 'tel', 30)
    r_sexe = _sexe(request.POST.get('sexe'))
    r_poste = _txt(request, 'poste')
    r_img = request.FILES.get('photo')

    erreurs = []
    if not r_nom:
        erreurs.append('Le nom est obligatoire.')
    try:
        validate_email(r_mail)
    except ValidationError:
        erreurs.append('Adresse e-mail invalide.')
    if r_img and (r_img.size > 5 * 1024 * 1024 or not (getattr(r_img, 'content_type', '') or '').startswith('image/')):
        erreurs.append('La photo doit être une image de 5 Mo au maximum.')

    # Fonction et structure : uniquement celles de VOTRE institution
    r_role = Role.objects.filter(id=_id(request.POST.get('Fonction')), actual_institution=inst_actuelle).first()
    r_structure = Structure.objects.filter(id=_id(request.POST.get('Structure')), institution=inst_actuelle).first()
    if not edition and not r_role:
        erreurs.append('Choisissez la fonction de l’agent.')
    if not edition and not r_structure:
        erreurs.append('Choisissez la structure de l’agent : sans elle, il n’apparaît pas dans le registre.')

    if erreurs:
        for e in erreurs:
            dj_messages.error(request, e)
        return redirect('/personnels/')

    entite = None
    simple_user = _id(request.POST.get('simple_user'))
    if simple_user:
        entite = Entity.objects.filter(id=simple_user).first()

    try:
        with db_transaction.atomic():
            if edition:
                personnel = _modifier(request, inst_actuelle, r_nom, r_prenom, r_mail, r_tel, r_sexe, r_img)
                if personnel is None:
                    return redirect('/personnels/')
                statut = 'modifie'
            else:
                personnel, statut = _creer_ou_rattacher(request, inst_actuelle, r_nom, r_prenom, r_mail, r_tel, r_sexe, r_poste, r_img)
                if statut == 'deja':                        # déjà dans l'équipe : rien n'est modifié, on montre sa fiche
                    _montrer(request, personnel, statut)
                    return redirect('/personnels/')

            # ===== Structure et fonction dans CETTE institution =====
            if r_structure:
                _lier_structure(personnel, inst_actuelle, r_structure)
            if r_role:
                _lier_fonction(personnel, inst_actuelle, r_role, entite)

    except Exception:
        journal.exception("Enregistrement d'un agent (%s)", r_mail)
        dj_messages.error(request, "L'agent n'a pas pu être enregistré. Réessayez ; si le problème continue, contactez l'administrateur.")
        return redirect('/personnels/')

    _montrer(request, personnel, statut)
    return redirect('/personnels/')


def _montrer(request, personnel, statut):
    """Le registre ouvrira la fenêtre « fiche de l'agent » avec le message correspondant à la situation."""
    request.session['perso_saved'] = personnel.id
    request.session['perso_statut'] = statut


def _creer_ou_rattacher(request, inst, nom, prenom, mail, tel, sexe, poste, img):
    """
    Création d'un agent, en tenant compte de ceux qui existent déjà (même e-mail).
    Renvoie (fiche, statut) — statut : 'deja' (rien modifié), 'rattache', 'lie' ou 'nouveau'.
    """
    personnel = Personnel.objects.filter(mail__iexact=mail).first()
    utilisateur = User.objects.filter(email__iexact=mail).first() or (personnel.bd_user if personnel else None)

    # --- Cas 1 : déjà dans VOTRE équipe → on n'écrase rien ---
    if personnel and est_dans_institution(personnel, inst):
        return personnel, 'deja'

    # --- Cas 2 : connu ailleurs (fiche existante, autre institution) → ajouté à votre équipe, données personnelles intactes ---
    if personnel:
        if not personnel.bd_user and utilisateur:
            personnel.bd_user = utilisateur
            personnel.save(update_fields=['bd_user'])
        nom_affiche = f"{personnel.prenom or ''} {personnel.nom}".strip()
        _envoyer(request, f"Vous avez été ajouté(e) à l'équipe {getattr(inst, 'nom', '')}",
                 'mails/ajout_institution.html', {'name': nom_affiche, 'institution': inst}, mail,
                 f"{nom_affiche} a été ajouté(e), mais l'e-mail d'information n'a pas pu être envoyé.")
        return personnel, 'rattache'

    # --- Cas 3 : compte utilisateur existant sans fiche → fiche créée et reliée au compte ---
    mot_de_passe = None
    if not utilisateur:
        mot_de_passe = _mot_de_passe()
        utilisateur = User.objects.create_user(username=f"user_{secrets.token_hex(4)}", email=mail, password=mot_de_passe)

    # Sans photo : le champ reste vide ; les pages affichent alors le logo de l'institution (actual_institution.img).
    # (avant : une image générique « USR » était copiée dans chaque fiche)

    personnel = Personnel.objects.create(
        bd_user=utilisateur, nom=nom, prenom=prenom, mail=mail, photo=img, tel=tel, sexe=sexe,
        fonction=poste, actual_institution=inst,
    )

    nom_affiche = f"{prenom} {nom}".strip()
    if mot_de_passe:                                        # nouveau compte : identifiants par e-mail
        _envoyer(request, "Nouveau Compte Opera +", 'mails/new_personnel.html',
                 {'password': mot_de_passe, 'name': f"{nom} {prenom}".strip()}, mail,
                 f"Le compte de {nom_affiche} a été créé, mais l'e-mail avec ses identifiants n'a pas pu partir : "
                 f"faites-lui réinitialiser son mot de passe (« Mot de passe oublié »).")
        return personnel, 'nouveau'
    return personnel, 'lie'


def _modifier(request, inst, nom, prenom, mail, tel, sexe, img):
    """Modification d'une fiche de VOTRE institution. Renvoie la fiche, ou None (message déjà posé)."""
    personnel = Personnel.objects.filter(id=_id(request.POST.get('edit_id'))).select_for_update().first()
    if not personnel or not est_dans_institution(personnel, inst):
        dj_messages.error(request, "Fiche introuvable dans votre institution.")
        return None

    # L'e-mail sert d'identifiant : il ne doit appartenir à personne d'autre
    if (Personnel.objects.filter(mail__iexact=mail).exclude(id=personnel.id).exists()
            or User.objects.filter(email__iexact=mail).exclude(id=personnel.bd_user_id).exists()):
        dj_messages.error(request, f"L'adresse {mail} est déjà utilisée par un autre compte : rien n'a été modifié.")
        return None

    personnel.nom = nom
    if prenom:
        personnel.prenom = prenom
    personnel.mail = mail
    personnel.tel = tel
    if sexe:
        personnel.sexe = sexe
    if img:
        personnel.photo = img
    personnel.save()

    if personnel.bd_user and personnel.bd_user.email != mail:
        personnel.bd_user.email = mail
        personnel.bd_user.save(update_fields=['email'])

    return personnel

# =====================================================================================================
#  save_operation — VOTRE version, inchangée, sauf deux points :
#    · le bloc « Prévisions (Indicateurs) » qui créait les jalons est retiré : c'est désormais le rôle de save_jalons ;
#    · la réponse AJAX renvoie aussi operation_id, pour enchaîner sur /save_jalons/.
# =====================================================================================================
def save_operation(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    # Détection de la requête Fetch/AJAX
    is_ajax = request.headers.get('Accept') == 'application/json'

    try:
        r_tache_id = request.POST.get('tache')
        r_tache = Tache.objects.get(id=int(r_tache_id))
        
        # Helper pour récupérer le personnel unique
        def get_person(key):
            val = request.POST.get(key, "0")
            return Personnel.objects.get(id=int(val)) if val != "0" and val else None

        r_perso = get_person('perso')
        r_accountable = get_person('accountable')
        
        # Récupération des listes de checkboxes
        r_consulted = request.POST.getlist('consulted')
        r_informed = request.POST.getlist('informed')
        source_ids = request.POST.getlist('source_financement')

        # Dates et infos de base
        date_debut = request.POST.get('date_debut', '').strip()
        date_echeance_str = request.POST.get('date_echeance', '').strip()
        mois = request.POST.get('mois')
        structure_id = request.POST.get('structure', '').strip()
        
        instance_structure = None
        if structure_id and structure_id.isdigit():
            instance_structure = Structure.objects.get(id=int(structure_id))

        # Logique financière et pondération
        total_financement = Decimal(request.POST.get('total_financement', '0') or '0')
        all_operations = Operation.objects.filter(tache=r_tache)
        new_count = all_operations.count() + 1
        new_ponderation = 100 / new_count
        all_operations.update(ponderation=new_ponderation)

        # Création de l'opération
        operation = Operation.objects.create(
            tache=r_tache,
            nom=request.POST.get('nom'),
            notification=request.POST.get('notification'),
            priorite=request.POST.get('priorite'),
            date_echeance=date_echeance_str if date_echeance_str else None,
            date_debut=date_debut if date_debut else None,
            nature_operation_id=request.POST.get('nature'),
            categorie_id=request.POST.get('categorie'),
            structure=instance_structure,
            periode_ok_id=mois,
            parent_id=request.POST.get('operation_id') or None,
            ponderation=new_ponderation,
            nombre_jour=_entier_post(request.POST.get('nombre_jour'), 0),          # ← corrigé : champ vide → 0
            montant_total_source_financement=total_financement,
            personnel=r_perso,
            accountable=r_accountable,
            m_institution=actual_institution,
            frequence=frequence_en_jours(request.POST)                            # ← corrigé : vide → rythme choisi, sinon rien
        )

        # Enregistrement multiple pour Informed
        for perso_id in r_informed:
            if perso_id and perso_id != "0":
                try:
                    PersonnelInformed.objects.create(
                        operation=operation, 
                        informed_id=int(perso_id) 
                    )
                except Exception:
                    pass

        # Enregistrement multiple pour Consulted
        for perso_id in r_consulted:
            if perso_id and perso_id != "0":
                try:
                    PersonnelConsulted.objects.create(
                        operation=operation, 
                        consulted_id=int(perso_id) # Remplacez 'consulted_id' par le nom exact du champ dans votre modèle si nécessaire
                    )
                except Exception:
                    pass

        if 'file_oko' in request.FILES:
            operation.fichier_joint = request.FILES['file_oko']
            operation.save()

        # Mise à jour de la hiérarchie financière
        def update_hierarchy(current_entity, added_amount):
            current_entity.montant_planifiee = (current_entity.montant_planifiee or 0) + added_amount
            current_entity.save()
            parents = EntityHierachie.objects.filter(m_sub_entity=current_entity)
            for rel in parents:
                update_hierarchy(rel.m_sup_entity, added_amount)

        update_hierarchy(r_tache, total_financement)
        data_to_send = {}
        
        for s_id in source_ids:
            montant = request.POST.get(f'montant_source_{s_id}', '0')
            data_to_send[s_id] = montant

        # Envoi au broker Redis
        async_register_sources_financement.delay(
            operation.id, 
            actual_institution.id, 
            data_to_send
        )

        send_operation_mail.delay(operation.id)

        if is_ajax:
            return JsonResponse({'status': 'success', 'tache_id': r_tache.id, 'operation_id': operation.id})   # ← ajout : pour appeler /save_jalons/
        
        return redirect(f"/taches/{r_tache.id}/")

    except Exception as e:
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
        return redirect(request.META.get('HTTP_REFERER', '/'))


def alert_supression(request, id):
    template = "infos-delete-operation.html"
    
    context = basis(request)
    context['operation'] = get_object_or_404(Operation, id=int(id), m_institution=context.get('actual_institution'))

    return render(request, template, context)


def save_inst_settings(request, id):
    if request.method == "POST":
        try:
            inst = Institution.objects.get(id=id)
            data = json.loads(request.body)
            
            # 1. On récupère l'heure et on vérifie qu'elle n'est pas vide
            raw_hour = data.get('daily_hour')
            if not raw_hour or raw_hour.strip() == "":
                # On garde l'heure actuelle ou on met une heure par défaut
                daily_hour = inst.daily_digest_hour or "08:00"
            else:
                daily_hour = raw_hour

            # 2. Mise à jour sécurisée
            inst.alert_retard_active = data.get('alert_active', True)
            inst.minutes_avant_alerte = int(data.get('minutes', 0))
            inst.daily_digest_active = data.get('daily_active', False)
            inst.daily_digest_hour = daily_hour # Django validera le format ici
            inst.report_hebdo_active = data.get('hebdo_active', False)
            
            inst.save()
            return JsonResponse({"status": "ok"})
            
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)


def check_periods(request):
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        try:
            df = pd.read_excel(file)
            
            # CRUCIAL: Remplir les cellules vides (ex: la période 2020 qui s'applique aux lignes suivantes)
            df['periode'] = df['periode'].ffill() 
            
            # Nettoyer les valeurs nulles restantes et convertir en string pour la comparaison
            file_periods = df['periode'].dropna().unique().astype(str).tolist()
            
            db_periods = list(PeriodeOk.objects.values_list('annee', flat=True).map(str))
            
            missing = [p for p in file_periods if p not in db_periods]
            
            if missing:
                return JsonResponse({
                    'success': True,
                    'errors': [{'value': m, 'message': "Cette période n'est pas configurée."} for m in missing]
                })
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'errors': [{'value': 'Fichier', 'message': str(e)}]})


def check_orgunits(request):
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        try:
            df = pd.read_excel(file)
            
            # Remplissage vers le bas pour la structure (SAQP)
            df['structure'] = df['structure'].ffill() 
            
            file_units = df['structure'].dropna().unique().astype(str).tolist()
            
            # Utilise le nom ou le code selon ce qui est dans l'Excel
            db_units = list(Structure.objects.values_list('nom', flat=True))
            
            missing = [u for u in file_units if u not in db_units]
            
            if missing:
                return JsonResponse({
                    'success': True,
                    'errors': [{'value': m, 'message': "Structure inconnue dans la hiérarchie."} for m in missing]
                })
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'errors': [{'value': 'Erreur', 'message': str(e)}]})


def check_elements(request):
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES['file']
        try:
            # Lire seulement la première ligne pour avoir les colonnes
            df = pd.read_excel(file, nrows=0)
            columns = df.columns.tolist()
            
            # On exclut les colonnes de contrôle
            excluded = ['periode', 'structure']
            file_elements = [c for c in columns if c not in excluded]
            
            # Vérifier si ces codes existent en BD
            db_elements = list(DataElement.objects.values_list('m_name', flat=True))
            
            missing = [e for e in file_elements if str(e) not in db_elements]
            
            if missing:
                return JsonResponse({
                    'success': True,
                    'errors': [{'value': m, 'message': "Code d'élément de donnée non reconnu."} for m in missing]
                })
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'errors': [{'value': 'Erreur', 'message': str(e)}]})


def calculate_formula(formula, period, org_unit):
    """
    Calcule une formule d'indicateur du type:
    ($441$ / $442$) * 100
    """

    # 1. Extraire les data elements ($id$)
    ids = re.findall(r'\$(\d+)\$', formula)

    if not ids:
        return None

    # 2. Récupérer les valeurs en base (1 seule requête optimisée)
    values = DSet_DElt.objects.filter(
        m_dataelement_id__in=[int(i) for i in ids],
        periode=period,
        m_structure=org_unit
    ).values('m_dataelement_id').annotate(
        total=Sum('m_value')
    )

    # 3. Mapper les valeurs
    data_map = {
        str(v['m_dataelement_id']): (v['total'] or 0)
        for v in values
    }

    # 4. Remplacer les variables dans la formule
    expression = formula
    for id_ in ids:
        expression = expression.replace(
            f"${id_}$",
            str(data_map.get(id_, 0))
        )

    # 5. Calcul sécurisé
    try:
        aeval = Interpreter()
        return aeval(expression)
    except Exception:
        return None


def calculate_indicators(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')

    data = json.loads(request.body)

    period = int(data.get("period"))
    org_unit = int(data.get("orgUnit"))
    indicators = data.get("indicators", [])

    results = []

    for ind_id in indicators:

        try:
            indicator = Indicateur.objects.get(id=ind_id)

            result = calculate_formula(
                indicator.m_numerateur,
                period,
                org_unit
            )

            if result is None:
                continue

            obj, created = IndicateurValeur.objects.update_or_create(
                indicateur=indicator,
                periode_ok_id=period,
                structure_id=org_unit,
                institution_id=actual_institution.id,
                type_donnee="valeur_form",
                defaults={
                    "valeur": result,
                    "date_enregistrement": timezone.now()
                }
            )

            results.append({
                "indicator": indicator.m_name,
                "value": result,
                "saved": created
            })

        except Exception as e:
            print("ERROR:", e)

    return JsonResponse({"results": results})


def run_indicator_calculation(period, org_unit, indicators, institution):

    print("RUNNING:", period, org_unit)

    for ind_id in indicators:
        try:
            indicator = Indicateur.objects.get(id=ind_id)

            print("IND:", indicator.m_name)
            print("FORMULA:", indicator.m_numerateur)

            result = calculate_formula(
                indicator.m_numerateur,
                period,
                org_unit
            )

            print("RESULT:", result)

            if result is None:
                print("SKIPPED")
                continue

            obj, created = IndicateurValeur.objects.update_or_create(
                indicateur=indicator,
                periode_ok_id=period,
                structure_id=org_unit,
                institution_id=institution.id,
                type_donnee="valeur_form",
                defaults={
                    "valeur": result,
                    "date_enregistrement": timezone.now()
                }
            )

            print("SAVED:", created)

        except Exception as e:
            print("ERROR:", e)


def final_import_data(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')

    if request.method == 'POST' and request.FILES.get('file'):

        file = request.FILES['file']

        try:
            df = pd.read_excel(file)

            # 🔥 normalisation colonnes
            df.columns = [str(c).strip().lower() for c in df.columns]

           
            # 🔥 propagation valeurs fusionnées
            if 'structure' in df.columns:
                df['structure'] = df['structure'].ffill().astype(str).str.strip()

            if 'periode' in df.columns:
                df['periode'] = df['periode'].ffill().astype(str).str.strip()

            id_vars = [c for c in df.columns if c in ['structure', 'periode']]
            data_element_columns = [c for c in df.columns if c not in id_vars]

            df_melted = df.melt(
                id_vars=id_vars,
                value_vars=data_element_columns,
                var_name='element_nom',
                value_name='valeur'
            )

            print("TOTAL ROWS:", len(df_melted))

            stats = {'created': 0, 'updated': 0}
            error_details = []

            impacted_pairs = set()

            # =========================
            # 🔥 IMPORT DATA
            # =========================
            for index, row in df_melted.iterrows():

                try:
                    val = row['valeur']

                    if pd.isna(val) or val == "":
                        continue

                    structure_obj = Structure.objects.get(
                        nom__iexact=str(row['structure']).strip()
                    )

                    element_obj = DataElement.objects.get(
                        m_name__iexact=str(row['element_nom']).strip()
                    )

                    periode_obj = PeriodeOk.objects.get(
                        nom__iexact=str(row['periode']).strip()
                    )

                    obj, created = DSet_DElt.objects.update_or_create(
                        m_structure=structure_obj,
                        m_dataelement=element_obj,
                        periode=periode_obj,
                        defaults={
                            'm_value': int(float(val)),
                            'date_saisie': timezone.now().date()
                        }
                    )

                    trigger_analytics_calculation.delay(
                        data_element_id=element_obj.id, 
                        structure_id=structure_obj.id, 
                        periode_id=periode_obj.id
                    )

                    print("ADDED PAIR:", structure_obj.id, periode_obj.id)

                    impacted_pairs.add((structure_obj.id, periode_obj.id))

                    if created:
                        stats['created'] += 1
                    else:
                        stats['updated'] += 1
                    # corrigé : l'ancien second lancement utilisait des variables inexistantes (element_id,
                    # structure_id, r_period2) et plantait ; le calcul est déjà lancé par .delay() ci-dessus.


                except Structure.DoesNotExist:
                    error_details.append({
                        'message': f"Ligne {index+2}: Structure inconnue {row['structure']}"
                    })

                except DataElement.DoesNotExist:
                    error_details.append({
                        'message': f"Ligne {index+2}: DataElement inconnu {row['element_nom']}"
                    })

                except PeriodeOk.DoesNotExist:
                    error_details.append({
                        'message': f"Ligne {index+2}: Période inconnue {row['periode']}"
                    })

                except Exception as e:
                    error_details.append({
                        'message': f"Ligne {index+2}: {str(e)}"
                    })
                    print("ERROR LINE:", index, e)

            # =========================
            # 🔥 CALCUL INDICATEURS
            # =========================

            print("IMPACTED PAIRS:", impacted_pairs)

            if impacted_pairs:

                indicators_ids = list(
                    Indicateur.objects.values_list('id', flat=True)
                )

                for (structure_id, periode_id) in impacted_pairs:

                    print("RUN CALC:", structure_id, periode_id)

                    run_indicator_calculation(
                        period=periode_id,
                        org_unit=structure_id,
                        indicators=indicators_ids,
                        institution=actual_institution
                    )

            else:
                print("⚠️ NO IMPACTED PAIRS -> NO CALCULATION")

            return JsonResponse({
                'success': True,
                'message': f"{stats['created']} créations, {stats['updated']} mises à jour",
                'errors': error_details
            })

        except Exception as e:
            print("GLOBAL ERROR:", e)

            return JsonResponse({
                'success': False,
                'message': f"Erreur lecture fichier: {str(e)}"
            })

    return JsonResponse({
        'success': False,
        'message': "Aucun fichier reçu"
    })


def save_dataelts(request):
    if request.method != "POST":
        return redirect("/dataelts/")

    context = basis(request)

    r_nom = request.POST.get('nom')
    r_domain_type = request.POST.get('domain_type')
    r_value_type = request.POST.get('value_type')
    r_aggregation_type = request.POST.get('aggregation_type')
    nicename = request.POST.get('nicename')
    dataelts = request.POST.get('dataelts')

   
    r_null_conserv = request.POST.get('null_conserv')
    r_fill_valid = request.POST.get('fill_valid') == '1'

    r_logo = request.FILES.get('logo')

   
    dE = DataElement(
        m_name=r_nom,
        m_domain_type=r_domain_type,
        m_value_type=r_value_type,
        m_aggregation_type=r_aggregation_type,
        nicename=nicename if nicename else None,
        m_institution=context['actual_institution'],
        define = False
    )

    
    if r_logo:
        dE.m_logo = r_logo

  
    if r_fill_valid:
        default_value = request.POST.get('default_value')
        try:
            dE.m_default_value = int(default_value) if default_value else 0
        except ValueError:
            dj_messages.error(request, "Valeur par défaut invalide.")
            return redirect("/dataelts/")
    else:
        dE.m_default_value = None

  
    periode_debut_id = request.POST.get('periode_debut')
    periode_fin_id = request.POST.get('periode_fin')

    
    if r_null_conserv:
        if not periode_debut_id or not periode_fin_id or not dataelts:
            dj_messages.error(request, "Veuillez sélectionner les périodes début et fin pour une valeur cumulative ou le dataelement .")
            return redirect("/dataelts/")

        try:
            periode_debut = PeriodeOk.objects.get(id=int(periode_debut_id))
            periode_fin = PeriodeOk.objects.get(id=int(periode_fin_id))
            instance_dataelement = DataElement.objects.get(id=int(dataelts))
        except (ValueError, PeriodeOk.DoesNotExist):
            dj_messages.error(request, "Périodes invalides.")
            return redirect("/dataelts/")

        dE.periode_debut = periode_debut
        dE.periode_fin = periode_fin
        dE.parent = instance_dataelement
        dE.define = True

    
    dE.save()

    dj_messages.success(request, 'Enregistrement réussi')
    return redirect("/dataelts/")


def details_cumul(request, id):
    template = "detail-cummul.html"
    dataelt = get_object_or_404(DataElement, id=id)

    # 1. On récupère la valeur textuelle (m_value) de la périodicité de début
    if dataelt.periode_debut and dataelt.periode_debut.periodicite:
        periodicite_cible = dataelt.periode_debut.periodicite.m_value
    else:
        periodicite_cible = 'Mensuel'

    # 2. On filtre en traversant jusqu'à m_value
    dset_delts = DSet_DElt.objects.filter(
        m_dataelement=dataelt,
        periode__periodicite__m_value=periodicite_cible # <-- CORRECTION ICI
    ).select_related('periode', 'm_structure').order_by('periode__numero_ordre')

    context = {
        "dataelt": dataelt,
        "dset_delts": dset_delts,
        "periodicite": periodicite_cible,
    }
    return render(request, template, context)


def import_periode(request):
    template = 'import-periode.html'

    return render(request, template)


def import_periods_view(request):
    if request.method == "POST" and request.FILES.get("file"):
        uploaded_file = request.FILES["file"]
        
        # Sauvegarde du fichier
        path = default_storage.save(f'tmp/{uploaded_file.name}', ContentFile(uploaded_file.read()))
        full_path = default_storage.path(path)

        dry_run = request.POST.get("dry_run") == "true"
        update_mode = request.POST.get("update") == "true"

        
        task = import_data_to_database.delay(full_path, update_mode, dry_run)

        # Maintenant 'task.id' est accessible
        return JsonResponse({
            "status": "processing",
            "task_id": task.id
        })
    
    # Optionnel : gérer le cas où ce n'est pas un POST ou s'il manque le fichier
    return JsonResponse({"status": "error", "message": "Requête invalide"}, status=400)


def check_import_status(request, task_id):
    """Vue pour vérifier si la tâche est terminée"""
    res = AsyncResult(task_id)
    if res.ready():
        # res.result contient le dictionnaire {'created': 15303, ...}
        return JsonResponse({"status": "done", "result": res.result})
    return JsonResponse({"status": "pending"})


def dynamic_cible(request, id):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    template = "dynamic-cible.html"

    # ← corrigé : 404 propre ; et un indicateur d'une autre institution n'est pas accessible (Indicateur.m_institution)
    indicateur = get_object_or_404(Indicateur, Q(m_institution=actual_institution) | Q(m_institution__isnull=True), id=int(id))

    # ← corrigé : on envoie les STRUCTURES (et non les lignes IndicateurStructure) :
    #   le template lit s.id et s.nom ; avec IndicateurStructure, s.id était l'id de la ligne de liaison
    #   (les cibles auraient été publiées sur de mauvaises structures) et s.nom était vide.
    structures = (Structure.objects
                  .filter(structures__indicateur=indicateur, institution=actual_institution)   # related_name='structures'
                  .distinct().order_by('nom'))

    frequence_collecte = indicateur.frequence_collecte
    # ← corrigé : « periodicite.m_value= » est une erreur de syntaxe Python ; Django s'écrit periodicite__m_value=
    periodes = (PeriodeOk.objects
                .filter(periodicite__m_value__iexact=frequence_collecte or '')                   # « Trimestrielle » = « trimestrielle »
                .filter(Q(institution=actual_institution) | Q(institution__isnull=True))      # ← ajout : périodes de l'institution
                .order_by('annee', 'numero_ordre', 'date_debut', 'id'))                       # ← ajout : ordre chronologique

    # ← corrigé (v106) : plus de choix d'année. On prend TOUTES les périodes du projet pour la fréquence de l'indicateur,
    #   de la date de début à la date de fin du projet (si ces dates sont renseignées sur l'institution).
    projet_debut, projet_fin = _dates_du_projet(actual_institution)
    #   Une période est gardée dès qu'elle chevauche le projet (ex. une période annuelle 2025 pour un projet commencé en avril 2025).
    if projet_debut:
        periodes = periodes.filter(Q(date_fin__gte=projet_debut) | Q(date_fin__isnull=True))
    if projet_fin:
        periodes = periodes.filter(Q(date_debut__lte=projet_fin) | Q(date_debut__isnull=True))
    periodes = list(periodes)
    # bandeau des années au-dessus des colonnes : [(2025, 4), (2026, 4), …] (périodes consécutives de la même année)
    annees_colonnes = []
    for p in periodes:
        if annees_colonnes and annees_colonnes[-1][0] == p.annee:
            annees_colonnes[-1][1] += 1
        else:
            annees_colonnes.append([p.annee, 1])

    valeurs_existantes = IndicateurValeur.objects.filter(
        indicateur=indicateur, type_donnee="valeur",
        structure__in=structures).filter(
        Q(periode_ok__in=periodes) | Q(periode_ok__isnull=True))                              # ← corrigé (v106) : toutes les périodes du projet + le départ

    # On crée un dictionnaire : {(structure_id, periode_id): valeur}
    # ← corrigé : une valeur sans période (situation de départ) faisait planter int(None) ; elle devient la clé « baseline »
    mapping_valeurs = {}
    for v in valeurs_existantes:
        if v.structure_id is None:
            continue
        cle_periode = int(v.periode_ok_id) if v.periode_ok_id is not None else 'baseline'
        mapping_valeurs[(int(v.structure_id), cle_periode)] = v.valeur

    context['periodes'] = periodes
    context['structures'] = structures
    context['indicateur'] = indicateur
    context['mapping_valeurs'] = mapping_valeurs
    # ← ajout (v107) : modèle de progression enregistré pour chaque structure (linéaire, exponentiel, courbe S)
    context['modeles_progression'] = {
        str(sid): m for sid, m in IndicateurStructure.objects
        .filter(indicateur=indicateur, structure__in=structures)
        .values_list('structure_id', 'modele_progression') if m}
    # ← ajout (v106) : étendue du projet
    context['annees_colonnes'] = annees_colonnes
    context['projet_debut'] = projet_debut or (periodes[0].date_debut if periodes else None)
    context['projet_fin'] = projet_fin or (periodes[-1].date_fin if periodes else None)
    context['dates_projet_connues'] = bool(projet_debut or projet_fin)

    return render(request, template, context)


# ← ajout (v106) : dates de début et de fin du projet, lues sur l'institution active.
#   Adaptez les noms ci-dessous à VOS champs (le premier nom trouvé est utilisé).
#   Si aucun champ n'existe, toutes les périodes de la fréquence sont affichées (de la première à la dernière créée).
CHAMPS_DEBUT_PROJET = ('date_debut_projet', 'date_debut', 'debut_projet', 'date_demarrage')


CHAMPS_FIN_PROJET = ('date_fin_projet', 'date_fin', 'fin_projet', 'date_cloture')


def _dates_du_projet(institution):
    def lire(noms):
        for nom in noms:
            v = getattr(institution, nom, None)
            if v:
                return v.date() if hasattr(v, 'date') and callable(v.date) else v
        return None
    if institution is None:
        return None, None
    return lire(CHAMPS_DEBUT_PROJET), lire(CHAMPS_FIN_PROJET)


# =====================================================================
#  ← ajout (v107) : ENREGISTRER LE MODÈLE DE PROGRESSION de chaque structure pour un indicateur.
#  1) models.py — dans la classe IndicateurStructure, ajoutez :
#         modele_progression = models.CharField(max_length=20, blank=True, default='')   # linear / exponential / sigmoide
#     puis : python manage.py makemigrations  et  python manage.py migrate
#  2) urls.py :
#         path('dynamic-cible/modeles/', views.save_modeles_progression, name='save_modeles_progression'),
#  3) Imports (à fusionner) :  import json  ·  from django.http import JsonResponse
#                               from django.views.decorators.http import require_POST
# =====================================================================
MODELES_PROGRESSION = ('linear', 'exponential', 'sigmoide')


@login_required(login_url='/log_account')
@require_POST
def save_modeles_progression(request):
    context = basis(request)
    inst = context.get('actual_institution')
    try:
        donnees = json.loads(request.body or b'{}')
        indicateur_id = int(donnees.get('indicateur_id'))
        modeles = donnees.get('modeles') or {}
    except (ValueError, TypeError):
        return JsonResponse({'ok': False, 'erreur': 'Données illisibles.'}, status=400)
    indicateur = Indicateur.objects.filter(Q(m_institution=inst) | Q(m_institution__isnull=True), id=indicateur_id).first()
    if indicateur is None or not isinstance(modeles, dict):
        return JsonResponse({'ok': False, 'erreur': 'Indicateur introuvable.'}, status=404)
    nb = 0
    for sid, mode in modeles.items():
        if str(sid).isdigit() and mode in MODELES_PROGRESSION:
            # uniquement les structures de l'institution active déjà rattachées à l'indicateur
            nb += IndicateurStructure.objects.filter(indicateur=indicateur, structure_id=int(sid),
                                                     structure__institution=inst).update(modele_progression=mode)
    return JsonResponse({'ok': True, 'nb': nb})


def save_meal_data(request):
    if request.method == 'POST':
        try:
            # 1. Chargement des données
            data = json.loads(request.body)
            indicateur_id = data.get('indicateur_id')
            lignes = data.get('donnees', [])
            
            # 2. Récupération de l'institution via ta fonction basis
            context = basis(request)
            actual_institution = context.get('actual_institution')

            for ligne in lignes:
                structure_id = ligne.get('structure_id')
                valeurs = ligne.get('valeurs_periodiques', {})

                for p_id, val in valeurs.items():
                    # --- FILTRES DE SÉCURITÉ ---
                    # On ignore la baseline et les cases vides
                    if p_id == 'baseline' or val == "" or val is None:
                        continue

                    # Conversion sécurisée des IDs et de la valeur
                    try:
                        idx_id = int(indicateur_id)
                        str_id = int(structure_id)
                        per_id = int(p_id)
                        val_float = float(val)
                    except (ValueError, TypeError):
                        continue

                    # --- GESTION DES DOUBLONS ---
                    # On cherche tous les enregistrements correspondants
                    records = IndicateurValeur.objects.filter(
                        indicateur_id=idx_id,
                        structure_id=str_id,
                        periode_ok_id=per_id,
                        type_donnee="valeur",
                        institution=actual_institution
                    )

                    if records.exists():
                        # S'il y en a plusieurs (ton erreur 400), on met à jour le premier
                        # et on pourrait supprimer les autres si nécessaire
                        obj = records.first()
                        obj.valeur = val_float
                        obj.date_enregistrement = timezone.now()
                        obj.save()
                    else:
                        # Si aucun n'existe, on crée proprement
                        IndicateurValeur.objects.create(
                            indicateur_id=idx_id,
                            structure_id=str_id,
                            periode_ok_id=per_id,
                            type_donnee="valeur",
                            institution=actual_institution,
                            valeur=val_float,
                            date_enregistrement=timezone.now()
                        )

            return JsonResponse({'status': 'success', 'message': 'Données enregistrées'})

        except Exception as e:
            # On affiche l'erreur dans le terminal pour le debug
            print(f"!!! ERREUR SAVE : {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    return JsonResponse({'status': 'error', 'message': 'Méthode non autorisée'}, status=405)


def meal_dashboard_analytics(request, indicateur_id):

    try:
        indicateur = Indicateur.objects.get(id=indicateur_id)
    except Indicateur.DoesNotExist:
        return JsonResponse({"error": "Indicateur introuvable"}, status=404)
    context = basis(request)
    actual_institution = context.get('actual_institution')
    periodes = actual_institution.get_periodes_actif()
    structures = list(Structure.objects.filter(institution=actual_institution))

    labels = [p.nom for p in periodes]

    datasets = []

    for s in structures:

        data = []

        for p in periodes:

            val = (
                IndicateurValeur.objects
                .filter(
                    indicateur_id=indicateur_id,
                    structure=s,
                    periode_ok=p,
                    type_donnee="valeur"
                )
                .values_list("valeur", flat=True)
                .first()
            )

            data.append(float(val or 0))

        datasets.append({

            "label": s.nom,
            "data": data,

            "borderColor": None,
            "tension": 0.3,
            "fill": False,
            "pointRadius": 3

        })

    return JsonResponse({

        "labels": labels,
        "datasets": datasets,

        "indicateur": indicateur.m_name
    })


def activer_periode(request, m_value):
    if request.method != 'POST':
        return redirect('/')

    context = basis(request)
    actual_institution = context.get('actual_institution')

    if not actual_institution:
        dj_messages.error(request, "Institution introuvable.")
        return redirect('/')

    periode = get_object_or_404(Periode, m_value=m_value)

    actual_institution.default_period = periode
    actual_institution.save()

    dj_messages.success(request, "Période activée avec succès.")

    return redirect(request.META.get('HTTP_REFERER') or '/')


def analyse_data_indicateur(request, id):
    context = basis(request)
    indicateur = Indicateur.objects.get(id=int(id))

    # On récupère tous les objets (sans le slice [:50])
    valeurs_list = (IndicateurValeur.objects.filter(indicateur=indicateur)
                    .select_related('indicateur', 'structure', 'periode_ok')      # ← ajout : une requête au lieu de 3 par ligne
                    .order_by('-id'))

    # Configuration du Paginator : 10 éléments par page
    paginator = Paginator(valeurs_list, 10)

    # On récupère le numéro de la page depuis l'URL (ex: ?page=2)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context['indicateur'] = indicateur
    context['indicateurvaleur'] = page_obj  # On envoie l'objet page_obj au template

    return render(request, 'analysis.html', context)


def analyse_data(request, id):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    indicateur = Indicateur.objects.get(id=int(id))

    periodes = actual_institution.get_periodes_actif()

    labels = [p.nom for p in periodes]
    datasets = []

    total_cible = 0
    total_realisation = 0

    realisation_data = []
    cible_data = []

    for p in periodes:
        # Récupération des points de données
        points = IndicateurValeur.objects.filter(
            indicateur_id=indicateur,
            periode_ok=p
        )

        # Accès aux valeurs via le type_donnee
        # ← corrigé : somme de toutes les structures de la période (avant : .first() = une seule structure)
        cible = float(points.filter(type_donnee="valeur").aggregate(t=Sum("valeur"))["t"] or 0)
        realisation = float(points.filter(type_donnee="valeur_form").aggregate(t=Sum("valeur"))["t"] or 0)

        realisation_data.append(realisation)
        cible_data.append(cible)

        total_cible += cible
        total_realisation += realisation

    # Ajout des deux séries au graphique
    datasets.append({
        "label": f"(Réalisé)",
        "data": realisation_data,
        "is_target": False
    })
    datasets.append({
        "label": f"(Cible)",
        "data": cible_data,
        "is_target": True
    })

    taux_global = round((total_realisation / total_cible) * 100, 2) if total_cible > 0 else 0

    # ← ajout : les mêmes chiffres par structure (mêmes périodes, mêmes types de donnée)
    par_structure = (IndicateurValeur.objects
                     .filter(indicateur_id=indicateur, periode_ok__in=periodes, structure__isnull=False)
                     .values('structure__nom', 'type_donnee')
                     .annotate(total=Sum('valeur')))
    structures = {}
    for ligne in par_structure:
        s = structures.setdefault(ligne['structure__nom'], {"nom": ligne['structure__nom'], "realisation": 0, "cible": 0})
        if ligne['type_donnee'] == "valeur_form":
            s["realisation"] += float(ligne['total'] or 0)
        elif ligne['type_donnee'] == "valeur":
            s["cible"] += float(ligne['total'] or 0)
    for s in structures.values():
        s["taux"] = round(s["realisation"] / s["cible"] * 100, 2) if s["cible"] > 0 else None

    return JsonResponse({
        "labels": labels,
        "datasets": datasets,
        "taux_realisation": taux_global,
        "indicateur": indicateur.m_name,
        "total_cible": total_cible,                                    # ← ajout (déjà calculé)
        "total_realisation": total_realisation,                        # ← ajout (déjà calculé)
        "structures": sorted(structures.values(), key=lambda s: -(s["taux"] or 0)),   # ← ajout
    })


def aggregation_indicator(request, id):
    """
    Moteur d'agrégation complet pour les indicateurs MEAL.
    Gère les types : Somme, Moyenne, Maximum, Minimum, Compteur, Dernière valeur.
    """
    try:
        # 1. Récupération de l'indicateur
        obj_indicateur = Indicateur.objects.get(id=id)
        
        # 2. Filtrage des données (uniquement les saisies de formulaire)
        valeurs_qs = IndicateurValeur.objects.filter(
            indicateur=obj_indicateur, 
            type_donnee="valeur_form"
        )

        resultat = 0
        agg_type = obj_indicateur.type_aggregation # Récupère le choix du select HTML

        # 3. Logique d'agrégation exhaustive
        if agg_type == "Somme":
            resultat = valeurs_qs.aggregate(res=Sum('valeur'))['res'] or 0

        elif agg_type == "Moyenne":
            resultat = valeurs_qs.aggregate(res=Avg('valeur'))['res'] or 0

        elif agg_type == "Maximum":
            resultat = valeurs_qs.aggregate(res=Max('valeur'))['res'] or 0

        elif agg_type == "Minimum":
            resultat = valeurs_qs.aggregate(res=Min('valeur'))['res'] or 0

        elif agg_type == "Compteur":
            # Compte le nombre d'entrées SQL
            resultat = valeurs_qs.count()

        elif agg_type == "Dernière valeur":
            # Récupère la saisie la plus récente (tri par date puis par ID)
            derniere_entree = valeurs_qs.order_by('-date_saisie', '-id').first()
            resultat = derniere_entree.valeur if derniere_entree else 0

        # 4. Réponse JSON formatée pour ApexCharts ou tes Dashboards
        return JsonResponse({
            "status": "success",
            "indicator_id": id,
            "indicator_name": obj_indicateur.m_name,
            "aggregation_applied": agg_type,
            "value": float(resultat) # Conversion pour la compatibilité JSON
        })
      
    except Indicateur.DoesNotExist:
        return JsonResponse({"status": "error", "message": "Indicateur non trouvé"}, status=404)
    except Exception as e:
        print(f"--- ERREUR AGGREGATION (ID:{id}) --- : {str(e)}")
        return JsonResponse({"status": "error", "message": "Erreur lors du calcul des données"}, status=500)


def defineperiod(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not actual_institution:
        return redirect('/no_institution/')
    template = "define-date.html"

    return render(request, template, context)


def UpdateDate(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')

    if request.method == "POST":
        # Récupération des données du formulaire
        date_debut = request.POST.get('start_date')
        date_fin = request.POST.get('end_date')

        # Assignation (C'est ici qu'il manquait le '=' pour date_fin)
        actual_institution.date_debut = date_debut if date_debut else None
        actual_institution.date_fin = date_fin if date_fin else None

        # Sauvegarde en base de données
        actual_institution.save()
        
        dj_messages.success(request, "Période définie avec succès !")
        return redirect('/configurations/')

    # Si ce n'est pas du POST, on redirige quand même
    return redirect('/configurations/')


def Dupliquerinstitution(request, id):
    
   
    template = "duplication-institution.html"
   

    context={
    'institution': Institution.objects.get(id=int(id))
    }

    return render(request, template, context)


def Detailperiode(request):
    template = "details-periode.html"
    
    # 1. On récupère TOUTES les périodes triées
    queryset = PeriodeOk.objects.select_related('periodicite').order_by('periodicite__m_value', 'numero_ordre')
    
    # 2. On configure le paginateur (ex: 50 éléments par page)
    paginator = Paginator(queryset, 50) 
    
    # 3. On récupère le numéro de la page depuis l'URL (ex: ?page=2)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'periodes': page_obj, # On envoie l'objet page_obj qui contient les périodes
    }
    return render(request, template, context)


def UpdateStructure(request, id):
    # 1. Récupération du contexte de base (contient 'actual_institution')
    context = basis(request)
    template = 'update-structure.html'
    
    # 2. Récupération sécurisée de la structure à modifier
    structure = get_object_or_404(Structure, id=int(id))
    actual_institution = context.get('actual_institution')
    
    # 3. Enrichissement du contexte sans écraser le contenu de basis(request)
    context.update({
        'structure': structure,
        # Récupère tous les niveaux hiérarchiques de l'institution actuelle
        'hierachie': Structure_Hierachy.objects.filter(m_institution=actual_institution).order_by('rang'),
        # REQUIS PAR LE TEMPLATE : Toutes les structures pour la liste des parents potentiels
        'all_structures': Structure.objects.filter(institution=actual_institution)
    })
    
    return render(request, template, context)


def UpdateDataStructure(request, id):
    if request.method == 'POST':
        # 1. Récupération sécurisée de la structure à modifier
        structure = get_object_or_404(Structure, id=int(id))
        
        # 2. Récupération des données du formulaire POST
        parent_id = request.POST.get('parent_id')
        level_id = request.POST.get('level_id')
        nom = request.POST.get('nom')
        designation = request.POST.get('designation')
        
        try:
            # 3. Mise à jour du Niveau (Hierarchy) - Obligatoire
            if level_id:
                structure.hierachy = get_object_or_404(Structure_Hierachy, id=int(level_id))
            
            # 4. Mise à jour du Parent - Optionnel (vide = unité racine)
            if parent_id and int(parent_id) != structure.id:
                structure.parent = get_object_or_404(Structure, id=int(parent_id))
            else:
                structure.parent = None  # Devient une unité racine
            
            # 5. Mise à jour des champs textuels
            structure.nom = nom
            structure.designation = designation
            
            # 6. Enregistrement en base de données
            structure.save()
            
            # 7. Message de succès et redirection
            dj_messages.success(request, f"L'unité '{nom}' a été modifiée avec succès.")
            return redirect('/structures/') # Ajustez l'URL de redirection selon vos besoins
            
        except Exception as e:
            # Gestion des erreurs imprévues
            dj_messages.error(request, f"Une erreur est survenue lors de la modification : {str(e)}")
            return redirect(request.META.get('HTTP_REFERER', '/'))
            
    # Si la méthode n'est pas POST, on redirige vers la page précédente
    return redirect(request.META.get('HTTP_REFERER', '/'))


def UploadSubStructure(request, id):
    template = 'upload-sub-structure.html'
    structure = Structure.objects.get(id=int(id))
    context = basis(request)
    context = {
    'structure': structure
    }
    return render(request, template, context)


def import_structure_view(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    if request.method == 'POST' and request.headers.get('x-requested-with') == 'XMLHttpRequest':
        # 1. Récupération de la structure parente sélectionnée sur l'interface (par défaut)
        parent_id = request.POST.get('parent_id')
        current_structure = None
        
        if parent_id:
            try:
                current_structure = Structure.objects.get(id=parent_id)
            except (Structure.DoesNotExist, ValueError):
                return JsonResponse({'success': False, 'error': 'Structure parente par défaut introuvable.'}, status=400)

        file = request.FILES.get('file_structure')
        if not file:
            return JsonResponse({'success': False, 'error': 'Aucun fichier fourni.'}, status=400)

        if not file.name.endswith('.csv'):
            return JsonResponse({'success': False, 'error': 'Format de fichier non supporté. Veuillez injecter un fichier .csv'}, status=400)

        try:
            data_set = file.read().decode('UTF-8')
            io_string = io.StringIO(data_set)
            
            try:
                header = next(io_string) 
            except StopIteration:
                return JsonResponse({'success': False, 'error': 'Le fichier CSV est vide.'}, status=400)
            
            structures_creees = 0
            errors = []

            reader = csv.reader(io_string, delimiter=';', quotechar='"')
            
            for index, row in enumerate(reader, start=2):
                if not row or len(row) < 1 or not row[0].strip():
                    continue  

                # Extraction des données du CSV
                nom = row[0].strip()
                designation = row[1].strip() if len(row) > 1 else ''
                parent_nom_csv = row[2].strip() if len(row) > 2 and row[2].strip() else None

                # Détermination du parent
                parent_obj = current_structure  
                
                # Si le CSV spécifie explicitement un nom de parent, on le cherche
                if parent_nom_csv:
                    try:
                        parent_obj = Structure.objects.get(
                            nom__iexact=parent_nom_csv, 
                            institution=actual_institution
                        )
                    except Structure.DoesNotExist:
                        errors.append(f"Ligne {index} : La structure parente nommée '{parent_nom_csv}' est introuvable dans cette institution.")
                        continue
                    except Structure.MultipleObjectsReturned:
                        errors.append(f"Ligne {index} : Plusieurs structures portent le nom '{parent_nom_csv}'. Impossible de trancher.")
                        continue

                # Création ou mise à jour basée sur le NOM sous un même PARENT
                # (Évite les doublons exacts au même endroit de l'arborescence)
                obj, created = Structure.objects.get_or_create(
                    nom=nom,
                    parent=parent_obj,
                    institution=actual_institution,
                    defaults={
                        'designation': designation,
                    }
                )

                # Optionnel : si la structure existait déjà mais qu'on veut mettre à jour sa désignation
                if not created and designation:
                    obj.designation = designation
                    obj.save()

                if created:
                    structures_creees += 1

            if errors:
                return JsonResponse({
                    'success': False, 
                    'error': f"{len(errors)} erreur(s) critique(s) rencontrée(s) : \n" + "\n".join(errors[:5])
                }, status=400)

            parent_name = current_structure.nom if current_structure else "la racine"
            return JsonResponse({
                'success': True,
                'message': f"{structures_creees} unité(s) organisationnelle(s) traitée(s) avec succès !"
            })

        except Exception as e:
            return JsonResponse({'success': False, 'error': f"Erreur de traitement interne : {str(e)}"}, status=500)

    return redirect(request.META.get('HTTP_REFERER', '/'))


def delete_hierachie(request, id):
    # 1. Récupération sécurisée de l'objet (renvoie une erreur 404 si l'ID n'existe pas)
    hierachie = get_object_or_404(Structure_Hierachy, id=int(id))

    # 2. Vérification s'il existe des structures (FOSAS, districts, etc.) liées à cette hiérarchie
    if Structure.objects.filter(hierachy=hierachie).exists():
        # Si oui, on refuse la suppression pour éviter les données orphelines
        dj_messages.error(
            request, 
            f'Impossible de supprimer "{hierachie.nom}" car elle est actuellement liée à des structures existantes.'
        )
    else:
        # Si aucune structure n'est liée, on supprime proprement
        hierachie.delete()
        dj_messages.success(request, f'La hiérarchie "{hierachie.nom}" a été supprimée avec succès.')

    # 3. Redirection vers la page précédente ou la liste des hiérarchies
    return redirect(request.META.get('HTTP_REFERER', '/'))


def update_level(request, id):
    """
    Vue permettant de mettre à jour le nom et le rang d'un niveau hiérarchique
    via une requête POST envoyée depuis la modal SweetAlert2.
    """
    # On accepte uniquement les requêtes POST pour la modification
    if request.method == "POST":
        # 1. Récupération sécurisée de l'objet (renvoie une erreur 404 s'il n'existe pas)
        level = get_object_or_404(Structure_Hierachy, id=id)
        
        # 2. Extraction des données envoyées par le formulaire de la modal
        nouveau_nom = request.POST.get('nom')
        nouveau_rang = request.POST.get('rang')
        
        # 3. Validation rapide côté serveur
        if nouveau_nom and nouveau_rang:
            try:
                # Mise à jour des attributs de l'objet
                level.nom = nouveau_nom.strip()
                level.rang = int(nouveau_rang)
                
                # Sauvegarde effective dans la base de données
                level.save()
                
                # Message flash de succès
                dj_messages.success(request, f'Le niveau "{level.nom}" a été mis à jour avec succès.')
            except ValueError:
                dj_messages.error(request, "Le rang fourni doit être un nombre valide.")
            except Exception as e:
                dj_messages.error(request, f"Une erreur est survenue lors de la sauvegarde : {str(e)}")
        else:
            dj_messages.error(request, "Tous les champs (Nom et Rang) sont obligatoires.")
            
    # 4. Redirection vers la page d'où provenait la requête (ou l'index par défaut)
    return redirect('/structures/')


def ModifyHierachy(request, id):
    template = 'modify-hierachy.html'
    hierachie = Structure_Hierachy.objects.get(id=int(id))
    context ={
    'hierachie':hierachie

    }
    return render(request, template, context)


def get_xaf_to_eur_rate():
    # On regarde si le taux est déjà dans le cache
    rate = cache.get('xaf_to_eur_rate')
    
    if not rate:
        # Appel API si le cache est vide
        api_key = '7e806f92320f4c56be0d253b32947ef7'
        url = f"https://api.currencyfreaks.com/v2.0/rates/latest?apikey={api_key}&symbols=EUR,XAF"
        
        try:
            response = requests.get(url).json()
            rates = response['rates']
            # Calcul : (1 / taux_XAF) * taux_EUR
            rate = float(rates['EUR']) / float(rates['XAF'])
            
            # Stocker en cache pour 24h (86400 secondes)
            cache.set('xaf_to_eur_rate', rate, 86400)
        except Exception:
            rate = 0.00152 # Taux de secours
            
    return rate


def liste_packages(request):
    template = 'package.html'
    
    # 1. Récupération des données
    packages = Package.objects.all()
    
    # 2. Récupération du taux et conversion en Decimal
    rate = get_xaf_to_eur_rate() # Votre taux (float)
    rate_decimal = Decimal(str(rate)) # Conversion sécurisée en Decimal
    
    # 3. Calcul
    for p in packages:
        # p.prix est déjà un Decimal, maintenant on multiplie deux Decimals
        p.prix_eur = (p.prix * rate_decimal).quantize(Decimal('0.01'))
    
    # 4. Passage au template
    context = {
        'package': packages
    }
    
    return render(request, template, context)


def Upgrade(request, slug):
    template = 'upgrade.html'
    
    # Sécurité : récupérer le projet, ou None s'il n'existe pas
    project_id = request.GET.get('project_id')
    
    context = {
        'mode_paiement': ModePaiement.objects.all(),
        'package': Package.objects.get(slug=slug),
        'project_id': project_id
    }
    return render(request, template, context)


def ActivePackage(request):
    if request.method != "POST":
        return JsonResponse({'status': 'error', 'message': 'Méthode non autorisée'}, status=405)

    try:
        # Récupération des données
        personnel = get_object_or_404(Personnel, id=request.POST.get('personnel_id'))
        package = get_object_or_404(Package, id=request.POST.get('package_id'))
        old_inst = get_object_or_404(Institution, id=request.POST.get('project_id'))
        personnel_owner, _ = Owner.objects.get_or_create(m_user=personnel.bd_user)

        with db_transaction.atomic():
            # 1. Création de l'abonnement
            date_fin = timezone.now() + timedelta(days=package.duree_jours)
            Abonnement.objects.create(
                client=personnel, package=package, date_fin=date_fin,
                est_actif=False, img=request.FILES.get('proof_file')
            )

            # 2. Duplication de l'Institution
            new_inst = Institution.objects.create(
                nom=f"{old_inst.nom} (Copie)", sigle=old_inst.sigle,
                purpose=old_inst.purpose, owner=personnel_owner,
                img=old_inst.img if old_inst.img else None, is_active=True
            )
            personnel.actual_institution = new_inst
            personnel.save()

            # 3. Hiérarchie (Entities)
            for rel in InsitutionEntities.objects.filter(m_institution=old_inst):
                datasets = rel.dataset.all()
                new_rel = InsitutionEntities.objects.create(
                    m_institution=new_inst, m_entity_type=rel.m_entity_type, m_hierachie=rel.m_hierachie
                )
                new_rel.dataset.set(datasets)

            # 4. Rôles et Fonctions
            for role in Role.objects.filter(actual_institution=old_inst):
                new_role = Role.objects.create(
                    nom=role.nom, description=role.description, actual_institution=new_inst,
                    permissions=role.permissions, m_nature=role.m_nature,
                    is_simple_user=role.is_simple_user, m_simple_auth=role.m_simple_auth,
                    m_extra_fields=role.m_extra_fields, m_extra_types=role.m_extra_types
                )
                for func in Personnel_Function.objects.filter(m_institution=old_inst, m_role=role):
                    Personnel_Function.objects.create(
                        m_personnel=func.m_personnel, m_role=new_role, m_institution=new_inst,
                        m_entity=func.m_entity, m_extra_values=func.m_extra_values
                    )

            # 5. Indicateurs (Mapping pour maintenir les relations)
            indicator_map = {}
            for ind in Indicateur.objects.filter(m_institution=old_inst):
                old_id = ind.id
                ind.pk = None
                ind.m_institution = new_inst
                ind.save()
                indicator_map[old_id] = ind

         
        return JsonResponse({'status': 'success', 'message': 'Projet cloné avec succès.'})

    except Exception as e:
        logger.error(f"Erreur duplication : {e}", exc_info=True)
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@login_required
def valider_abonnement(request, id):
    # if not request.user.is_staff: # Vérification sécurité
    #     return redirect('home')

    if request.method != "POST":
        return HttpResponseNotAllowed(['POST'])
        
    abonnement = get_object_or_404(Abonnement, id=id)
    user = abonnement.client.bd_user
    
    # 1. Activation de l'abonnement
    abonnement.est_actif = True
    abonnement.save()
    
    # 2. Gestion du mot de passe (Uniquement s'il n'en a pas ou s'il est tout neuf)
    # Note : Si user.has_usable_password() est False, cela signifie qu'il n'a pas encore de mot de passe défini.
    # Vous pouvez aussi ajouter une logique custom si vous préférez (ex: si c'est sa première connexion).
    is_new_user = not user.has_usable_password() 
    temp_password = None

    if is_new_user:
        # Génération d'un mot de passe temporaire uniquement pour le nouveau compte
        temp_password = get_random_string(length=10)
        user.set_password(temp_password)
        user.save()
    
    # 3. Préparation de l'e-mail avec le contexte adapté
    client_email = user.email
    context = {
        'nom': abonnement.client.nom or "Cher utilisateur",
        'lien': 'https://operaplus.org/log_account/',
        'email': client_email,
        'password': temp_password,  # Sera None si l'utilisateur avait déjà son mot de passe
        'is_new_user': is_new_user, # Utile pour adapter le texte dans votre template HTML
    }
    
    # Adaptation du texte brut en fonction du statut (Nouveau vs Ancien)
    if is_new_user:
        text_content = f"Bonjour {context['nom']}, votre accès OperaPlus est actif. Login: {client_email} / Mot de passe temporaire: {temp_password}. Connectez-vous ici : {context['lien']}"
        subject = "Bienvenue dans l'Élite — Votre accès OperaPlus est activé"
    else:
        text_content = f"Bonjour {context['nom']}, votre abonnement OperaPlus a été renouvelé avec succès. Connectez-vous avec vos identifiants habituels ici : {context['lien']}"
        subject = "Votre abonnement OperaPlus a été renouvelé !"

    html_content = render_to_string('email/activation_success.html', context)
    
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[client_email]
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        
        if is_new_user:
            dj_messages.success(request, "Activation réussie. Identifiants temporaires envoyés.")
        else:
            dj_messages.success(request, "Abonnement activé. L'utilisateur conserve son mot de passe actuel.")
            
    except Exception as e:
        dj_messages.warning(request, f"Activation faite, mais erreur d'envoi du mail : {e}")
    
    return redirect(request.META.get('HTTP_REFERER', '/'))


def demander_demo(request):
    if request.method == "POST":
        # 1. Récupération des données du formulaire
        nom = request.POST.get('nom')
        email = request.POST.get('email')
        organisation = request.POST.get('organisation', 'Non spécifié')
        secteur = request.POST.get('secteur', 'Non spécifié')
        message_user = request.POST.get('message')
        
        # 2. Construction d'un message plus professionnel
        subject = f"OperaPlus : Nouvelle demande de démo de {nom}"
        
        email_body = f"""
        Une nouvelle demande de démo a été soumise :
        
        --- INFORMATIONS PROSPECT ---
        Nom complet : {nom}
        Email : {email}
        Organisation : {organisation}
        Secteur : {secteur}
        
        --- MESSAGE / CONTEXTE ---
        {message_user}
        """
        
        # 3. Envoi de l'e-mail
        try:
            send_mail(
                subject=subject,
                message=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=['henockmfouapon3@gmail.com'],
                fail_silently=False,
            )
            dj_messages.success(request, "Votre demande a bien été envoyée. Nous vous contacterons rapidement.")
        
        except Exception as e:
            # Enregistrement de l'erreur dans les logs pour débogage
            print(f"Erreur envoi e-mail : {e}")
            dj_messages.error(request, "Une erreur est survenue lors de l'envoi. Veuillez réessayer plus tard.")
            
        return redirect(request.META.get('HTTP_REFERER', '/'))
        
    return redirect('/')


def demos(request):
    template = 'demos.html'
    return render(request, template)


def ActivePackageUser(request):
    try:
        # 1. Récupération des données
        institution_id = request.POST.get('institution')
        old_inst_id = int(institution_id)
        
        old_inst = get_object_or_404(Institution, id=old_inst_id)
        personnel = request.user.personnel

        # 2. Vérification abonnement
        abonnement_actif = Abonnement.objects.filter(
            client=personnel, est_actif=True, date_fin__gte=timezone.now()
        ).select_related('package').first()

        if not abonnement_actif:
            dj_messages.error(request, "Aucun abonnement actif.")
            return redirect('/payment/')
        
        package = abonnement_actif.package

        # 3. Bloc atomique
        with db_transaction.atomic():
            
            # ÉTAPE A : Nouvelle Institution (Génère le nouvel ID)
            new_inst = Institution.objects.get(id=old_inst_id)
            new_inst.pk = None 
            new_inst.nom = f"{old_inst.nom} (Nouveau)"
            new_inst.is_active = True
            new_inst.save() 
            
            NOUVEL_ID_INSTITUTION = new_inst.id 

            # Sécurité mémoire
            old_inst = Institution.objects.get(id=old_inst_id)
            personnel.actual_institution = new_inst
            personnel.save()

            # =========================================================================
            # ÉTAPE B : DUPLICATION SANS BLOCAGE DES TYPES ET ENTITÉS
            # =========================================================================
            entity_mapping = {}

            # Récupérer les pivots de l'ancienne institution
            old_relations = InsitutionEntities.objects.filter(m_institution=old_inst).select_related('m_entity_type')
            
            for rel in old_relations:
                old_type = rel.m_entity_type
                if old_type:
                    # 1. Duplication du Type d'entité
                    old_type_id = old_type.id
                    new_type = old_type
                    new_type.pk = None  
                    if hasattr(new_type, 'm_nom') and new_type.m_nom:
                        new_type.m_nom = f"{new_type.m_nom} (Nouveau)"
                    new_type.save()

                    # 2. FILTRE SÉCURISÉ : On prend toutes les entités de ce type
                    # (On ne filtre plus strictement sur structure_responsable au cas où elle est vide)
                    entities = Entity.objects.filter(m_type_entity_id=old_type_id)

                    for entity in entities:
                        if entity.id not in entity_mapping:
                            old_entity_id = entity.id
                            
                            entity.pk = None  # Clone l'entité
                            if entity.m_nom:
                                entity.m_nom = f"{entity.m_nom} (Nouveau)"
                            
                            # Réassignation du type dupliqué
                            entity.m_type_entity_id = new_type.id
                            
                            # MISE À JOUR DYNAMIQUE : On remplace l'ancien ID partout où il se trouve
                            if entity.structure_responsable_id == old_inst_id or entity.structure_responsable_id is None:
                                entity.structure_responsable_id = NOUVEL_ID_INSTITUTION
                                
                            if entity.structure_accountable_id == old_inst_id or entity.structure_accountable_id is None:
                                entity.structure_accountable_id = NOUVEL_ID_INSTITUTION
                                
                            if entity.structure_consulted_id == old_inst_id:
                                entity.structure_consulted_id = NOUVEL_ID_INSTITUTION
                                
                            if entity.structure_informed_id == old_inst_id:
                                entity.structure_informed_id = NOUVEL_ID_INSTITUTION
                                
                            entity.save()
                            entity_mapping[old_entity_id] = entity

                    # 3. Sauvegarde de la table pivot
                    datasets = list(rel.dataset.all())
                    rel.pk = None
                    rel.m_institution = new_inst  
                    rel.m_entity_type = new_type   
                    rel.save()
                    rel.dataset.set(datasets)

            # =========================================================================
            # ÉTAPE C : HIÉRARCHIES
            # =========================================================================
            if entity_mapping:
                all_hierarchies = EntityHierachie.objects.filter(
                    m_sup_entity_id__in=entity_mapping.keys(),
                    m_sub_entity_id__in=entity_mapping.keys()
                )
                for hierachie in all_hierarchies.distinct():
                    new_sup = entity_mapping.get(hierachie.m_sup_entity_id)
                    new_sub = entity_mapping.get(hierachie.m_sub_entity_id)
                    EntityHierachie.objects.create(m_sup_entity=new_sup, m_sub_entity=new_sub)

            # =========================================================================
            # ÉTAPE D : RÔLES ET FONCTIONS
            # =========================================================================
            for role in Role.objects.filter(actual_institution=old_inst):
                old_role_id = role.pk
                role.pk = None
                if hasattr(role, 'nom') and role.nom:
                    role.nom = f"{role.nom} (Nouveau)"
                elif hasattr(role, 'm_nom') and role.m_nom:
                    role.m_nom = f"{role.m_nom} (Nouveau)"
                role.actual_institution = new_inst  
                role.save()
                
                for func in Personnel_Function.objects.filter(m_institution=old_inst, m_role_id=old_role_id):
                    func.pk = None
                    func.m_institution = new_inst  
                    func.m_role = role  
                    if hasattr(func, 'nom') and func.nom:
                        func.nom = f"{func.nom} (Nouveau)"
                    func.save()

            # =========================================================================
            # ÉTAPE E : INDICATEURS
            # =========================================================================
            for ind in Indicateur.objects.filter(m_institution=old_inst):
                ind.pk = None
                ind.m_institution = new_inst  
                if hasattr(ind, 'nom') and ind.nom:
                    ind.nom = f"{ind.nom} (Nouveau)"
                elif hasattr(ind, 'm_nom') and ind.m_nom:
                    ind.m_nom = f"{ind.m_nom} (Nouveau)"
                ind.save()

            # ÉTAPE F : Nouvel abonnement en attente
            date_fin = timezone.now() + timedelta(days=package.duree_jours)
            Abonnement.objects.create(
                client=personnel, package=package, date_fin=date_fin,
                est_actif=False, img=request.FILES.get('proof_file')
            )

        dj_messages.success(request, f"Duplication réussie. Nouvel ID : {NOUVEL_ID_INSTITUTION}")
        return redirect('/')

    except Exception as e:
        dj_messages.error(request, f"Erreur : {e}")
        return redirect(request.META.get('HTTP_REFERER', '/'))


def payment(request):
    template = "paiement.html"
    context={
    'package':Package.objects.all()
    }
    return render(request, template, context)


def confirmcheckout(request, slug):
    template='confirm-payment.html'
    package = Package.objects.get(slug=slug)
    context={
    'package':package,
    'mode_paiement': ModePaiement.objects.all()
    }
    return render(request, template, context)


def detail_archive(request, archive_id):
    """
    Vue appelée par HTMX pour afficher les détails d'une archive
    dans la sidebar de droite.
    """
    archive = get_object_or_404(Archive, id=archive_id)
    
    # On renvoie uniquement le fragment HTML
    return render(request, 'partials/detail_content.html', {
        'archive': archive
    })


def liste_archives_par_sous_cat(request, sous_cat_id):
    sous_cat = get_object_or_404(Sous_categorie, id=sous_cat_id)
    archives = sous_cat.archives.all()
    
    # On renvoie un fragment HTML (à créer dans templates/partials/archive_list.html)
    return render(request, 'partials/archive_list.html', {
        'archives': archives,
        'sous_cat': sous_cat
    })


def process_paiement(request):
    if request.method != "POST":
        return JsonResponse({'success': False, 'message': 'Méthode invalide'}, status=405)

    try:
        # Enregistrement sécurisé en base de données
        with db_transaction.atomic():
            email = request.POST.get('email')
            name = request.POST.get('nom')
            telephone = request.POST.get('telephone')
            duree = int(request.POST.get('duree', 1))
            package_id = request.POST.get('package_id')
            file = request.FILES.get('preuve_paiement')

            # Gestion User & Personnel (Récupère s'il existe, crée sinon)
            user, created = User.objects.get_or_create(username=email, defaults={'email': email})
            
            personnel, created_p = Personnel.objects.get_or_create(
                mail=email, 
                defaults={'nom': name, 'tel': telephone, 'bd_user': user}
            )
            
            # --- CODE MODIFIÉ ---
            # Si le personnel existe déjà (not created_p), on ne fait rien.
            # On n'écrase plus son nom ni son téléphone.
            # On utilise directement ses infos existantes pour le mail de notification.
            nom_pour_notification = personnel.nom
            tel_pour_notification = personnel.tel
            # --------------------
            
            # Création Abonnement (S'ajoute dans tous les cas)
            package = Package.objects.get(id=package_id)
            montant_final = package.prix * duree
            montant_remise = (montant_final * package.remise) / 100

            net_a_payer = montant_final - montant_remise
            
            abonnement = Abonnement.objects.create(
                client=personnel,
                package=package,
                duree=duree,
                montant=net_a_payer,
                img=file,
                date_fin=timezone.now() + relativedelta(months=duree)
            )

            # Sécurité : On attend que le commit en BD soit REUSSI avant d'envoyer le mail
            db_transaction.on_commit(lambda: send_notifications.delay(
                nom_client=nom_pour_notification, # Utilise le nom réel en BD
                email=email,
                telephone=tel_pour_notification, # Utilise le tel réel en BD
                package_nom=package.nom, 
                duree=duree,
                montant_final=montant_final
            ))

        return JsonResponse({
            'success': True, 
            'message': 'Votre commande est bien enregistrée. Votre paiement est en cours de vérification. Vous recevrez un mail de confirmation sous peu.'
        })

    except Package.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Le package demandé n\'existe pas.'}, status=404)
    except Exception as e:
        print(f"Erreur système : {e}")
        return JsonResponse({'success': False, 'message': 'Une erreur est survenue lors de la soumission.'}, status=400)


def valid_process_paiement(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Méthode non autorisée.'}, status=405)

    try:
        # Récupération et validation sécurisée
        package_id = request.POST.get('package_id')
        duree = int(request.POST.get('duree', 0))
        file = request.FILES.get('preuve_paiement') # Récupération correcte du fichier

        if not all([package_id, duree, file]):
            return JsonResponse({'success': False, 'message': 'Données manquantes.'}, status=400)

        package = get_object_or_404(Package, id=package_id)
        montant_final = package.prix * duree

        # Bloc atomique : tout ou rien
        with db_transaction.atomic():
            abonnement = Abonnement.objects.create(
                client=request.user.personnel,
                package=package,
                duree=duree,
                montant=montant_final,
                img=file,
                date_fin=timezone.now() + relativedelta(months=duree)
            )

        # Envoi d'email (hors du bloc atomique)
        # Note : Pour une vraie application de production, utilisez une file d'attente (Celery)
        try:
            send_mail(
                subject=f"Nouvel abonnement : {request.user.username}",
                message=f"Détails de l'abonnement...\nClient : {request.user.personnel}\nMontant : {montant_final}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=['dairounjankouo2019@gmail.com', 'henockmfouapon3@gmail.com'],
                fail_silently=False,
            )
        except Exception as e:
            # Log l'erreur mais ne bloque pas l'utilisateur
            print(f"Erreur envoi email : {e}")

        return JsonResponse({
            'success': True, 
            'message': 'Votre commande est enregistrée et en cours de vérification.'
        })

    except Exception as e:
        print(f"Erreur système : {e}")
        return JsonResponse({'success': False, 'message': 'Une erreur est survenue.'}, status=500)


def priorisation(request):
    template = 'priorisation.html'
    
    # 1. Récupération du contexte global (votre fonction basis)
    base_context = basis(request)
    actual_institution = base_context.get('actual_institution')
    
    # 2. Récupération des opérations triées (les priorités HAUTE en premier)
    # Note : Si vous utilisez des choix 'HAUTE', 'MOYENNE', 'FAIBLE', l'ordre alphabétique inverse (-priorite)
    # peut fonctionner, sinon triez par date ou par ID selon vos besoins.
    operation_list = Operation.objects.filter(m_institution=actual_institution).order_by('-id')
    
    # 3. Calcul dynamique des volumes pour la colonne de gauche (optionnel mais recommandé)
    # Cela permet d'avoir les vrais chiffres de la base de données
    count_haute = operation_list.filter(priorite='HAUTE').count()
    count_moyenne = operation_list.filter(priorite='MOYENNE').count()
    count_faible = operation_list.filter(priorite='FAIBLE').count()
    
    # 4. Gestion de la pagination (10 éléments par page)
    paginator = Paginator(operation_list, 10)
    page_number = request.GET.get('page')
    
    try:
        operation_page = paginator.get_page(page_number)
    except PageNotAnInteger:
        operation_page = paginator.page(1)
    except EmptyPage:
        operation_page = paginator.page(paginator.num_pages)

    # 5. Construction du contexte final
    context = {
        'actual_institution': actual_institution,
        'operation': operation_page,
        'count_haute': count_haute,
        'count_moyenne': count_moyenne,
        'count_faible': count_faible,
    }

    return render(request, template, context)


@require_POST
def priorisation_update(request):
    """
    Vue asynchrone (AJAX) déclenchée par le bouton H, M ou F du template.
    Modifie la priorité d'une opération et renvoie une réponse JSON.
    """
    try:
        # Extraction des données JSON envoyées par JavaScript
        data = json.loads(request.body)
        operation_id = data.get('id')
        nouvelle_priorite = data.get('priorite')  # Reçoit 'HAUTE', 'MOYENNE' ou 'FAIBLE'
        
        if not operation_id or not nouvelle_priorite:
            return JsonResponse({'error': 'Données incomplètes.'}, status=400)
            
        # Récupération et mise à jour de l'instance
        operation = Operation.objects.get(id=operation_id)
        operation.priorite = nouvelle_priorite
        operation.save()
        
        return JsonResponse({'status': 'success', 'message': 'Priorité mise à jour avec succès.'})
        
    except Operation.DoesNotExist:
        return JsonResponse({'error': 'Opération introuvable.'}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


def delete_categorie_archive(request, id):
    # 1. Récupération de la catégorie par son ID
    categorie = get_object_or_404(Categorie, id=int(id))
    
    # 2. Capturer la page précédente pour une redirection fluide
    next_url = request.META.get('HTTP_REFERER', '/')
    
    # 3. Vérification des liaisons en utilisant le champ exact 'categorie_id' (ou 'categorie')
    # On regarde si des sous-catégories pointent vers l'ID de cette catégorie
    a_des_sous_categories = Sous_categorie.objects.filter(categorie_id=categorie.id).exists()
    
    if a_des_sous_categories:
        dj_messages.error(
            request, 
            f"Suppression impossible : La catégorie '{categorie.nom}' contient encore des sous-catégories associées."
        )
        return redirect(next_url)

    # 4. S'il n'y a aucune sous-catégorie liée, on procède à la suppression
    try:
        categorie.delete()
        dj_messages.success(request, 'La catégorie a été supprimée avec succès !')
    except Exception as e:
        dj_messages.error(request, f"Une erreur technique est survenue lors de la suppression : {e}")
        
    return redirect(next_url)


def fields_institution(request):
    context = basis(request)
    actual_institution=context.get('actual_institution')
    template='fields-institution.html'
    context['fields']= FieldsTaks.objects.filter(institution=actual_institution),
    context['actual_institution'] = actual_institution
    
    return render(request, template, context)


def save_fields(request):
    if request.method == 'POST':
        noms = request.POST.getlist('field_name[]')
        types = request.POST.getlist('field_type[]')
        context = basis(request)
        actual_institution=context.get('actual_institution')
        
        # Bloc atomique : si ça plante, rien n'est enregistré
        with db_transaction.atomic():
            # 1. Suppression des anciens champs pour cette institution
            FieldsTaks.objects.filter(institution=actual_institution).delete()
            
            # 2. Recréation propre des champs reçus
            for nom, type_val in zip(noms, types):
                if nom.strip():
                    FieldsTaks.objects.create(
                        name=nom,
                        type=type_val,
                        institution=actual_institution
                    )
        
        return redirect(request.META.get('HTTP_REFERER','/'))


def delete_entity_type(request, id):
    entity = InsitutionEntities.objects.get(id=int(id))
    entity.delete()
    dj_messages.success(request, 'Suppression reussie')
    return redirect(request.META.get('HTTP_REFERER','/'))


def delete_page(request, id):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    template = 'delete_page_entity.html'
    context ={
    'actual_institution':actual_institution,
    'entity': InsitutionEntities.objects.get(id=int(id))
    }
    return render(request, template, context)


def search_etape(request):
    nature_id = request.GET.get('nature')
    intensite = request.GET.get('intensite')
    
    context = basis(request)
    etapes = Etape.objects.all()                                       # ← référentiel commun à toutes les institutions

    if nature_id:
        etapes = etapes.filter(nature=nature_id)

    # Calcul dynamique de la somme
    field = get_duree_field(intensite)
    total_duration = 0
    if field:
        # Aggregate directement sur le queryset filtré
        total_duration = etapes.aggregate(total=Sum(field))['total'] or 0
        etapes = etapes.filter(**{f"{field}__gt": 0})

    etapes = etapes.order_by('numero_ordre', 'id')                     # ← ajout : dans l'ordre des étapes
    context.update({'etapes': etapes, 'intensite': intensite, 'total_duration': total_duration})
    return render(request, 'etapes.html', context)


def define_etape(request, id):
    template = "etape_nature.html"
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if actual_institution is None:
        return redirect('/no_institution/')
    tache_etapes = Tache.objects.filter(id=int(id)).first()
    # ← ajout : tâche introuvable ou d'une autre institution → retour au raccourci de planification (fail-closed)
    if tache_etapes is None or (not request.user.is_superuser and not InsitutionEntities.objects.filter(
            m_institution=actual_institution, m_entity_type_id=tache_etapes.m_type_entity_id).exists()):
        dj_messages.error(request, "Cette tâche est introuvable dans votre institution.")
        return redirect('/planifier/')
    context={
    'tache':tache_etapes,
    'actual_institution':actual_institution,
    'personnels':Personnel.objects.filter(actual_institution = actual_institution),
    'source_financement':SourceFinancement.objects.filter(institution=actual_institution),
    'structure': Structure.objects.filter(institution=actual_institution),
    'nature': NatureOperation.objects.all().order_by('intitule'),               # ← référentiel commun à toutes les institutions
    # ← la liste attend le choix d'une nature (sinon toutes les natures se mélangent dans un même plan) ;
    #   une institution sans nature voit directement toutes ses étapes
    'etapes': (Etape.objects.none() if NatureOperation.objects.exists()
               else Etape.objects.all().order_by('numero_ordre', 'id')),
    'categorie_operation': CategorieOperation.objects.filter(institution=actual_institution),
    'total_duration':0,
 
    }
    return render(request, template, context)


def detail_personnel(request, mail):
    personnel = Personnel.objects.get(mail=mail)
    # Récupération des opérations liées au personnel
    context = basis(request)
    actual_institution = context.get('actual_institution')
    operations = Operation.objects.filter(personnel_id=personnel.id, m_institution=actual_institution).order_by('-date_debut')
    
    context = basis(request)
    context.update({
        'personnel': personnel,
        'operations': operations,
    })
    return render(request, 'details-personnel.html', context)


def save_operation_step(request):
    """← ajout : tout dans une transaction. Une erreur au milieu ne laisse ni opération sans jalons ni montant
    ajouté à la hiérarchie ; les tâches asynchrones (mail, financement) ne partent qu'après l'enregistrement."""
    with db_transaction.atomic():
        return _save_operation_step(request)


def _save_operation_step(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')
    
    # Détection de la requête Fetch/AJAX
    is_ajax = request.headers.get('Accept') == 'application/json'

    def _refus(message, statut=400):
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': message}, status=statut)
        dj_messages.error(request, message)
        return redirect(request.META.get('HTTP_REFERER', '/'))

    if actual_institution is None:
        return _refus("Aucune institution active.", 403)
    try:
        r_tache_id = request.POST.get('tache')
        r_tache = Tache.objects.get(id=int(r_tache_id))
        # ← ajout : la tâche doit appartenir à l'institution active (fail-closed)
        if not request.user.is_superuser and not InsitutionEntities.objects.filter(
                m_institution=actual_institution, m_entity_type_id=r_tache.m_type_entity_id).exists():
            return _refus("Cette tâche n'appartient pas à votre institution.", 403)
        
        # Helper pour récupérer le personnel
        def get_person(key):
            val = request.POST.get(key, "0")
            return Personnel.objects.get(id=int(val)) if val != "0" else None

        r_perso = get_person('perso')
        r_accountable = get_person('accountable')
        r_consulted = get_person('consulted')
        r_informed = get_person('informed')
        source_ids = request.POST.getlist('source_financement')


        # Dates et infos de base
        date_debut = request.POST.get('date_debut', '').strip()
        date_echeance_str = request.POST.get('date_echeance', '').strip()

        # ← ajout : les étapes sont vérifiées AVANT de créer quoi que ce soit
        lignes_etapes, erreurs_etapes, avert_etapes = lire_etapes_postees(request.POST, actual_institution, _jour(date_debut))
        if erreurs_etapes:
            return _refus("Les étapes ne sont pas valides :\n• " + "\n• ".join(erreurs_etapes))
        if lignes_etapes and not date_echeance_str:
            date_echeance_str = lignes_etapes[-1]['date_fin'].isoformat()   # l'opération finit avec sa dernière étape
        if lignes_etapes and _jour(date_echeance_str) and _jour(date_echeance_str) < lignes_etapes[-1]['date_fin']:
            avert_etapes.append(f"L'échéance de l'opération ({_jour(date_echeance_str):%d/%m/%Y}) est avant la fin de la dernière étape.")
        mois = request.POST.get('mois')
        structure_id = request.POST.get('structure', '').strip()
        
        instance_structure = None
        if structure_id and structure_id.isdigit():
            instance_structure = Structure.objects.get(id=int(structure_id))

        # Logique financière et pondération
        total_financement = Decimal(request.POST.get('total_financement', '0') or '0')
        all_operations = Operation.objects.filter(tache=r_tache)
        new_count = all_operations.count() + 1
        new_ponderation = 100 / new_count
        all_operations.update(ponderation=new_ponderation)

        # Création de l'opération
        operation = Operation.objects.create(
            tache=r_tache,
            nom=request.POST.get('nom'),
            notification=request.POST.get('notification'),
            priorite=request.POST.get('priorite'),
            date_echeance=date_echeance_str if date_echeance_str else None,
            date_debut=date_debut if date_debut else None,
            nature_operation_id=request.POST.get('nature'),
            categorie_id=request.POST.get('categorie'),
            structure=instance_structure,
            periode_ok_id=mois,
            parent_id=request.POST.get('operation_id'),
            ponderation=new_ponderation,
            
            montant_total_source_financement=total_financement,
            personnel=r_perso,
            accountable=r_accountable,
            consulted=r_consulted,
            informed=r_informed,
            m_institution = actual_institution,
            poceded_step=True
           
        )


        if 'file_oko' in request.FILES:
            operation.fichier_joint = request.FILES['file_oko']
            operation.save()

        # Mise à jour de la hiérarchie financière
        def update_hierarchy(current_entity, added_amount):
            current_entity.montant_planifiee = (current_entity.montant_planifiee or 0) + added_amount
            current_entity.save()
            parents = EntityHierachie.objects.filter(m_sub_entity=current_entity)
            for rel in parents:
                update_hierarchy(rel.m_sup_entity, added_amount)

        update_hierarchy(r_tache, total_financement)
        data_to_send = {}
        
        for s_id in source_ids:
            montant = request.POST.get(f'montant_source_{s_id}', '0')
            data_to_send[s_id] = montant

        # 3. Envoi au broker Redis (.delay ne bloque pas l'utilisateur)
        db_transaction.on_commit(lambda: async_register_sources_financement.delay(   # ← après l'enregistrement réel
            operation.id,
            actual_institution.id,
            data_to_send
        ))

        # ← corrigé : les étapes vont dans leur table dédiée (EtapeOperation), une ligne par (opération, étape).
        #   Avant : IndicateurValeur retrouvé par l'étape seule — une 2e opération avec la même étape écrasait la 1re.
        etapes_creees = creer_etapes_operation(operation, lignes_etapes, r_perso, request.POST.get('intensite', ''))

        db_transaction.on_commit(lambda: send_operation_mail.delay(operation.id))

        if is_ajax:
            return JsonResponse({'status': 'success', 'tache_id': r_tache.id, 'operation_id': operation.id,
                                 'etapes': len(etapes_creees), 'avertissements': avert_etapes})
        
        return redirect(f"/taches/{r_tache.id}/")

    except Exception as e:
        db_transaction.set_rollback(True)                                 # ← ajout : rien de créé à moitié
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
        return redirect(request.META.get('HTTP_REFERER','/'))


def details_etapes(request, id):
    context = basis(request)
    operation = get_object_or_404(Operation, id=int(id))
    if not peut_agir_sur_operation(request, operation):                # ← ajout : cloisonnement
        return redirect('/')

    # étapes de l'opération (table EtapeOperation). Les noms d'avant restent lisibles dans le gabarit :
    # etape.intitule, valeur (= progression prévue), date_enregistrement (= fin prévue), duree.
    etapes = (EtapeOperation.objects.filter(operation=operation)
              .select_related('etape', 'responsable', 'declare_par', 'valide_par').prefetch_related('evenements__auteur')
              .order_by('ordre', 'date_fin_prevue', 'id'))
    etapes = list(etapes)
    aujourd_hui = timezone.localdate()
    precedent = 0.0
    for eo in etapes:                                       # ← ajout : ce que la personne peut faire sur chaque étape
        d = droits_etape(request, eo, context)
        eo.peut_r, eo.peut_a, eo.etat_affiche = d['R'], d['A'], etat_etape(eo, aujourd_hui)
        eo.part = max(float(eo.progression_prevue) - precedent, 0.5)      # largeur du tronçon dans la règle 0 → 100 %
        eo.nom_responsable = notif_meal.nom_personne(eo.responsable)
        eo.nom_decideur = notif_meal.nom_personne(eo.valide_par)
        eo.nom_accountable = notif_meal.nom_personne(operation.accountable)      # le même que celui de l'opération
        precedent = max(precedent, float(eo.progression_prevue))
    context.update({'courante': next((e for e in etapes if e.statut not in (EtapeOperation.VALIDEE, EtapeOperation.REALISEE)), None),
                    'nb_validees': sum(e.statut == EtapeOperation.VALIDEE for e in etapes),
                    'avancement_etapes': max([float(e.progression_prevue) for e in etapes if e.statut == EtapeOperation.VALIDEE] or [0]),
                    'aujourd_hui': aujourd_hui,
                    'nom_responsable': notif_meal.nom_personne(operation.personnel),
                    'nom_approbateur': notif_meal.nom_personne(operation.accountable)})

    template = 'etapes-operation.html'          # ← nouvelle page (l'ancienne details-etape.html reste lisible : mêmes clés)
    context.update({
        'operation': operation,
        'etape': etapes
    })
    return render(request, template, context)


def a_propos(request):
    template = "presentation_opera.html"
    return render(request, template)


def annonces(request):
    return render(request, 'annonces.html')


@csrf_exempt
def api_chat(request):
    if request.method == 'POST':
        try:
            # 1. Récupérer le message et l'ID de l'indicateur
            data = json.loads(request.body)
            user_message = data.get('message', '')
            indicateur_id = data.get('indicateur_id')

            # 2. Interroger la table IndicateurValeur en filtrant par l'indicateur lié
            if indicateur_id:
                valeurs_indicateur = IndicateurValeur.objects.select_related('indicateur', 'periode_ok').filter(indicateur_id=indicateur_id).order_by('-date_enregistrement')[:5]
            else:
                valeurs_indicateur = IndicateurValeur.objects.select_related('indicateur', 'periode_ok').all().order_by('-date_enregistrement')[:5]
            
            # 3. Sérialiser les données selon les champs réels de votre modèle
            donnees_contexte = []
            for iv in valeurs_indicateur:
                donnees_contexte.append({
                    "nom_valeur": iv.nom,
                    "indicateur": iv.indicateur.m_name if iv.indicateur else "N/A",
                    "periode": str(iv.periode_ok) if iv.periode_ok else "N/A",
                    "valeur": str(iv.valeur) if iv.valeur else "N/A",
                    "valeur_cumulee": iv.valeur_cumulee,
                    "valeur_moyenne": iv.valeur_moyenne,
                    "type_donnee": iv.type_donnee,
                    "reference_cible": iv.reference_cible,
                    "date_saisie": str(iv.date_saisie) if iv.date_saisie else "N/A"
                })

            # 4. Initialiser le client Anthropic
            client = anthropic.Anthropic()

            # 5. Construire le prompt utilisateur avec le contexte des valeurs
            prompt_utilisateur = f"""
            Contexte des données de la table IndicateurValeur :
            {json.dumps(donnees_contexte, ensure_ascii=False, indent=2)}

            Message de l'utilisateur : {user_message}
            """

            # 6. Appel à l'API Anthropic (Nom de modèle corrigé)
            response = client.messages.create(
                model="claude-3-5-sonnet-latest",
                max_tokens=1500,
                messages=[
                    {
                        "role": "user",
                        "content": prompt_utilisateur
                    }
                ]
            )

            # 7. Extraction sécurisée du texte (Gestion robuste des blocs multiples / ThinkingBlock)
            ai_reply = ""
            for block in response.content:
                if hasattr(block, 'text') and block.text:
                    ai_reply += block.text

            if not ai_reply:
                ai_reply = "Aucune réponse textuelle générée par le modèle."

            return JsonResponse({'reply': ai_reply})

            print(f"Erreur API Anthropic: {str(e)}") # Log optionnel dans la console
        except Exception as e:
            return JsonResponse({'reply': f"Erreur serveur lors du traitement : {str(e)}"}, status=500)

    return JsonResponse({'reply': "Méthode non autorisée."}, status=405)


def AdvanceDashboard(request):
    # Conservez votre fonction 'basis(request)' si vous l'utilisez pour l'institution active
    context = basis(request) 
    
    # Clé secrète Metabase (Idéalement, stockez-la dans vos variables d'environnement ou settings.py)
    METABASE_SECRET_KEY = "832c12a692351836c36df236d173c2f80b360094445a39f1c760141d78fc575f"
    
    # Payload du JWT pour le tableau de bord numéro 2
    payload = {
        "resource": {"dashboard": 2},
        "params": {},
        "exp": round(time.time()) + (60 * 10) # Expiration dans 10 minutes
    }
    
    # Génération du token
    token = jwt.encode(payload, METABASE_SECRET_KEY, algorithm="HS256")
    
    # Passage du token au contexte du template
    context['metabase_token'] = token
    
    template = "advance_dashboard.html"
    return render(request, template, context)


TYPE_PREVISION = 'PREVISION'      # les prévisions ne sont pas des déclarations à valider


def _q_declaration():
    """Toute ligne qui n'est pas une prévision (type_donnee vide compris)."""
    return Q(type_donnee__isnull=True) | ~Q(type_donnee=TYPE_PREVISION)


def _poser(obj, nom, valeur):
    """Pose un attribut calculé pour le template, sans écraser une propriété du modèle si elle existe déjà."""
    try:
        setattr(obj, nom, valeur)
    except AttributeError:
        pass


def accountable(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')

    # ← corrigé : un compte sans fiche personnel (admin, compte de service) faisait planter la page
    personnel = getattr(request.user, 'personnel', None)

    if personnel is None or actual_institution is None:
        operation_accountable = []
        jalons_a_valider_perso = 0
    else:
        operation_accountable = list(Operation.objects
                                     .filter(accountable=personnel, m_institution=actual_institution, etat=1)
                                     .select_related('m_institution')      # ← ajout : sigle et logo sans 1 requête par carte
                                     .order_by('date_echeance', 'id'))     # ← corrigé : échéances les plus proches d'abord
        _ajouter_stats_jalons(operation_accountable)
        jalons_a_valider_perso = sum(o.nb_a_valider for o in operation_accountable)

    # ← ajout : dossiers d'examen des jalons déclarés + vigie d'alertes (section JALONS)
    dossiers, alertes = dossiers_validation(operation_accountable, personnel, _est_admin(request, context)) \
        if operation_accountable else ({}, [])
    context['operation_accountable'] = operation_accountable
    context['jalons_a_valider_perso'] = jalons_a_valider_perso
    context['dossiers_validation'] = {str(k): v for k, v in dossiers.items()}
    context['alertes_validation'] = alertes
    context['nb_critiques'] = sum(1 for a in alertes if a['niveau'] == 'critique')
    context['examiner'] = request.GET.get('examiner', '') if (request.GET.get('examiner') or '').isdigit() else ''

    # ← ajout : étapes déclarées réalisées qui attendent CETTE personne (accountable), dans ses institutions
    if personnel is not None and actual_institution is not None:
        ops_etapes, dos_etapes = dossiers_etapes(personnel, institutions_du_personnel(personnel) | {actual_institution.id})
    else:
        ops_etapes, dos_etapes = [], {}
    nb_par_op = {d['id']: d['nb'] for d in ops_etapes}
    for o in operation_accountable:
        o.nb_etapes_a_valider = nb_par_op.get(o.id, 0)
    context['operations_etapes'] = ops_etapes
    context['dossiers_etapes'] = {str(k): v for k, v in dos_etapes.items()}
    context['etapes_a_valider_perso'] = sum(nb_par_op.values())
    context['examiner_etapes'] = request.GET.get('etapes', '') if (request.GET.get('etapes') or '').isdigit() else ''
    return render(request, 'accountable.html', context)


def count_accountable_operation(request):
    context = basis(request)
    # Correction : ajout des guillemets pour la clé du dictionnaire
    actual_institution = context.get('actual_institution')
    
    if not actual_institution or not hasattr(request.user, 'personnel'):
        return JsonResponse({'data_accountable': 0, 'data_etapes': 0})

    count_operation_accountable = Operation.objects.filter(
        accountable=request.user.personnel, 
        m_institution=actual_institution, 
        etat=1
    ).count()

    return JsonResponse({'data_accountable': count_operation_accountable,
                         'data_etapes': etapes_a_valider_de(request.user.personnel)})   # ← ajout : étapes à valider


def TacheInformed(request):
    context= basis(request)
    actual_institution = context.get('actual_institution')
    operation_informed = PersonnelInformed.objects.filter(
        informed=request.user.personnel, 
  
        etat=2
    ).order_by('id')
    context['operation_informed'] = operation_informed
    return render(request,'tache_informed.html', context)


def AvisConsulted(request, id):
    context= basis(request)
    actual_institution = context.get('actual_institution')
    operation = Operation.objects.get(id=int(id))
    context['operation'] = operation
    return render(request, 'avis-consulted.html', context)


def SendAvis(request):
    if request.method == "POST":
        commentaire = request.POST.get('commentaire')
        fichier = request.FILES.get('piece_jointe')
        tache_id = request.POST.get('operation')
        
        instance_operation = get_object_or_404(Operation, id=int(tache_id))
        destinataire_mail = getattr(instance_operation.personnel, 'mail', None)
        
        # 1. Enregistrement dans la table HistoricRACI
        historic_entry = HistoricRACI.objects.create(
            m_operation=instance_operation,
            m_role=request.user,
            m_commentaire=commentaire,
            file=fichier,
            m_date_realisation=date.today()
        )

        emmetteur = getattr(instance_operation.consulted, 'mail', None)
        
        # 2. Envoi du mail HTML personnalisé
        if destinataire_mail:
            sujet = f"Nouvel avis sur la tâche : {instance_operation.nom}"
            
            # Données à injecter dans le template HTML
            contexte_email = {
                'operation': instance_operation,
                'commentaire': commentaire,
                'auteur_nom': emmetteur,
                'piece_jointe': fichier,  # On passe le fichier au contexte pour afficher son nom si besoin
            }
            
            # Rendu du template HTML en chaîne de caractères
            html_content = render_to_string('email/email_avis.html', contexte_email)
            text_content = strip_tags(html_content)
            
            # Création de l'e-mail enrichi
            email = EmailMultiAlternatives(
                subject=sujet,
                body=text_content,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[destinataire_mail]
            )
            email.attach_alternative(html_content, "text/html")
            
            # AJOUT : Joindre le fichier au mail s'il est présent
            if fichier:
                # fichier.read() lit le contenu binaire, fichier.name donne le nom d'origine
                email.attach(fichier.name, fichier.read(), fichier.content_type)
            
            # Envoi effectif
            email.send(fail_silently=False)
            dj_messages.success(request, "Votre Avis a ete Soumit")
        
        return redirect('/tache_consulted/')

    return redirect('/tache_consulted/')


def HistoriqueTask(request, id):
    operation = Operation.objects.get(id=int(id))
    historique_list = HistoricRACI.objects.filter(m_operation = operation)
    context = basis(request)
    actual_institution = context.get('actual_institution')
    context['historique_list'] = historique_list
    context['operation'] = operation
    return render(request, 'avis_informed.html', context)


def details_operation(request, id):
    template = 'details-operation.html'
    context = basis(request)
    actual_institution = context.get('actual_institution')
    # ← ajout : opération d'une autre institution de la personne → on bascule dessus, puis on réaffiche
    if basculer_vers_operation(request, Operation.objects.filter(id=int(id)).first()):
        return redirect(request.get_full_path())
    operation = get_object_or_404(Operation, id=int(id), m_institution=actual_institution)

    context.update({
        'operation': operation,
        'jalons': (JalonOperation.objects
                   .filter(operation=operation, actif=True)
                   .select_related('personnel', 'saisi_par', 'valide_par')
                   .order_by('date_delais', 'ordre')),
        'dataset_operation': DataSetOperation.objects.filter(operation=operation),
        'structure': Structure.objects.filter(institution=actual_institution),   # structures proposées pour la duplication
        'personnelinformed': PersonnelInformed.objects.filter(operation=operation).select_related('informed'),
        'personnel_consulted': PersonnelConsulted.objects.filter(operation=operation).select_related('consulted'),
        'financement_operation': FinancementOperation.objects.filter(operation=operation).select_related('source_financement'),
    })
    return render(request, template, context)


# Éléments liés à copier : clé envoyée par le formulaire -> modèle (lié par le champ `operation`)
RELATED_MODELS = {
    'datasets': lambda: DataSetOperation,
    'consulted': lambda: PersonnelConsulted,
    'informed': lambda: PersonnelInformed,
    'valeurs': lambda: IndicateurValeur,
    'financements': lambda: FinancementOperation,
    'jalons': lambda: JalonOperation,
}

# Pour les jalons, on copie le PLAN seulement : la copie repart à zéro (rien de réalisé, rien de validé).
REMISE_A_ZERO_JALON = dict(taux_realise=None, date_constat=None, commentaire='', justificatif=None,
                           saisi_par=None, date_saisie=None, valide_par=None, date_validation=None,
                           motif_rejet='', rappel_envoye_le=None, alerte_envoyee_le=None)


def _has_field(model, name):
    try:
        model._meta.get_field(name)
        return True
    except FieldDoesNotExist:
        return False


def _clone(instance, **overrides):
    """Copie une ligne en base (nouvel id), avec ses ManyToMany simples."""
    model = type(instance)
    fresh = model.objects.get(pk=instance.pk)          # copie de travail, l'original n'est pas modifié
    m2m = {
        f.name: list(getattr(fresh, f.name).all())
        for f in model._meta.many_to_many
        if f.remote_field.through._meta.auto_created     # on ignore les M2M avec table intermédiaire perso
    }
    fresh.pk = None
    fresh.id = None
    fresh._state.adding = True
    for field, value in overrides.items():
        setattr(fresh, field, value)
    fresh.save()
    for name, values in m2m.items():
        getattr(fresh, name).set(values)
    return fresh


def _page_retour(request, source):
    """Retour vers la page de la tâche de l'opération (ou, à défaut, la page précédente)."""
    tache_id = source.tache_id or request.POST.get('tache')
    if tache_id:
        return f'/taches/{tache_id}/'
    return request.META.get('HTTP_REFERER') or '/'


@require_POST
def dupliquer_operation_structures(request, id):
    source = get_object_or_404(Operation, id=int(id))
    retour = _page_retour(request, source)

    context = basis(request)
    actual_institution = context.get('actual_institution')

    # Une copie par structure cochée — uniquement les structures de l'institution courante
    ids = [i for i in request.POST.getlist('structures') if str(i).isdigit()]
    structures = list(Structure.objects.filter(institution=actual_institution, id__in=ids))
    if not structures:
        dj_messages.warning(request, "Sélectionnez au moins une structure pour dupliquer l'opération.")
        return redirect(retour)

    a_copier = set(request.POST.getlist('copier'))
    ajouter_suffixe = request.POST.get('suffixe') == '1'

    copies = []
    with db_transaction.atomic():                       # tout ou rien : pas de copie à moitié faite
        for structure in structures:
            overrides = {'structure': structure}
            if ajouter_suffixe:
                overrides['nom'] = f"{source.nom or ''} — {structure.nom}".strip(' —')

            # Copie de l'opération : tous les champs + le ManyToMany `dataset`
            copie = _clone(source, **overrides)

            # Copie des éléments liés cochés dans la fenêtre
            for cle, get_model in RELATED_MODELS.items():
                if cle not in a_copier:
                    continue
                model = get_model()
                extra = {'structure': structure} if _has_field(model, 'structure') else {}
                lignes = model.objects.filter(operation=source)
                if cle == 'jalons':
                    lignes = lignes.filter(actif=True)       # seulement le plan en vigueur
                    extra = {k: v for k, v in REMISE_A_ZERO_JALON.items() if _has_field(model, k)}
                    if _has_field(model, 'statut_validation'):
                        extra['statut_validation'] = model._meta.get_field('statut_validation').default
                for ligne in lignes:
                    _clone(ligne, operation=copie, **extra)

            copies.append(copie)

    n = len(copies)
    noms = ', '.join(s.nom for s in structures[:3]) + (f' et {n - 3} autre(s)' if n > 3 else '')
    dj_messages.success(
        request,
        f"« {source.nom} » dupliquée en {n} opération{'s' if n > 1 else ''} : {noms}.",
    )
    return redirect(retour)


PAR_PAGE = 50


ROLES_SIMPLES = (('r', 'personnel', 'Responsable'), ('a', 'accountable', 'Accountable'), ('m', 'participant', 'Manager'))


ROLES_MULTIPLES = (('c', 'PersonnelConsulted', 'consulted', 'Consultés'), ('i', 'PersonnelInformed', 'informed', 'Informés'))


def _nom(personne):
    return getattr(personne, 'full_name', None) or str(personne)


def _ids(valeur):
    """'3,7,12' ou ['3', '7'] -> {3, 7, 12}"""
    if isinstance(valeur, (list, tuple)):
        valeur = ','.join(str(v) for v in valeur)
    return {int(x) for x in str(valeur or '').split(',') if x.strip().isdigit()}


def _personnel_institution(actual_institution):
    """Personnel rattaché (Personnel_Structure) aux structures de l'institution, groupé par structure."""
    liens = (Personnel_Structure.objects
             .filter(m_structure__institution=actual_institution, m_personnel__isnull=False)
             .select_related('m_personnel', 'm_structure')
             .order_by('m_structure__nom'))
    personnes, groupes = {}, {}
    for lien in liens:
        p, s = lien.m_personnel, lien.m_structure
        personnes[p.id] = p
        groupes.setdefault(s.id, {'structure': s, 'membres': []})['membres'].append(
            {'personne': p, 'responsable': bool(lien.m_responsable)})
    for g in groupes.values():
        g['membres'].sort(key=lambda m: (not m['responsable'], _nom(m['personne']).lower()))
    return personnes, list(groupes.values())


def _url_retour(request, garder_selection=False):
    """Même page (tâche + numéro de page) ; la sélection n'est gardée que si rien n'a été appliqué."""
    params = {k: request.GET[k] for k in ('tache', 'page') if request.GET.get(k)}
    if garder_selection:
        ids = sorted(_ids(request.POST.getlist('operations')))
        if ids:
            params['ops'] = ','.join(map(str, ids))
    return request.path + ('?' + urlencode(params) if params else '')


def planification_by_lot(request):
    """
    Attribution du RACI par lots, en 3 étapes :
      1. cocher des opérations   2. choisir les personnes par rôle   3. appliquer.
    URL : /planification-lot/?tache=<id>&ops=<id,id>&page=<n>
    """
    template = 'planification_lot.html'
    context = basis(request)
    actual_institution = context.get('actual_institution')

    base = Operation.objects.filter(m_institution=actual_institution).exclude(is_deleted=True)

    tache = None
    tache_id = request.GET.get('tache', '')
    operations = base
    if tache_id.isdigit():
        tache = Tache.objects.filter(id=int(tache_id)).first()
        if tache:
            operations = operations.filter(tache=tache)

    personnes, groupes_structures = _personnel_institution(actual_institution)

    # ── 3. Appliquer ──────────────────────────────────────────────────────────
    if request.method == 'POST':
        cibles = list(base.filter(id__in=_ids(request.POST.getlist('operations'))))
        if not cibles:
            dj_messages.warning(request, "Étape 1 : cochez au moins une opération.")
            return redirect(_url_retour(request))

        # Rôles simples : '' = ne pas modifier, '0' = retirer, sinon id d'un membre de l'institution
        simples, resume = {}, []
        for cle, champ, libelle in ROLES_SIMPLES:
            v = request.POST.get(cle, '')
            if v == '0':
                simples[champ] = None
                resume.append(f"{libelle} retiré")
            elif v.isdigit() and int(v) in personnes:
                simples[champ] = personnes[int(v)]
                resume.append(f"{libelle} : {_nom(personnes[int(v)])}")

        # Rôles multiples : mode = '' (ne pas modifier) | ajouter | remplacer | retirer
        modeles = {'PersonnelConsulted': PersonnelConsulted, 'PersonnelInformed': PersonnelInformed}
        multiples = []
        for cle, nom_modele, champ, libelle in ROLES_MULTIPLES:
            mode = request.POST.get(f'{cle}_mode', '')
            choisis = [i for i in _ids(request.POST.getlist(cle)) if i in personnes]
            if mode in ('ajouter', 'retirer') and not choisis:
                continue
            if mode in ('ajouter', 'remplacer', 'retirer'):
                multiples.append((modeles[nom_modele], champ, mode, set(choisis)))
                noms = ', '.join(_nom(personnes[i]) for i in choisis)
                if mode == 'remplacer' and not choisis:
                    resume.append(f"{libelle} : liste vidée")
                else:
                    resume.append({'ajouter': f"{libelle} + {noms}",
                                   'remplacer': f"{libelle} = {noms}",
                                   'retirer': f"{libelle} − {noms}"}[mode])

        if not simples and not multiples:
            dj_messages.warning(request, "Étape 2 : choisissez au moins une personne pour un rôle.")
            return redirect(_url_retour(request, garder_selection=True))

        with db_transaction.atomic():
            for op in cibles:
                if simples:
                    for champ, valeur in simples.items():
                        setattr(op, champ, valeur)
                    op.save(update_fields=list(simples))
                for model, champ, mode, choisis in multiples:
                    lignes = model.objects.filter(operation=op)
                    actuels = set(lignes.values_list(f'{champ}_id', flat=True))
                    if mode == 'remplacer':
                        lignes.exclude(**{f'{champ}_id__in': choisis}).delete()
                        a_creer = choisis - actuels
                    elif mode == 'ajouter':
                        a_creer = choisis - actuels
                    else:  # retirer
                        lignes.filter(**{f'{champ}_id__in': choisis}).delete()
                        a_creer = set()
                    model.objects.bulk_create([model(operation=op, **{f'{champ}_id': pid}) for pid in a_creer])

        n = len(cibles)
        dj_messages.success(request, f"RACI appliqué à {n} opération{'s' if n > 1 else ''} — " + ' · '.join(resume))
        return redirect(_url_retour(request))

    # ── Affichage ─────────────────────────────────────────────────────────────
    # Baromètres : couverture de chaque rôle sur TOUTES les opérations filtrées (pas seulement la page)
    a_c = Exists(PersonnelConsulted.objects.filter(operation=OuterRef('pk'), consulted__isnull=False))
    a_i = Exists(PersonnelInformed.objects.filter(operation=OuterRef('pk'), informed__isnull=False))
    couverture = operations.annotate(a_c=a_c, a_i=a_i).aggregate(
        total=Count('id'),
        r=Count('id', filter=Q(personnel__isnull=False)),
        a=Count('id', filter=Q(accountable__isnull=False)),
        c=Count('id', filter=Q(a_c=True)),
        i=Count('id', filter=Q(a_i=True)),
        m=Count('id', filter=Q(participant__isnull=False)),
        complet=Count('id', filter=Q(personnel__isnull=False, accountable__isnull=False,
                                     participant__isnull=False, a_c=True, a_i=True)),
    )
    total = couverture['total'] or 0
    pct = lambda n: round(100 * n / total) if total else 0
    barometres = [
        {'cle': cle, 'libelle': lib, 'n': couverture[cle], 'pct': pct(couverture[cle])}
        for cle, lib in (('r', 'Responsable'), ('a', 'Accountable'), ('c', 'Consultés'), ('i', 'Informés'), ('m', 'Manager'))
    ]

    operations = (operations
                  .select_related('personnel', 'accountable', 'participant', 'structure', 'tache')
                  .order_by('tache_id', 'date_debut', 'id'))
    page_obj = Paginator(operations, PAR_PAGE).get_page(request.GET.get('page'))
    preselection = _ids(request.GET.get('ops'))
    lignes = list(page_obj.object_list)
    ids_page = [op.id for op in lignes]

    consultes, informes = {}, {}
    for row in PersonnelConsulted.objects.filter(operation_id__in=ids_page, consulted__isnull=False).select_related('consulted'):
        consultes.setdefault(row.operation_id, []).append(_nom(row.consulted))
    for row in PersonnelInformed.objects.filter(operation_id__in=ids_page, informed__isnull=False).select_related('informed'):
        informes.setdefault(row.operation_id, []).append(_nom(row.informed))
    for op in lignes:                                   # RACI actuel, prêt pour le template
        op.raci_c = consultes.get(op.id, [])
        op.raci_i = informes.get(op.id, [])
        op.raci_score = sum(map(bool, (op.personnel_id, op.accountable_id, op.raci_c, op.raci_i, op.participant_id)))
        op.raci_pct = op.raci_score * 20
        op.raci_complet = op.raci_score == 5

    context.update({
        'tache': tache,
        'taches': Tache.objects.filter(id__in=base.exclude(tache__isnull=True).values('tache_id')),
        'operations': lignes,
        'page_obj': page_obj,
        'total_operations': page_obj.paginator.count,
        'preselection': preselection,
        'preselection_hors_page': sorted(preselection - set(ids_page)),   # cochées sur d'autres pages
        'ops_param': ','.join(map(str, sorted(preselection))),
        'barometres': barometres,
        'taux_complet': pct(couverture['complet']),
        'nb_complet': couverture['complet'],
        'groupes_structures': groupes_structures,
        'nb_membres': len(personnes),
        'sans_responsable': total - couverture['r'],
    })
    return render(request, template, context)


def _lib(obj):
    for champ in ('nom', 'm_nom', 'intitule', 'libelle', 'm_name', 'name'):
        val = getattr(obj, champ, None)
        if val:
            return str(val)
    return str(obj)


def _lib_periode(p):
    return p.nicename or p.nom or str(p)


def _periodes_du_dataset(dataset):
    """PeriodeOk correspondant à la périodicité du DataSet (FK vers Periode ou simple texte)."""
    qs = PeriodeOk.objects.all()
    pid = getattr(dataset, 'periodicite_id', None)
    if pid:                                        # DataSet.periodicite = ForeignKey(Periode)
        qs = qs.filter(periodicite_id=pid)
    elif getattr(dataset, 'periodicite', None):    # DataSet.periodicite = texte ("Trimestrielle"…)
        qs = qs.filter(periodicite__nom__iexact=str(dataset.periodicite))
    else:
        return PeriodeOk.objects.none()
    inst = getattr(dataset, 'm_institution_id', None)
    if inst:
        qs = qs.filter(Q(institution_id=inst) | Q(institution__isnull=True))
    return qs


def _en_date(d):
    """datetime → date ; date ou None inchangés."""
    return d.date() if d and hasattr(d, 'date') else d


def _statut(p, today):
    debut = _en_date(p.date_debut)
    fin = _en_date(p.date_fin)                     # ← corrigé : date_fin aussi (un datetime comparé à une date plantait)
    if debut and debut > today:
        return 'a_venir'
    if fin and fin >= today:
        return 'en_cours'
    return 'cloturee'


def completude_collecte(request, id):
    """
    Complétude de la collecte d'un DataSet :
      - périodes attendues (selon la périodicité du DataSet) et nombre de structures saisies / non saisies ;
      - liste des structures déclarées avec leur statut par période ;
      - structures ayant déjà saisi (classement, périodes couvertes).
    Une structure a « saisi » une période dès qu'elle a au moins une valeur (hors cible) pour un indicateur du DataSet.
    """
    dataset = get_object_or_404(DataSet, id=int(id))
    context = basis(request)
    # ← ajout : un jeu de données d'une autre institution n'est pas consultable
    inst = context.get('actual_institution')
    if getattr(dataset, 'm_institution_id', None) and inst and dataset.m_institution_id != inst.id:
        raise Http404
    today = timezone.localdate() if timezone.is_aware(timezone.now()) else timezone.now().date()

    indicateurs = list(dataset.m_indicateurs.all())
    if not indicateurs and dataset.m_indicateur_id:
        indicateurs = [dataset.m_indicateur]
    structures = sorted(dataset.m_structures.all(), key=lambda s: _lib(s).lower())
    total = len(structures)

    valeurs = IndicateurValeur.objects.filter(
        indicateur_id__in=[i.id for i in indicateurs],
        structure_id__in=[s.id for s in structures],
        valeur__isnull=False, reference_cible=False, periode_ok__isnull=False,
        type_donnee="valeur_form",      # ← corrigé : seulement les RÉALISATIONS (comme dans votre analyse_data) ;
                                        #   les cibles (type_donnee "valeur") étaient comptées comme des saisies
    )
    periodes_ds = _periodes_du_dataset(dataset)

    # ---- Années disponibles : celles des périodes attendues + celles où il y a des saisies
    annees = {a for a in valeurs.values_list('periode_ok__annee', flat=True) if a}
    annees |= {a for a in periodes_ds.values_list('annee', flat=True) if a}
    annees = sorted(annees, reverse=True)
    annee = request.GET.get('annee') or (str(today.year) if today.year in annees else (str(annees[0]) if annees else ''))
    if annee and annee not in {str(a) for a in annees}:          # ← corrigé : ?annee=abc faisait planter la requête
        annee = str(annees[0]) if annees else ''
    if annee:
        valeurs = valeurs.filter(periode_ok__annee=annee)
        periodes_ds = periodes_ds.filter(annee=annee)

    # ---- Qui a saisi quoi
    ont_saisi, par_structure = {}, {}
    for p_id, s_id in valeurs.values_list('periode_ok_id', 'structure_id').distinct():
        ont_saisi.setdefault(p_id, set()).add(s_id)
        par_structure.setdefault(s_id, set()).add(p_id)

    # ---- Périodes : attendues + toute période où il y a déjà une saisie
    ids_periodes = set(periodes_ds.values_list('id', flat=True)) | set(ont_saisi)
    periodes_objs = list(PeriodeOk.objects.filter(id__in=ids_periodes)
                         .order_by('annee', 'numero_ordre', 'date_debut', 'id'))

    periodes = []
    for p in periodes_objs:
        ids = ont_saisi.get(p.id, set())
        saisies = [s for s in structures if s.id in ids]
        non_saisies = [s for s in structures if s.id not in ids]
        statut = _statut(p, today)
        periodes.append({
            'periode': p,
            'label': _lib_periode(p),
            'statut': statut,
            'du': statut == 'cloturee',     # exigible = période terminée (une période en cours ne met personne en retard)
            'nb_saisies': len(saisies),
            'nb_non_saisies': len(non_saisies),
            'pct': round(100 * len(saisies) / total) if total else 0,
            'saisies': saisies,
            'non_saisies': non_saisies,
        })
    dues = [x for x in periodes if x['du']]
    ids_dues = {x['periode'].id for x in dues}
    nb_dues = len(dues)

    # ---- Par structure
    stats = {r['structure_id']: r for r in
             valeurs.values('structure_id').annotate(nb=Count('id'), derniere=Max('date_saisie'))}
    structures_info = []
    for s in structures:
        faites = par_structure.get(s.id, set())
        faites_dues = faites & ids_dues
        nb_ok = len(faites_dues)
        etat = 'jamais' if not faites else ('ajour' if nb_ok == nb_dues else 'retard')
        # ← corrigé : rien d'exigible (aucune période clôturée) → à jour = 100 %, plus une barre rouge à 0 %
        pct_s = round(100 * nb_ok / nb_dues) if nb_dues else (100 if faites else 0)
        st = stats.get(s.id, {})
        structures_info.append({
            'structure': s,
            'nom': _lib(s),
            'etat': etat,
            'cases': [{'periode': x['periode'], 'label': x['label'], 'statut': x['statut'],
                       'ok': x['periode'].id in faites, 'du': x['du']} for x in periodes],
            'manquantes': [x['label'] for x in dues if x['periode'].id not in faites],
            'nb_periodes': nb_ok,
            'pct': pct_s,
            'nb_valeurs': st.get('nb', 0),
            'derniere': st.get('derniere'),
        })

    structures_saisies = sorted((x for x in structures_info if x['etat'] != 'jamais'),
                                key=lambda x: (-x['pct'], -x['nb_valeurs'], x['nom'].lower()))
    cases_dues = total * nb_dues
    cases_ok = sum(x['nb_saisies'] for x in dues)
    taux = round(100 * cases_ok / cases_dues) if cases_dues else 0
    nb_ajour = sum(1 for x in structures_info if x['etat'] == 'ajour')
    nb_retard = sum(1 for x in structures_info if x['etat'] == 'retard')
    nb_jamais = sum(1 for x in structures_info if x['etat'] == 'jamais')
    # ← corrigé : sans période clôturée, on ouvre la période EN COURS (avant : la première de l'année)
    courante = (next((x for x in reversed(dues)), None)
                or next((x for x in periodes if x['statut'] == 'en_cours'), None)
                or (periodes[0] if periodes else None))

    context.update({
        'dataset': dataset,
        'annees': annees,
        'annee': annee,
        'total_structures': total,
        'periodes': periodes,
        'periode_courante': courante,
        'structures_info': structures_info,
        'structures_saisies': structures_saisies,
        'nb_periodes': nb_dues,
        'nb_ont_saisi': len(structures_saisies),
        'nb_ajour': nb_ajour,
        'nb_retard': nb_retard,
        'nb_jamais': nb_jamais,
        'taux': taux,
        'cases_ok': cases_ok,
        'cases_dues': cases_dues,
        'pct_ont_saisi': round(100 * len(structures_saisies) / total) if total else 0,
    })
    return render(request, 'completude-collecte.html', context)


TAILLES = (25, 50, 100)


TRIS = {
    'echeance': ('date_echeance', 'id'),
    '-echeance': ('-date_echeance', '-id'),
    'nom': ('nom', 'id'),
    'avancement': ('_valide', 'id'),
    '-avancement': ('-_valide', '-id'),
    'responsable': ('personnel__nom', 'nom'),
}


def _champs_operation():
    return {f.name for f in Operation._meta.get_fields()}


def _nom_personne(p):
    if not p:
        return None
    return getattr(p, 'full_name', None) or ' '.join(x for x in [getattr(p, 'nom', ''), getattr(p, 'prenom', '')] if x).strip() or str(p)


def microplan_operations(request):
    """
    Micro-planification d'une structure, en JSON, pensée pour des milliers d'opérations :
      - filtres côté serveur (recherche, statut, responsable), tri et pagination ;
      - statistiques calculées en base (quelques requêtes agrégées, pas de boucle Python sur toutes les lignes).
    Paramètres GET : structure, q, statut (valide|attente|nonvalide|retard), responsable, tri, page, taille.
    Statut : déclaré > validé → en attente ; validé > 0 → validé ; sinon non validé (même règle que la page des opérations).
    """
    try:
        structure_id = int(request.GET.get('structure') or 0)
    except ValueError:
        structure_id = 0
    if not structure_id:
        return JsonResponse({'erreur': 'Structure manquante'}, status=400)

    champs = _champs_operation()
    today = timezone.localdate() if timezone.is_aware(timezone.now()) else timezone.now().date()

    base = Operation.objects.filter(structure_id=structure_id)
    if 'is_deleted' in champs:
        base = base.filter(is_deleted=False)
    institution = basis(request).get('actual_institution')
    if institution is not None and 'm_institution' in champs:
        base = base.filter(m_institution=institution)

    from django.db.models import DecimalField as _Dec          # ← corrigé : champs décimaux + Value(0) entier = FieldError
    _pct = _Dec(max_digits=6, decimal_places=2)
    declare = Coalesce(F('niveau_execution'), Value(0), output_field=_pct) if 'niveau_execution' in champs else Value(Decimal('0'), output_field=_pct)
    valide = Coalesce(F('niveau_execution_valide'), Value(0), output_field=_pct) if 'niveau_execution_valide' in champs else Value(Decimal('0'), output_field=_pct)
    base = base.annotate(
        _declare=declare,
        _valide=valide,
    ).annotate(
        _statut=Case(
            When(_declare__gt=F('_valide'), then=Value('attente')),
            When(_valide__gt=0, then=Value('valide')),
            default=Value('nonvalide'), output_field=CharField()),
        _retard=Case(
            When(Q(date_echeance__lt=today) & Q(_valide__lt=100), then=Value(1)),
            default=Value(0), output_field=IntegerField()),
    )

    # ---------- Statistiques de la structure (tous filtres de liste ignorés) ----------
    agg = base.aggregate(
        total=Count('id'),
        valide=Count('id', filter=Q(_statut='valide')),
        attente=Count('id', filter=Q(_statut='attente')),
        nonvalide=Count('id', filter=Q(_statut='nonvalide')),
        retard=Count('id', filter=Q(_retard=1)),
        sans_responsable=Count('id', filter=Q(personnel__isnull=True)),
        moy_declare=Avg('_declare'),
        moy_valide=Avg('_valide'),
    )
    for k in ('moy_declare', 'moy_valide'):
        agg[k] = round(float(agg[k] or 0), 1)

    # Échéances par mois : 2 mois passés → 6 mois à venir, avec la part en retard
    debut = (today.replace(day=1) - timedelta(days=45)).replace(day=1)
    fin = (today.replace(day=1) + timedelta(days=200)).replace(day=1)
    par_mois = (base.filter(date_echeance__gte=debut, date_echeance__lt=fin)
                .annotate(mois=TruncMonth('date_echeance')).values('mois')
                .annotate(n=Count('id'), retard=Count('id', filter=Q(_retard=1)), validees=Count('id', filter=Q(_statut='valide')))
                .order_by('mois'))
    echeances = [{'mois': (r['mois'].date() if hasattr(r['mois'], 'date') else r['mois']).isoformat()[:7],
                  'n': r['n'], 'retard': r['retard'], 'validees': r['validees']} for r in par_mois]

    # Charge par responsable : les 8 plus chargés
    resp = (base.values('personnel_id').annotate(n=Count('id'), retard=Count('id', filter=Q(_retard=1)),
                                                 attente=Count('id', filter=Q(_statut='attente')))
            .order_by('-n')[:8])
    ids = [r['personnel_id'] for r in resp if r['personnel_id']]
    noms = {p.id: _nom_personne(p) for p in Operation._meta.get_field('personnel').related_model.objects.filter(id__in=ids)}
    responsables = [{'id': r['personnel_id'], 'nom': noms.get(r['personnel_id']) or 'Non attribué',
                     'n': r['n'], 'retard': r['retard'], 'attente': r['attente']} for r in resp]

    # Liste complète des responsables de la structure (pour le filtre)
    tous = dict(base.values_list('personnel_id').annotate(n=Count('id')).values_list('personnel_id', 'n'))
    Personne = Operation._meta.get_field('personnel').related_model
    liste_resp = sorted(({'id': p.id, 'nom': _nom_personne(p), 'n': tous.get(p.id, 0)}
                         for p in Personne.objects.filter(id__in=[i for i in tous if i])), key=lambda r: (r['nom'] or '').lower())

    # ---------- Liste filtrée, triée, paginée ----------
    qs = base.select_related('personnel', *(['tache'] if 'tache' in champs else []))
    q = (request.GET.get('q') or '').strip()
    if q:
        cond = Q(nom__icontains=q) | Q(personnel__nom__icontains=q)
        if 'code' in champs:
            cond |= Q(code__icontains=q)
        if 'tache' in champs:
            champs_tache = {f.name for f in Operation._meta.get_field('tache').related_model._meta.get_fields()}
            cond |= Q(**{'tache__%s__icontains' % ('m_nom' if 'm_nom' in champs_tache else 'nom'): q})
        qs = qs.filter(cond)
    statut = request.GET.get('statut') or ''
    if statut in ('valide', 'attente', 'nonvalide'):
        qs = qs.filter(_statut=statut)
    elif statut == 'retard':
        qs = qs.filter(_retard=1)
    responsable = request.GET.get('responsable') or ''
    if responsable == 'aucun':
        qs = qs.filter(personnel__isnull=True)
    elif responsable.isdigit():
        qs = qs.filter(personnel_id=int(responsable))

    qs = qs.order_by(*TRIS.get(request.GET.get('tri') or 'echeance', TRIS['echeance']))
    try:
        taille = int(request.GET.get('taille') or 50)
    except ValueError:
        taille = 50
    taille = taille if taille in TAILLES else 50
    pages = Paginator(qs, taille)
    page = pages.get_page(request.GET.get('page') or 1)

    def ligne(op):
        ech = op.date_echeance.date() if hasattr(op.date_echeance, 'date') else op.date_echeance
        deb = op.date_debut.date() if hasattr(op.date_debut, 'date') else op.date_debut
        tache = getattr(op, 'tache', None)
        return {
            'id': op.id,
            'nom': op.nom or 'Sans nom',
            'code': getattr(op, 'code', None) or '',
            'tache': (getattr(tache, 'm_nom', None) or str(tache)) if tache else '',
            'responsable': _nom_personne(op.personnel),
            'debut': deb.isoformat() if deb else None,
            'echeance': ech.isoformat() if ech else None,
            'jours': (ech - today).days if ech else None,
            'declare': round(float(op._declare or 0), 1),
            'valide': round(float(op._valide or 0), 1),
            'statut': op._statut,
            'retard': bool(op._retard),
        }

    return JsonResponse({
        'stats': agg,
        'echeances': echeances,
        'responsables': responsables,
        'liste_responsables': liste_resp,
        'liste': [ligne(op) for op in page.object_list],
        'page': page.number,
        'pages': pages.num_pages,
        'resultats': pages.count,
        'taille': taille,
        'aujourdhui': today.isoformat(),
    })


def _code(texte):
    return slugify(texte or '').replace('-', '_')[:40]


def _code_libre(institution, base):
    """Code unique dans la bibliothèque (menages, menages_2, menages_3…)."""
    base = base or 'champ'
    code, n = base, 2
    while ChampDynamique.objects.filter(institution=institution, code=code).exists():
        code = f'{base[:36]}_{n}'
        n += 1
    return code


def bibliotheque_champs(request):
    context = basis(request)
    context['champs'] = (ChampDynamique.objects
                         .filter(institution=context.get('actual_institution'))
                         .annotate(nb_utilisations=Count('valeurs', distinct=True),          # réponses déjà collectées
                                   nb_indicateurs=Count('valeurs__indicateur', distinct=True))  # indicateurs qui posent la question
                         .order_by('-actif', 'libelle'))
    return render(request, 'bibliotheque_champs.html', context)


@require_POST
def enregistrer_champ(request):
    context = basis(request)
    institution = context.get('actual_institution')

    libelle = request.POST.get('libelle', '').strip()[:120]
    type_ = request.POST.get('type', '')
    if not libelle or type_ not in TYPES_VALIDES:
        dj_messages.error(request, 'Écrivez la question et choisissez la forme de la réponse.')
        return redirect('bibliotheque-champs')

    try:
        choix = [str(c).strip()[:80] for c in json.loads(request.POST.get('choix') or '[]') if str(c).strip()]
    except ValueError:
        choix = []
    if type_ == 'list' and len(choix) < 2:
        dj_messages.error(request, 'Une question à choix demande au moins deux choix.')
        return redirect('bibliotheque-champs')
    if type_ != 'list':
        choix = []
    unite = request.POST.get('unite', '').strip()[:20] if type_ == 'number' else ''
    champ_id = request.POST.get('id')

    doublon = ChampDynamique.objects.filter(institution=institution, libelle__iexact=libelle)
    if champ_id:
        doublon = doublon.exclude(id=champ_id)
    if doublon.exists():
        dj_messages.error(request, f'La question « {libelle} » existe déjà : utilisez-la.')
        return redirect('bibliotheque-champs')

    if champ_id:
        champ = get_object_or_404(ChampDynamique, id=int(champ_id), institution=institution)
        if champ.type != type_ and champ.valeurs.exists():
            dj_messages.error(request, f'« {champ.libelle} » a déjà des réponses : la forme de la réponse ne peut plus changer.')
            return redirect('bibliotheque-champs')
        champ.libelle, champ.type, champ.unite, champ.choix = libelle, type_, unite, choix
        champ.save(update_fields=['libelle', 'type', 'unite', 'choix'])      # le code ne change jamais
        dj_messages.success(request, f'Question « {libelle} » modifiée.')
    else:
        ChampDynamique.objects.create(
            institution=institution, libelle=libelle, type=type_, unite=unite, choix=choix,
            code=_code_libre(institution, _code(request.POST.get('code') or libelle)),
        )
        dj_messages.success(request, f'Question « {libelle} » ajoutée.')

    return redirect('bibliotheque-champs')


@require_POST
def archiver_champ(request, id):
    context = basis(request)
    champ = get_object_or_404(ChampDynamique, id=id, institution=context.get('actual_institution'))
    champ.actif = False
    champ.save(update_fields=['actif'])
    dj_messages.success(request, f'« {champ.libelle} » archivée : elle ne sera plus proposée, ses réponses sont conservées.')
    return redirect('bibliotheque-champs')


journal = logging.getLogger('operaplus')


def _texte(request, nom):
    """Valeur texte du formulaire, nettoyée ; None si vide."""
    valeur = (request.POST.get(nom) or '').strip()
    return valeur or None


def _nombre(request, nom):
    """Nombre du formulaire (accepte « 1 500 » et « 12,5 ») ; None si vide ou invalide."""
    brut = (request.POST.get(nom) or '').strip().replace(' ', '').replace(' ', '').replace(',', '.')
    if not brut:
        return None
    try:
        return float(brut)
    except ValueError:
        return None


def save_indicateur(request):
    if request.method != "POST":
        return redirect('/evaluer/0/')

    # 1. Collecte des données
    context = basis(request)
    actual_institution = context.get('actual_institution')
    name = request.POST.get("nature_indicateur", '').strip().upper()
    nicename = request.POST.get('nicename', '').strip()
    type_entity = request.POST.get("entity_id", '')

    # Éléments de la formule
    input_numerateur = request.POST.get("numerateur", '').strip()
    input_denominateur = request.POST.get("denominateur", '').strip()
    default_calcul = request.POST.get("default_calcul", '1')

    # Fiche MEAL (sans virgule finale : sinon Python crée un tuple)
    niveau_pyramide = _texte(request, "niveau_pyramide")
    source_donnees = _texte(request, "source")
    frequence_collecte = _texte(request, "frequence")
    mecanisme_verification = _texte(request, "mecanisme_verification")
    cible_contractuelle = _nombre(request, "cible")

    try:
        coefficient = int(request.POST.get("coefficient", 0))
    except (ValueError, TypeError):
        coefficient = 0

    try:
        # 2. Validation
        if not name:
            raise ValueError("Le nom technique de l'indicateur est obligatoire.")
        if not type_entity.isdigit():
            raise ValueError("Identifiant d'entité invalide.")
        entity = Entity.objects.get(id=int(type_entity))

        # 3. Formule (stockée dans le numérateur, comme avant)
        if default_calcul == "1" and input_numerateur and input_denominateur:
            formule_finale = f"${input_numerateur}$ * {coefficient} / ${input_denominateur}$"
        else:
            formule_finale = input_numerateur

        with db_transaction.atomic():
            # 4. Création de l'indicateur
            indi = Indicateur.objects.create(
                m_name=name,
                nicename=nicename,
                m_enti=entity,
                m_numerateur=formule_finale,
                m_denominateur=input_denominateur,
                type_aggregation=request.POST.get('aggregation_type', ''),
                m_institution=actual_institution,
                niveau_pyramide=niveau_pyramide,
                source_donnees=source_donnees,
                frequence_collecte=frequence_collecte,
                mecanisme_verification=mecanisme_verification,
                cible_contractuelle=cible_contractuelle,
            )

            # 5. Champs dynamiques (informations complémentaires) de l'indicateur
            erreurs_champs = enregistrer_champs_dynamiques(request, indi, actual_institution)

        dj_messages.success(request, f'Indicateur « {nicename or name} » créé.')
        for erreur in erreurs_champs:
            dj_messages.warning(request, erreur)

    except Entity.DoesNotExist:
        dj_messages.error(request, "Entité introuvable.")
    except OperationalError:
        dj_messages.error(request, "Erreur de base de données. Réessayez.")
    except ValueError as e:
        dj_messages.error(request, str(e))
    except Exception:
        journal.exception("Erreur lors de la création d'un indicateur")
        dj_messages.error(request, "L'indicateur n'a pas pu être créé. Réessayez ou contactez l'administrateur.")

    return redirect('/evaluer/0/')


def _date_iso(texte):
    """'2026-03-01' → date ; ValueError si invalide. Import local : aucun conflit avec vos imports de datetime."""
    from datetime import date as _date
    return _date.fromisoformat(texte)


def _nombre_saisi(texte):
    """'1 500', '1 500' (espace insécable, Excel/Windows), '12,5' → Decimal ; InvalidOperation si ce n'est pas un nombre."""
    propre = texte.replace(' ', '').replace(' ', '').replace(' ', '').replace(',', '.')
    return Decimal(propre)


def _lire_une_valeur(champ, request):
    """Renvoie (valeurs_a_enregistrer, message_d_erreur)."""
    nom = f'cd_{champ.id}'
    if champ.type == 'file':
        f = request.FILES.get(nom)
        if not f:
            return {}, ''                                    # rien envoyé : on garde le fichier existant
        if f.size > TAILLE_MAX_FICHIER:
            return None, f'« {champ.libelle} » : fichier trop lourd (5 Mo au maximum).'
        if getattr(f, 'content_type', '') not in TYPES_FICHIER:
            return None, f'« {champ.libelle} » : format accepté, photo (JPG, PNG, WEBP) ou PDF.'
        return {'fichier': f}, ''

    brut = (request.POST.get(nom) or '').strip()
    vide = {'nombre': None, 'texte': '', 'date': None}
    if not brut:
        return vide, ''
    if champ.type == 'number':
        try:
            return {**vide, 'nombre': _nombre_saisi(brut)}, ''
        except InvalidOperation:
            return None, f'« {champ.libelle} » : écrivez un nombre (ex. 24 ou 12,5).'
    if champ.type == 'date':
        try:
            return {**vide, 'date': _date_iso(brut)}, ''
        except ValueError:
            return None, f'« {champ.libelle} » : date invalide.'
    if champ.type == 'list' and brut not in (champ.choix or []):
        return None, f'« {champ.libelle} » : choisissez une valeur de la liste.'
    if champ.type == 'boolean' and brut not in ('oui', 'non'):
        return None, f'« {champ.libelle} » : répondez par oui ou non.'
    return {**vide, 'texte': brut[:2000]}, ''


def enregistrer_champs_dynamiques(request, indicateur, institution):
    """
    Enregistre les champs dynamiques de l'indicateur à partir du formulaire.
    - seuls les champs ACTIFS de l'institution sont acceptés ;
    - un champ retiré de la fiche perd sa valeur ;
    - une valeur invalide n'est pas enregistrée : son message est renvoyé.
    Renvoie la liste des messages d'erreur (vide si tout va bien).
    """
    try:
        ids = json.loads(request.POST.get('champs_json') or '[]')
    except ValueError:
        return ['Champs dynamiques illisibles : rien n’a été modifié.']
    ids = [int(i) for i in ids if str(i).isdigit()][:MAX_CHAMPS] if isinstance(ids, list) else []
    ids = list(dict.fromkeys(ids))                           # sans doublon, ordre conservé
    champs = {c.id: c for c in ChampDynamique.objects.filter(institution=institution, actif=True, id__in=ids)}

    erreurs, gardes = [], []
    for ordre, champ_id in enumerate(i for i in ids if i in champs):
        champ = champs[champ_id]
        valeurs, erreur = _lire_une_valeur(champ, request)
        gardes.append(champ_id)
        if erreur:
            erreurs.append(erreur)
            ChampDynamiqueValue.objects.get_or_create(champ=champ, indicateur=indicateur, defaults={'ordre': ordre})
            continue
        ChampDynamiqueValue.objects.update_or_create(champ=champ, indicateur=indicateur, defaults={**valeurs, 'ordre': ordre})
    indicateur.valeurs_champs.exclude(champ_id__in=gardes).delete()
    return erreurs


MAX_SERIE = 100                       # indicateurs créés d'un coup, au plus


FREQUENCES = ('Journalière', 'Hebdomadaire', 'Mensuelle', 'Trimestrielle', 'Semestrielle', 'Annuelle')


def _choix(request, nom, permis, defaut=None):
    """Valeur d'une liste fermée : refusée si elle n'est pas prévue."""
    valeur = (request.POST.get(nom) or '').strip()
    return valeur if valeur in permis else defaut


def _entite_autorisee(institution, brut):
    """id d'un élément du cadre logique de l'institution, ou None (« plus tard » / inconnu)."""
    brut = (brut or '').strip()
    if not brut.isdigit():
        return None
    autorisees = {e['id'] for g in entites_pour_rattachement(institution) for e in g['entites']}
    return int(brut) if int(brut) in autorisees else None


@login_required(login_url='/log_account')
def atelier_indicateurs(request):
    context = basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return redirect('/no_institution/')

    indicateurs = (Indicateur.objects.filter(m_institution=institution)
                   .select_related('m_enti').order_by('m_enti_id', '-id'))
    nouveaux = [int(i) for i in (request.GET.get('nouveaux') or '').split(',') if i.isdigit()]

    context['indicateurs'] = indicateurs
    context['nb_non_rattaches'] = sum(1 for i in indicateurs if i.m_enti_id is None)
    context['entites_groupes'] = entites_pour_rattachement(institution)
    context['nouveaux'] = nouveaux
    context['niveaux'], context['frequences'], context['agregations'] = NIVEAUX, FREQUENCES, AGREGATIONS
    return render(request, 'atelier_indicateurs.html', context)


@login_required(login_url='/log_account')
@require_POST
def creer_indicateurs_rapide(request):
    institution = basis(request).get('actual_institution')
    mode = request.POST.get('mode')                       # 'un' ou 'serie'

    # Noms à créer
    if mode == 'serie':
        lignes = (request.POST.get('noms') or '').splitlines()
        noms = []
        for ligne in lignes:
            nom = ligne.strip().strip('-•*').strip().upper()[:255]
            if nom and nom not in noms:
                noms.append(nom)
        if len(noms) > MAX_SERIE:
            dj_messages.error(request, f'{len(noms)} lignes : {MAX_SERIE} indicateurs au plus d’un coup.')
            return redirect('atelier-indicateurs')
    else:
        nom = (request.POST.get('nature_indicateur') or '').strip().upper()[:255]
        noms = [nom] if nom else []

    if not noms:
        dj_messages.error(request, "Écrivez le nom d'au moins un indicateur.")
        return redirect('atelier-indicateurs')

    # Pas de doublon dans l'institution
    existants = set(Indicateur.objects.filter(m_institution=institution, m_name__in=noms).values_list('m_name', flat=True))
    a_creer = [n for n in noms if n not in existants]

    commun = dict(
        m_institution=institution,
        m_enti_id=_entite_autorisee(institution, request.POST.get('entity_id')),
        niveau_pyramide=_choix(request, 'niveau_pyramide', NIVEAUX),
        frequence_collecte=_choix(request, 'frequence', FREQUENCES),
        type_aggregation=_choix(request, 'aggregation_type', AGREGATIONS, 'Somme'),
        m_numerateur='', m_denominateur='',
    )
    if mode != 'serie':                                    # champs propres au formulaire « un indicateur »
        commun['nicename'] = (request.POST.get('nicename') or '').strip()[:255]
        commun['cible_contractuelle'] = _nombre(request, 'cible')

    try:
        with db_transaction.atomic():
            crees = [Indicateur.objects.create(m_name=n, **commun) for n in a_creer]
    except Exception:
        journal.exception('Création rapide d’indicateurs')
        dj_messages.error(request, "Les indicateurs n'ont pas pu être créés. Réessayez.")
        return redirect('atelier-indicateurs')

    if crees:
        dj_messages.success(request, f'{len(crees)} indicateur{"s" if len(crees) > 1 else ""} créé{"s" if len(crees) > 1 else ""}.')
    if existants:
        dj_messages.warning(request, 'Déjà dans votre liste, non recréé(s) : ' + ', '.join(sorted(existants)[:5]) + (' …' if len(existants) > 5 else ''))
    ids = ','.join(str(i.id) for i in crees)
    return redirect(f'/indicateurs/atelier/?nouveaux={ids}' if ids else '/indicateurs/atelier/')


@login_required(login_url='/log_account')
@require_POST
def attribuer_indicateurs(request):
    institution = basis(request).get('actual_institution')
    ids = [int(i) for i in request.POST.getlist('indicateurs') if i.isdigit()]
    cible = (request.POST.get('entity_id') or '').strip()

    if not ids:
        dj_messages.error(request, 'Cochez au moins un indicateur.')
        return redirect('atelier-indicateurs')

    # Seuls les indicateurs de l'institution active sont touchés
    choisis = Indicateur.objects.filter(m_institution=institution, id__in=ids)

    if cible == 'aucun':
        n = choisis.update(m_enti=None)
        dj_messages.success(request, f'{n} indicateur{"s" if n > 1 else ""} détaché{"s" if n > 1 else ""} du cadre logique.')
        return redirect('atelier-indicateurs')

    entite_id = _entite_autorisee(institution, cible)
    if entite_id is None:
        dj_messages.error(request, 'Choisissez l’élément du cadre logique auquel rattacher la sélection.')
        return redirect('atelier-indicateurs')

    n = choisis.update(m_enti_id=entite_id)
    dj_messages.success(request, f'{n} indicateur{"s" if n > 1 else ""} rattaché{"s" if n > 1 else ""}.')
    return redirect('atelier-indicateurs')


@never_cache                       # toujours la dernière version : sinon une mise à jour du service worker peut tarder des jours
def service_worker(request):
    reponse = render(request, 'sw.js', content_type='application/javascript')
    reponse['Service-Worker-Allowed'] = '/'
    return reponse


@cache_control(public=True, max_age=86400)
def hors_ligne(request):
    # Page publique et identique pour tous (pas de @login_required) : elle est gardée en mémoire par le navigateur
    return render(request, 'hors_ligne.html')


URL_PAGE = '/sans-institution/'


URL_DECONNEXION = '/log/1/'          # ← à adapter : l'adresse de déconnexion de votre site


# Adresses toujours accessibles (sinon l'utilisateur serait bloqué en boucle)
CHEMINS_LIBRES = (
    URL_PAGE, URL_DECONNEXION, '/login', '/log/1/', '/accounts/', '/admin/',
    '/static/', '/media/', '/sw.js', '/serviceworker.js', '/manifest', '/hors-ligne/', '/offline', '/favicon',   # ← ajout : votre /serviceworker.js
)


def _institution_active(user):
    """(personnel, institution) — None si absent. Ne lève jamais d'erreur."""
    personnel = getattr(user, 'personnel', None)
    return personnel, (getattr(personnel, 'actual_institution', None) if personnel is not None else None)


class SansInstitutionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and not request.path.startswith(CHEMINS_LIBRES):
            personnel, institution = _institution_active(user)
            if personnel is not None and institution is None:
                # appels JavaScript (compteurs, graphiques) : réponse JSON claire au lieu d'une page HTML
                if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('accept', ''):
                    return JsonResponse({'erreur': 'sans_institution', 'redirection': URL_PAGE}, status=403)
                return redirect(URL_PAGE)
        return self.get_response(request)


def save_structure_indicateur(request, id):
    template = 'structure-indicateur.html'
    context = basis(request)
    actual_institution = context.get('actual_institution')
    # ← corrigé (v88) : un indicateur d'une autre institution n'est pas accessible, mais on explique pourquoi
    indicateur = Indicateur.objects.filter(Q(m_institution=actual_institution) | Q(m_institution__isnull=True), id=int(id)).first()
    if indicateur is None:
        autre = Indicateur.objects.select_related('m_institution').filter(id=int(id)).first()
        if autre is None:
            raise Http404("Cet indicateur n'existe pas (ou a été supprimé).")
        nom_inst = autre.m_institution.nom if autre.m_institution else "une autre institution"
        dj_messages.warning(request, f"« {autre.nicename or autre.m_name} » appartient à {nom_inst}. "
                                  f"Pour définir ses structures et ses cibles, basculez sur {nom_inst}.")
        return redirect(request.META.get('HTTP_REFERER') or '/')
    context['indicateur'] = indicateur
    structure = Structure.objects.filter(institution=actual_institution).order_by('nom')

    # structures déjà rattachées à l'indicateur (dans cette institution)
    deja = set(IndicateurStructure.objects
               .filter(indicateur=indicateur, structure__institution=actual_institution)
               .values_list('structure_id', flat=True))

    if request.method == 'POST':                                       # ← ajout : enregistrement
        ids_valides = set(structure.values_list('id', flat=True))
        # on ne garde que des structures de l'institution active (sécurité)
        choisies = {int(x) for x in request.POST.getlist('structures') if x.isdigit()} & ids_valides

        with db_transaction.atomic():                                 # tout ou rien
            # 1. retirer les structures décochées (et les lignes orphelines sans structure)
            retirees = IndicateurStructure.objects.filter(indicateur=indicateur, structure_id__in=ids_valides - choisies).delete()[0]
            IndicateurStructure.objects.filter(indicateur=indicateur, structure__isnull=True).delete()
            # 2. ajouter les nouvelles, en une seule requête
            nouvelles = choisies - deja
            IndicateurStructure.objects.bulk_create(
                [IndicateurStructure(indicateur=indicateur, structure_id=s) for s in nouvelles])

        if nouvelles or retirees:
            dj_messages.success(request, f"{len(choisies)} structure{'s' if len(choisies) > 1 else ''} applicable{'s' if len(choisies) > 1 else ''} "
                                      f"à cet indicateur ({len(nouvelles)} ajoutée{'s' if len(nouvelles) > 1 else ''}, "
                                      f"{retirees} retirée{'s' if retirees > 1 else ''}).")
        else:
            dj_messages.info(request, "Aucun changement : la sélection était déjà enregistrée.")
        return redirect(f'/dynamic-cible/{indicateur.id}/')   # évite le double envoi si on actualise la page

    context['structure'] = structure                                  # ← corrigé : la liste n'était pas envoyée au template
    context['structures_choisies'] = deja
    context['nb_choisies'] = len(deja)
    return render(request, template, context)


# Modèles copiés, dans cet ordre (les suivants peuvent pointer vers les précédents).
# ← ajout : Structure_Hierachy (niveaux de structures) avant Structure, pour que Structure.hierachy pointe vers la copie.
# Personnel : la personne n'est pas dupliquée (elle est liée à un compte utilisateur, OneToOne bd_user) ;
#             ses AFFECTATIONS (Personnel_Structure) sont recopiées vers les structures copiées — voir _copier_affectations.
def _modeles_a_copier():
    return [Structure_Hierachy, Structure, DataElement, Indicateur, DataSet]


_JETON_ELEMENT = _re.compile(r'\$(\d+)\$')


CHAMPS_FORMULE = ('m_numerateur', 'm_denominateur')


def _corriger_formules(enfant, correspondances):
    """Réécrit les formules de TOUS les indicateurs de l'enfant (nouvelles copies et indicateurs d'un
    ancien transfert). Renvoie (nb_indicateurs_corriges, ids_introuvables)."""
    copies = {ancien: nouveau.pk for ancien, nouveau in correspondances.get(DataElement, {}).items()}
    champs = [c for c in CHAMPS_FORMULE if _champ(Indicateur, (c,))]
    if not copies or not champs:
        return 0, set()
    ids_enfant = set(DataElement.objects.filter(**{_champ_institution(DataElement): enfant}).values_list('pk', flat=True)) \
        if _champ_institution(DataElement) else set()
    corriges, introuvables = 0, set()

    def remplacer(m):
        ancien = int(m.group(1))
        if ancien in copies:
            return '$%d$' % copies[ancien]
        if ids_enfant and ancien not in ids_enfant:
            introuvables.add(ancien)                                   # à classer ensuite (commun / mère / autre / supprimé)
        return m.group(0)

    # ← ajout : indicateur de l'enfant → indicateur de la mère dont il est la copie
    mere_de = {copie.pk: ancien for ancien, copie in correspondances.get(Indicateur, {}).items()}
    formules_mere = {i.pk: i for i in Indicateur.objects.filter(pk__in=list(mere_de.values()))} if mere_de else {}

    def squelette(t):                                                  # formule sans ses identifiants
        t = (t or '').strip()
        return '?' if t.isdigit() else _JETON_ELEMENT.sub('$?$', t)

    for indi in Indicateur.objects.filter(**{_champ_institution(Indicateur): enfant}):
        modifies = []
        mere = formules_mere.get(mere_de.get(indi.pk))
        for c in champs:
            avant = getattr(indi, c) or ''
            source = avant
            # ← corrigé : si la formule de l'enfant est la formule héritée (mêmes opérations, seuls les identifiants changent),
            #   on la reconstruit depuis celle de la mère : cela répare aussi les formules d'un ancien transfert
            #   qui pointaient vers un mauvais élément (éléments homonymes fusionnés).
            #   Une formule que l'enfant a réellement modifiée (autres opérations) n'est pas écrasée.
            if mere is not None and squelette(getattr(mere, c)) == squelette(avant):
                source = getattr(mere, c) or ''
            apres = _JETON_ELEMENT.sub(remplacer, source)
            # m_denominateur peut contenir l'identifiant nu (« 13 », sans $) : voir save_indicateur
            if c == 'm_denominateur' and source.strip().isdigit() and int(source.strip()) in copies:
                apres = str(copies[int(source.strip())])
            if apres != avant:
                setattr(indi, c, apres)
                modifies.append(c)
        if modifies:
            indi.save(update_fields=modifies)
            corriges += 1

    # ← ajout : un élément COMMUN (sans institution) est utilisable par toutes les institutions : ce n'est pas une erreur.
    if introuvables and _champ_institution(DataElement):
        champ = _champ_institution(DataElement)
        communs = set(DataElement.objects.filter(pk__in=introuvables, **{champ + '__isnull': True}).values_list('pk', flat=True))
        introuvables -= communs
    return corriges, introuvables


def _expliquer_introuvables(ids, parent):
    """← ajout : classe les éléments introuvables pour dire QUOI faire. Renvoie une liste de phrases."""
    if not ids:
        return []
    champ = _champ_institution(DataElement)
    existants = {pk: inst for pk, inst in DataElement.objects.filter(pk__in=ids).values_list('pk', champ)} if champ else {}
    de_la_mere = sorted(i for i, inst in existants.items() if inst == parent.pk)
    autres = sorted(i for i, inst in existants.items() if inst != parent.pk)
    supprimes = sorted(set(ids) - set(existants))
    apercu = lambda l: ', '.join(str(i) for i in l[:8]) + ('…' if len(l) > 8 else '')
    phrases = []
    if de_la_mere:
        phrases.append(f"{len(de_la_mere)} appartiennent à {parent.nom} mais n'ont pas pu être copiés ({apercu(de_la_mere)}) : voir le détail ci-dessous")
    if autres:
        phrases.append(f"{len(autres)} appartiennent à une autre institution ({apercu(autres)}) : ces formules utilisaient déjà des données qui ne sont pas les leurs")
    if supprimes:
        phrases.append(f"{len(supprimes)} n'existent plus dans la base ({apercu(supprimes)}) : éléments supprimés, formules à corriger")
    return phrases


def _copier_affectations(parent, enfant, correspondances):
    """← ajout : chaque personnel affecté à une structure du parent est affecté à la COPIE de cette structure chez l'enfant."""
    copies = correspondances.get(Structure, {})
    crees = 0
    deja_vus = set()                                                   # ← ajout : (personnel, structure) déjà traités dans ce transfert
    for ps in (Personnel_Structure.objects
               .filter(m_structure__institution=parent, m_personnel__isnull=False)
               .select_related('m_personnel')):
        nouvelle = copies.get(ps.m_structure_id)
        if nouvelle is None:
            continue
        cle = (ps.m_personnel_id, nouvelle.pk)
        if cle in deja_vus:
            continue
        deja_vus.add(cle)
        # ← corrigé : get_or_create plantait (« returned 2 ») quand l'affectation existait déjà en double.
        #   On vérifie simplement l'existence : 0, 1 ou plusieurs lignes, aucune erreur, aucun nouveau doublon.
        if Personnel_Structure.objects.filter(m_personnel_id=ps.m_personnel_id, m_structure=nouvelle).exists():
            continue
        Personnel_Structure.objects.create(m_personnel=ps.m_personnel, m_structure=nouvelle, m_responsable=ps.m_responsable)
        crees += 1
    return crees


CHAMPS_INSTITUTION = ('institution', 'm_institution', 'actual_institution')   # le premier qui existe sur le modèle


CHAMPS_NOM = ('nom', 'm_name', 'name', 'm_nom', 'libelle', 'intitule')        # sert à éviter les doublons


def _droit_heritage(request, context):
    """← ajout : seul le propriétaire de l'institution (permissions 100) ou un super-administrateur peut transférer."""
    return request.user.is_superuser or context.get('permissions') == 100


def _champ(model, candidats):
    noms = {f.name for f in model._meta.get_fields()}
    return next((c for c in candidats if c in noms), None)


def _compter_elements(model_class, institution, institution_field=None):
    if model_class is None or institution is None:
        return 0
    champ = institution_field if institution_field and _champ(model_class, (institution_field,)) else _champ_institution(model_class)   # ← corrigé
    if not champ:
        return 0
    return model_class.objects.filter(**{champ: institution}).count()


def _institution_de(obj):
    """← ajout : id de l'institution d'un objet (None si l'objet est commun à toutes les institutions)."""
    champ = _champ_institution(type(obj))
    return getattr(obj, champ + '_id', None) if champ else None


def _valeur_unique(model, champ, valeur, enfant):
    """← ajout : une valeur unique (code, uid…) ne peut pas être recopiée telle quelle : on la suffixe pour l'enfant."""
    f = model._meta.get_field(champ)
    base, suffixe, n = str(valeur), '-%s' % enfant.pk, 1
    taille = getattr(f, 'max_length', None) or 255
    while True:
        v = (base[:taille - len(suffixe)] + suffixe) if len(base) + len(suffixe) > taille else base + suffixe
        if not model.objects.filter(**{champ: v}).exists():
            return v
        n += 1
        suffixe = '-%s-%s' % (enfant.pk, n)


def _copier_dependance(cible, id_cible, parent, enfant, correspondances, profondeur=0):
    """← ajout : un objet lié (groupe, catégorie, entité…) n'est pas dans la liste des modèles copiés.
       - objet commun (sans institution) ou d'une autre institution : on garde le lien tel quel ;
       - objet de la MÈRE : on le retrouve chez l'enfant (même nom) ou on le copie, puis on pointe vers lui.
       Renvoie l'id à utiliser, ou None si la copie est impossible."""
    corr = correspondances.setdefault(cible, {})
    if id_cible in corr:
        return corr[id_cible].pk
    obj = cible.objects.filter(pk=id_cible).first()
    if obj is None:
        return None
    if _institution_de(obj) != parent.pk:
        return id_cible                                                # commun ou autre institution : inchangé
    if profondeur > 3:
        return None
    champ_inst, champ_nom = _champ_institution(cible), _champ(cible, CHAMPS_NOM)
    if champ_nom and getattr(obj, champ_nom):
        existant = cible.objects.filter(**{champ_inst: enfant, champ_nom: getattr(obj, champ_nom)}).first()
        if existant:
            corr[id_cible] = existant
            return existant.pk
    valeurs = {}
    for f in cible._meta.concrete_fields:
        if f.primary_key:
            continue
        v = getattr(obj, f.attname)
        if f.is_relation and v is not None:
            if f.related_model is Institution:
                v = enfant.pk
            elif f.related_model is cible:
                v = None if f.null else v
            else:
                v2 = _copier_dependance(f.related_model, v, parent, enfant, correspondances, profondeur + 1)
                if v2 is None and not f.null:
                    return None
                v = v2
            if f.one_to_one and v is not None:
                return None
        elif f.unique and v is not None:
            v = _valeur_unique(cible, f.attname, v, enfant) if f.get_internal_type() in ('CharField', 'SlugField', 'TextField') else (None if f.null else '__stop__')
            if v == '__stop__':
                return None
        valeurs[f.attname] = v
    copie = cible(**valeurs)
    copie.save()
    corr[id_cible] = copie
    return copie.pk


def _noter_ignore(correspondances, model, raison):
    """← ajout : garde la trace des objets non copiés (pour l'expliquer à l'utilisateur)."""
    ign = correspondances.setdefault('_ignores', {})
    cle = (model._meta.verbose_name, raison)
    ign[cle] = ign.get(cle, 0) + 1


def _migrer_model_vers_enfant(model, parent, enfant, correspondances):
    """
    ← ajout : copie les objets de `model` de l'institution `parent` vers `enfant`.
      - les liens vers des objets déjà copiés (structure, indicateur, jeu de données…) pointent vers les COPIES ;
      - un lien vers un objet propre au parent qui n'a pas d'équivalent chez l'enfant (ex. entité du cadre logique) est vidé ;
      - un objet portant déjà le même nom chez l'enfant n'est pas recopié (transfert relançable sans doublon).
    Renvoie le nombre d'objets créés.
    """
    champ_inst = _champ_institution(model)
    if not champ_inst:
        return 0
    champ_nom = _champ(model, CHAMPS_NOM)
    corr = correspondances.setdefault(model, {})
    crees, auto_liens = 0, []

    pris = {o.pk for o in corr.values()}                               # ← ajout : copies déjà attribuées dans ce transfert
    for ancien in model.objects.filter(**{champ_inst: parent}).order_by('pk'):
        # déjà présent chez l'enfant (même nom) : on réutilise
        # ← corrigé : plusieurs objets de la mère peuvent porter le même nom (ex. DataElement.m_name vaut '255' par défaut).
        #   Avant, ils étaient tous fusionnés dans UNE seule copie (et leurs formules pointaient vers elle).
        #   Maintenant, chaque objet de la mère reçoit sa propre copie : on prend le premier homonyme pas encore attribué.
        if champ_nom and getattr(ancien, champ_nom):
            existant = (model.objects.filter(**{champ_inst: enfant, champ_nom: getattr(ancien, champ_nom)})
                        .exclude(pk__in=pris).order_by('pk').first())
            if existant:
                corr[ancien.pk] = existant
                pris.add(existant.pk)
                continue

        valeurs, a_ignorer, liens_internes = {}, False, []
        for f in model._meta.concrete_fields:
            if f.primary_key:
                continue
            if f.is_relation:
                cible, id_cible = f.related_model, getattr(ancien, f.attname)
                if cible is Institution:
                    valeurs[f.attname] = enfant.pk
                elif id_cible is None:
                    valeurs[f.attname] = None
                elif cible is model:                                   # lien vers le même modèle (ex. structure parente)
                    valeurs[f.attname] = None
                    liens_internes.append((f.name, f.attname, id_cible))
                elif cible in correspondances and id_cible in correspondances[cible]:
                    valeurs[f.attname] = correspondances[cible][id_cible].pk
                elif _champ_institution(cible):                        # ← corrigé : objet lié qui a une institution
                    # commun (sans institution) ou d'une autre institution → lien gardé.
                    # objet de la mère : lien FACULTATIF (tache, période…) → vidé comme avant, sans copie en cascade ;
                    #                    lien OBLIGATOIRE → l'objet est retrouvé (même nom) ou copié chez l'enfant.
                    obj_lie = cible.objects.filter(pk=id_cible).first()
                    if obj_lie is not None and _institution_de(obj_lie) != parent.pk:
                        nouvel_id = id_cible
                    elif f.null:
                        nouvel_id = None
                    else:
                        nouvel_id = _copier_dependance(cible, id_cible, parent, enfant, correspondances)
                    if nouvel_id is not None:
                        valeurs[f.attname] = nouvel_id
                    elif f.null:
                        valeurs[f.attname] = None
                    else:
                        a_ignorer = True
                        _noter_ignore(correspondances, model, "lien obligatoire vers « %s » impossible à copier" % cible._meta.verbose_name)
                else:                                                  # objet commun (périodicité, utilisateur…) : on garde
                    valeurs[f.attname] = id_cible
                if f.one_to_one and valeurs.get(f.attname) is not None:
                    a_ignorer = True                                   # un lien 1-pour-1 ne se duplique pas
                    _noter_ignore(correspondances, model, "lien 1-pour-1 (« %s ») qui ne peut pas être dupliqué" % f.verbose_name)
            else:
                v = getattr(ancien, f.attname)
                if f.unique and v is not None:
                    # ← corrigé : avant, un code unique obligatoire faisait IGNORER l'objet (cause des éléments « introuvables »).
                    if f.get_internal_type() in ('CharField', 'SlugField', 'TextField'):
                        v = _valeur_unique(model, f.attname, v, enfant)   # ex. « CPN01 » → « CPN01-7 » chez l'enfant
                    elif f.null:
                        v = None
                    else:
                        a_ignorer = True
                        _noter_ignore(correspondances, model, "valeur unique « %s » impossible à dupliquer" % f.verbose_name)
                valeurs[f.attname] = v
        if a_ignorer:
            continue

        nouveau = model(**valeurs)
        nouveau.save()
        corr[ancien.pk] = nouveau
        pris.add(nouveau.pk)                                           # ← ajout
        crees += 1
        auto_liens.extend((nouveau,) + lien for lien in liens_internes)

        # relations plusieurs-à-plusieurs (ex. DataSet.m_indicateurs, DataSet.m_structures)
        for m2m in model._meta.many_to_many:
            if not m2m.remote_field.through._meta.auto_created:
                continue
            cible = m2m.related_model
            cibles = list(getattr(ancien, m2m.name).all())
            if cible in correspondances:
                cibles = [correspondances[cible][c.pk] for c in cibles if c.pk in correspondances[cible]]
            elif _champ_institution(cible):                            # ← corrigé : objets communs gardés, ceux de la mère retirés
                cibles = [c for c in cibles if _institution_de(c) != parent.pk]
            getattr(nouveau, m2m.name).set(cibles)

    # 2e passage : liens internes (ex. structure parente → copie de la structure parente)
    for nouveau, nom_champ, attname, id_cible in auto_liens:
        if id_cible in corr:
            setattr(nouveau, attname, corr[id_cible].pk)
            nouveau.save(update_fields=[nom_champ])
    return crees


def heritage_institution(request):
    context = basis(request)
    actual_institution = context.get('actual_institution')

    if request.method == 'POST':                                       # ← corrigé : le formulaire est envoyé ici
        return heritage_institutions(request)
    if not _droit_heritage(request, context):                          # ← ajout
        dj_messages.error(request, "Seul l'administrateur principal peut gérer l'héritage entre institutions.")
        return redirect('/')

    template = 'heritage.html'
    context['institution'] = Institution.objects.filter(is_copied=True).order_by('nom')
    # ← ajout : liens déjà existants, pour signaler « déjà liée » dans la page
    liens = {}
    for p_id, e_id in HeritageInstitution.objects.exclude(is_parent__isnull=True).exclude(is_children__isnull=True).values_list('is_parent_id', 'is_children_id'):
        liens.setdefault(str(p_id), []).append(str(e_id))
    context['liens_existants'] = liens
    return render(request, template, context)


def heritage_institutions(request):
    context = basis(request)
    actual_institution = context.get("actual_institution")
    if not _droit_heritage(request, context):                          # ← ajout
        dj_messages.error(request, "Seul l'administrateur principal peut gérer l'héritage entre institutions.")
        return redirect('/')

    if request.method == "POST":
        parent_id = request.POST.get("parent_institution")
        children_ids = [c for c in request.POST.getlist("children_institutions") if c.isdigit()]

        if not parent_id or not parent_id.isdigit():
            dj_messages.error(request, "Veuillez sélectionner une institution parente.")
            return redirect("heritage_institution")

        if not children_ids:
            dj_messages.warning(request, "Veuillez sélectionner au moins une institution enfant.")
            return redirect("heritage_institution")

        parent_inst = get_object_or_404(Institution, id=parent_id, is_copied=True)          # ← corrigé : même liste que la page
        enfants_qs = Institution.objects.filter(id__in=children_ids, is_copied=True).exclude(id=parent_id)

        total_relations = 0
        total_copies = 0
        total_formules, introuvables = 0, set()                       # ← ajout
        ignores = {}                                                   # ← ajout : (modèle, raison) → nombre
        enfants_traites_ids = []

        try:
            with db_transaction.atomic():
                for enfant in enfants_qs:
                    enfants_traites_ids.append(str(enfant.id))

                    # ← corrigé : même protection contre les doublons existants (get_or_create planterait aussi)
                    if not HeritageInstitution.objects.filter(is_parent=parent_inst, is_children=enfant).exists():
                        HeritageInstitution.objects.create(is_parent=parent_inst, is_children=enfant)
                        total_relations += 1

                    correspondances = {}                               # ← ajout : ancien id → copie, par modèle
                    for modele in _modeles_a_copier():
                        total_copies += _migrer_model_vers_enfant(modele, parent_inst, enfant, correspondances)
                    total_copies += _copier_affectations(parent_inst, enfant, correspondances)   # ← ajout : personnel affecté
                    nb, manquants = _corriger_formules(enfant, correspondances)              # ← ajout : formules → éléments de l'enfant
                    total_formules += nb
                    introuvables |= manquants
                    for cle, n in correspondances.get('_ignores', {}).items():
                        ignores[cle] = ignores.get(cle, 0) + n

            dj_messages.success(
                request,
                f"Transfert effectué : {total_relations} nouvelle(s) liaison(s) et {total_copies} élément(s) transmis depuis {parent_inst.nom}. "
                f"Les éléments déjà présents (même nom) n'ont pas été recopiés ; le personnel est affecté aux structures copiées (sans doublon de compte). "
                f"{total_formules} formule(s) d'indicateur mise(s) à jour automatiquement : elles utilisent les éléments de données de l'institution fille."   # ← ajout
            )
            if introuvables:                                           # ← corrigé : message classé (quoi, pourquoi, que faire)
                dj_messages.warning(
                    request,
                    f"Formules : {len(introuvables)} élément(s) de données cité(s) sont absents chez l'institution fille. "
                    + " ; ".join(_expliquer_introuvables(introuvables, parent_inst)) + "."
                )
            for (nom_modele, raison), nb in sorted(ignores.items()):   # ← ajout : pourquoi certains objets n'ont pas été copiés
                dj_messages.warning(request, f"{nb} {nom_modele}(s) non copié(s) : {raison}.")

            query_string = urlencode({
                "parent": parent_inst.id,
                "children": ",".join(enfants_traites_ids),
            })
            return redirect(f"{reverse('flux_transfert_institution')}?{query_string}")

        except Exception as e:
            dj_messages.error(request, f"Erreur lors du transfert des données : {e}. Rien n'a été modifié.")
            return redirect("heritage_institution")

    return redirect("heritage_institution")                            # ← corrigé : la page est servie par heritage_institution


def flux_transfert_institution(request):
    context = basis(request)
    if not _droit_heritage(request, context):                          # ← ajout
        dj_messages.error(request, "Seul l'administrateur principal peut consulter les transferts entre institutions.")
        return redirect('/')

    parent_id = request.GET.get("parent")
    children_param = request.GET.get("children", "")
    highlighted_children_ids = {
        int(cid) for cid in children_param.split(",") if cid.strip().isdigit()
    }

    relations_qs = HeritageInstitution.objects.select_related("is_parent", "is_children").exclude(
        is_parent__isnull=True
    ).exclude(is_children__isnull=True)

    if parent_id and parent_id.isdigit():
        relations_qs = relations_qs.filter(is_parent_id=int(parent_id))

    parent_selectionne = None
    if parent_id and parent_id.isdigit():
        parent_selectionne = Institution.objects.filter(id=int(parent_id)).first()

    def _compter_tout(inst):                                           # ← ajout : mêmes comptages pour la mère et la fille
        # ← corrigé : bon champ d'institution pour chaque modèle (Indicateur/DataSet : m_institution)
        return {
            "structure": _compter_elements(Structure, inst),
            "personnel": Personnel_Structure.objects.filter(m_structure__institution=inst, m_personnel__isnull=False)
                                                    .values('m_personnel').distinct().count(),   # ← corrigé : personnel affecté à ses structures
            "data_element": _compter_elements(DataElement, inst),
            "indicateur": _compter_elements(Indicateur, inst),
            "data_set": _compter_elements(DataSet, inst),
        }

    comptes_parents = {}                                               # ← ajout : une mère n'est comptée qu'une fois
    flux_liste = []
    for rel in relations_qs:
        parent = rel.is_parent
        enfant = rel.is_children

        counts = _compter_tout(enfant)
        total_enfant = sum(counts.values())

        # ← ajout : écarts mère → fille (ce que la mère possède et que la fille n'a pas encore)
        if parent.id not in comptes_parents:
            comptes_parents[parent.id] = _compter_tout(parent)
        counts_parent = comptes_parents[parent.id]
        ecarts = {cle: max(0, counts_parent[cle] - counts[cle]) for cle in counts}
        manque = sum(ecarts.values())

        flux_liste.append({
            "relation": rel,
            "parent": parent,
            "enfant": enfant,
            "counts": counts,
            "total": total_enfant,
            "is_recent": enfant.id in highlighted_children_ids,
            "counts_parent": counts_parent,                            # ← ajout
            "ecarts": ecarts,                                          # ← ajout
            "manque": manque,                                          # ← ajout : 0 = héritage complet
        })

    context.update({
        "parent_selectionne": parent_selectionne,
        "flux_liste": flux_liste,
        "nb_incompletes": sum(1 for f in flux_liste if f["manque"]),  # ← ajout
        "toutes_institutions": Institution.objects.filter(is_copied=True),
        "parent_filtre_id": int(parent_id) if (parent_id and parent_id.isdigit()) else None,
    })
    return render(request, "flux_transfert.html", context)


# (clé, titre, explication) — l'ordre ici est l'ordre proposé par défaut
RAPPORT_SECTIONS = (
    ('page_garde', 'Page de garde', 'Titre, bailleur, période, date et logo'),
    ('resume', 'Résumé', 'Les chiffres clés et votre texte de synthèse'),
    ('chaine', 'Résultats par niveau', 'Impact, Effet, Produit, Activité'),
    ('composantes', 'Résultats par composante', 'Chaque composante et ses objectifs'),
    ('indicateurs', 'Tableau de suivi des indicateurs', 'Avec les colonnes choisies plus bas'),
    ('ecarts', 'Analyse des écarts', 'Les indicateurs sous 75 %, avec votre explication pour chacun'),
    ('structures', 'Résultats par structure', 'Le taux de chaque structure'),
    ('qualite', 'Qualité des données', 'Complétude, validation, valeurs anormales'),
    ('actions', 'Actions correctives', 'Qui fait quoi, pour quand'),
    ('evolution', 'Évolution par période', 'Le taux de chaque période de l\'année'),
    ('perspectives', 'Difficultés et perspectives', 'Votre texte'),
)


# (clé, titre de colonne) — clés = celles de indicateurs_tet (sauf « commentaire », écrit dans le rapport)
RAPPORT_COLONNES = (
    ('code', 'Code'),
    ('niveau', 'Niveau'),
    ('frequence', 'Fréquence'),
    ('base', 'Référence'),
    ('cible', 'Cible annuelle'),
    ('cible_date', 'Cible à date'),
    ('realise', 'Réalisé'),
    ('taux_date', 'Taux à date'),
    ('taux', 'Taux annuel'),
    ('statut', 'Appréciation'),
    ('taux_proj', 'Projection fin d\'année'),
    ('realise_n1', 'Réalisé année précédente'),
    ('commentaire', 'Commentaire'),
)


RAPPORT_STATUTS = {'atteint': 'Atteint', 'voie': 'En bonne voie', 'surveiller': 'À surveiller', 'retard': 'En retard', 'sans': 'Sans cible'}


# modèles prêts à l'emploi (on les copie, puis chacun les adapte)
RAPPORT_PRETS = {
    'complet': {
        'nom': "Rapport d'avancement complet", 'titre_rapport': "Rapport d'avancement",
        'description': "Toutes les sections : pour le rapport trimestriel ou semestriel au bailleur.",
        'sections': [k for k, _, _ in RAPPORT_SECTIONS if k != 'evolution'],
        'colonnes': ['niveau', 'base', 'cible', 'cible_date', 'realise', 'taux_date', 'statut', 'commentaire'],
    },
    'itt': {
        'nom': 'Tableau de suivi des indicateurs', 'titre_rapport': 'Tableau de suivi des indicateurs',
        'description': "Le tableau des indicateurs seul, avec un commentaire par ligne : l'annexe classique des rapports.",
        'sections': ['page_garde', 'indicateurs'],
        'colonnes': ['code', 'niveau', 'frequence', 'base', 'cible', 'cible_date', 'realise', 'taux_date', 'taux', 'statut', 'commentaire'],
    },
    'synthese': {
        'nom': 'Note de synthèse', 'titre_rapport': 'Note de synthèse',
        'description': "Deux pages pour la direction ou le comité de pilotage : l'essentiel, les écarts, les actions.",
        'sections': ['resume', 'chaine', 'ecarts', 'actions'],
        'colonnes': ['cible_date', 'realise', 'taux_date', 'statut'],
    },
}


def _rapport_modele_de(request, id):
    """Le modèle demandé, s'il appartient à l'institution active (sinon None)."""
    context = basis(request)
    inst = context.get('actual_institution')
    if not inst:
        return context, None, None
    return context, inst, ModeleRapport.objects.filter(id=int(id), institution=inst).first()


def _rapport_nettoyer(liste, autorisees):
    """Garde seulement les clés connues, sans doublon, dans l'ordre reçu."""
    vues, propre = set(), []
    for k in liste or []:
        if k in autorisees and k not in vues:
            vues.add(k)
            propre.append(k)
    return propre


def _rapport_nombre(v, suffixe=''):
    """12345.67 → « 12 345,7 » ; 73.0 → « 73 » (affichage français, vide si inconnu)."""
    if v is None or v == '':
        return ''
    if not isinstance(v, (int, float)):
        return str(v)
    txt = f'{v:,.1f}'.replace(',', '\u202f').replace('.', ',')
    if txt.endswith(',0'):
        txt = txt[:-2]
    return txt + suffixe


def _rapport_cellules(x, colonnes, textes):
    """Les cases d'une ligne du tableau des indicateurs, déjà mises en forme : [(clé, texte, classe)]."""
    cases = []
    for k, _ in colonnes:
        if k == 'commentaire':
            cases.append((k, textes.get(f"com_{x['id']}", ''), 'com'))
        elif k == 'statut':
            cases.append((k, RAPPORT_STATUTS.get(x['statut'], ''), 's-' + x['statut']))
        elif k in ('taux_date', 'taux', 'taux_proj'):
            cases.append((k, _rapport_nombre(x.get(k), '\u00a0%'), 'num'))
        elif k in ('base', 'cible', 'cible_date', 'realise', 'realise_n1'):
            cases.append((k, _rapport_nombre(x.get(k)), 'num'))
        else:
            cases.append((k, x.get(k) or '', ''))
    return cases


def _rapport_donnees(ctx, modele, textes):
    """Prépare tout ce que le template du rapport affiche, à partir des chiffres du tableau de bord."""
    niveaux = modele.niveaux or []
    noms_col = dict(RAPPORT_COLONNES)
    colonnes = [(k, noms_col[k]) for k in modele.colonnes if k in noms_col]
    inds = [x for x in ctx.get('indicateurs_tet', []) if not niveaux or x['niveau'] in niveaux]
    avec_cible = [x for x in inds if x['taux_date'] is not None]
    statuts = {k: sum(1 for x in inds if x['statut'] == k) for k in RAPPORT_STATUTS}

    # indicateurs regroupés par composante (1er niveau de l'arbre), puis par objectif (dernier niveau)
    groupes = {}
    for x in sorted(inds, key=lambda x: (x['chemin'][0][1] if x['chemin'] else 'zzz', x['objectif'], x['nom'])):
        compo = x['chemin'][0][1] if x['chemin'] else 'Sans composante'
        g = groupes.setdefault(compo, {'nom': compo, 'objectifs': {}, 'taux': []})
        g['objectifs'].setdefault(x['objectif'], []).append(dict(x, commentaire=textes.get(f"com_{x['id']}", ''),
                                                                 statut_lib=RAPPORT_STATUTS.get(x['statut'], ''),
                                                                 cellules=_rapport_cellules(x, colonnes, textes)))
        g['taux'].append(x['taux_date'])
    composantes = [{'nom': g['nom'], 'tet': _tet_moyenne(g['taux']), 'nb': len(g['taux']),
                    'objectifs': [{'nom': o, 'indicateurs': xs, 'tet': _tet_moyenne([y['taux_date'] for y in xs])}
                                  for o, xs in g['objectifs'].items()]}
                   for g in groupes.values()]

    # écarts : indicateurs avec cible et taux à date sous 75 %, du plus faible au moins faible
    actions_par_ind = defaultdict(list)
    for a in ctx.get('actions', []):
        if a['obj'].indicateur_id and a['ouverte']:
            actions_par_ind[a['obj'].indicateur_id].append(a)
    ecarts = [dict(x, explication=textes.get(f"ecart_{x['id']}", ''), actions=actions_par_ind.get(x['id'], []),
                   statut_lib=RAPPORT_STATUTS.get(x['statut'], ''))
              for x in sorted(avec_cible, key=lambda x: x['taux_date']) if x['taux_date'] < 75]

    return {
        'r_inds': inds, 'r_composantes': composantes, 'r_ecarts': ecarts,
        'r_tet': _tet_moyenne([x['taux_date'] for x in avec_cible]),
        'r_tet_annuel': _tet_moyenne([x['taux'] for x in avec_cible]),
        'r_nb': len(inds), 'r_nb_cible': len(avec_cible), 'r_statuts': statuts,
        'r_projection': _tet_moyenne([x['taux_proj'] for x in inds if x['taux_proj'] is not None]),
        'r_par_niveau': [p for p in ctx.get('par_niveau_tet', []) if not niveaux or p['niveau'] in niveaux],
        'r_colonnes': colonnes,
        'r_sections': [k for k in modele.sections if k in {c for c, _, _ in RAPPORT_SECTIONS}],
        'r_titres': {k: t for k, t, _ in RAPPORT_SECTIONS},
        'r_resume': textes.get('resume', modele.texte_resume),
        'r_perspectives': textes.get('perspectives', modele.texte_perspectives),
    }


@login_required(login_url='/log_account')
def rapports_liste(request):
    context = basis(request)
    inst = context.get('actual_institution')
    if not inst:
        return redirect('/')
    context.update({
        'modeles': ModeleRapport.objects.filter(institution=inst),
        'prets': [dict(v, cle=k, nb_sections=len(v['sections'])) for k, v in RAPPORT_PRETS.items()],
        'titres_sections': {k: t for k, t, _ in RAPPORT_SECTIONS},
    })
    return render(request, 'rapports-liste.html', context)


@login_required(login_url='/log_account')
@require_POST
def rapport_pret(request):
    """Copie un modèle prêt à l'emploi dans l'institution, puis ouvre le rapport."""
    context = basis(request)
    inst = context.get('actual_institution')
    pret = RAPPORT_PRETS.get(request.POST.get('cle', ''))
    if not inst or not pret:
        dj_messages.error(request, "Modèle introuvable.")
        return redirect('/rapports/')
    m = ModeleRapport.objects.create(
        institution=inst, nom=pret['nom'], titre_rapport=pret['titre_rapport'],
        sections=list(pret['sections']), colonnes=list(pret['colonnes']), niveaux=[],
        cree_par=getattr(request.user, 'personnel', None))
    dj_messages.success(request, f"Modèle « {m.nom} » créé. Vous pouvez l'adapter avec « Modifier le modèle ».")
    return redirect(f'/rapports/{m.id}/')


@login_required(login_url='/log_account')
def rapport_modele(request, id=None):
    """Créer (id=None) ou modifier un modèle de rapport."""
    context = basis(request)
    inst = context.get('actual_institution')
    if not inst:
        return redirect('/')
    modele = None
    if id is not None:
        modele = ModeleRapport.objects.filter(id=int(id), institution=inst).first()
        if modele is None:
            dj_messages.error(request, "Ce modèle n'existe pas dans votre institution.")
            return redirect('/rapports/')

    if request.method == 'POST':
        nom = (request.POST.get('nom') or '').strip()
        cles_sections = [k for k, _, _ in RAPPORT_SECTIONS]
        # ordre des sections : chaque case cochée a un champ « ordre_<clé> » (1, 2, 3…)
        cochees = _rapport_nettoyer(request.POST.getlist('sections'), cles_sections)

        def rang(k):
            v = request.POST.get(f'ordre_{k}', '')
            return (int(v) if v.isdigit() else 99, cles_sections.index(k))
        sections = sorted(cochees, key=rang)
        colonnes = _rapport_nettoyer(request.POST.getlist('colonnes'), [k for k, _ in RAPPORT_COLONNES])
        niveaux = _rapport_nettoyer(request.POST.getlist('niveaux'), list(TET_NIVEAUX) + ['Non précisé'])
        if not nom or not sections:
            dj_messages.error(request, "Donnez un nom au modèle et cochez au moins une section.")
        else:
            if modele is None:
                modele = ModeleRapport(institution=inst, cree_par=getattr(request.user, 'personnel', None))
            modele.nom = nom[:150]
            modele.bailleur = (request.POST.get('bailleur') or '').strip()[:150]
            modele.titre_rapport = (request.POST.get('titre_rapport') or '').strip()[:200] or "Rapport d'avancement"
            modele.sections, modele.colonnes, modele.niveaux = sections, colonnes, niveaux
            modele.texte_resume = (request.POST.get('texte_resume') or '').strip()
            modele.texte_perspectives = (request.POST.get('texte_perspectives') or '').strip()
            modele.mention_pied = (request.POST.get('mention_pied') or '').strip()[:255]
            if request.POST.get('retirer_logo'):
                modele.logo = None
            elif request.FILES.get('logo'):
                f = request.FILES['logo']
                if f.size > 2 * 1024 * 1024 or not (f.content_type or '').startswith('image/'):
                    dj_messages.warning(request, "Logo ignoré : il faut une image de moins de 2 Mo.")
                else:
                    modele.logo = f
            modele.save()
            dj_messages.success(request, f"Modèle « {modele.nom} » enregistré.")
            return redirect(f'/rapports/{modele.id}/')

    choisies = modele.sections if modele else RAPPORT_PRETS['complet']['sections']
    context.update({
        'modele': modele,
        # sections : d'abord celles du modèle dans leur ordre, puis les autres
        'sections_form': [{'cle': k, 'titre': t, 'aide': a, 'cochee': k in choisies,
                           'ordre': choisies.index(k) + 1 if k in choisies else ''}
                          for k, t, a in sorted(RAPPORT_SECTIONS, key=lambda s: (s[0] not in choisies,
                                                                                choisies.index(s[0]) if s[0] in choisies else 0))],
        'colonnes_form': [{'cle': k, 'titre': t, 'cochee': k in (modele.colonnes if modele else RAPPORT_PRETS['complet']['colonnes'])}
                          for k, t in RAPPORT_COLONNES],
        'niveaux_form': [{'nom': n, 'coche': n in (modele.niveaux if modele else [])} for n in list(TET_NIVEAUX) + ['Non précisé']],
    })
    return render(request, 'rapport-modele.html', context)


@login_required(login_url='/log_account')
def rapport_bailleur(request, id):
    """Le rapport rempli pour la période ?periode=… (par défaut : celle du tableau de bord)."""
    _, inst, modele = _rapport_modele_de(request, id)
    if inst is None:
        return redirect('/')
    if modele is None:
        dj_messages.error(request, "Ce modèle n'existe pas dans votre institution.")
        return redirect('/rapports/')
    ctx = _tet_contexte(request)
    if ctx is None:
        return redirect('/')
    periode = ctx.get('periode_choisie')
    textes = {}
    if periode is not None:
        rt = RapportTexte.objects.filter(modele=modele, periode=periode).first()
        textes = rt.textes if rt else {}
    ctx.update(_rapport_donnees(ctx, modele, textes))
    ctx.update({'modele': modele, 'textes_enregistres': bool(textes)})
    return render(request, 'rapport-bailleur.html', ctx)


@login_required(login_url='/log_account')
@require_POST
def rapport_textes(request, id):
    """Enregistre les textes écrits dans le rapport (appelé par le navigateur, réponse JSON)."""
    _, inst, modele = _rapport_modele_de(request, id)
    pid = request.POST.get('periode', '')
    periode = PeriodeOk.objects.filter(id=int(pid)).first() if pid.isdigit() else None
    if modele is None or periode is None:
        return JsonResponse({'ok': False, 'erreur': "Rapport ou période introuvable."}, status=404)
    try:
        recus = json.loads(request.POST.get('textes') or '{}')
    except ValueError:
        return JsonResponse({'ok': False, 'erreur': "Textes illisibles."}, status=400)
    if not isinstance(recus, dict):
        return JsonResponse({'ok': False, 'erreur': "Textes illisibles."}, status=400)
    # seulement des clés attendues, textes limités à 5 000 caractères
    propres = {}
    for k, v in recus.items():
        k = str(k)
        if k in ('resume', 'perspectives') or (k.split('_')[0] in ('com', 'ecart') and k.split('_')[-1].isdigit()):
            propres[k[:40]] = str(v)[:5000].strip()
    rt, _ = RapportTexte.objects.get_or_create(modele=modele, periode=periode)
    rt.textes = {**(rt.textes or {}), **propres}
    rt.maj_par = getattr(request.user, 'personnel', None)
    rt.save()
    return JsonResponse({'ok': True, 'heure': datetime.datetime.now().strftime('%H:%M')})


@login_required(login_url='/log_account')
def rapport_excel(request, id):
    """Le tableau de suivi des indicateurs en Excel (.xlsx si openpyxl est installé, sinon .csv)."""
    _, inst, modele = _rapport_modele_de(request, id)
    if modele is None:
        return redirect('/rapports/')
    ctx = _tet_contexte(request)
    if ctx is None:
        return redirect('/')
    periode = ctx.get('periode_choisie')
    rt = RapportTexte.objects.filter(modele=modele, periode=periode).first() if periode else None
    d = _rapport_donnees(ctx, modele, rt.textes if rt else {})
    colonnes = d['r_colonnes'] or [(k, t) for k, t in RAPPORT_COLONNES]
    entete = ['Composante', 'Objectif', 'Indicateur'] + [t for _, t in colonnes]
    lignes = []
    for c in d['r_composantes']:
        for o in c['objectifs']:
            for x in o['indicateurs']:
                ligne = [c['nom'], o['nom'], x['nom']]
                for k, _ in colonnes:
                    v = x.get('statut_lib') if k == 'statut' else x.get(k)
                    if k in ('taux_date', 'taux', 'taux_proj') and v is not None:
                        v = round(v / 100, 4)                          # en % dans Excel
                    ligne.append('' if v is None else v)
                lignes.append(ligne)
    base = f"{modele.nom} - {ctx.get('periode_choisie_court') or ctx.get('annee')}"
    nom_fichier = ''.join(ch if ch.isalnum() or ch in ' -_' else '_' for ch in base).strip()[:80] or 'rapport'

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        Workbook = None
    if Workbook is None:                                               # sans openpyxl : CSV lisible par Excel (UTF-8, « ; »)
        sortie = io.StringIO()
        sortie.write('')
        w = csv.writer(sortie, delimiter=';')
        w.writerow(entete)
        for l in lignes:
            w.writerow([str(v).replace('.', ',') if isinstance(v, float) else v for v in l])
        rep = HttpResponse(sortie.getvalue(), content_type='text/csv; charset=utf-8')
        rep['Content-Disposition'] = f'attachment; filename="{nom_fichier}.csv"'
        return rep

    wb = Workbook()
    ws = wb.active
    ws.title = 'Indicateurs'
    ws.append([f"{modele.titre_rapport} — {_tet_lib(inst)}"])
    ws.append([f"Situation à la fin de {ctx.get('periode_choisie_lib') or ctx.get('annee')}"
               + (f" · {modele.bailleur}" if modele.bailleur else '')])
    ws.append([])
    ws.append(entete)
    ws['A1'].font = Font(bold=True, size=14)
    ligne_entete = 4
    for cell in ws[ligne_entete]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='123A37')
        cell.alignment = Alignment(wrap_text=True, vertical='center')
    for l in lignes:
        ws.append(l)
    for i, (k, _) in enumerate(colonnes, start=4):
        if k in ('taux_date', 'taux', 'taux_proj'):
            for row in ws.iter_rows(min_row=ligne_entete + 1, min_col=i, max_col=i):
                row[0].number_format = '0.0%'
    largeurs = [28, 32, 46] + [40 if k == 'commentaire' else 14 for k, _ in colonnes]
    for i, larg in enumerate(largeurs, start=1):
        ws.column_dimensions[get_column_letter(i)].width = larg
    for row in ws.iter_rows(min_row=ligne_entete + 1):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical='top')
    ws.freeze_panes = ws.cell(row=ligne_entete + 1, column=4)
    sortie = io.BytesIO()
    wb.save(sortie)
    rep = HttpResponse(sortie.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    rep['Content-Disposition'] = f'attachment; filename="{nom_fichier}.xlsx"'
    return rep


@login_required(login_url='/log_account')
@require_POST
def rapport_supprimer(request, id):
    _, inst, modele = _rapport_modele_de(request, id)
    if modele is None:
        dj_messages.error(request, "Ce modèle n'existe pas dans votre institution.")
    else:
        nom = modele.nom
        modele.delete()
        dj_messages.success(request, f"Modèle « {nom} » supprimé.")
    return redirect('/rapports/')


# ============================== À ADAPTER (adresses des pages de détail) ==============================
# {id} est remplacé par l'identifiant. Si le modèle a get_absolute_url(), il est utilisé en priorité.
URL_OPERATION = '/gestionnaire/0/0/?operation={id}'


URL_INDICATEUR = '/evaluer/0/?indicateur={id}'


URL_PERSONNEL = '/personnels/?personnel={id}'


PAR_GROUPE = 6                               # résultats maximum par groupe


def _institution(request):
    """La même institution que la page d'accueil (basis(request)['actual_institution'])."""
    from .views import basis                 # import tardif : views importe aussi ce module
    try:
        return basis(request).get('actual_institution')
    except Exception:
        return None


def _champ_institution(modele):
    """Nom du champ qui relie le modèle à l'institution, ou None (on ne cherche alors PAS dans ce modèle)."""
    for nom in ('m_institution', 'institution', 'institutions'):
        try:
            modele._meta.get_field(nom)
            return nom
        except Exception:
            continue
    return None


def _url(obj, modele_url):
    try:
        return obj.get_absolute_url()
    except Exception:
        return modele_url.format(id=obj.pk)


def _date(d):
    return d.strftime('%d/%m/%Y') if d else ''


@login_required
def recherche(request):
    q = (request.GET.get('q') or '').strip()[:80]
    if len(q) < 2:
        return JsonResponse({'resultats': []})
    institution = _institution(request)
    if institution is None:                  # pas d'institution : aucun résultat (jamais toute la base)
        return JsonResponse({'resultats': []})

    from .models import Indicateur, Operation, Personnel
    mots = q.split()
    out = []

    # --- opérations ---
    champ = _champ_institution(Operation)
    if champ:
        filtre = Q()
        for m in mots:
            filtre &= Q(nom__icontains=m)
        for o in (Operation.objects.filter(filtre, **{champ: institution})
                  .select_related('personnel').order_by('-date_echeance')[:PAR_GROUPE]):
            resp = getattr(o, 'personnel', None)
            detail = ' · '.join(x for x in (
                f'Échéance {_date(getattr(o, "date_echeance", None))}' if getattr(o, 'date_echeance', None) else '',
                f'R : {resp.nom}' if resp is not None and getattr(resp, 'nom', None) else '') if x)
            out.append(dict(groupe='Opérations', titre=o.nom or f'Opération n° {o.pk}', detail=detail,
                            icone='fa-solid fa-list-check', url=_url(o, URL_OPERATION)))

    # --- indicateurs ---
    champ = _champ_institution(Indicateur)
    if champ:
        filtre = Q()
        for m in mots:
            filtre &= Q(m_name__icontains=m)
        for i in Indicateur.objects.filter(filtre, **{champ: institution}).order_by('m_name')[:PAR_GROUPE]:
            niveau = (getattr(i, 'niveau_pyramide', '') or '').strip()
            out.append(dict(groupe='Indicateurs', titre=i.m_name, detail=niveau,
                            icone='fa-solid fa-gauge-high', url=_url(i, URL_INDICATEUR)))

    # --- personnes ---
    champ = _champ_institution(Personnel)
    if champ:
        filtre = Q()
        for m in mots:
            filtre &= (Q(nom__icontains=m) | Q(prenom__icontains=m) | Q(mail__icontains=m))
        for p in Personnel.objects.filter(filtre, **{champ: institution}).distinct().order_by('nom')[:PAR_GROUPE]:
            nom = ' '.join(x for x in ((p.prenom or '').strip(), (p.nom or '').strip()) if x) or (p.mail or '') or f'Personnel n° {p.pk}'
            out.append(dict(groupe='Personnes', titre=nom, detail=p.mail or '',
                            icone='fa-solid fa-user', url=_url(p, URL_PERSONNEL)))

    return JsonResponse({'resultats': out})


def _pays_inscription():
    """Pays de django-countries (noms dans la langue du site), sous la forme attendue par sign_in.html."""
    from types import SimpleNamespace
    from django_countries import countries
    return [SimpleNamespace(id=code, code2=code, name=str(nom)) for code, nom in countries]


def creer_compte(request):
    import secrets
    from django.contrib import messages as msg
    from django.contrib.auth import get_user_model, login as connecter
    from django.contrib.auth.password_validation import validate_password
    from django.core.cache import cache
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    from django.db import transaction as db_transaction
    from django.utils import timezone

    if request.user.is_authenticated:
        return redirect('/institution/')

    countries = _pays_inscription()
    ctx = {'countries': countries, 'valeurs': {}, 'erreurs': {}}
    if request.method != 'POST':
        return render(request, 'sign_in.html', ctx)

    Utilisateur = get_user_model()
    p = request.POST
    v = {k: (p.get(k) or '').strip() for k in ('prenom', 'nom', 'sexe', 'email', 'tel', 'fonction', 'pays')}
    v['email'] = v['email'].lower()
    ctx['valeurs'] = v
    err = ctx['erreurs']

    if p.get('site_web'):                                   # champ piège invisible : rempli = robot
        return redirect('/')

    ip = (request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', ''))
    cle = f"creer-compte:{ip}"
    essais = cache.get(cle, 0)
    if essais >= 20:
        err['general'] = "Trop de tentatives depuis cette connexion. Réessayez dans une heure."
        return render(request, 'sign_in.html', ctx, status=429)
    cache.set(cle, essais + 1, 3600)

    if not v['prenom']:
        err['prenom'] = "Indiquez votre prénom."
    if not v['nom']:
        err['nom'] = "Indiquez votre nom."
    if v['sexe'] not in ('H', 'F'):
        err['sexe'] = "Choisissez une option."
    try:
        validate_email(v['email'])
    except ValidationError:
        err['email'] = "Cette adresse e-mail n'est pas valide."
    else:
        if Utilisateur.objects.filter(email__iexact=v['email']).exists() or Personnel.objects.filter(mail__iexact=v['email']).exists():
            err['email'] = "Un compte existe déjà avec cette adresse. Connectez-vous, ou utilisez « Mot de passe oublié »."
    if v['tel'] and sum(ch.isdigit() for ch in v['tel']) < 8:
        err['tel'] = "Numéro trop court : indiquez l'indicatif du pays."
    if not v['fonction']:
        err['fonction'] = "Indiquez votre fonction."

    # pays : code à 2 lettres (comme le reste de la plateforme), sinon identifiant
    pays = next((c for c in countries if v['pays'] and (getattr(c, 'code2', '') or '').upper() == v['pays'].upper()), None)
    if pays is None and v['pays']:
        pays = next((c for c in countries if str(c.id) == v['pays']), None)
    if pays is None:
        err['pays'] = "Choisissez votre pays."

    mdp, mdp2 = p.get('mot_de_passe') or '', p.get('confirmation') or ''
    if mdp != mdp2:
        err['confirmation'] = "Les deux mots de passe ne sont pas identiques."
    try:
        validate_password(mdp, user=Utilisateur(username='', email=v['email'], first_name=v['prenom'], last_name=v['nom']))
    except ValidationError as e:
        err['mot_de_passe'] = ' '.join(e.messages)
    if p.get('accord') != 'on':
        err['accord'] = "Cochez cette case pour continuer."

    if err:
        return render(request, 'sign_in.html', ctx, status=400)

    identifiant = f"user_{secrets.token_hex(4)}"
    while Utilisateur.objects.filter(username=identifiant).exists():
        identifiant = f"user_{secrets.token_hex(4)}"

    with db_transaction.atomic():
        compte = Utilisateur.objects.create_user(username=identifiant, email=v['email'], password=mdp,
                                                 first_name=v['prenom'], last_name=v['nom'])
        Personnel.objects.create(bd_user=compte, nom=v['nom'], prenom=v['prenom'], mail=v['email'], tel=v['tel'] or None,
                                 sexe=v['sexe'], fonction=v['fonction'],
                                 country=pays.code2.upper() if pays.code2 else pays.name,
                                 date_enregistrement=timezone.localdate())

    cache.delete(cle)
    connecter(request, compte, backend='django.contrib.auth.backends.ModelBackend')
    msg.success(request, f"Bienvenue {v['prenom']} ! Dernière étape : demandez l'accès à votre institution.")
    return redirect('/sans-institution/')

from . import premiere_institution      # en haut du fichier, avec les autres imports


def sans_institution(request):          # une seule fonction de ce nom dans le fichier
    if not request.user.is_authenticated:
        return redirect(settings.LOGIN_URL)
    personnel, institution = _institution_active(request.user)
    if institution is not None:
        return redirect('/')
    return premiere_institution.page(request)


# =====================================================================================================
#  À GARDER TOUT EN BAS DE views.py — rien ne doit être écrit après ces lignes.
#  Python garde la DERNIÈRE définition d'un nom : ces lignes remplacent donc toutes les versions
#  en double plus haut (recup_password, verify_otp, verify_otp_page, set_new_password, save_password)
#  et les anciens ViewSets de l'API, sans toucher à urls.py.
# =====================================================================================================
from .mot_de_passe_sur import recup_password, verify_otp, set_new_password, save_password  # noqa: E402,F811
verify_otp_page = verify_otp  # l'ancienne page du code passe par la version sécurisée
NewPassword = set_new_password  # /new-password/ (où mène le code validé) ouvre la page sécurisée du nouveau mot de passe
from .api_securisee import OperationViewSet, IndicateurViewSet, PersonnelViewSet, InstitutionViewSet  # noqa: E402,F811


# =====================================================================================================
#  JALONS — tout le suivi des opérations par jalons, regroupé ici.
#
#  Circuit :  planifier (EditPlanification, save_jalons)  →  ajuster un jalon à venir (modifier_jalon)
#             →  le responsable (R) saisit le réalisé (saisir_realise)  →  l'approbateur (A) valide
#             ou rejette (valider_jalon, jalons_a_valider)  →  retards et relances (DetailRetard, relancer_jalon)
#             →  page de pilotage d'une opération (detail_gantt)  ·  formulaires de collecte (SaveDataSet)
#
#  Calculs (plans, statuts, écarts) : ctn_bpf/suivi_jalons.py — fonctions pures, testées.
#  Enregistrement d'un plan : ctn_bpf/vue_save_jalons.py (enregistrer_jalons_operation, save_jalons).
#  Compteurs du menu : compteurs_jalons(), appelé dans basis().
# =====================================================================================================


# ---------------------------------------------------------------------------------------------------
#  Outils communs
# ---------------------------------------------------------------------------------------------------

def _jour(x):
    """date, datetime ou texte de formulaire → date ; vide ou illisible → None.
    (save_rapport pose date_realisation telle que reçue du formulaire : « 2026-12-29 » est un texte, pas une date.)"""
    if isinstance(x, datetime.datetime):
        return timezone.localtime(x).date() if timezone.is_aware(x) else x.date()
    if isinstance(x, datetime.date):
        return x
    if isinstance(x, str):
        x = x.strip()
        if not x:
            return None
        for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%d-%m-%Y'):
            try:
                return datetime.datetime.strptime(x[:19], fmt).date()
            except ValueError:
                continue
        return None
    return None


# ---------------------------------------------------------------------------------------------------
#  Plusieurs institutions : une personne voit et traite les opérations de TOUTES les institutions où elle est
#  rattachée (fonction, structure, propriétaire), et d'aucune autre (fail-closed).
# ---------------------------------------------------------------------------------------------------
def institutions_du_personnel(personnel):
    """Ids des institutions auxquelles la personne est rattachée."""
    if personnel is None:
        return set()
    ids = set(Personnel_Function.objects.filter(m_personnel=personnel, m_institution__isnull=False)
              .values_list('m_institution_id', flat=True))
    ids |= set(Personnel_Structure.objects.filter(m_personnel=personnel, m_structure__institution__isnull=False)
               .values_list('m_structure__institution_id', flat=True))
    if personnel.bd_user_id:
        ids |= set(Institution.objects.filter(owner__m_user_id=personnel.bd_user_id).values_list('id', flat=True))
    if personnel.actual_institution_id:
        ids.add(personnel.actual_institution_id)
    return ids


def peut_agir_sur_operation(request, operation):
    """Vrai si l'opération appartient à une institution de la personne (ou superutilisateur). Sinon : refus."""
    if operation is None:
        return False
    if request.user.is_superuser:
        return True
    perso = getattr(request.user, 'personnel', None)
    if perso is None or operation.m_institution_id is None:
        return False
    return operation.m_institution_id in institutions_du_personnel(perso)


def basculer_vers_operation(request, operation):
    """Ouvre l'opération d'une autre institution de la personne : son institution active devient celle de
    l'opération (comme le fait déjà la page Décision). Renvoie True si une bascule a eu lieu."""
    perso = getattr(request.user, 'personnel', None)
    if (perso is None or operation is None or operation.m_institution_id is None
            or operation.m_institution_id == perso.actual_institution_id or not peut_agir_sur_operation(request, operation)):
        return False
    perso.actual_institution_id = operation.m_institution_id
    perso.save(update_fields=['actual_institution'])
    return True


# ---------------------------------------------------------------------------------------------------
#  ÉTAPES d'une opération : une autre façon de détailler l'opération que les jalons.
#  Table dédiée EtapeOperation (prévu + réalisé + décision) et son journal EvenementEtape.
# ---------------------------------------------------------------------------------------------------
def lire_etapes_postees(post, institution, date_debut=None):
    """Lit etape_ids / progression_<id> / date_fin_<id> / duree_<id> du formulaire.
    Renvoie (lignes, erreurs, avertissements). Aucune écriture."""
    ids = [i for i in post.getlist('etape_ids') if str(i).isdigit()]
    etapes = {e.id: e for e in Etape.objects.filter(id__in=ids)}         # ← référentiel commun : toute étape existante est utilisable
    lignes, erreurs, avert = [], [], []
    for brut in dict.fromkeys(ids):                                   # même étape cochée deux fois : une seule ligne
        e = etapes.get(int(brut))
        if e is None:
            erreurs.append("Une étape choisie n'existe plus dans le référentiel : rechargez la page.")
            continue
        nom = e.intitule or f"Étape {e.numero_ordre or ''}".strip()
        p_txt = str(post.get(f'progression_{brut}', '') or '').replace('%', '').replace(',', '.').strip()
        if p_txt == '' and e.progression is not None:
            p_txt = str(e.progression)                               # progression de l'étape par défaut
        try:
            prog = Decimal(p_txt).quantize(Decimal('0.01'))
            if not Decimal('0') < prog <= Decimal('100'):
                raise ValueError
        except Exception:
            erreurs.append(f"« {nom} » : la progression doit être un nombre entre 1 et 100.")
            continue
        fin = _jour(post.get(f'date_fin_{brut}'))
        if fin is None:
            erreurs.append(f"« {nom} » : indiquez la date de fin.")
            continue
        if date_debut and fin < date_debut:
            erreurs.append(f"« {nom} » : la date de fin ({fin:%d/%m/%Y}) est avant le début de l'opération ({date_debut:%d/%m/%Y}).")
            continue
        duree = post.get(f'duree_{brut}')
        lignes.append({'etape': e, 'nom': nom, 'progression': prog, 'date_fin': fin,
                       'ordre': e.numero_ordre if e.numero_ordre is not None else 9999,
                       'duree': int(duree) if str(duree or '').isdigit() else None})
    lignes.sort(key=lambda l: (l['date_fin'], l['ordre'], l['progression']))
    for a, b in zip(lignes, lignes[1:]):                              # un plan cumulé ne recule jamais
        if b['progression'] < a['progression']:
            erreurs.append(f"« {b['nom']} » ({b['progression']:g} %) finit après « {a['nom']} » ({a['progression']:g} %) "
                           "mais prévoit moins : la progression est cumulée, elle doit augmenter d'une étape à l'autre.")
        elif b['progression'] == a['progression']:
            avert.append(f"« {a['nom']} » et « {b['nom']} » prévoient le même avancement ({a['progression']:g} %).")
    if lignes and lignes[-1]['progression'] < 100:
        avert.append(f"La dernière étape s'arrête à {lignes[-1]['progression']:g} % : l'opération ne sera jamais prévue à 100 %.")
    return lignes, erreurs, avert


def _lien_etapes(op_id):
    """Adresse de la page des étapes (route nommée « details-etapes » de votre urls.py)."""
    try:
        return reverse('details-etapes', args=[op_id])
    except Exception:
        return f"/details-etapes/{op_id}/"


def chemin_etapes(liste):
    """À partir des étapes d'une opération (dicts avec prevu, etat, jours…), ajoute à chaque étape sa PART de la
    progression (prevu − prevu précédent) et son départ sur la barre ; renvoie l'étape en cours.
    Étape en cours = la première non validée et non déclarée (sinon la première déclarée en attente)."""
    avant = 0.0
    for x in liste:
        prevu = float(x.get('prevu') or 0)
        x['depart'] = round(min(avant, 100), 2)
        x['part'] = round(max(prevu - avant, 0), 2)
        avant = max(avant, prevu)
    courante = next((x for x in liste if x['etat'] not in ('valide', 'en_attente')), None) \
        or next((x for x in liste if x['etat'] == 'en_attente'), None)
    for x in liste:
        x['courante'] = x is courante
    return courante


def _journal_etape(eo, action, auteur=None, avant='', commentaire=''):
    EvenementEtape.objects.create(etape_operation=eo, action=action, auteur=auteur, statut_avant=avant,
                                  statut_apres=eo.statut, commentaire=(commentaire or '')[:4000])


def creer_etapes_operation(operation, lignes, personnel=None, intensite=''):
    """Crée le plan d'étapes de l'opération (EtapeOperation), dans l'ordre des dates de fin."""
    creees, debut = [], _jour(operation.date_debut)
    for i, l in enumerate(lignes, start=1):
        eo = EtapeOperation.objects.create(
            operation=operation, etape=l['etape'], institution=operation.m_institution, ordre=i,
            intitule=l['nom'][:255], progression_prevue=l['progression'],
            intensite=intensite if intensite in ('FAIBLE', 'MOYENNE', 'GRANDE') else '',
            duree_prevue=l['duree'], date_debut_prevue=debut, date_fin_prevue=l['date_fin'],
            responsable=personnel or operation.personnel)          # accountable : recopié de l'opération par le modèle
        _journal_etape(eo, 'creation', personnel)
        creees.append(eo)
        debut = l['date_fin']
    return creees


def etat_etape(eo, aujourd_hui):
    """valide | en_attente (réalisée, à valider) | rejete | retard | a_soumettre (fin aujourd'hui) | avenir."""
    if eo.statut == EtapeOperation.VALIDEE:
        return 'valide'
    if eo.statut == EtapeOperation.REALISEE:
        return 'en_attente'
    if eo.statut == EtapeOperation.REJETEE:
        return 'rejete'
    jours = (eo.date_fin_prevue - aujourd_hui).days
    return 'retard' if jours < 0 else ('a_soumettre' if jours == 0 else 'avenir')


def etapes_des_operations(op_ids, aujourd_hui=None):
    """{operation_id: [étapes en dicts, dans l'ordre]} (1 requête)."""
    aujourd_hui = aujourd_hui or timezone.localdate()
    res = {}
    for eo in EtapeOperation.objects.filter(operation_id__in=list(op_ids)).order_by('operation_id', 'ordre', 'date_fin_prevue', 'id'):
        liste = res.setdefault(eo.operation_id, [])
        d = eo.date_fin_prevue
        jours = (d - aujourd_hui).days
        liste.append({'id': eo.id, 'etape_id': eo.etape_id, 'n': len(liste) + 1, 'nom': eo.intitule,
                      'prevu': float(eo.progression_prevue), 'duree': eo.duree_prevue, 'etat': etat_etape(eo, aujourd_hui),
                      'statut': eo.statut, 'jours': jours, 'retard_j': -jours if jours < 0 else 0,
                      'date': d.isoformat(), 'date_fr': d.strftime('%d/%m/%Y'),
                      'motif': eo.motif_rejet or '', 'commentaire': eo.commentaire or ''})
    return res


# ---- circuit d'une étape : démarrer → déclarer réalisée → valider / rejeter (→ reprendre) ; rouvrir ----
TRANSITIONS_ETAPE = {        # valeurs de EtapeOperation.statut, en clair : views.py se charge même avant la migration
    'demarrer':  ({'a_faire', 'rejetee'}, 'en_cours', 'R'),
    'realiser':  ({'a_faire', 'en_cours', 'rejetee'}, 'realisee', 'R'),
    # l'accountable valide dès que le responsable a déclaré l'étape (sans attendre sa date de fin) ;
    # il peut invalider à tout moment une étape déclarée ou déjà validée (motif obligatoire)
    'valider':   ({'realisee'}, 'validee', 'A'),
    'rejeter':   ({'realisee', 'validee'}, 'rejetee', 'A'),
    'rouvrir':   ({'validee'}, 'en_cours', 'A'),
    'commenter': (None, None, 'R|A'),
}


def droits_etape(request, eo, context=None):
    """{'R': soumet (le responsable), 'A': décide (l'accountable de l'opération, et lui seul)}.
    Comme pour les jalons : pas de passe-droit administrateur, et chacun son rôle."""
    if not peut_agir_sur_operation(request, eo.operation):
        return {'R': False, 'A': False}
    moi = getattr(request.user, 'personnel', None)
    if moi is None:
        return {'R': False, 'A': False}
    op = eo.operation
    if hasattr(eo, 'accountable_id') and eo.accountable_id != op.accountable_id:     # ancien enregistrement : on réaligne
        EtapeOperation.objects.filter(id=eo.id).update(accountable_id=op.accountable_id)
        eo.accountable_id = op.accountable_id
    return {'R': moi.id in {eo.responsable_id, op.personnel_id} - {None},
            'A': op.accountable_id is not None and moi.id == op.accountable_id}


@login_required(login_url='/log_account')
@require_POST
def action_etape_operation(request, id):
    """POST action=demarrer|realiser|valider|rejeter|rouvrir|commenter (+ commentaire, motif, date_fin_reelle, justificatif).
    Réponse JSON : {ok, statut, libelle, message}."""
    context = basis(request)
    eo = EtapeOperation.objects.select_related('operation', 'operation__personnel', 'operation__accountable').filter(id=id).first()
    action = request.POST.get('action', '')
    if eo is None or action not in TRANSITIONS_ETAPE:
        return JsonResponse({'ok': False, 'message': "Étape ou action inconnue."}, status=404)
    droits = droits_etape(request, eo, context)
    depuis, vers, qui = TRANSITIONS_ETAPE[action]
    if not any(droits[r] for r in qui.split('|')):
        return JsonResponse({'ok': False, 'message': "Vous n'avez pas le rôle pour cette action sur cette étape."}, status=403)
    moi = getattr(request.user, 'personnel', None)
    commentaire = (request.POST.get('commentaire') or '').strip()
    if action == 'commenter':
        if not commentaire:
            return JsonResponse({'ok': False, 'message': "Écrivez un commentaire."}, status=400)
        _journal_etape(eo, 'commentaire', moi, eo.statut, commentaire)
        return JsonResponse({'ok': True, 'statut': eo.statut, 'libelle': eo.get_statut_display(), 'message': "Commentaire ajouté."})
    if action == 'valider' and eo.statut != 'realisee' and eo.statut != 'validee':
        return JsonResponse({'ok': False, 'message': "Le responsable n'a pas encore déclaré cette étape réalisée : "
                                                     "la validation attend sa déclaration."}, status=409)
    if eo.statut not in depuis:
        return JsonResponse({'ok': False, 'message': f"Impossible depuis l'état « {eo.get_statut_display()} »."}, status=409)
    if action in ('valider', 'rejeter') and moi is not None and eo.declare_par_id == moi.id:
        return JsonResponse({'ok': False, 'message': "On ne valide pas sa propre déclaration."}, status=403)
    if action == 'realiser':
        avant = EtapeOperation.objects.filter(operation=eo.operation, ordre__lt=eo.ordre) \
            .exclude(statut__in=(EtapeOperation.REALISEE, EtapeOperation.VALIDEE)).order_by('ordre').first()
        if avant is not None:
            return JsonResponse({'ok': False, 'message': f"L'étape précédente « {avant.intitule} » n'est pas encore réalisée."}, status=409)
    if action == 'rejeter':
        motif = (request.POST.get('motif') or commentaire).strip()
        if not motif:
            return JsonResponse({'ok': False, 'message': "Indiquez le motif du rejet."}, status=400)

    aujourd_hui, maintenant, statut_avant = timezone.localdate(), timezone.now(), eo.statut
    with db_transaction.atomic():
        eo.statut = vers
        if action == 'demarrer':
            eo.date_debut_reelle = eo.date_debut_reelle or aujourd_hui
        elif action == 'realiser':
            fin = _jour(request.POST.get('date_fin_reelle')) or aujourd_hui
            if fin > aujourd_hui:
                return JsonResponse({'ok': False, 'message': "La date de réalisation ne peut pas être dans le futur."}, status=400)
            eo.date_debut_reelle = eo.date_debut_reelle or fin
            eo.date_fin_reelle, eo.declare_par, eo.declare_le = fin, moi, maintenant
            eo.commentaire = commentaire or eo.commentaire
            eo.motif_rejet = ''
            if request.FILES.get('justificatif'):
                eo.justificatif = request.FILES['justificatif']
        elif action == 'valider':
            eo.valide_par, eo.valide_le = moi, maintenant
            eo.motif_rejet = ''
        elif action == 'rejeter':
            eo.motif_rejet, eo.valide_par, eo.valide_le = motif, moi, maintenant
        elif action == 'rouvrir':
            eo.valide_par, eo.valide_le = None, None
        eo.save()
        _journal_etape(eo, {'demarrer': 'demarrage', 'realiser': 'realisation', 'valider': 'validation',
                            'rejeter': 'rejet', 'rouvrir': 'reouverture'}[action], moi, statut_avant,
                       motif if action == 'rejeter' else commentaire)
        # ← ajout : comme pour les jalons — historique daté, puis remontée opération → tâche → niveaux → institution
        op = eo.operation
        nom_etape = f"Étape {eo.ordre} « {eo.intitule} »"
        if action == 'realiser':
            historiser(op, 'etape_declaree', moi, commentaire or f"{nom_etape} déclarée réalisée", taux_declare=eo.progression_prevue)
            propager_avancement(op)                                   # déclaré : niveau_execution, Institution.process
        elif action == 'valider':
            historiser(op, 'etape_validee', moi, commentaire or f"{nom_etape} validée",
                       taux_valide=eo.progression_prevue, taux_declare=eo.progression_prevue)
            propager_avancement(op, valide=True)                      # validé : niveau_execution_valide, Institution.process_valid
            propager_avancement(op)
        elif action == 'rejeter':
            historiser(op, 'etape_rejetee', moi, motif or f"{nom_etape} rejetée", taux_declare=eo.progression_prevue)
            if statut_avant == 'validee':
                propager_avancement(op, valide=True)                  # invalidée : elle sort aussi du validé
            propager_avancement(op)                                   # le rejet retire l'étape du déclaré
        elif action == 'rouvrir':
            historiser(op, 'etape_rouverte', moi, commentaire or f"{nom_etape} rouverte")
            propager_avancement(op, valide=True)                      # une étape rouverte ne compte plus, ni validée ni déclarée
            propager_avancement(op)
        evenement = {'realiser': 'etape_realisee', 'valider': 'etape_validee', 'rejeter': 'etape_rejetee'}.get(action)
        if evenement:
            notif_meal.notifier(evenement, eo.operation, acteur=moi,
                                extra={'etape': eo.intitule, 'motif': eo.motif_rejet, 'commentaire': commentaire,
                                       'prevu': eo.progression_prevue, 'date_jalon': eo.date_fin_prevue},
                                lien=(f"/accountable/?etapes={eo.operation_id}" if action == 'realiser'
                                      else _lien_etapes(eo.operation_id) + f"#etape-{eo.id}"),
                                cle=f"{evenement}:{eo.id}:{maintenant:%Y%m%d%H%M%S}")
    op = eo.operation
    op.refresh_from_db(fields=['niveau_execution', 'niveau_execution_valide'])
    return JsonResponse({'ok': True, 'statut': eo.statut, 'libelle': eo.get_statut_display(),
                         'operation': {'id': op.id, 'declare': float(op.niveau_execution or 0), 'valide': float(op.niveau_execution_valide or 0)},
                         'message': {'demarrer': "Étape démarrée.", 'realiser': "Étape déclarée réalisée : elle part chez l'approbateur.",
                                     'valider': "Étape validée." + _note_chaine(eo),
                                     'rejeter': ("Étape invalidée" if statut_avant == 'validee' else "Étape rejetée") + " : le responsable est prévenu.",
                                     'rouvrir': "Étape rouverte."}[action]})


def _note_chaine(eo):
    """Une étape validée avant les précédentes ne compte qu'une fois la chaîne complète : on le dit."""
    avant = EtapeOperation.objects.filter(operation_id=eo.operation_id, ordre__lt=eo.ordre).exclude(statut='validee').count()
    if not avant:
        return ""
    quoi = "l'étape précédente sera validée" if avant == 1 else f"les {avant} étapes précédentes seront validées"
    return f" Elle comptera dans l'avancement quand {quoi}."


def _entier_post(valeur, defaut=None):
    """« 12 » → 12 ; vide ou illisible → defaut (un IntegerField n'accepte pas « »)."""
    try:
        return int(float(str(valeur).replace(',', '.').strip()))
    except (TypeError, ValueError):
        return defaut


JOURS_PAR_RYTHME = {'hebdomadaire': 7, 'quinzaine': 14, 'mensuelle': 30, 'trimestrielle': 91, 'semestrielle': 182}


def frequence_en_jours(post):
    """Operation.frequence (jours) depuis le formulaire : le nombre saisi (option « Autre »), sinon l'équivalent
    du rythme choisi (chaque mois ≈ 30 j…), sinon None. Jamais une chaîne vide."""
    n = _entier_post(post.get('frequence'))
    if n is not None and n > 0:
        return n
    return JOURS_PAR_RYTHME.get((post.get('frequence_type') or '').strip())


def etapes_a_valider_de(personnel):
    """Étapes déclarées réalisées qui attendent CETTE personne comme accountable, toutes institutions confondues."""
    if personnel is None:
        return 0
    try:
        return EtapeOperation.objects.filter(statut='realisee', operation__accountable=personnel).count()
    except Exception:                                    # table pas encore migrée
        return 0


def dossiers_etapes(personnel, institutions=None, aujourd_hui=None):
    """Étapes déclarées réalisées qui attendent la décision de CET accountable.
    -> (operations [dicts, les plus anciennes attentes d'abord], {op_id: [pièces]})"""
    if personnel is None:
        return [], {}
    aujourd_hui = aujourd_hui or timezone.localdate()
    qs = (EtapeOperation.objects.filter(statut=EtapeOperation.REALISEE, operation__accountable=personnel)
          .select_related('operation', 'operation__m_institution', 'operation__personnel', 'declare_par'))
    if institutions is not None:
        qs = qs.filter(operation__m_institution_id__in=list(institutions))
    en_attente = list(qs)
    if not en_attente:
        return [], {}
    op_ids = {e.operation_id for e in en_attente}
    plans = {}
    for e in EtapeOperation.objects.filter(operation_id__in=op_ids).order_by('operation_id', 'ordre', 'date_fin_prevue', 'id'):
        plans.setdefault(e.operation_id, []).append(e)
    journal = {}
    for x in (EvenementEtape.objects.filter(etape_operation__in=en_attente).select_related('auteur').order_by('cree_le', 'id')):
        journal.setdefault(x.etape_operation_id, []).append(
            {'nature': {'realisation': 'soumission', 'validation': 'validation', 'rejet': 'rejet'}.get(x.action, 'commentaire'),
             'action': x.get_action_display(), 'auteur': notif_meal.nom_personne(x.auteur) or 'Système',
             'quand': timezone.localtime(x.cree_le).strftime('%d/%m/%Y %H:%M'), 'texte': x.commentaire or ''})
    chemins = {}
    for op_id, plan in plans.items():                              # petit chemin de l'opération (largeur = part de chaque étape)
        prev, ch = 0.0, []
        for p in plan:
            ch.append({'n': p.ordre, 'nom': p.intitule, 'statut': p.statut, 'part': max(float(p.progression_prevue) - prev, 0.5)})
            prev = max(prev, float(p.progression_prevue))
        chemins[op_id] = ch
    dossiers, ops = {}, {}
    for e in en_attente:
        plan = plans.get(e.operation_id, [e])
        precedent = 0.0
        for p in plan:
            if p.id == e.id:
                break
            precedent = max(precedent, float(p.progression_prevue))
        declare = timezone.localtime(e.declare_le).date() if e.declare_le else (e.date_fin_reelle or aujourd_hui)
        attente = max((aujourd_hui - declare).days, 0)
        dossiers.setdefault(e.operation_id, []).append({
            'id': e.id, 'n': e.ordre, 'total': len(plan), 'nom': e.intitule,
            'prevu': float(e.progression_prevue), 'precedent': precedent,
            'date': e.date_fin_prevue.isoformat(), 'date_reelle': e.date_fin_reelle.isoformat() if e.date_fin_reelle else None,
            'retard': e.jours_de_retard, 'declare_par': notif_meal.nom_personne(e.declare_par) or '—',
            'declare_le': declare.isoformat(), 'attente': attente, 'commentaire': e.commentaire or '',
            'justificatif': e.justificatif.url if e.justificatif else '',
            'propre': e.declare_par_id == personnel.id, 'historique': journal.get(e.id, []),
            'chemin': chemins.get(e.operation_id, [])})
        o = e.operation
        d = ops.setdefault(o.id, {'id': o.id, 'nom': o.nom or f"Opération {o.id}", 'sigle': getattr(o.m_institution, 'sigle', '') or '',
                                  'responsable': notif_meal.nom_personne(o.personnel), 'nb': 0, 'attente': 0,
                                  'echeance': o.date_echeance.isoformat() if o.date_echeance else '',
                                  'lien': _lien_etapes(o.id)})
        d['nb'] += 1
        d['attente'] = max(d['attente'], attente)
    for liste in dossiers.values():
        liste.sort(key=lambda j: j['n'])
    for d in ops.values():
        d['niveau'] = 'critique' if d['attente'] >= 7 else ('attention' if d['attente'] >= 3 else '')
    return sorted(ops.values(), key=lambda d: (-d['attente'], d['nom'])), dossiers


def _jalon_de_l_institution(request, id, context=None):
    """(context, jalon) — le jalon si son opération est dans une institution de la personne (ou superutilisateur),
    sinon (context, None)."""
    context = context or basis(request)
    jalon = (JalonOperation.objects.select_related('operation', 'operation__personnel', 'operation__accountable')
             .filter(id=int(id)).first()) if str(id).isdigit() else None
    if jalon is None or jalon.operation is None or not peut_agir_sur_operation(request, jalon.operation):
        return context, None
    return context, jalon


def _est_admin(request, context):
    """Propriétaire de l'institution (permissions 100) ou superutilisateur."""
    return request.user.is_superuser or context.get('permissions') == 100


# ---------------------------------------------------------------------------------------------------
#  Planification et modification du plan
# ---------------------------------------------------------------------------------------------------

@login_required(login_url='/log_account')
def EditPlanification(request):
    """
    Met à jour la planification d'une opération et recalcule ses jalons de suivi
    (en gardant les jalons passés et ceux déjà saisis).
    """
    from .vue_save_jalons import enregistrer_jalons_operation
    from .suivi_jalons import JalonsInvalides

    retour = request.META.get('HTTP_REFERER', '/')
    if request.method != 'POST':
        return redirect(retour)

    # Récupération et validation des données du formulaire
    operation_id = request.POST.get('operation')
    date_debut_str = request.POST.get('date_debut')
    date_echeance_str = request.POST.get('date_echeance')
    # « frequence_type » (hebdomadaire, mensuelle…) si le formulaire le propose, sinon le nombre de jours
    _type = request.POST.get('frequence_type') or ''
    _type = '' if _type == 'autre' else _type                     # ← ajout : « Autre » = le nombre de jours saisi
    frequence_str = (_type or request.POST.get('frequence', '')).strip()
    responsable_id = request.POST.get('responsable')

    if not all([operation_id, date_debut_str, date_echeance_str]):
        dj_messages.error(request, "Tous les champs obligatoires doivent être remplis.")
        return redirect(retour)

    # Récupération de l'opération : uniquement dans l'institution active
    context = basis(request)
    actual_institution = context['actual_institution']
    operation = Operation.objects.filter(id=operation_id).first() if str(operation_id).isdigit() else None
    if operation is None or (not request.user.is_superuser
                             and operation.m_institution_id != getattr(actual_institution, 'id', None)):
        dj_messages.error(request, " Opération non trouvée.")
        logger.error(f"Opération {operation_id} non trouvée (ou hors de l'institution active)")
        return redirect(retour)

    # Conversion et validation des dates
    try:
        date_debut = datetime.datetime.strptime(date_debut_str, '%Y-%m-%d').date()
        date_echeance = datetime.datetime.strptime(date_echeance_str, '%Y-%m-%d').date()
    except ValueError:
        dj_messages.error(request, "Format de date invalide. Utilisez YYYY-MM-DD.")
        return redirect(retour)

    if date_debut > date_echeance:
        dj_messages.error(request, "La date de début doit être antérieure à la date d'échéance.")
        return redirect(retour)

    if frequence_str.isdigit() and int(frequence_str) <= 0:
        dj_messages.error(request, "La fréquence doit être d'au moins 1 jour.")
        return redirect(retour)

    # Calcul du nombre total de jours (même convention qu'avant : bornes comprises)
    total_jours = (date_echeance - date_debut).days + 1

    calendrier_inchange = (operation.date_debut == date_debut and operation.date_echeance == date_echeance
                           and str(operation.frequence or '') == frequence_str)
    deja_planifiee = JalonOperation.objects.filter(operation=operation, actif=True).exists()

    try:
        with db_transaction.atomic():
            # Mise à jour de l'opération
            operation.date_debut = date_debut
            operation.date_echeance = date_echeance
            operation.nombre_jour = total_jours
            operation.frequence = int(frequence_str) if frequence_str.isdigit() else None   # champ entier (jours) ; « mensuelle »… sert au calcul des jalons
            operation.save()

            if calendrier_inchange and deja_planifiee:
                nouveaux = []                    # rien n'a bougé : on ne touche pas aux jalons
            else:
                # Première fois : plan complet. Sinon : passé et saisi gardés, futur remplacé.
                # Une erreur ici annule TOUT (y compris les nouvelles dates de l'opération).
                nouveaux = enregistrer_jalons_operation(operation, actual_institution,
                                                        frequence=frequence_str or 'unique')
                if nouveaux and responsable_id and str(responsable_id).isdigit():
                    JalonOperation.objects.filter(id__in=[j.id for j in nouveaux]).update(personnel_id=int(responsable_id))

    except JalonsInvalides as e:
        dj_messages.error(request, f" Planification non enregistrée : {e}")
        return redirect(retour)
    except Exception:
        logger.error("Erreur lors de la mise à jour de la planification", exc_info=True)
        dj_messages.error(request, " Erreur lors de la mise à jour : la planification n'a pas été modifiée.")
        return redirect(retour)

    # Message de succès
    actifs = JalonOperation.objects.filter(operation=operation, actif=True)
    gardes = actifs.count() - len(nouveaux)
    if calendrier_inchange and deja_planifiee:
        detail = f"calendrier inchangé, {actifs.count()} jalon(s) conservé(s)."
    elif deja_planifiee:
        detail = (f"{len(nouveaux)} jalon(s) replanifié(s)"
                  + (f", {gardes} jalon(s) passé(s) ou déjà saisi(s) conservé(s)." if gardes else "."))
    else:
        detail = f"{len(nouveaux)} jalon(s) de suivi créé(s)."
    dj_messages.success(request, f"Planification mise à jour avec succès ! {total_jours} jour(s) au total, {detail}")
    return redirect(retour)


@login_required(login_url='/log_account')
def modifier_jalon(request, id):
    """Modal « Modifier le jalon » : nom, responsable, et date / taux prévus d'un jalon à venir."""
    from decimal import Decimal, InvalidOperation

    retour = request.META.get('HTTP_REFERER', '/')
    if request.method != 'POST':
        return redirect(retour)

    context = basis(request)
    actual_institution = context['actual_institution']
    jalon = (JalonOperation.objects.select_related('operation')
              .filter(id=int(id)).first()) if str(id).isdigit() else None
    if jalon is None or not jalon.operation or (
            not request.user.is_superuser
            and jalon.operation.m_institution_id != getattr(actual_institution, 'id', None)):
        dj_messages.error(request, "Jalon introuvable.")
        return redirect(retour)

    nom = (request.POST.get('nom') or '').strip()
    responsable_id = request.POST.get('responsable') or request.POST.get('personnel')
    date_delais_str = (request.POST.get('date_delais') or '').strip()
    taux_str = (request.POST.get('taux_planifiee') or '').strip().replace(',', '.')

    if not nom:
        dj_messages.error(request, "Le nom du jalon est obligatoire.")
        return redirect(retour)

    # Responsable : uniquement une personne de l'institution active
    responsable = None
    if responsable_id:
        responsable = Personnel.objects.filter(id=responsable_id if str(responsable_id).isdigit() else 0,
                                               actual_institution=actual_institution).first()
        if responsable is None:
            dj_messages.error(request, "Responsable introuvable dans votre institution.")
            return redirect(retour)

    try:
        date_delais = datetime.datetime.strptime(date_delais_str, '%Y-%m-%d').date() if date_delais_str else jalon.date_delais
        taux_planifiee = Decimal(taux_str).quantize(Decimal('0.01')) if taux_str else jalon.taux_planifiee
    except (ValueError, InvalidOperation):
        dj_messages.error(request, "Date ou taux illisible.")
        return redirect(retour)

    aujourd_hui = datetime.date.today()
    operation = jalon.operation
    plan_change = (date_delais != jalon.date_delais) or (taux_planifiee != jalon.taux_planifiee)

    try:
        with db_transaction.atomic():
            # on verrouille les jalon de l'opération pendant le contrôle (deux personnes en même temps)
            plan = list(JalonOperation.objects.select_for_update()
                        .filter(operation=operation, actif=True).order_by('date_delais', 'ordre', 'id'))

            if plan_change:
                erreurs = []
                if not jalon.actif:
                    erreurs.append("ce jalon appartient à un ancien plan.")
                elif jalon.taux_realise is not None or (jalon.date_delais and jalon.date_delais <= aujourd_hui):
                    erreurs.append("ce jalon est passé ou déjà saisi : sa date et son taux prévus ne peuvent plus changer.")
                elif plan and plan[-1].id == jalon.id:
                    erreurs.append("c'est le dernier jalon (échéance, 100 %) : changez l'échéance dans « Paramètres de planification ».")
                else:
                    i = next(k for k, j in enumerate(plan) if j.id == jalon.id)
                    avant = plan[i - 1] if i > 0 else None
                    apres = plan[i + 1] if i + 1 < len(plan) else None
                    if not (Decimal('0') <= taux_planifiee <= Decimal('100')):
                        erreurs.append("le taux prévu doit être entre 0 et 100 %.")
                    if date_delais < aujourd_hui:
                        erreurs.append("la date ne peut pas être dans le passé.")
                    if operation.date_debut and date_delais <= operation.date_debut:
                        erreurs.append(f"la date doit être après le début de l'opération ({operation.date_debut:%d/%m/%Y}).")
                    if avant and avant.date_delais and date_delais <= avant.date_delais:
                        erreurs.append(f"la date doit être après le jalon précédent ({avant.date_delais:%d/%m/%Y}).")
                    if apres and apres.date_delais and date_delais >= apres.date_delais:
                        erreurs.append(f"la date doit être avant le jalon suivant ({apres.date_delais:%d/%m/%Y}).")
                    if avant and avant.taux_planifiee is not None and taux_planifiee < avant.taux_planifiee:
                        erreurs.append(f"le taux ne peut pas être inférieur au jalon précédent ({avant.taux_planifiee} %).")
                    if apres and apres.taux_planifiee is not None and taux_planifiee > apres.taux_planifiee:
                        erreurs.append(f"le taux ne peut pas dépasser le jalon suivant ({apres.taux_planifiee} %).")
                if erreurs:
                    dj_messages.error(request, "Jalon non modifié : " + " ".join(erreurs))
                    return redirect(retour)
                jalon.date_delais = date_delais
                jalon.taux_planifiee = taux_planifiee

            jalon.nom = nom
            jalon.personnel = responsable
            jalon.save()
    except Exception:
        logger.error("Erreur lors de la mise à jour du jalon %s", id, exc_info=True)
        dj_messages.error(request, "Erreur survenue au cours de la mise à jour : le jalon n'a pas été modifié.")
        return redirect(retour)

    dj_messages.success(request, "Mise à jour réussie." if plan_change else "Mise à jour réussie (nom et responsable).")
    return redirect(retour)


# ---------------------------------------------------------------------------------------------------
#  Réalisé : saisie (R) et validation (A)
# ---------------------------------------------------------------------------------------------------

def _niveau_operation(operation, valide=False):
    """Niveau d'exécution de l'opération (0–100) = dernier réalisé de ses jalons actifs, ou de ses étapes.
    Déclaré : dernier réalisé soumis (en attente ou validé). Validé : dernier réalisé validé.
    ← ajout : une opération détaillée par étapes avance avec elles (niveau_etapes) ; si elle a les deux, le plus élevé."""
    statuts = [JalonOperation.VALIDE] if valide else [JalonOperation.EN_ATTENTE, JalonOperation.VALIDE]
    dernier = (JalonOperation.objects
               .filter(operation=operation, actif=True, taux_realise__isnull=False, statut_validation__in=statuts)
               .order_by('-date_constat', '-date_saisie', '-id')
               .values_list('taux_realise', flat=True).first())
    niveau = Decimal(str(dernier)) if dernier is not None else Decimal('0')
    return max(niveau, niveau_etapes(operation.id, valide) or Decimal('0'))


STATUTS_DECLARES_ETAPE = ('realisee', 'validee')


def _chaine_etapes(etapes, valide, date_ref=None):
    """Progression atteinte par une suite d'étapes (dans l'ordre) : celle de la dernière étape d'une chaîne SANS TROU
    depuis la première. Déclaré : réalisée ou validée ; validé : validée. Une étape rejetée ou à faire coupe la chaîne :
    ce qui vient après ne compte pas tant qu'elle n'est pas reprise. date_ref : seules les décisions prises à cette date."""
    atteint = None
    for e in etapes:
        statut = e['statut']
        if valide:
            ok = statut == 'validee' and (date_ref is None or (e['valide_le'] and timezone.localtime(e['valide_le']).date() <= date_ref))
        else:
            quand = e['date_fin_reelle'] or (timezone.localtime(e['declare_le']).date() if e['declare_le'] else None)
            ok = statut in STATUTS_DECLARES_ETAPE and (date_ref is None or (quand is not None and quand <= date_ref))
        if not ok:
            break
        atteint = max(atteint or Decimal('0'), Decimal(str(e['progression_prevue'])))
    return atteint


_CHAMPS_CHAINE = ('operation_id', 'statut', 'progression_prevue', 'date_fin_reelle', 'declare_le', 'valide_le')


def niveau_etapes(operation_id, valide=False, date_ref=None):
    """Niveau (0–100) atteint par les étapes d'une opération, None si elle n'a pas d'étape réalisée."""
    try:
        etapes = list(EtapeOperation.objects.filter(operation_id=operation_id).order_by('ordre', 'date_fin_prevue', 'id').values(*_CHAMPS_CHAINE))
    except Exception:                                   # table pas encore migrée
        return None
    return _chaine_etapes(etapes, valide, date_ref)


def niveaux_etapes_institution(institution, valide=False, date_ref=None):
    """{operation_id: niveau} pour toutes les opérations par étapes de l'institution (1 requête)."""
    try:
        lignes = list(EtapeOperation.objects.filter(operation__m_institution=institution)
                      .order_by('operation_id', 'ordre', 'date_fin_prevue', 'id').values(*_CHAMPS_CHAINE))
    except Exception:
        return {}
    par_op = {}
    for e in lignes:
        par_op.setdefault(e['operation_id'], []).append(e)
    res = {}
    for oid, etapes in par_op.items():
        n = _chaine_etapes(etapes, valide, date_ref)
        if n is not None:
            res[oid] = n
    return res


def propager_avancement(operation, valide=False):
    """
    Même logique que la soumission d'une opération (save_rapport / valid_rapport), à partir des jalons :
      opération      : resultat = pondération × niveau / 100      (niveau = dernier réalisé des jalons)
      tâche          : resultat = somme des résultats de ses opérations
      niveau parent  : resultat = Σ (resultat enfant × pondération enfant / 100), jusqu'au sommet
      institution    : process (ou process_valid) = Σ sur les entités du niveau le plus haut (m_hierachie = 0)
    Déclaré → resultat_niveau_execution et Institution.process ; validé → *_valide et Institution.process_valid.
    """
    D = lambda x: Decimal(str(x or 0))
    deux = lambda x: D(x).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)        # tous les champs : 2 décimales
    champ = 'resultat_niveau_execution_valide' if valide else 'resultat_niveau_execution'
    champ_niveau = 'niveau_execution_valide' if valide else 'niveau_execution'
    champ_inst = 'process_valid' if valide else 'process'
    institution = operation.m_institution

    # 1. opération
    niveau = _niveau_operation(operation, valide)
    setattr(operation, champ_niveau, deux(niveau))                                  # DecimalField(6,2) depuis la migration
    setattr(operation, champ, deux(D(operation.ponderation) * niveau / 100))
    operation.save(update_fields=[champ_niveau, champ])

    # 2. tâche, puis chaque niveau parent jusqu'au sommet
    def sommet(entite):
        """Si l'entité est au niveau le plus haut de l'institution : recalcul de l'institution."""
        if institution is None or not entite.m_type_entity_id:
            return
        if InsitutionEntities.objects.filter(m_institution=institution, m_entity_type_id=entite.m_type_entity_id, m_hierachie=0).exists():
            entites = Entity.objects.filter(m_type_entity_id=entite.m_type_entity_id)
            total = sum((D(getattr(e, champ)) * D(e.ponderation) / 100 for e in entites), Decimal(0))
            setattr(institution, champ_inst, min(deux(total), Decimal('999.99')) if champ_inst == 'process' else total)
            institution.save(update_fields=[champ_inst])

    vus = set()
    def remonter(entite):
        if entite is None or entite.pk in vus:
            return
        vus.add(entite.pk)
        sommet(entite)
        for rel in EntityHierachie.objects.filter(m_sub_entity_id=entite.pk).select_related('m_sup_entity'):
            parent = rel.m_sup_entity
            if parent is None:
                continue
            enfants = [r.m_sub_entity for r in EntityHierachie.objects.filter(m_sup_entity=parent).select_related('m_sub_entity') if r.m_sub_entity]
            setattr(parent, champ, deux(sum((D(getattr(e, champ)) * D(e.ponderation) / 100 for e in enfants), Decimal(0))))
            parent.save(update_fields=[champ])
            remonter(parent)

    tache = operation.tache
    if tache is not None:
        total = sum((D(getattr(op, champ)) for op in Operation.objects.filter(tache=tache)), Decimal(0))
        setattr(tache, champ, deux(total))
        tache.save(update_fields=[champ])
        remonter(tache)


# ---------------------------------------------------------------------------------------------------
#  Moteur d'avancement de l'institution — calcul COMPLET, en mémoire (aucune écriture)
#  Utilisé par : recalculer_institution (commande manage.py + action admin) et l'accueil par période.
#  Même règles que propager_avancement (opération → tâche → niveaux → institution).
# ---------------------------------------------------------------------------------------------------

def _deux(x):
    return Decimal(str(x or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _champs_operation():
    return {f.name for f in Operation._meta.get_fields()}


def _date_soumission(o):
    """Date à laquelle l'avancement a été déclaré : date de réalisation saisie, sinon date du rapport, sinon échéance."""
    return o.get('date_realisation') or _jour(o.get('date_rapported')) or o.get('date_echeance')


def _date_validation(o):
    """Date de validation (champ date_validation, posé par valid_rapport) ; pour les anciennes données, la soumission."""
    return _jour(o.get('date_validation')) or _date_soumission(o)


# ---------------------------------------------------------------------------------------------------
#  HISTORIQUE (table HistoricRACI) : chaque soumission, validation, rejet d'opération ET chaque action sur ses jalons
#  est datée, avec les taux et montants du moment. C'est ce journal qui permet de revoir les chiffres « à une date ».
# ---------------------------------------------------------------------------------------------------

ACTIONS_OPERATION = ('soumission', 'validation', 'rejet', 'renvoi')
LIBELLES_ACTION = {
    'soumission': "Rapport soumis", 'validation': "Rapport validé", 'rejet': "Rapport invalidé", 'renvoi': "Rapport renvoyé",
    'jalons_acheves': "Jalons achevés automatiquement à la soumission", 'jalons_valides': "Jalons validés avec l'opération",
    'jalons_restaures': "Jalons remis dans leur état d'avant la soumission",
    'jalon_declare': "Réalisé déclaré sur un jalon", 'jalon_valide': "Réalisé de jalon validé", 'jalon_rejete': "Réalisé de jalon rejeté",
    'etape_declaree': "Étape déclarée réalisée", 'etape_validee': "Étape validée", 'etape_rejetee': "Étape rejetée",
    'etape_rouverte': "Étape rouverte",
}


def _champs_historique():
    return {f.name for f in HistoricRACI._meta.get_fields()}


def historiser(operation, action, personnel=None, commentaire='', role=None, **valeurs):
    """Ajoute une ligne datée à HistoricRACI. Les champs ajoutés par la migration (action, date_action, taux, montants,
    jalon, etat_jalons…) ne sont remplis que s'ils existent : avant la migration, l'historique reste celui d'aujourd'hui."""
    champs = _champs_historique()
    donnees = {'m_operation': operation, 'm_commentaire': commentaire or LIBELLES_ACTION.get(action, action),
               'm_role': role or getattr(personnel, 'nom', None) or '', 'etat_transaction': False}
    if 'institution' in champs:
        donnees['institution'] = operation.m_institution
    if 'mail' in champs and getattr(personnel, 'mail', None):
        donnees['mail'] = personnel.mail
    extra = dict(action=action, date_action=timezone.now(), personnel=personnel, **valeurs)
    donnees.update({k: v for k, v in extra.items() if k in champs})
    return HistoricRACI.objects.create(**donnees)


_CHAMPS_JALON = ('taux_realise', 'date_constat', 'commentaire', 'statut_validation', 'saisi_par_id', 'date_saisie',
                 'valide_par_id', 'date_validation', 'motif_rejet')


def _photo_jalon(j):
    photo = {'id': j.id}
    for c in _CHAMPS_JALON:
        v = getattr(j, c)
        photo[c] = (str(v) if isinstance(v, Decimal) else v.isoformat() if hasattr(v, 'isoformat') else v)
    return photo


def achever_jalons(operation, personnel=None):
    """Soumission de l'opération : ses jalons actifs non validés sont déclarés réalisés à leur taux prévu (en attente de
    validation). Leur état d'avant est photographié dans l'historique pour pouvoir être rétabli en cas de rejet."""
    # Sans les champs d'historique (migration pas encore faite), on ne touche à rien : la photo ne pourrait pas être
    # gardée, et un rejet ne saurait pas remettre les jalons comme avant.
    if not {'action', 'date_action', 'etat_jalons'} <= _champs_historique():
        return 0
    jalons = list(JalonOperation.objects.filter(operation=operation, actif=True).order_by('date_delais', 'ordre', 'id'))
    if not jalons:
        return 0
    photo = [_photo_jalon(j) for j in jalons]
    auj, maintenant, n = timezone.localdate(), timezone.now(), 0
    constat = _jour(operation.date_realisation) or auj
    for k, j in enumerate(jalons):
        if j.statut_validation == JalonOperation.VALIDE and j.taux_realise is not None:
            continue
        j.taux_realise = j.taux_planifiee if j.taux_planifiee is not None else (Decimal('100') if k == len(jalons) - 1 else Decimal('0'))
        j.date_constat = min(constat, auj)
        j.statut_validation = JalonOperation.EN_ATTENTE
        j.saisi_par = personnel
        j.date_saisie = maintenant
        j.motif_rejet = ''
        j.commentaire = (j.commentaire + '\n' if j.commentaire else '') + "Achevé automatiquement à la soumission de l'opération."
        j.save()
        n += 1
    historiser(operation, 'jalons_acheves', personnel, etat_jalons=photo,
               commentaire=f"{n} jalon{'s' if n > 1 else ''} achevé{'s' if n > 1 else ''} automatiquement à la soumission")
    return n


def valider_jalons_operation(operation, personnel=None):
    """Validation de l'opération : les jalons achevés à la soumission (en attente) sont validés avec elle."""
    n = (JalonOperation.objects.filter(operation=operation, actif=True, taux_realise__isnull=False,
                                       statut_validation=JalonOperation.EN_ATTENTE)
         .update(statut_validation=JalonOperation.VALIDE, valide_par=personnel, date_validation=timezone.now()))
    if n:
        historiser(operation, 'jalons_valides', personnel, commentaire=f"{n} jalon{'s' if n > 1 else ''} validé{'s' if n > 1 else ''} avec l'opération")
    return n


def restaurer_jalons(operation, personnel=None):
    """Rejet ou renvoi de l'opération : ses jalons reprennent exactement l'état photographié à la dernière soumission."""
    if not {'action', 'date_action', 'etat_jalons'} <= _champs_historique():
        return 0
    derniere = (HistoricRACI.objects.filter(m_operation=operation, action='jalons_acheves', etat_jalons__isnull=False)
                .order_by('-date_action', '-id').first())
    if derniere is None:
        return 0
    n = 0
    for photo in derniere.etat_jalons or []:
        j = JalonOperation.objects.filter(id=photo.get('id'), operation=operation).first()
        if j is None:
            continue
        j.taux_realise = Decimal(photo['taux_realise']) if photo.get('taux_realise') not in (None, '') else None
        j.date_constat = datetime.date.fromisoformat(photo['date_constat']) if photo.get('date_constat') else None
        j.commentaire = photo.get('commentaire') or ''
        j.statut_validation = photo.get('statut_validation') or JalonOperation.EN_ATTENTE
        j.saisi_par_id = photo.get('saisi_par_id')
        j.date_saisie = datetime.datetime.fromisoformat(photo['date_saisie']) if photo.get('date_saisie') else None
        j.valide_par_id = photo.get('valide_par_id')
        j.date_validation = datetime.datetime.fromisoformat(photo['date_validation']) if photo.get('date_validation') else None
        j.motif_rejet = photo.get('motif_rejet') or ''
        j.save()
        n += 1
    # la photo est consommée : un second rejet ne la réappliquera pas
    HistoricRACI.objects.filter(id=derniere.id).update(action='jalons_acheves_annules')
    historiser(operation, 'jalons_restaures', personnel, commentaire=f"{n} jalon{'s' if n > 1 else ''} remis dans leur état d'avant la soumission")
    return n


def apres_soumission_operation(operation, personnel=None, commentaire='', historique=None):
    """Appelé par save_rapport une fois l'opération enregistrée."""
    with db_transaction.atomic():
        n = achever_jalons(operation, personnel)
        valeurs = dict(taux_declare=operation.niveau_execution, montant_declare=operation.montant_declare)
        if historique is not None:                       # on enrichit la ligne que save_rapport vient d'écrire
            champs = _champs_historique()
            for k, v in dict(action='soumission', date_action=timezone.now(), personnel=personnel, **valeurs).items():
                if k in champs:
                    setattr(historique, k, v)
            historique.save()
        else:
            historiser(operation, 'soumission', personnel, commentaire, **valeurs)
        notif_meal.notifier('rapport_soumis', operation, acteur=personnel, extra={'commentaire': commentaire},
                            cle=f"rapport_soumis:{operation.id}:{timezone.now():%Y%m%d%H%M%S}")
    return n


def apres_validation_operation(operation, personnel=None, commentaire=''):
    with db_transaction.atomic():
        historiser(operation, 'validation', personnel, commentaire, role=getattr(operation.accountable, 'nom', None),
                   taux_valide=Decimal(str(operation.niveau_execution_valide or 0)), montant_valide=Decimal(str(operation.montant_valide or 0)))
        notif_meal.notifier('rapport_valide', operation, acteur=personnel, extra={'commentaire': commentaire},
                            cle=f"rapport_valide:{operation.id}:{timezone.now():%Y%m%d%H%M%S}")
        return valider_jalons_operation(operation, personnel)


def apres_rejet_operation(operation, personnel=None, commentaire='', action='rejet', role=None):
    with db_transaction.atomic():
        historiser(operation, action, personnel, commentaire, role=role)
        notif_meal.notifier('rapport_renvoye' if action == 'renvoi' else 'rapport_rejete', operation, acteur=personnel,
                            extra={'motif': commentaire or 'non précisé'}, cle=f"rapport_{action}:{operation.id}:{timezone.now():%Y%m%d%H%M%S}")
        return restaurer_jalons(operation, personnel)


def _rejouer(evenements):
    """Historique d'une opération (déjà limité à la date voulue) → (taux, montant) déclarés et validés à cette date."""
    attente = valide = None
    for e in evenements:
        if e['action'] == 'soumission':
            attente = (e['taux_declare'], e['montant_declare'])
        elif e['action'] == 'validation':
            valide, attente = (e['taux_valide'], e['montant_valide']), None
        elif e['action'] == 'rejet':                       # in_valid_rapport : le validé aussi est retiré
            attente = valide = None
        elif e['action'] == 'renvoi':
            attente = None
    zero = (Decimal('0'), Decimal('0'))
    D = lambda t: (Decimal(str(t[0] or 0)), Decimal(str(t[1] or 0)))
    return (D(attente) if attente else (D(valide) if valide else zero)), (D(valide) if valide else zero)


def evenements_operations(institution, date_ref):
    """{operation_id: [évènements ≤ date_ref, dans l'ordre]} ; vide tant que la migration de HistoricRACI n'est pas faite."""
    champs = _champs_historique()
    if not {'action', 'date_action', 'taux_declare', 'taux_valide', 'montant_declare', 'montant_valide'} <= champs:
        return {}, set()
    base = HistoricRACI.objects.filter(m_operation__m_institution=institution, action__in=ACTIONS_OPERATION, date_action__isnull=False)
    avec_histo = set(base.values_list('m_operation_id', flat=True))
    ev = {}
    fin = datetime.datetime.combine(date_ref, datetime.time.max)
    if timezone.is_naive(fin) and getattr(settings, 'USE_TZ', False):
        fin = timezone.make_aware(fin)
    for e in (base.filter(date_action__lte=fin).order_by('date_action', 'id')
              .values('m_operation_id', 'action', 'taux_declare', 'taux_valide', 'montant_declare', 'montant_valide')):
        ev.setdefault(e['m_operation_id'], []).append(e)
    return ev, avec_histo


def etats_operations(institution, date_ref):
    """État de chaque opération à une date : '0' à faire, '1' soumise, '2' validée — rejoué depuis l'historique
    (à défaut, déduit des dates de soumission / validation enregistrées)."""
    ev, avec_histo = evenements_operations(institution, date_ref)
    champs = _champs_operation()
    cols = ['id', 'etat', 'date_realisation', 'date_rapported', 'date_echeance'] + (['date_validation'] if 'date_validation' in champs else [])
    etats = {}
    for o in Operation.objects.filter(m_institution=institution).values(*cols):
        if o['id'] in avec_histo:
            e = '0'
            for x in ev.get(o['id'], []):
                e = {'soumission': '1', 'validation': '2', 'rejet': '0', 'renvoi': '0'}[x['action']]
        else:
            e = str(o['etat'] or '0')
            if e == '2' and (_date_validation(o) or date_ref) > date_ref:
                e = '1' if (_date_soumission(o) or date_ref) <= date_ref else '0'
            if e == '1' and (_date_soumission(o) or date_ref) > date_ref:
                e = '0'
        etats[o['id']] = e
    return etats


def restreindre_a_la_vue(request, institution, qs, statut=None, en_retard=False, base=None):
    """Listes ouvertes depuis les chiffres de l'accueil : même période et même état à la date que les chiffres.
    Sans période ni date choisie, la liste est rendue telle quelle."""
    if institution is None:
        return qs
    p = periode_accueil(request, institution)
    d = None if p else date_observee(request, institution)
    if p is None and d is None:
        return qs
    if base is not None:                 # l'état « aujourd'hui » ne compte plus : on repart de toutes les opérations
        qs = base
    auj = timezone.localdate()
    if p is not None:
        qs = qs.filter(_q_periode(p)); fin = _jour(p.date_fin); date_ref = min(fin, auj) if fin else auj
    else:
        date_ref = min(d, auj); qs = qs.filter(Q(date_debut__lte=date_ref) | Q(date_debut__isnull=True))
    if statut is not None or en_retard:
        etats = etats_operations(institution, date_ref)
        voulu = '0' if en_retard else str(statut)
        ids = [i for i, e in etats.items() if e == voulu]
        qs = qs.filter(id__in=ids)
        if en_retard:
            qs = qs.filter(date_echeance__lt=date_ref)
    return qs


def calculer_avancement(institution, valide=True, date_ref=None):
    """
    Avancement COMPLET de l'institution — physique ET financier — à une date (date_ref) ou à ce jour (None). Rien n'est écrit.

    Physique, par opération :
      • suivie par jalons (au moins un réalisé saisi sur ses jalons) : dernier réalisé (validé, ou déclaré+validé)
        constaté au plus tard à date_ref ; un jalon rejeté ne compte pas ;
      • SANS jalons — circuit des opérations (save_rapport → valid_rapport) :
          déclaré = niveau_execution, compté si la soumission (date_realisation / date_rapported) est ≤ date_ref ;
          validé  = niveau validé de l'opération (état 2), sinon le dernier validé encore enregistré
                    (resultat_niveau_execution_valide), compté si la validation (date_validation) est ≤ date_ref.
      • résultat = pondération × niveau / 100 ; tâche = Σ opérations ; parent = Σ enfant × pondération / 100 ; institution = Σ sommets.
    Financier (mêmes dates) : montant déclaré / validé de chaque opération ; tâche = Σ montants, taux = Σ / Σ planifié des opérations ;
      parent = Σ montants des enfants, taux = Σ / Σ montant planifié des enfants ; institution = Σ sommets.
    """
    D = lambda x: Decimal(str(x or 0))
    champs = _champs_operation()
    colonnes = ['id', 'tache_id', 'ponderation', 'etat', 'niveau_execution', 'niveau_execution_valide',
                'resultat_niveau_execution_valide', 'date_realisation', 'date_rapported', 'date_echeance',
                'montant_declare', 'montant_valide', 'montant_total_source_financement']
    if 'date_validation' in champs:
        colonnes.append('date_validation')
    garder = lambda c: c in champs or (c.endswith('_id') and c[:-3] in champs)          # « tache_id » = champ « tache »
    ops = list(Operation.objects.filter(m_institution=institution).values(*[c for c in colonnes if garder(c)]))

    statuts = [JalonOperation.VALIDE] if valide else [JalonOperation.EN_ATTENTE, JalonOperation.VALIDE]
    jalons = JalonOperation.objects.filter(operation__m_institution=institution, actif=True, taux_realise__isnull=False,
                                           statut_validation__in=statuts)
    if date_ref is not None:
        jalons = jalons.filter(date_constat__lte=date_ref)
    dernier = {}
    for oid, taux in (jalons.order_by('operation_id', '-date_constat', '-date_saisie', '-id')
                      .values_list('operation_id', 'taux_realise')):
        dernier.setdefault(oid, taux)
    suivies = set(JalonOperation.objects.filter(operation__m_institution=institution, taux_realise__isnull=False)
                  .values_list('operation_id', flat=True))
    # ← ajout : opérations détaillées par étapes (mêmes règles que propager_avancement, à la date voulue)
    for oid, n in niveaux_etapes_institution(institution, valide, date_ref).items():
        dernier[oid] = max(Decimal(str(dernier.get(oid) or 0)), n)
    try:
        suivies |= set(EtapeOperation.objects.filter(operation__m_institution=institution, statut__in=STATUTS_DECLARES_ETAPE)
                       .values_list('operation_id', flat=True))
    except Exception:
        pass

    a_date = lambda d: date_ref is None or d is None or d <= date_ref
    ev, avec_histo = evenements_operations(institution, date_ref) if date_ref is not None else ({}, set())
    res_ops, fin_ops, par_tache, fin_tache = {}, {}, {}, {}
    for o in ops:
        pond = D(o.get('ponderation'))
        valide_op = str(o.get('etat')) == '2'
        soumise = str(o.get('etat')) in ('1', '2')
        rejoue = None
        if o['id'] in avec_histo:                                  # historique daté : on rejoue jusqu'à la date
            dec, val = _rejouer(ev.get(o['id'], []))
            if dec != (0, 0) or val != (0, 0) or o['id'] not in suivies:
                rejoue = val if valide else dec
        if rejoue is not None:
            niveau, montant = rejoue
        elif o['id'] in suivies and not (date_ref is None and soumise):
            # circuit des jalons ; une opération SOUMISE passe par son propre rapport (ses jalons achevés ne comptent pas en double)
            niveau = D(dernier.get(o['id']))
            montant = (D(o.get('montant_valide')) if a_date(_date_validation(o)) else Decimal('0')) if valide \
                else (D(o.get('montant_declare')) if a_date(_date_soumission(o)) else Decimal('0'))
        else:                                                      # circuit des opérations, sans historique daté
            if valide:
                if valide_op:
                    niveau = D(o.get('niveau_execution_valide'))
                else:                                              # re-soumise après une validation : le validé d'avant reste
                    rv = D(o.get('resultat_niveau_execution_valide'))
                    niveau = (rv * 100 / pond) if pond and rv else Decimal('0')
                if not a_date(_date_validation(o)):
                    niveau = Decimal('0')
                montant = D(o.get('montant_valide')) if a_date(_date_validation(o)) else Decimal('0')
            else:
                niveau = D(o.get('niveau_execution')) if a_date(_date_soumission(o)) else Decimal('0')
                montant = D(o.get('montant_declare')) if a_date(_date_soumission(o)) else Decimal('0')
        resultat = _deux(pond * niveau / 100)
        res_ops[o['id']] = (_deux(niveau), resultat)
        planifie = D(o.get('montant_total_source_financement'))
        fin_ops[o['id']] = montant
        t = o.get('tache_id')
        if t:
            par_tache[t] = par_tache.get(t, Decimal('0')) + resultat
            m, p = fin_tache.get(t, (Decimal('0'), Decimal('0')))
            fin_tache[t] = (m + montant, p + planifie)

    niveaux = dict(InsitutionEntities.objects.filter(m_institution=institution, m_entity_type__isnull=False)
                   .values_list('m_entity_type_id', 'm_hierachie'))
    entites = {e['id']: e for e in Entity.objects.filter(m_type_entity_id__in=list(niveaux))
               .values('id', 'ponderation', 'm_type_entity_id', 'montant_planifiee')}
    enfants = {}
    for sup, sub in (EntityHierachie.objects.filter(m_sup_entity_id__in=list(entites), m_sub_entity__isnull=False)
                     .values_list('m_sup_entity_id', 'm_sub_entity_id')):
        enfants.setdefault(sup, []).append(sub)
    manquants = {c for cs in enfants.values() for c in cs} - set(entites)
    for e in Entity.objects.filter(id__in=manquants).values('id', 'ponderation', 'm_type_entity_id', 'montant_planifiee'):
        entites[e['id']] = e

    memo, memo_f = {}, {}
    def valeur(eid, pile=()):
        """(physique, montant, taux financier) de l'entité."""
        if eid in memo:
            return memo[eid], memo_f[eid]
        if eid in pile:
            return Decimal('0'), (Decimal('0'), Decimal('0'))
        if enfants.get(eid):
            phys, mont, plan = Decimal('0'), Decimal('0'), Decimal('0')
            for c in enfants[eid]:
                pc, (mc, _) = valeur(c, pile + (eid,))
                phys += pc * D(entites.get(c, {}).get('ponderation')) / 100
                mont += mc
                plan += D(entites.get(c, {}).get('montant_planifiee'))
            v = _deux(phys)
            f = (mont, (mont / plan) if plan else Decimal('0'))
        else:
            v = _deux(par_tache.get(eid, 0))
            m, p = fin_tache.get(eid, (Decimal('0'), Decimal('0')))
            f = (m, (m / p) if p else Decimal('0'))
        memo[eid], memo_f[eid] = v, f
        return v, f
    for eid in entites:
        valeur(eid)
    sommets = [eid for eid, e in entites.items() if niveaux.get(e['m_type_entity_id']) == 0]
    total = sum((memo[eid] * D(entites[eid]['ponderation']) / 100 for eid in sommets), Decimal('0'))
    fin_m = sum((memo_f[eid][0] for eid in sommets), Decimal('0'))
    fin_p = sum((D(entites[eid]['montant_planifiee']) for eid in sommets), Decimal('0'))
    return {'operations': res_ops, 'entites': memo, 'total': total,
            'fin_operations': fin_ops, 'fin_entites': memo_f, 'fin_total': (fin_m, (fin_m / fin_p) if fin_p else Decimal('0'))}


def recalculer_institution(institution):
    """Remet d'aplomb TOUS les avancements enregistrés de l'institution — physique et financier, déclaré et validé —
    en une transaction. Filet de sécurité après une correction, une migration, ou des données anciennes."""
    avant = (institution.process, institution.process_valid)
    nb_ops = nb_ent = 0
    with db_transaction.atomic():
        for valide in (False, True):
            r = calculer_avancement(institution, valide=valide)
            if valide:
                c_niv, c_res, c_mont, c_taux = 'niveau_execution_valide', 'resultat_niveau_execution_valide', 'montant_valide', 'taux_financier_valide'
            else:
                c_niv, c_res, c_mont, c_taux = 'niveau_execution', 'resultat_niveau_execution', 'montant_declare', 'taux_financier'
            ops = []
            for oid, (niv, res) in r['operations'].items():
                o = Operation(id=oid); setattr(o, c_niv, niv); setattr(o, c_res, res); ops.append(o)
            Operation.objects.bulk_update(ops, [c_niv, c_res], batch_size=500)   # montants des opérations : saisis, jamais recalculés
            ents = []
            for eid, v in r['entites'].items():
                e = Entity(id=eid); setattr(e, c_res, v)
                m, t = r['fin_entites'][eid]; setattr(e, c_mont, m); setattr(e, c_taux, t); ents.append(e)
            Entity.objects.bulk_update(ents, [c_res, c_mont, c_taux], batch_size=500)
            m, t = r['fin_total']
            if valide:
                institution.process_valid, institution.montant_valide, institution.taux_financier_valide = r['total'], m, t
            else:
                institution.process = min(_deux(r['total']), Decimal('999.99'))
                institution.montant_declare, institution.taux_financier_declare = m, t
            nb_ops, nb_ent = len(ops), len(ents)
        # seuls les champs qui existent dans votre modèle Institution sont écrits (ex. pas de montant_valide)
        concrets = {f.name for f in Institution._meta.concrete_fields}
        institution.save(update_fields=[c for c in ('process', 'process_valid', 'montant_declare', 'montant_valide',
                                                    'taux_financier_declare', 'taux_financier_valide') if c in concrets])
    return {'operations': nb_ops, 'entites': nb_ent, 'avant': avant, 'apres': (institution.process, institution.process_valid)}


# ---------------------------------------------------------------------------------------------------
#  Accueil : indicateurs d'une période de l'institution (PeriodeOk)
# ---------------------------------------------------------------------------------------------------

def _q_periode(periode):
    """Opérations d'une période : rattachées à elle (periode_ok), ou sans période mais dont les dates la chevauchent."""
    q = Q(periode_ok=periode)
    debut, fin = _jour(periode.date_debut), _jour(periode.date_fin)
    if debut and fin:
        q |= Q(periode_ok__isnull=True, date_debut__lte=fin) & (Q(date_echeance__gte=debut) | Q(date_echeance__isnull=True))
    return q


def periodes_actives(institution):
    """Périodes ACTIVÉES pour l'institution — même règle que Institution.get_periodes_actif() :
    les PeriodeOk de la périodicité activée (default_period), qui chevauchent les dates du projet.
    Les PeriodeOk sont partagées (créées sans institution par add_periode) : on ne filtre donc PAS sur « institution ».
    S'ajoutent les périodes rattachées directement à l'institution, si vous en avez. Si les dates du projet
    ne sont pas renseignées, toutes les périodes de la périodicité activée sont proposées."""
    if institution is None:
        return PeriodeOk.objects.none()
    q = Q(institution=institution)
    if institution.default_period_id:
        actives = Q(periodicite_id=institution.default_period_id)
        if institution.date_debut and institution.date_fin:
            actives &= Q(date_debut__lte=institution.date_fin, date_fin__gte=institution.date_debut)
        q |= actives
    return PeriodeOk.objects.filter(q).distinct()


def periodes_institution(institution, aujourd_hui=None):
    """Périodes de l'institution, groupées par année (la plus récente d'abord), la période en cours repérée."""
    auj = aujourd_hui or timezone.localdate()
    annees = {}
    for p in periodes_actives(institution).order_by('date_debut', 'numero_ordre', 'id'):
        debut, fin = _jour(p.date_debut), _jour(p.date_fin)
        p.debut_j, p.fin_j = debut, fin
        p.en_cours = bool(debut and fin and debut <= auj <= fin)
        # pour la frise : passée / à venir, largeur = durée réelle, position d'aujourd'hui dans la période en cours
        p.passee = bool(fin and fin < auj)
        p.a_venir = bool(debut and debut > auj)
        p.jours = max(1, (fin - debut).days + 1) if debut and fin else 30
        p.auj_pct = f"{100 * ((auj - debut).days + .5) / p.jours:.1f}" if p.en_cours else ''
        p.auj_a_droite = bool(p.en_cours and (auj - debut).days / p.jours > .7)      # libellé à gauche du fil, pour ne pas déborder
        p.libelle = p.nicename or p.nom or (f"Période {p.numero_ordre}" if p.numero_ordre else f"Période {p.id}")
        annee = p.annee or (debut.year if debut else None)
        annees.setdefault(annee, []).append(p)
    # années de la plus récente à la plus ancienne ; dans l'année, ordre chronologique
    return [{'annee': a, 'periodes': annees[a], 'en_cours': any(p.en_cours for p in annees[a])}
            for a in sorted(annees, key=lambda a: (a is None, -(a or 0)))]


def periode_accueil(request, institution):
    """Période choisie sur l'accueil (mémorisée en session), ou None."""
    pid = request.session.get(f'periode_accueil_{institution.id}') if institution else None
    return periodes_actives(institution).filter(id=pid).first() if pid else None


def avancement_affiche(request, institution, valide=True):
    """Avancement à afficher (jauges /api/count_process/, /api/process_valid/) : recalculé à la fin de la période
    choisie sur l'accueil, sinon la valeur enregistrée sur l'institution."""
    p = periode_accueil(request, institution)
    if p is None:
        return (institution.process_valid if valide else institution.process) or Decimal('0')
    auj = timezone.localdate(); fin = _jour(p.date_fin)
    return calculer_avancement(institution, valide=valide, date_ref=min(fin, auj) if fin else auj)['total']


CLE_PERIODE = 'periode_obs'          # paramètre d'adresse : ?periode_obs=<id> | ?periode_obs=tout


def date_observee(request, institution):
    """Date libre choisie dans la capsule (« à une date précise »), ou None."""
    v = request.session.get(f'date_accueil_{institution.id}') if institution else None
    try:
        return datetime.date.fromisoformat(v) if v else None
    except (TypeError, ValueError):
        return None


def contexte_periode(request, institution, context):
    """Appelé par basis() : lit ?periode_obs=<id|tout> ou ?date_obs=AAAA-MM-JJ, mémorise le choix en session,
    et donne à TOUTES les pages ce que l'on regarde (capsule du haut, rappel sous la barre)."""
    if institution is None:
        return {}
    cle, cle_d = f'periode_accueil_{institution.id}', f'date_accueil_{institution.id}'
    demande, demande_d = request.GET.get(CLE_PERIODE), (request.GET.get('date_obs') or '').strip()
    if demande == 'tout':
        request.session.pop(cle, None); request.session.pop(cle_d, None)
    elif demande and demande.isdigit():
        request.session[cle] = int(demande); request.session.pop(cle_d, None)        # une période remplace une date libre
    elif demande_d:
        try:
            request.session[cle_d] = datetime.date.fromisoformat(demande_d).isoformat(); request.session.pop(cle, None)
        except ValueError:
            pass
    periode = periode_accueil(request, institution)
    if periode is None and request.session.get(cle):
        request.session.pop(cle, None)                 # période supprimée ou désactivée
    auj = timezone.localdate()
    date_libre = None if periode else date_observee(request, institution)
    groupes = periodes_institution(institution, auj)
    ordre = sorted((p for g in groupes for p in g['periodes']), key=lambda p: (p.debut_j or datetime.date.min, p.id))
    precedente = suivante = None
    if periode is not None:
        ids = [p.id for p in ordre]
        if periode.id in ids:
            k = ids.index(periode.id)
            precedente = ordre[k - 1] if k > 0 else None
            suivante = ordre[k + 1] if k + 1 < len(ordre) else None
    elif ordre:                                         # « aujourd'hui » ou date libre : la période juste avant sert d'entrée
        repere = date_libre or auj
        avant = [p for p in ordre if p.fin_j and p.fin_j < repere]
        precedente = avant[-1] if avant else None
    fin = _jour(periode.date_fin) if periode else None
    if periode:
        date_ref = min(fin, auj) if fin else auj
    else:
        date_ref = min(date_libre, auj) if date_libre else auj
    return {
        'periode_choisie': periode,
        'date_observee': date_libre,
        'periode_en_cours': next((p for p in ordre if p.en_cours), None),
        # tampon dateur (barre du haut) : périodes activées, dans l'ordre chronologique
        'periodes_json': [{'id': p.id, 'lib': p.libelle, 'an': (p.annee or (p.debut_j.year if p.debut_j else None)),
                           'du': p.debut_j.strftime('%d/%m/%Y') if p.debut_j else '', 'au': p.fin_j.strftime('%d/%m/%Y') if p.fin_j else '',
                           'cours': p.en_cours, 'avenir': p.a_venir} for p in ordre],
        'vue_passee': bool(periode or date_libre),
        'periodes_accueil': groupes,
        'periode_precedente': precedente,
        'periode_suivante': suivante,
        'date_reference': date_ref,
        'aujourdhui_iso': auj.isoformat(),
        'peut_recalculer': _est_admin(request, context),
        'pouls_periode': _pouls_periode(periode, ordre, date_ref),      # ← ajout : barre du haut, « course contre le temps »
        'periodes_diag': _diagnostic_periodes(institution, ordre),     # ← ajout : pourquoi la fenêtre des dates montre peu de périodes
    }


def _diagnostic_periodes(institution, ordre):
    """Explique ce qui limite les périodes proposées dans la fenêtre des dates (périodicité, dates du projet)."""
    if institution is None:
        return None
    periodicite = getattr(institution, 'default_period', None)
    total = PeriodeOk.objects.filter(periodicite=periodicite).count() if periodicite else 0
    return {'nb': len(ordre), 'periodicite': str(periodicite) if periodicite else '',
            'debut': _jour(institution.date_debut), 'fin': _jour(institution.date_fin),
            'hors_projet': max(total - len([p for p in ordre if getattr(p, 'periodicite_id', None) == getattr(periodicite, 'id', -1)]), 0)}


def _pouls_periode(periode, ordre, date_ref):
    """Part du temps écoulé dans la période regardée (choisie, sinon en cours) à la date des chiffres."""
    p = None
    if periode is not None:
        p = next((x for x in ordre if x.id == periode.id), None)
    if p is None:
        p = next((x for x in ordre if getattr(x, 'en_cours', False)), None)
    if p is None or not p.debut_j or not p.fin_j or p.fin_j < p.debut_j:
        return None
    total = (p.fin_j - p.debut_j).days + 1
    ecoule = min(max((date_ref - p.debut_j).days + 1, 0), total)
    return {'libelle': p.libelle, 'du': p.debut_j, 'au': p.fin_j, 'temps_pct': round(100 * ecoule / total, 1),
            'jours_restants': max((p.fin_j - date_ref).days, 0), 'jours_total': total}


def resultats_periode(request, institution):
    """Avancement complet de l'institution à la date de la période observée (déclaré + validé), calculé UNE fois
    par requête. None si l'on regarde « aujourd'hui » (les valeurs enregistrées sont alors les bonnes)."""
    if institution is None:
        return None
    p = periode_accueil(request, institution)
    auj = timezone.localdate()
    if p is not None:
        fin = _jour(p.date_fin); date_ref = min(fin, auj) if fin else auj
    else:
        d = date_observee(request, institution)
        if d is None:
            return None
        date_ref = min(d, auj)
    cache = getattr(request, '_avancement_periode', None)
    if cache and cache[0] == date_ref:
        return cache[1]
    r = {'valide': calculer_avancement(institution, valide=True, date_ref=date_ref),
         'declare': calculer_avancement(institution, valide=False, date_ref=date_ref), 'date_ref': date_ref, 'periode': p}
    request._avancement_periode = (date_ref, r)
    return r


def entites_chaine(request, institution):
    """Niveaux de l'institution pour la CHAÎNE DE RÉSULTATS : chaque niveau porte .lignes_chaine (ses entités),
    déjà recalculées à la date de la période observée. Le gabarit lit enti.lignes_chaine (repli : enti.m_entity_type.lines)."""
    niveaux = list(institution.get_entities())
    r = resultats_periode(request, institution)
    for n in niveaux:
        lignes = list(n.m_entity_type.lines()) if n.m_entity_type_id else []
        if r is not None:
            appliquer_periode(lignes, r)
        n.lignes_chaine = lignes
    return niveaux


def appliquer_periode(objets, r, sous_elements=False):
    """Remplace EN MÉMOIRE (jamais enregistré) l'avancement des entités / opérations affichées par celui de la période.
    sous_elements=True : idem pour leurs sous-éléments (entity.sub_entities dans les gabarits)."""
    zero = (Decimal('0'), Decimal('0'))
    for o in objets:
        if o is None:
            continue
        if isinstance(o, Operation):
            o.niveau_execution_valide, o.resultat_niveau_execution_valide = r['valide']['operations'].get(o.id, zero)
            o.niveau_execution, o.resultat_niveau_execution = r['declare']['operations'].get(o.id, zero)
            o.montant_valide = r['valide']['fin_operations'].get(o.id, Decimal('0'))
            o.montant_declare = r['declare']['fin_operations'].get(o.id, Decimal('0'))
        else:
            o.resultat_niveau_execution_valide = r['valide']['entites'].get(o.id, Decimal('0'))
            o.resultat_niveau_execution = r['declare']['entites'].get(o.id, Decimal('0'))
            o.montant_valide, o.taux_financier_valide = r['valide']['fin_entites'].get(o.id, zero)
            o.montant_declare, o.taux_financier = r['declare']['fin_entites'].get(o.id, zero)
        o.periode_recalculee = True
        if sous_elements and hasattr(o, 'sub_entities') and callable(o.sub_entities):
            subs = appliquer_periode(list(o.sub_entities()), r)
            o.sub_entities = (lambda s=subs: s)          # le gabarit appelle entity.sub_entities : il reçoit la liste recalculée
    return objets


def indicateurs_periode(institution, periode=None, aujourd_hui=None, date_obs=None):
    """
    Chiffres du bandeau de l'accueil.
      Sans période : tout l'historique, avancement = valeurs enregistrées (process / process_valid).
      Avec période : opérations de la période ; « en retard » apprécié à la fin de la période (ou aujourd'hui si elle court
      encore) ; avancement RECALCULÉ à cette date avec calculer_avancement (rien n'est enregistré).
    """
    auj = aujourd_hui or timezone.localdate()
    ops = Operation.objects.filter(m_institution=institution)
    date_ref = auj
    if periode is not None:
        ops = ops.filter(_q_periode(periode))
        fin = _jour(periode.date_fin)
        date_ref = min(fin, auj) if fin else auj
    elif date_obs is not None:                        # à une date précise : les opérations déjà commencées à cette date
        date_ref = min(date_obs, auj)
        ops = ops.filter(Q(date_debut__lte=date_ref) | Q(date_debut__isnull=True))
    if periode is None and date_obs is None:
        chiffres = {
            'planified': ops.count(),
            'declared': ops.filter(etat=1).count(),
            'valited': ops.filter(etat=2).count(),
            'urgent': ops.filter(etat=0, date_echeance__lt=date_ref).count(),
            'archive': ops.filter(etat='2', is_deleted=True).count(),
        }
    else:                                  # état de chaque opération À LA DATE (rejoué depuis l'historique), comme les listes
        etats = etats_operations(institution, date_ref)
        lignes = list(ops.values('id', 'date_echeance', 'is_deleted'))
        a = lambda o, e: etats.get(o['id']) == e
        chiffres = {
            'planified': len(lignes),
            'declared': sum(1 for o in lignes if a(o, '1')),
            'valited': sum(1 for o in lignes if a(o, '2') and not o['is_deleted']),
            'urgent': sum(1 for o in lignes if a(o, '0') and o['date_echeance'] and o['date_echeance'] < date_ref),
            'archive': sum(1 for o in lignes if a(o, '2') and o['is_deleted']),
        }
    chiffres['operations_delay'] = chiffres['urgent']
    if periode is None and date_obs is None:
        chiffres['avancement_index'] = institution.process_valid or Decimal('0')
        chiffres['avancement_declare_index'] = institution.process or Decimal('0')
    else:
        chiffres['avancement_index'] = calculer_avancement(institution, valide=True, date_ref=date_ref)['total']
        chiffres['avancement_declare_index'] = calculer_avancement(institution, valide=False, date_ref=date_ref)['total']
    chiffres['avancement_index_css'] = f"{max(0, min(100, float(chiffres['avancement_index']))):.2f}"
    chiffres['date_reference'] = date_ref
    return chiffres


@login_required(login_url='/log_account')
@require_POST
def recalculer_avancement_vue(request):
    """Bouton « Recalculer » de l'accueil (administrateur) : remet d'aplomb l'avancement enregistré de l'institution."""
    context = basis(request)
    institution = context.get('actual_institution')
    retour = request.META.get('HTTP_REFERER', '/')
    if not institution or not _est_admin(request, context):
        return _repondre(request, False, "Seul un administrateur de l'institution peut lancer le recalcul.", retour)
    r = recalculer_institution(institution)
    return _repondre(request, True, f"Avancement recalculé : {r['operations']} opérations, {r['entites']} entités. "
                                    f"Validé {r['avant'][1]:.2f} % → {r['apres'][1]:.2f} %.", retour)


def _repondre(request, ok, message, retour, **extra):
    """Réponse JSON pour le tiroir des jalons (requête AJAX), sinon message + retour à la page d'origine."""
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'ok': ok, 'message': message, **extra}, status=200 if ok else 400)
    (dj_messages.success if ok else dj_messages.error)(request, message)
    return redirect(retour)


def _non_realise(prefixe=''):
    """Jalon sans réalisé valable : jamais saisi, OU rejeté par l'approbateur (le chiffre rejeté ne compte plus nulle part).
    Sert à tous les compteurs « en retard / à faire » : un rejet fait redescendre le jalon dans la file à traiter."""
    return Q(**{prefixe + 'taux_realise__isnull': True}) | Q(**{prefixe + 'statut_validation': JalonOperation.REJETE})


def _verrouille(jalon):
    """Un jalon déclaré (réalisé saisi, en attente de décision) est verrouillé : plus aucune saisie possible.
    Il se rouvre seulement si l'approbateur le rejette."""
    return jalon.taux_realise is not None and jalon.statut_validation == JalonOperation.EN_ATTENTE


def _nom_jalon(jalon):
    return jalon.nom or (f"Jalon du {jalon.date_delais:%d/%m/%Y}" if jalon.date_delais else "Jalon sans nom")


def _journal(jalon, auteur, nature, texte='', taux=None):
    """Trace un échange sur le jalon (soumission, validation, rejet, commentaire) : l'historique du dossier."""
    return CommentaireJalon.objects.create(jalon=jalon, auteur=auteur, nature=nature, texte=(texte or '').strip(), taux=taux)


def _signaler(evenement, operation=None, jalon=None, acteur=None, repli=None, **k):
    """Notification par le moteur (réglages de l'institution). Tant que ses tables n'existent pas, l'ancien e-mail part."""
    if notif_meal.INSTALLE:
        notif_meal.notifier(evenement, operation, jalon=jalon, acteur=acteur, **k)
    elif repli is not None:
        repli()


def _notifier(personnes, sujet, lignes):
    """Mail d'alerte, envoyé APRÈS l'enregistrement (on_commit). Une panne de mail ne bloque jamais une décision."""
    adresses = sorted({p.mail for p in personnes if p is not None and getattr(p, 'mail', None)})
    if not adresses:
        return
    texte = "\n".join(lignes) + "\n\n— OperaPlus · suivi des jalons"
    def envoyer():
        try:
            EmailMultiAlternatives(sujet, texte, settings.DEFAULT_FROM_EMAIL, adresses).send(fail_silently=True)
        except Exception:                                            # pragma: no cover — le mail est un bonus
            logger.exception("Mail d'alerte jalon non envoyé")
    db_transaction.on_commit(envoyer)


def _historique(jalon_ids):
    """{jalon_id: [échanges du plus ancien au plus récent]} en une requête."""
    h = {}
    for c in (CommentaireJalon.objects.filter(jalon_id__in=jalon_ids).select_related('auteur').order_by('cree_le', 'id')):
        h.setdefault(c.jalon_id, []).append({
            'nature': c.nature, 'texte': c.texte, 'auteur': getattr(c.auteur, 'nom', None) or 'Système',
            'taux': float(c.taux) if c.taux is not None else None,
            'quand': timezone.localtime(c.cree_le).strftime('%d/%m/%Y à %H:%M') if c.cree_le else ''})
    return h


@login_required(login_url='/log_account')
@require_POST
def saisir_realise(request, id):
    """Le responsable (R) déclare l'avancement constaté d'un jalon. La saisie repart en validation."""
    from decimal import Decimal
    from .suivi_jalons import verifier_realise

    retour = request.META.get('HTTP_REFERER', '/')
    context, jalon = _jalon_de_l_institution(request, id)
    if jalon is None:
        return _repondre(request, False, "Jalon introuvable.", retour)

    personnel = getattr(request.user, 'personnel', None)
    responsables = {jalon.personnel_id, jalon.operation.personnel_id}
    if not (_est_admin(request, context) or (personnel and personnel.id in responsables)):
        return _repondre(request, False, "Seul le responsable de l'opération ou du jalon peut saisir le réalisé.", retour)
    if not jalon.actif:
        return _repondre(request, False, "Ce jalon appartient à un ancien plan : saisissez le réalisé sur le plan en cours.", retour)
    if jalon.statut_validation == JalonOperation.VALIDE and jalon.taux_realise is not None:
        return _repondre(request, False, "Ce réalisé est déjà validé : il ne peut plus être modifié.", retour)
    if _verrouille(jalon):
        return _repondre(request, False, "Ce jalon est déjà déclaré : il est verrouillé jusqu'à la décision du validateur.", retour)

    taux_str = (request.POST.get('taux_realise') or '').strip().replace(',', '.')
    date_str = (request.POST.get('date_constat') or '').strip()
    commentaire = (request.POST.get('commentaire') or '').strip()
    aujourd_hui = timezone.localdate()
    try:
        date_constat = datetime.datetime.strptime(date_str, '%Y-%m-%d').date() if date_str else aujourd_hui
    except ValueError:
        return _repondre(request, False, "Date du constat illisible.", retour)

    precedent = (JalonOperation.objects
                 .filter(operation=jalon.operation, statut_validation=JalonOperation.VALIDE, taux_realise__isnull=False)
                 .exclude(id=jalon.id).order_by('-date_constat', '-id')
                 .values_list('taux_realise', flat=True).first())
    erreurs = verifier_realise(taux_str, date_constat, aujourd_hui, debut=_jour(jalon.operation.date_debut),
                               realise_precedent=precedent, commentaire=commentaire)
    if erreurs:
        return _repondre(request, False, "Réalisé non enregistré : " + " ".join(erreurs), retour)

    jalon.taux_realise = Decimal(taux_str).quantize(Decimal('0.01'))
    jalon.date_constat = date_constat
    jalon.commentaire = commentaire
    if request.FILES.get('justificatif'):
        jalon.justificatif = request.FILES['justificatif']
    jalon.saisi_par = personnel
    jalon.date_saisie = timezone.now()
    jalon.statut_validation = JalonOperation.EN_ATTENTE       # toute nouvelle saisie repart en validation
    jalon.valide_par, jalon.date_validation, jalon.motif_rejet = None, None, ''
    with db_transaction.atomic():
        jalon.save()
        _journal(jalon, personnel, CommentaireJalon.SOUMISSION, commentaire, jalon.taux_realise)
        historiser(jalon.operation, 'jalon_declare', personnel, commentaire or f"Jalon « {_nom_jalon(jalon)} » déclaré",
                   jalon=jalon, taux_declare=jalon.taux_realise)
        propager_avancement(jalon.operation)              # opération → tâche → niveaux → Institution.process
        _signaler('jalon_declare', jalon.operation, jalon, personnel, extra={'commentaire': commentaire},
                  cle=f"jalon_declare:{jalon.id}:{timezone.now():%Y%m%d%H%M%S}", repli=lambda: _notifier([jalon.operation.accountable], f"⏳ Jalon à valider : « {jalon.operation.nom} »", [
            f"{getattr(personnel, 'nom', None) or 'Un responsable'} a déclaré {jalon.taux_realise.normalize():f} % "
            f"sur le jalon « {_nom_jalon(jalon)} » (prévu {(jalon.taux_planifiee or 0).normalize():f} %).",
            f"Commentaire : {commentaire}" if commentaire else "Aucun commentaire.",
            f"Examiner le dossier : /accountable/?examiner={jalon.operation_id}"]))
    return _repondre(request, True, f"Jalon soumis : {jalon.taux_realise.normalize():f} % déclaré, il attend la validation.", retour,
                     jalon={'id': jalon.id, 'realise': float(jalon.taux_realise), 'statut': jalon.statut_validation})


@login_required(login_url='/log_account')
@require_POST
def valider_jalon(request, id):
    """L'approbateur (A) valide ou rejette le réalisé déclaré sur un jalon, avec un commentaire.
    Rejet : motif obligatoire, le jalon se rouvre pour le responsable. Répond en JSON aux appels AJAX."""
    retour = request.META.get('HTTP_REFERER', '/')
    context, jalon = _jalon_de_l_institution(request, id)
    if jalon is None:
        return _repondre(request, False, "Jalon introuvable.", retour)

    personnel = getattr(request.user, 'personnel', None)
    admin = _est_admin(request, context)
    if not (admin or (personnel and personnel.id == jalon.operation.accountable_id)):
        return _repondre(request, False, "Seul l'approbateur de l'opération peut valider ce réalisé.", retour)
    if not admin and personnel and jalon.saisi_par_id == personnel.id:
        return _repondre(request, False, "Vous ne pouvez pas valider votre propre saisie.", retour)
    if not _verrouille(jalon):
        return _repondre(request, False, "Il n'y a pas de réalisé en attente de validation sur ce jalon.", retour)

    decision = request.POST.get('decision')
    motif = (request.POST.get('motif_rejet') or '').strip()
    commentaire = (request.POST.get('commentaire_validation') or '').strip()
    if decision not in (JalonOperation.VALIDE, JalonOperation.REJETE):
        return _repondre(request, False, "Choisissez « Valider » ou « Rejeter ».", retour)
    if decision == JalonOperation.REJETE and not motif:
        return _repondre(request, False, "Indiquez le motif du rejet : le responsable doit savoir quoi corriger.", retour)

    valide = decision == JalonOperation.VALIDE
    jalon.statut_validation = decision
    jalon.motif_rejet = '' if valide else motif
    jalon.valide_par = personnel
    jalon.date_validation = timezone.now()
    with db_transaction.atomic():
        jalon.save(update_fields=['statut_validation', 'motif_rejet', 'valide_par', 'date_validation', 'modifie_le'])
        historiser(jalon.operation, 'jalon_valide' if valide else 'jalon_rejete', personnel,
                   (commentaire if valide else motif) or f"Jalon « {_nom_jalon(jalon)} »", jalon=jalon,
                   taux_valide=jalon.taux_realise if valide else None, taux_declare=jalon.taux_realise)
        if valide:
            _journal(jalon, personnel, CommentaireJalon.VALIDATION, commentaire, jalon.taux_realise)
            propager_avancement(jalon.operation, valide=True)   # → resultat_niveau_execution_valide, Institution.process_valid
        else:
            _journal(jalon, personnel, CommentaireJalon.REJET, motif + (f"\n{commentaire}" if commentaire else ''), jalon.taux_realise)
            propager_avancement(jalon.operation)                # un rejet retire ce réalisé du déclaré
        _signaler('jalon_valide' if valide else 'jalon_rejete', jalon.operation, jalon, personnel,
                  extra={'motif': motif, 'commentaire': commentaire},
                  personnes=[p for p in {jalon.saisi_par or jalon.personnel or jalon.operation.personnel} if p is not None and p != personnel] or None,
                  repli=lambda: _notifier([jalon.saisi_par or jalon.personnel],
                  (f"✅ Jalon validé : « {jalon.operation.nom} »" if valide else f"↩️ Jalon à corriger : « {jalon.operation.nom} »"), [
                      f"Jalon « {_nom_jalon(jalon)} » : {jalon.taux_realise.normalize():f} % "
                      + ("validé." if valide else "rejeté."),
                      f"Motif : {motif}" if not valide else "",
                      f"Commentaire du validateur : {commentaire}" if commentaire else "",
                      f"Voir le jalon : /detail-gantt/{jalon.operation_id}/#plan-jalons"]))

    operation = jalon.operation
    operation.refresh_from_db(fields=['niveau_execution', 'niveau_execution_valide'])
    reste = JalonOperation.objects.filter(operation=operation, actif=True, taux_realise__isnull=False,
                                          statut_validation=JalonOperation.EN_ATTENTE).count()
    return _repondre(request, True, "Réalisé validé." if valide else "Réalisé rejeté : le responsable est invité à corriger.", retour,
                     jalon={'id': jalon.id, 'statut': decision}, reste=reste,
                     operation={'id': operation.id, 'declare': float(operation.niveau_execution or 0), 'valide': float(operation.niveau_execution_valide or 0)},
                     historique=_historique([jalon.id]).get(jalon.id, []))


@login_required(login_url='/log_account')
@require_POST
def commenter_jalon(request, id):
    """Fil d'échanges d'un jalon : le responsable, l'approbateur (ou l'admin) posent une question ou précisent."""
    retour = request.META.get('HTTP_REFERER', '/')
    context, jalon = _jalon_de_l_institution(request, id)
    if jalon is None:
        return _repondre(request, False, "Jalon introuvable.", retour)
    personnel = getattr(request.user, 'personnel', None)
    acteurs = {jalon.personnel_id, jalon.operation.personnel_id, jalon.operation.accountable_id} - {None}
    if not (_est_admin(request, context) or (personnel and personnel.id in acteurs)):
        return _repondre(request, False, "Seuls le responsable et l'approbateur de l'opération peuvent commenter ce jalon.", retour)
    texte = (request.POST.get('texte') or '').strip()
    if not texte:
        return _repondre(request, False, "Écrivez votre commentaire.", retour)
    if len(texte) > 2000:
        return _repondre(request, False, "Commentaire trop long (2 000 caractères au plus).", retour)
    with db_transaction.atomic():
        _journal(jalon, personnel, CommentaireJalon.COMMENTAIRE, texte)
        autres = [p for p in (jalon.saisi_par or jalon.personnel, jalon.operation.accountable) if p is not None and p != personnel]
        _signaler('jalon_commentaire', jalon.operation, jalon, personnel, extra={'commentaire': texte},
                  repli=lambda: _notifier(autres, f"💬 Nouveau commentaire sur un jalon de « {jalon.operation.nom} »",
                  [f"{getattr(personnel, 'nom', None) or 'Un administrateur'} : {texte}",
                   f"Jalon « {_nom_jalon(jalon)} » : /detail-gantt/{jalon.operation_id}/#plan-jalons"]))
    return _repondre(request, True, "Commentaire ajouté.", retour, historique=_historique([jalon.id]).get(jalon.id, []))


@login_required(login_url='/log_account')
def jalons_a_valider(request):
    """Les réalisés en attente de validation : ceux de mes opérations (approbateur), ou tous pour l'administrateur."""
    context = basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return redirect('/no_institution/')
    personnel = getattr(request.user, 'personnel', None)

    jalons = (JalonOperation.objects
              .filter(operation__m_institution=institution, actif=True, taux_realise__isnull=False,
                      statut_validation=JalonOperation.EN_ATTENTE)
              .select_related('operation', 'saisi_par', 'personnel')
              .order_by('date_delais', 'id'))
    if not _est_admin(request, context):
        jalons = jalons.filter(operation__accountable=personnel)
    if (request.GET.get('operation') or '').isdigit():
        jalons = jalons.filter(operation_id=int(request.GET['operation']))

    page = Paginator(jalons, 20).get_page(request.GET.get('page'))
    for j in page:
        j.pct_css = f'{float(j.taux_realise):.1f}'
        j.prevu_css = f'{float(j.taux_planifiee or 0):.1f}'
        j.ecart_prevu = (j.taux_realise - j.taux_planifiee) if j.taux_planifiee is not None else None
        j.est_ma_saisie = bool(personnel) and j.saisi_par_id == personnel.id and not _est_admin(request, context)
    context.update({'jalons': page, 'pages_o': page, 'nb_jalons': page.paginator.count, 'menu': 'aN'})
    return render(request, 'jalons_a_valider.html', context)


# ---------------------------------------------------------------------------------------------------
#  Retards et relances
# ---------------------------------------------------------------------------------------------------

@login_required(login_url='/log_account')
def DetailRetard(request):
    """Jalons dépassés sans réalisé saisi."""
    context = basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return no_institution(request)
    aujourd_hui = timezone.localdate()

    jalons = (JalonOperation.objects
              .filter(_non_realise(), operation__m_institution=institution, actif=True, date_delais__lt=aujourd_hui)
              .select_related('operation', 'operation__personnel', 'personnel')
              .order_by('date_delais', 'id'))
    page_obj = Paginator(jalons, 10).get_page(request.GET.get('page'))
    for j in page_obj:
        j.jours_de_retard = (aujourd_hui - j.date_delais).days
        j.responsable = j.personnel or j.operation.personnel
    context.update({'jalons': page_obj, 'page_obj': page_obj, 'nb_jalons': page_obj.paginator.count})
    return render(request, 'jalons_retard.html', context)


@login_required(login_url='/log_account')
@require_POST
def relancer_jalon(request, id):
    """Envoie au responsable un mail de relance pour un jalon dépassé sans saisie."""
    retour = request.META.get('HTTP_REFERER', '/')
    context, jalon = _jalon_de_l_institution(request, id)
    if jalon is None:
        dj_messages.error(request, "Jalon introuvable.")
        return redirect(retour)
    responsable = jalon.personnel or jalon.operation.personnel
    if responsable is None or not getattr(responsable, 'mail', None):
        dj_messages.error(request, "Ce jalon n'a pas de responsable avec une adresse mail.")
        return redirect(retour)

    jours = (timezone.localdate() - jalon.date_delais).days if jalon.date_delais else 0
    contenu = render_to_string('mails/send-relance.html', {
        'responsable': responsable.nom,
        'operation_nom': jalon.operation.nom,
        'jalon_nom': jalon.nom or f"jalon du {jalon.date_delais:%d/%m/%Y}",
        'jours_retard': jours,
        'date_debut': jalon.date_delais,
        'message_perso': (request.POST.get('message') or '').strip(),
        'site_url': "https://operaplus.org",
    })
    try:
        mail = EmailMultiAlternatives(f"🔔 Suivi : jalon en retard sur « {jalon.operation.nom} »", strip_tags(contenu),
                                      settings.DEFAULT_FROM_EMAIL, [responsable.mail])
        mail.attach_alternative(contenu, "text/html")
        mail.send()
    except Exception:
        logger.error("Relance du jalon %s impossible", jalon.id, exc_info=True)
        dj_messages.error(request, "La relance n'a pas pu être envoyée. Réessayez plus tard.")
        return redirect(retour)
    jalon.alerte_envoyee_le = timezone.now()
    jalon.save(update_fields=['alerte_envoyee_le', 'modifie_le'])
    dj_messages.success(request, f"Relance envoyée à {responsable.nom}.")
    return redirect(retour)


@login_required(login_url='/log_account')
def jalons_synthese(request):
    """
    JSON pour le « Radar des jalons » de l'accueil :
      stats   — chiffres de l'institution (tenus, en retard, à valider, à corriger, cette semaine)
      agenda  — les 14 prochains jours : jalons à échéance chaque jour
      alertes — ce qui demande une action à l'utilisateur (R : retards, rejets, échéances proches ; A : validations)
    """
    context = basis(request)
    institution = context.get('actual_institution')
    if not institution:
        return JsonResponse({'ok': False}, status=403)
    auj = timezone.localdate()
    personnel = getattr(request.user, 'personnel', None)
    admin = _est_admin(request, context)

    actifs = JalonOperation.objects.filter(operation__m_institution=institution, actif=True)
    echus = actifs.filter(date_delais__lte=auj)
    nb_echus = echus.count()
    tenus = echus.filter(statut_validation=JalonOperation.VALIDE, taux_realise__isnull=False,
                         taux_realise__gte=F('taux_planifiee')).count()
    stats = {
        'total': actifs.count(), 'echus': nb_echus, 'tenus': tenus,
        'taux_tenus': round(tenus * 100 / nb_echus, 1) if nb_echus else None,
        'en_retard': actifs.filter(_non_realise(), date_delais__lt=auj).count(),
        'a_valider': actifs.filter(taux_realise__isnull=False, statut_validation=JalonOperation.EN_ATTENTE).count(),
        'a_corriger': actifs.filter(statut_validation=JalonOperation.REJETE).count(),
        'semaine': actifs.filter(_non_realise(), date_delais__gte=auj, date_delais__lte=auj + datetime.timedelta(days=6)).count(),
    }

    fin = auj + datetime.timedelta(days=13)
    par_jour, ids_jour = {}, {}
    for j in (actifs.filter(date_delais__gte=auj, date_delais__lte=fin)
              .select_related('operation').order_by('date_delais', 'id')):
        par_jour.setdefault(j.date_delais, []).append(f"{j.operation.nom} — {j.nom or 'jalon de ' + str(round(j.taux_planifiee or 0)) + ' %'}")
        ids_jour.setdefault(j.date_delais, []).append(j.id)
    agenda = [{'date': (auj + datetime.timedelta(days=k)).isoformat(), 'nb': len(par_jour.get(auj + datetime.timedelta(days=k), [])),
               'jalons': par_jour.get(auj + datetime.timedelta(days=k), [])[:4],
               'ids': ids_jour.get(auj + datetime.timedelta(days=k), [])} for k in range(14)]

    mes_r = actifs if admin else actifs.filter(Q(personnel=personnel) | Q(operation__personnel=personnel))
    mes_a = actifs if admin else actifs.filter(operation__accountable=personnel)
    lien = lambda j: f"/detail-gantt/{j.operation_id}/#plan-jalons"
    nom = lambda j: j.nom or f"Jalon du {j.date_delais:%d/%m/%Y}"
    alertes = []
    for j in mes_r.filter(date_delais__lt=auj, taux_realise__isnull=True).select_related('operation').order_by('date_delais')[:6]:
        alertes.append({'id': j.id, 'type': 'retard', 'rang': 0, 'operation': j.operation.nom, 'jalon': nom(j), 'jours': (auj - j.date_delais).days,
                        'texte': f"{(auj - j.date_delais).days} j de retard, aucun avancement saisi", 'lien': lien(j), 'action': 'Saisir'})
    for j in mes_r.filter(statut_validation=JalonOperation.REJETE).select_related('operation').order_by('-date_validation')[:4]:
        alertes.append({'id': j.id, 'type': 'rejete', 'rang': 1, 'operation': j.operation.nom, 'jalon': nom(j), 'jours': None,
                        'texte': f"Rejeté : {j.motif_rejet or 'motif non précisé'}", 'lien': lien(j), 'action': 'Corriger'})
    a_valider = mes_a.filter(taux_realise__isnull=False, statut_validation=JalonOperation.EN_ATTENTE)
    if not admin and personnel is not None:
        a_valider = a_valider.exclude(saisi_par=personnel)          # on ne valide pas sa propre saisie
    for j in a_valider.select_related('operation').order_by('date_saisie')[:6]:
        alertes.append({'id': j.id, 'type': 'a_valider', 'rang': 2, 'operation': j.operation.nom, 'jalon': nom(j), 'jours': None,
                        'texte': f"{j.taux_realise.normalize():f} % déclaré, prévu {(j.taux_planifiee or 0).normalize():f} %",
                        'lien': f'/accountable/?examiner={j.operation_id}', 'action': 'Valider'})
    for j in (mes_r.filter(_non_realise(), date_delais__gte=auj, date_delais__lte=auj + datetime.timedelta(days=3))
              .exclude(statut_validation=JalonOperation.REJETE)          # déjà signalé par l'alerte « rejeté »
              .select_related('operation').order_by('date_delais')[:4]):
        d = (j.date_delais - auj).days
        alertes.append({'id': j.id, 'type': 'bientot', 'rang': 3, 'operation': j.operation.nom, 'jalon': nom(j), 'jours': d,
                        'texte': "Échéance aujourd'hui" if d == 0 else f"Échéance dans {d} jour{'s' if d > 1 else ''}",
                        'lien': lien(j), 'action': 'Préparer'})
    alertes.sort(key=lambda a: (a['rang'], -(a['jours'] or 0) if a['type'] == 'retard' else (a['jours'] or 0)))

    # « Mes jalons » : ceux que je peux soumettre (non validés), retards d'abord, avec leurs fiches
    mes = (actifs.filter(Q(personnel=personnel) | Q(operation__personnel=personnel)) if personnel is not None else actifs.none())
    mes = list(mes.exclude(statut_validation=JalonOperation.VALIDE, taux_realise__isnull=False)
               .select_related('operation').order_by('date_delais', 'id')[:40])
    fiches = {}
    for f in DataSetJalon.objects.filter(jalon__in=mes).select_related('dataset', 'jalon'):
        fiches.setdefault(f.jalon_id, []).append({'nom': f.dataset.m_name if f.dataset else 'Formulaire',
                                                  'remplie': bool(f.count_write or f.soumis or f.valide),
                                                  'lien': f"/detail-formulaire/{f.jalon.operation_id}/{f.dataset_id}/?jalon={f.jalon_id}"})
    mes_jalons = []
    for j in mes:
        statut = j.statut_validation if j.taux_realise is not None else 'vide'
        jours = (j.date_delais - auj).days if j.date_delais else 0
        mes_jalons.append({'id': j.id, 'operation': j.operation.nom, 'operation_id': j.operation_id, 'nom': nom(j),
                           'date': j.date_delais.isoformat() if j.date_delais else '', 'jours': jours,
                           'prevu': float(j.taux_planifiee or 0), 'realise': float(j.taux_realise) if j.taux_realise is not None else None,
                           'statut': statut, 'verrouille': _verrouille(j), 'declare_le': j.date_saisie.isoformat() if j.date_saisie else '',
                           'motif': j.motif_rejet or '', 'fiches': fiches.get(j.id, []), 'lien': lien(j)})
    # ← ajout : « Étapes » — opérations détaillées par étapes (IndicateurValeur), en cours, avec leur chemin
    avec_etapes = EtapeOperation.objects.filter(operation__m_institution=institution).values('operation_id')
    ops_etapes = Operation.objects.filter(m_institution=institution, id__in=avec_etapes).exclude(etat='2') \
        .filter(Q(is_deleted=False) | Q(is_deleted__isnull=True))
    if not admin:
        ops_etapes = ops_etapes.filter(Q(personnel=personnel) | Q(accountable=personnel)) if personnel is not None else ops_etapes.none()
    ops_etapes = list(ops_etapes.select_related('personnel')[:200])
    plans = etapes_des_operations([o.id for o in ops_etapes], auj)
    rang = {'retard': 0, 'rejete': 1, 'a_soumettre': 2, 'en_attente': 3, 'avenir': 4}
    etapes_ops = []
    for o in ops_etapes:
        liste = plans.get(o.id)
        if not liste:
            continue
        c = chemin_etapes(liste)
        etapes_ops.append({'id': o.id, 'nom': o.nom, 'responsable': str(o.personnel or '').strip(), 'etapes': liste,
                           'courante': c['n'] if c else None, 'total': len(liste),
                           'validees': sum(1 for x in liste if x['etat'] == 'valide'),
                           'mien': personnel is not None and (o.personnel_id == personnel.id),
                           'lien': _lien_etapes(o.id),
                           '_tri': (rang.get(c['etat'], 9) if c else 9, c['jours'] if c else 999)})
    etapes_ops.sort(key=lambda e: e.pop('_tri'))
    return JsonResponse({'ok': True, 'aujourdhui': auj.isoformat(), 'stats': stats, 'agenda': agenda,
                         'alertes': alertes[:8], 'nb_alertes': len(alertes), 'mes_jalons': mes_jalons,
                         'peut_soumettre': personnel is not None,
                         'etapes_ops': etapes_ops[:15], 'nb_etapes_ops': len(etapes_ops),
                         'etapes_retard': sum(1 for e in etapes_ops if e['courante'] and e['etapes'][e['courante'] - 1]['etat'] == 'retard')})


def _ajouter_stats_jalons(operations):
    """Pour chaque opération : nb_jalons, nb_completed (validés), nb_total, has_dataset (réalisé à valider). 1 requête."""
    stats = {
        l['operation_id']: l for l in
        JalonOperation.objects.filter(operation_id__in=[o.id for o in operations], actif=True)
        .values('operation_id')
        .annotate(total=Count('id'),
                  valides=Count('id', filter=Q(statut_validation=JalonOperation.VALIDE, taux_realise__isnull=False)),
                  a_valider=Count('id', filter=Q(statut_validation=JalonOperation.EN_ATTENTE, taux_realise__isnull=False)))
    }
    for o in operations:
        s = stats.get(o.id, {})
        _poser(o, 'nb_jalons', s.get('total', 0))
        _poser(o, 'nb_total', s.get('total', 0))
        _poser(o, 'nb_completed', s.get('valides', 0))
        _poser(o, 'nb_a_valider', s.get('a_valider', 0))
        _poser(o, 'has_dataset', s.get('a_valider', 0) > 0)   # badge « Action requise » : un réalisé attend la validation
    return operations


# Seuils d'alerte de la file de validation (jours d'attente d'un réalisé déclaré)
ATTENTE_ATTENTION, ATTENTE_CRITIQUE = 3, 7
ECART_SUSPECT = 20          # points au-dessus du prévu : déclaration à examiner de près


def dossiers_validation(operations, personnel=None, admin=False, aujourd_hui=None):
    """
    Pour la file de validation (accountable.html) :
      • sur chaque opération : nb_a_valider, attente_max (jours), niveau_alerte ('critique' | 'attention' | ''),
        niveau_declare / niveau_valide (%) ;
      • dossiers : {operation_id: [jalons déclarés à examiner, avec prévu, déclaré, écart, fiches, justificatif, historique]} ;
      • alertes : la vigie en haut de page, de la plus grave à la moins grave.
    """
    auj = aujourd_hui or timezone.localdate()
    ids = [o.id for o in operations]
    actifs = list(JalonOperation.objects.filter(operation_id__in=ids, actif=True)
                  .select_related('saisi_par').order_by('operation_id', 'date_delais', 'ordre', 'id'))
    rang, precedent = {}, {}
    compte = {}
    for j in actifs:                                  # déjà triés par opération puis date : n° du jalon dans son plan
        compte[j.operation_id] = rang[j.id] = compte.get(j.operation_id, 0) + 1
    en_attente = [j for j in actifs if _verrouille(j)]
    for j in actifs:
        if j.est_valide:
            dernier = precedent.get(j.operation_id)
            if dernier is None or (j.date_constat or auj) >= (dernier.date_constat or auj):
                precedent[j.operation_id] = j

    fiches = {}
    for f in DataSetJalon.objects.filter(jalon__in=en_attente).select_related('dataset', 'jalon'):
        fiches.setdefault(f.jalon_id, []).append({
            'nom': f.dataset.m_name if f.dataset else 'Formulaire', 'remplie': bool(f.count_write or f.soumis or f.valide),
            'lien': f"/detail-formulaire/{f.jalon.operation_id}/{f.dataset_id}/?jalon={f.jalon_id}"})
    historique = _historique([j.id for j in en_attente])

    dossiers, vus = {}, {o.id: o for o in operations}
    anciens, moyens, suspects, sans_preuve, propres, ops_echues = [], [], [], [], [], set()
    for j in en_attente:
        o = vus[j.operation_id]
        declare_le = timezone.localdate(j.date_saisie) if j.date_saisie else auj
        attente = max(0, (auj - declare_le).days)
        prevu = float(j.taux_planifiee or 0); realise = float(j.taux_realise)
        prec = precedent.get(j.operation_id)
        f = fiches.get(j.id, [])
        propre = bool(personnel) and not admin and j.saisi_par_id == personnel.id
        signaux = []
        if attente >= ATTENTE_CRITIQUE:
            signaux.append(('critique', f"En attente depuis {attente} j")); anciens.append(j)
        elif attente >= ATTENTE_ATTENTION:
            signaux.append(('attention', f"En attente depuis {attente} j")); moyens.append(j)
        if realise - prevu >= ECART_SUSPECT:
            signaux.append(('attention', f"{realise - prevu:+.0f} pts au-dessus du prévu")); suspects.append(j)
        if not j.justificatif and not any(x['remplie'] for x in f):
            signaux.append(('info', "Ni justificatif ni fiche remplie")); sans_preuve.append(j)
        if o.date_echeance and _jour(o.date_echeance) < auj:
            ops_echues.add(o.id)
        if propre:
            propres.append(j)
        dossiers.setdefault(j.operation_id, []).append({
            'id': j.id, 'n': rang[j.id], 'nom': j.nom or '', 'date': j.date_delais.isoformat() if j.date_delais else '',
            'prevu': prevu, 'realise': realise, 'ecart': round(realise - prevu, 2),
            'precedent': float(prec.taux_realise) if prec else None,
            'date_constat': j.date_constat.isoformat() if j.date_constat else '',
            'declare_par': getattr(j.saisi_par, 'nom', None) or '—', 'declare_le': declare_le.isoformat(), 'attente': attente,
            'commentaire': j.commentaire or '', 'justificatif': j.justificatif.url if j.justificatif else '',
            'fiches': f, 'historique': historique.get(j.id, []), 'propre': propre,
            'signaux': [{'niveau': n, 'texte': t} for n, t in signaux],
        })

    for o in operations:
        d = dossiers.get(o.id, [])
        _poser(o, 'nb_a_valider', len(d))
        _poser(o, 'attente_max', max((x['attente'] for x in d), default=0))
        _poser(o, 'niveau_alerte', 'critique' if o.attente_max >= ATTENTE_CRITIQUE or (d and o.id in ops_echues)
               else 'attention' if o.attente_max >= ATTENTE_ATTENTION or any(x['signaux'] for x in d) else '')
        _poser(o, 'niveau_declare', getattr(o, 'niveau_execution', 0) or 0)
        _poser(o, 'niveau_valide', getattr(o, 'niveau_execution_valide', 0) or 0)

    pl = lambda n, mot: f"{n} {mot}{'s' if n > 1 else ''}"
    ops = lambda js: sorted({j.operation_id for j in js})
    alertes = []
    if anciens:
        alertes.append({'niveau': 'critique', 'titre': f"{pl(len(anciens), 'réalisé')} en souffrance",
                        'texte': f"Déclaré{'s' if len(anciens) > 1 else ''} il y a {ATTENTE_CRITIQUE} jours ou plus : le responsable attend votre décision.",
                        'ops': ops(anciens)})
    echues = [o for o in operations if o.id in ops_echues and dossiers.get(o.id)]
    if echues:
        alertes.append({'niveau': 'critique', 'titre': f"{pl(len(echues), 'opération')} échue{'s' if len(echues) > 1 else ''} à trancher",
                        'texte': "L'échéance est passée et des réalisés attendent encore : le taux validé de l'institution en dépend.",
                        'ops': [o.id for o in echues]})
    if moyens:
        alertes.append({'niveau': 'attention', 'titre': f"{pl(len(moyens), 'réalisé')} en attente depuis {ATTENTE_ATTENTION} j ou plus",
                        'texte': "À traiter avant qu'ils ne passent en souffrance.", 'ops': ops(moyens)})
    if suspects:
        alertes.append({'niveau': 'attention', 'titre': f"{pl(len(suspects), 'déclaration')} très au-dessus du prévu",
                        'texte': f"Plus de {ECART_SUSPECT} points d'avance : vérifiez les fiches et le justificatif avant de valider.",
                        'ops': ops(suspects)})
    if sans_preuve:
        alertes.append({'niveau': 'info', 'titre': f"{pl(len(sans_preuve), 'déclaration')} sans preuve",
                        'texte': "Aucun justificatif ni fiche remplie : demandez une précision dans le fil du jalon.",
                        'ops': ops(sans_preuve)})
    if propres:
        alertes.append({'niveau': 'info', 'titre': f"{pl(len(propres), 'saisie')} de votre main",
                        'texte': "Vous ne pouvez pas valider vos propres déclarations : un autre approbateur ou l'administrateur le fera.",
                        'ops': ops(propres)})
    return dossiers, alertes


# ---------------------------------------------------------------------------------------------------
#  Page de pilotage d'une opération
# ---------------------------------------------------------------------------------------------------

@login_required(login_url='/log_account')
def detail_gantt(request, id):
    # import local : ne dépend pas du haut de views.py, et ne peut pas être écrasé par la vue « evaluer(request) »
    from .suivi_jalons import LIBELLES_STATUT, evaluer as evaluer_jalons
    template = 'datails_gantt.html'

    context = basis(request)
    actual_institution = context['actual_institution']
    # ← ajout : opération d'une autre institution de la personne → on bascule dessus, puis on réaffiche
    if basculer_vers_operation(request, Operation.objects.filter(id=int(id)).first()):
        return redirect(request.get_full_path())
    operation = get_object_or_404(Operation, id=int(id), m_institution=actual_institution)

    context['operation'] = operation
    context['personnel'] = Personnel.objects.filter(actual_institution=actual_institution).order_by('nom')
    context['total_duration'] = operation.nombre_jour or 1

    # ---------- ajout : plan des jalons et situation du jour (module suivi_jalons) ----------
    aujourd_hui = timezone.localdate()
    debut, echeance = _jour(operation.date_debut), _jour(operation.date_echeance)
    plan_qs = list(JalonOperation.objects
                   .filter(operation=operation, actif=True, taux_planifiee__isnull=False, date_delais__isnull=False)
                   .order_by('date_delais', 'ordre'))
    plan = [(j.date_delais, j.taux_planifiee) for j in plan_qs]

    # Réalisé : uniquement les saisies validées (taux_realise + date_constat) sur les jalons de l'opération
    valides = sorted(
        ((_jour(j.date_constat or j.date_delais), float(j.taux_realise)) for j in
         JalonOperation.objects.filter(operation=operation, statut_validation=JalonOperation.VALIDE,
                                       taux_realise__isnull=False)),
        key=lambda v: v[0])
    dernier_valide = valides[-1] if valides else None

    def realise_au(jour):
        """Meilleur réalisé validé constaté au plus tard ce jour-là."""
        vals = [taux for d, taux in valides if d and d <= jour]
        return max(vals) if vals else None

    situation = None
    if plan:
        situation = evaluer_jalons(debut, echeance, plan, aujourd_hui,
                            realise=dernier_valide[1] if dernier_valide else None,
                            date_realise=dernier_valide[0] if dernier_valide else None)
        situation['libelle'] = LIBELLES_STATUT[situation['statut']]
        situation['nb_jalons'] = len(plan)
        situation['prochain'] = next(({'date': d, 'taux': t} for d, t in plan if d >= aujourd_hui), None)
        situation['ton'] = {'termine': 'ok', 'en_avance': 'ok', 'dans_les_temps': 'ok', 'a_surveiller': 'mid',
                            'saisie_manquante': 'mid', 'non_commencee': 'neutre', 'suspendue': 'neutre',
                            'annulee': 'neutre'}.get(situation['statut'], 'low')
    if situation:   # ajout design : largeurs CSS (point décimal) et compteur de jours
        situation['prevu_css'] = f"{float(situation['prevu'] or 0):.1f}"
        situation['realise_css'] = f"{float(situation['realise'] or 0):.1f}"
    context['situation'] = situation

    duree = (echeance - debut).days if debut and echeance and echeance > debut else 0
    position = lambda d: round(max(0, min(100, 100 * (d - debut).days / duree)), 2) if duree else 100
    context['frise_aujourdhui'] = position(aujourd_hui) if duree and debut <= aujourd_hui <= echeance else None
    jalons_plan = []
    for i, (d, t) in enumerate(plan, 1):
        r = realise_au(d)
        if d > aujourd_hui:
            etat = 'avenir'
        elif r is not None and r >= float(t):
            etat = 'atteint'
        else:
            etat = 'manque'
        jalons_plan.append({'n': i, 'date': d, 'taux': t, 'realise': r, 'etat': etat, 'pos': position(d),
                            'taux_css': f'{float(t):.1f}', 'realise_css': f'{float(r or 0):.1f}',
                            # pour le modal « Modifier » : les infos propres à ce jalon
                            'id': plan_qs[i - 1].id, 'nom': plan_qs[i - 1].nom, 'personnel_id': plan_qs[i - 1].personnel_id,
                            'date_saisie': plan_qs[i - 1].date_constat or d,
                            'date_delais': d, 'taux_planifiee': f'{float(t):.2f}',   # noms utilisés par le modal
                            'valeur_css': f'{float(plan_qs[i - 1].taux_realise):.1f}' if plan_qs[i - 1].taux_realise is not None else '',
                            'dernier': i == len(plan), 'version': plan_qs[i - 1].version_plan,
                            # réalisé saisi sur CE jalon (formulaire « Saisir le réalisé » du modal)
                            'saisie': plan_qs[i - 1].statut_validation if plan_qs[i - 1].taux_realise is not None else None,
                            'motif_rejet': plan_qs[i - 1].motif_rejet, 'commentaire': plan_qs[i - 1].commentaire,
                            'peut_saisir': not _verrouille(plan_qs[i - 1])})   # soumettable à tout moment, sauf déclaré (verrouillé) ou validé
    context['jalons_plan'] = jalons_plan
    if duree:
        ecoules = max(0, min(duree, (aujourd_hui - debut).days))
        context['calendrier'] = {'ecoules': ecoules, 'total': duree, 'restants': duree - ecoules,
                                 'termine': aujourd_hui > echeance, 'pas_commence': aujourd_hui < debut}

    return render(request, template, context)


# ---------------------------------------------------------------------------------------------------
#  Formulaires de collecte : à la tâche ou à chaque jalon
# ---------------------------------------------------------------------------------------------------

PORTEES = ('tache', 'jalon')


REMPLIE = Q(count_write__gt=0) | Q(soumis=True) | Q(valide=True)


def jalons_de(operation):
    """Les jalons ACTIFS de l'opération (ceux des anciens plans n'ont plus à être remplis)."""
    return JalonOperation.objects.filter(operation=operation, actif=True)


def supprimer_vierges(qs):
    """Supprime les fiches jamais remplies ; renvoie le nombre de fiches remplies conservées."""
    gardees = qs.filter(REMPLIE).count()
    qs.exclude(REMPLIE).delete()
    return gardees


def datasets_jalons_de(operation):
    """Formulaires « Jalons » de l'opération = ceux qui ont des fiches sur ses jalons actifs."""
    return set(DataSetJalon.objects.filter(jalon__in=jalons_de(operation))
                                   .values_list('dataset_id', flat=True))


def rattacher_formulaires_jalon(jalon):
    """
    À appeler juste après la création d'un nouveau jalon (planification, replanification) :
    il reçoit les mêmes formulaires « Jalons » que les autres jalons de son opération.
    Exemple :  rattacher_formulaires_jalon(nouveau_jalon)
    """
    if not jalon.operation_id:
        return
    for ds_id in datasets_jalons_de(jalon.operation):
        DataSetJalon.objects.get_or_create(
            jalon=jalon, dataset_id=ds_id,
            defaults={'statut': StatutDataSet.BROUILLON, 'date_creation': timezone.now()},
        )


def _operation_de_l_institution(request, operation_id):
    """L'opération si elle appartient à l'institution active (ou superutilisateur), sinon None."""
    context = basis(request)
    actual_institution = context.get('actual_institution')
    if not str(operation_id or '').isdigit():
        return context, actual_institution, None
    operation = Operation.objects.filter(id=int(operation_id)).first()
    # ← ajout : opération d'une autre institution de la personne → on bascule dessus (comme la page Décision)
    if operation and operation.m_institution_id != getattr(actual_institution, 'id', None) and basculer_vers_operation(request, operation):
        context = basis(request)
        actual_institution = context.get('actual_institution')
    if operation and (request.user.is_superuser or operation.m_institution_id == getattr(actual_institution, 'id', None)):
        return context, actual_institution, operation
    return context, actual_institution, None


@login_required(login_url='/log_account')
def SaveDataSet(request):
    if request.method != "POST":
        return redirect('/')

    context, actual_institution, operation = _operation_de_l_institution(request, request.POST.get('operation'))
    if operation is None:
        dj_messages.error(request, "Opération introuvable.")
        return redirect(request.META.get('HTTP_REFERER', '/'))

    # seuls les formulaires de l'institution active peuvent être rattachés
    autorises = set(DataSet.objects.filter(m_institution=actual_institution).values_list('id', flat=True))

    # { id_formulaire: 'tache' | 'jalon' }
    choix = {}
    for ds in request.POST.getlist('datasets'):
        if ds.isdigit() and int(ds) in autorises:
            portee = request.POST.get(f'portee_{ds}', 'jalon')
            choix[int(ds)] = portee if portee in PORTEES else 'jalon'

    ids_tache = [i for i, p in choix.items() if p == 'tache']
    ids_jalon = [i for i, p in choix.items() if p == 'jalon']
    jalons = list(jalons_de(operation))
    maintenant = timezone.now()
    conservees = 0

    with db_transaction.atomic():
        # ---- 1. Fiches de la TÂCHE (DataSetOperation) ----
        # on retire celles qui ne sont plus « tâche » (décochées ou passées aux jalons), si vierges
        conservees += supprimer_vierges(
            DataSetOperation.objects.filter(operation=operation).exclude(dataset_id__in=ids_tache))
        # on crée celles qui manquent
        deja = set(DataSetOperation.objects.filter(operation=operation).values_list('dataset_id', flat=True))
        DataSetOperation.objects.bulk_create([
            DataSetOperation(operation=operation, dataset_id=ds_id, portee='tache',
                             statut=StatutDataSet.BROUILLON, date_creation=maintenant)
            for ds_id in ids_tache if ds_id not in deja
        ])

        # ---- 2. Fiches des JALONS (DataSetJalon) ----
        # on retire celles qui ne sont plus « jalons », si vierges (sur tous les jalons de l'opération,
        # y compris ceux des anciens plans)
        conservees += supprimer_vierges(
            DataSetJalon.objects.filter(jalon__operation=operation).exclude(dataset_id__in=ids_jalon))
        # on crée celles qui manquent : une par jalon actif et par formulaire
        deja = set(DataSetJalon.objects.filter(jalon__in=jalons).values_list('jalon_id', 'dataset_id'))
        DataSetJalon.objects.bulk_create([
            DataSetJalon(jalon=j, dataset_id=ds_id, statut=StatutDataSet.BROUILLON, date_creation=maintenant)
            for j in jalons for ds_id in ids_jalon if (j.id, ds_id) not in deja
        ])

    # ---- Messages ----
    if choix:
        dj_messages.success(
            request,
            f"{operation.nom} : {len(ids_tache)} formulaire(s) à la tâche, "
            f"{len(ids_jalon)} aux jalons ({len(jalons)} jalon(s) concerné(s))."
        )
    else:
        dj_messages.success(request, f'Tous les formulaires ont été dissociés de {operation.nom}.')
    if conservees:
        dj_messages.warning(request, f"{conservees} fiche(s) déjà remplie(s) ont été conservées pour ne pas perdre de données.")
    if ids_jalon and not jalons:
        dj_messages.warning(
            request,
            "Cette opération n'a encore aucun jalon : les formulaires « Jalons » "
            "n'ont pas pu être enregistrés. Planifiez d'abord les jalons, puis refaites l'association."
        )

    return redirect('ajouter-formulaire', id=operation.id)


@login_required(login_url='/log_account')
def AjouterFormulaire(request, id):
    context, actual_institution, operation = _operation_de_l_institution(request, id)
    if operation is None:
        raise Http404("Opération introuvable")

    # Tous les formulaires de l'institution
    dataset = DataSet.objects.filter(m_institution=actual_institution)

    jalons = jalons_de(operation)
    fiches_tache = DataSetOperation.objects.filter(operation=operation)
    fiches_jalon = DataSetJalon.objects.filter(jalon__in=jalons)

    ids_tache = set(fiches_tache.values_list('dataset_id', flat=True))
    ids_jalon = set(fiches_jalon.values_list('dataset_id', flat=True))

    context['operation'] = operation
    context['dataset'] = dataset
    # cases cochées : formulaires de la tâche + formulaires des jalons
    context['associated_dataset_ids'] = list(ids_tache | ids_jalon)
    # bouton « La tâche » coché pour ceux enregistrés dans DataSetOperation
    context['datasets_tache_ids'] = list(ids_tache)
    context['nb_jalons'] = jalons.count()
    # badge « Déjà rempli »
    context['datasets_verrouilles_ids'] = list(
        set(fiches_tache.filter(REMPLIE).values_list('dataset_id', flat=True))
        | set(fiches_jalon.filter(REMPLIE).values_list('dataset_id', flat=True))
    )

    return render(request, 'dataset-operation.html', context)
