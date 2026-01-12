# app/models.py
from . import db
from datetime import datetime
from flask_login import UserMixin 
from werkzeug.security import generate_password_hash, check_password_hash 
from flask_login import UserMixin
from sqlalchemy.types import Numeric
from itsdangerous import URLSafeTimedSerializer as Serializer
from app import db 
from flask import current_app

class Appel(db.Model):
    __tablename__ = 'appels'
    
    id = db.Column(db.Integer, primary_key=True)
    titre = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    date_debut = db.Column(db.Date, nullable=False)
    date_fin = db.Column(db.Date, nullable=False)
    lien_candidature = db.Column(db.String(500), unique=True, nullable=False)
    statut = db.Column(db.String(50), nullable=False, default='Actif')
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    
    candidatures = db.relationship(
        'Candidature', 
        backref='appel', 
        lazy=True, 
        cascade="all, delete-orphan"
    )
    def __repr__(self):
        return f'<Appel {self.titre}>'

class Candidat(db.Model, UserMixin):
    __tablename__ = 'candidats'

    id = db.Column(db.Integer, primary_key=True)
    prenom = db.Column(db.String(100), nullable=False)
    nom = db.Column(db.String(100), nullable=False)
    indicatif_tel = db.Column(db.String(10), nullable=False)
    telephone = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    genre = db.Column(db.String(50), nullable=False)
    date_naissance = db.Column(db.Date, nullable=False)
    region = db.Column(db.String(100), nullable=False)
    departement = db.Column(db.String(100), nullable=False)
    niveau_etudes = db.Column(db.String(100), nullable=False)
    specialite = db.Column(db.Text)
    situation_pro = db.Column(db.String(100), nullable=False)
    
    candidatures = db.relationship('Candidature', backref='candidat', lazy='dynamic')
    password_hash = db.Column(db.String(256), nullable=True) 

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    def check_password(self, password):
        if self.password_hash is None:
            return False
        return check_password_hash(self.password_hash, password)
    
    def get_reset_token(self, expires_sec=1800):
        """Génère un jeton de réinitialisation de mot de passe pour le candidat."""
        secret_key_value = current_app.config['SECRET_KEY']
        secret_key_str = str(secret_key_value)
        
        # Utilisez le salt défini pour les candidats
        safe_salt = b'candidat_reset_password_salt' 

        s = Serializer(secret_key_str.encode('utf-8'), salt=safe_salt)
        
        return s.dumps({'candidat_id': self.id})

    @staticmethod
    def verify_reset_token(token, expires_sec=1800):
        """Vérifie le jeton de réinitialisation de mot de passe pour le candidat."""
        secret_key_value = current_app.config['SECRET_KEY']
        secret_key_str = str(secret_key_value)
        
        safe_salt = b'candidat_reset_password_salt'
        
        s = Serializer(secret_key_str.encode('utf-8'), salt=safe_salt)
        
        try:
            candidat_id = s.loads(token, max_age=expires_sec)['candidat_id'] 
        except:
            return None
            
        return Candidat.query.get(candidat_id)

    def __repr__(self):
        return f'<Candidat {self.nom} {self.prenom}>'

class Candidature(db.Model):
    __tablename__ = 'candidatures'

    id = db.Column(db.Integer, primary_key=True)
    
    candidat_id = db.Column(db.Integer, db.ForeignKey('candidats.id'), nullable=False)
    appel_id = db.Column(db.Integer, db.ForeignKey('appels.id'), nullable=False)

    secteur_activite = db.Column(db.String(100), nullable=False)
    stade_projet = db.Column(db.String(100), nullable=False)
    description_projet = db.Column(db.Text, nullable=False)
    place_numerique = db.Column(db.Text, nullable=False)
    problemes_identifies = db.Column(db.Text, nullable=False)
    solution_proposee = db.Column(db.Text, nullable=False)
    proposition_valeur = db.Column(db.Text, nullable=False)
    le_marche = db.Column(db.Text, nullable=False)
    modele_economique = db.Column(db.Text, nullable=False)
    besoin_financement = db.Column(db.Text, nullable=False)
    prochaines_etapes = db.Column(db.Text, nullable=False)
    equipe = db.Column(db.Text, nullable=False)
    charte_force_n = db.Column(db.Boolean)
    
    
    motivation = db.Column(db.Text, nullable=False)
    attentes = db.Column(db.Text, nullable=False)
    disponibilite = db.Column(db.Boolean, nullable=False)
    dispo_generale = db.Column(db.String(50), nullable=False)
    
    experience_entrepreuneriale = db.Column(db.Boolean, nullable=False)
    competences_projet = db.Column(db.Text, nullable=False)

    lien_cv = db.Column(db.String(500), nullable=False)
    lien_diplome = db.Column(db.String(500))
    certifie = db.Column(db.Boolean)
    
    score_ia = db.Column(db.Numeric(5, 2))
    commentaire_ia = db.Column(db.Text)
    
    statut_selection = db.Column(db.String(50), default='Nouveau')
    date_soumission = db.Column(db.DateTime, default=datetime.utcnow)

    statut_documents = db.Column(db.String(50), default='En attente') 
    token_documents = db.Column(db.String(128), index=True, nullable=True)
    fichier_charte_signee = db.Column(db.String(255))
    fichier_cni = db.Column(db.String(255))
    fichier_domicile = db.Column(db.String(255))


    
    def __repr__(self):
        return f'<Candidature {self.id} - Appel {self.appel_id}>'
    
class Utilisateur(db.Model, UserMixin): 
    __tablename__ = 'utilisateurs'

    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(64), index=True)
    prenom = db.Column(db.String(64), index=True)
    email = db.Column(db.String(120), index=True, unique=True)
    mot_de_passe_hash = db.Column(db.String(256))
    role = db.Column(db.String(64), default='Admin') 
    date_creation = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Utilisateur {self.email}>'

    def set_password(self, password):
        self.mot_de_passe_hash = generate_password_hash(password, method='pbkdf2:sha256') 

    def check_password(self, password):
        return check_password_hash(self.mot_de_passe_hash, password)

    def get_reset_token(self, expires_sec=1800):
        secret_key_value = current_app.config['SECRET_KEY']
        secret_key_str = str(secret_key_value)
        
        safe_salt = b'reset_password_salt' 

        s = Serializer(secret_key_str.encode('utf-8'), salt=safe_salt)
        
        return s.dumps({'user_id': self.id})

    @staticmethod
    def verify_reset_token(token, expires_sec=1800): 
        secret_key_value = current_app.config['SECRET_KEY']
        secret_key_str = str(secret_key_value)
        
        safe_salt = b'reset_password_salt'
        
        s = Serializer(secret_key_str.encode('utf-8'), salt=safe_salt)
        
        try:
            user_id = s.loads(token, max_age=expires_sec)['user_id'] 
        except:
            return None
            
        return Utilisateur.query.get(user_id)
    
class Log(db.Model):
    __tablename__ = 'logs'
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('utilisateurs.id'))
    action = db.Column(db.String(100))  
    details = db.Column(db.Text)        
    ip_address = db.Column(db.String(45))
    
    user = db.relationship('Utilisateur', backref='logs')