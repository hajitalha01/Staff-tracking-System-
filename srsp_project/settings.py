"""
Django settings for srsp_project.
SRSP Staff Tracking System - GPS attendance + emergency alerts
"""
from pathlib import Path
from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('SECRET_KEY')

DEBUG = config('DEBUG', default=False, cast=bool)

GEMINI_API_KEY = config('GEMINI_API_KEY', default='')
GEMINI_API_KEY_1 = config('GEMINI_API_KEY_1', default='')
GEMINI_API_KEY_2 = config('GEMINI_API_KEY_2', default='')
GEMINI_API_KEY_3 = config('GEMINI_API_KEY_3', default='')
GEMINI_API_KEY_4 = config('GEMINI_API_KEY_4', default='')
GEMINI_API_KEY_5 = config('GEMINI_API_KEY_5', default='')
GEMINI_API_KEY_6 = config('GEMINI_API_KEY_6', default='')
GEMINI_MODEL = config('GEMINI_MODEL', default='gemini-3.5-flash-lite')

ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '.trycloudflare.com']

CSRF_TRUSTED_ORIGINS = [
    'https://*.trycloudflare.com',
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Project apps
    'accounts.apps.AccountsConfig',
    'admin_panel.apps.AdminPanelConfig',
    'staff.apps.StaffConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'srsp_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # Project-level shared templates (base.html, partials/)
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,   # har app apni templates/ folder khud dhoond legi
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'admin_panel.context_processors.notification_count',
            ],
        },
    },
]

WSGI_APPLICATION = 'srsp_project.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_USER_MODEL = 'accounts.CustomUser'
LOGIN_URL = 'login'

AUTHENTICATION_BACKENDS = [
    'accounts.auth_backends.EmailOrUsernameBackend',
    'django.contrib.auth.backends.ModelBackend',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Karachi'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = '/'
LOGIN_REDIRECT_URL = '/staff/home/'
