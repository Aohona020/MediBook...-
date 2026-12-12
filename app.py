"""Online Appointment System - Flask + SQLite (DBMS Project)"""
import os, sqlite3, random
from datetime import datetime, date, timedelta
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, g, abort)
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "appointment.db")
app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---------------------------------------------------------------- DB helpers
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")   # FK constraint on
    return g.db

@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db:
        db.close()

def q(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows

def init_db():
    """schema.sql theke table banay + sample data dhukay"""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(open(os.path.join(BASE, "schema.sql")).read())
    h = generate_password_hash
    db.execute("INSERT INTO users(full_name,email,phone,password_hash,role) VALUES(?,?,?,?,?)",
               ("System Admin", "admin@clinic.com", "01700000000", h("admin123"), "admin"))
    for n, d in [("Cardiology", "Heart care"), ("Dermatology", "Skin care"),
                 ("Neurology", "Brain and nerves"), ("Pediatrics", "Child care"),
                 ("Orthopedics", "Bones and joints")]:
        db.execute("INSERT INTO departments(name,description) VALUES(?,?)", (n, d))
    docs = [("Dr. Rahim Uddin", "rahim@clinic.com", 1, "Heart Specialist", "MBBS, FCPS", 12, 800),
            ("Dr. Nusrat Jahan", "nusrat@clinic.com", 2, "Skin & Allergy", "MBBS, DDV", 8, 600),
            ("Dr. Karim Hossain", "karim@clinic.com", 3, "Neuro Medicine", "MBBS, MD", 15, 1000),
            ("Dr. Sadia Islam", "sadia@clinic.com", 4, "Child Specialist", "MBBS, DCH", 6, 500),
            ("Dr. Tanvir Ahmed", "tanvir@clinic.com", 5, "Bone & Joint", "MBBS, MS", 10, 700)]
    for i, (name, mail, dept, sp, ql, ex, fee) in enumerate(docs):
        uid = db.execute("INSERT INTO users(full_name,email,phone,password_hash,role) VALUES(?,?,?,?,'doctor')",
                         (name, mail, "0171000000%d" % i, h("doctor123"))).lastrowid
        did = db.execute("INSERT INTO doctors(user_id,dept_id,specialization,qualification,experience_years,fee,bio)"
                         " VALUES(?,?,?,?,?,?,?)",
                         (uid, dept, sp, ql, ex, fee, "Experienced %s." % sp.lower())).lastrowid
        for day in (0, 2, 4):   # Mon, Wed, Fri
            db.execute("INSERT INTO doctor_schedules(doctor_id,day_of_week,start_time,end_time,slot_duration)"
                       " VALUES(?,?,?,?,?)", (did, day, "10:00", "13:00", 30))
    uid = db.execute("INSERT INTO users(full_name,email,phone,password_hash,role) VALUES(?,?,?,?,'patient')",
                     ("Demo Patient", "patient@clinic.com", "01800000000", h("patient123"))).lastrowid
    db.execute("INSERT INTO patients(user_id,dob,gender,blood_group,address) VALUES(?,?,?,?,?)",
               (uid, "2000-01-01", "Male", "B+", "Dhaka"))
    db.commit()
    db.close()


# ---------------------------------------------------------------- auth helpers
def login_required(*roles):
    def deco(f):
        @wraps(f)
        def wrap(*a, **kw):
            if "user_id" not in session:
                flash("Please login first.", "warn")
                return redirect(url_for("login"))
            if roles and session["role"] not in roles:
                abort(403)
            return f(*a, **kw)
        return wrap
    return deco

@app.context_processor
def inject():
    unread = 0
    if "user_id" in session:
        unread = q("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0",
                   (session["user_id"],), one=True)["c"]
    return dict(unread=unread, DAYS=DAYS)

def patient_id():
    return q("SELECT patient_id FROM patients WHERE user_id=?", (session["user_id"],), one=True)["patient_id"]

def doctor_id():
    return q("SELECT doctor_id FROM doctors WHERE user_id=?", (session["user_id"],), one=True)["doctor_id"]


# ---------------------------------------------------------------- public pages
@app.route("/")
def index():
    search = request.args.get("q", "").strip()
    dept = request.args.get("dept", "")
    sql = """SELECT d.*, u.full_name, dp.name AS dept_name,
                    ROUND((SELECT AVG(rating) FROM reviews r WHERE r.doctor_id=d.doctor_id),1) AS avg_rating
             FROM doctors d JOIN users u ON u.user_id=d.user_id
             JOIN departments dp ON dp.dept_id=d.dept_id
             WHERE u.status='active' AND (u.full_name LIKE ? OR d.specialization LIKE ?)"""
    args = ["%" + search + "%"] * 2
    if dept:
        sql += " AND d.dept_id=?"
        args.append(dept)
    return render_template("index.html", doctors=q(sql + " ORDER BY u.full_name", args),
                           depts=q("SELECT * FROM departments ORDER BY name"),
                           search=search, dept=dept)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        if len(f["password"]) < 6:
            flash("Password minimum 6 character hote hobe.", "error")
            return render_template("register.html")
        db = get_db()
        try:
            uid = db.execute("INSERT INTO users(full_name,email,phone,password_hash,role) VALUES(?,?,?,?,'patient')",
                             (f["full_name"], f["email"].lower(), f["phone"],
                              generate_password_hash(f["password"]))).lastrowid
            db.execute("INSERT INTO patients(user_id,dob,gender,blood_group,address) VALUES(?,?,?,?,?)",
                       (uid, f["dob"], f["gender"], f["blood_group"], f["address"]))
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Ei email diye already account ache.", "error")
            return render_template("register.html")
        flash("Registration successful!", "ok")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/register-doctor", methods=["GET", "POST"])
def register_doctor():
    depts = q("SELECT * FROM departments ORDER BY name")
    if request.method == "POST":
        f = request.form
        if len(f["password"]) < 6:
            flash("Password minimum 6 character hote hobe.", "error")
            return render_template("register_doctor.html", depts=depts)
        db = get_db()
        try:
            uid = db.execute("INSERT INTO users(full_name,email,phone,password_hash,role,status) VALUES(?,?,?,?,'doctor','pending')",
                             (f["full_name"], f["email"].lower(), f["phone"],
                              generate_password_hash(f["password"]))).lastrowid
            db.execute("INSERT INTO doctors(user_id,dept_id,specialization,qualification,experience_years,fee,bio)"
                       " VALUES(?,?,?,?,?,?,?)", (uid, f["dept_id"], f["specialization"], f["qualification"],
                                                  f["experience"], f["fee"], f["bio"]))
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Ei email diye already account ache (ba invalid data).", "error")
            return render_template("register_doctor.html", depts=depts)
        flash("Registration submitted. Can be login after admin approved.", "ok")
        return redirect(url_for("login"))
    return render_template("register_doctor.html", depts=depts)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].lower()
        user = q("SELECT * FROM users WHERE email=?", (email,), one=True)
        ok = bool(user and user["status"] == "active" and
                  check_password_hash(user["password_hash"], request.form["password"]))
        db = get_db()
        db.execute("INSERT INTO login_logs(user_id,email,ip_address,success) VALUES(?,?,?,?)",
                   (user["user_id"] if user else None, email, request.remote_addr, int(ok)))
        if ok:
            db.execute("UPDATE users SET last_login=datetime('now','localtime') WHERE user_id=?", (user["user_id"],))
            db.commit()
            session.update(user_id=user["user_id"], name=user["full_name"], role=user["role"])
            return redirect(url_for({"admin": "admin", "doctor": "doctor_dash"}.get(user["role"], "my_appointments")))
        db.commit()
        flash("Admin approval pending, approve hole login korte parbe." if user and user["status"] == "pending"
              and check_password_hash(user["password_hash"], request.form["password"])
              else "Email/password vul ba account blocked.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/notifications")
