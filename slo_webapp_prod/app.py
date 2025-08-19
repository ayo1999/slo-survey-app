from flask import Flask, render_template, request, redirect, url_for, send_file, flash, session, abort
import sqlite3, os, io
from datetime import datetime
import pandas as pd
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "Sertifikasi Layak Operasi - Survei"
DB_PATH = "database.db"
UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}

ADMIN_PASSWORD = os.getenv("SLO_ADMIN_PASSWORD", "admin")
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret")

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB
app.secret_key = SECRET_KEY

# ---------------- DB ----------------
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS survei (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nomor_form TEXT,
            nama_unit TEXT NOT NULL,
            lokasi TEXT,
            tanggal TEXT NOT NULL,
            inspeksi_oleh TEXT,
            kategori TEXT,
            hasil TEXT NOT NULL,
            skor_kepatuhan INTEGER,
            catatan TEXT,
            lampiran TEXT,
            dibuat_pada TEXT DEFAULT (datetime('now','localtime'))
        );
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_tanggal ON survei(tanggal);")
    c.execute("CREATE INDEX IF NOT EXISTS idx_hasil ON survei(hasil);")
    conn.commit()
    conn.close()

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None

# --------------- AUTH ---------------
def login_required(f):
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper

@app.get("/login")
def login():
    return render_template("login.html", app_name=APP_NAME)

@app.post("/login")
def do_login():
    pw = request.form.get("password","")
    if pw == ADMIN_PASSWORD:
        session["logged_in"] = True
        flash("Login sukses.", "success")
        next_url = request.args.get("next") or url_for("list_records")
        return redirect(next_url)
    flash("Password salah.", "error")
    return redirect(url_for("login"))

@app.get("/logout")
def logout():
    session.clear()
    flash("Anda telah logout.", "success")
    return redirect(url_for("login"))

# --------------- ROUTES ---------------
@app.get("/")
def home():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    return redirect(url_for("list_records"))

@app.get("/form")
@login_required
def show_form():
    categories = ["Elektrikal", "Mekanikal", "Sipil", "Lainnya"]
    outcomes = ["Layak", "Tidak Layak", "Perlu Perbaikan"]
    today = datetime.now().strftime("%Y-%m-%d")
    return render_template("form.html", app_name=APP_NAME, categories=categories, outcomes=outcomes, today=today)

@app.post("/submit")
@login_required
def submit():
    nomor_form = request.form.get("nomor_form", "").strip() or None
    nama_unit = request.form.get("nama_unit", "").strip()
    lokasi = request.form.get("lokasi", "").strip() or None
    tanggal = request.form.get("tanggal", "").strip()
    inspeksi_oleh = request.form.get("inspeksi_oleh", "").strip() or None
    kategori = request.form.get("kategori", "").strip() or None
    hasil = request.form.get("hasil", "").strip()
    skor = request.form.get("skor_kepatuhan", "").strip()
    catatan = request.form.get("catatan", "").strip() or None

    errors = []
    if not nama_unit:
        errors.append("Nama unit wajib diisi.")
    if not tanggal or not parse_date(tanggal):
        errors.append("Tanggal tidak valid (format YYYY-MM-DD).")
    if hasil not in ["Layak", "Tidak Layak", "Perlu Perbaikan"]:
        errors.append("Nilai 'hasil' tidak valid.")
    if skor:
        try:
            skor_int = int(skor)
            if not (0 <= skor_int <= 100):
                errors.append("Skor kepatuhan harus 0-100.")
        except ValueError:
            errors.append("Skor kepatuhan harus angka.")
    else:
        skor_int = None

    filepath = None
    file = request.files.get("lampiran")
    if file and file.filename:
        if allowed_file(file.filename):
            fname = secure_filename(file.filename)
            save_as = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{fname}"
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], save_as))
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], save_as)
        else:
            errors.append("Lampiran harus png/jpg/jpeg/webp/pdf.")

    if errors:
        for e in errors:
            flash(e, "error")
        return redirect(url_for("show_form"))

    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO survei (nomor_form, nama_unit, lokasi, tanggal, inspeksi_oleh, kategori, hasil, skor_kepatuhan, catatan, lampiran)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (nomor_form, nama_unit, lokasi, tanggal, inspeksi_oleh, kategori, hasil, skor_int, catatan, filepath))
    conn.commit()
    conn.close()
    flash("Data survei berhasil disimpan.", "success")
    return redirect(url_for("list_records"))

@app.get("/records")
@login_required
def list_records():
    q = request.args.get("q", "").strip()
    hasil = request.args.get("hasil", "").strip()
    kategori = request.args.get("kategori", "").strip()
    dari = request.args.get("dari", "").strip()
    sampai = request.args.get("sampai", "").strip()

    sql = "SELECT * FROM survei WHERE 1=1"
    params = []

    if q:
        sql += " AND (nama_unit LIKE ? OR lokasi LIKE ? OR nomor_form LIKE ? OR catatan LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like, like, like])

    if hasil in ["Layak", "Tidak Layak", "Perlu Perbaikan"]:
        sql += " AND hasil = ?"
        params.append(hasil)

    if kategori:
        sql += " AND kategori = ?"
        params.append(kategori)

    if dari and parse_date(dari):
        sql += " AND date(tanggal) >= date(?)"
        params.append(dari)
    if sampai and parse_date(sampai):
        sql += " AND date(tanggal) <= date(?)"
        params.append(sampai)

    sql += " ORDER BY date(tanggal) DESC, id DESC"

    conn = get_conn()
    rows = conn.execute(sql, params).fetchall()
    conn.close()

    categories = ["Elektrikal", "Mekanikal", "Sipil", "Lainnya"]
    outcomes = ["Layak", "Tidak Layak", "Perlu Perbaikan"]
    return render_template("list.html", app_name=APP_NAME, rows=rows, q=q, hasil=hasil, kategori=kategori,
                           dari=dari, sampai=sampai, categories=categories, outcomes=outcomes)

