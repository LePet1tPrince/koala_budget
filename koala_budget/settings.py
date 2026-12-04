"""
Django settings for Koala Budget project.

For more information on this file, see
https://docs.djangoproject.com/en/stable/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/stable/ref/settings/
"""

import importlib.util
import os
import sys
from pathlib import Path

import environ
from celery import schedules
from corsheaders.defaults import default_headers
from django.utils.translation import gettext_lazy

# Build paths inside the project like this: BASE_DIR / "subdir".
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
env.read_env(os.path.join(BASE_DIR, ".env"))

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/stable/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env("SECRET_KEY", default="django-insecure-SyXGhP7KmQaBYkcHFP7DUyzhiYAqeZEXCC90rjLB")

# SECURITY WARNING: don"t run with debug turned on in production!
DEBUG = env.bool("DEBUG", default=True)
ENABLE_DEBUG_TOOLBAR = env.bool("ENABLE_DEBUG_TOOLBAR", default=False) and "test" not in sys.argv

# Note: It is not recommended to set ALLOWED_HOSTS to "*" in production
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["*"])


# Application definition

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.admindocs",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.sitemaps",
    "django.contrib.messages",
    "django.contrib.postgres",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.forms",
]

# Put your third-party apps here
THIRD_PARTY_APPS = [
    "allauth",  # allauth account/registration management
    "allauth.account",
    "allauth.headless",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.github",
    "django_vite",
    "allauth.mfa",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "drf_spectacular",
    "rest_framework_api_key",
    "celery_progress",
    "hijack",  # "login as" functionality
    "hijack.contrib.admin",  # hijack buttons in the admin
    "djstripe",  # stripe integration
    "whitenoise.runserver_nostatic",  # whitenoise runserver
    "waffle",
    "health_check",
    "health_check.db",
    "health_check.contrib.celery",
    "health_check.contrib.redis",
    "django_celery_beat",
]

PEGASUS_APPS = []

# Put your project-specific apps here
PROJECT_APPS = [
    "apps.subscriptions.apps.SubscriptionConfig",
    "apps.users.apps.UserConfig",
    "apps.dashboard.apps.DashboardConfig",
    "apps.api.apps.APIConfig",
    "apps.utils",
    "apps.web",
    "apps.teams.apps.TeamConfig",
    "apps.books.apps.BooksConfig",
    "apps.budget.apps.BudgetConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.journal.apps.JournalConfig",
    "apps.audit.apps.AuditConfig",
    "apps.reports.apps.ReportsConfig",
    "apps.plaid.apps.PlaidConfig",
    "apps.bank_feed.apps.BankFeedConfig",
    "apps.onboarding.apps.OnboardingConfig",
    "apps.monthly_review.apps.MonthlyReviewConfig",
    "apps.ynab_import.apps.YnabImportConfig",
    "apps.portability.apps.PortabilityConfig",
    "apps.reconciliation.apps.ReconciliationConfig",
    "apps.rules.apps.RulesConfig",
    "apps.emails.apps.EmailsConfig",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + PEGASUS_APPS + PROJECT_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.api.middleware.AuthRateLimitMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Signs in an `X-Session-Token` request (the phone app). Before everything that
    # reads `request.user` -- the audit middleware above all.
    "apps.api.middleware.SessionTokenMiddleware",
    "apps.audit.middleware.AuditUserMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "apps.teams.middleware.TeamsMiddleware",
    "apps.books.middleware.BooksMiddleware",
    "apps.web.middleware.locale.UserLocaleMiddleware",
    "apps.web.middleware.locale.UserTimezoneMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "hijack.middleware.HijackUserMiddleware",
    # After hijack: allauth's `app` endpoints must re-read the user from the token's session.
    "apps.api.middleware.HeadlessAppUserMiddleware",
    "waffle.middleware.WaffleMiddleware",
]

