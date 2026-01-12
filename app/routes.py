# app/routes.py
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, 
    current_app, abort, jsonify, send_from_directory
)
from . import db 
from .models import Appel, Utilisateur, Candidature, Candidat 
from flask_login import login_user, logout_user, current_user, login_required

from werkzeug.security import generate_password_hash
from werkzeug.utils import secure_filename 
from datetime import datetime, date 
import os 
from functools import wraps
from sqlalchemy import func 
from sqlalchemy.orm import joinedload 
from uuid import uuid4 
from .utils import send_email, save_uploaded_document_legaux
from app.services.ia_service import classer_candidatures_par_ia 
from flask_login import current_user, login_user, login_required, logout_user 
from app.models import Candidature, Candidat
from app import db
from flask_wtf.csrf import generate_csrf
from flask import current_app, send_from_directory, Blueprint
from . import csrf
from uuid import uuid4
from sqlalchemy import or_
from urllib.parse import urlparse 
from itsdangerous import URLSafeTimedSerializer as Serializer
from .models import Appel, Utilisateur, Candidature, Candidat, Log

bp = Blueprint('main', __name__)

ALLOWED_EXTENSIONS = {'pdf', 'docx', 'jpg', 'jpeg', 'png'}

# def super_admin_required(f):
#     """Décorateur pour restreindre l'accès au SuperAdmin uniquement."""
#     @wraps(f)
#     def decorated_function(*args, **kwargs):
#         if not current_user.is_authenticated or current_user.role != 'SuperAdmin':
#             flash('Accès refusé. Vous devez être Super Administrateur.', 'error')
#             return redirect(url_for('main.aipen_dashboard'))
#         return f(*args, **kwargs)
#     return decorated_function

# def admin_or_super_admin_required(f):
#     """Décorateur pour restreindre l'accès aux Admins et SuperAdmins."""
#     @wraps(f)
#     def decorated_function(*args, **kwargs):
#         if not current_user.is_authenticated or current_user.role not in ['Admin', 'SuperAdmin']:
#             flash('Accès refusé. Vous devez être Administrateur ou Super Administrateur.', 'error')
#             return redirect(url_for('main.index'))
#         return f(*args, **kwargs)
#     return decorated_function


def super_admin_required(f):
    """Décorateur pour restreindre l'accès au SuperAdmin uniquement."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Votre session a expiré ou vous avez été déconnecté. Veuillez vous reconnecter.', 'error')
            return redirect(url_for('main.login'))
        
        # Vérification si l'utilisateur est un Admin/SuperAdmin (possède l'attribut role)
        if not hasattr(current_user, 'role') or current_user.role != 'SuperAdmin':
            # Notifie la déconnexion si l'utilisateur est un Candidat loggé à la place
            role_message = "en tant que Super Administrateur." if hasattr(current_user, 'role') else "Veuillez vous reconnecter en tant qu'administrateur (session écrasée)."
            flash(f'Accès refusé. Vous devez vous connecter {role_message}', 'error')
            return redirect(url_for('main.login')) # Redirection vers la connexion Admin

        return f(*args, **kwargs)
    return decorated_function

def admin_or_super_admin_required(f):
    """Décorateur pour restreindre l'accès aux Admins et SuperAdmins."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Votre session a expiré ou vous avez été déconnecté. Veuillez vous reconnecter.', 'error')
            return redirect(url_for('main.login'))
        
        # Vérification si l'utilisateur est un Admin/SuperAdmin (possède l'attribut role)
        if not hasattr(current_user, 'role') or current_user.role not in ['Admin', 'SuperAdmin']:
            # Notifie la déconnexion si l'utilisateur est un Candidat loggé à la place
            role_message = "en tant qu'Administrateur ou Super Administrateur." if hasattr(current_user, 'role') else "Veuillez vous reconnecter en tant qu'administrateur (session écrasée)."
            flash(f'Accès refusé. Vous devez vous connecter {role_message}', 'error')
            return redirect(url_for('main.login'))
            
        return f(*args, **kwargs)
    return decorated_function

def allowed_file(filename):
    """Vérifie si l'extension du fichier est autorisée."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_uploaded_file(file_obj, subdirectory, unique_id):
    """
    Sauvegarde un objet de fichier pour les candidatures initiales (CV/Diplôme).
    """
    if file_obj and allowed_file(file_obj.filename):
        original_filename = secure_filename(file_obj.filename)
        extension = original_filename.rsplit('.', 1)[1].lower()
        
        filename = f"{unique_id}_{subdirectory}.{extension}"
        
        target_dir = os.path.join(current_app.config.get('UPLOAD_FOLDER_CANDIDAT', os.path.join(current_app.root_path, 'uploads', 'candidatures')), subdirectory)
        os.makedirs(target_dir, exist_ok=True)
        
        file_path = os.path.join(target_dir, filename)
        file_obj.save(file_path)
        
        return os.path.join('uploads', 'candidatures', subdirectory, filename)
    
    return None



@bp.route('/')
@login_required 
def index():
    """Page d'accueil publique, affichant les appels actifs."""
    appels_actifs_avec_compte = db.session.query(
        Appel, 
        func.count(Candidature.id).label('candidature_count')
    ).filter(Appel.statut == 'Actif').outerjoin(Candidature).group_by(Appel.id).all()
    
    return render_template(
        'aipen/dashboard.html', 
        appels=appels_actifs_avec_compte, 
        title='Accueil AIPEN'
    )

