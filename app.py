import os, time, sqlite3, secrets
from functools import wraps
from flask import Flask, request, redirect, url_for, session, render_template_string, flash, jsonify

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
TIME_LIMIT_MINUTES = int(os.environ.get("TIME_LIMIT_MINUTES", "20"))

# ------------------------------------------------------------
# Database: PostgreSQL online, SQLite fallback for local testing
# ------------------------------------------------------------
def get_db():
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        return conn, True
    conn = sqlite3.connect("takmicenje.db")
    conn.row_factory = sqlite3.Row
    return conn, False

def execute(sql, params=(), fetch=False, many=False):
    conn, pg = get_db()
    try:
        if pg:
            sql = sql.replace("?", "%s")
        cur = conn.cursor()
        if many:
            cur.executemany(sql, params)
        else:
            cur.execute(sql, params)
        result = cur.fetchall() if fetch else None
        conn.commit()
        return result
    finally:
        conn.close()

def init_db():
    if DATABASE_URL:
        sql = """
        CREATE TABLE IF NOT EXISTS questions (
            id SERIAL PRIMARY KEY,
            question TEXT NOT NULL,
            a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
            correct INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS contestants (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            score INTEGER NOT NULL DEFAULT 0,
            started DOUBLE PRECISION,
            finished DOUBLE PRECISION,
            submitted INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS answers (
            id SERIAL PRIMARY KEY,
            contestant_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            answer INTEGER,
            correct INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    else:
        sql = """
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            a TEXT NOT NULL, b TEXT NOT NULL, c TEXT NOT NULL, d TEXT NOT NULL,
            correct INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS contestants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            score INTEGER NOT NULL DEFAULT 0,
            started REAL,
            finished REAL,
            submitted INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contestant_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            answer INTEGER,
            correct INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    conn, pg = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        if pg:
            cur.execute("SELECT 1 FROM settings WHERE key=%s", ("competition",))
        else:
            cur.execute("SELECT 1 FROM settings WHERE key=?", ("competition",))
        if cur.fetchone() is None:
            if pg:
                cur.execute("INSERT INTO settings(key,value) VALUES(%s,%s)", ("competition","closed"))
            else:
                cur.execute("INSERT INTO settings(key,value) VALUES(?,?)", ("competition","closed"))
        conn.commit()
    finally:
        conn.close()

init_db()

def setting(key):
    rows = execute("SELECT value FROM settings WHERE key=?", (key,), True)
    return rows[0]["value"] if rows else None

def set_setting(key, value):
    conn, pg = get_db()
    try:
        cur = conn.cursor()
        if pg:
            cur.execute("UPDATE settings SET value=%s WHERE key=%s", (value,key))
        else:
            cur.execute("UPDATE settings SET value=? WHERE key=?", (value,key))
        conn.commit()
    finally:
        conn.close()

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper

def now():
    return time.time()

# ------------------------------------------------------------
# UI
# ------------------------------------------------------------
CSS = r"""
:root{--bg:#f3f6fa;--card:#fff;--text:#17202a;--muted:#667085;--primary:#1769e0;--danger:#d92d20;--green:#16834b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:Inter,Arial,sans-serif}
.wrap{max-width:1050px;margin:30px auto;padding:0 18px}.card{background:var(--card);padding:26px;border-radius:16px;box-shadow:0 6px 25px #0000000c;margin-bottom:18px}
h1,h2,h3{margin-top:0}.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}
input,select,button,.btn{font:inherit;border-radius:9px;padding:12px;border:1px solid #d0d5dd}
input,select{width:100%;margin:6px 0 15px}button,.btn{background:var(--primary);color:#fff;border:0;cursor:pointer;text-decoration:none;display:inline-block}
button:hover,.btn:hover{filter:brightness(.96)}.danger{background:var(--danger)}.green{background:var(--green)}.gray{background:#667085}
nav{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}.muted{color:var(--muted);font-size:14px}
.flash{background:#fff4cc;padding:13px;border-radius:9px;margin-bottom:15px}
table{width:100%;border-collapse:collapse}th,td{padding:11px;border-bottom:1px solid #eaecf0;text-align:left}
.q{margin-bottom:18px}.answer{display:block;padding:14px;border:1px solid #d0d5dd;border-radius:10px;margin:9px 0;cursor:pointer}
.answer input{width:auto;margin:0 8px 0 0}.timer{position:sticky;top:10px;z-index:2;background:#17202a;color:#fff;padding:13px;border-radius:10px;text-align:center;font-weight:700}
.badge{display:inline-block;padding:7px 11px;border-radius:20px;background:#eef4ff}
@media(max-width:700px){.grid{grid-template-columns:1fr}.wrap{margin:12px auto}.card{padding:18px}}
"""

