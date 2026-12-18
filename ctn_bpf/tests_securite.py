"""
Tests automatiques — sécurité et parcours de compte d'OperaPlus.

    python manage.py test ctn_bpf.tests_securite -v 2

Base de test SÉPARÉE (créée puis détruite automatiquement) : vos vraies données ne sont jamais touchées.
Cache en mémoire (le Redis de production n'est pas touché) ; aucun e-mail réel n'est envoyé (Django les intercepte).
Chaque test indique « ok », « FAIL » (à corriger) ou « skipped » (élément pas encore installé, avec la raison).
"""
import re
import time

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver

from .models import EntityType, Entity, InsitutionEntities, Institution, Operation, Personnel, Personnel_Function, Role, Structure, Tache

MOT_DE_PASSE = 'Ndole-Bertoua-2026!'
MEME_SITE = {'HTTP_SEC_FETCH_SITE': 'same-origin'}


# ------------------------------------------------------------------ outils
def _routes(motifs, prefixe=''):
    for m in motifs:
        if isinstance(m, URLResolver):
            yield from _routes(m.url_patterns, prefixe + str(m.pattern))
        elif isinstance(m, URLPattern):
            yield prefixe + str(m.pattern), m.callback


def url_de(nom_vue, **params):
    """Adresse réelle d'une vue de votre urls.py, d'après le NOM de la fonction (None si absente)."""
    for route, cb in _routes(get_resolver().url_patterns):
        cible = getattr(cb, 'view_class', None) or getattr(cb, 'cls', None) or cb
        if getattr(cible, '__name__', '') != nom_vue:
            continue
        noms = re.findall(r'<(?:\w+:)?(\w+)>', route)
        if set(noms) != set(params):
            continue
        for n in noms:
            route = re.sub(r'<(?:\w+:)?%s>' % n, str(params[n]), route)
        return '/' + route.lstrip('^').rstrip('$')
    return None


def client():
    return Client(raise_request_exception=False)      # une erreur dans une vue ne fait pas planter les tests


def installe(chemin):
    return chemin in settings.MIDDLEWARE


CACHE_TEST = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'tests-operaplus'}}


@override_settings(CACHES=CACHE_TEST)          # jamais le Redis de production
class Donnees(TestCase):
    """Deux institutions A et B, chacune avec un administrateur, un membre, une entité et une opération."""

    @classmethod
    def setUpTestData(cls):
        cls.A = Institution.objects.create(nom='Test ASCE', sigle='TASCE', is_active=True)
        cls.B = Institution.objects.create(nom='Test Autre', sigle='TAUTRE', is_active=True)
        for code, inst in (('a', cls.A), ('b', cls.B)):
            # même mise en place que save_institution : niveau Projet (0) puis niveau Tâche (1)
            et_projet = EntityType.objects.create(m_nom='Projet', m_fields='Nom du Projet|Objectif du Projet|', m_type_fields='text|text|')
            et_tache = EntityType.objects.create(m_nom='Tache', is_tache=True, m_fields='Nom de la Tache|Objectif de la Tache|', m_type_fields='text|text|')
            InsitutionEntities.objects.create(m_hierachie=0, m_entity_type=et_projet, m_institution=inst)
            InsitutionEntities.objects.create(m_hierachie=1, m_entity_type=et_tache, m_institution=inst)
            structure = Structure.objects.create(nom=inst.sigle, designation=inst.nom, institution=inst)
            setattr(cls, 'entite_' + code, Entity.objects.create(m_type_entity=et_projet, m_value_fields=f'Projet {code}|Objectif|',
                                                               structure_responsable=structure))
            Tache.objects.create(m_type_entity=et_tache, m_value_fields=f'Tâche {code}|Objectif|', structure=structure, montant=1000)
            setattr(cls, 'op_' + code, Operation.objects.create(nom=f'Opération {code}', m_institution=inst, etat=0))
            admin = Role.objects.create(nom='Administrateur ' + inst.sigle, actual_institution=inst, permissions=100)
            simple = Role.objects.create(nom='Agent ' + inst.sigle, actual_institution=inst, permissions=0)
            for nom, role in (('admin', admin), ('agent', simple)):
                u = User.objects.create_user(f'test_{nom}_{code}', f'test.{nom}.{code}@gmail.com', MOT_DE_PASSE)
                p = Personnel.objects.create(bd_user=u, nom=nom, prenom=code.upper(), mail=u.email, actual_institution=inst)
                Personnel_Function.objects.create(m_institution=inst, m_personnel=p, m_role=role)
                setattr(cls, f'{nom}_{code}', u)

    def connecte(self, user):
        c = client()
        c.force_login(user)
        return c


