"""
database/database.py
MySQL database layer for TimeNet Cafe (XAMPP MySQL)
"""

import mysql.connector
import time
import random

# ═══════════════════════════════════════════════
# DATABASE CONFIG
# ═══════════════════════════════════════════════

DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = ""
DB_NAME = "time_net_cafe"


# ═══════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════

def now_ms():
    return int(time.time() * 1000)


def generate_receipt_no():
    ts = str(int(time.time() * 1000))[-6:]
    rnd = str(random.randint(0, 999)).zfill(3)
    return f"RCPT-{ts}-{rnd}"


def generate_voucher_code():
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "".join(random.choices(chars, k=8))
    return f"TN-{code}"


def format_currency(amount):
    return f"₱{amount:,.2f}"


# ═══════════════════════════════════════════════
# MYSQL STORAGE
# ═══════════════════════════════════════════════

class Storage:

    def __init__(self):
        self.init_db()

    # ───────────────────────────────────────────
    # CONNECTION
    # ───────────────────────────────────────────

    def conn(self):
        return mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME
        )

    # ───────────────────────────────────────────
    # DATABASE SETUP
    # ───────────────────────────────────────────

    def init_db(self):

        # create database first
        temp = mysql.connector.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD
        )

        cur = temp.cursor()
        cur.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
        temp.commit()
        temp.close()

        conn = self.conn()
        cur = conn.cursor()

        # USERS
        cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id VARCHAR(100) PRIMARY KEY,
            username VARCHAR(100) UNIQUE,
            password VARCHAR(255),
            role VARCHAR(50)
        )
        """)

        # COMPUTERS
        cur.execute("""
        CREATE TABLE IF NOT EXISTS computers (
            id VARCHAR(100) PRIMARY KEY,
            name VARCHAR(100),
            status VARCHAR(50),
            currentSessionId VARCHAR(100)
        )
        """)

        # SESSIONS
        cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id VARCHAR(100) PRIMARY KEY,
            userId VARCHAR(100),
            computerId VARCHAR(100),
            startTime BIGINT,
            endTime BIGINT NULL,
            duration INT,
            cost FLOAT,
            status VARCHAR(50),
            voucherCode VARCHAR(100),
            paidUpfront BOOLEAN
        )
        """)

        # PAYMENTS
        cur.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id VARCHAR(100) PRIMARY KEY,
            sessionId VARCHAR(100),
            userId VARCHAR(100),
            amount FLOAT,
            method VARCHAR(50),
            timestamp BIGINT,
            receiptNo VARCHAR(100)
        )
        """)

        conn.commit()

        # seed admin
        cur.execute("SELECT * FROM users WHERE username='admin'")
        if not cur.fetchone():
            cur.execute("""
            INSERT INTO users (id, username, password, role)
            VALUES (%s,%s,%s,%s)
            """, (
                "admin-1",
                "admin",
                "admin123",
                "admin"
            ))

        # seed PCs
        cur.execute("SELECT COUNT(*) FROM computers")
        count = cur.fetchone()[0]

        if count == 0:
            for i in range(1, 9):
                cur.execute("""
                INSERT INTO computers
                (id, name, status, currentSessionId)
                VALUES (%s,%s,%s,%s)
                """, (
                    f"pc-{i}",
                    f"PC {str(i).zfill(2)}",
                    "available",
                    None
                ))

        conn.commit()
        conn.close()

    # ═══════════════════════════════════════════
    # USERS
    # ═══════════════════════════════════════════

    def get_users(self):

        conn = self.conn()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT * FROM users")
        data = cur.fetchall()

        conn.close()
        return data

    def save_users(self, users):

        conn = self.conn()
        cur = conn.cursor()

        cur.execute("DELETE FROM users")

        for u in users:
            cur.execute("""
            INSERT INTO users (id, username, password, role)
            VALUES (%s,%s,%s,%s)
            """, (
                u["id"],
                u["username"],
                u["password"],
                u["role"]
            ))

        conn.commit()
        conn.close()

    # ═══════════════════════════════════════════
    # COMPUTERS
    # ═══════════════════════════════════════════

    def get_computers(self):

        conn = self.conn()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT * FROM computers")
        data = cur.fetchall()

        conn.close()
        return data

    def save_computers(self, computers):

        conn = self.conn()
        cur = conn.cursor()

        cur.execute("DELETE FROM computers")

        for c in computers:
            cur.execute("""
            INSERT INTO computers
            (id, name, status, currentSessionId)
            VALUES (%s,%s,%s,%s)
            """, (
                c["id"],
                c["name"],
                c["status"],
                c["currentSessionId"]
            ))

        conn.commit()
        conn.close()

    # ═══════════════════════════════════════════
    # SESSIONS
    # ═══════════════════════════════════════════

    def get_sessions(self):

        conn = self.conn()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT * FROM sessions")
        data = cur.fetchall()

        conn.close()
        return data

    def save_sessions(self, sessions):

        conn = self.conn()
        cur = conn.cursor()

        cur.execute("DELETE FROM sessions")

        for s in sessions:
            cur.execute("""
            INSERT INTO sessions
            (id, userId, computerId, startTime,
             endTime, duration, cost, status,
             voucherCode, paidUpfront)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (
                s["id"],
                s["userId"],
                s["computerId"],
                s["startTime"],
                s.get("endTime"),
                s["duration"],
                s["cost"],
                s["status"],
                s.get("voucherCode"),
                s["paidUpfront"]
            ))

        conn.commit()
        conn.close()

    # ═══════════════════════════════════════════
    # PAYMENTS
    # ═══════════════════════════════════════════

    def get_payments(self):

        conn = self.conn()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT * FROM payments")
        data = cur.fetchall()

        conn.close()
        return data

    def save_payments(self, payments):

        conn = self.conn()
        cur = conn.cursor()

        cur.execute("DELETE FROM payments")

        for p in payments:
            cur.execute("""
            INSERT INTO payments
            (id, sessionId, userId,
             amount, method,
             timestamp, receiptNo)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            """, (
                p["id"],
                p["sessionId"],
                p["userId"],
                p["amount"],
                p["method"],
                p["timestamp"],
                p["receiptNo"]
            ))

        conn.commit()
        conn.close()


# ═══════════════════════════════════════════════
# SINGLETON
# ═══════════════════════════════════════════════

storage = Storage()