@bp.route('/candidature/<string:lien_id>', methods=['GET', 'POST'])
def candidature_form(lien_id):
    """Route pour afficher et soumettre le formulaire de candidature public."""
    
    chemin_complet = f"/candidature/{lien_id}" 
    appel = Appel.query.filter_by(lien_candidature=chemin_complet).first()

    if appel is None:
        flash("Cet appel à candidature n'existe pas.", 'error')
        return redirect(url_for('main.index')) 
    
    today = date.today()
    is_closed = (appel.statut != 'Actif') or (appel.date_fin and appel.date_fin < today)
    
    if appel.statut != 'Actif' and not is_closed:
        flash("Cet appel à candidature n'est plus actif.", 'error')
        return redirect(url_for('main.index')) 


    if request.method == 'GET':
        return render_template('candidats/formulaire_candidature.html', 
                               title=f"Candidature - {appel.titre}", 
                               appel=appel,
                               is_closed=is_closed) 

    if request.method == 'POST':
        
        if is_closed:
            flash("La période de candidature est terminée et ce formulaire n'accepte plus de soumissions.", 'error')
            return redirect(url_for('main.candidature_form', lien_id=lien_id))
            
        form_data_for_template = request.form
        candidature_unique_id = str(uuid4()) 
        
        lien_cv = None
        lien_diplome = None
        email = form_data_for_template.get('email', '').lower().strip() 
        
        try:
            cv_file = request.files.get('cv_file')
            diplome_file = request.files.get('diplome_file')
            
            lien_cv = save_uploaded_file(cv_file, 'cv', candidature_unique_id)
            if not lien_cv: 
                raise ValueError("Le CV est obligatoire (fichiers acceptés: PDF, DOC, DOCX) et n'a pas pu être traité ou le format est invalide.")

            lien_diplome = save_uploaded_file(diplome_file, 'diplomes', candidature_unique_id) 
            
            
            candidat = Candidat.query.filter_by(email=email).first()
            
            date_naissance_str = form_data_for_template.get('date_naissance')
            date_naissance_dt = datetime.strptime(date_naissance_str, '%Y-%m-%d').date() if date_naissance_str else None

            if candidat is None:

                candidat = Candidat(
                    prenom=form_data_for_template.get('prenom'),
                    nom=form_data_for_template.get('nom'),
                    indicatif_tel=form_data_for_template.get('indicatif_tel'),
                    telephone=form_data_for_template.get('telephone'),
                    email=email,
                    genre=form_data_for_template.get('genre'),
                    date_naissance=date_naissance_dt,
                    region=form_data_for_template.get('region'),
                    departement=form_data_for_template.get('departement'),
                    niveau_etudes=form_data_for_template.get('niveau_etudes'),
                    specialite=form_data_for_template.get('specialite'),
                    situation_pro=form_data_for_template.get('situation_pro'),
                )
                db.session.add(candidat)
                db.session.flush() 

            if Candidature.query.filter_by(candidat_id=candidat.id, appel_id=appel.id).first():
                flash("Vous avez déjà soumis une candidature pour cet appel.", 'warning')
                return redirect(url_for('main.confirmation', lien_id=lien_id))


            nouvelle_candidature = Candidature(
                candidat_id=candidat.id,
                appel_id=appel.id,
                
                secteur_activite=form_data_for_template.get('secteur_activite'),
                stade_projet=form_data_for_template.get('stade_projet'),
                description_projet=form_data_for_template.get('description_projet'),
                place_numerique=form_data_for_template.get('place_numerique'),
                problemes_identifies=form_data_for_template.get('problemes_identifies'),
                solution_proposee=form_data_for_template.get('solution_proposee'),
                proposition_valeur=form_data_for_template.get('proposition_valeur'),
                le_marche=form_data_for_template.get('le_marche'),
                modele_economique=form_data_for_template.get('modele_economique'),
                besoin_financement=form_data_for_template.get('besoin_financement'),
                prochaines_etapes=form_data_for_template.get('prochaines_etapes'),
                equipe=form_data_for_template.get('equipe'),
                charte_force_n=('charte_force_n' in form_data_for_template),
                certifie=('certifie' in form_data_for_template),
                
                motivation=form_data_for_template.get('motivation'),
                attentes=form_data_for_template.get('attentes'),
                dispo_generale=form_data_for_template.get('dispo_generale'),
                experience_entrepreuneriale=(form_data_for_template.get('experience_entrepreuneriale') == 'on'),
                competences_projet=form_data_for_template.get('competences_projet'),
                disponibilite=(form_data_for_template.get('disponibilite') == 'on'),

                lien_cv=lien_cv, 
                lien_diplome=lien_diplome,
                statut_documents='En attente', 
                statut_selection='Nouveau'
            )
            
            db.session.add(nouvelle_candidature)
            db.session.commit()
            
            flash(f"Votre candidature pour l'appel '{appel.titre}' a été reçue avec succès, {candidat.prenom} !", 'success')
            return redirect(url_for('main.confirmation', lien_id=lien_id))

        except ValueError as ve:
            db.session.rollback()
            current_app.logger.warning(f"Validation Error for {email}: {ve}")
            flash(f"Erreur de validation des données ou des fichiers: {ve}", 'error')
            
            return render_template('candidats/formulaire_candidature.html', 
                                   title=f"Candidature - {appel.titre}", 
                                   appel=appel, 
                                   form=form_data_for_template,
                                   is_closed=is_closed) 

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB ou formulaire lors de la soumission pour {email}: {e}")
            flash(f"Une erreur interne est survenue lors de la soumission. Veuillez vérifier les champs et réessayer. ({e})", 'error')
            
            return render_template('candidats/formulaire_candidature.html', 
                                   title=f"Candidature - {appel.titre}", 
                                   appel=appel, 
                                   form=form_data_for_template,
                                   is_closed=is_closed) 
        
@bp.route('/candidature/<string:lien_id>/confirmation')
def confirmation(lien_id):
    """Route de confirmation après soumission du formulaire."""
    chemin_complet = f"/candidature/{lien_id}" 
    appel = Appel.query.filter_by(lien_candidature=chemin_complet).first()

    return render_template('candidats/confirmation.html', title="Confirmation de Candidature", appel=appel)



@bp.route('/download/charte', methods=['GET'])
def telecharger_charte():
    """Permet aux candidats de télécharger le template de la charte."""
    
    static_folder = os.path.join(current_app.root_path, 'static')
    

    upload_directory = os.path.join(static_folder, 'uploads')
    
    
    file_name = 'charte.docx'
    
    return send_from_directory(
        directory=upload_directory, 
        path='charte.docx',
        as_attachment=True
    )


def save_document_uuid(file):
    """
    Sauvegarde un fichier en utilisant un UUID comme nom pour garantir l'unicité.
    Le chemin de base est tiré de la configuration Flask (UPLOAD_DOCUMENTS_LEGAUX).
    Retourne le nom de fichier unique ou None.
    """
    if not file or not file.filename:
        return None
        
    filename = secure_filename(file.filename)
    if '.' not in filename:
        return None
        
    ext = filename.rsplit('.', 1)[1].lower()
    
    unique_filename = f"{uuid4().hex}.{ext}"
    
    upload_dir = current_app.config.get('UPLOAD_DOCUMENTS_LEGAUX')
    
    if not upload_dir:
        current_app.logger.error("UPLOAD_DOCUMENTS_LEGAUX n'est pas configuré.")
        return None

    upload_path = os.path.join(upload_dir, unique_filename)
    
    os.makedirs(upload_dir, exist_ok=True)
    
    try:
        file.save(upload_path)
        return unique_filename
    except Exception as e:
        current_app.logger.error(f"Échec de la sauvegarde du document: {e}")
        return None


@bp.route('/candidature/documents/<string:token>', methods=['GET', 'POST'])

def soumettre_documents(token):
    """
    Page côté candidat pour uploader la charte signée, CNI et certificat de domicile.
    """
  
    candidature = Candidature.query.filter_by(token_documents=token).first_or_404(
        description=f"Lien de soumission invalide pour token: {token}"
    )
    
    if candidature.statut_selection != 'Présélectionné':
        flash("Cette page n'est accessible que pour les projets présélectionnés.", 'error')
        return redirect(url_for('main.index')) 
    
    if candidature.statut_documents == 'Complet':
        flash("Vos documents ont déjà été validés par l'administration.", 'info')
        return redirect(url_for('main.candidat_dashboard')) 

    if request.method == 'POST':
        
        required_files = ['charte_signee', 'cni', 'domicile']
        files = {name: request.files.get(name) for name in required_files}
        
        if not all(file and file.filename for file in files.values()):
            flash("Veuillez fournir les trois documents requis (Charte, CNI, Domicile).", 'error')
            return redirect(url_for('main.soumettre_documents', token=token))

        uploaded_filenames = {}
        all_ok = True
        
        for key, file in files.items():
            
            filename = save_document_uuid(file)
            
            if filename:
                uploaded_filenames[key] = filename
            else:
                flash(f"Erreur lors de l'enregistrement du fichier : {key}. Veuillez vérifier le format et la taille.", 'error')
                all_ok = False
                break
        
        if all_ok:
            try:
                candidature.fichier_charte_signee = uploaded_filenames['charte_signee']
                candidature.fichier_cni = uploaded_filenames['cni']
                candidature.fichier_domicile = uploaded_filenames['domicile']
                
                candidature.statut_documents = 'Soumis (Vérification)'
                db.session.commit()
                
                flash("Vos documents ont été soumis avec succès. Ils sont en cours de vérification par l'équipe AIPEN.", 'success')
                

                return redirect(url_for('main.soumettre_documents', token=token))
                
            except Exception as e:
                db.session.rollback()
                current_app.logger.error(f"Erreur DB après upload : {e}")
                flash("Erreur interne lors de la mise à jour du statut. Veuillez contacter l'assistance.", 'error')
                
    
        return redirect(url_for('main.soumettre_documents', token=token))
    
    return render_template('candidats/soumettre_documents.html', candidature=candidature)

