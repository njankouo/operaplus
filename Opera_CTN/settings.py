"""
Django settings for Opera_CTN project.

Toutes les valeurs sensibles (clés, mots de passe) viennent du fichier .env, jamais du code.
Voir .env.example pour la liste des variables.
"""
import os
from pathlib import Path
from datetime import timedelta
from celery.schedules import crontab
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(os.path.join(BASE_DIR, '.env'))


def env_bool(nom, defaut=False):
    """« False », « 0 », « non » ou absent → False. (os.getenv renvoie du texte : « False » valait True !)"""
    v = os.getenv(nom)
    if v is None:
        return defaut
    return v.strip().lower() in ('1', 'true', 'vrai', 'yes', 'oui', 'on')


def env_liste(nom, defaut=''):
    return [x.strip() for x in os.getenv(nom, defaut).split(',') if x.strip()]


# ------------------------------------------------------------------ sécurité de base
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY manquante : ajoutez-la au fichier .env.")

# ← corrigé : DEBUG = os.getenv('DEBUG') donnait le TEXTE « False », qui vaut True en Python.
DEBUG = env_bool('DEBUG', False)

ALLOWED_HOSTS = env_liste('ALLOWED_HOSTS', 'operaplus.org,www.operaplus.org,localhost,127.0.0.1')

CSRF_TRUSTED_ORIGINS = env_liste(
    'CSRF_TRUSTED_ORIGINS',
    'https://operaplus.org,https://www.operaplus.org,http://localhost:8000,http://127.0.0.1:8000',
)

# Derrière le proxy (Nginx / global_proxy_container) qui gère le HTTPS
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True

# Cookies sécurisés en production (HTTPS), libres en local (DEBUG=True)
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 60 * 60 * 12          # 12 h
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'SAMEORIGIN'

# ------------------------------------------------------------------ sessions et cache
# ← corrigé : les sessions étaient dans le cache MÉMOIRE de chaque processus Gunicorn.
# Un clic servi par un autre processus ne trouvait pas la session → déconnexion.
# En base de données, toutes les instances partagent les mêmes sessions.
SESSION_ENGINE = 'django.contrib.sessions.backends.db'

# Cache partagé (Redis, déjà utilisé par Celery). En local sans Redis : CACHE_URL= (vide) dans le .env.
CACHE_URL = os.getenv('CACHE_URL', 'redis://redis:6379/1')
#CACHE_URL = os.getenv('CACHE_URL', 'redis://localhost:6379/1')
if CACHE_URL:
    CACHES = {'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': CACHE_URL}}
else:
    CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'operaplus-local'}}

# ------------------------------------------------------------------ API
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'ALGORITHM': 'HS256',
    'REFRESH_COOKIE': 'refresh',
    'AUTH_COOKIE': 'access_token',
    'AUTH_COOKIE_REFRESH': 'refresh_token',
    'AUTH_COOKIE_SECURE': True,
    'AUTH_COOKIE_HTTP_ONLY': True,
    'AUTH_COOKIE_SAMESITE': 'Lax',
    'AUTH_COOKIE_PATH': '/',
}

REST_FRAMEWORK = {
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.LimitOffsetPagination',
    'PAGE_SIZE': 100,
    'DEFAULT_AUTHENTICATION_CLASSES': ('rest_framework_simplejwt.authentication.JWTAuthentication',),
    'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',),
}

# ------------------------------------------------------------------ applications
PERSONNAL_OPERA = True
PERSONNAL_INSTITUTION = "BeinInfo + - Opera + Framework de S&E"

INSTALLED_APPS = [
    'ctn_bpf.apps.CtnBpfConfig',

    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'django.contrib.sitemaps',
    'django_filters',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework.authtoken',
    'corsheaders',
    'django_crontab',
    'django_celery_beat',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'allauth.socialaccount.providers.microsoft',
    'pwa',
    'vitrine',
    'saisie_plus',
    'guardian',
    'archive',
    'collecte',
    'referencement',
    'django_countries',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',              # ← déplacé : juste après SecurityMiddleware
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',                   # ← déplacé : avant CommonMiddleware
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'archive.middleware.RequeteCouranteMiddleware',
    'ctn_bpf.tableau_de_bord_prefere.TableauDeBordPrefereMiddleware',
    'ctn_bpf.journal_modifications.JournalRequeteMiddleware',
    'referencement.middleware.NonIndexationMiddleware',
    'referencement.middleware.RedirectionMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'ctn_bpf.cloisonnement.GardeInstitutionMiddleware',
]

# Barre de débogage : seulement en local (en production elle exposerait le SQL et les réglages)
if DEBUG:
    INSTALLED_APPS.insert(0, 'debug_toolbar')
    MIDDLEWARE.insert(1, 'debug_toolbar.middleware.DebugToolbarMiddleware')
    INTERNAL_IPS = ['127.0.0.1']

# ← corrigé : AUTHENTICATION_BACKENDS était défini deux fois ; la seconde définition
# effaçait la première et désactivait guardian (permissions par objet).
AUTHENTICATION_BACKENDS = (
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
    'guardian.backends.ObjectPermissionBackend',
)

