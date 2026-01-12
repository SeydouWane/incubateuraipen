# app/utils.py
import os
from datetime import datetime 
from uuid import uuid4
from threading import Thread 

from flask import current_app, render_template 
from werkzeug.utils import secure_filename
from flask_mail import Message, Mail

mail = Mail() 



def send_async_email(app, msg):
    """
    Envoi asynchrone du mail pour éviter de bloquer l'application.
    Doit être exécuté dans un thread séparé.
    """
    with app.app_context():
        try:
            mail.send(msg)
        except Exception as e:
            app.logger.error(f"Erreur lors de l'envoi d'email via Flask-Mail: {e}")

def send_email(to, subject, template, **kwargs):
    """
    Fonction principale pour l'envoi d'emails.
    
    Args:
        to (list): Liste des destinataires.
        subject (str): Sujet de l'e-mail.
        template (str): Nom du template HTML (ex: 'email/selection_notif.html').
        **kwargs: Variables à passer au template Jinja.
    """
    app = current_app._get_current_object()
    
    html_body = render_template(template, **kwargs) 
    
    msg = Message(subject, recipients=to)
    msg.html = html_body
    
    Thread(target=send_async_email, args=(app, msg)).start()



def allowed_file(filename, allowed_extensions=None):
    """Vérifie l'extension du fichier."""
    if allowed_extensions is None:
        allowed_extensions = {'pdf', 'jpg', 'jpeg', 'png'} 
    
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in allowed_extensions

def save_uploaded_document_legaux(file, candidature_id, file_type):
    """
    Sauvegarde un fichier de document légal (Charte, CNI, Domicile).

    Args:
        file (FileStorage): L'objet fichier.
        candidature_id (int): ID de la candidature.
        file_type (str): Type de fichier ('charte', 'cni', 'domicile').
        
    Returns:
        str: Le nom de fichier sauvegardé pour la DB.
    """
    if not file or not file.filename:
        return None 
        
    if not allowed_file(file.filename):
        raise ValueError(f"Fichier '{file_type}': Format non autorisé. Seuls les PDF, JPG, JPEG, PNG sont acceptés.")
    
    upload_dir = current_app.config.get('UPLOAD_DOCUMENTS_LEGAUX')
    if not upload_dir:
        raise EnvironmentError("La variable UPLOAD_DOCUMENTS_LEGAUX n'est pas configurée dans Flask.")

    extension = file.filename.rsplit('.', 1)[1].lower()
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    filename = secure_filename(f"{candidature_id}_{file_type}_{timestamp}.{extension}")
    
    file_path = os.path.join(upload_dir, filename)
    file.save(file_path)
    
    return filename