if ENABLE_DEBUG_TOOLBAR:
    MIDDLEWARE.insert(0, "debug_toolbar.middleware.DebugToolbarMiddleware")
    INSTALLED_APPS.append("debug_toolbar")
    INTERNAL_IPS = ["127.0.0.1"]
    try:
        import socket

        # get hostname for Docker environments
        # See https://django-debug-toolbar.readthedocs.io/en/latest/installation.html#configure-internal-ips
        hostname, _, ips = socket.gethostbyname_ex(socket.gethostname())
        # add discovered IPs plus some common defaults
        INTERNAL_IPS += [ip[: ip.rfind(".")] + ".1" for ip in ips] + ["192.168.65.1", "10.0.2.2"]
    except OSError as e:
        print(f"{e} while attempting to resolve system hostname. Using INTERNAL_IPS={INTERNAL_IPS}")

if DEBUG:
    INSTALLED_APPS.append("django_browser_reload")
    MIDDLEWARE.append("django_browser_reload.middleware.BrowserReloadMiddleware")
    # runserver reloads on file-system events instead of polling every file once a
    # second. A dev-group dependency, so only added when installed. Where events
    # don't arrive (code on a Windows drive under WSL or Docker), set
    # WATCHFILES_FORCE_POLLING=true.
    if importlib.util.find_spec("django_watchfiles"):
        INSTALLED_APPS.append("django_watchfiles")

ROOT_URLCONF = "koala_budget.urls"

# used to disable the cache in dev, but turn it on in production.
# more here: https://nickjanetakis.com/blog/django-4-1-html-templates-are-cached-by-default-with-debug-true
_DEFAULT_LOADERS = [
    "django.template.loaders.filesystem.Loader",
    "django.template.loaders.app_directories.Loader",
]

_CACHED_LOADERS = [("django.template.loaders.cached.Loader", _DEFAULT_LOADERS)]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "templates",
        ],
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.web.context_processors.project_meta",
                "apps.teams.context_processors.team",
                "apps.teams.context_processors.user_teams",
                "apps.books.context_processors.book",
                "apps.bank_feed.context_processors.inbox_count",
                "apps.bank_feed.context_processors.nav_feed_accounts",
                "apps.budget.context_processors.unassigned_pill",
                "apps.onboarding.context_processors.onboarding_rail",
                # this line can be removed if not using google analytics
                "apps.web.context_processors.google_analytics_id",
            ],
            "loaders": _DEFAULT_LOADERS if DEBUG else _CACHED_LOADERS,
        },
    },
]

WSGI_APPLICATION = "koala_budget.wsgi.application"

FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

# Database
# https://docs.djangoproject.com/en/stable/ref/settings/#databases

if "DATABASE_URL" in env:
    DATABASES = {"default": env.db()}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DJANGO_DATABASE_NAME", default="koala_budget"),
            "USER": env("DJANGO_DATABASE_USER", default="postgres"),
            "PASSWORD": env("DJANGO_DATABASE_PASSWORD", default="***"),
            "HOST": env("DJANGO_DATABASE_HOST", default="localhost"),
            "PORT": env("DJANGO_DATABASE_PORT", default="5432"),
        }
    }

# Auth and Login

# Django recommends overriding the user model even if you don"t think you need to because it makes
# future changes much easier.
AUTH_USER_MODEL = "users.CustomUser"
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "/"

# Password validation
# https://docs.djangoproject.com/en/stable/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Allauth setup

ACCOUNT_ADAPTER = "apps.teams.adapter.AcceptInvitationAdapter"
HEADLESS_ADAPTER = "apps.users.adapter.CustomHeadlessAdapter"
# `browser` is the auth SPA (cookie session + CSRF); `app` is a native client, which
# gets a session token from `/_allauth/app/v1/auth/...` and sends it as
# `X-Session-Token` (see `apps.api.middleware.SessionTokenMiddleware`).
HEADLESS_CLIENTS = ("browser", "app")
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]

