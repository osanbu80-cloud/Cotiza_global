import hashlib, io, os, secrets, urllib.parse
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
    return cur.fetchone()

def fetch_all(cur, sql, params=()):
    cur.execute(q(sql), params)
    return cur.fetchall()

LAYOUT = """<!doctype html><html lang="es"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="manifest" href="/static/manifest.json"><meta name="theme-color" content="#0b0f17">
<title>{{ app_name }}</title>
<style>
  body{font-family:system-ui,sans-serif;background:#0b0f17;color:#e5e7eb;margin:0;padding:16px}
  .wrap{max-width:860px;margin:0 auto}
  .card{background:#121826;border:1px solid #1f2937;border-radius:12px;padding:16px;margin-bottom:14px}
  input,select,textarea,button{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #374151;background:#0b0f17;color:#f9fafb;margin-top:6px}
  button{background:#2563eb;border:none;font-weight:600;cursor:pointer}
  .row{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}
  .badge{display:inline-block;padding:3px 8px;border-radius:999px;font-size:12px;background:#1e293b}
  a{color:#60a5fa;text-decoration:none}
  .flash{background:#1d4ed8;padding:10px;border-radius:8px;margin-bottom:12px}
</style></head><body><div class="wrap">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
    <strong>{{ app_name }}</strong>
    {% if session.get("ws_id") %}<a href="/logout">Salir</a>{% endif %}
  </div>
  {% for m in get_flashed_messages() %}<div class="flash">{{ m }}</div>{% endfor %}
  {{ body|safe }}
</div></body></html>"""

def render_page(body, **ctx):
    return render_template_string(LAYOUT, app_name=APP_NAME, body=render_template_string(body, **ctx))

@app.route("/health")
def health():
    return {"ok": True, "db": "postgres" if IS_PG else "sqlite"}

@app.route("/auth", methods=["GET", "POST"])
def auth():
    if request.method == "POST":
        mode = request.form.get("mode", "login")
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        conn = get_conn()
        cur = conn.cursor()
        if mode == "register":
            name = request.form.get("name", "Mi Negocio").strip()
            currency = request.form.get("currency", "USD").strip().upper()[:3]
            if fetch_one(cur, "SELECT id FROM workspaces WHERE email=?", (email,)):
                flash("Ese correo ya existe.")
            else:
                ph = generate_password_hash(pw)
                cur.execute(q("INSERT INTO workspaces (name,email,password_hash,default_currency) VALUES (?,?,?,?)"),
                            (name, email, ph, currency))
                conn.commit()
                ws = fetch_one(cur, "SELECT * FROM workspaces WHERE email=?", (email,))
                session["ws_id"] = ws["id"]
                conn.close()
                return redirect(url_for("dashboard"))
        else:
            ws = fetch_one(cur, "SELECT * FROM workspaces WHERE email=?", (email,))
            if ws and check_password_hash(ws["password_hash"], pw):
                session["ws_id"] = ws["id"]
                conn.close()
                return redirect(url_for("dashboard"))
            flash("Credenciales inválidas.")
        conn.close()
    body = """
    <div class="card">
      <h3>Iniciar sesión</h3>
      <form method="post">
        <input type="hidden" name="mode" value="login">
        <input name="email" type="email" placeholder="Correo" required>
        <input name="password" type="password" placeholder="Contraseña" required>
        <button type="submit">Entrar</button>
      </form>
    </div>
    <div class="card">
      <h3>Crear workspace</h3>
      <form method="post">
        <input type="hidden" name="mode" value="register">
        <input name="name" placeholder="Nombre del negocio" required>
        <input name="email" type="email" placeholder="Correo" required>
        <input name="password" type="password" placeholder="Contraseña" required>
        <select name="currency">
          <option value="USD">USD</option><option value="COP">COP</option>
          <option value="EUR">EUR</option><option value="MXN">MXN</option>
        </select>
        <button type="submit">Registrar</button>
      </form>
    </div>"""
    return render_page(body)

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
        currency = request.form.get("currency", ws["default_currency"]).strip().upper()[:3]
        tax_pct = float(request.form.get("tax_pct", "0") or 0)
        desc = request.form.get("description", "Servicio").strip()
        qty = max(1, int(request.form.get("qty", "1") or 1))
        unit_price = float(request.form.get("unit_price", "0") or 0)
        notes = request.form.get("notes", "").strip()

        subtotal = int(round(qty * unit_price * 100))
        tax = int(round(subtotal * (tax_pct / 100.0)))
        total = subtotal + tax
        slug = secrets.token_urlsafe(6)

        cur.execute(q("""
            INSERT INTO quotes (workspace_id,slug,client_name,client_phone,currency,status,subtotal_minor,tax_minor,total_minor,notes)
            VALUES (?,?,?,?,?,'sent',?,?,?,?,?)
        """), (ws["id"], slug, client_name, client_phone, currency, subtotal, tax, total, notes))
        conn.commit()
        q_row = fetch_one(cur, "SELECT id FROM quotes WHERE slug=?", (slug,))
        cur.execute(q("INSERT INTO quote_items (quote_id,description,qty,unit_price_minor) VALUES (?,?,?,?)"),
                    (q_row["id"], desc, qty, int(round(unit_price * 100))))
        cur.execute(q("INSERT INTO quote_events (quote_id,event_type,detail) VALUES (?,?,?)"),
                    (q_row["id"], "created", "Cotización generada"))
        conn.commit()
        flash(f"Cotización creada: /q/{slug}")

    quotes = fetch_all(cur, "SELECT * FROM quotes WHERE workspace_id=? ORDER BY id DESC LIMIT 50", (ws["id"],))
    conn.close()

    body = """
    <div class="card">
      <h3>Nueva cotización ({{ ws['name'] }})</h3>
      <form method="post">
        <div class="row">
          <input name="client_name" placeholder="Cliente" required>
          <input name="client_phone" placeholder="WhatsApp (ej: 573001234567)">
          <select name="currency">
            <option value="{{ ws['default_currency'] }}">{{ ws['default_currency'] }}</option>
            <option value="USD">USD</option><option value="COP">COP</option><option value="EUR">EUR</option>
          </select>
          <input name="tax_pct" type="number" step="0.01" placeholder="Impuesto % (ej: 19)">
        </div>
        <div class="row">
          <input name="description" placeholder="Concepto / servicio" required>
          <input name="qty" type="number" value="1" min="1">
          <input name="unit_price" type="number" step="0.01" placeholder="Precio unitario" required>
        </div>
        <textarea name="notes" rows="2" placeholder="Condiciones o vigencia"></textarea>
        <button type="submit">Crear cotización</button>
      </form>
    </div>
    <div class="card">
      <h3>Cotizaciones recientes</h3>
      {% for q in quotes %}
        <div style="border-top:1px solid #1f2937;padding:10px 0">
          <strong>{{ q['client_name'] }}</strong> <span class="badge">{{ q['status'] }}</span>
          <div>Total: {{ fmt(q['total_minor'], q['currency']) }}</div>
          <div style="margin-top:6px;display:flex;gap:12px;flex-wrap:wrap">
            <a href="/q/{{ q['slug'] }}" target="_blank">Enlace cliente</a>
            <a href="/q/{{ q['slug'] }}/pdf">PDF</a>
            <a target="_blank" href="https://wa.me/{{ q['client_phone'] }}?text={{ wa_msg(q) }}">WhatsApp</a>
          </div>
        </div>
      {% else %}<p>Sin cotizaciones aún.</p>{% endfor %}
    </div>"""
    def wa_msg(q_row):
        link = request.host_url.rstrip("/") + "/q/" + q_row["slug"]
        txt = f"Hola {q_row['client_name']}, aquí tienes tu cotización ({fmt_money(q_row['total_minor'], q_row['currency'])}): {link}"
        return urllib.parse.quote(txt)
    return render_page(body, ws=ws, quotes=quotes, fmt=fmt_money, wa_msg=wa_msg)

