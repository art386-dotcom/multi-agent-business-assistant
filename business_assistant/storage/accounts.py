"""Optional local profiles: password hashes, never plaintext storage.

Not SSO/RBAC; the local machine operator remains trusted.
"""

import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager


class Profiles:
    def __init__(self, path):
        self.path = path
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS profiles(
                       username TEXT PRIMARY KEY, owner TEXT UNIQUE NOT NULL,
                       salt BLOB NOT NULL, verifier BLOB NOT NULL,
                       attempts INTEGER NOT NULL DEFAULT 0, blocked REAL NOT NULL DEFAULT 0)""")

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _hash(password, salt):
        return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024)

    @staticmethod
    def _valid(name, password):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{3,32}", name) or not 12 <= len(password) <= 128:
            raise ValueError("사용자 별칭 3~32자, 비밀번호 12~128자 필요")
        return name.casefold()

    def register(self, name, password):
        name = self._valid(name, password)
        salt = secrets.token_bytes(16)
        owner = "profile-" + secrets.token_hex(24)
        v = self._hash(password, salt)
        with self._db() as db:
            try:
                db.execute("INSERT INTO profiles(username,owner,salt,verifier) VALUES(?,?,?,?)", (name, owner, salt, v))
            except sqlite3.IntegrityError:
                raise ValueError("프로필 생성 불가") from None
        return owner

    def login(self, name, password):
        name = self._valid(name, password)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT owner,salt,verifier,attempts,blocked FROM profiles WHERE username=?", (name,)
            ).fetchone()
            if row is None:
                self._hash(password, b"\0" * 16)
                return None
            owner, salt, v, attempts, blocked = row
            if blocked > time.time():
                return None
            if hmac.compare_digest(v, self._hash(password, salt)):
                db.execute("UPDATE profiles SET attempts=0,blocked=0 WHERE username=?", (name,))
                return owner
            attempts += 1
            db.execute(
                "UPDATE profiles SET attempts=?,blocked=? WHERE username=?",
                (0 if attempts >= 5 else attempts, time.time() + 30 if attempts >= 5 else 0, name),
            )
            return None