ACCOUNT_EMAIL_SUBJECT_PREFIX = ""
ACCOUNT_EMAIL_UNKNOWN_ACCOUNTS = False  # don't send "forgot password" emails to unknown accounts
ACCOUNT_CONFIRM_EMAIL_ON_GET = True
ACCOUNT_UNIQUE_EMAIL = True
# This configures a honeypot field to prevent bots from signing up.
# The ID strikes a balance of "realistic" - to catch bots,
# and "not too common" - to not trip auto-complete in browsers.
# You can change the ID or remove it entirely to disable the honeypot.
ACCOUNT_SIGNUP_FORM_HONEYPOT_FIELD = "phone_number_x"
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_LOGOUT_ON_GET = True
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_LOGIN_BY_CODE_ENABLED = True
ACCOUNT_USER_DISPLAY = lambda user: user.get_display_name()  # noqa: E731

ACCOUNT_FORMS = {
    "signup": "apps.teams.forms.TeamSignupForm",
}
SOCIALACCOUNT_FORMS = {
    "signup": "apps.users.forms.CustomSocialSignupForm",
}

FRONTEND_ADDRESS = env("FRONTEND_ADDRESS", default="http://localhost:5174")
USE_HEADLESS_URLS = env.bool("USE_HEADLESS_URLS", default=False)
if USE_HEADLESS_URLS:
    # These URLs will use the React front end instead of the Django views
    HEADLESS_FRONTEND_URLS = {
        "account_confirm_email": f"{FRONTEND_ADDRESS}/account/verify-email/{{key}}",
        "account_reset_password_from_key": f"{FRONTEND_ADDRESS}/account/password/reset/key/{{key}}",
        "account_signup": f"{FRONTEND_ADDRESS}/account/signup",
    }

# needed for cross-origin CSRF
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[FRONTEND_ADDRESS])
CSRF_COOKIE_DOMAIN = env("CSRF_COOKIE_DOMAIN", default=None)
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = (*default_headers, "x-password-reset-key", "x-email-verification-key")
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[FRONTEND_ADDRESS])
SESSION_COOKIE_DOMAIN = env("SESSION_COOKIE_DOMAIN", default=None)
SESSION_COOKIE_AGE = 604800  # 1 week in seconds

# User signup configuration: "mandatory" requires users to confirm email before signing in.
# "optional" sends confirmation emails but doesn't require them. "none" skips verification.
ACCOUNT_EMAIL_VERIFICATION = env("ACCOUNT_EMAIL_VERIFICATION", default="mandatory")

AUTHENTICATION_BACKENDS = (
    # Needed to login by username in Django admin, regardless of `allauth`
    "django.contrib.auth.backends.ModelBackend",
    # `allauth` specific authentication methods, such as login by e-mail
    "allauth.account.auth_backends.AuthenticationBackend",
)

# enable social login
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APPS": [
            {
                "client_id": env("GOOGLE_CLIENT_ID", default=""),
                "secret": env("GOOGLE_SECRET_ID", default=""),
                "key": "",
            },
        ],
        "SCOPE": [
            "profile",
            "email",
        ],
        "AUTH_PARAMS": {
            "access_type": "online",
        },
    },
    "github": {
        "APPS": [
            {
                "client_id": env("GITHUB_CLIENT_ID", default=""),
                "secret": env("GITHUB_SECRET_ID", default=""),
                "key": "",
            },
        ],
        "SCOPE": [
            "user",
        ],
    },
}

# For turnstile captchas
TURNSTILE_KEY = env("TURNSTILE_KEY", default=None)
TURNSTILE_SECRET = env("TURNSTILE_SECRET", default=None)


# Internationalization
# https://docs.djangoproject.com/en/stable/topics/i18n/

LANGUAGE_CODE = "en-us"
LANGUAGE_COOKIE_NAME = "koala_budget_language"
LANGUAGES = [
    ("en", gettext_lazy("English")),
    ("fr", gettext_lazy("French")),
]
LOCALE_PATHS = (BASE_DIR / "locale",)

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/stable/howto/static-files/

