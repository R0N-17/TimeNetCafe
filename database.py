import mysql.connector
from mysql.connector import Error
import hashlib
import time
from typing import Tuple

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "timenet_cafe"
}

HOURLY_RATE = 15.0
MINUTE_RATE = HOURLY_RATE / 60


# =========================
# CONNECTION
# =========================
def get_conn():
    return mysql.connector.connect(**DB_CONFIG)


# =========================
# HELPERS (UNCHANGED)
# =========================

def calc_cost(start_ms: int, end_ms: int) -> Tuple[int, float]:
    diff = end_ms - start_ms
    mins = max(1, (diff // 60000) + (1 if diff % 60000 > 0 else 0))
    return mins, round(mins * MINUTE_RATE, 2)


def fmt_php(amount: float) -> str:
    return f"₱{amount:,.2f}"


def gen_receipt() -> str:
    t = str(int(time.time() * 1000))
    return f"RCPT-{t[-6:]}-{int(t) % 1000:03d}"


def fmt_elapsed(start_ms: int) -> str:
    d = int(time.time() * 1000) - start_ms
    h = d // 3_600_000
    m = (d % 3_600_000) // 60_000
    s = (d % 60_000) // 1000
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}"


# =========================
# INIT DATABASE
# =========================
def init_database():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""CREATE TABLE IF NOT EXISTS users (
        id VARCHAR(50) PRIMARY KEY,
        username VARCHAR(50) UNIQUE,
        email VARCHAR(100) UNIQUE,
        password_hash VARCHAR(64),
        role VARCHAR(20),
        session_end BIGINT
    )""")

    cur.execute("""CREATE TABLE IF NOT EXISTS computers (
        id VARCHAR(50) PRIMARY KEY,
        name VARCHAR(50) UNIQUE,
        status VARCHAR(20),
        current_session_id VARCHAR(50)
    )""")

    cur.execute("""CREATE TABLE IF NOT EXISTS sessions (
        id VARCHAR(50) PRIMARY KEY,
        user_id VARCHAR(50),
        computer_id VARCHAR(50),
        start_time BIGINT,
        end_time BIGINT,
        duration INT,
        cost DECIMAL(10,2),
        status VARCHAR(20)
    )""")

    cur.execute("""CREATE TABLE IF NOT EXISTS payments (
        id VARCHAR(50) PRIMARY KEY,
        session_id VARCHAR(50),
        user_id VARCHAR(50),
        amount DECIMAL(10,2),
        method VARCHAR(20),
        timestamp BIGINT,
        receipt_no VARCHAR(50)
    )""")

    conn.commit()

    # admin
    cur.execute("SELECT COUNT(*) FROM users WHERE role='admin'")
    if cur.fetchone()[0] == 0:
        cur.execute("""INSERT INTO users VALUES (%s,%s,%s,%s,%s,%s)""",
                    ("admin-1", "admin", "admin@timenet.local",
                     hashlib.sha256(b"admin123").hexdigest(), "admin", None))
        conn.commit()

    # computers
    cur.execute("SELECT COUNT(*) FROM computers")
    if cur.fetchone()[0] == 0:
        for i in range(1, 9):
            cur.execute("""INSERT INTO computers VALUES (%s,%s,%s,%s)""",
                        (f"pc-{i}", f"PC {str(i).zfill(2)}", "available", None))
        conn.commit()

    conn.close()


# =========================
# DB CLASS
# =========================
class DB:

    @staticmethod
    def conn():
        return get_conn()

    # -------- AUTH --------
    @staticmethod
    def auth(username, password):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT id,username,email,role
            FROM users
            WHERE username=%s AND password_hash=%s
        """, (username, hashlib.sha256(password.encode()).hexdigest()))

        row = cur.fetchone()
        conn.close()

        return {"id": row[0], "username": row[1], "email": row[2], "role": row[3]} if row else None


    # -------- CREATE USER --------
    @staticmethod
    def create_user(username, email, password, role="customer"):
        conn = DB.conn()
        try:
            cur = conn.cursor()

            username = username.strip()
            email = email.strip().lower()
            hashed = hashlib.sha256(password.encode()).hexdigest()
            uid = f"user-{int(time.time()*1000)}"

            cur.execute("""
                INSERT INTO users (id, username, email, password_hash, role)
                VALUES (%s, %s, %s, %s, %s)
            """, (uid, username, email, hashed, role))

            conn.commit()

            return {"id": uid, "username": username, "email": email, "role": role}

        except Error as e:
            print("CREATE USER ERROR:", e)
            conn.rollback()
            return None

        finally:
            conn.close()


    # -------- COMPUTERS --------
    @staticmethod
    def computers():
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("SELECT id,name,status,current_session_id FROM computers")
        rows = cur.fetchall()
        conn.close()

        return [{"id": r[0], "name": r[1], "status": r[2], "current_session_id": r[3]} for r in rows]


    @staticmethod
    def set_computer(cid, status, session_id=None):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
            UPDATE computers
            SET status=%s, current_session_id=%s
            WHERE id=%s
        """, (status, session_id, cid))

        conn.commit()
        conn.close()


    @staticmethod
    def add_computer(name):
        try:
            conn = DB.conn()
            cur = conn.cursor()

            cur.execute("""
                INSERT INTO computers VALUES (%s,%s,%s,%s)
            """, (f"pc-{int(time.time()*1000)}", name, "available", None))

            conn.commit()
            conn.close()
            return True
        except Error:
            return False


    @staticmethod
    def del_computer(cid):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("DELETE FROM computers WHERE id=%s", (cid,))
        conn.commit()
        conn.close()


    # -------- SESSIONS --------
    @staticmethod
    def active_session(user_id):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT id,user_id,computer_id,start_time,end_time,duration,cost,status
            FROM sessions
            WHERE user_id=%s AND status='active'
        """, (user_id,))

        row = cur.fetchone()
        conn.close()

        if row:
            return {
                "id": row[0], "user_id": row[1], "computer_id": row[2],
                "start_time": row[3], "end_time": row[4],
                "duration": row[5], "cost": row[6], "status": row[7]
            }
        return None


    @staticmethod
    def start_session(user_id, computer_id, minutes=None):
        sid = f"sess-{int(time.time()*1000)}"
        st = int(time.time() * 1000)

        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO sessions VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (sid, user_id, computer_id, st, None, None, None, "active"))

        cur.execute("""
            UPDATE computers
            SET status='occupied', current_session_id=%s
            WHERE id=%s
        """, (sid, computer_id))

        conn.commit()
        conn.close()

        return {
            "id": sid,
            "user_id": user_id,
            "computer_id": computer_id,
            "start_time": st,
            "status": "active"
        }


    @staticmethod
    def end_session(session_id):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT start_time,computer_id
            FROM sessions
            WHERE id=%s
        """, (session_id,))

        row = cur.fetchone()
        if not row:
            conn.close()
            return None

        st, cid = row
        et = int(time.time() * 1000)
        dur, cost = calc_cost(st, et)

        cur.execute("""
            UPDATE sessions
            SET end_time=%s,duration=%s,cost=%s,status='completed'
            WHERE id=%s
        """, (et, dur, cost, session_id))

        conn.commit()
        conn.close()

        return {
            "id": session_id,
            "end_time": et,
            "duration": dur,
            "cost": cost,
            "computer_id": cid
        }


    @staticmethod
    def pay(session_id, user_id, amount, method):
        rcpt = gen_receipt()

        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO payments VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (
            f"pay-{int(time.time()*1000)}",
            session_id,
            user_id,
            amount,
            method,
            int(time.time()*1000),
            rcpt
        ))

        conn.commit()
        conn.close()

        return rcpt

    @staticmethod
    def save_session_timer(user_id, end_time):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
                    UPDATE users
                    SET session_end=%s
                    WHERE id = %s
                    """, (end_time, user_id))

        conn.commit()
        conn.close()

    @staticmethod
    def get_session_timer(user_id):
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("SELECT session_end FROM users WHERE id=%s", (user_id,))
        row = cur.fetchone()

        conn.close()
        return row[0] if row and row[0] else None

    @staticmethod
    def all_active_sessions():
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
                    SELECT id, user_id, computer_id, start_time
                    FROM sessions
                    WHERE status = 'active'
                    """)

        rows = cur.fetchall()
        conn.close()

        return [
            {
                "id": r[0],
                "user_id": r[1],
                "computer_id": r[2],
                "start_time": r[3]
            }
            for r in rows
        ]

    @staticmethod
    def all_sessions():
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
                    SELECT id,
                           user_id,
                           computer_id,
                           start_time,
                           end_time,
                           duration,
                           cost,
                           status
                    FROM sessions
                    ORDER BY start_time DESC
                    """)

        rows = cur.fetchall()
        conn.close()

        return [
            {
                "id": r[0],
                "user_id": r[1],
                "computer_id": r[2],
                "start_time": r[3],
                "end_time": r[4],
                "duration": r[5],
                "cost": r[6],
                "status": r[7],
            }
            for r in rows
        ]

    @staticmethod
    def all_payments():
        conn = DB.conn()
        cur = conn.cursor()

        cur.execute("""
                    SELECT id, session_id, user_id, amount, method, timestamp, receipt_no
                    FROM payments
                    ORDER BY timestamp DESC
                    """)

        rows = cur.fetchall()
        conn.close()

        return [
            {
                "id": r[0],
                "session_id": r[1],
                "user_id": r[2],
                "amount": float(r[3]),
                "method": r[4],
                "timestamp": r[5],
                "receipt_no": r[6],
            }
            for r in rows
        ]