@login_required()
def notifications():
    db = get_db()
    rows = q("SELECT * FROM notifications WHERE user_id=? ORDER BY notification_id DESC", (session["user_id"],))
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (session["user_id"],))
    db.commit()
    return render_template("notifications.html", rows=rows)


# ---------------------------------------------------------------- patient
def free_slots(doc_id, day):
    """doctor_schedules theke slot banay, booked slot bad dey"""
    d = datetime.strptime(day, "%Y-%m-%d").date()
    booked = {r["start_time"] for r in q(
        "SELECT start_time FROM appointments WHERE doctor_id=? AND appointment_date=? AND status<>'cancelled'",
        (doc_id, day))}
    slots = []
    for s in q("SELECT * FROM doctor_schedules WHERE doctor_id=? AND day_of_week=?", (doc_id, d.weekday())):
        t = datetime.strptime(s["start_time"], "%H:%M")
        end = datetime.strptime(s["end_time"], "%H:%M")
        while t + timedelta(minutes=s["slot_duration"]) <= end:
            hhmm = t.strftime("%H:%M")
            past = d == date.today() and hhmm <= datetime.now().strftime("%H:%M")
            if hhmm not in booked and not past:
                slots.append(hhmm)
            t += timedelta(minutes=s["slot_duration"])
    return sorted(slots)