STATIC_ROOT = BASE_DIR / "static_root"
STATIC_URL = "/static/"

STATICFILES_DIRS = [
    BASE_DIR / "static",
]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        # swap these to use manifest storage to bust cache when files change
        # note: this may break image references in sass/css files which is why it is not enabled by default
        # "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

# Vite Integration
DJANGO_VITE = {
    "default": {
        "dev_mode": env.bool("DJANGO_VITE_DEV_MODE", default=DEBUG),
        "manifest_path": BASE_DIR / "static" / ".vite" / "manifest.json",
    }
}

# Default primary key field type
# https://docs.djangoproject.com/en/stable/ref/settings/#default-auto-field

# future versions of Django will use BigAutoField as the default, but it can result in unwanted library
# migration files being generated, so we stick with AutoField for now.
# change this to BigAutoField if you"re sure you want to use it and aren"t worried about migrations.
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

# Removes deprecation warning for future compatibility.
# see https://adamj.eu/tech/2023/12/07/django-fix-urlfield-assume-scheme-warnings/ for details.
FORMS_URLFIELD_ASSUME_HTTPS = True

# Email setup

# default email used by your server
SERVER_EMAIL = env("SERVER_EMAIL", default="noreply@localhost:8000")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="timothylbender@gmail.com")

# The default value will print emails to the console, but you can change that here
# and in your environment.
EMAIL_BACKEND = env("EMAIL_BACKEND", default="apps.users.email_backends.DevConsoleEmailBackend")

# Mailgun configuration via django-anymail.
# Set EMAIL_BACKEND=anymail.backends.mailgun.EmailBackend in your environment to activate.
# see https://github.com/anymail/django-anymail for details.
ANYMAIL = {
    "MAILGUN_API_KEY": env("MAILGUN_API_KEY", default=None),
    "MAILGUN_SENDER_DOMAIN": env("MAILGUN_SENDER_DOMAIN", default=None),
}

EMAIL_SUBJECT_PREFIX = "[Koala Budget] "

# Django sites

SITE_ID = 1

# DRF config
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # First, so a bad `X-Session-Token` is a 401 (see the class).
        "apps.api.authentication.SessionTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
        # No `BasicAuthentication`: an email and password on every request skips MFA and
        # the sign-in rate limit (security log, WP10). Programs use an API key; the phone
        # a session token.
    ],
    "DEFAULT_PERMISSION_CLASSES": ("apps.api.permissions.IsAuthenticatedOrHasUserAPIKey",),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # A domain refusal (`apps.utils.errors.Refused`) answers `{"error": message}`.
    "EXCEPTION_HANDLER": "apps.api.exceptions.exception_handler",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 100,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/hour",
        "user": "1000/hour",
        # Endpoints that check the account password (`throttle_scope`): not a guessing oracle.
        "password_check": "10/hour",
    },
}


