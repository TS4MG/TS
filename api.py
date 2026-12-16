#!/usr/bin/env python3
# TS Automation API - Version Production 2026 for Render & Supabase
from flask import Flask, request, jsonify
import threading
import asyncio
import requests
import time
import os

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_API_KEY = os.environ.get("SUPABASE_API_KEY", "")
ADMIN_UNLINK_TOKEN = os.environ.get("ADMIN_UNLINK_TOKEN", "")

SUPABASE_TABLE = "users"
INFO_ADMIN_TABLE = "info_admin"

def get_headers():
    key = os.environ.get("SUPABASE_API_KEY", SUPABASE_API_KEY)
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json"
    }

def get_supabase_url():
    return os.environ.get("SUPABASE_URL", SUPABASE_URL).rstrip("/")

def query_user(identifiant):
    if not get_supabase_url():
        return None
    try:
        url = f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?identifiant_unique=eq.{identifiant}"
        r = requests.get(url, headers=get_headers(), timeout=10)
        if r.status_code != 200 or not r.json():
            return None
        return r.json()[0]
    except Exception as e:
        print(f"[API Error] query_user: {e}")
        return None

def query_user_by_cle(cle):
    if not get_supabase_url():
        return None
    try:
        url = f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?cle_active=eq.{cle}"
        r = requests.get(url, headers=get_headers(), timeout=10)
        if r.status_code != 200 or not r.json():
            return None
        return r.json()[0]
    except Exception as e:
        print(f"[API Error] query_user_by_cle: {e}")
        return None

def query_id_by_device(machine_id, model, device):
    if not get_supabase_url():
        return None
    try:
        url = f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?machine_id=eq.{machine_id}&model=eq.{model}&device=eq.{device}"
        r = requests.get(url, headers=get_headers(), timeout=10)
        if r.status_code != 200 or not r.json():
            return None
        return r.json()[0]
    except Exception as e:
        print(f"[API Error] query_id_by_device: {e}")
        return None

def reset_device(identifiant):
    if not get_supabase_url():
        return
    try:
        # Supprime/Remet à NULL machine_id, model et device dans Supabase
        payload = {"machine_id": None, "model": None, "device": None}
        requests.patch(
            f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?identifiant_unique=eq.{identifiant}",
            headers=get_headers(),
            json=payload,
            timeout=10
        )
    except Exception as e:
        print(f"[API Error] reset_device: {e}")

def set_device(identifiant, machine_id, model, device):
    if not get_supabase_url():
        return
    try:
        payload = {"machine_id": machine_id, "model": model, "device": device}
        requests.patch(
            f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?identifiant_unique=eq.{identifiant}",
            headers=get_headers(),
            json=payload,
            timeout=10
        )
    except Exception as e:
        print(f"[API Error] set_device: {e}")

def expire_subscription_timestamp_zero(identifiant):
    if not get_supabase_url():
        return
    try:
        payload = {
            "expiration": 0,
            "etat": "attente_cle",
            "cle_active": None,
            "action": None
        }
        requests.patch(
            f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?identifiant_unique=eq.{identifiant}",
            headers=get_headers(),
            json=payload,
            timeout=10
        )
    except Exception as e:
        print(f"[API Error] expire_subscription: {e}")