@app.route("/book/<int:doc_id>", methods=["GET", "POST"])
@login_required("patient")
def book(doc_id):
    doc = q("""SELECT d.*, u.full_name, dp.name AS dept_name FROM doctors d
               JOIN users u ON u.user_id=d.user_id JOIN departments dp ON dp.dept_id=d.dept_id
               WHERE d.doctor_id=?""", (doc_id,), one=True) or abort(404)
    if request.method == "POST":
        day, slot, method = request.form["date"], request.form.get("slot"), request.form["method"]
        if not slot or slot not in free_slots(doc_id, day):
            flash("Slot ta ar free nai, onno slot nao.", "error")
            return redirect(url_for("book", doc_id=doc_id, date=day))
        db = get_db()
        try:
            db.execute("BEGIN")   # transaction: appointment + payment ek sathe hobe ba kichui hobe na
            aid = db.execute("INSERT INTO appointments(patient_id,doctor_id,appointment_date,start_time,status,reason)"
                             " VALUES(?,?,?,?,'confirmed',?)",
                             (patient_id(), doc_id, day, slot, request.form["reason"])).lastrowid
            paid = method != "Cash"
            db.execute("INSERT INTO payments(appointment_id,amount,method,status,transaction_id,paid_at)"
                       " VALUES(?,?,?,?,?,?)",
                       (aid, doc["fee"], method, "paid" if paid else "pending",
                        "TXN%06d" % random.randint(0, 999999) if paid else None,
                        datetime.now().strftime("%Y-%m-%d %H:%M") if paid else None))
            db.commit()
        except sqlite3.IntegrityError:        # UNIQUE index double booking dhoreche
            db.rollback()
            flash("Sorry, ei slot ei matro onno keu book korse.", "error")
            return redirect(url_for("book", doc_id=doc_id, date=day))
        flash("Appointment confirmed!", "ok")
        return redirect(url_for("my_appointments"))
    day = request.args.get("date", (date.today() + timedelta(days=1)).isoformat())
    return render_template("book.html", doc=doc, day=day, today=date.today().isoformat(),
                           slots=free_slots(doc_id, day),
                           sched=q("SELECT * FROM doctor_schedules WHERE doctor_id=? ORDER BY day_of_week", (doc_id,)))

@app.route("/my-appointments")
@login_required("patient")
def my_appointments():
    rows = q("""SELECT a.*, u.full_name AS doctor_name, dp.name AS dept_name, pay.amount, pay.method,
                       pay.status AS pay_status, mr.diagnosis, mr.prescription, mr.notes,
                       (SELECT COUNT(*) FROM reviews r WHERE r.appointment_id=a.appointment_id) AS reviewed
                FROM appointments a JOIN doctors d ON d.doctor_id=a.doctor_id
                JOIN users u ON u.user_id=d.user_id JOIN departments dp ON dp.dept_id=d.dept_id
                LEFT JOIN payments pay ON pay.appointment_id=a.appointment_id
                LEFT JOIN medical_records mr ON mr.appointment_id=a.appointment_id
                WHERE a.patient_id=? ORDER BY a.appointment_date DESC, a.start_time DESC""", (patient_id(),))
    return render_template("my_appointments.html", rows=rows)

