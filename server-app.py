from flask import Flask, request, jsonify, render_template
import webbrowser
from threading import Timer # Permet de lancer l'ouverture juste après le démarrage
import pandas as pd
import base64
import os
import face_recognition
from datetime import datetime
import numpy as np
from sklearn.cluster import DBSCAN # <-- NOUVEAU : L'algorithme de clustering IA

# ==========================
# INITIALISATION FLASK & IA
# ==========================
app = Flask(__name__)

CAPTURE_FOLDER = "captures"
DATASET_FOLDER = "dataset_visages"

for folder in [CAPTURE_FOLDER, DATASET_FOLDER]:
    if not os.path.exists(folder):
        os.makedirs(folder)

# Base de données en mémoire
presences_en_memoire = []

# =====================================
# ENTRAÎNEMENT DE L'IA (Au démarrage)
# =====================================
visages_connus_encodings = []
visages_connus_noms = []

print("=========================================")
print("[IA] Apprentissage des visages en cours...")
for filename in os.listdir(DATASET_FOLDER):
    if filename.endswith((".jpg", ".jpeg", ".png")):
        chemin_image = os.path.join(DATASET_FOLDER, filename)
        nom_etudiant = os.path.splitext(filename)[0]
        
        image = face_recognition.load_image_file(chemin_image)
        encodings = face_recognition.face_encodings(image)
        
        if len(encodings) > 0:
            visages_connus_encodings.append(encodings[0])
            visages_connus_noms.append(nom_etudiant)
            print(f" ✅ Visage mémorisé : {nom_etudiant}")
        else:
            print(f" ⚠️ Erreur : Aucun visage trouvé sur la photo {filename}")
print("=========================================")

# =========================
# ROUTES WEB
# =========================
@app.route("/")
def home():
    return "<h1>AI Attendance Server Running ✅</h1>"

@app.route("/attendance")
def attendance():
    return render_template("attendance.html")

