from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from datetime import datetime
import json
import os
app = Flask(__name__)
app.secret_key = "secret123"

DB_NAME = "database.db"

def notify_admin(message):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO notifications (message, date) VALUES (?, datetime('now'))",
        (message,)
    )
    conn.commit()
    conn.close()

# ------------------ MULTI-LANGUAGE SUPPORT ------------------
def load_translations(lang_code="en"):
    path = os.path.join("translations", f"{lang_code}.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def get_translations():
    lang = session.get("lang", "en")  # default language is English
    return load_translations(lang)

@app.context_processor
def inject_translations():
    return dict(translations=get_translations())    

# ------------------ DATABASE ------------------

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

# ------------------ CREATE TABLES ------------------

def create_tables():
    db = get_db()

    # USERS
    db.execute("""
    CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password TEXT,
    role TEXT
)
""")

    # SOURCES
    db.execute("""
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            url TEXT,
            category TEXT
        )
    """)

    # ARTICLES
    db.execute("""
    CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    category TEXT,
    source TEXT,
    date TEXT,
    status TEXT DEFAULT 'pending'
)
""")

    # COMMENTS
    db.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER,
            user TEXT,
            comment TEXT,
            created_at TEXT
        )
    """)

    # FEEDBACK
    db.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            message TEXT,
            created_at TEXT
        )
    """)

    # SETTINGS
    db.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY,
            site_name TEXT,
            theme TEXT,
            scraping_interval INTEGER
        )
    """)

    # NOTIFICATIONS
    db.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT,
            date TEXT
        )
    """)

    # DEFAULT DATA
    db.execute("INSERT OR IGNORE INTO users (username, password) VALUES ('admin', 'admin123')")
    db.execute("""
        INSERT OR IGNORE INTO settings (id, site_name, theme, scraping_interval)
        VALUES (1, 'Web Content Aggregator', 'light', 60)
    """)

    db.commit()
    db.close()

create_tables()

# ------------------ SETTINGS HELPER ------------------

def get_settings():
    db = get_db()
    s = db.execute("SELECT * FROM settings WHERE id=1").fetchone()
    db.close()
    return s

# ------------------ LOGIN ------------------
@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        role = request.form["role"]

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username=? AND password=? AND role=?",
            (username, password, role)
        ).fetchone()
        db.close()

        if user:
            session["user"] = user["username"]
            session["role"] = user["role"]

            # ✅ ROLE BASED REDIRECT
            if user["role"] == "admin":
                return redirect("/dashboard")
            elif user["role"] == "employee":
                return redirect("/dashboard")
            else:
                return redirect("/dashboard")
        else:
            error = "Invalid Username / Password / Role"

    return render_template("login.html", error=error)

@app.route("/admin/dashboard")
def admin_dashboard():
    if "user" not in session or session.get("role") != "admin":
        return redirect(url_for("login"))
    return render_template("dashboard.html", role="admin")

@app.route("/user/dashboard")
def user_dashboard():
    if "user" not in session or session.get("role") != "user":
        return redirect(url_for("login"))
    return render_template("dashboard.html", role="user")  

# ------------------ Register ------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    error = ""

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        role = request.form["role"]   # user or employee only

        if role not in ["user", "employee"]:
            error = "Invalid role"
        else:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                    (username, password, role)
                )
                db.commit()
                db.close()
                return redirect("/login")
            except:
                error = "Username already exists"
                db.close()

    return render_template("register.html", error=error)

# ------------------ LOGOUT ------------------

@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))

# ------------------ DASHBOARD ------------------
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # ================= LOAD SETTINGS =================
    cur.execute("SELECT * FROM settings LIMIT 1")
    settings = cur.fetchone()

    # 👇 IF NO SETTINGS FOUND, CREATE DEFAULT
    if settings is None:
        cur.execute("""
            INSERT INTO settings (theme)
            VALUES (?)
        """, ("light",))
        conn.commit()
        cur.execute("SELECT * FROM settings LIMIT 1")
        settings = cur.fetchone()

    # ================= COUNTS =================
    cur.execute("SELECT COUNT(*) FROM articles")
    total_articles = cur.fetchone()[0] or 0

    cur.execute("SELECT COUNT(*) FROM sources")
    total_sources = cur.fetchone()[0] or 0

    cur.execute("SELECT COUNT(*) FROM users")
    total_users = cur.fetchone()[0] or 1

    cur.execute("SELECT COUNT(*) FROM comments")
    total_comments = cur.fetchone()[0] or 0

    # ================= RECENT ARTICLES =================
    cur.execute("SELECT * FROM articles ORDER BY id DESC LIMIT 5")
    recent_articles = cur.fetchall() or []

    # ================= NOTIFICATIONS =================
    cur.execute("""
    SELECT message, date
    FROM notifications
    ORDER BY id DESC
    LIMIT 5
    """)
    notifications = cur.fetchall()

    # ================= CHART: ARTICLES PER DAY =================
    cur.execute("""
        SELECT date(date) as d, COUNT(*) 
        FROM articles 
        GROUP BY d 
        ORDER BY d DESC 
        LIMIT 7
    """)
    rows = cur.fetchall() or []

    labels = [r[0] for r in rows][::-1]
    values = [r[1] for r in rows][::-1]

    articles_per_day = {
        "labels": labels if labels else [],
        "values": values if values else []
    }

    # ================= CHART: SOURCE DISTRIBUTION =================
    cur.execute("SELECT source, COUNT(*) FROM articles GROUP BY source")
    rows = cur.fetchall() or []

    source_distribution = {
        "labels": [r[0] for r in rows] if rows else [],
        "values": [r[1] for r in rows] if rows else []
    }
    cur.execute("""
    SELECT * FROM articles
    WHERE status='pending'
    ORDER BY id DESC
    """)

    pending_articles = cur.fetchall()
    cur.execute("""
    SELECT * FROM sources
    WHERE status='pending'
    ORDER BY id DESC
    """)
    pending_sources = cur.fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        settings=settings,
        total_articles=total_articles,
        total_sources=total_sources,
        total_users=total_users,
        total_comments=total_comments,
        recent_articles=recent_articles,
        notifications=notifications,
        articles_per_day=articles_per_day,
        source_distribution=source_distribution,
        pending_articles=pending_articles,
        pending_sources=pending_sources
    )    