@app.route("/cancel/<int:aid>", methods=["POST"])
@login_required("patient")
def cancel(aid):
    db = get_db()
    db.execute("UPDATE appointments SET status='cancelled' WHERE appointment_id=? AND patient_id=?"
               " AND status IN ('pending','confirmed')", (aid, patient_id()))
    db.commit()       # trigger auto notification + refund korbe
    flash("Appointment cancelled.", "ok")
    return redirect(url_for("my_appointments"))

@app.route("/review/<int:aid>", methods=["POST"])
@login_required("patient")
def review(aid):
    a = q("SELECT * FROM appointments WHERE appointment_id=? AND patient_id=? AND status='completed'",
          (aid, patient_id()), one=True) or abort(404)
    db = get_db()
    try:
        db.execute("INSERT INTO reviews(appointment_id,patient_id,doctor_id,rating,comment) VALUES(?,?,?,?,?)",
                   (aid, a["patient_id"], a["doctor_id"], int(request.form["rating"]), request.form["comment"]))
        db.commit()
        flash("Review diyar jonno dhonnobad!", "ok")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Review deya jay nai.", "error")
    return redirect(url_for("my_appointments"))


# ---------------------------------------------------------------- doctor
@app.route("/doctor")
@login_required("doctor")
def doctor_dash():
    did = doctor_id()
    rows = q("""SELECT a.*, u.full_name AS patient_name, p.blood_group, p.gender, pay.status AS pay_status,
                       pay.method, mr.diagnosis, mr.prescription
                FROM appointments a JOIN patients p ON p.patient_id=a.patient_id
                JOIN users u ON u.user_id=p.user_id
                LEFT JOIN payments pay ON pay.appointment_id=a.appointment_id
                LEFT JOIN medical_records mr ON mr.appointment_id=a.appointment_id
                WHERE a.doctor_id=? ORDER BY a.appointment_date DESC, a.start_time""", (did,))
    earn = q("SELECT * FROM doctor_earnings WHERE doctor_id=?", (did,), one=True)
    return render_template("doctor_dash.html", rows=rows, earn=earn)

@app.route("/doctor/complete/<int:aid>", methods=["POST"])
@login_required("doctor")
def complete(aid):
    q("SELECT 1 FROM appointments WHERE appointment_id=? AND doctor_id=?", (aid, doctor_id()), one=True) or abort(404)
    db = get_db()
    try:
        db.execute("INSERT INTO medical_records(appointment_id,diagnosis,prescription,notes) VALUES(?,?,?,?)",
                   (aid, request.form["diagnosis"], request.form["prescription"], request.form["notes"]))
        db.execute("UPDATE payments SET status='paid', paid_at=datetime('now','localtime') "
                   "WHERE appointment_id=? AND status='pending'", (aid,))   # cash payment ekhon receive
        db.commit()           # trigger appointment ke 'completed' kore dey
        flash("Prescription saved, appointment completed.", "ok")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Already prescription deya hoyeche.", "error")
    return redirect(url_for("doctor_dash"))

@app.route("/doctor/schedule", methods=["GET", "POST"])
@login_required("doctor")
def schedule():
    db = get_db()
    if request.method == "POST":
        f = request.form
        try:
            db.execute("INSERT INTO doctor_schedules(doctor_id,day_of_week,start_time,end_time,slot_duration)"
                       " VALUES(?,?,?,?,?)", (doctor_id(), f["day"], f["start"], f["end"], f["duration"]))
            db.commit()
            flash("Schedule added.", "ok")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Start time end time er age hote hobe.", "error")
        return redirect(url_for("schedule"))
    return render_template("schedule.html", rows=q(
        "SELECT * FROM doctor_schedules WHERE doctor_id=? ORDER BY day_of_week, start_time", (doctor_id(),)))

@app.route("/doctor/schedule/delete/<int:sid>", methods=["POST"])
@login_required("doctor")
def schedule_delete(sid):
    db = get_db()
    db.execute("DELETE FROM doctor_schedules WHERE schedule_id=? AND doctor_id=?", (sid, doctor_id()))
    db.commit()
    return redirect(url_for("schedule"))


