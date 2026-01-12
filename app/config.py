import os
from dotenv import load_dotenv

# Charger les variables du fichier .env
load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-key-fallback'
    
    PERMANENT_SESSION_LIFETIME = 3600 * 24 * 365  
    SESSION_PERMANENT = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    UPLOAD_FOLDER = os.path.join(basedir, 'static/uploads')
    ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx'}
    
    HF_API_KEY = os.environ.get('HF_API_KEY')
    HF_MODEL_ID = 'sentence-transformers/all-MiniLM-L6-v2'
    HF_API_URL = f"https://api-inference.huggingface.co/models/{HF_MODEL_ID}"
    
    GROQ_API_KEY = os.environ.get('GROQ_API_KEY')
    GROQ_MODEL = 'llama-3.1-8b-instant'

    MAIL_SERVER = 'smx6.unchk.sn' 
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USE_SSL = False
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = 'noreply.forcen@unchk.sn'
    ADMINS = ['superadmin@unchk.edu.sn']