# ================================================================== 1. eval() neutralisé
class T1_Calculs(Donnees):
    def test_formules_identiques_et_attaques_refusees(self):
        try:
            from .calcul_sur import FormuleRefusee, evaluer
        except ImportError:
            self.skipTest("calcul_sur.py absent")
        self.assertEqual(evaluer("avg([12, 18, 30])*1/sum([4, 6])"), 2.0)
        self.assertEqual(evaluer("A0*A1/100", {'A0': 250000, 'A1': 12.5}), 31250.0)
        for piege in ["__import__('os').system('id')", "().__class__.__bases__", "open('/etc/passwd')", "9**9**9"]:
            with self.assertRaises(FormuleRefusee, msg=piege):
                evaluer(piege)

    def test_models_sans_eval(self):
        import inspect
        from . import models
        lignes = [l.strip() for l in inspect.getsource(models).splitlines() if 'eval(' in l and not l.strip().startswith('#')
                  and 'evaluer(' not in l and 'aeval' not in l]
        self.assertEqual(lignes, [], "Il reste un eval() actif dans models.py")

    def test_champ_calcule_et_formule_piegee(self):
        et = EntityType.objects.create(m_nom='Activité')
        et.m_fields, et.m_type_fields = 'Budget|Taux|Montant|', 'text|text|text|'
        et.m_fields_calculate, et.m_fields_fonction_calculate = '3|', '3|A0*A1/100'
        et.save()
        self.assertEqual(Entity(m_type_entity=et, m_value_fields='250000|12,5||').values()[2], 31250.0)
        et.m_fields_fonction_calculate = "3|__import__('os').getcwd()"
        et.save()
        self.assertEqual(Entity(m_type_entity=et, m_value_fields='1|2||').values()[2], '')


# ================================================================== 2. garde de cloisonnement
class T2_Cloisonnement(Donnees):
    def setUp(self):
        if not installe('ctn_bpf.cloisonnement.GardeInstitutionMiddleware'):
            self.skipTest("garde non branché dans settings.MIDDLEWARE")

    def _url(self, vue, **p):
        u = url_de(vue, **p)
        if u is None:
            self.skipTest(f"vue {vue} absente de urls.py")
        return u

    def test_connexion_obligatoire(self):
        u = self._url('details_operation', id=self.op_a.id)
        r = client().get(u)
        self.assertEqual(r.status_code, 302)
        self.assertIn(settings.LOGIN_URL, r['Location'])

    def test_page_publique_accessible(self):
        u = url_de('log_account') or url_de('recup_password')
        if u is None:
            self.skipTest("aucune page publique trouvée")
        r = client().get(u)
        self.assertFalse(r.status_code == 302 and settings.LOGIN_URL in r.get('Location', ''), "page publique redirigée vers la connexion")

    def test_operation_autre_institution(self):
        c = self.connecte(self.admin_a)
        with self.assertNoLogs('operaplus.securite', 'WARNING'):
            c.get(self._url('details_operation', id=self.op_a.id))
        with self.assertLogs('operaplus.securite', 'WARNING'):
            r = c.get(self._url('details_operation', id=self.op_b.id))
        self.assertEqual(r.status_code, 404)

    def test_entite_autre_institution(self):
        c = self.connecte(self.admin_a)
        u = url_de('gestionnaire', gest_val=1, gest_id=self.entite_b.id)
        if u is None:
            self.skipTest("vue gestionnaire absente")
        with self.assertLogs('operaplus.securite', 'WARNING'):
            self.assertEqual(c.get(u).status_code, 404)

    def test_institution_autre(self):
        u = url_de('edit_institution', institution_id=self.B.id)
        if u is None:
            self.skipTest("vue edit_institution absente")
        with self.assertLogs('operaplus.securite', 'WARNING'):
            self.assertEqual(self.connecte(self.admin_a).get(u).status_code, 404)

    def test_fiche_personnel(self):
        c = self.connecte(self.admin_a)
        if url_de('detail_personnel', mail='x') is None:
            self.skipTest("vue detail_personnel absente")
        with self.assertNoLogs('operaplus.securite', 'WARNING'):
            c.get(url_de('detail_personnel', mail=self.agent_a.email))           # collègue
        with self.assertLogs('operaplus.securite', 'WARNING'):
            self.assertEqual(c.get(url_de('detail_personnel', mail=self.agent_b.email)).status_code, 404)

    def test_lien_piege_venu_d_un_autre_site(self):
        u = url_de('delete_entities_operations', id=self.entite_a.id)
        if u is None:
            self.skipTest("vue delete_entities_operations absente")
        c = self.connecte(self.admin_a)
        with self.assertLogs('operaplus.securite', 'WARNING'):
            r = c.get(u, HTTP_SEC_FETCH_SITE='cross-site')
        self.assertEqual(r.status_code, 403)
        self.assertTrue(Entity.objects.filter(id=self.entite_a.id).exists(), "l'entité a été supprimée malgré le refus")

    def test_restorepass_desactivee(self):
        u = url_de('restorepass')
        if u is None:
            self.skipTest("restorepass absente de urls.py (très bien)")
        r = client().post(u, {'restore': self.admin_b.email, 'password': 'Pirate-2026!'})
        self.assertEqual(r.status_code, 302)
        self.admin_b.refresh_from_db()
        self.assertTrue(self.admin_b.check_password(MOT_DE_PASSE), "restorepass a changé le mot de passe !")


