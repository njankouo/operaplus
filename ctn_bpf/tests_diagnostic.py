# Diagnostic TEMPORAIRE : affiche l'erreur exacte de la page « code incorrect ».
# Lancer :  python manage.py test ctn_bpf.tests_diagnostic --keepdb 2>&1 | grep "§"
# À supprimer ensuite.
import traceback
from django.test import Client
from .tests_securite import Donnees, url_de


class Diagnostic(Donnees):
    def test_page_code_incorrect(self):
        from django.core.cache import cache
        cache.clear()
        c = Client(raise_request_exception=True)          # l'erreur remonte au lieu d'une page 500 muette
        c.post(url_de('recup_password'), {'email': self.agent_a.email})
        for titre, envoi in (('page du code (GET)', lambda: c.get(url_de('verify_otp'))),
                             ('mauvais code (POST)', lambda: c.post(url_de('verify_otp'), {'otp': '000000'}))):
            try:
                r = envoi()
                print(f"\n§ {titre} : statut {r.status_code}")
            except Exception:
                print(f"\n§ {titre} : PLANTE")
                for ligne in traceback.format_exc().splitlines()[-25:]:
                    print('§   ', ligne)