@app.route("/q/<slug>", methods=["GET", "POST"])
def public_quote(slug):
    conn = get_conn()
    cur = conn.cursor()
    quote = fetch_one(cur, "SELECT * FROM quotes WHERE slug=?", (slug,))
    if not quote:
        conn.close()
        return "Cotización no encontrada", 404
    ws = fetch_one(cur, "SELECT * FROM workspaces WHERE id=?", (quote["workspace_id"],))
    items = fetch_all(cur, "SELECT * FROM quote_items WHERE quote_id=?", (quote["id"],))

    if request.method == "POST":
        action = request.form.get("action")
        if action == "approve":
            cur.execute(q("UPDATE quotes SET status='approved' WHERE id=?"), (quote["id"],))
            cur.execute(q("INSERT INTO quote_events (quote_id,event_type,detail) VALUES (?,?,?)"),
                        (quote["id"], "approved", "Aprobada por cliente"))
            conn.commit()
            flash("Cotización aprobada.")
        elif action == "receipt" and "receipt" in request.files:
            raw = request.files["receipt"].read()
            digest = hashlib.sha256(raw).hexdigest()
            if fetch_one(cur, "SELECT id FROM receipt_hashes WHERE sha256=?", (digest,)):
                flash("Comprobante duplicado detectado (bloqueado).")
            else:
                cur.execute(q("INSERT INTO receipt_hashes (workspace_id,quote_id,sha256) VALUES (?,?,?)"),
                            (ws["id"], quote["id"], digest))
                cur.execute(q("UPDATE quotes SET status='paid' WHERE id=?"), (quote["id"],))
                cur.execute(q("INSERT INTO quote_events (quote_id,event_type,detail) VALUES (?,?,?)"),
                            (quote["id"], "paid", f"Comprobante {digest[:12]}"))
                conn.commit()
                flash("Comprobante registrado y cotización marcada como pagada.")
        quote = fetch_one(cur, "SELECT * FROM quotes WHERE slug=?", (slug,))

    conn.close()
    body = """
    <div class="card">
      <h3>{{ ws['name'] }} — Cotización {{ q['slug'] }}</h3>
      <p>Cliente: <strong>{{ q['client_name'] }}</strong> | Estado: <span class="badge">{{ q['status'] }}</span></p>
      <ul>{% for it in items %}<li>{{ it['qty'] }} x {{ it['description'] }} — {{ fmt(it['qty']*it['unit_price_minor'], q['currency']) }}</li>{% endfor %}</ul>
      <p><strong>Total: {{ fmt(q['total_minor'], q['currency']) }}</strong></p>
      <a href="/q/{{ q['slug'] }}/pdf">Descargar PDF</a>
      <form method="post" style="margin-top:12px">
        <button name="action" value="approve" type="submit">Aprobar cotización</button>
      </form>
      <form method="post" enctype="multipart/form-data" style="margin-top:12px">
        <label>Adjuntar comprobante de pago (anti-duplicado SHA-256)</label>
        <input type="file" name="receipt" accept="image/*,application/pdf" required>
        <button name="action" value="receipt" type="submit">Enviar comprobante</button>
      </form>
    </div>"""
    return render_page(body, ws=ws, q=quote, items=items, fmt=fmt_money)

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
    return send_file(io.BytesIO(pdf_bytes), mimetype="application/pdf",
                     as_attachment=True, download_name=f"cotizacion-{slug}.pdf")