BASE = r"""<!doctype html><html lang="sr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title>""" + CSS + r"""</head><body>
<div class="wrap">
{% with ms=get_flashed_messages() %}{% for m in ms %}<div class="flash">{{m}}</div>{% endfor %}{% endwith %}
{{body|safe}}
</div></body></html>"""

def page(title, body):
    return render_template_string(BASE, title=title, body=body)

@app.template_filter("dt")
def dt(ts):
    return "-" if not ts else time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(ts))

# ------------------------------------------------------------
# Public
# ------------------------------------------------------------
@app.get("/")
def home():
    if setting("competition") != "open":
        return page("Takmičenje", """
        <div class="card"><h1>Takmičenje trenutno nije aktivno</h1>
        <p>Administrator još nije pokrenuo takmičenje.</p></div>""")
    return page("Prijava", """
    <div class="card">
      <h1>Prijava za takmičenje</h1>
      <p>Takmičenje ima <b>20 pitanja</b>. Tačan odgovor nosi <b>+2</b>, netačan <b>-1</b>, a neodgovoreno <b>0</b>.</p>
      <form method="post" action="/start">
        <label>Ime i prezime</label><input name="name" maxlength="100" required>
        <label>E-mail</label><input name="email" type="email" maxlength="150" required>
        <button class="green">Započni takmičenje</button>
      </form>
    </div>""")

@app.post("/start")
def start():
    if setting("competition") != "open":
        return redirect("/")
    name = request.form.get("name","").strip()
    email = request.form.get("email","").strip().lower()
    if not name or not email:
        flash("Unesite ime i e-mail.")
        return redirect("/")
    existing = execute("SELECT * FROM contestants WHERE email=?", (email,), True)
    if existing:
        flash("Ovaj e-mail je već iskorišćen za ovo takmičenje.")
        return redirect("/")
    qs = execute("SELECT * FROM questions ORDER BY id", fetch=True)
    if len(qs) != 20:
        flash("Administrator mora pripremiti tačno 20 pitanja pre početka.")
        return redirect("/")
    started = now()
    conn, pg = get_db()
    try:
        cur=conn.cursor()
        if pg:
            cur.execute("INSERT INTO contestants(name,email,started) VALUES(%s,%s,%s) RETURNING id",(name,email,started))
            cid=cur.fetchone()["id"]
        else:
            cur.execute("INSERT INTO contestants(name,email,started) VALUES(?,?,?)",(name,email,started))
            cid=cur.lastrowid
        conn.commit()
    finally: conn.close()
    session["cid"]=cid
    session["token"]=secrets.token_hex(16)
    return redirect("/quiz")

@app.route("/quiz", methods=["GET","POST"])
def quiz():
    cid=session.get("cid")
    if not cid: return redirect("/")
    crows=execute("SELECT * FROM contestants WHERE id=?", (cid,), True)
    if not crows: return redirect("/")
    c=crows[0]
    if c["submitted"]: return redirect("/result")
    qs=execute("SELECT * FROM questions ORDER BY id", fetch=True)
    remaining=max(0, TIME_LIMIT_MINUTES*60-(now()-c["started"]))

    if request.method=="POST":
        if now()-c["started"] > TIME_LIMIT_MINUTES*60:
            flash("Vreme je isteklo. Odgovori su predati automatski.")
        score=0
        conn, pg=get_db()
        try:
            cur=conn.cursor()
            for q in qs:
                raw=request.form.get("q_"+str(q["id"]))
                ans=int(raw) if raw in ("1","2","3","4") else None
                ok=1 if ans is not None and ans==q["correct"] else 0
                if ans is not None: score += 2 if ok else -1
                if pg:
                    cur.execute("INSERT INTO answers(contestant_id,question_id,answer,correct) VALUES(%s,%s,%s,%s)",(cid,q["id"],ans,ok))
                else:
                    cur.execute("INSERT INTO answers(contestant_id,question_id,answer,correct) VALUES(?,?,?,?)",(cid,q["id"],ans,ok))
            finished=now()
            if pg:
                cur.execute("UPDATE contestants SET score=%s,finished=%s,submitted=1 WHERE id=%s",(score,finished,cid))
            else:
                cur.execute("UPDATE contestants SET score=?,finished=?,submitted=1 WHERE id=?",(score,finished,cid))
            conn.commit()
        finally: conn.close()
        return redirect("/result")

    body=render_template_string(r"""
    <div class="card"><h1>Takmičenje</h1>
      <div class="timer">Preostalo vreme: <span id="timer"></span></div>
      <p class="muted">Tačan: +2 | Netačan: -1 | Neodgovoreno: 0</p>
    </div>
    <form id="quiz" method="post">
    {% for q in qs %}
      <div class="card q"><h3>{{loop.index}}. {{q.question}}</h3>
      {% for n,t in [(1,q.a),(2,q.b),(3,q.c),(4,q.d)] %}
        <label class="answer"><input type="radio" name="q_{{q.id}}" value="{{n}}"> {{t}}</label>
      {% endfor %}</div>
    {% endfor %}
    <button class="green" type="submit" onclick="return confirm('Predati odgovore?')">Predaj odgovore</button>
    </form>
    <script>
    let left={{remaining|int}};
    function tick(){
      let m=Math.floor(left/60),s=left%60;
      document.getElementById('timer').textContent=String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');
      if(left<=0){document.getElementById('quiz').submit();return}
      left--; setTimeout(tick,1000);
    } tick();
    </script>
    """, qs=qs, remaining=remaining)
    return page("Takmičenje",body)