@app.get("/record/<int:rid>")
@login_required
def detail(rid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM survei WHERE id = ?", (rid,)).fetchone()
    conn.close()
    if not row:
        flash("Data tidak ditemukan.", "error")
        return redirect(url_for("list_records"))
    return render_template("detail.html", app_name=APP_NAME, row=row)

@app.get("/record/<int:rid>/edit")
@login_required
def edit_form(rid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM survei WHERE id = ?", (rid,)).fetchone()
    conn.close()
    if not row:
        flash("Data tidak ditemukan.", "error")
        return redirect(url_for("list_records"))
    categories = ["Elektrikal", "Mekanikal", "Sipil", "Lainnya"]
    outcomes = ["Layak", "Tidak Layak", "Perlu Perbaikan"]
    return render_template("edit.html", app_name=APP_NAME, row=row, categories=categories, outcomes=outcomes)

@app.post("/record/<int:rid>/edit")
@login_required
def update_record(rid):
    nama_unit = request.form.get("nama_unit", "").strip()
    lokasi = request.form.get("lokasi", "").strip() or None
    tanggal = request.form.get("tanggal", "").strip()
    inspeksi_oleh = request.form.get("inspeksi_oleh", "").strip() or None
    kategori = request.form.get("kategori", "").strip() or None
    hasil = request.form.get("hasil", "").strip()
    skor = request.form.get("skor_kepatuhan", "").strip()
    catatan = request.form.get("catatan", "").strip() or None

    errors = []
    if not nama_unit:
        errors.append("Nama unit wajib diisi.")
    if not tanggal or not parse_date(tanggal):
        errors.append("Tanggal tidak valid.")
    if hasil not in ["Layak", "Tidak Layak", "Perlu Perbaikan"]:
        errors.append("Nilai 'hasil' tidak valid.")
    if skor:
        try:
            skor_int = int(skor)
            if not (0 <= skor_int <= 100):
                errors.append("Skor kepatuhan harus 0-100.")
        except ValueError:
            errors.append("Skor kepatuhan harus angka.")
    else:
        skor_int = None

    if errors:
        for e in errors:
            flash(e, "error")
        return redirect(url_for("edit_form", rid=rid))

    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        UPDATE survei
           SET nama_unit=?, lokasi=?, tanggal=?, inspeksi_oleh=?, kategori=?, hasil=?, skor_kepatuhan=?, catatan=?
         WHERE id=?
    """, (nama_unit, lokasi, tanggal, inspeksi_oleh, kategori, hasil, skor_int, catatan, rid))
    conn.commit()
    conn.close()
    flash("Data berhasil diperbarui.", "success")
    return redirect(url_for("detail", rid=rid))

@app.post("/record/<int:rid>/delete")
@login_required
def delete_record(rid):
    conn = get_conn()
    row = conn.execute("SELECT lampiran FROM survei WHERE id = ?", (rid,)).fetchone()
    if not row:
        conn.close()
        flash("Data tidak ditemukan.", "error")
        return redirect(url_for("list_records"))
    # remove file if exists
    if row["lampiran"] and os.path.exists(row["lampiran"]):
        try:
            os.remove(row["lampiran"])
        except Exception:
            pass
    conn.execute("DELETE FROM survei WHERE id = ?", (rid,))
    conn.commit()
    conn.close()
    flash("Data telah dihapus.", "success")
    return redirect(url_for("list_records"))

@app.get("/export")
@login_required
def export():
    q = request.args.get("q", "").strip()
    hasil = request.args.get("hasil", "").strip()
    kategori = request.args.get("kategori", "").strip()
    dari = request.args.get("dari", "").strip()
    sampai = request.args.get("sampai", "").strip()

    sql = "SELECT * FROM survei WHERE 1=1"
    params = []

    if q:
        sql += " AND (nama_unit LIKE ? OR lokasi LIKE ? OR nomor_form LIKE ? OR catatan LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like, like, like])

    if hasil in ["Layak", "Tidak Layak", "Perlu Perbaikan"]:
        sql += " AND hasil = ?"
        params.append(hasil)

    if kategori:
        sql += " AND kategori = ?"
        params.append(kategori)

    if dari and parse_date(dari):
        sql += " AND date(tanggal) >= date(?)"
        params.append(dari)
    if sampai and parse_date(sampai):
        sql += " AND date(tanggal) <= date(?)"
        params.append(sampai)

    sql += " ORDER BY date(tanggal) DESC, id DESC"

    conn = get_conn()
    df = pd.read_sql_query(sql, conn, params=params)
    conn.close()

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Survei")
    output.seek(0)
    filename = f"rekap_survei_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(output, as_attachment=True, download_name=filename, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