# ------------------ SOURCES ------------------
@app.route("/sources", methods=["GET", "POST"])
def sources():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # ---------------- ADD SOURCE ----------------
    if request.method == "POST":
        name = request.form["name"]
        url = request.form["url"]
        category = request.form["category"]

        # ✅ FIX: handle image_url properly
        image_url = request.form.get("image_url")

        # ✅ OPTIONAL: auto logo if empty (VERY COOL FEATURE 🔥)
        if not image_url:
            try:
                domain = url.split("//")[-1].split("/")[0]
                image_url = f"https://www.google.com/s2/favicons?sz=128&domain={domain}"
            except:
                image_url = None
        cur.execute(
            "INSERT INTO sources (name, url, category, image_url, status) VALUES (?, ?, ?, ?, ?)",
            (name, url, category, image_url, 'pending')
        )

        conn.commit()

        # notify admin if employee adds source
        if session.get("role") == "employee":
            notify_admin(f"Employee {session['user']} added a source: {name}")

        conn.close()
        return redirect("/sources")

    # ---------------- SEARCH ----------------
    search = request.args.get("search", "")

    if search:
        cur.execute("""
            SELECT * FROM sources 
            WHERE name LIKE ? OR category LIKE ? OR url LIKE ?
        """, (f"%{search}%", f"%{search}%", f"%{search}%"))
    else:
        cur.execute("SELECT * FROM sources WHERE status='approved' ORDER BY id DESC")

    sources = cur.fetchall()

    # ---------------- GET SETTINGS ----------------
    cur.execute("SELECT * FROM settings WHERE id=1")
    settings = cur.fetchone()

    conn.close()

    return render_template(
        "sources.html",
        sources=sources,
        settings=settings
    )


