import os
import shutil
from flask import Flask, render_template, request, session, redirect, url_for
from werkzeug.utils import secure_filename
import sqlite3

def setup_static_folder():
    """Memindahkan file CSS dan Image ke folder statis Flask jika belum dilakukan."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    static_dir = os.path.join(base_dir, "static")
    css_dir = os.path.join(static_dir, "css")
    img_dir = os.path.join(static_dir, "images")
    templates_dir = os.path.join(base_dir, "templates")
    old_img_dir = os.path.join(base_dir, "images")

    os.makedirs(css_dir, exist_ok=True)
    os.makedirs(img_dir, exist_ok=True)

    # Pindahkan file CSS dari folder templates ke static/css
    if os.path.exists(templates_dir):
        for f in os.listdir(templates_dir):
            if f.endswith(".css"):
                try:
                    shutil.move(
                        os.path.join(templates_dir, f), os.path.join(css_dir, f)
                    )
                except Exception as e:
                    pass

    # Pindahkan file gambar dari folder images lama ke static/images
    if os.path.exists(old_img_dir):
        for f in os.listdir(old_img_dir):
            try:
                shutil.move(os.path.join(old_img_dir, f), os.path.join(img_dir, f))
            except Exception as e:
                pass
        try:
            os.rmdir(old_img_dir)
        except Exception:
            pass


setup_static_folder()



app = Flask(__name__)
app.secret_key = "travellip_super_secret_key"
app.config["UPLOAD_FOLDER"] = "static/images"


def get_db_connection():
    conn = sqlite3.connect("agen_travel.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db_if_not_exists():
    if not os.path.exists("agen_travel.db"):
        conn = sqlite3.connect("agen_travel.db")

        with open("scheme.sql", "r") as f:
            conn.executescript(f.read())

        cur = conn.cursor()

        # Insert Admin User
        cur.execute(
            "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)",
            ("Admin", "admin@travellip.com", "admin123", "admin"),
        )

        conn.commit()
        conn.close()
        print("Database initialized automatically.")


init_db_if_not_exists()


def get_ml_recommendations(user_id=None):
    conn = get_db_connection()
    try:
        user_prefs_str = ""
        if user_id:
            user = conn.execute(
                "SELECT preferences FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if user and user["preferences"]:
                user_prefs_str = user["preferences"]

        import json
        import joblib
        import numpy as np

        base_dir = os.path.dirname(os.path.abspath(__file__))
        mapping_path = os.path.join(base_dir, "model", "mapping_travel.json")
        model_path = os.path.join(base_dir, "model", "model_travel.pkl")

        with open(mapping_path, "r") as f:
            mapping = json.load(f)

        model = joblib.load(model_path)

        kategori_map = mapping.get("kategori_map", {})
        mus_val = mapping.get("musim_map", {}).get("Akhir Pekan", 0)
        jen_val = mapping.get("jenis_map", {}).get("Wisata", 1)

        jarak, durasi, jumlah_orang = 100, 3, 2

        pred_classes = set()
        prefs = [p.strip() for p in user_prefs_str.split(",")] if user_prefs_str else []

        if not prefs:
            return []

        for pref in prefs:
            kat_str = "Budaya"
            if "Petualangan" in pref:
                kat_str = "Petualangan"
            elif "Kuliner" in pref:
                kat_str = "Kuliner"

            kat_val = kategori_map.get(kat_str, 0)
            features = np.array(
                [[jarak, durasi, jumlah_orang, kat_val, mus_val, jen_val]]
            )
            pred_classes.add(model.predict(features)[0])

        recommended = []
        limit_per_class = max(1, 6 // len(pred_classes))

        for p_class in pred_classes:
            rows = conn.execute(
                "SELECT * FROM destinations WHERE category = ? ORDER BY RANDOM() LIMIT ?",
                (p_class, limit_per_class),
            ).fetchall()
            recommended.extend([dict(r) for r in rows])

        conn.close()
        return recommended if recommended else []
    except Exception as e:
        print("ML Recommendation Error:", e)
        conn.close()
        return []


@app.route("/")
def home():
    conn = get_db_connection()
    popular_dests = conn.execute(
        "SELECT * FROM destinations WHERE type='destination' LIMIT 3"
    ).fetchall()

    user_id = session.get("user_id")
    ml_recs = get_ml_recommendations(user_id)

    if ml_recs and len(ml_recs) > 0:
        more_dests = ml_recs
    else:
        more_dests = conn.execute(
            "SELECT * FROM destinations WHERE type='destination' LIMIT 3 OFFSET 3"
        ).fetchall()

    conn.close()
    return render_template(
        "index.html", popular_dests=popular_dests, more_dests=more_dests
    )


@app.route("/destinations.html")
@app.route("/Destination.html")
@app.route("/destinations")
def destinations():
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT * FROM destinations WHERE type='destination'"
    ).fetchall()
    all_destinations = [dict(row) for row in rows]
    conn.close()

    recs = get_ml_recommendations(session.get("user_id"))
    if not recs:
        conn = get_db_connection()
        recs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM destinations LIMIT 3 OFFSET 2"
            ).fetchall()
        ]
        conn.close()

    return render_template(
        "Destination.html", destinations=all_destinations, recommendations=recs
    )


@app.route("/tours.html")
@app.route("/tours")
def tours():
    conn = get_db_connection()
    rows = conn.execute("SELECT * FROM destinations WHERE type='tour'").fetchall()
    all_tours = [dict(row) for row in rows]
    conn.close()

    recs = get_ml_recommendations(session.get("user_id"))
    if not recs:
        conn = get_db_connection()
        recs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM destinations LIMIT 3 OFFSET 1"
            ).fetchall()
        ]
        conn.close()

    return render_template("tours.html", tours=all_tours, recommendations=recs)


@app.route("/dest_detail")
def dest_detail():
    slug = request.args.get("id")
    conn = get_db_connection()
    destination = conn.execute("SELECT * FROM destinations WHERE slug = ?", (slug,)).fetchone()
    conn.close()
    if not destination:
        return redirect(url_for('destinations'))
    return render_template("dest_detail.html", dest=destination)


@app.route("/tour_detail")
def tour_detail():
    slug = request.args.get("id")
    conn = get_db_connection()
    tour = conn.execute("SELECT * FROM destinations WHERE slug = ?", (slug,)).fetchone()
    conn.close()
    if not tour:
        return redirect(url_for('tours'))
    return render_template("tour_detail.html", tour=tour)


@app.route("/payment", methods=["GET", "POST"])
def payment():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
        
    if request.method == "POST":
        dest_id = request.form.get("dest_id")
        persons = request.form.get("persons")
        dates = request.form.get("dates")
        total = request.form.get("total")
        method = request.form.get("method")
        
        conn = get_db_connection()
        conn.execute('''
            INSERT INTO bookings (user_id, destination_id, num_people, booking_date, total_price, payment_method)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (session["user_id"], dest_id, persons, dates, total, method))
        conn.commit()
        conn.close()
        
        return redirect(url_for("bookings"))
        
    return render_template("payment.html")


@app.route("/bookings.html")
@app.route("/bookings")
def bookings():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
        
    conn = get_db_connection()
    bookings_data = conn.execute('''
        SELECT b.*, d.name as dest_name, d.image as dest_image 
        FROM bookings b
        JOIN destinations d ON b.destination_id = d.id
        WHERE b.user_id = ?
        ORDER BY b.created_at DESC
    ''', (session["user_id"],)).fetchall()
    conn.close()
    
    return render_template("bookings.html", bookings=bookings_data)


@app.route("/profile")
def profile():
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    user_id = session.get("user_id", 1)  # Default to 1 if missing for testing

    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    wishlists = conn.execute(
        """
        SELECT d.* FROM wishlist w 
        JOIN destinations d ON w.destination_id = d.id 
        WHERE w.user_id = ?
    """,
        (user_id,),
    ).fetchall()

    reviews = conn.execute(
        """
        SELECT r.rating, r.comment, d.name as dest_name, d.image as dest_image
        FROM reviews r
        JOIN destinations d ON r.destination_id = d.id
        WHERE r.user_id = ?
    """,
        (user_id,),
    ).fetchall()

    conn.close()

    return render_template(
        "profile.html", user=user, wishlists=wishlists, reviews=reviews
    )


@app.route("/login.html", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        conn = get_db_connection()
        # Fallback to dummy login if fields are empty or missing
        if email and password:
            user = conn.execute(
                "SELECT * FROM users WHERE email = ? AND password = ?",
                (email, password),
            ).fetchone()
        else:
            user = conn.execute("SELECT * FROM users LIMIT 1").fetchone()
        conn.close()

        if user:
            session["logged_in"] = True
            session["user_id"] = user["id"]
            session["role"] = user["role"]

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("profile"))
        else:
            return redirect(url_for("login", error="Email atau password salah!"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("logged_in", None)
    return redirect(url_for("home"))


@app.route("/signup.html", methods=["GET", "POST"])
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        fullname = request.form.get("fullname")
        email = request.form.get("email")
        password = request.form.get("password")

        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                (fullname, email, password),
            )
            conn.commit()
            user = conn.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()
            conn.close()

            session["logged_in"] = True
            session["user_id"] = user["id"]
            session["role"] = user["role"]

            return redirect(url_for("preferences"))
        except Exception as e:
            conn.close()
            return redirect(url_for("signup", error="Email sudah digunakan!"))

    return render_template("signup.html")


@app.route("/preferences")
def preferences():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    return render_template("preferences.html")


@app.route("/save_preferences", methods=["POST"])
def save_preferences():
    if not session.get("logged_in"):
        return redirect(url_for("login"))

    prefs = request.form.getlist("preferences")
    prefs_str = ", ".join(prefs)

    conn = get_db_connection()
    conn.execute(
        "UPDATE users SET preferences = ? WHERE id = ?", (prefs_str, session["user_id"])
    )
    conn.commit()
    conn.close()

    return redirect(url_for("profile"))


@app.route("/admin")
def admin_dashboard():
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    destinations = conn.execute("SELECT * FROM destinations").fetchall()
    conn.close()
    return render_template("admin.html", destinations=destinations)


@app.route("/admin/add", methods=["POST"])
def admin_add():
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    name = request.form.get("name")
    slug = request.form.get("slug")
    type = request.form.get("type")
    category = request.form.get("category")
    description = request.form.get("description")
    price = request.form.get("price", 0)
    location = request.form.get("location", "")

    image_file = request.files.get("image")
    if image_file and image_file.filename != "":
        filename = secure_filename(image_file.filename)
        image_file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
        image = "images/" + filename
    else:
        image = "images/dest_manggarai.png"

    conn = get_db_connection()
    conn.execute(
        "INSERT INTO destinations (name, slug, type, category, image, description, price, location) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (name, slug, type, category, image, description, price, location),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/edit/<int:id>", methods=["POST"])
def admin_edit(id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    description = request.form.get("description")
    conn = get_db_connection()
    conn.execute(
        "UPDATE destinations SET description = ? WHERE id = ?", (description, id)
    )
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/delete/<int:id>", methods=["POST"])
def admin_delete(id):
    if session.get("role") != "admin":
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("DELETE FROM destinations WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/test_ml", methods=["GET", "POST"])
def test_ml():
    if request.method == "POST":
        import joblib
        import numpy as np
        import os

        jarak = float(request.form.get("jarak", 0))
        durasi = float(request.form.get("durasi", 0))
        jumlah = float(request.form.get("jumlah", 0))
        kategori = int(request.form.get("kategori", 0))
        musim = int(request.form.get("musim", 0))
        jenis = int(request.form.get("jenis", 0))

        base_dir = os.path.dirname(os.path.abspath(__file__))
        model_path = os.path.join(base_dir, "model", "model_travel.pkl")

        model = joblib.load(model_path)
        features = np.array([[jarak, durasi, jumlah, kategori, musim, jenis]])
        prediction = model.predict(features)[0]

        return render_template("results.html", prediction=prediction)

    return render_template("test_ml.html")


if __name__ == "__main__":
    app.run(debug=True)