# ---------------------------------------------------------------- admin
@app.route("/admin")
@login_required("admin")
def admin():
    stat = lambda sql: q(sql, one=True)[0]
    stats = dict(patients=stat("SELECT COUNT(*) FROM patients"), doctors=stat("SELECT COUNT(*) FROM doctors"),
                 appts=stat("SELECT COUNT(*) FROM appointments"),
                 revenue=stat("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid'"))
    return render_template(
        "admin.html", stats=stats,
        dept_report=q("""SELECT dp.name, COUNT(a.appointment_id) AS total
                         FROM departments dp LEFT JOIN doctors d ON d.dept_id=dp.dept_id
                         LEFT JOIN appointments a ON a.doctor_id=d.doctor_id AND a.status<>'cancelled'
                         GROUP BY dp.dept_id ORDER BY total DESC"""),
        monthly=q("""SELECT strftime('%Y-%m', paid_at) AS month, COUNT(*) AS n, SUM(amount) AS revenue
                     FROM payments WHERE status='paid' GROUP BY month ORDER BY month DESC"""),
        earnings=q("SELECT * FROM doctor_earnings ORDER BY total_earning DESC"),
        upcoming=q("SELECT * FROM upcoming_appointments ORDER BY appointment_date, start_time"),
        users=q("SELECT * FROM users ORDER BY role, full_name"),
        logs=q("SELECT * FROM login_logs ORDER BY log_id DESC LIMIT 10"),
        depts=q("SELECT * FROM departments ORDER BY name"))

@app.route("/admin/toggle/<int:uid>", methods=["POST"])
@login_required("admin")
def toggle_user(uid):
    db = get_db()
    db.execute("UPDATE users SET status=CASE status WHEN 'active' THEN 'blocked' ELSE 'active' END "
               "WHERE user_id=? AND role<>'admin'", (uid,))
    db.commit()
    return redirect(url_for("admin") + "#users")

@app.route("/admin/pending-doctors")
@login_required("admin")
def pending_doctors():
    rows = q("""SELECT u.user_id, u.full_name, u.email, u.phone, u.created_at, dp.name AS dept_name,
                       d.specialization, d.qualification, d.experience_years, d.fee, d.bio
                FROM users u JOIN doctors d ON d.user_id=u.user_id
                JOIN departments dp ON dp.dept_id=d.dept_id
                WHERE u.status='pending' ORDER BY u.created_at""")
    return render_template("pending_doctors.html", rows=rows)

@app.route("/admin/doctor-decision/<int:uid>/<action>", methods=["POST"])
@login_required("admin")
def doctor_decision(uid, action):
    db = get_db()
    if action == "approve":
        db.execute("UPDATE users SET status='active' WHERE user_id=? AND role='doctor' AND status='pending'", (uid,))
        flash("Doctor approved.", "ok")
    elif action == "reject":
        # doctors row is deleted automatically (ON DELETE CASCADE)
        db.execute("DELETE FROM users WHERE user_id=? AND role='doctor' AND status='pending'", (uid,))
        flash("Doctor rejected and removed.", "ok")
    else:
        abort(404)
    db.commit()
    return redirect(url_for("pending_doctors"))

@app.route("/admin/add-doctor", methods=["POST"])
@login_required("admin")
def add_doctor():
    f = request.form
    db = get_db()
    try:
        uid = db.execute("INSERT INTO users(full_name,email,phone,password_hash,role) VALUES(?,?,?,?,'doctor')",
                         (f["full_name"], f["email"].lower(), f["phone"], generate_password_hash(f["password"]))).lastrowid
        db.execute("INSERT INTO doctors(user_id,dept_id,specialization,qualification,experience_years,fee)"
                   " VALUES(?,?,?,?,?,?)", (uid, f["dept_id"], f["specialization"], f["qualification"],
                                            f["experience"], f["fee"]))
        db.commit()
        flash("Doctor added.", "ok")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Doctor add kora gelo na (email duplicate?).", "error")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    app.run(debug=True)