# ------------------------------------------------------------------ allauth
SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'SCOPE': ['profile', 'email'],
        'AUTH_PARAMS': {'access_type': 'online'},
        'OAUTH_PKCE_ENABLED': True,
    }
}
LOGIN_REDIRECT_URL = '/'
ACCOUNT_LOGOUT_REDIRECT_URL = '/'
SOCIALACCOUNT_EMAIL_VERIFICATION = 'optional'
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True     # Google se rattache au compte qui a le même e-mail
SOCIALACCOUNT_LOGIN_ON_GET = True
ACCOUNT_EMAIL_REQUIRED = True
ACCOUNT_AUTHENTICATION_METHOD = 'email'
ACCOUNT_EMAIL_VERIFICATION = 'mandatory'
SITE_ID = 1

# ------------------------------------------------------------------ vitrine, PWA, référencement
VITRINE_BASE_TEMPLATE = 'presentation.html'

PWA_APP_NAME = 'OPERAPLUS'
PWA_APP_DESCRIPTION = 'PLATEFORME DE PLANIFICATION ET DE SUIVI-EVALUATION'
PWA_APP_THEME_COLOR = '#0A0A0A'
PWA_APP_BACKGROUND_COLOR = '#FFFFFF'
PWA_APP_DISPLAY = 'standalone'
PWA_APP_START_URL = '/'
PWA_APP_ICONS = [
    {'src': '/static/icons-512.png', 'sizes': '192x192'},
    {'src': '/static/icons-512.png', 'sizes': '512x512'},
]

REFERENCEMENT = {
    'NOM': 'OperaPlus',
    'URL': 'https://operaplus.org',
    'DESCRIPTION': 'OperaPlus, la plateforme de suivi-évaluation (MEAL) pour les projets et programmes : '
                   'planification, indicateurs, collecte hors ligne, tableaux de bord.',
    'LANGUE': 'fr',
    'REGION': 'fr_CM',
    'IMAGE': '/static/img/114.png',
    'LOGO': '/static/img/logov1.png',
    'SITES_LIES': [{'nom': 'MEAL Afrique', 'url': 'https://meal-afrique.operaplus.org',
                    'description': 'Le journal du suivi-évaluation'}],
    'PUBLIC': [
        '/', '/en/',
        '/packages/', '/a-propos/', '/annonces/', '/demos/', '/contact/',
        '/documentation/', '/assistance/',
        '/fonctionnalites/*',
    ],
    'PRIVE': ['/admin/', '/accounts/', '/api/', '/grub_form/', '/send-transaction/'],
    'SITEMAPS': {'vitrine': {'urls': ['/', '/en/', '/packages/', '/a-propos/', '/demos/', '/contact/'], 'priorite': 1.0}},
}

# ------------------------------------------------------------------ e-mail
#← corrigé : le mot de passe était écrit en clair ici (et donc sur GitHub).
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '465'))
EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', True)
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER)


# EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
# DEFAULT_FROM_EMAIL = "noreply@example.com"
# ------------------------------------------------------------------ clés de services externes
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
METABASE_SECRET_KEY = os.getenv('METABASE_SECRET_KEY')     # à utiliser dans views.py à la place de la clé écrite en dur

# ------------------------------------------------------------------ Django
ROOT_URLCONF = 'Opera_CTN.urls'
WSGI_APPLICATION = 'Opera_CTN.wsgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': ['webpages/templates/webpages/ctn_bpf'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME'),
        'USER': os.getenv('DB_USER'),
        'PASSWORD': os.getenv('DB_PASSWORD'),
        'HOST': os.getenv('DB_HOST'),
        'PORT': os.getenv('DB_PORT'),
        'CONN_MAX_AGE': 60,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ------------------------------------------------------------------ langues
USE_I18N = True
LANGUAGE_CODE = 'fr-fr'
LANGUAGES = [
    ('fr', _('French')),
    ('en', _('English')),
    ('es', _('Spanish')),
]
LOCALE_PATHS = [os.path.join(BASE_DIR, 'locale')]
TIME_ZONE = 'UTC'
USE_TZ = True

# ------------------------------------------------------------------ fichiers
STATIC_URL = '/static/'
MEDIA_URL = '/media/'
STATIC_ROOT = os.getenv('STATIC_ROOT', '/app/static/')
MEDIA_ROOT = os.getenv('MEDIA_ROOT', '/app/media/')
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# ---------------------------------------------------------------------------Destinataires des demandes de création d'institution (page « Sans institution »)
OPERAPLUS_EMAILS_DEMANDES = [
    'dairounjankouo2019@gmail.com',
    'henockmfouapon3@gmail.com',
]
# ------------------------------------------------------------------ tâches planifiées
CRONJOBS = [
    ('0 8 * * *', 'ctn_bpf.management.commands.automatisation.Command.handle'),
]

CELERY_BROKER_URL = os.getenv('CELERY_BROKER_URL', 'redis://redis:6379/0')
#CELERY_BROKER_URL = os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0')

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'
CELERY_BEAT_SCHEDULE = {
    'backup-quotidien-db-models': {
        'task': 'ctn_bpf.tasks.backup_models_and_data',
        'schedule': crontab(hour=3, minute=0),
    },
}