@bp.route('/aipen/dashboard')
@login_required 
def aipen_dashboard():
    """Affiche le tableau de bord avec tous les appels."""
    
    appels_avec_compte = db.session.query(
        Appel, 
        func.count(Candidature.id).label('candidature_count')
    ).outerjoin(Candidature).group_by(Appel.id).all()

    current_year = datetime.now().year 
    
    return render_template(
        'aipen/dashboard.html', 
        title='Dashboard AIPEN', 
        appels=appels_avec_compte, 
        current_year=current_year
    )

@bp.route('/aipen/appels/creer', methods=['GET', 'POST'])
@csrf.exempt
@login_required 
def creer_appel():
    """Affiche le formulaire ou crée un nouvel appel à candidature."""
    if request.method == 'POST':
        titre = request.form.get('titre')
        description = request.form.get('description')
        date_debut = request.form.get('date_debut')
        date_fin = request.form.get('date_fin')
        statut = request.form.get('statut') or 'Actif' 

        lien_id = str(uuid4())[:8] 
        lien_candidature = f"/candidature/{lien_id}"

        try:
            date_debut = datetime.strptime(date_debut, '%Y-%m-%d').date()
            date_fin = datetime.strptime(date_fin, '%Y-%m-%d').date()

            nouveau_appel = Appel(
                titre=titre,
                description=description,
                date_debut=date_debut,
                date_fin=date_fin,
                lien_candidature=lien_candidature,
                statut=statut
            )
            db.session.add(nouveau_appel)
            db.session.commit()
            
            flash(f'Appel "{titre}" créé avec succès! Lien: {lien_candidature}', 'success')
            return redirect(url_for('main.aipen_dashboard')) 

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB création appel: {e}")
            flash(f"Erreur lors de la création de l'appel: {e}", 'error')
            return redirect(url_for('main.creer_appel'))

    return render_template('aipen/creer_appel.html', title='Créer Appel')


@bp.route('/aipen/appels/modifier/<int:appel_id>', methods=['GET', 'POST'])
@csrf.exempt
@login_required 
def modifier_appel(appel_id):
    """Affiche le formulaire ou met à jour un appel existant."""
    appel = Appel.query.get_or_404(appel_id)

    if request.method == 'POST':
        try:
            appel.titre = request.form.get('titre')
            appel.description = request.form.get('description')
            
            appel.date_debut = datetime.strptime(request.form.get('date_debut'), '%Y-%m-%d').date()
            appel.date_fin = datetime.strptime(request.form.get('date_fin'), '%Y-%m-%d').date()
            
            appel.statut = request.form.get('statut') or 'Actif' 
            
            db.session.commit()
            flash(f"L'appel '{appel.titre}' a été mis à jour avec succès.", 'success')
            return redirect(url_for('main.aipen_dashboard')) 

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB modification appel: {e}")
            flash(f"Erreur lors de la mise à jour de l'appel: {e}", 'error')
            
    return render_template('aipen/modifier_appel.html', title=f"Modifier {appel.titre}", appel=appel)


@bp.route('/aipen/appels/supprimer/<int:appel_id>', methods=['POST'])
@csrf.exempt
@super_admin_required 
def supprimer_appel(appel_id):
    appel = Appel.query.get_or_404(appel_id)
    titre_archive = appel.titre # On garde le titre pour le message flash et le log
    
    try:
        db.session.delete(appel)
        
        # --- AJOUT DU LOG ---
        nouveau_log = Log(
            user_id=current_user.id,
            action="Suppression",
            details=f"A supprimé l'appel : {titre_archive} (ID: {appel_id}) et ses candidatures liées.",
            ip_address=request.remote_addr
        )
        db.session.add(nouveau_log)
        # --------------------
        
        db.session.commit()
        flash(f"L'appel '{titre_archive}' et toutes les candidatures associées ont été supprimés.", 'success')
        
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Erreur lors de la suppression de l'appel {appel_id}: {str(e)}")
        flash("Impossible de supprimer cet appel. Vérifiez les dépendances en base de données.", 'error')

    return redirect(url_for('main.aipen_dashboard'))



@bp.route('/aipen/login', methods=['GET', 'POST'])
def login():
    """Gère la connexion des administrateurs."""
    
    if current_user.is_authenticated:

        user_name = current_user.prenom or "un utilisateur"
        logout_user()
        flash(f"Déconnexion automatique de {user_name} : Veuillez vous connecter en tant qu'administrateur.", 'info')


    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        remember = True if request.form.get('remember') else False

        user = Utilisateur.query.filter_by(email=email).first()
        
        if user is None or not user.check_password(password):
            flash('Email ou mot de passe invalide', 'error')
            return redirect(url_for('main.login'))

        if user.role not in ['Admin', 'SuperAdmin']:
            flash('Accès refusé : Cette connexion est réservée aux administrateurs.', 'error')
            return redirect(url_for('main.login'))
        
        login_user(user, remember=remember)
        flash(f'Bienvenue, Administrateur {user.prenom} !', 'success')
        return redirect(url_for('main.aipen_dashboard'))

    return render_template('auth/login.html', title='Connexion AIPEN')




def is_safe_url(target):
    """Vérifie que l'URL cible est sûre pour la redirection."""
    ref_url = urlparse(request.host_url)
    test_url = urlparse(target)
    
    return (
        test_url.scheme in ('http', 'https', '') and
        test_url.netloc == ref_url.netloc
    )


@bp.route('/aipen/logout')
def logout():
    """Déconnecte l'utilisateur et redirige en fonction de son rôle."""
    
    # 1. On vérifie le rôle AVANT la déconnexion
    # On suppose que votre modèle Utilisateur (Admin) a un attribut 'role' 
    # ou que vous pouvez les distinguer des Candidats
    is_admin = False
    if current_user.is_authenticated:
        # Vérification si c'est un Admin/SuperAdmin
        if hasattr(current_user, 'role') and current_user.role in ['Admin', 'SuperAdmin']:
            is_admin = True

    logout_user()
    
    # 3. Redirection logique
    next_page = request.args.get('next')
    if next_page and is_safe_url(next_page):
        return redirect(next_page)

    # Si c'était un admin, on le renvoie vers le login admin
    if is_admin:
        return redirect(url_for('main.login')) 
    
    # Sinon (candidat ou autre), vers le login général ou l'index
    return redirect(url_for('main.login_general'))