# ---------------- DELETE SOURCE ----------------
@app.route("/delete_source/<int:id>")
def delete_source(id):

    if "user" not in session or session.get("role") != "admin":
        return redirect(url_for("sources"))

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("DELETE FROM sources WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for("sources"))

# ------------------ ARTICLES ------------------

@app.route("/articles", methods=["GET", "POST"])
def articles():
    if "user" not in session:
        return redirect(url_for("login"))

    db = get_db()

    if request.method == "POST":
        title = request.form["title"]
        category = request.form["category"]
        source = request.form["source"]

        db.execute("""
        INSERT INTO articles (title, category, source, date, status)
        VALUES (?, ?, ?, ?, 'pending')
        """, (title, category, source,
              datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        db.commit()

        if session.get("role") == "employee":
            notify_admin(f"Employee {session['user']} added an article: {title}")

    q = request.args.get("q", "")
    if q:
        articles = db.execute("""
        SELECT * FROM articles
        WHERE (title LIKE ? OR category LIKE ? OR source LIKE ?)
        AND status='approved'
        ORDER BY id DESC
    """, (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
    else:
        articles = db.execute("""
        SELECT * FROM articles
        WHERE status='approved'
        ORDER BY id DESC
    """).fetchall()

    db.close()

    return render_template("articles.html",
                           articles=articles,
                           q=q,
                           settings=get_settings())

@app.route("/delete_article/<int:id>")
def delete_article(id):

    if "user" not in session or session.get("role") != "admin":
        return redirect(url_for("articles"))

    db = get_db()
    db.execute("DELETE FROM articles WHERE id=?", (id,))
    db.commit()
    db.close()
    return redirect(url_for("articles"))

# ------------------ COMMENTS ------------------
@app.route("/comments", methods=["GET", "POST"])
def comments():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # ---------------- ADD COMMENT ----------------
    if request.method == "POST":
        article_id = request.form.get("article_id")
        user = request.form.get("user")
        comment = request.form.get("comment")

        if article_id and user and comment:
            cur.execute("""
                INSERT INTO comments (article_id, user, comment, date)
                VALUES (?, ?, ?, datetime('now'))
            """, (article_id, user, comment))
            conn.commit()

        return redirect(url_for("comments"))

    # ---------------- FETCH ARTICLES (FOR DROPDOWN) ----------------
    cur.execute("SELECT id, title FROM articles ORDER BY id DESC")
    articles = cur.fetchall()

    # ---------------- SEARCH ----------------
    q = request.args.get("q", "").strip()

    if q:
        cur.execute("""
            SELECT comments.id, comments.user, comments.comment, comments.date,
                   articles.title AS article_title
            FROM comments
            LEFT JOIN articles ON comments.article_id = articles.id
            WHERE comments.user LIKE ?
               OR comments.comment LIKE ?
               OR articles.title LIKE ?
            ORDER BY comments.id DESC
        """, (f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        cur.execute("""
            SELECT comments.id, comments.user, comments.comment, comments.date,
                   articles.title AS article_title
            FROM comments
            LEFT JOIN articles ON comments.article_id = articles.id
            ORDER BY comments.id DESC
        """)

    comments = cur.fetchall()

    # ---------------- SETTINGS (THEME) ----------------
    cur.execute("SELECT * FROM settings WHERE id=1")
    settings = cur.fetchone()

    conn.close()

    return render_template(
        "comments.html",
        comments=comments,
        articles=articles,
        q=q,
        settings=settings
    )

@app.route("/delete_comment/<int:id>")
def delete_comment(id):
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute("DELETE FROM comments WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect("/comments")


# ------------------ FEEDBACK ------------------

from datetime import datetime


@app.route("/feedback", methods=["GET", "POST"])
def feedback():

    # 🔐 Login Check
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # ================= ADD FEEDBACK =================
    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        message = request.form["message"]

        date = datetime.now().strftime("%Y-%m-%d")

        cur.execute("""
            INSERT INTO feedback (name, email, message, date)
            VALUES (?, ?, ?, ?)
        """, (name, email, message, date))

        conn.commit()

        return redirect(url_for("feedback"))

    # ================= SEARCH =================
    search = request.args.get("search", "")

    if search:
        cur.execute("""
            SELECT * FROM feedback
            WHERE name LIKE ? OR email LIKE ? OR message LIKE ?
            ORDER BY id DESC
        """, (f"%{search}%", f"%{search}%", f"%{search}%"))
    else:
        cur.execute("SELECT * FROM feedback ORDER BY id DESC")

    feedbacks = cur.fetchall()

    # ================= SETTINGS =================
    cur.execute("SELECT * FROM settings WHERE id=1")
    settings = cur.fetchone()

    conn.close()

    return render_template(
        "feedback.html",
        feedbacks=feedbacks,
        settings=settings,
        search=search
    )
@app.route("/delete_feedback/<int:id>")
def delete_feedback(id):
    db = get_db()
    db.execute("DELETE FROM feedback WHERE id=?", (id,))
    db.commit()
    db.close()
    return redirect(url_for("feedback"))

# ------------------ SETTINGS ------------------

@app.route("/settings", methods=["GET", "POST"])
def settings_page():
    if "user" not in session:
        return redirect(url_for("login"))

    db = get_db()

    if request.method == "POST":
        site_name = request.form["site_name"]
        theme = request.form["theme"]
        scraping_interval = request.form["scraping_interval"]

        db.execute("""
            UPDATE settings
            SET site_name=?, theme=?, scraping_interval=?
            WHERE id=1
        """, (site_name, theme, scraping_interval))
        db.commit()

    settings = get_settings()
    db.close()

    return render_template("settings.html", settings=settings)



@app.route("/set_language/<lang_code>")
def set_language(lang_code):
    session["lang"] = lang_code
    return redirect(request.referrer or "/dashboard")  



@app.route("/approve_articles")
def approve_articles():

    if session.get("role") != "admin":
        return redirect("/dashboard")

    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT * FROM articles
        WHERE status='pending'
        ORDER BY id DESC
    """)

    articles = cur.fetchall()

    conn.close()

    return render_template("approve_articles.html", articles=articles)     



@app.route("/approve/<int:id>")
def approve_article(id):

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("UPDATE articles SET status='approved' WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect("/dashboard")


@app.route("/reject/<int:id>")
def reject_article(id):

    if session.get("role") != "admin":
        return redirect("/dashboard")

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("DELETE FROM articles WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect("/dashboard")


@app.route("/approve_source/<int:id>")
def approve_source(id):

    if session.get("role") != "admin":
        return redirect("/dashboard")

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    cur.execute("UPDATE sources SET status='approved' WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect("/dashboard")


@app.route("/reject_source/<int:id>")
def reject_source(id):

    if session.get("role") != "admin":
        return redirect("/dashboard")

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    cur.execute("UPDATE sources SET status='rejected' WHERE id=?", (id,))
    conn.commit()
    conn.close()

    return redirect("/dashboard")


# ------------------ RUN ------------------

if __name__ == "__main__":
    app.run(debug=True)