SPECTACULAR_SETTINGS = {
    "TITLE": "Koala Budget",
    "DESCRIPTION": "Budgeting and expense tracking app for freelancers",  # noqa: E501
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_SETTINGS": {
        "displayOperationId": True,
    },
    "PREPROCESSING_HOOKS": [
        "apps.api.schema.filter_schema_apis",
    ],
    # A choice field that allows "" (or null) references its enum directly, rather than
    # `oneOf: [Enum, BlankEnum]`: openapi-generator 7.9.0's typescript-fetch emits a
    # oneOf-of-enums model that doesn't compile (a missing `...ToJSONTyped`). The blank
    # value is documented in the field's description instead.
    "ENUM_ADD_EXPLICIT_BLANK_NULL_CHOICE": False,
    # Choice sets whose field name (`status`, `state`, `kind`...) other components
    # share: named here so they neither collide nor rename another component's enum.
    "ENUM_NAME_OVERRIDES": {
        "ImportStatusEnum": "apps.utils.progress_serializers.STATUS_CHOICES",
        "OnboardingPhaseEnum": "apps.onboarding.serializers.PHASES",
        "OnboardingQuestionKindEnum": "apps.onboarding.serializers.QUESTION_KINDS",
        "OnboardingTaskStateEnum": "apps.onboarding.serializers.TASK_STATES",
        "OnboardingTaskActionEnum": "apps.onboarding.serializers.TASK_ACTIONS",
        "OpeningBalanceAccountTypeEnum": "apps.onboarding.serializers.OPENING_ACCOUNT_TYPES",
        # nav-state's Unassigned pill (apps.budget.unassigned), under the name it had first.
        "StateEnum": ["positive", "zero", "negative"],
        # Every type the model stores (budget buckets included), and the ones a user may pick.
        "AccountTypeEnum": "apps.accounts.models.ALL_ACCOUNT_TYPE_CHOICES",
        "PickableAccountTypeEnum": "apps.accounts.models.ACCOUNT_TYPE_CHOICES",
        # The budget API's choice sets (apps/budget/api/serializers.py).
        "BudgetSectionEnum": "apps.budget.api.serializers.SECTION_KEYS",
        "BudgetAutofillActionEnum": "apps.budget.figures.AUTOFILL_ACTIONS",
        "BudgetCoverSourceEnum": "apps.budget.api.serializers.COVER_SOURCES",
        "BudgetGridActualModeEnum": "apps.budget.grid.GRID_ACTUAL_MODES",
        # Reports and the monthly review (apps/reports/serializers.py, apps/monthly_review/serializers.py).
        "ReportColumnsEnum": "apps.reports.serializers.COLUMN_CHOICES",
        "NetWorthSectionKeyEnum": "apps.reports.serializers.NET_WORTH_SECTION_KEYS",
        "ReviewBaselineEnum": "apps.monthly_review.serializers.BASELINE_IDS",
        # The goal API's (apps/budget/api/goal_serializers.py).
        "GoalStateEnum": "apps.budget.api.goal_serializers.GOAL_STATES",
        "GoalOutflowEnum": "apps.budget.api.goal_serializers.GOAL_OUTFLOWS",
        "GoalPlanStatusEnum": "apps.budget.api.goal_serializers.GOAL_PLAN_STATUSES",
        "GoalActivityKindEnum": "apps.budget.api.goal_serializers.GOAL_ACTIVITY_KINDS",
        # A rule's stored direction (the rule builder's draft keeps its own `RuleDraftDirectionEnum`).
        "RuleDirectionEnum": "apps.rules.models.Rule.DIRECTION_CHOICES",
        # Similar-transaction suggestions under the name they had first; Categorize Mode's queue adds "rule".
        "MatchTypeEnum": ["payee", "description", "similar"],
        "QueueMatchTypeEnum": ["rule", "payee", "description", "similar"],
    },
    "APPEND_COMPONENTS": {
        "securitySchemes": {"ApiKeyAuth": {"type": "apiKey", "in": "header", "name": "Authorization"}}
    },
    "SECURITY": [
        {
            "ApiKeyAuth": [],
        }
    ],
}
# Redis, cache, and/or Celery setup
if "REDIS_URL" in env:
    REDIS_URL = env("REDIS_URL")
elif "REDIS_TLS_URL" in env:
    REDIS_URL = env("REDIS_TLS_URL")
else:
    REDIS_HOST = env("REDIS_HOST", default="localhost")
    REDIS_PORT = env("REDIS_PORT", default="6379")
    REDIS_URL = f"redis://{REDIS_HOST}:{REDIS_PORT}/0"

if REDIS_URL.startswith("rediss"):
    REDIS_URL = f"{REDIS_URL}?ssl_cert_reqs=required"

DUMMY_CACHE = {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
}
REDIS_CACHE = {
    "BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": REDIS_URL,
}
CACHES = {
    "default": DUMMY_CACHE if DEBUG else REDIS_CACHE,
}

