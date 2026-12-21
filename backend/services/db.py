"""Tiny SQLite layer: university accounts (with encrypted wallet keys) and an issuing log."""
import base64
import hashlib
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from cryptography.fernet import Fernet

SCHEMA = """
CREATE TABLE IF NOT EXISTS universities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    wallet_address TEXT NOT NULL UNIQUE,
    encrypted_key TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS issued (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_hash TEXT NOT NULL UNIQUE,
    wallet_address TEXT NOT NULL,
    student_name TEXT NOT NULL,
    degree TEXT NOT NULL,
    graduation_year INTEGER NOT NULL,
    tx_hash TEXT NOT NULL,
    metadata_cid TEXT NOT NULL,
    pdf_cid TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
"""


class Database:
    def __init__(self, path: str, secret: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Any passphrase works: derive a valid Fernet key from it.
        key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
        self._fernet = Fernet(key)
        with self._conn() as c:
            c.executescript(SCHEMA)
            if "student_email" not in [r[1] for r in c.execute("PRAGMA table_info(issued)")]:
                c.execute("ALTER TABLE issued ADD COLUMN student_email TEXT NOT NULL DEFAULT ''")
            c.execute("CREATE TABLE IF NOT EXISTS students (email TEXT PRIMARY KEY, name TEXT NOT NULL, password_hash TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS verification_counts (document_hash TEXT PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0)")

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ── key handling (private keys only ever exist decrypted in memory) ──
    def encrypt_key(self, private_key: str) -> str:
        return self._fernet.encrypt(private_key.encode()).decode()

    def decrypt_key(self, token: str) -> str:
        return self._fernet.decrypt(token.encode()).decode()

    # ── universities ──
    def create_university(self, name, email, password_hash, wallet, private_key):
        with self._conn() as c:
            c.execute(
                "INSERT INTO universities (name,email,password_hash,wallet_address,encrypted_key)"
                " VALUES (?,?,?,?,?)",
                (name, email.lower(), password_hash, wallet, self.encrypt_key(private_key)),
            )

    def university_by_email(self, email):
        with self._conn() as c:
            return c.execute("SELECT * FROM universities WHERE email=?", (email.lower(),)).fetchone()

    def university_by_wallet(self, wallet):
        with self._conn() as c:
            return c.execute(
                "SELECT * FROM universities WHERE lower(wallet_address)=lower(?)", (wallet,)
            ).fetchone()

    # ── issued log ──
    def record_issue(self, **row):
        row.setdefault("student_email", "")
        with self._conn() as c:
            c.execute(
                "INSERT INTO issued (document_hash,wallet_address,student_name,degree,graduation_year,"
                "tx_hash,metadata_cid,pdf_cid,student_email) VALUES (:document_hash,:wallet_address,:student_name,"
                ":degree,:graduation_year,:tx_hash,:metadata_cid,:pdf_cid,:student_email)",
                row,
            )

    def issued_by(self, wallet, limit=100):
        with self._conn() as c:
            return c.execute(
                "SELECT * FROM issued WHERE lower(wallet_address)=lower(?) ORDER BY id DESC LIMIT ?",
                (wallet, limit),
            ).fetchall()
