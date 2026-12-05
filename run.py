import os, sys, threading, asyncio, time
from flask import Flask, request, session, redirect, url_for, render_template_string, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

PASSWORD = os.environ.get("BOT_PASSWORD", "gisan2026")
SECRET = os.environ.get("SECRET_KEY", "change-me-please-32-bytes-min")
HOST = os.environ.get("WEB_HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "14146"))
DASHBOARD_INTERNAL = "http://127.0.0.1:14146"

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = SECRET
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

LOGIN_HTML = """
<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GISAN LEVEL UP BOT — Login</title>
<link rel="icon" href="/static/gisan.ico">
<style>
  :root{color-scheme:dark}
  *{box-sizing:border-box}
  body{margin:0;height:100vh;display:grid;place-items:center;
       font:16px/1.4 system-ui,Segoe UI,Roboto,sans-serif;
       background:radial-gradient(1200px 600px at 20% 10%,#0b1020,#05060a 60%);color:#e7ecf3}
  .card{width:min(420px,92vw);padding:36px 28px;border-radius:18px;
        background:rgba(17,22,34,.85);border:1px solid #1d2942;
        box-shadow:0 30px 80px rgba(0,0,0,.55)}
  .brand{display:flex;align-items:center;gap:12px;margin-bottom:22px}
  .brand img{width:42px;height:42px;border-radius:10px;background:#0f1626;padding:4px}
  .brand h1{font-size:18px;margin:0;letter-spacing:.4px}
  .brand p{font-size:12px;color:#7c8aa5;margin:2px 0 0}
  label{display:block;font-size:13px;color:#9fb0c9;margin:14px 0 6px}
  input{width:100%;padding:12px 14px;border-radius:10px;
        background:#0b1220;border:1px solid #1f2c46;color:#e7ecf3;font-size:15px}
  input:focus{outline:none;border-color:#3b82f6;box-shadow:0 0 0 3px rgba(59,130,246,.2)}
  button{margin-top:20px;width:100%;padding:12px;border-radius:10px;border:none;
         background:#3b82f6;color:#fff;font-weight:600;font-size:15px;cursor:pointer}
  button:hover{background:#2563eb}
  .err{margin-top:14px;color:#f87171;font-size:13px}
  .foot{margin-top:22px;font-size:11px;color:#56637a;text-align:center}
</style></head><body>
<form class="card" method="post" action="/login">
  <div class="brand">
    <img src="/static/gisan.ico" alt="">
    <div><h1>GISAN LEVEL UP BOT</h1><p>Authorised access only</p></div>
  </div>
  <label for="pw">Access key</label>
  <input id="pw" name="password" type="password" autocomplete="current-password" required autofocus>
  <button type="submit">Enter dashboard</button>
  {% if error %}<div class="err">{{ error }}</div>{% endif %}
  <div class="foot">© GISAN — {year}</div>
</form></body></html>
"""

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password") == PASSWORD:
            session["auth"] = True
            return redirect(url_for("dashboard"))
        return render_template_string(LOGIN_HTML, error="Wrong key.", year=time.gmtime().tm_year), 401
    return render_template_string(LOGIN_HTML, error=None, year=time.gmtime().tm_year)

@app.route("/logout")
def logout():
    session.pop("auth", None)
    return redirect(url_for("login"))

@app.route("/static/gisan.ico")
def favicon():
    return send_from_directory(os.path.join(os.path.dirname(__file__), "static"), "gisan.ico")

# Dashboard proxied behind the login — but the dashboard_server runs on a different
# internal port. We start it in a thread and forward authed requests to it.
def _start_dashboard():
    from dashboard_server import start_web_dashboard
    start_web_dashboard(host="127.0.0.1", port=14147)

@app.route("/", defaults={"path": ""}, methods=["GET", "POST"])
@app.route("/<path:path>", methods=["GET", "POST"])
def gate(path):
    if not session.get("auth"):
        return redirect(url_for("login"))
    import httpx
    target = f"http://127.0.0.1:14147/{path}"
    try:
        if request.method == "POST":
            r = httpx.post(target, content=request.get_data(),
                           headers={k:v for k,v in request.headers if k.lower() not in ("host",)},
                           params=request.args, timeout=15)
        else:
            r = httpx.get(target, params=request.args, timeout=15)
    except Exception as e:
        return f"Dashboard unreachable: {e}", 502
    return r.content, r.status_code, [(k, v) for k, v in r.headers.items()
                                      if k.lower() not in ("content-length", "transfer-encoding", "content-encoding")]

def _start_bot():
    # Your original bot main loop — import and run it here.
    # Whatever app.py's __main__ block does, call that function.
    from app import main as bot_main   # if you haven't already, wrap app.py bottom in `def main(): ...`
    asyncio.run(bot_main())

if __name__ == "__main__":
    threading.Thread(target=_start_dashboard, daemon=True).start()
    threading.Thread(target=_start_bot, daemon=True).start()
    app.run(host=HOST, port=PORT, threaded=True)