CELERY_BROKER_URL = CELERY_RESULT_BACKEND = REDIS_URL
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

FLOWER_URL = "http://localhost:5555"
FLOWER_URL_PREFIX = "flower"

# Add tasks to this dict and run `python manage.py bootstrap_celery_tasks` to create them
SCHEDULED_TASKS = {
    # Example of a crontab schedule
    # from celery import schedules
    # "daily-4am-task": {
    #     "task": "some.task.path",
    #     "schedule": schedules.crontab(minute=0, hour=4),
    # },
    # Catch up Plaid items a webhook missed. Hourly, off the top of the hour; each
    # run only touches items not synced in PLAID_SCHEDULED_SYNC_MIN_AGE_HOURS.
    "plaid-sync-catch-up": {
        "task": "apps.plaid.tasks.sync_all_plaid_items",
        "schedule": schedules.crontab(minute=23),
    },
    # Write the recurring transactions due today (the bank feed page also catches
    # up its own book when it opens). Just after midnight UTC.
    "recurring-transactions": {
        "task": "apps.bank_feed.tasks.generate_recurring_transactions",
        "schedule": schedules.crontab(minute=7, hour=0),
    },
    # Propose rules from each active book's categorization history (apps.rules.services.learning).
    "learn-rules": {
        "task": "apps.rules.tasks.learn_rules",
        "schedule": schedules.crontab(minute=41, hour=3),
    },
    # Email each book's team when spending took a category below zero (apps.emails.alerts).
    # 12:17 UTC is morning across Canada.
    "overspend-alerts": {
        "task": "apps.emails.tasks.send_overspend_alerts",
        "schedule": schedules.crontab(minute=17, hour=12),
    },
}

# Health Checks
# A list of tokens that can be used to access the health check endpoint
HEALTH_CHECK_TOKENS = env.list("HEALTH_CHECK_TOKENS", default="")

# Waffle config

WAFFLE_FLAG_MODEL = "teams.Flag"

# Pegasus config

# replace any values below with specifics for your project
PROJECT_METADATA = {
    "NAME": gettext_lazy("Koala Budget"),
    "URL": "http://localhost:8000",
    "DESCRIPTION": gettext_lazy("Budgeting with double-entry accuracy: balances that reconcile, real statements."),
    # A static path (resolved to an absolute URL by `get_image_url`): the Koala icon.
    "IMAGE": "/images/favicons/android-chrome-512x512.png",
    "KEYWORDS": "budget, budgeting app, personal finance, Canada",
    "CONTACT_EMAIL": "timothylbender@gmail.com",
}

# set this to True in production to have URLs generated with https instead of http
USE_HTTPS_IN_ABSOLUTE_URLS = env.bool("USE_HTTPS_IN_ABSOLUTE_URLS", default=False)

ADMINS = ["timothylbender@gmail.com"]

# Add your google analytics ID to the environment to connect to Google Analytics
GOOGLE_ANALYTICS_ID = env("GOOGLE_ANALYTICS_ID", default="")

# these daisyui themes are used to set the dark and light themes for the site
# they must be valid themes included in your tailwind.config.js file.
# more here: https://daisyui.com/docs/themes/
LIGHT_THEME = "koala"
DARK_THEME = "koala-dark"

# Stripe config
# modeled to be the same as https://github.com/dj-stripe/dj-stripe
# Note: don"t edit these values here - edit them in your .env file or environment variables!
# The defaults are provided to prevent crashes if your keys don"t match the expected format.
STRIPE_LIVE_PUBLIC_KEY = env("STRIPE_LIVE_PUBLIC_KEY", default="pk_live_***")
STRIPE_LIVE_SECRET_KEY = env("STRIPE_LIVE_SECRET_KEY", default="sk_live_***")
STRIPE_TEST_PUBLIC_KEY = env("STRIPE_TEST_PUBLIC_KEY", default="pk_test_***")
STRIPE_TEST_SECRET_KEY = env("STRIPE_TEST_SECRET_KEY", default="sk_test_***")
# Change to True in production
STRIPE_LIVE_MODE = env.bool("STRIPE_LIVE_MODE", False)