# ================================================================== 3. API REST
class T3_Api(Donnees):
    def _get(self, c, chemin):
        r = c.get(chemin)
        if r.status_code == 404 and url_de('PersonnelViewSet') is None:
            self.skipTest("API non trouvée")
        return r

    def api(self, user):
        """Client d'API authentifié directement (fonctionne aussi quand l'API n'accepte que les jetons JWT)."""
        try:
            from rest_framework.test import APIClient
        except ImportError:
            self.skipTest("djangorestframework absent")
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    def test_anonyme_refuse(self):
        for chemin in ('/api/personnel/', '/api/institution/', '/api/indicateur/', '/api/operation/'):
            self.assertIn(self._get(client(), chemin).status_code, (401, 403), chemin)

    def test_donnees_limitees_a_son_institution(self):
        c = self.api(self.admin_a)
        r = self._get(c, '/api/institution/')
        self.assertEqual(r.status_code, 200, f"/api/institution/ répond {r.status_code}")
        donnees = r.json()
        donnees = donnees.get('results', donnees) if isinstance(donnees, dict) else donnees
        self.assertEqual({i['id'] for i in donnees}, {self.A.id}, "une autre institution est visible par l'API")
        self.assertIn(c.delete(f'/api/institution/{self.A.id}/').status_code, (403, 405), "l'API permet de supprimer une institution")
        r = c.get('/api/personnel/')
        donnees = r.json()
        donnees = donnees.get('results', donnees) if isinstance(donnees, dict) else donnees
        mails = {p.get('mail') for p in donnees}
        self.assertNotIn(self.admin_b.email, mails, "le personnel d'une autre institution est visible par l'API")


# ================================================================== 4. journal des modifications
class T4_Journal(Donnees):
    def setUp(self):
        try:
            from .models import JournalModification  # noqa
            from . import journal_modifications  # noqa
        except ImportError:
            self.skipTest("journal non installé")

    def test_creation_modification_suppression(self):
        from .models import JournalModification as J
        J.objects.all().delete()
        op = Operation.objects.create(nom='Forage Ndoumba', m_institution=self.A, etat=0)
        op.nom = 'Forage Ndoumba (lot 2)'
        op.save()
        op.delete()
        actions = list(J.objects.filter(modele='Operation').order_by('id').values_list('action', flat=True))
        self.assertEqual(actions, ['creation', 'modification', 'suppression'])
        modif = J.objects.get(modele='Operation', action='modification')
        self.assertEqual(modif.changements['nom'], ['Forage Ndoumba', 'Forage Ndoumba (lot 2)'])
        self.assertEqual(modif.institution_id, self.A.id)

    def test_mot_de_passe_jamais_en_clair(self):
        from .models import JournalModification as J
        self.agent_a.set_password('Autre-Mot-2026!')
        self.agent_a.save()
        texte = str(list(J.objects.values_list('changements', flat=True)))
        self.assertNotIn('pbkdf2', texte)
        self.assertNotIn('Autre-Mot', texte)

    def test_page_reservee_et_cloisonnee(self):
        u = url_de('page_journal')
        if u is None:
            self.skipTest("adresse /journal/ non branchée")
        Operation.objects.create(nom='Secret de B', m_institution=self.B, etat=0)
        r = self.connecte(self.admin_a).get(u)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('Secret de B', r.content.decode())
        self.assertEqual(self.connecte(self.agent_a).get(u).status_code, 403)


