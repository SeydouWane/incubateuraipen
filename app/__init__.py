# app/__init__.py
from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate 
from flask_mail import Mail
from app.config import Config
import os
from datetime import datetime, date 
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
migrate = Migrate() 
csrf = CSRFProtect()

login_manager = LoginManager()
login_manager.login_view = 'main.login'
login_manager.login_message_category = 'info'

mail = Mail() 


def currency_format_filter(value):
    """
    Formats a number as FCFA currency.
    """
    if value is None:
        return "N/A"
    
    try:
        value = float(value)
        
        if value >= 1_000_000:
            formatted_value = f"{value / 1_000_000:,.1f}".replace(',', '\u00A0') + '\u00A0M'
        else:
            formatted_value = f"{value:,.0f}".replace(',', '\u00A0')

        return f"{formatted_value}\u00A0FCFA"
    except (TypeError, ValueError):
        return str(value) 

def datetime_format_filter(value, format='%d/%m/%Y'):
    """
    Formate un objet datetime ou date en utilisant strftime.
    """
    if value is None:
        return "N/A"
    try:
        return value.strftime(format)
    except AttributeError:
        return str(value)


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app) 
    csrf.init_app(app)
    

    from app.models import Candidat, Utilisateur 

    @login_manager.user_loader
    def load_user(user_id):
        user_id = int(user_id)
        
        utilisateur = Utilisateur.query.get(user_id)
        if utilisateur:
            return utilisateur
            
        candidat = Candidat.query.get(user_id)
        if candidat:
            return candidat
            
        return None

    app.jinja_env.filters['currency_format'] = currency_format_filter
    app.jinja_env.filters['strftime'] = datetime_format_filter 
    
    UPLOAD_DOCUMENTS_LEGAUX = os.path.join(app.root_path, 'uploads', 'documents_legaux')
    UPLOAD_CANDIDATURES = os.path.join(app.root_path, 'uploads', 'candidatures')
    STATIC_DOCUMENTS = os.path.join(app.root_path, 'static', 'documents')
    
    app.config['UPLOAD_DOCUMENTS_LEGAUX'] = UPLOAD_DOCUMENTS_LEGAUX
    app.config['UPLOAD_FOLDER_CANDIDAT'] = UPLOAD_CANDIDATURES
    app.config['STATIC_FOLDER'] = os.path.join(app.root_path, 'static')
    
    os.makedirs(UPLOAD_DOCUMENTS_LEGAUX, exist_ok=True)
    os.makedirs(UPLOAD_CANDIDATURES, exist_ok=True)
    os.makedirs(STATIC_DOCUMENTS, exist_ok=True) 

    from app.routes import bp 
    app.register_blueprint(bp)

    return app