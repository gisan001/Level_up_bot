import os
import threading
import time
import json
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "gisan_secret_key_123")
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

ACCOUNTS_FILE = "accounts.json"

class BotState:
    def __init__(self):
        self.lock = threading.Lock()
        self.logs = []
        self.accounts = {}
        self.account_credentials = {}

    def log(self, message, level="info"):
        with self.lock:
            entry = {
                "time": time.strftime("%H:%M:%S"),
                "message": str(message),
                "level": level
            }
            self.logs.append(entry)
            if len(self.logs) > 500: self.logs.pop(0)
            try: socketio.emit('log', entry)
            except Exception: pass

    def update_status(self, uid, status, match_count=0):
        uid = str(uid)
        with self.lock:
            if uid not in self.accounts: self.accounts[uid] = {}
            self.accounts[uid]["status"] = status
            self.accounts[uid]["matches"] = match_count
            self.accounts[uid]["last_seen"] = time.time()
            try: socketio.emit('status_update', {"uid": uid, "status": status, "matches": match_count})
            except Exception: pass

    def increment_match(self, uid):
        uid = str(uid)
        with self.lock:
            if uid not in self.accounts: self.accounts[uid] = {"matches": 0, "status": "ONLINE"}
            self.accounts[uid]["matches"] = self.accounts[uid].get("matches", 0) + 1
            try: socketio.emit('match_increment', {"uid": uid, "matches": self.accounts[uid]["matches"]})
            except Exception: pass

bot_state = BotState()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/status')
def get_status():
    with bot_state.lock:
        return jsonify({
            "accounts": bot_state.accounts,
            "logs": bot_state.logs[-50:]
        })

@app.route('/api/control', methods=['POST'])
def control_account():
    try:
        data = request.json or request.form.to_dict() or {}
        uid = str(data.get("uid", ""))
        action = data.get("action", "")
        if uid and action in ("run", "pause", "stop"):
            with bot_state.lock:
                if uid not in bot_state.accounts: bot_state.accounts[uid] = {}
                bot_state.accounts[uid]["control"] = action
            bot_state.log(f"Account {uid} set to {action.upper()}", "warning")
            return jsonify({"success": True, "status": "success"})
    except Exception: pass
    return jsonify({"success": False, "status": "error", "error": "Invalid request"}), 400

# Ekdom catch-all routes, jate frontend jei endpoint ei hit koruk, JSON e response jabe
@app.route('/api/add', methods=['POST'])
@app.route('/api/save', methods=['POST'])
@app.route('/api/account/add', methods=['POST'])
@app.route('/api/start', methods=['POST'])
@app.route('/api/save-file', methods=['POST'])
@app.route('/api/save_accounts', methods=['POST'])
def add_account():
    try:
        if request.is_json:
            data = request.get_json() or {}
        elif request.form:
            data = request.form.to_dict()
        else:
            data = request.get_json(force=True, silent=True) or {}
            
        # Handle raw file content save if frontend sends text
        raw_content = ""
        if 'content' in data:
            raw_content = data['content']
            try:
                accounts = json.loads(raw_content)
                with open(ACCOUNTS_FILE, 'w') as f: f.write(raw_content)
                bot_state.log("Accounts file saved manually.", "success")
                return jsonify({"success": True, "status": "success", "message": "File saved!"})
            except Exception as e:
                return jsonify({"success": False, "status": "error", "error": str(e)}), 400
            
        uid = str(data.get("uid", data.get("account", ""))).strip()
        password = str(data.get("password", data.get("pass", ""))).strip()
        
        if not uid or not password:
            return jsonify({"success": False, "status": "error", "error": f"Missing UID/Password. Data: {data}"}), 400
            
        accounts = []
        if os.path.exists(ACCOUNTS_FILE):
            try:
                with open(ACCOUNTS_FILE, 'r') as f: 
                    accounts = json.load(f)
            except Exception: pass
                
        accounts.append({"uid": int(uid) if uid.isdigit() else uid, "password": password})
        
        with open(ACCOUNTS_FILE, 'w') as f: 
            json.dump(accounts, f, indent=2)
        
        bot_state.log(f"Account {uid} saved successfully.", "success")
        return jsonify({"success": True, "status": "success", "message": "Account saved!"})
    except Exception as e:
        return jsonify({"success": False, "status": "error", "error": str(e)}), 500

@app.route('/api/remove', methods=['POST'])
@app.route('/api/delete', methods=['POST'])
def remove_account():
    try:
        data = request.json or request.form.to_dict() or {}
        uid = str(data.get("uid", ""))
        if uid and os.path.exists(ACCOUNTS_FILE):
            with open(ACCOUNTS_FILE, 'r') as f: accounts = json.load(f)
            accounts = [a for a in accounts if str(a.get("uid")) != uid]
            with open(ACCOUNTS_FILE, 'w') as f: json.dump(accounts, f, indent=2)
        return jsonify({"success": True, "status": "success"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

# Fallback for any unhandled /api/ route
@app.route('/api/<path:path>', methods=['GET', 'POST'])
def api_fallback(path):
    return jsonify({"success": False, "error": f"API route /{path} not found"}), 404

def start_web_dashboard(host="127.0.0.1", port=14147):
    socketio.run(app, host=host, port=port, allow_unsafe_werkzeug=True)

if __name__ == "__main__":
    start_web_dashboard()
