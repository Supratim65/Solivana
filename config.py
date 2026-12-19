import os

# Default configuration settings
# Secrets and API keys should be provided via environment variables or .env (never committed).

DEBUG = os.getenv('FLASK_DEBUG', 'false').lower() == 'true'
TESTING = False
SECRET_KEY = os.getenv('SECRET_KEY', 'development-key-change-in-production')

# Session cookie hardening
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