# djstripe settings

DJSTRIPE_FOREIGN_KEY_TO_FIELD = "id"  # change to "djstripe_id" if not a new installation
DJSTRIPE_SUBSCRIBER_MODEL = "teams.Team"
DJSTRIPE_SUBSCRIBER_MODEL_REQUEST_CALLBACK = lambda request: request.team  # noqa E731

SILENCED_SYSTEM_CHECKS = [
    "djstripe.I002",  # Pegasus uses the same settings as dj-stripe for keys, so don't complain they are here
]

if "test" in sys.argv:
    # Silence unnecessary warnings in tests
    SILENCED_SYSTEM_CHECKS.append("djstripe.I002")


# The currency the books are kept in. Nothing converts between currencies: a
# bank account in another currency is imported at face value and flagged.
BASE_CURRENCY = env("BASE_CURRENCY", default="CAD")

# Plaid config
# Note: don't edit these values here - edit them in your .env file or environment variables!
PLAID_CLIENT_ID = env("PLAID_CLIENT_ID", default="")
PLAID_SECRET = env("PLAID_SECRET", default="")
# Environment: "sandbox" or "production", or the API's URL
PLAID_ENV = env("PLAID_ENV", default="https://sandbox.plaid.com")
# Countries whose banks Plaid Link offers. Koala Budget launches in Canada, so CA
# comes first; each code must also be enabled for your client in the Plaid
# dashboard, or /link/token/create refuses it.
PLAID_COUNTRY_CODES = env.list("PLAID_COUNTRY_CODES", default=["CA", "US"])
# Plaid products requested at Link. `transactions` is available in CA and US.
PLAID_PRODUCTS = env.list("PLAID_PRODUCTS", default=["transactions"])
# Languages Plaid Link is shown in, chosen from the user's active language
# (Plaid supports both en and fr for Canadian institutions); anything else gets
# the first one.
PLAID_LINK_LANGUAGES = env.list("PLAID_LINK_LANGUAGES", default=["en", "fr"])
# Where Plaid sends this app's webhooks. Blank derives it from the Site domain
# (`/plaid/webhook/`); set it explicitly when that domain isn't public.
PLAID_WEBHOOK_URL = env("PLAID_WEBHOOK_URL", default="")
# Refuse webhooks without a valid Plaid-Verification signature. Only turn this off
# for local development against the sandbox.
PLAID_VERIFY_WEBHOOKS = env.bool("PLAID_VERIFY_WEBHOOKS", default=True)
# OAuth redirect URI, required by OAuth institutions. Must be registered in the
# Plaid dashboard. Blank sends none.
PLAID_REDIRECT_URI = env("PLAID_REDIRECT_URI", default="")
# The scheduled catch-up sync (SCHEDULED_TASKS["plaid-sync-catch-up"]): which
# items it picks up, how many per run, and how far apart it starts them.
PLAID_SCHEDULED_SYNC_MIN_AGE_HOURS = env.int("PLAID_SCHEDULED_SYNC_MIN_AGE_HOURS", default=6)
PLAID_SCHEDULED_SYNC_BATCH_SIZE = env.int("PLAID_SCHEDULED_SYNC_BATCH_SIZE", default=500)
PLAID_SCHEDULED_SYNC_STAGGER_SECONDS = env.int("PLAID_SCHEDULED_SYNC_STAGGER_SECONDS", default=2)
# How much history a newly linked bank backfills (Plaid's default is 90, the max 730).
PLAID_TRANSACTIONS_DAYS_REQUESTED = env.int("PLAID_TRANSACTIONS_DAYS_REQUESTED", default=730)