@bp.route('/aipen/admin/create', methods=['GET', 'POST'])
@csrf.exempt
@super_admin_required 
def creer_admin():
    """Permet au SuperAdmin de créer de nouveaux administrateurs et leur envoie les identifiants par email."""
    if request.method == 'POST':
        nom = request.form.get('nom').strip()
        prenom = request.form.get('prenom').strip()
        email = request.form.get('email').lower().strip()
        
        if not email.endswith('@unchk.edu.sn'):
            flash('L\'email doit obligatoirement se terminer par @unchk.edu.sn.', 'error')
            return redirect(url_for('main.creer_admin'))

        if Utilisateur.query.filter_by(email=email).first():
            flash('Un administrateur avec cet email existe déjà.', 'error')
            return redirect(url_for('main.creer_admin'))

        initiales = nom[0].upper() + prenom[0].upper()
        default_password = f"{initiales.lower()}aipen2025" 

        new_admin = Utilisateur(
            nom=nom,
            prenom=prenom,
            email=email,
            role='Admin'
        )
        new_admin.set_password(default_password)

        try:
            db.session.add(new_admin)
            db.session.commit()
            

            lien_connexion_admin = url_for('main.login', _external=True) 

            send_email(
                to=[new_admin.email],
                subject="Création de Votre Compte Administrateur FORCE-N",
                template='email/admin_creation.html', 
                admin=new_admin,
                password=default_password,
                lien_connexion=lien_connexion_admin
            )
            
            flash(f"L'administrateur {prenom} a été créé. Un e-mail contenant les identifiants a été envoyé à {email}.", 'success')
            
            return redirect(url_for('main.aipen_dashboard'))
            
        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB création admin: {e}")
            flash(f"Erreur interne lors de la création de l'administrateur.", 'error')

    # Si GET
    return render_template('auth/creer_admin.html', title='Créer un Administrateur')
    

@bp.route('/aipen/reset_password', methods=['GET', 'POST'])
def reset_request():
    """Gère la demande de réinitialisation de mot de passe."""
    
    if current_user.is_authenticated:
        return redirect(url_for('main.aipen_dashboard'))

    if request.method == 'POST':
        email = request.form.get('email')
        user = Utilisateur.query.filter_by(email=email).first()
        
        if user and user.role in ['Admin', 'SuperAdmin']:
            
            token = user.get_reset_token() 
            
            try:
                lien_reset = url_for('main.reset_token', token=token, _external=True)
                
                send_email( 
                    to=[user.email],
                    subject="Réinitialisation de Mot de Passe FORCE-N",
                    template='email/reset_password.html', 
                    user=user,
                    token=token,
                    lien_reset=lien_reset
                )
                
                
                flash("Si l'email existe et est un compte administrateur, un lien de réinitialisation a été envoyé.", 'info')

            except Exception as e:
                current_app.logger.error(f"Erreur d'envoi d'email MPO Admin à {user.email}: {e}")
                flash("Erreur lors de l'envoi de l'e-mail. Veuillez contacter l'assistance.", 'error')
        
        else:
            
            flash("Si l'email existe et est un compte administrateur, un lien de réinitialisation a été envoyé.", 'info')


        return redirect(url_for('main.login'))


    csrf_token_value = generate_csrf()
    
    return render_template(
        'auth/reset_request.html', 
        title='Mot de Passe Oublié', 
        csrf_token=csrf_token_value 
    )


@bp.route('/aipen/reset_password/<token>', methods=['GET', 'POST'])
def reset_token(token):
    """Permet à l'utilisateur de définir un nouveau mot de passe via le token."""
    
    if current_user.is_authenticated:
        return redirect(url_for('main.aipen_dashboard'))

    user = Utilisateur.verify_reset_token(token) 
    
    if user is None:
        flash('Le lien de réinitialisation est invalide ou a expiré.', 'error')
        return redirect(url_for('main.reset_request'))

    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", 'error')
            return render_template('auth/reset_token.html', title='Définir un Nouveau Mot de Passe', token=token)
        
        try:
            user.set_password(password) 
            db.session.commit()
            
            flash('Votre mot de passe a été mis à jour avec succès.', 'success')
            return redirect(url_for('main.login'))

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB reset password pour {user.email}: {e}")
            flash('Erreur interne lors de la mise à jour du mot de passe.', 'error')
            
    return render_template('auth/reset_token.html', title='Définir un Nouveau Mot de Passe', token=token)



@bp.route('/admin/appel/<int:appel_id>/candidatures')
@login_required 
@admin_or_super_admin_required 
def voir_candidatures_appel(appel_id):
    """Affiche la liste des candidatures pour un appel donné."""

    appel = Appel.query.get_or_404(appel_id)
    
    candidatures = Candidature.query.options(
        db.joinedload(Candidature.candidat)
    ).filter_by(appel_id=appel_id).order_by(Candidature.score_ia.desc()).all()
    
    return render_template(
        'admin/candidatures_par_appel.html',
        appel=appel,
        candidatures=candidatures,
        title=f"Candidatures pour {appel.titre}"
    )

@bp.route('/admin/candidature/<int:candidature_id>')
@login_required
@admin_or_super_admin_required 
def detail_candidature(candidature_id):
    """Affiche les détails d'une candidature."""

    candidature = Candidature.query.options(
        db.joinedload(Candidature.candidat), 
        db.joinedload(Candidature.appel)
    ).get_or_404(candidature_id)

    return render_template('admin/detail_candidature.html', candidature=candidature, title="Détails Candidature")

# app/routes.py (ou l'emplacement de votre route)

@bp.route('/admin/appel/<int:appel_id>/ia_ranking', methods=['POST'])
@login_required 
@admin_or_super_admin_required
def lancer_classement_ia(appel_id):
    """
    Déclenche l'appel au service IA pour classer les candidatures n'ayant pas encore de score IA.
    """
    
    appel = Appel.query.get_or_404(appel_id)
    
    candidatures_a_traiter = Candidature.query.filter_by(
        appel_id=appel_id,
        score_ia=None 
    ).all()
    
    if not candidatures_a_traiter:
        flash("Toutes les candidatures pour cet appel ont déjà un score IA.", 'info')
        return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))
    
    try:
        candidatures_classees = classer_candidatures_par_ia(appel.description, candidatures_a_traiter)
 
        for c in candidatures_classees:
            db.session.add(c) 
            
        db.session.commit()

        flash(f"Classement IA mis à jour avec succès pour {len(candidatures_a_traiter)} nouvelle(s) candidature(s) !", 'success')
    
    except Exception as e:
        db.session.rollback()
        
        error_message = f"Erreur lors du classement IA pour l'appel {appel_id}: {e}"
        current_app.logger.error(error_message)
        current_app.logger.error(traceback.format_exc()) 
        
        flash("Erreur critique lors du classement IA. Vérifiez les logs pour plus de détails.", 'error')


    return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))

