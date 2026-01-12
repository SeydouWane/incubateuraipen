# run.py
from app import create_app, db
from app.models import Appel, Candidat, Candidature, Utilisateur 

app = create_app()

def create_initial_users():
    """
    Crée le SuperAdmin si aucun utilisateur n'existe dans la base de données.
    """
    with app.app_context():
        if db.session.query(Utilisateur).first() is None:
            
            email_super_admin = 'superadmin@unchk.edu.sn'
            password_super_admin = 'Qqmkl@8345'
            
            existing_user = Utilisateur.query.filter_by(email=email_super_admin).first()
            
            if not existing_user:
                super_admin = Utilisateur(
                    nom='Nokho',
                    prenom='Sako',
                    email=email_super_admin,
                    role='SuperAdmin' 
                )
                super_admin.set_password(password_super_admin)
                
                db.session.add(super_admin)
                db.session.commit()
                
                print("-" * 50)
                print(f"✅ SuperAdmin créé : {email_super_admin}")
                print(f"   Mot de passe : {password_super_admin}")
                print("-" * 50)
            else:
                pass


@app.shell_context_processor
def make_shell_context():
    return {'db': db, 'Appel': Appel, 'Candidat': Candidat, 'Candidature': Candidature, 'Utilisateur': Utilisateur}

if __name__ == '__main__':
    with app.app_context():
        db.create_all() 
    
    create_initial_users()
    
    app.run(debug=True, port=5001)