# Key(s) for encrypted model fields (apps.utils.fields.EncryptedTextField, e.g.
# PlaidItem.access_token). The default derives one from SECRET_KEY; in production
# set FIELD_ENCRYPTION_KEY to a real Fernet key, kept apart from SECRET_KEY:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# To rotate, put the new key first and keep the old ones after it, comma-separated:
# values are written with the first and read with any.
import base64  # noqa: E402
import hashlib  # noqa: E402

_default_key = base64.urlsafe_b64encode(hashlib.sha256(SECRET_KEY.encode()).digest())
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default=_default_key.decode())


# Sentry setup

# populate this to configure sentry. should take the form: "https://****@sentry.io/12345"
SENTRY_DSN = env("SENTRY_DSN", default="")


if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    _SENTRY_SCRUB_FIELDS = {
        "password", "password1", "password2", "token", "secret", "api_key",
        "access_token", "plaid_token", "account_number", "routing_number",
        "ssn", "credit_card", "card_number", "cvv",
    }
    _SENTRY_SCRUB_HEADERS = {"authorization", "cookie", "x-api-key"}

    def _sentry_before_send(event, hint):
        # Scrub sensitive request data
        request = event.get("request", {})
        for section in ("data", "cookies", "query_string"):
            if isinstance(request.get(section), dict):
                request[section] = {
                    k: "[Filtered]" if k.lower() in _SENTRY_SCRUB_FIELDS else v
                    for k, v in request[section].items()
                }
        if isinstance(request.get("headers"), dict):
            request["headers"] = {
                k: "[Filtered]" if k.lower() in _SENTRY_SCRUB_HEADERS else v
                for k, v in request["headers"].items()
            }
        # Remove user email — keep id for issue correlation
        if "user" in event and "email" in event["user"]:
            del event["user"]["email"]
        return event

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration()],
        before_send=_sentry_before_send,
        send_default_pii=False,
    )

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": '[{asctime}] {levelname} "{name}" {message}',
            "style": "{",
            "datefmt": "%d/%b/%Y %H:%M:%S",  # match Django server time format
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": env("DJANGO_LOG_LEVEL", default="INFO"),
        },
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
        "koala_budget": {
            "handlers": ["console"],
            "level": env("KOALA_BUDGET_LOG_LEVEL", default="INFO"),
        },
        "pegasus": {
            "handlers": ["console"],
            "level": env("PEGASUS_LOG_LEVEL", default="DEBUG"),
        },
    },
}


# Populate team account with default data
BOOTSTRAP_TEAM_ON_CREATE = True

# When on, the guided walkthrough builds each new team's chart of accounts from
# the questionnaire, so team bootstrap must NOT pre-create the stock one -- a team
# that already had 16 accounts before answering anything would make the questions
# cosmetic. Turning this off restores the old behaviour: bootstrap applies the
# stock template and nobody is sent through the walkthrough.
ONBOARDING_ENABLED = True

# The "Coming from YNAB?" branch on the onboarding takeover, and the standalone
# import wizard. Off switches the entry points, not the app: an import already
# running is unaffected.
YNAB_IMPORT_ENABLED = env.bool("YNAB_IMPORT_ENABLED", default=True)
# A `for_book` query with no book in context raises rather than returning an
# empty list (see `apps.books.models.BookScopedManager`).
STRICT_BOOK_CONTEXT = True

# Guided monthly review (see docs/monthly-review-plan.md). Tunables live next to
# the logic that reads them, via getattr(settings, ...) -- these are the defaults.
MONTHLY_REVIEW_ENABLED = True
MONTHLY_REVIEW_STALE_DAYS = 14
MONTHLY_REVIEW_BASELINE_MONTHS = (1, 3, 6, 12, "all")
MONTHLY_REVIEW_DRILL_LIMIT = 200

# settings.py
ICON_PICKER_PATH = "static/images/icons"

# default icon color
ICON_PICKER_COLOR = "#00bcc9"