@app.get("/result")
def result():
    cid=session.get("cid")
    if not cid:return redirect("/")
    rows=execute("SELECT * FROM contestants WHERE id=?", (cid,), True)
    if not rows:return redirect("/")
    c=rows[0]
    if not c["submitted"]:return redirect("/quiz")
    elapsed=max(0,c["finished"]-c["started"])
    return page("Rezultat",f"""
    <div class="card"><h1>Takmičenje završeno</h1><h2>{c['name']}</h2>
    <p class="badge">Bodovi: <b>{c['score']}</b></p>
    <p>Vreme rešavanja: <b>{int(elapsed//60):02d}:{int(elapsed%60):02d}</b></p>
    <a class="btn" href="/rang-lista">Rang lista</a></div>""")

@app.get("/rang-lista")
def ranking():
    rows=execute("SELECT * FROM contestants WHERE submitted=1 ORDER BY score DESC, finished ASC", fetch=True)
    body=render_template_string(r"""
    <div class="card"><h1>Rang lista</h1>
    <table><tr><th>Mesto</th><th>Takmičar</th><th>Bodovi</th><th>Predaja</th><th>Vreme rešavanja</th></tr>
    {% for c in rows %}
      <tr><td><b>{{loop.index}}</b></td><td>{{c.name}}</td><td>{{c.score}}</td>
      <td>{{c.finished|dt}}</td><td>{{((c.finished-c.started)//60)|int}}:{{'%02d'|format(((c.finished-c.started)%60)|int)}}</td></tr>
    {% endfor %}</table></div>
    """,rows=rows)
    return page("Rang lista",body)

# ------------------------------------------------------------
# Admin
# ------------------------------------------------------------
@app.route("/admin", methods=["GET","POST"])
def admin_login():
    if session.get("admin"):return redirect("/admin/dashboard")
    if request.method=="POST":
        if secrets.compare_digest(request.form.get("password",""),ADMIN_PASSWORD):
            session["admin"]=True; return redirect("/admin/dashboard")
        flash("Pogrešna lozinka.")
    return page("Administrator","""
    <div class="card"><h1>Administrator</h1>
    <form method="post"><label>Lozinka</label><input type="password" name="password" required>
    <button>Prijava</button></form></div>""")

@app.get("/admin/logout")
def admin_logout():
    session.clear();return redirect("/admin")

@app.get("/admin/dashboard")
@admin_required
def dashboard():
    qs=execute("SELECT * FROM questions ORDER BY id",fetch=True)
    cs=execute("SELECT * FROM contestants ORDER BY score DESC, finished ASC",fetch=True)
    status=setting("competition")
    body=render_template_string(r"""
    <nav>
      <a class="btn" href="/admin/question/new">+ Novo pitanje</a>
      <a class="btn green" href="/admin/toggle">{{'Zaustavi' if status=='open' else 'Pokreni'}} takmičenje</a>
      <a class="btn gray" href="/rang-lista">Rang lista</a>
      <a class="btn danger" href="/admin/reset" onclick="return confirm('Obrisati sve rezultate?')">Reset</a>
      <a class="btn gray" href="/admin/logout">Odjava</a>
    </nav>
    <div class="card"><h1>Kontrolna tabla</h1>
      <p>Status: <b>{{status}}</b> | Pitanja: <b>{{qs|length}} / 20</b> | Takmičari: <b>{{cs|length}}</b></p>
      {% if qs|length != 20 %}<p class="flash">Za pokretanje mora biti tačno 20 pitanja.</p>{% endif %}
    </div>
    <div class="card"><h2>Pitanja</h2><table>
      <tr><th>#</th><th>Pitanje</th><th>Tačan</th><th>Akcije</th></tr>
      {% for q in qs %}<tr><td>{{loop.index}}</td><td>{{q.question}}</td>
      <td>{{[q.a,q.b,q.c,q.d][q.correct-1]}}</td>
      <td><a class="btn" href="/admin/question/{{q.id}}/edit">Izmeni</a>
      <a class="btn danger" href="/admin/question/{{q.id}}/delete" onclick="return confirm('Obrisati?')">Obriši</a></td></tr>{% endfor %}
    </table></div>
    <div class="card"><h2>Rezultati</h2><table>
      <tr><th>#</th><th>Takmičar</th><th>E-mail</th><th>Bodovi</th><th>Status</th></tr>
      {% for c in cs %}<tr><td>{{loop.index}}</td><td>{{c.name}}</td><td>{{c.email}}</td><td>{{c.score}}</td><td>{{'Predao' if c.submitted else 'U toku'}}</td></tr>{% endfor %}
    </table></div>
    """,qs=qs,cs=cs,status=status)
    return page("Admin",body)

