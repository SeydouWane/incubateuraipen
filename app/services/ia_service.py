# app/services/ia_service.py
import requests
from flask import current_app
from groq import Groq
import json

def classer_candidatures_par_ia(appel_description, candidatures):
    """
    Évalue et classe les candidatures en utilisant l'API Groq.
    
    La fonction demande à l'IA de donner un score de pertinence (0-100) et un 
    commentaire pour chaque candidature, puis elle les trie.

    :param appel_description: La description détaillée de l'appel (le texte de référence).
    :param candidatures: Liste des objets candidature.
    :return: Liste des candidatures triées avec un score_ia et un commentaire_ia ajouté.
    """
    
    client = Groq(api_key=current_app.config['GROQ_API_KEY'])
    model_name = current_app.config['GROQ_MODEL']
    
    textes_candidats = [
        f"Description: {c.description_projet}. Place Numérique: {c.place_numerique}. Solution: {c.solution_proposee}. Motivation: {c.motivation}"
        for c in candidatures
    ]
    
 
    system_prompt = f"""
    Vous êtes un évaluateur de projets expert pour AIPEN FORCE-N. 
    Votre tâche est d'évaluer strictement la pertinence et la qualité d'une série de candidatures par rapport à l'appel à projet suivant :
    ---
    APPEL À PROJET : {appel_description}
    ---
    Pour chaque candidature, vous devez :
    1. Attribuer un 'score_ia' (integer de 0 à 100).
    2. Rédiger un 'commentaire_ia' de **maximum 50 mots**.
    
    Vous devez répondre **UNIQUEMENT** avec un tableau JSON, SANS AUCUN TEXTE SUPPLÉMENTAIRE, où chaque objet correspond à une candidature évaluée.
    
    Le format DOIT être un tableau JSON (une LISTE d'objets) :
    [
      {{"score_ia": 85, "commentaire_ia": "Commentaire 1..."}},
      {{"score_ia": 92, "commentaire_ia": "Commentaire 2..."}},
      ...
    ]
    """

   
    user_prompt = "Veuillez évaluer les candidatures suivantes : \n\n"
    for i, texte in enumerate(textes_candidats):
        user_prompt += f"--- Candidature ID {i} ---\n{texte}\n\n"
        
    
    try:
        chat_completion = client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=model_name,
            temperature=0.1, 
            response_format={"type": "json_object"},
        )
        
       
        
        raw_response_content = chat_completion.choices[0].message.content
        
        try:
            results_json = json.loads(raw_response_content)
        except json.JSONDecodeError:
            current_app.logger.error(f"Erreur JSON : La réponse Groq est invalide. Réponse brute: {raw_response_content[:500]}...")
            raise 
        
        if not isinstance(results_json, list):
            
            if isinstance(results_json, dict) and results_json:
                
                
                first_key = next(iter(results_json))
                potential_list = results_json[first_key]
                
                if isinstance(potential_list, list):
                    current_app.logger.warning(f"Réponse JSON corrigée : Liste extraite de la clé '{first_key}'.")
                    results_json = potential_list 
                else:
                    current_app.logger.error(f"Erreur de format : La réponse Groq est un dictionnaire ne contenant pas de liste sous la clé '{first_key}'. Type reçu: {type(results_json)}")
                    raise ValueError("Le format JSON retourné par Groq n'est pas un tableau valide ou extractible.")
            else:
                current_app.logger.error(f"Erreur de format : La réponse Groq n'est pas une liste. Type reçu: {type(results_json)}")
                raise ValueError("Le format JSON retourné par Groq n'est pas un tableau.")
                
        if len(results_json) != len(candidatures):
            current_app.logger.error(f"Erreur de nombre : Groq a retourné {len(results_json)} résultats pour {len(candidatures)} candidatures.")
            raise ValueError("Le format JSON retourné par Groq est incorrect ou incomplet.")

        
        for i, result in enumerate(results_json):
            
            # Utilisation de .get() pour gérer les clés manquantes
            score = result.get('score_ia')
            commentaire = result.get('commentaire_ia')
            
            # Validation des types et valeurs
            try:
                score = int(score) if score is not None else 0
            except ValueError:
                current_app.logger.warning(f"Score IA invalide pour la candidature {i}. Valeur reçue: {score}")
                score = 0 # Retourne à la valeur par défaut
                
            candidatures[i].score_ia = max(0, min(100, score)) 
            candidatures[i].commentaire_ia = commentaire if commentaire and isinstance(commentaire, str) else "Commentaire IA non généré (format incorrect)."

        
        candidatures.sort(key=lambda c: c.score_ia, reverse=True)
        
        return candidatures
    
    except requests.exceptions.RequestException as e:
        current_app.logger.error(f"Erreur lors de l'appel à l'API Groq (requête) : {e}")
        return candidatures
    except json.JSONDecodeError:
        current_app.logger.error("Erreur : La réponse de Groq n'est pas un JSON valide.")
        return candidatures
    except Exception as e:
        current_app.logger.error(f"Erreur de traitement des données IA (Groq) : {e}")
        return candidatures

def get_ia_response_for_chat(query, nom_projet, is_selected):
    client = Groq(api_key=current_app.config['GROQ_API_KEY'])
    model_name = current_app.config['GROQ_MODEL']

    if is_selected:
        role = "Coach de Croissance et Stratégie pour projets accélérés"
        context = "Votre rôle est d'aider le porteur de projet à exécuter sa feuille de route, à lever des fonds et à scaler. Concentrez-vous sur les défis de mise en œuvre pratique en Afrique de l'Ouest."
    else:
        role = "Critique Constructif et Optimisateur de Candidature"
        context = "Votre rôle est d'aider le porteur de projet à identifier les faiblesses de son dossier et à l'adapter aux réalités du marché sénégalais/ouest-africain. Concentrez-vous sur l'analyse de marché et la proposition de valeur."

    system_prompt = f"""
    Vous êtes un {role} pour l'accélérateur AIPEN FORCE-N.
    {context}
    
    CONTEXTE DU PROJET UTILISATEUR: "{nom_projet}"
    
    Répondez à la question de manière claire, concise, professionnelle et adaptée au contexte Ouest-Africain.
    """