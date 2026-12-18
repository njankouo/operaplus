# OperaPlus — sécurité : eval(), cloisonnement entre institutions, API, journal des modifications

Tous les fichiers `.py` vont dans `ctn_bpf/` (à côté de `views.py`), `journal.html` à côté de `index.html`.
Faites une sauvegarde de la base avant (`pg_dump`). Ordre conseillé : 1 → 5, puis la recette.

## 1. Faille C1 — eval() (models.py)
- Copier `calcul_sur.py`.
- Appliquer les 3 modifications décrites dans `patch_models.md` (1 import + 2 remplacements).
- Vérifier : `grep -n "eval(" ctn_bpf/models.py` → plus aucune ligne active.

## 2. API REST sécurisée
- Copier `api_securisee.py`.
- `urls.py` : `from . import api_securisee`, puis remplacer `views.OperationViewSet`, `views.PersonnelViewSet`,
  `views.IndicateurViewSet`, `views.InstitutionViewSet` par `api_securisee.…` dans les 4 `router.register(...)`.
- `settings.py`, dans `REST_FRAMEWORK` : ajouter
  `'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',),`

## 3. Garde de cloisonnement
- Copier `cloisonnement.py` et `tables_cloisonnement.py`.
- `settings.py`, `MIDDLEWARE`, juste après `'django.contrib.auth.middleware.AuthenticationMiddleware'` :
  `'ctn_bpf.cloisonnement.GardeInstitutionMiddleware',`
- Pour désactiver en urgence : commenter cette seule ligne.

## 4. Journal des modifications
- Coller `models_journal_ajout.py` à la fin de `models.py`, puis
  `python manage.py makemigrations ctn_bpf && python manage.py migrate`
- Copier `journal_modifications.py`.
- `settings.py`, `MIDDLEWARE`, après la ligne du garde : `'ctn_bpf.journal_modifications.JournalRequeteMiddleware',`
- Activer l'enregistrement : dans `ctn_bpf/apps.py`, classe de configuration :
      def ready(self):
          from . import journal_modifications
  (si `apps.py` n'a pas de classe, ajouter en DERNIÈRE ligne de `models.py` : `from . import journal_modifications  # noqa`)
- `urls.py` : `from . import journal_modifications` et `path('journal/', journal_modifications.page_journal, name='journal'),`
- Copier `journal.html` à côté de `index.html`. Ajouter un lien « Journal » dans le menu des administrateurs.

## 5. Redémarrer, puis vérifier
    python manage.py check
    docker restart <conteneur>

## Recette (5 minutes, avec 2 comptes de 2 institutions différentes)
1. Déconnecté, ouvrir une page interne (ex. /gestionnaire/1/<id>/) → renvoi vers la connexion.
2. Compte A : ouvrir l'adresse d'une entité / opération de l'institution B → « page introuvable ».
3. Déconnecté : ouvrir /api/personnel/ → refus (avant : liste de tout le personnel).
4. Modifier une opération, puis ouvrir /journal/ en administrateur → la modification y est, avant / après.
5. Ouvrir /restorepass/ → renvoi vers « Mot de passe oublié ».
Journal des refus du garde : logger `operaplus.securite` (à afficher dans les journaux Docker).

## Ce qui reste hors de ce lot (à traiter ensuite)
- Les identifiants envoyés dans le CORPS des formulaires (POST, ex. `edit_id`) ne sont pas vérifiés par le garde :
  seuls ceux de l'ADRESSE le sont. À corriger vue par vue pour les formulaires d'édition.
- Les mises à jour en masse (`QuerySet.update()`, `bulk_create`) ne sont pas journalisées.
- `ma_vue` télécharge n'importe quelle adresse (risque SSRF) : désormais réservée aux comptes connectés, à restreindre.
- `message` contenait un mot de passe Gmail en clair : la vue est désactivée, mais le mot de passe doit être RÉVOQUÉ.
- Les vues ajoutées après le 17/12/2026 (views0.py, nouvelles vues) : connexion exigée par défaut ; si l'une doit être
  publique, ajouter son nom dans `VUES_PUBLIQUES` ; si elle prend un identifiant d'objet, l'ajouter dans `OBJETS`.
- Les autres applications (collecte, archivage, vitrine, référencement, GraphQL) n'ont pas été auditées.