@bp.route('/admin/appel/<int:appel_id>/select_mass', methods=['POST'])
@login_required 
@admin_or_super_admin_required
def selection_masse(appel_id):
    """Met à jour le statut des candidatures basées sur un seuil de score IA."""
    
    score_seuil = request.form.get('score_seuil', type=int)
    statut = request.form.get('nouveau_statut')

    if score_seuil is None or not (0 <= score_seuil <= 100) or not statut:
        message = "Veuillez saisir un seuil de score valide (entre 0 et 100) et un statut."
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': message, 'category': 'error'}), 400
        flash(message, 'error')
        return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))

    try:
        candidatures_a_selectionner = Candidature.query.filter_by(appel_id=appel_id).filter(
            Candidature.score_ia >= score_seuil
        ).order_by(
            Candidature.score_ia.desc()
        ).all()
        
        count_updated = 0
        
        if not candidatures_a_selectionner:
            message = f"Aucune candidature n'atteint le Score IA de {score_seuil} % pour cet appel."
            if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'success': True, 'message': message, 'category': 'warning'}), 200
            flash(message, 'warning')
            return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))


        for cand in candidatures_a_selectionner:
            if cand.statut_selection != statut:
                cand.statut_selection = statut
                count_updated += 1

        db.session.commit()
        message = f"{count_updated} candidatures (Score IA $\ge$ {score_seuil} %) ont été mises à jour au statut '{statut}'."
        
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': True, 'message': message, 'category': 'success'}), 200
        
        flash(message, 'success')
        return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))

    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Erreur Sélection Masse (Seuil): {e}")
        error_message = f"Erreur critique lors de l'application de la sélection de masse."
        
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'message': error_message, 'category': 'error'}), 500

        flash(error_message, 'error')
        return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))

