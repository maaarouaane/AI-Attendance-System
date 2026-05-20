import qrcode
import cv2
import numpy as np
import time

print("===================================================")
print("🎥 Démarrage du projecteur AutoCheck IA...")
# Le script te demande le lien Ngrok généré
NGROK_URL = input("🔗 Colle ici ton lien HTTPS Ngrok (ex: https://1234.ngrok-free.app) : ")
NGROK_URL = NGROK_URL.rstrip('/') # Sécurité pour enlever le slash final
print("===================================================")

def generer_qr_code(donnees):
    """Génère une image QR code à partir du lien Web."""
    qr = qrcode.QRCode(version=1, box_size=12, border=4)
    qr.add_data(donnees)
    qr.make(fit=True)
    
    img_pil = qr.make_image(fill_color="black", back_color="white")
    img_numpy = np.array(img_pil.convert('RGB'))
    return cv2.cvtColor(img_numpy, cv2.COLOR_RGB2BGR)

def lancer_projection():
    # On dirige automatiquement les étudiants vers la bonne page
    url_complete = f"{NGROK_URL}/attendance"
    
    print(f"👉 Lien caché dans le QR Code : {url_complete}")
    print("(Appuyez sur 'q' pour fermer le projecteur)")
    print("===================================================")
    
    temps_rafraichissement = 15
    dernier_changement = 0
    img_qr = None
    
    while True:
        temps_actuel = time.time()
        
        # Le QR Code se rafraîchit toutes les 15 secondes pour la sécurité
        if temps_actuel - dernier_changement > temps_rafraichissement:
            # On ajoute un paramètre aléatoire au lien pour forcer le rafraîchissement
            url_securisee = f"{url_complete}?t={int(temps_actuel)}"
            img_qr = generer_qr_code(url_securisee)
            dernier_changement = temps_actuel
            print("🔄 QR Code rafraîchi (Anti-fraude actif).")
        
        cv2.imshow("AutoCheck IA - Scan de Presence", img_qr)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
            
    cv2.destroyAllWindows()

if __name__ == "__main__":
    lancer_projection()