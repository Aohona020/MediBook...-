-- ============ ONLINE APPOINTMENT SYSTEM : DATABASE SCHEMA (SQLite) ============
PRAGMA foreign_keys = ON;

CREATE TABLE users (
  user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name     TEXT NOT NULL,
  email         TEXT NOT NULL UNIQUE,
  phone         TEXT,
  password_hash TEXT NOT NULL,                       -- kokhono plain password na
  role          TEXT NOT NULL CHECK (role IN ('patient','doctor','admin')),
  status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','blocked','pending')),
  created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  last_login    TEXT
);

CREATE TABLE departments (
  dept_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL UNIQUE,
  description TEXT
);

CREATE TABLE patients (
  patient_id  INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id     INTEGER NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
  dob         TEXT,
  gender      TEXT CHECK (gender IN ('Male','Female','Other')),
  blood_group TEXT,
  address     TEXT
);

CREATE TABLE doctors (
  doctor_id        INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id          INTEGER NOT NULL UNIQUE REFERENCES users(user_id) ON DELETE CASCADE,
  dept_id          INTEGER NOT NULL REFERENCES departments(dept_id) ON DELETE RESTRICT,
  specialization   TEXT,
  qualification    TEXT,
  experience_years INTEGER DEFAULT 0 CHECK (experience_years >= 0),
  fee              REAL NOT NULL CHECK (fee >= 0),
  bio              TEXT
);

CREATE TABLE doctor_schedules (
  schedule_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  doctor_id     INTEGER NOT NULL REFERENCES doctors(doctor_id) ON DELETE CASCADE,
  day_of_week   INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),  -- 0=Mon ... 6=Sun
  start_time    TEXT NOT NULL,
  end_time      TEXT NOT NULL,
  slot_duration INTEGER NOT NULL DEFAULT 30 CHECK (slot_duration > 0),
  CHECK (start_time < end_time)
);

CREATE TABLE appointments (
  appointment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  patient_id       INTEGER NOT NULL REFERENCES patients(patient_id) ON DELETE CASCADE,
  doctor_id        INTEGER NOT NULL REFERENCES doctors(doctor_id)  ON DELETE RESTRICT,
  appointment_date TEXT NOT NULL,
  start_time       TEXT NOT NULL,
  status           TEXT NOT NULL DEFAULT 'confirmed'
                   CHECK (status IN ('pending','confirmed','cancelled','completed')),
  reason           TEXT,
  created_at       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
-- DOUBLE BOOKING BONDHO: cancelled bade ekta slot e ekjon i patient
CREATE UNIQUE INDEX uq_no_double_booking
  ON appointments(doctor_id, appointment_date, start_time) WHERE status <> 'cancelled';

CREATE TABLE payments (
  payment_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(appointment_id) ON DELETE CASCADE,
  amount         REAL NOT NULL,
  method         TEXT NOT NULL CHECK (method IN ('bKash','Card','Cash')),
  status         TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid','refunded')),
  transaction_id TEXT,
  paid_at        TEXT
);

CREATE TABLE medical_records (
  record_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(appointment_id) ON DELETE CASCADE,
  diagnosis      TEXT,
  prescription   TEXT,
  notes          TEXT
);

CREATE TABLE reviews (
  review_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(appointment_id) ON DELETE CASCADE,
  patient_id     INTEGER NOT NULL REFERENCES patients(patient_id) ON DELETE CASCADE,
  doctor_id      INTEGER NOT NULL REFERENCES doctors(doctor_id)  ON DELETE CASCADE,
  rating         INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment        TEXT,
  created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE notifications (
  notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id         INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  message         TEXT NOT NULL,
  is_read         INTEGER NOT NULL DEFAULT 0,
  created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE login_logs (
  log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
  email      TEXT,
  login_time TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  ip_address TEXT,
  success    INTEGER NOT NULL
);

-- ================= INDEXES (search fast korar jonno) =================
CREATE INDEX idx_appt_doctor_date ON appointments(doctor_id, appointment_date);
CREATE INDEX idx_appt_patient     ON appointments(patient_id);
CREATE INDEX idx_doctor_dept      ON doctors(dept_id);
CREATE INDEX idx_notif_user       ON notifications(user_id, is_read);

-- ================= TRIGGERS =================
-- 1) notun appointment hole doctor ke notification
CREATE TRIGGER trg_appt_created AFTER INSERT ON appointments
BEGIN
  INSERT INTO notifications(user_id, message)
  SELECT d.user_id, 'New appointment on ' || NEW.appointment_date || ' at ' || NEW.start_time
  FROM doctors d WHERE d.doctor_id = NEW.doctor_id;
END;

-- 2) appointment cancel hole: doctor+patient notification, paid payment refund
CREATE TRIGGER trg_appt_cancelled AFTER UPDATE OF status ON appointments
WHEN NEW.status = 'cancelled' AND OLD.status <> 'cancelled'
BEGIN
  INSERT INTO notifications(user_id, message)
  SELECT d.user_id, 'Appointment #' || NEW.appointment_id || ' (' || NEW.appointment_date || ' ' || NEW.start_time || ') was cancelled'
  FROM doctors d WHERE d.doctor_id = NEW.doctor_id;
  INSERT INTO notifications(user_id, message)
  SELECT p.user_id, 'Your appointment #' || NEW.appointment_id || ' has been cancelled'
  FROM patients p WHERE p.patient_id = NEW.patient_id;
  UPDATE payments SET status = 'refunded' WHERE appointment_id = NEW.appointment_id AND status = 'paid';
END;

-- 3) doctor prescription likhle appointment auto 'completed'
CREATE TRIGGER trg_record_added AFTER INSERT ON medical_records
BEGIN
  UPDATE appointments SET status = 'completed' WHERE appointment_id = NEW.appointment_id;
  INSERT INTO notifications(user_id, message)
  SELECT p.user_id, 'Your prescription for appointment #' || NEW.appointment_id || ' is ready'
  FROM appointments a JOIN patients p ON p.patient_id = a.patient_id
  WHERE a.appointment_id = NEW.appointment_id;
END;

-- ================= VIEWS =================
CREATE VIEW upcoming_appointments AS
SELECT a.appointment_id, a.appointment_date, a.start_time, a.status,
       pu.full_name AS patient_name, du.full_name AS doctor_name, dp.name AS department
FROM appointments a
JOIN patients p  ON p.patient_id = a.patient_id
JOIN users pu    ON pu.user_id = p.user_id
JOIN doctors d   ON d.doctor_id = a.doctor_id
JOIN users du    ON du.user_id = d.user_id
JOIN departments dp ON dp.dept_id = d.dept_id
WHERE a.status IN ('pending','confirmed') AND a.appointment_date >= date('now','localtime');

CREATE VIEW doctor_earnings AS
SELECT d.doctor_id, u.full_name AS doctor_name,
       COUNT(pay.payment_id) AS paid_appointments,
       COALESCE(SUM(pay.amount),0) AS total_earning
FROM doctors d
JOIN users u ON u.user_id = d.user_id
LEFT JOIN appointments a ON a.doctor_id = d.doctor_id
LEFT JOIN payments pay ON pay.appointment_id = a.appointment_id AND pay.status = 'paid'
GROUP BY d.doctor_id, u.full_name;