@bp.route('/admin/candidature/<int:candidature_id>/update_statut', methods=['POST'])
@login_required
@admin_or_super_admin_required
def modifier_statut_unitaire(candidature_id):
    """Permet de modifier le statut d'une seule candidature."""
    
    nouveau_statut = request.form.get('statut')
    candidature = Candidature.query.get_or_404(candidature_id)

    if not nouveau_statut:
        flash("Veuillez fournir un statut valide.", 'error')
        return redirect(url_for('main.detail_candidature', candidature_id=candidature_id))

    try:
        candidature.statut_selection = nouveau_statut
        db.session.commit()
        flash(f"Le statut de la candidature a été mis à jour à '{nouveau_statut}'.", 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Erreur DB mise à jour statut unitaire: {e}")
        flash("Erreur lors de la mise à jour du statut.", 'error')

    return redirect(url_for('main.detail_candidature', candidature_id=candidature_id))

@bp.route('/admin/appel/<int:appel_id>/selection')
@login_required 
@admin_or_super_admin_required
def projets_selectionnes(appel_id):
    """
    Affiche uniquement les candidatures qui ont le statut 'Présélectionné' avec pagination.
    """
    
    appel = Appel.query.get_or_404(appel_id)
    
    
    page = request.args.get('page', 1, type=int)
    per_page = 20 
    
    query = Candidature.query.options(
        joinedload(Candidature.candidat)
    ).filter_by(appel_id=appel_id, statut_selection='Présélectionné')
    
    filtre_statut_docs = request.args.get('statut_docs')
    filtre_statut_mail = request.args.get('statut_mail')
    email_search_term = request.args.get('email_search') 

    if filtre_statut_docs and filtre_statut_docs != 'all':
        if filtre_statut_docs == 'En attente':
             query = query.filter(
                 or_(
                     Candidature.statut_documents == 'En attente',
                     Candidature.statut_documents.is_(None)
                 )
             )
        else:
             query = query.filter(Candidature.statut_documents == filtre_statut_docs)

    if filtre_statut_mail and filtre_statut_mail != 'all':
        if filtre_statut_mail == 'non_envoye':
             query = query.filter(Candidature.date_email_selection.is_(None))
        elif filtre_statut_mail == 'envoye':
             query = query.filter(Candidature.date_email_selection.isnot(None))

    if email_search_term:
        query = query.join(Candidature.candidat).filter(
            Candidat.email.ilike(f'%{email_search_term}%')
        )
    
    query = query.order_by(Candidature.score_ia.desc())
    
    pagination_obj = query.paginate(page=page, per_page=per_page, error_out=False)
    
    return render_template(
        'aipen/projets_selectionnes.html',
        appel=appel,
        pagination_obj=pagination_obj, 
        title=f"Sélection pour {appel.titre}"
    )

@bp.route('/admin/candidature/<int:candidature_id>/retirer_selection', methods=['POST'])
@login_required
@admin_or_super_admin_required
def retirer_selection(candidature_id):
    """Retire une candidature de la sélection (statut 'Présélectionné') et la renvoie au statut 'Nouveau'."""
    
    candidature = Candidature.query.get_or_404(candidature_id)
    appel_id = candidature.appel_id 

    try:
        candidature.statut_selection = 'Nouveau' 
        db.session.commit()
        
        flash(f"Le projet de {candidature.candidat.prenom} a été retiré de la sélection. Statut remis à 'Nouveau'.", 'warning')
        
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Erreur lors du retrait de sélection: {e}")
        flash("Erreur lors du retrait de la sélection.", 'error')

    return redirect(url_for('main.voir_candidatures_appel', appel_id=appel_id))

@bp.route('/aipen/selection/<int:appel_id>/notifier', methods=['POST'])
@login_required 
@admin_or_super_admin_required
def envoyer_mail_selection_masse(appel_id):
    """
    Envoie un email de notification de présélection, génère un token de soumission de documents.
    """
    appel = Appel.query.get_or_404(appel_id)
    
    candidatures = Candidature.query.filter(
        Candidature.appel_id == appel_id, 
        Candidature.statut_selection == 'Présélectionné',
        Candidature.statut_documents.in_(['En attente', 'Notifié']) 
    ).all()
    
    emails_envoyes = 0
    
    for cand in candidatures:
        
        if not cand.token_documents:
            cand.token_documents = str(uuid4()) 
        
        cand.statut_documents = 'Notifié' 
        
        try:
            
            lien_soumission_securise = url_for('main.soumettre_documents', token=cand.token_documents, _external=True)

            send_email(
                to=[cand.candidat.email],
                subject="Félicitations : Candidature Présélectionnée par FORCE-N",
                template='email/selection_notif.html',
                candidat=cand.candidat,
                token=cand.token_documents, 
                appel=cand.appel,
                lien_soumission=lien_soumission_securise 
            )
            
            emails_envoyes += 1
            
        except Exception as e:
            current_app.logger.error(f"Erreur d'envoi à {cand.candidat.email}: {e}")
            
    db.session.commit()
    flash(f"Notification envoyée à {emails_envoyes} porteurs de projets. Statut documents mis à 'Notifié'.", 'success')
    return redirect(url_for('main.projets_selectionnes', appel_id=appel_id))

@bp.route('/aipen/stats')
@login_required 
@admin_or_super_admin_required
def stats_publiques():
    """Calcule et affiche les statistiques publiques pour l'AIPEN."""
    
    total_applications = db.session.query(func.count(Candidature.id)).scalar()
    
    preselected_count = db.session.query(func.count(Candidature.id)).filter(
        Candidature.statut_selection == 'Présélectionné' 
    ).scalar() or 0
    
    active_calls_count = db.session.query(func.count(Appel.id)).filter(
        Appel.statut == 'Actif'
    ).scalar() or 0
    
    taux_usd_fcfa = 600 
    montant_par_projet_usd = 1000 
    
    total_funding_attributed = preselected_count * montant_par_projet_usd * taux_usd_fcfa if preselected_count else 0
    
    sector_results = db.session.query(
        Candidature.secteur_activite, func.count(Candidature.id)
    ).group_by(Candidature.secteur_activite).all()
    
    sector_data = {secteur: count for secteur, count in sector_results}
    
    stats_data = {
        'active_calls_count': active_calls_count,
        'total_applications': total_applications,
        'preselected_count': preselected_count,
        'sector_data': sector_data, 
        'total_funding_attributed': total_funding_attributed,
    }

    return render_template('aipen/stats.html', title='Statistiques Publiques', stats=stats_data)



@bp.route('/admin/utilisateurs')
@super_admin_required
def gestion_utilisateurs():
    """Affiche la liste de tous les utilisateurs (Admins et SuperAdmins)."""
    
    try:
        utilisateurs = Utilisateur.query.filter(Utilisateur.id != current_user.id).order_by(Utilisateur.nom).all()
    except NameError:
        utilisateurs = [] 
        flash("Le modèle 'Utilisateur' n'est pas accessible. Assurez-vous qu'il est importé.", 'error')
    
    return render_template(
        'admin/gestion_utilisateurs.html', 
        title='Gestion des Utilisateurs', 
        utilisateurs=utilisateurs
    )

@bp.route('/admin/utilisateur/supprimer/<int:user_id>', methods=['POST'])
@super_admin_required
def supprimer_utilisateur(user_id):
    """Supprime un utilisateur spécifique."""
    user = Utilisateur.query.get_or_404(user_id)
    
    if user.role == 'SuperAdmin':
        flash("Il est interdit de supprimer un autre Super Administrateur.", 'error')
        return redirect(url_for('main.gestion_utilisateurs'))

    try:
        db.session.delete(user)
        db.session.commit()
        flash(f"L'utilisateur {user.prenom} {user.nom} a été supprimé.", 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Erreur DB suppression utilisateur: {e}")
        flash(f"Erreur lors de la suppression de l'utilisateur: {e}", 'error')

    return redirect(url_for('main.gestion_utilisateurs'))

@bp.route('/admin/utilisateur/modifier_role/<int:user_id>/<string:new_role>', methods=['POST'])
@super_admin_required
def modifier_role_utilisateur(user_id, new_role):
    """Modifie le rôle d'un utilisateur (Admin <-> SuperAdmin)."""
    user = Utilisateur.query.get_or_404(user_id)
    
    if new_role not in ['Admin', 'SuperAdmin']:
        flash(f"Rôle invalide: {new_role}", 'error')
        return redirect(url_for('main.gestion_utilisateurs'))

    if user.id == current_user.id:
        flash("Vous ne pouvez pas modifier votre propre rôle ici.", 'error')
        return redirect(url_for('main.gestion_utilisateurs'))
    
    try:
        user.role = new_role
        db.session.commit()
        flash(f"Le rôle de {user.prenom} {user.nom} a été mis à jour à '{new_role}'.", 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Erreur DB modification rôle: {e}")
        flash(f"Erreur lors de la modification du rôle: {e}", 'error')
        
    return redirect(url_for('main.gestion_utilisateurs'))


@bp.route('/download/document/<filename>', methods=['GET'])
@login_required 
def download_document(filename):
    """Permet à l'administrateur de télécharger un document légal."""
    
    is_authorized = Candidature.query.filter(
        (Candidature.fichier_charte_signee == filename) |
        (Candidature.fichier_cni == filename) |
        (Candidature.fichier_domicile == filename)
    ).first()
    
    if not filename or not is_authorized:
        flash('Fichier non trouvé ou accès non autorisé.', 'error')
        appel_id_safe = is_authorized.appel_id if is_authorized else 1
        return redirect(url_for('main.projets_selectionnes', appel_id=appel_id_safe)) 
        
    directory = current_app.config['UPLOAD_DOCUMENTS_LEGAUX']
    
    try:
        return send_from_directory(
            directory=directory,
            path=filename,
            as_attachment=True 
        )
    except FileNotFoundError:
        flash('Erreur de serveur : le fichier existe en base mais pas sur le disque.', 'error')
        return redirect(url_for('main.projets_selectionnes', appel_id=is_authorized.appel_id))

@bp.route('/candidature/<int:candidature_id>/notify', methods=['POST'])
@login_required 
def envoyer_mail_selection_individuel(candidature_id):
    """Envoie l'e-mail de notification/demande de documents à un seul candidat."""
    candidature = Candidature.query.get_or_404(candidature_id)
    
    if candidature.statut_selection != 'Présélectionné':
        
        flash("Cette candidature n'est pas au statut 'Présélectionné'.", 'warning')
        return redirect(url_for('main.projets_selectionnes', appel_id=candidature.appel_id))
    
    try:
        if not candidature.token_documents:
             candidature.token_documents = str(uuid4()) 
             db.session.commit() 
            
        
        charte_path = os.path.join(current_app.config['STATIC_FOLDER'], 'documents', 'Charte_FORCE_N.pdf') 
        
        send_email(
            to=[candidature.candidat.email],
            subject="Félicitations : Candidature Présélectionnée par FORCE-N",
            template='email/selection_notif.html',
            candidat=candidature.candidat,
            token=candidature.token_documents, 
            appel=candidature.appel,
        )
        
        flash(f"L'e-mail de notification de présélection a été envoyé avec succès à {candidature.candidat.prenom} (Token: {candidature.token_documents}).", 'success')
    except Exception as e:
        flash(f"Erreur lors de l'envoi de l'e-mail. Vérifiez la configuration MAIL_ (Erreur: {e}).", 'error')
        
    return redirect(url_for('main.projets_selectionnes', appel_id=candidature.appel_id))

@bp.route('/candidature/<int:candidature_id>/validate_docs', methods=['POST'])
@login_required
def valider_documents(candidature_id):
    """Valide les documents soumis par le candidat."""
    candidature = Candidature.query.get_or_404(candidature_id)

    if not (candidature.fichier_charte_signee and candidature.fichier_cni and candidature.fichier_domicile):
        flash("La validation est impossible: au moins un document obligatoire est manquant.", 'error')
        return redirect(url_for('main.detail_candidature', candidature_id=candidature.id)) 

    candidature.statut_documents = 'Complet'
    db.session.commit()
    flash(f"Documents de {candidature.candidat.prenom} validés et statut mis à 'Complet'. Le candidat doit être notifié par e-mail.", 'success')

    return redirect(url_for('main.detail_candidature', candidature_id=candidature.id))

@bp.route('/candidature/<int:candidature_id>/reject_docs', methods=['POST'])
@login_required
def rejeter_documents(candidature_id):
    """Rejette les documents soumis, demandant au candidat de les renvoyer."""
    candidature = Candidature.query.get_or_404(candidature_id)
    
    candidature.statut_documents = 'Rejeté'
    db.session.commit()
    flash(f"Documents de {candidature.candidat.prenom} rejetés. Statut mis à 'Rejeté'. Le candidat doit être notifié par e-mail.", 'warning')
    
    return redirect(url_for('main.detail_candidature', candidature_id=candidature.id))

def save_document(file, folder):
    """
    Sauvegarde un fichier dans le dossier spécifié, lui donnant un nom unique 
    basé sur UUID pour éviter les collisions.
    Retourne le nom de fichier unique généré ou None en cas d'échec/fichier vide.
    """
    if file and file.filename:
        try:
            filename = secure_filename(file.filename)
            
            if '.' not in filename:
                return None
                
            ext = filename.rsplit('.', 1)[1].lower()
            
            unique_filename = f"{uuid4().hex}.{ext}"
            
            upload_path = os.path.join(current_app.config['UPLOAD_DOCUMENTS_LEGAUX'], unique_filename)
            
            os.makedirs(current_app.config['UPLOAD_DOCUMENTS_LEGAUX'], exist_ok=True)
            
            file.save(upload_path)
            current_app.logger.info(f"Fichier sauvegardé: {unique_filename} pour {file.filename}")
            return unique_filename
        
        except Exception as e:
            current_app.logger.error(f"Échec de la sauvegarde du document: {e}")
            return None
    return None

@bp.route('/documents/upload/<string:token>', methods=['GET', 'POST'])
@csrf.exempt
def documents_upload_form(token):
    """
    Gère l'affichage et la soumission des documents légaux par un candidat présélectionné.
    L'accès est contrôlé par un token unique contenu dans l'URL.
    """
    candidature = Candidature.query.filter_by(token_documents=token).first()
    
    if candidature is None:
        flash("Lien de soumission invalide. Veuillez vérifier le lien reçu par e-mail.", 'error')
        return redirect(url_for('main.index')) 
        
    candidat = candidature.candidat

   
    if candidat.password_hash is None:
        current_app.logger.info(f"DEBUG DOCS: Redirect -> creer_mot_de_passe (MP absent) pour token {token}")
        return redirect(url_for('main.creer_mot_de_passe', token=token))

    if current_user.is_authenticated and current_user.id != candidat.id:
        logout_user() 
        flash("Vous avez été déconnecté car vous tentiez d'accéder à un dossier non autorisé.", 'warning')
        
    if not current_user.is_authenticated:
        current_app.logger.info(f"DEBUG DOCS: Redirect -> login_docs (Pas Authentifié) pour token {token}")
        return redirect(url_for('main.candidat_login_docs', token=token))


    if candidature.statut_selection != 'Présélectionné':
        flash("Cette candidature n'est pas au statut 'Présélectionné' et n'est pas éligible à la soumission de documents légaux.", 'error')
        return redirect(url_for('main.candidat_dashboard'))
    
    if candidature.statut_documents == 'Complet':
        flash("Vos documents ont déjà été soumis et validés par l'administration. Merci.", 'success')
        return redirect(url_for('main.candidat_dashboard')) 
    
    if candidature.statut_documents == 'Soumis (Vérification)':
        flash("Vos documents sont **en cours de vérification** par l'équipe FORCE-N. Vous ne pouvez pas les modifier pour l'instant.", 'info')

   
    if request.method == 'POST':
        if candidature.statut_documents == 'Soumis (Vérification)':
            flash("La soumission n'est pas autorisée tant que la vérification est en cours.", 'warning')
            return redirect(url_for('main.documents_upload_form', token=token))

        try:
            charte_file = request.files.get('charte_signee')
            cni_file = request.files.get('cni') 
            domicile_file = request.files.get('domicile')
            
            if not charte_file or not cni_file or not domicile_file:
                 raise ValueError("Veuillez fournir la **Charte signée**, la **CNI** et le **Justificatif de domicile**.")
            
            charte_filename = save_document(charte_file, current_app.config['UPLOAD_DOCUMENTS_LEGAUX'])
            cni_filename = save_document(cni_file, current_app.config['UPLOAD_DOCUMENTS_LEGAUX'])
            domicile_filename = save_document(domicile_file, current_app.config['UPLOAD_DOCUMENTS_LEGAUX'])

            if charte_filename and cni_filename and domicile_filename:
                candidature.fichier_charte_signee = charte_filename
                candidature.fichier_cni = cni_filename
                candidature.fichier_domicile = domicile_filename
                
                candidature.statut_documents = 'Soumis (Vérification)' 
                db.session.commit()
                
                # TODO: Envoyer l'email de confirmation de soumission au candidat
                # TODO: Envoyer l'email de notification à l'administrateur
                
                flash("Vos documents ont été soumis avec succès. Ils sont maintenant en cours de vérification.", 'success')
            else:
                raise Exception("Erreur lors de la sauvegarde des fichiers sur le serveur. Veuillez réessayer.")

            return redirect(url_for('main.documents_upload_form', token=token)) 

        except ValueError as e:
            db.session.rollback()
            flash(f"Erreur lors de l'upload: {e}", 'error')
            
        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB/Upload pour token {token}: {e}")
            flash("Une erreur interne est survenue lors de la soumission. Veuillez réessayer.", 'error')
        
        return redirect(url_for('main.documents_upload_form', token=token))

   
    current_app.logger.info(f"DEBUG DOCS: Atteint le rendu pour token {token}. Statut: {candidature.statut_documents}")
    return render_template('candidats/soumettre_documents.html',
                           title="Soumission des Documents Légaux",
                           candidature=candidature)


@bp.route('/candidat/dashboard')
@login_required 
def candidat_dashboard():
    candidatures = Candidature.query.filter_by(candidat_id=current_user.id).all()
    
    return render_template('candidats/dashboard.html',
                           title="Espace Candidat",
                           today=date.today(),
                           candidature_date_now=date.today(),
                           candidatures=candidatures)

@bp.route('/candidat/login_docs/<string:token>', methods=['GET', 'POST']) 
def candidat_login_docs(token):
    
    print(f"*** DEBUG LOGIN DOCS : DEBUT D'EXECUTION pour token {token}") 

    candidature = Candidature.query.filter_by(token_documents=token).first_or_404()
    candidat = candidature.candidat

    
    if current_user.is_authenticated and current_user.id != candidat.id:
        logout_user()
        print(f"DEBUG LOGIN: Déconnexion agressive pour token {token}")

    
    if current_user.is_authenticated and current_user.id == candidat.id:
        print(f"DEBUG LOGIN: Redirect -> documents_upload_form (Authentifié OK) pour token {token}")
        return redirect(url_for('main.documents_upload_form', token=token))
        
    
    if candidat.password_hash is None:
        print(f"DEBUG LOGIN: Redirect -> creer_mot_de_passe (MP absent) pour token {token}")
        flash("Veuillez d'abord définir votre mot de passe.", 'warning')
        return redirect(url_for('main.creer_mot_de_passe', token=token))
        
    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password')
        
        if email == candidat.email and candidat.check_password(password):
            login_user(candidat, remember=True) 
            flash("Connexion réussie.", 'success')
            return redirect(url_for('main.documents_upload_form', token=token))
        else:
            flash("E-mail ou mot de passe incorrect.", 'error')

    
    print(f"DEBUG: Atteint le rendu de login_docs pour le token {token}. Est authentifié: {current_user.is_authenticated}")
    return render_template('candidats/login_docs.html', 
                        title="Connexion Sécurisée",
                        candidat=candidat,
                        token=token
                        )


@bp.route('/set/password/<string:token>', methods=['GET', 'POST'])
def creer_mot_de_passe(token):
    candidature = Candidature.query.filter_by(token_documents=token).first_or_404()
    candidat = candidature.candidat

    if candidat.password_hash is not None:
        flash("Le mot de passe de ce compte a déjà été défini. Veuillez vous connecter.", 'warning')
        return redirect(url_for('main.candidat_login_docs', token=token))
    
    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if not password or len(password) < 8:
            flash("Le mot de passe doit contenir au moins 8 caractères.", 'error')
        elif password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", 'error')
        else:
            candidat.set_password(password)
            db.session.commit()
            
            login_user(candidat, remember=True) 
            
            flash("Mot de passe créé avec succès. Vous pouvez maintenant soumettre vos documents.", 'success')
            return redirect(url_for('main.documents_upload_form', token=token))

    return render_template('candidats/creer_mot_de_passe.html', candidat=candidat, token=token)

@bp.route('/candidat/login', methods=['GET', 'POST'])
def login_general():
    if current_user.is_authenticated:
        candidature = Candidature.query.filter_by(candidat_id=current_user.id).first()
        if candidature:
            return redirect(url_for('main.documents_upload_form', token=candidature.token_documents))
        
        return redirect(url_for('main.candidat_dashboard')) 


    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password')

        candidat = Candidat.query.filter_by(email=email).first() 

        if candidat and candidat.check_password(password):
            login_user(candidat, remember=True) 
            
            candidature = Candidature.query.filter_by(candidat_id=candidat.id).first()
            
            if candidature:
                return redirect(url_for('main.documents_upload_form', token=candidature.token_documents))
            else:
                flash("Connexion réussie, mais aucun dossier de candidature actif n'a été trouvé. Redirection vers le tableau de bord.", 'warning')
                return redirect(url_for('main.candidat_dashboard'))
                
        else:
            flash("Email ou mot de passe incorrect.", 'error')
            
    return render_template('candidats/login_general.html', 
                           title="Connexion Candidat")


@bp.route('/candidat/ia-companion')
@login_required 
def ia_companion():
    """Page d'aide et d'orientation par l'IA. Charge le contexte du projet et le statut."""
    
    candidature_active = Candidature.query.options(
        db.joinedload(Candidature.candidat)
    ).filter_by(candidat_id=current_user.id).order_by(Candidature.date_soumission.desc()).first()
    

    is_selected = candidature_active and candidature_active.statut_selection == 'Présélectionné' 
    
    nom_projet = candidature_active.description_projet if candidature_active and candidature_active.description_projet else None
    
    if nom_projet and len(nom_projet) > 50:
         nom_projet_coupe = nom_projet[:50].split(' ')[:-1] 
         nom_projet = " ".join(nom_projet_coupe) + "..."
    
    return render_template(
        'candidats/ia_companion.html', 
        title='Assistant IA pour Projets',
        nom_projet=nom_projet,
        is_selected=is_selected 
    )

@bp.route('/candidat/logout')
@login_required
def candidat_logout():
    """Déconnecte le candidat et redirige vers la page de connexion candidat ou l'index."""
    
    logout_user()
    
    flash('Vous avez été déconnecté de votre espace candidat.', 'success')
    
    return redirect(url_for('main.login_general'))


@bp.route('/candidat/reset_password', methods=['GET', 'POST'])
def candidat_reset_request():
    """Gère la demande de réinitialisation de mot de passe pour les candidats."""
    
    
    if request.method == 'POST':
        email = request.form.get('email')
        candidat = Candidat.query.filter_by(email=email).first() 
        
        if candidat:
            try:
                token = candidat.get_reset_token() 
                lien_reset = url_for('main.candidat_reset_token', token=token, _external=True)
                
                send_email( 
                    to=[candidat.email],
                    subject="Réinitialisation de Mot de Passe Candidat FORCE-N",
                    template='email/candidat_reset_password.html', 
                    candidat=candidat,
                    lien_reset=lien_reset
                )
                
                flash("Un lien de réinitialisation a été envoyé à votre adresse email.", 'info')

            except Exception as e:
                current_app.logger.error(f"Erreur d'envoi d'email MPO Candidat à {candidat.email}: {e}")
                flash("Erreur lors de l'envoi de l'e-mail. Veuillez contacter l'assistance.", 'error')
        
        else:
            flash("Un lien de réinitialisation a été envoyé à votre adresse email.", 'info')

        return redirect(url_for('main.candidat_login_standard'))

    csrf_token_value = generate_csrf()
    
    return render_template(
        'candidats/reset_request.html', 
        title='Mot de Passe Oublié Candidat', 
        csrf_token=csrf_token_value 
    )





@bp.route('/candidat/reset_password/<token>', methods=['GET', 'POST'])
def candidat_reset_token(token):
    """Permet au candidat de définir un nouveau mot de passe via le token."""
    
    candidat = Candidat.verify_reset_token(token) 
    
    if candidat is None:
        flash('Le lien de réinitialisation est invalide ou a expiré.', 'error')
        return redirect(url_for('main.candidat_reset_request'))

    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if password != confirm_password:
            flash("Les mots de passe ne correspondent pas.", 'error')
            return render_template('candidats/reset_token.html', title='Définir un Nouveau Mot de Passe', token=token)
        
        try:
            candidat.set_password(password) 
            db.session.commit()
            
            flash('Votre mot de passe a été mis à jour avec succès. Vous pouvez maintenant vous connecter.', 'success')
            return redirect(url_for('main.candidat_login_standard'))

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Erreur DB reset password Candidat pour {candidat.email}: {e}")
            flash('Erreur interne lors de la mise à jour du mot de passe.', 'error')
            
    return render_template('candidats/reset_token.html', title='Définir un Nouveau Mot de Passe', token=token)



@bp.route('/candidat/login', methods=['GET', 'POST'])
def candidat_login_standard():
    """Route de connexion standard pour les candidats (sans token)"""
    
    if current_user.is_authenticated and current_user.role == 'Candidat':
        return redirect(url_for('main.candidat_dashboard')) 

    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password')
        

        candidat = Candidat.query.filter_by(email=email).first()
        
        if candidat and candidat.check_password(password):
            login_user(candidat, remember=True)
            flash("Connexion réussie.", 'success')
            return redirect(url_for('main.candidat_dashboard')) 
        else:
            flash("E-mail ou mot de passe incorrect.", 'error')
            
    return render_template('candidats/login_docs.html', 
                           title="Connexion Candidat",
                           token=None) 
    
@bp.route('/aipen/admin/logs')
@super_admin_required
def voir_logs():
    """Affiche le journal d'audit des actions administratives."""
    # Note : On utilise la pagination pour éviter de charger des milliers de lignes
    page = request.args.get('page', 1, type=int)
    
    # Vérifiez si votre modèle s'appelle 'Log' ou 'AuditLog'
    # Si vous n'avez pas encore de modèle de Log, cette partie plantera.
    # Pour l'instant, on récupère les logs triés par date décroissante
    try:
        from .models import Log  # Assurez-vous que le modèle Log existe dans models.py
        
        pagination = Log.query.order_by(Log.timestamp.desc()).paginate(
            page=page, per_page=20, error_out=False
        )
        logs = pagination.items
    except (ImportError, Exception):
        # Fallback si le modèle n'existe pas encore pour éviter le crash 500
        logs = []
        pagination = None
        flash("Le système de logs n'est pas encore initialisé dans la base de données.", "info")

    return render_template(
        'admin/logs.html', 
        logs=logs, 
        pagination=pagination
    )