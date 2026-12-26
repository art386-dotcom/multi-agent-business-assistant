"""Single-user local journal; session ownership is not enterprise authentication."""

import json
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from business_assistant.security.policy import POLICY_VERSION, digest


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,owner TEXT NOT NULL,
                       scenario TEXT NOT NULL,status TEXT NOT NULL,request TEXT NOT NULL,
                       report TEXT,events TEXT NOT NULL DEFAULT '[]',action_hash TEXT,
                       nonce TEXT,expires REAL,decision TEXT)""")

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    @contextmanager
    def execution_guard(self):
        """Process-released SQLite lock; one active workflow per local workspace."""
        guard = sqlite3.connect(self.path.with_suffix(".guard.sqlite"), timeout=0)
        try:
            try:
                guard.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError:
                raise PermissionError("다른 로컬 실행이 진행 중") from None
            yield
        finally:
            guard.close()

    def create(self, request):
        run_id = uuid.uuid4().hex
        with self.conn() as c:
            c.execute(
                "INSERT INTO runs(id,owner,scenario,status,request) VALUES(?,?,?,?,?)",
                (run_id, request.owner, request.scenario_id, "PENDING", request.model_dump_json()),
            )
        return run_id

    def get(self, run_id, owner):
        with self.conn() as c:
            row = c.execute("SELECT * FROM runs WHERE id=? AND owner=?", (run_id, owner)).fetchone()
        if row is None:
            raise PermissionError("실행 기록 없음 또는 권한 없음")
        return dict(row)

    def list(self, owner):
        with self.conn() as c:
            return [
                dict(r)
                for r in c.execute("SELECT id,scenario,status FROM runs WHERE owner=? ORDER BY rowid DESC", (owner,))
            ]

    def claim(self, run_id, owner):
        with self.conn() as c:
            n = c.execute(
                "UPDATE runs SET status='RUNNING' WHERE id=? AND owner=? AND status IN ('PENDING','PAUSED')",
                (run_id, owner),
            ).rowcount
            if n != 1:
                raise PermissionError("이미 시작되었거나 취소된 실행")

    def pause(self, run_id, owner, events):
        with self.conn() as c:
            n = c.execute(
                "UPDATE runs SET status='PAUSED',events=? WHERE id=? AND owner=? AND status='RUNNING'",
                (json.dumps(events, ensure_ascii=False), run_id, owner),
            ).rowcount
            if n != 1:
                raise PermissionError("실행 상태 변경됨")

    def fail(self, run_id, owner, code):
        with self.conn() as c:
            c.execute(
                "UPDATE runs SET status='FAILED',decision=? WHERE id=? AND owner=? AND status='RUNNING'",
                (code, run_id, owner),
            )

    def save(self, run_id, owner, result):
        with self.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM runs WHERE id=? AND owner=?", (run_id, owner)).fetchone()
            if row is None or row["status"] != "RUNNING":
                raise PermissionError("실행 상태 변경됨")
            report = result.get("report")
            events = json.dumps(result["events"], ensure_ascii=False)
            if result.get("error") or not report:
                c.execute(
                    "UPDATE runs SET status='FAILED',events=?,decision=? WHERE id=?",
                    (events, result.get("error", "no_report"), run_id),
                )
                return
            nonce = secrets.token_urlsafe(24)
            expiry = time.time() + 1800
            action = digest(
                {
                    "id": run_id,
                    "owner": owner,
                    "report": report,
                    "nonce": nonce,
                    "expires": expiry,
                    "policy": POLICY_VERSION,
                    "tool": "export_local",
                }
            )
            c.execute(
                "UPDATE runs SET status='AWAITING_APPROVAL',report=?,events=?,nonce=?,expires=?,action_hash=? WHERE id=?",
                (json.dumps(report, ensure_ascii=False), events, nonce, expiry, action, run_id),
            )

    def decide(self, run_id, owner, action_hash, decision):
        if decision not in {"approve", "reject"}:
            raise ValueError("유효하지 않은 결정")
        with self.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM runs WHERE id=? AND owner=?", (run_id, owner)).fetchone()
            if row is None or row["status"] != "AWAITING_APPROVAL" or row["expires"] < time.time():
                raise PermissionError("승인 불가 또는 만료")
            expected = digest(
                {
                    "id": run_id,
                    "owner": owner,
                    "report": json.loads(row["report"]),
                    "nonce": row["nonce"],
                    "expires": row["expires"],
                    "policy": POLICY_VERSION,
                    "tool": "export_local",
                }
            )
            if not secrets.compare_digest(expected, action_hash) or not secrets.compare_digest(
                expected, row["action_hash"]
            ):
                raise PermissionError("승인 대상 변경")
            c.execute(
                "UPDATE runs SET status=?,decision=? WHERE id=?",
                ("COMPLETED" if decision == "approve" else "REJECTED", decision, run_id),
            )

    def cancel(self, run_id, owner):
        with self.conn() as c:
            n = c.execute(
                "UPDATE runs SET status='CANCELLED',nonce=NULL WHERE id=? AND owner=? AND status IN ('PENDING','PAUSED','RUNNING','AWAITING_APPROVAL')",
                (run_id, owner),
            ).rowcount
            if n != 1:
                raise PermissionError("취소 불가")

    def recover(self, run_id, owner):
        # Refuse recovery while an active process holds the guard.
        with self.execution_guard(), self.conn() as c:
            n = c.execute(
                "UPDATE runs SET status='PENDING',report=NULL,events='[]',nonce=NULL,action_hash=NULL WHERE id=? AND owner=? AND status='RUNNING'",
                (run_id, owner),
            ).rowcount
            if n != 1:
                raise PermissionError("복구 불가")

    def approved_report(self, run_id, owner):
        row = self.get(run_id, owner)
        if row["status"] != "COMPLETED" or row["decision"] != "approve":
            raise PermissionError("승인된 결과만 다운로드 가능")
        report = json.loads(row["report"])
        expected = digest(
            {
                "id": run_id,
                "owner": owner,
                "report": report,
                "nonce": row["nonce"],
                "expires": row["expires"],
                "policy": POLICY_VERSION,
                "tool": "export_local",
            }
        )
        if not secrets.compare_digest(expected, row["action_hash"] or ""):
            raise PermissionError("승인 이후 결과가 변경됨")
        return report
