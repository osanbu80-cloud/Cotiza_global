
AUTH_FLASH_HTML = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Cotiza Pro Global — Acceso</title>
  <style>
    *{box-sizing:border-box;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
    body{margin:0;min-height:100vh;background:#f3f5f8;display:flex;align-items:center;justify-content:center;padding:18px;color:#0f172a}
    .card{width:100%;max-width:420px;background:#fff;border-radius:20px;padding:28px 24px;box-shadow:0 12px 32px rgba(15,23,42,.08)}
    .brand{display:flex;align-items:center;justify-content:center;gap:10px;margin-bottom:8px}
    .brand h1{margin:0;font-size:30px;font-weight:800;color:#1d4ed8;letter-spacing:-.5px}
    .badge{background:linear-gradient(135deg,#334155,#0f172a);color:#facc15;font-weight:800;font-size:12px;padding:5px 10px;border-radius:999px}
    .sub{text-align:center;color:#475569;font-size:14px;line-height:1.4;margin:0 0 22px}
    .tabs{display:grid;grid-template-columns:1fr 1fr;background:#eef2f6;padding:4px;border-radius:12px;margin-bottom:20px}
    .tab{border:0;background:transparent;padding:11px 10px;border-radius:9px;font-weight:700;font-size:15px;color:#334155;cursor:pointer}
    .tab.active{background:#fff;color:#1d4ed8;box-shadow:0 2px 6px rgba(15,23,42,.06)}
    label{display:block;font-weight:700;font-size:14px;margin:0 0 7px;color:#0f172a}
    input{width:100%;padding:13px 14px;border:1px solid #cbd5e1;border-radius:12px;font-size:15px;margin-bottom:16px;outline:none}
    input:focus{border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.14)}
    .btn{width:100%;padding:14px;border:0;border-radius:12px;background:#2563eb;color:#fff;font-weight:800;font-size:16px;cursor:pointer}
    .btn:active{transform:scale(.99)}
    .msg{background:#fee2e2;color:#991b1b;padding:10px 12px;border-radius:10px;font-size:13px;margin-bottom:14px;font-weight:600}
    .hint{margin-top:14px;text-align:center;font-size:12px;color:#64748b}
  </style>
</head>
<body>
  <div class="card">
    <div class="brand"><h1>Cotiza Pro</h1><span class="badge">GLOBAL</span></div>
    <p class="sub">Cotizaciones PDF, control de saldos y cobros por WhatsApp</p>
    <div class="tabs">
      <button type="button" class="tab active" id="tabLogin" onclick="setMode('login')">Iniciar Sesión</button>
      <button type="button" class="tab" id="tabReg" onclick="setMode('register')">Crear Cuenta</button>
    </div>
    {% if error %}<div class="msg">{{ error }}</div>{% endif %}
    <form method="post" action="/auth">
      <input type="hidden" name="mode" id="modeInput" value="{{ mode or 'login' }}">
      <label for="identifier">Correo o celular de acceso</label>
      <input id="identifier" name="identifier" type="text" required autocomplete="username" placeholder="Ej: 3151234567 o correo@ejemplo.com">
      <label for="password">Contraseña</label>
      <input id="password" name="password" type="password" required minlength="4" autocomplete="current-password" placeholder="Mínimo 4 caracteres">
      <button type="submit" class="btn" id="submitBtn">Entrar a mi cuenta</button>
    </form>
    <div class="hint">Cada cuenta mantiene sus órdenes, clientes y ajustes aislados.</div>
  </div>
  <script>
    function setMode(m){
      document.getElementById('modeInput').value = m;
      const isReg = m === 'register';
      document.getElementById('tabLogin').classList.toggle('active', !isReg);
      document.getElementById('tabReg').classList.toggle('active', isReg);
      document.getElementById('submitBtn').textContent = isReg ? 'Crear mi cuenta' : 'Entrar a mi cuenta';
      document.getElementById('password').setAttribute('autocomplete', isReg ? 'new-password' : 'current-password');
    }
    setMode("{{ mode or 'login' }}");
  </script>
<nav class="bottom-nav" style="position:fixed;left:0;right:0;bottom:0;display:grid;grid-template-columns:repeat(4,1fr);background:#fff;border-top:1px solid #e5e7eb;z-index:999;">
  <a href="/" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:600;">+ Cotizar</a>
  <a href="/orders" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:600;">Órdenes</a>
  <a href="/profile" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:600;">Mi Negocio</a>
  <a href="/pro" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:700;">Pro</a>
</nav>
<style>body{padding-bottom:76px;}</style>
</body>
</html>"""

import hashlib, io, os, secrets, urllib.parse
from datetime import datetime
from functools import wraps
from flask import Flask, request, redirect, url_for, render_template_string, session, send_file, flash
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_conn, q, init_db, IS_PG
from pdf_gen import build_quote_pdf, fmt_money

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
APP_NAME = os.environ.get("APP_NAME", "Cotiza Global")

init_db()

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("ws_id"):
            return redirect(url_for("auth"))
        return fn(*args, **kwargs)
    return wrapper

def fetch_one(cur, sql, params=()):
    cur.execute(q(sql), params)
    row = cur.fetchone()
    return dict(row) if row else None

def fetch_all(cur, sql, params=()):
    cur.execute(q(sql), params)
    return [dict(r) for r in cur.fetchall()]

def fmt_cop_or_cur(minor, currency):
    val = (minor or 0) / 100.0
    if currency == "COP":
        return "$" + f"{int(round(val)):,}".replace(",", ".")
    return fmt_money(minor, currency)

LAYOUT = """<!doctype html><html lang="es"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="manifest" href="/static/manifest.json"><meta name="theme-color" content="#2563eb">
<title>{{ app_name }}</title>
<style>
  :root{--bg:#f1f5f9;--card:#ffffff;--line:#e2e8f0;--blue:#2563eb;--blue-d:#1d4ed8;--green:#16a34a;--amber:#d97706;--red:#dc2626;--text:#0f172a;--muted:#64748b}
  *{box-sizing:border-box}
  body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);margin:0;padding:12px 12px 86px;min-height:100vh}
  .wrap{max-width:560px;margin:0 auto}
  .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:12px}
  .kpi{background:var(--card);border-radius:16px;padding:12px;box-shadow:0 2px 10px rgba(15,23,42,.05)}
  .kpi .lbl{font-size:12px;color:var(--muted);font-weight:600}
  .kpi .val{font-size:17px;font-weight:800;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .kpi.g .val{color:var(--green)} .kpi.a .val{color:var(--amber)} .kpi.b .val{color:var(--blue)}
  .card{background:var(--card);border-radius:18px;padding:16px;margin-bottom:12px;box-shadow:0 2px 12px rgba(15,23,42,.06)}
  h2,h3{margin:0 0 12px;font-size:19px;color:var(--text)}
  label{display:block;font-size:13px;font-weight:700;color:#334155;margin-top:12px}
  input,select,textarea{width:100%;padding:12px 14px;border-radius:12px;border:1px solid #cbd5e1;background:#fff;color:var(--text);font-size:15px;margin-top:6px}
  input:focus,select:focus,textarea:focus{outline:none;border-color:var(--blue);box-shadow:0 0 0 3px rgba(37,99,235,.14)}
  .btn{width:100%;padding:13px 16px;border-radius:12px;border:none;font-size:15px;font-weight:700;cursor:pointer;margin-top:12px;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:6px}
  .btn-primary{background:var(--blue);color:#fff} .btn-primary:hover{background:var(--blue-d)}
  .btn-yellow{background:#fde047;color:#1e293b}
  .btn-soft-b{background:#dbeafe;color:#1d4ed8;width:auto;padding:9px 14px;font-size:13px;margin:0}
  .btn-soft-g{background:#dcfce7;color:#15803d;width:auto;padding:9px 14px;font-size:13px;margin:0}
  .btn-soft-r{background:#fee2e2;color:#b91c1c;width:auto;padding:9px 14px;font-size:13px;margin:0}
  .btn-soft-n{background:#f1f5f9;color:#334155;width:auto;padding:9px 14px;font-size:13px;margin:0}
  .row-flex{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:10px}
  .item-row{display:grid;grid-template-columns:1.6fr .55fr .9fr auto;gap:6px;align-items:center;margin-top:8px}
  .item-row input{margin-top:0;padding:10px;font-size:14px}
  .item-del{background:#fee2e2;color:#dc2626;border:none;border-radius:10px;width:38px;height:40px;font-weight:800;cursor:pointer}
  .summary{background:#f8fafc;border:1px solid var(--line);border-radius:14px;padding:14px;margin-top:14px}
  .sum-line{display:flex;justify-content:space-between;align-items:center;padding:6px 0;font-size:15px}
  .sum-line input{width:140px;margin:0;text-align:right;font-weight:700}
  .badge{display:inline-block;padding:3px 9px;border-radius:8px;font-size:12px;font-weight:700;margin-left:6px}
  .st-pending,.st-sent,.st-approved{background:#fef3c7;color:#b45309}
  .st-paid{background:#dcfce7;color:#15803d}
  .st-cancelled{background:#fee2e2;color:#b91c1c}
  .actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
  .flash{background:#dcfce7;color:#166534;padding:12px 14px;border-radius:12px;font-weight:700;margin-bottom:12px;font-size:14px}
  .bottom-nav{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);display:grid;grid-template-columns:repeat(4,1fr);z-index:50}
  .bottom-nav a{text-decoration:none;color:var(--muted);padding:10px 6px;text-align:center;font-size:13px;font-weight:700;border-bottom:3px solid transparent}
  .bottom-nav a.active{color:var(--blue);border-bottom-color:var(--blue)}
</style></head><body><div class="wrap">
  {% if session.get("ws_id") and kpis is defined %}
  <div class="kpis">
    <div class="kpi g"><div class="lbl">Cobrado Mes</div><div class="val">{{ kpis.paid }}</div></div>
    <div class="kpi a"><div class="lbl">Por Cobrar</div><div class="val">{{ kpis.pending }}</div></div>
    <div class="kpi b"><div class="lbl">Órdenes</div><div class="val">{{ kpis.count }}</div></div>
  </div>
  {% endif %}
  {% for m in get_flashed_messages() %}<div class="flash">{{ m }}</div>{% endfor %}
  {{ body|safe }}
</div>
{% if session.get("ws_id") %}
<nav class="bottom-nav">
  <a href="/" class="{{ 'active' if active_tab=='quote' else '' }}">+ Cotizar</a>
  <a href="/orders" class="{{ 'active' if active_tab=='orders' else '' }}">Órdenes</a>
  <a href="/profile" class="{{ 'active' if active_tab=='profile' else '' }}">Mi Negocio</a>
<a href="/pro" class="tab{% if request.path=='/pro' %} active{% endif %}">Pro</a></nav>
{% endif %}
<nav class="nav">
  <a href="/" class="{% if request.path == '/' %}active{% endif %}">+ Cotizar</a>
  <a href="/orders" class="{% if request.path == '/orders' %}active{% endif %}">Órdenes</a>
  <a href="/profile" class="{% if request.path == '/profile' %}active{% endif %}">Mi Negocio</a>
  <a href="/pro" class="{% if request.path == '/pro' %}active{% endif %}">Pro</a>
</nav>
<style>body{padding-bottom:76px;}</style>
</body></html>"""

def get_kpis(cur, ws_id, currency):
    rows = fetch_all(cur, "SELECT status, total_minor, balance_minor FROM quotes WHERE workspace_id=?", (ws_id,))
    paid = sum(r["total_minor"] for r in rows if r["status"] == "paid")
    pending = sum(r.get("balance_minor", r["total_minor"]) for r in rows if r["status"] not in ("paid", "cancelled"))
    return {"paid": fmt_cop_or_cur(paid, currency), "pending": fmt_cop_or_cur(pending, currency), "count": len(rows)}

def render_page(body, active_tab="", kpis=None, **ctx):
    return render_template_string(LAYOUT, app_name=APP_NAME, active_tab=active_tab, kpis=kpis,
                                  body=render_template_string(body, **ctx))

@app.route("/health")
def health():
    return {"ok": True, "db": "postgres" if IS_PG else "sqlite"}

@app.route("/auth", methods=["GET", "POST"])
def auth():
    if request.method == "POST":
        mode = request.form.get("mode", "login")
        email = (request.form.get("email") or request.form.get("identifier") or "").strip().lower()
        pw = request.form.get("password", "")
        conn = get_conn()
        cur = conn.cursor()
        if mode == "register":
            name = (request.form.get("name") or request.form.get("biz_name") or "Mi Negocio").strip()
            currency = request.form.get("currency", "COP").strip().upper()[:3]
            if fetch_one(cur, "SELECT id FROM workspaces WHERE email=?", (email,)):
                flash("Ese correo ya está registrado.")
            else:
                cur.execute(q("INSERT INTO workspaces (name,email,password_hash,default_currency) VALUES (?,?,?,?)"),
                            (name, email, generate_password_hash(pw), currency))
                conn.commit()
                ws = fetch_one(cur, "SELECT * FROM workspaces WHERE email=?", (email,))
                session["ws_id"] = ws["id"]
                conn.close()
                flash("Bienvenido.")
                return redirect(url_for("dashboard"))
        else:
            ws = fetch_one(cur, "SELECT * FROM workspaces WHERE email=?", (email,))
            if ws and check_password_hash(ws["password_hash"], pw):
                session["ws_id"] = ws["id"]
                conn.close()
                flash("Bienvenido de nuevo.")
                return redirect(url_for("dashboard"))
            flash("Credenciales inválidas.")
        conn.close()
    body = """
    <div class="card">
      <h2>Iniciar sesión</h2>
      <form method="post">
        <input type="hidden" name="mode" value="login">
        <label>Correo</label><input name="email" type="email" required placeholder="correo@negocio.com">
        <label>Contraseña</label><input name="password" type="password" required placeholder="••••••••">
        <button class="btn btn-primary" type="submit">Entrar</button>
      </form>
    </div>
    <div class="card">
      <h2>Registrar mi negocio</h2>
      <form method="post">
        <input type="hidden" name="mode" value="register">
        <label>Nombre comercial o tuyo</label><input name="name" required placeholder="Ej: Reparaciones Pro">
        <label>Correo</label><input name="email" type="email" required placeholder="correo@negocio.com">
        <label>Contraseña</label><input name="password" type="password" required placeholder="Mínimo 4 caracteres">
        <label>Moneda</label>
        <select name="currency">
          <option value="COP">COP ($)</option><option value="USD">USD</option><option value="MXN">MXN</option><option value="EUR">EUR</option>
        </select>
        <button class="btn btn-yellow" type="submit">Registrar mi negocio</button>
      </form>

    <script>
      async function sendPdfWa(slug, client, waUrl, waText){
        const pdfUrl = `/q/${slug}/pdf`;
        try{
          const res = await fetch(pdfUrl, {credentials: 'same-origin'});
          if(!res.ok) throw new Error('pdf');
          const blob = await res.blob();
          const file = new File([blob], `${slug}.pdf`, {type: 'application/pdf'});
          if(navigator.canShare && navigator.canShare({files: [file]})){
            await navigator.share({title: `${slug} - ${client}`, text: waText, files: [file]});
            return;
          }
        }catch(e){
          if(e && e.name === 'AbortError') return;
        }
        const dl = await fetch(pdfUrl, {credentials: 'same-origin'});
        if(dl.ok){
          const blob = await dl.blob();
          const a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = `${slug}.pdf`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(()=>URL.revokeObjectURL(a.href), 4000);
        }
        window.open(waUrl, '_blank', 'noopener');
      }
    </script>
    </div>"""
    exact_auth_html = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Cotiza Pro Global — Acceso</title>
  <style>
    *{box-sizing:border-box;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
    body{margin:0;min-height:100vh;background:#eef1f6;display:flex;align-items:center;justify-content:center;padding:18px;color:#0f172a}
    .card{width:100%;max-width:420px;background:#fff;border-radius:24px;padding:32px 24px 28px;box-shadow:0 16px 36px rgba(15,23,42,.08)}
    .brand{display:flex;align-items:center;justify-content:center;gap:12px;margin-bottom:10px}
    .brand h1{margin:0;font-size:36px;font-weight:800;color:#1d4ed8;letter-spacing:-.7px;line-height:1.05}
    .badge{display:inline-flex;align-items:center;gap:5px;background:linear-gradient(180deg,#334155,#0f172a);color:#facc15;font-weight:800;font-size:13px;padding:7px 13px;border-radius:999px;border:2px solid #eab308;letter-spacing:.4px}
    .sub{text-align:center;color:#475569;font-size:16px;line-height:1.35;margin:0 0 24px}
    .tabs{display:grid;grid-template-columns:1fr 1fr;background:#eef2f7;padding:5px;border-radius:16px;margin-bottom:22px}
    .tab{border:0;background:transparent;padding:13px 10px;border-radius:12px;font-weight:700;font-size:16px;color:#334155;cursor:pointer}
    .tab.active{background:#fff;color:#1d4ed8;box-shadow:0 3px 10px rgba(15,23,42,.08)}
    label{display:block;font-weight:700;font-size:15px;margin:0 0 8px;color:#0f172a}
    input,select{width:100%;padding:15px 16px;border:1.5px solid #cbd5e1;border-radius:16px;font-size:16px;margin-bottom:18px;background:#fff;color:#0f172a;outline:none}
    input::placeholder{color:#94a3b8}
    input:focus,select:focus{border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.15)}
    .btn{width:100%;padding:16px;border:0;border-radius:16px;background:#2563eb;color:#fff;font-weight:800;font-size:18px;cursor:pointer;box-shadow:0 8px 20px rgba(37,99,235,.22)}
    .msg{background:#fee2e2;color:#991b1b;padding:11px 14px;border-radius:12px;font-size:14px;margin-bottom:16px;font-weight:600}
    .reg-only{display:none}
  </style>
</head>
<body>
  <div class="card">
    <div class="brand"><h1>Cotiza Pro</h1><span class="badge">GLOBAL</span></div>
    <p class="sub">Cotizaciones PDF, control de saldos y cobros por WhatsApp</p>
    <div class="tabs">
      <button type="button" class="tab active" id="tabLogin" onclick="setMode('login')">Iniciar Sesión</button>
      <button type="button" class="tab" id="tabReg" onclick="setMode('register')">Crear Cuenta</button>
    </div>
    {% if error %}<div class="msg">{{ error }}</div>{% endif %}
    <form method="post" action="/auth">
      <input type="hidden" name="mode" id="modeInput" value="{{ mode or 'login' }}">
      <div class="reg-only" id="regFields">
        <label for="name">Nombre comercial o tuyo</label>
        <input id="name" name="name" type="text" placeholder="Ej: Reparaciones Pro">
      </div>
      <label for="email">Correo o celular de acceso</label>
      <input id="email" name="email" type="text" required autocomplete="username" placeholder="Ej: 3151234567 o correo@ejemplo.com">
      <label for="password">Contraseña</label>
      <input id="password" name="password" type="password" required minlength="4" autocomplete="current-password" placeholder="Mínimo 4 caracteres">
      <div class="reg-only" id="currFields">
        <label for="currency">Moneda</label>
        <select id="currency" name="currency">
          <option value="COP">COP ($)</option>
          <option value="USD">USD ($)</option>
        </select>
      </div>
      <button type="submit" class="btn" id="submitBtn">Entrar a mi cuenta</button>
    </form>
  </div>
  <script>
    function setMode(m){
      document.getElementById('modeInput').value = m;
      const isReg = m === 'register';
      document.getElementById('tabLogin').classList.toggle('active', !isReg);
      document.getElementById('tabReg').classList.toggle('active', isReg);
      document.getElementById('regFields').style.display = isReg ? 'block' : 'none';
      document.getElementById('currFields').style.display = isReg ? 'block' : 'none';
      document.getElementById('submitBtn').textContent = isReg ? 'Crear mi cuenta' : 'Entrar a mi cuenta';
      document.getElementById('password').setAttribute('autocomplete', isReg ? 'new-password' : 'current-password');
    }
    setMode("{{ mode or 'login' }}");
  </script>
<nav class="bottom-nav" style="position:fixed;left:0;right:0;bottom:0;display:grid;grid-template-columns:repeat(4,1fr);background:#fff;border-top:1px solid #e5e7eb;z-index:999;">
  <a href="/" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:600;">+ Cotizar</a>
  <a href="/orders" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:600;">Órdenes</a>
  <a href="/profile" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:600;">Mi Negocio</a>
  <a href="/pro" style="padding:12px 4px;text-align:center;text-decoration:none;font-weight:700;">Pro</a>
</nav>
<style>body{padding-bottom:76px;}</style>
</body>
</html>"""
    return render_template_string(exact_auth_html, error=locals().get("error") or locals().get("err"), mode=locals().get("mode") or request.form.get("mode") or "login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth"))

@app.route("/", methods=["GET", "POST"])
@login_required
def dashboard():
    conn = get_conn()
    cur = conn.cursor()
    ws = fetch_one(cur, "SELECT * FROM workspaces WHERE id=?", (session["ws_id"],))

    if request.method == "POST":
        client_name = request.form.get("client_name", "").strip()
        client_phone = request.form.get("client_phone", "").strip()
        job_title = request.form.get("job_title", "").strip()
        descs = request.form.getlist("item_desc")
        qtys = request.form.getlist("item_qty")
        prices = request.form.getlist("item_price")
        advance_val = float(request.form.get("advance_amount", "0") or 0)

        items_parsed = []
        subtotal_minor = 0
        for d, qv, pv in zip(descs, qtys, prices):
            desc = (d or "").strip() or (job_title or "Servicio")
            qty = max(1, int(float(qv or 1)))
            unit_minor = int(round(float(pv or 0) * 100))
            if unit_minor > 0 or len(descs) == 1:
                items_parsed.append((desc, qty, unit_minor))
                subtotal_minor += qty * unit_minor

        tax_minor = int(round(subtotal_minor * ((ws.get("tax_rate_bps") or 0) / 10000.0)))
        total_minor = subtotal_minor + tax_minor
        advance_minor = max(0, min(total_minor, int(round(advance_val * 100))))
        balance_minor = total_minor - advance_minor
        adv_pct = int(round((advance_minor / total_minor) * 100)) if total_minor else 0

        slug = "ORD-" + datetime.now().strftime("%Y%m%d%H%M%S") + secrets.token_hex(1).upper()
        cur.execute(q("""
            INSERT INTO quotes (workspace_id,slug,client_name,client_phone,currency,status,subtotal_minor,tax_minor,total_minor,advance_pct,advance_minor,balance_minor,notes)
            VALUES (?,?,?,?,?,'pending',?,?,?,?,?,?,?)
        """), (ws["id"], slug, client_name, client_phone, ws["default_currency"],
                subtotal_minor, tax_minor, total_minor, adv_pct, advance_minor, balance_minor, job_title))
        conn.commit()
        q_row = fetch_one(cur, "SELECT id FROM quotes WHERE slug=?", (slug,))
        for desc, qty, unit_minor in items_parsed:
            cur.execute(q("INSERT INTO quote_items (quote_id,description,qty,unit_price_minor) VALUES (?,?,?,?)"),
                        (q_row["id"], desc, qty, unit_minor))
        conn.commit()
        flash(f"Orden {slug} guardada.")
        conn.close()
        return redirect(url_for("orders"))

    kpis = get_kpis(cur, ws["id"], ws["default_currency"])
    conn.close()

    body = """
    <div class="card">
      <h2>Nueva Cotización / Orden</h2>
      <form method="post" id="quoteForm">
        <input name="client_name" required placeholder="Nombre del cliente (Ej: Carlos Pérez)">
        <input name="client_phone" placeholder="WhatsApp del cliente (Ej: 3151234567)">
        <input name="job_title" placeholder="Trabajo a realizar (Ej: Mantenimiento Aire Acondicionado)">

        <div class="row-flex">
          <span style="font-size:12px;font-weight:800;color:#64748b;letter-spacing:.4px">MANO DE OBRA Y REPUESTOS</span>
          <button type="button" class="btn btn-soft-b" onclick="addItem()">+ Agregar ítem</button>
        </div>

        <div id="itemsBox">
          <div class="item-row">
            <input name="item_desc" value="Mano de obra" placeholder="Descripción" required>
            <input name="item_qty" type="number" min="1" value="1" oninput="calc()">
            <input name="item_price" type="number" step="0.01" value="80000" oninput="calc()">
            <button type="button" class="item-del" onclick="delItem(this)">×</button>
          </div>
        </div>

        <div class="summary">
          <div class="sum-line"><span>Total Cotización:</span><strong id="sumTotal" style="font-size:20px">$80.000</strong></div>
          <div class="sum-line">
            <span>Anticipo / Abono ($):</span>
            <input name="advance_amount" id="advInput" type="number" step="0.01" min="0" value="0" oninput="calc()">
          </div>
          <div class="actions">
            <button type="button" class="btn btn-soft-n" onclick="setAdvPct(0)">0%</button>
            <button type="button" class="btn btn-soft-n" onclick="setAdvPct(30)">30%</button>
            <button type="button" class="btn btn-soft-n" onclick="setAdvPct(50)">50%</button>
            <button type="button" class="btn btn-soft-n" onclick="setAdvPct(100)">100%</button>
          </div>
          <div class="sum-line" style="margin-top:6px"><span>Saldo pendiente:</span><strong id="sumBal" style="color:#d97706;font-size:18px">$80.000</strong></div>
        </div>

        <button class="btn btn-primary" type="submit">Guardar y Generar PDF</button>
      </form>
    </div>

    <script>
      const CUR = "{{ ws['default_currency'] }}";
      function fmt(n){
        if(CUR === "COP") return "$" + Math.round(n).toLocaleString("es-CO");
        return CUR + " " + n.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
      }
      function getTotal(){
        let tot = 0;
        document.querySelectorAll("#itemsBox .item-row").forEach(row=>{
          const q = parseFloat(row.querySelector('[name="item_qty"]').value) || 0;
          const p = parseFloat(row.querySelector('[name="item_price"]').value) || 0;
          tot += q * p;
        });
        return tot;
      }
      function calc(){
        const tot = getTotal();
        const adv = Math.min(tot, Math.max(0, parseFloat(document.getElementById("advInput").value) || 0));
        const bal = tot - adv;
        document.getElementById("sumTotal").textContent = fmt(tot);
        document.getElementById("sumBal").textContent = fmt(bal);
      }
      function setAdvPct(pct){
        const tot = getTotal();
        document.getElementById("advInput").value = Math.round(tot * pct / 100);
        calc();
      }
      function addItem(){
        const div = document.createElement("div");
        div.className = "item-row";
        div.innerHTML = `<input name="item_desc" placeholder="Repuesto o servicio" required>
          <input name="item_qty" type="number" min="1" value="1" oninput="calc()">
          <input name="item_price" type="number" step="0.01" value="0" oninput="calc()">
          <button type="button" class="item-del" onclick="delItem(this)">×</button>`;
        document.getElementById("itemsBox").appendChild(div);
        calc();
      }
      function delItem(btn){
        const rows = document.querySelectorAll("#itemsBox .item-row");
        if(rows.length > 1){ btn.parentElement.remove(); calc(); }
      }
      calc();
    </script>"""
    return render_page(body, active_tab="quote", kpis=kpis, ws=ws)

@app.route("/orders", methods=["GET", "POST"])
@login_required
def orders():
    conn = get_conn()
    cur = conn.cursor()
    ws = fetch_one(cur, "SELECT * FROM workspaces WHERE id=?", (session["ws_id"],))

    if request.method == "POST":
        oid = int(request.form.get("id", "0"))
        action = request.form.get("action")
        if action == "paid":
            cur.execute(q("UPDATE quotes SET status='paid', balance_minor=0 WHERE id=? AND workspace_id=?"), (oid, ws["id"]))
            flash("Orden marcada como pagada.")
        elif action == "cancelled":
            cur.execute(q("UPDATE quotes SET status='cancelled' WHERE id=? AND workspace_id=?"), (oid, ws["id"]))
            flash("Cotización cancelada.")
        elif action == "delete":
            cur.execute(q("DELETE FROM quote_items WHERE quote_id=?"), (oid,))
            cur.execute(q("DELETE FROM quotes WHERE id=? AND workspace_id=?"), (oid, ws["id"]))
            flash("Cotización eliminada.")
        conn.commit()

    items = fetch_all(cur, "SELECT * FROM quotes WHERE workspace_id=? ORDER BY id DESC LIMIT 100", (ws["id"],))
    kpis = get_kpis(cur, ws["id"], ws["default_currency"])
    conn.close()

    base_url = request.host_url.rstrip("/")
    enriched = []
    for o in items:
        phone = "".join(ch for ch in (o.get("client_phone") or "") if ch.isdigit())
        if len(phone) == 10 and ws["default_currency"] == "COP":
            phone = "57" + phone
        pdf_url = f"{base_url}/q/{o['slug']}/pdf"
        raw_msg = f"Hola {o['client_name']}, aquí tienes tu cotización {o['slug']} ({fmt_cop_or_cur(o['total_minor'], o['currency'])}): {pdf_url}"
        msg = urllib.parse.quote(raw_msg)
        o["wa_text"] = raw_msg
        o["wa_url"] = f"https://wa.me/{phone}?text={msg}" if phone else f"https://wa.me/?text={msg}"
        enriched.append(o)

    body = """
    <div class="card">
      <h2>Órdenes y Cotizaciones</h2>
      {% for o in items %}
        <div style="border:1px solid var(--line);border-radius:16px;padding:14px;margin-bottom:12px">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
            <div>
              <strong style="font-size:15px">{{ o['slug'] }} — {{ o['client_name'] }}</strong>
              <span class="badge st-{{ o['status'] }}">{{ 'Pagada' if o['status']=='paid' else ('Cancelada' if o['status']=='cancelled' else 'Pendiente') }}</span>
            </div>
            <strong style="font-size:17px;white-space:nowrap">{{ fmt(o['total_minor'], o['currency']) }}</strong>
          </div>
          <div style="font-size:13px;color:var(--muted);margin-top:6px">
            {{ o['notes'] or 'Servicio' }} | Anticipo: {{ fmt(o.get('advance_minor',0), o['currency']) }} | Saldo: {{ fmt(o.get('balance_minor',0), o['currency']) }}
          </div>
<div class="actions">
            <a class="btn btn-soft-b" href="/q/{{ o['slug'] }}/pdf" download="{{ o['slug'] }}.pdf">PDF</a>
            <form method="post" style="display:inline"><input type="hidden" name="id" value="{{ o['id'] }}"><button class="btn btn-soft-g" name="action" value="paid">Marcar como pagada</button></form>
            <form method="post" style="display:inline"><input type="hidden" name="id" value="{{ o['id'] }}"><button class="btn btn-soft-r" name="action" value="cancelled">Cancelar cotización</button></form>
            <form method="post" style="display:inline"><input type="hidden" name="id" value="{{ o['id'] }}"><button class="btn btn-soft-n" name="action" value="delete">Eliminar cotización</button></form>
          </div>
        </div>
      {% else %}<p style="color:var(--muted)">Aún no tienes órdenes.</p>{% endfor %}
    </div>"""
    return render_page(body, active_tab="orders", kpis=kpis, items=enriched, fmt=fmt_cop_or_cur)

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    conn = get_conn()
    cur = conn.cursor()
    if request.method == "POST":
        cur.execute(q("""
            UPDATE workspaces SET name=?, phone=?, city=?, payment_accounts=?, warranty_note=?, default_currency=? WHERE id=?
        """), (
            request.form.get("name", "").strip(),
            request.form.get("phone", "").strip(),
            request.form.get("city", "").strip(),
            request.form.get("payment_accounts", "").strip(),
            request.form.get("warranty_note", "").strip(),
            request.form.get("default_currency", "COP").strip().upper()[:3],
            session["ws_id"],
        ))
        conn.commit()
        flash("Datos del negocio guardados.")
    ws = fetch_one(cur, "SELECT * FROM workspaces WHERE id=?", (session["ws_id"],))
    kpis = get_kpis(cur, ws["id"], ws["default_currency"])
    conn.close()
    body = """
    <div class="card">
      <h2>Datos de tu Negocio (Salen en el PDF)</h2>
      <form method="post">
        <label>Nombre comercial o tuyo</label><input name="name" value="{{ ws['name'] }}" required>
        <label>Teléfono / WhatsApp</label><input name="phone" value="{{ ws.get('phone','') }}">
        <label>Ciudad</label><input name="city" value="{{ ws.get('city','') }}">
        <label>Cuentas para recibir pagos (Nequi / Bancolombia)</label><input name="payment_accounts" value="{{ ws.get('payment_accounts','') }}">
        <label>Nota de garantía o condiciones</label><textarea name="warranty_note" rows="3">{{ ws.get('warranty_note','') }}</textarea>
        <label>Moneda</label>
        <select name="default_currency">
          <option value="{{ ws['default_currency'] }}">{{ ws['default_currency'] }}</option>
          <option value="COP">COP</option><option value="USD">USD</option><option value="MXN">MXN</option><option value="EUR">EUR</option>
        </select>
        <button class="btn btn-primary" type="submit">Guardar Datos del Negocio</button>
      </form>
      <a class="btn btn-soft-r" style="width:100%;margin-top:12px" href="/logout">Cerrar sesión</a>
    </div>"""
    return render_page(body, active_tab="profile", kpis=kpis, ws=ws)

@app.route("/q/<slug>")
def public_quote(slug):
    return redirect(url_for("quote_pdf", slug=slug))

@app.route("/q/<slug>/pdf")
def quote_pdf(slug):
    conn = get_conn()
    cur = conn.cursor()
    quote = fetch_one(cur, "SELECT * FROM quotes WHERE slug=?", (slug,))
    if not quote:
        conn.close()
        return "No encontrado", 404
    ws = fetch_one(cur, "SELECT * FROM workspaces WHERE id=?", (quote["workspace_id"],))
    items = fetch_all(cur, "SELECT * FROM quote_items WHERE quote_id=?", (quote["id"],))
    conn.close()
    pdf_bytes = build_quote_pdf(ws, quote, items)
    inline = request.args.get("view") == "1"
    return send_file(io.BytesIO(pdf_bytes), mimetype="application/pdf",
                     as_attachment=not inline, download_name=f"{slug}.pdf")

app.config.setdefault("SESSION_COOKIE_HTTPONLY", True)
app.config.setdefault("SESSION_COOKIE_SAMESITE", "Lax")

def _ensure_user_id_columns(conn):
    cur = conn.cursor()
    for tbl in ("orders", "business_settings", "clients"):
        try:
            cols = [r[1] for r in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
        except Exception:
            continue
        if cols and "user_id" not in cols:
            cur.execute(f"ALTER TABLE {tbl} ADD COLUMN user_id INTEGER")
            cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{tbl}_user_id ON {tbl}(user_id)")
    conn.commit()

def _order_belongs_to_session(order_row, uid):
    if uid is None:
        return False
    try:
        owner = order_row["user_id"] if "user_id" in order_row.keys() else None
    except Exception:
        owner = getattr(order_row, "user_id", None)
    return owner == uid


import hashlib as _hashlib
from datetime import datetime as _dt, timedelta as _td

FREE_QUOTE_LIMIT = 10
PRO_PRICE_COP = 14900

def _nequi_key():
    return (_os.environ.get("NEQUI_KEY") or "3043711233").strip()

def _ensure_pro_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_pro_plans (
            user_id INTEGER PRIMARY KEY,
            pro_until TEXT,
            updated_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS pro_activation_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            receipt_hash TEXT NOT NULL,
            code TEXT NOT NULL UNIQUE,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS pro_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            receipt_hash TEXT NOT NULL UNIQUE,
            filename TEXT,
            amount_cop INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()

def _get_user_pro_status(conn, uid):
    _ensure_pro_tables(conn)
    cur = conn.cursor()
    row = cur.execute("SELECT pro_until FROM user_pro_plans WHERE user_id = ?", (uid,)).fetchone()
    if not row or not row[0]:
        return False, None
    try:
        until_dt = _dt.fromisoformat(row[0])
    except Exception:
        return False, row[0]
    now = _dt.utcnow()
    return (until_dt > now), until_dt.strftime("%Y-%m-%d %H:%M UTC")

def _count_user_orders(conn, uid):
    cur = conn.cursor()
    for q in (
        "SELECT COUNT(*) FROM orders WHERE user_id = ?",
        "SELECT COUNT(*) FROM orders WHERE workspace_id = ?",
        "SELECT COUNT(*) FROM quotes WHERE user_id = ?",
    ):
        try:
            r = cur.execute(q, (uid,)).fetchone()
            if r is not None:
                return int(r[0] or 0)
        except Exception:
            continue
    return 0

def _can_create_quote(conn, uid):
    is_pro, _ = _get_user_pro_status(conn, uid)
    if is_pro:
        return True, None
    used = _count_user_orders(conn, uid)
    if used >= FREE_QUOTE_LIMIT:
        return False, f"Alcanzaste el límite de {FREE_QUOTE_LIMIT} cotizaciones gratis. Activa PRO ($14.900 / 30 días) en el panel Pro."
    return True, None


@app.route("/pro", methods=["GET", "POST"])
def pro_panel():
    uid = session.get("user_id")
    if not uid:
        return redirect("/auth?next=/pro")
    conn = get_conn()
    _ensure_pro_tables(conn)
    msg = None
    err = None

    if request.method == "POST":
        f = request.files.get("receipt")
        if not f or not f.filename:
            err = "Sube la imagen o captura del comprobante Nequi."
        else:
            raw = f.read()
            if not raw:
                err = "El archivo del comprobante está vacío."
            else:
                rhash = _hashlib.sha256(raw).hexdigest()
                exists = conn.execute("SELECT id FROM pro_receipts WHERE receipt_hash = ?", (rhash,)).fetchone()
                if exists:
                    err = "Ese comprobante ya fue usado anteriormente. Sube un pago nuevo."
                else:
                    up_dir = pathlib.Path("uploads/receipts")
                    up_dir.mkdir(parents=True, exist_ok=True)
                    safe_name = f"u{uid}_{rhash[:12]}_{pathlib.Path(f.filename).name}"
                    (up_dir / safe_name).write_bytes(raw)
                    now = _dt.utcnow()
                    cur_active, cur_until = _get_user_pro_status(conn, uid)
                    base_dt = now
                    if cur_active and cur_until:
                        try:
                            base_dt = max(now, _dt.fromisoformat(cur_until.replace(" UTC", "")))
                        except Exception:
                            base_dt = now
                    code_issued = f"PRO-{_dt.utcnow().strftime('%y%m')}-{secrets.token_hex(3).upper()}"
                    new_until_dt = base_dt + _td(days=30)
                    new_until = new_until_dt.isoformat()
                    conn.execute("INSERT INTO pro_activation_codes (user_id, receipt_hash, code, expires_at, created_at) VALUES (?, ?, ?, ?, ?)", (uid, rhash, code_issued, new_until, now.isoformat()))
                    conn.execute(
                        "INSERT INTO pro_receipts (user_id, receipt_hash, filename, amount_cop, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (uid, rhash, safe_name, PRO_PRICE_COP, "active", now.isoformat()),
                    )
                    conn.execute(
                        """
                        INSERT INTO user_pro_plans (user_id, pro_until, updated_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            pro_until = excluded.pro_until,
                            updated_at = excluded.updated_at
                        """,
                        (uid, new_until, now.isoformat()),
                    )
                    conn.commit()
                    msg = f"¡Plan PRO activado por 30 días! Código liberado: {code_issued}"

    is_pro, pro_until_str = _get_user_pro_status(conn, uid)
    used_quotes = _count_user_orders(conn, uid)
    remaining_free = max(0, FREE_QUOTE_LIMIT - used_quotes)
    nequi_key = _nequi_key()

    html = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Cotiza Pro — Plan PRO</title>
  <style>
    body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f3f5f8;color:#0f172a;padding:16px 16px 88px}
    .wrap{max-width:520px;margin:0 auto}
    .card{background:#fff;border-radius:18px;padding:20px;box-shadow:0 8px 24px rgba(15,23,42,.06);margin-bottom:14px}
    .badge{display:inline-block;padding:5px 10px;border-radius:999px;font-weight:800;font-size:12px}
    .on{background:#dcfce7;color:#166534}.off{background:#fef3c7;color:#92400e}
    .keybox{background:#f8fafc;border:1px dashed #94a3b8;border-radius:12px;padding:12px;font-weight:800;font-size:18px;margin:10px 0}
    input[type=file]{width:100%;margin:10px 0 14px}
    button{width:100%;padding:14px;border:0;border-radius:12px;background:#2563eb;color:#fff;font-weight:800;font-size:16px;cursor:pointer}
    .ok{background:#dcfce7;color:#166534;padding:12px;border-radius:12px;margin-bottom:12px;font-weight:700}
    .err{background:#fee2e2;color:#991b1b;padding:12px;border-radius:12px;margin-bottom:12px;font-weight:700}
    .nav{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid #e2e8f0;display:grid;grid-template-columns:repeat(4,1fr);text-align:center}
    .nav a{padding:12px 6px;text-decoration:none;color:#334155;font-weight:700;font-size:13px}
    .nav a.active{color:#2563eb;border-top:3px solid #2563eb}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
        <h2 style="margin:0">Nivel PRO</h2>
        {% if is_pro %}<span class="badge on">ACTIVO</span>{% else %}<span class="badge off">GRATIS ({{ used_quotes }}/{{ limit }})</span>{% endif %}
      </div>
      <p style="color:#475569;margin:8px 0 0">
        {% if is_pro %}
          Cotizaciones ilimitadas vigentes hasta <strong>{{ pro_until }}</strong>.
        {% else %}
          Plan gratuito: hasta <strong>{{ limit }} cotizaciones</strong> (te quedan <strong>{{ remaining }}</strong>). Luego paga <strong>$14.900 COP</strong> por 30 días.
        {% endif %}
      </p>
    </div>

    {% if msg %}<div class="ok">{{ msg }}</div>{% endif %}
    {% if err %}<div class="err">{{ err }}</div>{% endif %}

    <div class="card">
      <h3 style="margin:0 0 6px">Pagar por llave Nequi — $14.900 COP</h3>
      <p style="color:#475569;margin:0">Consigna a la llave Nequi y sube tu comprobante para activar 30 días ilimitados:</p>
      <div class="keybox" style="display:flex;align-items:center;justify-content:space-between;gap:10px"><span id="nequiVal">Llave Nequi: {{ nequi_key }}</span><button type="button" onclick="copyNequi()" style="width:auto;padding:8px 14px;font-size:13px;border-radius:10px">Copiar</button></div><script>function copyNequi(){const t="{{ nequi_key }}";if(navigator.clipboard){navigator.clipboard.writeText(t).catch(()=>{});}const el=document.createElement("textarea");el.value=t;document.body.appendChild(el);el.select();try{document.execCommand("copy");}catch(e){}el.remove();}</script>
      <form method="post" action="/pro" enctype="multipart/form-data">
        <label for="receipt"><strong>Comprobante de pago (imagen)</strong></label>
        <input id="receipt" name="receipt" type="file" accept="image/*" required>
        <button type="submit">Activar PRO por 30 días</button>
      </form>
    </div>
  </div>
  <nav class="nav">
  <a href="/" class="{% if request.path == '/' %}active{% endif %}">+ Cotizar</a>
  <a href="/orders" class="{% if request.path == '/orders' %}active{% endif %}">Órdenes</a>
  <a href="/profile" class="{% if request.path == '/profile' %}active{% endif %}">Mi Negocio</a>
  <a href="/pro" class="{% if request.path == '/pro' %}active{% endif %}">Pro</a>
</nav>
<style>body{padding-bottom:76px;}</style>
</body>
</html>"""
    return render_template_string(
        html,
        is_pro=is_pro,
        pro_until=pro_until_str or "",
        used_quotes=used_quotes,
        limit=FREE_QUOTE_LIMIT,
        remaining=remaining_free,
        nequi_key=nequi_key,
        msg=msg,
        err=err,
    )