@app.route("/upload", methods=["POST"])
def upload():
    try:
        data = request.get_json()
        image_data = data.get("image")
        student_lat = data.get("lat")
        student_lng = data.get("lng")
        qr_timestamp = data.get("qr_time") # <-- Récupération du temps du QR code

        if not image_data:
            return jsonify({"message": "Aucune image reçue ❌"}), 400
        if student_lat is None or student_lng is None:
            return jsonify({"message": "Données GPS requises pour l'anti-triche ❌"}), 400

        # ===================================================
        # SÉCURITÉ 1 : EXPERATION DU QR CODE (ANTI-PARTAGE)
        # ===================================================
        if qr_timestamp is None:
            print("[FRAUDE QR] 🚨 Tentative d'accès sans jeton temporel.")
            return jsonify({"message": "QR Code invalide ou accès direct interdit ❌"}), 403
            
        temps_actuel_unix = datetime.now().timestamp()
        age_du_qr_code = temps_actuel_unix - float(qr_timestamp)
        
        print(f"[RÉSEAU] Âge du QR code scanné : {age_du_qr_code:.2f} secondes.")
        
        # =//////////////////////////////////////////////////////////////////////////////////////////
        # =//////////////////////////////////////////////////////////////////////////////////////////

        # Sécurité : Si le QR code a plus de 12 secondes (15s d'affichage + 2s de latence réseau max)
        if age_du_qr_code > 20.0:
            print(f"[FRAUDE QR] 🚨 QR Code expiré ! Âge : {age_du_qr_code:.1f}s. Partage détecté.")
            return jsonify({"message": "Ce QR Code a expiré ! Le partage d'écran est interdit ⏳❌"}), 403

        # =//////////////////////////////////////////////////////////////////////////////////////////
        # =//////////////////////////////////////////////////////////////////////////////////////////

        # S'il est valide, on continue avec la sauvegarde de la photo
        image_data = image_data.split(",")[1]
        image_bytes = base64.b64decode(image_data)
        
        timestamp_name = str(datetime.now().timestamp())
        filename = f"capture_{timestamp_name}.png"
        filepath = os.path.join(CAPTURE_FOLDER, filename)

        with open(filepath, "wb") as f:
            f.write(image_bytes)

        # ===================================================
        # SÉCURITÉ 2 : CERVEAU IA (RECONNAISSANCE FACIALE)
        # ===================================================
        print("[IA] Analyse du visage en cours...")
        image_a_tester = face_recognition.load_image_file(filepath)
        encodings_trouves = face_recognition.face_encodings(image_a_tester)

        if len(encodings_trouves) == 0:
            return jsonify({"message": "Aucun visage détecté. Recommencez. ❌"}), 400

        visage_selfie = encodings_trouves[0]
        correspondances = face_recognition.compare_faces(visages_connus_encodings, visage_selfie)
        
        student_id = None
        if True in correspondances:
            index_match = correspondances.index(True)
            student_id = visages_connus_noms[index_match]
            print(f"[IA] ✅ MATCH RÉUSSI : C'est {student_id} !")
        else:
            print("[IA] ❌ INTRUS DÉTECTÉ.")
            return jsonify({"message": "Visage Inconnu. Accès Refusé ❌"}), 403

        # Initialisation des variables de présence
        ip_address = request.remote_addr
        temps_actuel = datetime.now()
        timestamp_str = temps_actuel.strftime("%Y-%m-%d %H:%M:%S")

        statut_presence = "Présent ✅"
        couleur_badge = "#4ade80" # Vert

        # ===================================================
        # SÉCURITÉ 3 : ANTI-DOUBLON
        # ===================================================
        deja_present = any(p['student_id'] == student_id for p in presences_en_memoire)
        if deja_present:
            return jsonify({"message": f"{student_id.replace('_', ' ')}, vous êtes déjà noté présent ! ⚠️"}), 400

        # ===================================================
        # SÉCURITÉ 4 : VÉLOCITÉ IP ("Passe-moi ton téléphone")
        # ===================================================
        for p in presences_en_memoire:
            if p['ip_address'] == ip_address:
                temps_precedent = datetime.strptime(p['timestamp'], "%Y-%m-%d %H:%M:%S")
                if (temps_actuel - temps_precedent).total_seconds() < 60 and p['student_id'] != student_id:
                    statut_presence = "Suspect (IP) ⚠️"
                    couleur_badge = "#fbbf24" # Orange
                    break

        # ===================================================
        # SÉCURITÉ 5 : CERVEAU IA (CLUSTERING DBSCAN DISTANCE)
        # ===================================================
        if len(presences_en_memoire) >= 2:
            coordonnees = [[p['lat'], p['lng']] for p in presences_en_memoire if 'lat' in p]
            coordonnees.append([student_lat, student_lng])
            X = np.array(coordonnees)

            dbscan = DBSCAN(eps=0.0003, min_samples=2).fit(X)
            label_etudiant = dbscan.labels_[-1]

            if label_etudiant == -1:
                print(f"[DBSCAN] 🚨 Localisation aberrante détectée pour {student_id} !")
                statut_presence = "Absent (Trop Loin) ❌"
                couleur_badge = "#f87171" # Rouge

        # ===================================================
        # ENREGISTREMENT FINAL EN MÉMOIRE
        # ===================================================
        nouvelle_presence = {
            "student_id": student_id,
            "ip_address": ip_address,
            "timestamp": timestamp_str,
            "image_path": filepath,
            "statut": statut_presence,    
            "couleur": couleur_badge,
            "lat": student_lat,  
            "lng": student_lng
        }

        presences_en_memoire.insert(0, nouvelle_presence)
        
        return jsonify({
            "message": f"Bonjour {student_id.replace('_', ' ')} ! Présence Enregistrée. [{statut_presence}]",
            "student": student_id,
            "timestamp": timestamp_str
        })

    except Exception as error:
        print(f"[ERREUR SERVER] : {error}")
        return jsonify({"message": "Erreur Serveur ❌"}), 500

@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html", presences=presences_en_memoire)

def ouvrir_dashboard():
    # Cette commande ouvre automatiquement l'adresse dans le navigateur par défaut de ton Mac
    webbrowser.open("http://127.0.0.1:5001/dashboard")

if __name__ == "__main__":
    # SÉCURITÉ : On vérifie si on est dans le processus principal de Flask
    # Cela évite que le "reloader" du mode debug n'ouvre la page une deuxième fois
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        Timer(1.5, ouvrir_dashboard).start()
    
    # Lancement du serveur
    app.run(host="0.0.0.0", port=5001, debug=True)