# ================================================================== 5. mot de passe oublié
class T5_MotDePasse(Donnees):
    def setUp(self):
        self.u1, self.u2, self.u3 = url_de('recup_password'), url_de('verify_otp'), url_de('set_new_password')
        if not all((self.u1, self.u2, self.u3)):
            self.skipTest("recup_password / verify_otp / set_new_password : une adresse manque dans urls.py")
        from django.core.cache import cache
        cache.clear()

    def _code(self):
        return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)

    def test_reponse_neutre(self):
        r1 = client().post(self.u1, {'email': self.agent_a.email})
        r2 = client().post(self.u1, {'email': 'personne.inconnue@gmail.com'})
        self.assertEqual((r1.status_code, r1.get('Location')), (r2.status_code, r2.get('Location')), "la réponse révèle si l'adresse existe")
        self.assertEqual(len(mail.outbox), 1, "un seul e-mail (pour le vrai compte)")

    def test_attaque_sans_code(self):
        c = client()
        c.post(self.u1, {'email': self.admin_a.email})
        c.post(self.u3, {'password': 'Pirate-2026!x', 'confirm_password': 'Pirate-2026!x'})
        self.admin_a.refresh_from_db()
        self.assertTrue(self.admin_a.check_password(MOT_DE_PASSE), "mot de passe changé SANS code !")

    def test_cinq_essais_maximum(self):
        c = client()
        c.post(self.u1, {'email': self.agent_a.email})
        vrai = self._code()
        faux = '000000' if vrai != '000000' else '111111'
        for _ in range(5):
            c.post(self.u2, {'otp': faux})
        c.post(self.u2, {'otp': vrai})
        c.post(self.u3, {'password': 'Nouveau-Mot-2026!', 'confirm_password': 'Nouveau-Mot-2026!'})
        self.agent_a.refresh_from_db()
        self.assertTrue(self.agent_a.check_password(MOT_DE_PASSE), "le bon code a marché après 5 erreurs")

    def test_parcours_complet_connexion_automatique(self):
        c = client()
        c.post(self.u1, {'email': self.agent_a.email})
        r = c.post(self.u2, {'otp': self._code()})
        self.assertEqual(r.status_code, 302)
        r = c.post(self.u3, {'password': 'Nouveau-Mot-2026!', 'confirm_password': 'Nouveau-Mot-2026!'})
        self.assertEqual(r.get('Location'), '/institution/')
        self.assertEqual(int(c.session.get('_auth_user_id')), self.agent_a.id)
        self.agent_a.refresh_from_db()
        self.assertTrue(self.agent_a.check_password('Nouveau-Mot-2026!'))


# ================================================================== 6. création de compte et première institution
class T6_Comptes(Donnees):
    def test_creer_compte(self):
        u = url_de('creer_compte')
        if u is None:
            self.skipTest("creer_compte absente de urls.py")
        r = client().post(u, {'prenom': 'Aïcha', 'nom': 'Mbarga', 'sexe': 'F', 'email': 'aicha.test.op@gmail.com', 'tel': '+237 699 00 11 22',
                              'fonction': 'Responsable MEAL', 'pays': 'CM', 'mot_de_passe': 'Ndole-Bertoua-26', 'confirmation': 'Ndole-Bertoua-26', 'accord': 'on'})
        self.assertEqual(r.status_code, 302, r.content.decode()[:300])
        p = Personnel.objects.get(mail='aicha.test.op@gmail.com')
        self.assertEqual((p.country, p.actual_institution_id), ('CM', None))

    def test_premiere_institution(self):
        try:
            from . import premiere_institution as pi
            from .models import DemandeInstitution
        except ImportError:
            self.skipTest("premiere_institution non installé")
        u = User.objects.create_user('test_nouveau', 'test.nouveau.op@gmail.com', MOT_DE_PASSE)
        Personnel.objects.create(bd_user=u, nom='Nouveau', prenom='N', mail=u.email)
        c = client()
        c.force_login(u)
        with self.captureOnCommitCallbacks(execute=True):          # les e-mails partent après validation en base
            r = c.post('/sans-institution/premiere-institution/', {
                'nom': 'Association test du Littoral', 'sigle': 'ATL', 'type_structure': pi.TYPES[1], 'pays': 'CM',
                'fonction_demandeur': 'Coordonnateur', 'besoin': "Trois projets d'accès à l'eau à suivre chaque mois.", 'mandat': 'on'})
        self.assertEqual(r.status_code, 302)
        d = DemandeInstitution.objects.get(demandeur=u)
        self.assertTrue(len(mail.outbox) >= 1, "aucun e-mail envoyé (vérifiez DEFAULT_FROM_EMAIL / OPERAPLUS_EMAILS_DEMANDES)")
        inst = pi.creer_institution(d)
        u.personnel.refresh_from_db()
        self.assertEqual(u.personnel.actual_institution_id, inst.id)
        self.assertTrue(Role.objects.filter(actual_institution=inst, permissions=100).exists())