@app.get("/admin/toggle")
@admin_required
def toggle():
    qs=execute("SELECT id FROM questions",fetch=True)
    if setting("competition")!="open" and len(qs)!=20:
        flash("Prvo napravi tačno 20 pitanja.")
        return redirect("/admin/dashboard")
    set_setting("competition","closed" if setting("competition")=="open" else "open")
    return redirect("/admin/dashboard")

@app.get("/admin/reset")
@admin_required
def reset():
    conn,pg=get_db()
    try:
        cur=conn.cursor()
        cur.execute("DELETE FROM answers")
        cur.execute("DELETE FROM contestants")
        conn.commit()
    finally:conn.close()
    flash("Rezultati su resetovani.")
    return redirect("/admin/dashboard")

@app.route("/admin/question/new",methods=["GET","POST"])
@admin_required
def new_question():
    return question_form()

@app.route("/admin/question/<int:qid>/edit",methods=["GET","POST"])
@admin_required
def edit_question(qid):
    rows=execute("SELECT * FROM questions WHERE id=?",(qid,),True)
    if not rows:return redirect("/admin/dashboard")
    return question_form(rows[0])

def question_form(q=None):
    if request.method=="POST":
        vals=(request.form["question"].strip(),request.form["a"].strip(),request.form["b"].strip(),
              request.form["c"].strip(),request.form["d"].strip(),int(request.form["correct"]))
        conn,pg=get_db()
        try:
            cur=conn.cursor()
            if q:
                if pg:cur.execute("UPDATE questions SET question=%s,a=%s,b=%s,c=%s,d=%s,correct=%s WHERE id=%s",vals+(q["id"],))
                else:cur.execute("UPDATE questions SET question=?,a=?,b=?,c=?,d=?,correct=? WHERE id=?",vals+(q["id"],))
            else:
                if pg:cur.execute("INSERT INTO questions(question,a,b,c,d,correct) VALUES(%s,%s,%s,%s,%s,%s)",vals)
                else:cur.execute("INSERT INTO questions(question,a,b,c,d,correct) VALUES(?,?,?,?,?,?)",vals)
            conn.commit()
        finally:conn.close()
        return redirect("/admin/dashboard")
    v=q or {"question":"","a":"","b":"","c":"","d":"","correct":1}
    body=render_template_string(r"""
    <div class="card"><h1>{{'Izmeni pitanje' if q else 'Novo pitanje'}}</h1>
    <form method="post">
      <label>Pitanje</label><input name="question" value="{{q.question}}" required>
      <div class="grid"><div><label>A</label><input name="a" value="{{q.a}}" required></div>
      <div><label>B</label><input name="b" value="{{q.b}}" required></div>
      <div><label>C</label><input name="c" value="{{q.c}}" required></div>
      <div><label>D</label><input name="d" value="{{q.d}}" required></div></div>
      <label>Tačan odgovor</label><select name="correct">
      {% for i in range(1,5) %}<option value="{{i}}" {% if q.correct==i %}selected{% endif %}>{{i}}</option>{% endfor %}
      </select><br><button class="green">Sačuvaj</button>
      <a class="btn gray" href="/admin/dashboard">Odustani</a>
    </form></div>
    """,q=v)
    return page("Pitanje",body)

@app.get("/admin/question/<int:qid>/delete")
@admin_required
def delete_question(qid):
    execute("DELETE FROM questions WHERE id=?",(qid,))
    return redirect("/admin/dashboard")

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT","5000")))