async def verifier_expiration_cle():
    now = int(time.time())
    if not get_supabase_url():
        return
    try:
        r = requests.get(f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?etat=eq.actif", headers=get_headers(), timeout=10)
        if r.status_code == 200:
            users = r.json()
            for user in users:
                expiration = user.get("expiration")
                identifiant_unique = user.get("identifiant_unique")
                if expiration and expiration <= now:
                    update_user = {"cle_active": None, "expiration": 0, "etat": "attente_cle", "action": None}
                    try:
                        requests.patch(f"{get_supabase_url()}/rest/v1/{SUPABASE_TABLE}?identifiant_unique=eq.{identifiant_unique}", json=update_user, headers=get_headers(), timeout=10)
                    except Exception:
                        pass
    except Exception as e:
        print(f"[API Checker Error] {e}")

async def verifier_cle_periodiquement():
    while True:
        await verifier_expiration_cle()
        await asyncio.sleep(600)

app = Flask(__name__)

@app.route('/health', methods=['GET'])
@app.route('/caccess', methods=['GET'])
def caccess():
    return jsonify({"status": "ok", "service": "TS Automation API", "time": int(time.time())}), 200

@app.route('/check_access', methods=['POST'])
def check_access():
    data = request.get_json() or {}
    identifiant = data.get('identifiant')
    machine_id = data.get('machine_id')
    model = data.get('model')
    device = data.get('device')
    now = int(time.time())

    if not identifiant or not machine_id or not model or not device:
        return jsonify({"status": "error", "message": "Paramètres manquants: identifiant + machine_id + model + device requis"}), 400

    user = query_user(identifiant)
    if not user:
        return jsonify({"status": "forbidden", "message": "ID inconnu"}), 403

    # Vérifier si cet appareil est déjà lié à un autre identifiant
    autre = query_id_by_device(machine_id, model, device)
    if autre and autre.get("identifiant_unique") != identifiant:
        bound_ident = autre.get("identifiant_unique")
        bound_model = autre.get("model") or "UnknownModel"
        bound_device = autre.get("device") or "UnknownDevice"
        return jsonify({
            "status": "forbidden",
            "message": "Cet appareil est déjà utilisé par un autre identifiant",
            "bound_device": {
                "identifiant": bound_ident,
                "model": bound_model,
                "device": bound_device,
                "machine_id": autre.get("machine_id")
            }
        }), 403

    # Comparaison des infos machine avec celles en base
    db_mid = user.get("machine_id")
    db_model = user.get("model")
    db_device = user.get("device")
    if db_mid or db_model or db_device:
        if not (db_mid == machine_id and db_model == model and db_device == device):
            return jsonify({
                "status": "forbidden",
                "message": "Identifiant déjà lié à un autre appareil (différence device)",
                "bound_device": {
                    "identifiant": user.get("identifiant_unique"),
                    "model": db_model or "UnknownModel",
                    "device": db_device or "UnknownDevice",
                    "machine_id": db_mid
                }
            }), 403
    else:
        # Première association
        set_device(identifiant, machine_id, model, device)

    # 1. Vérification si l'abonnement est en PAUSE (colonne pause_time != 0)
    pause_time = int(user.get("pause_time") or 0)
    if pause_time != 0:
        return jsonify({"status": "paused", "message": "Votre abonnement est actuellement en pause"}), 403

    # 2. État de l'abonnement
    if user.get("etat") != "actif":
        return jsonify({"status": "forbidden", "message": "Abonnement inactif"}), 403

    # 3. Expiration
    expiration = int(user.get("expiration") or 0)
    if expiration <= 0 or expiration <= now:
        expire_subscription_timestamp_zero(identifiant)
        return jsonify({"status": "expired", "message": "Abonnement expiré"}), 403

    restant = expiration - now
    return jsonify({
        "status": "ok",
        "message": "Accès autorisé",
        "temps_restant": restant,
        "expiration": expiration,
        "username": user.get("username"),
        "telephone": user.get("telephone"),
        "has_cle_in_db": bool(user.get("cle_active"))
    }), 200

@app.route('/unlink_user_device', methods=['POST'])
def unlink_user_device():
    data = request.get_json() or {}
    identifiant = data.get('identifiant')
    if not identifiant:
        return jsonify({"status": "error", "message": "Paramètre manquant"}), 400

    user = query_user(identifiant)
    if user:
        # Suppression / Remise à NULL de machine_id, model et device dans Supabase lors de la déconnexion
        reset_device(identifiant)
        return jsonify({"status": "ok", "message": "Appareil et identifiants matériels dissociés avec succès"}), 200

    return jsonify({"status": "forbidden", "message": "Utilisateur introuvable"}), 403

@app.route('/unlink_device', methods=['POST'])
def unlink_device():
    token = request.headers.get("X-ADMIN-TOKEN", "")
    admin_token = os.environ.get("ADMIN_UNLINK_TOKEN", ADMIN_UNLINK_TOKEN)
    if not admin_token or token != admin_token:
        return jsonify({"status": "forbidden", "message": "Opération non autorisée"}), 403

    data = request.get_json() or {}
    identifiant = data.get('identifiant')
    if not identifiant:
        return jsonify({"status": "error", "message": "Paramètre manquant: identifiant requis"}), 400

    reset_device(identifiant)
    return jsonify({"status": "ok", "message": "Appareil dissocié avec succès"}), 200

@app.route('/check_id', methods=['POST'])
def check_id():
    data = request.get_json() or {}
    identifiant = data.get('identifiant')
    machine_id = data.get('machine_id')
    model = data.get('model')
    device = data.get('device')

    if not identifiant or not machine_id or not model or not device:
        return jsonify({"status": "error", "message": "Paramètres manquants: identifiant + machine_id + model + device requis"}), 400

    user = query_user(identifiant)
    if not user:
        return jsonify({"status": "forbidden", "message": "ID inconnu"}), 403

    db_mid = user.get("machine_id")
    db_model = user.get("model")
    db_device = user.get("device")
    if db_mid or db_model or db_device:
        if not (db_mid == machine_id and db_model == model and db_device == device):
            return jsonify({
                "status": "forbidden",
                "message": "Cet ID est déjà lié à un autre appareil",
                "bound_device": {
                    "identifiant": user.get("identifiant_unique"),
                    "model": db_model or "UnknownModel",
                    "device": db_device or "UnknownDevice",
                    "machine_id": db_mid
                }
            }), 403
        return jsonify({"status": "ok", "message": "ID trouvé et lié à cet appareil"}), 200

    autre = query_id_by_device(machine_id, model, device)
    if autre and autre.get("identifiant_unique") != identifiant:
        bound_ident = autre.get("identifiant_unique")
        bound_model = autre.get("model") or "UnknownModel"
        bound_device = autre.get("device") or "UnknownDevice"
        return jsonify({
            "status": "forbidden",
            "message": "Cet appareil est déjà utilisé par un autre identifiant",
            "bound_device": {
                "identifiant": bound_ident,
                "model": bound_model,
                "device": bound_device,
                "machine_id": autre.get("machine_id")
            }
        }), 403

    return jsonify({"status": "ok", "message": "ID trouvé et disponible pour association"}), 200

@app.route('/check_key', methods=['POST'])
def check_key():
    data = request.get_json() or {}
    cle = data.get('cle')
    if not cle:
        return jsonify({"status": "error", "message": "Paramètre manquant: cle requis"}), 400
    user = query_user_by_cle(cle)
    if not user:
        return jsonify({"status": "forbidden", "message": "Clé inconnue"}), 403
    if not user.get("identifiant_unique"):
        return jsonify({"status": "forbidden", "message": "Clé non liée à un identifiant"}), 403
    return jsonify({"status": "ok", "message": "Clé trouvée", "identifiant": user.get("identifiant_unique")}), 200

def start_expiration_checker():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(verifier_cle_periodiquement())

if get_supabase_url():
    expiration_thread = threading.Thread(target=start_expiration_checker)
    expiration_thread.daemon = True
    expiration_thread.start()

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
