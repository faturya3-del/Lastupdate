from flask import Flask, jsonify
from flask_cors import CORS
import firebase_admin
from firebase_admin import credentials, firestore
from textblob import TextBlob
import os
import math
from datetime import datetime

app = Flask(__name__)
CORS(app)

# --- 1. KONEKSI FIREBASE ---
base_dir = os.path.dirname(os.path.abspath(__file__))
json_path = os.path.join(base_dir, "serviceAccountKey.json")

try:
    if not firebase_admin._apps:
        cred = credentials.Certificate(json_path)
        firebase_admin.initialize_app(cred)
    db = firestore.client()
    print("✅ Firebase Terkoneksi!")
except Exception as e:
    print(f"❌ Gagal koneksi Firebase: {e}")

# --- 2. RUMUS MENGHITUNG JARAK NYATA (HAVERSINE) ---
def hitung_jarak_meter(lat1, lon1, lat2, lon2):
    R = 6371000  # Radius bumi dalam meter
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

# --- 3. LOGIKA AI SENTIMEN DASAR ---
def get_base_nlp_score(text):
    try:
        analysis = TextBlob(text)
        sentiment = analysis.sentiment.polarity
        score = 0.5 - (sentiment * 0.5)
        keywords = ['begal', 'rampok', 'senjata', 'pisau', 'maling', 'darah', 'celurit', 'bacok', 'mati']
        if any(word in text.lower() for word in keywords):
            score += 0.2
        return score
    except:
        return 0.5

# --- 4. API HEATMAP AI DINAMIS ---
@app.route('/get-heatmap', methods=['GET'])
def get_heatmap():
    try:
        current_hour = datetime.now().hour
        is_currently_night = (current_hour >= 22 or current_hour <= 4)

        docs = list(db.collection('laporan_anonim').get()) + list(db.collection('laporan_member').get())
        
        raw_points = []
        for doc in docs:
            data = doc.to_dict()
            if 'koordinat' in data:
                lat = data['koordinat'].get('lat')
                lng = data['koordinat'].get('lng')
                keterangan = data.get('keterangan', '')
                ts = data.get('timestamp')
                report_hour = ts.hour if ts else 12
                
                base_score = get_base_nlp_score(keterangan)
                is_night_crime = (report_hour >= 22 or report_hour <= 4)
                
                raw_points.append({
                    'lat': lat, 'lng': lng, 
                    'base_score': base_score, 
                    'is_night_crime': is_night_crime
                })

        heatmap_data = []
        
        for p1 in raw_points:
            final_score = p1['base_score']
            
            # Faktor Kerapatan (Sarang Kejahatan)
            titik_berdekatan = sum(1 for p2 in raw_points if p1 != p2 and hitung_jarak_meter(p1['lat'], p1['lng'], p2['lat'], p2['lng']) <= 100)
            final_score += (titik_berdekatan * 0.15) 

            # Faktor Jam Kerawanan Real-Time
            if p1['is_night_crime']:
                final_score += 0.3 if is_currently_night else -0.1

            final_score = min(max(final_score, 0.1), 1.0)
            heatmap_data.append([p1['lat'], p1['lng'], final_score])

        return jsonify(heatmap_data)
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False)