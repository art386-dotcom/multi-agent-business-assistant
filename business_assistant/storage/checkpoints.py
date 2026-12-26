"""Synchronous SQLite checkpoint saver for this lab's fixed, local LangGraph.

Full snapshots rather than deduplicated channel blobs. No pickle fallback.
The database is trusted local application storage, not an import format.
"""

import sqlite3
from contextlib import contextmanager

from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    CheckpointTuple,
    get_checkpoint_metadata,
)


class SQLiteLabSaver(BaseCheckpointSaver):
    def __init__(self, path):
        super().__init__()
        self.path = path
        with self._conn() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS cp (
                thread TEXT, ns TEXT, id TEXT, parent TEXT,
                ctype TEXT, data BLOB, mtype TEXT, meta BLOB,
                PRIMARY KEY(thread,ns,id));
            CREATE TABLE IF NOT EXISTS writes (
                thread TEXT, ns TEXT, id TEXT, task TEXT, idx INTEGER,
                channel TEXT, type TEXT, value BLOB,
                PRIMARY KEY(thread,ns,id,task,idx));
            """)

    @contextmanager
    def _conn(self):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _parts(config):
        c = config["configurable"]
        return c["thread_id"], c.get("checkpoint_ns", ""), c.get("checkpoint_id")

    @staticmethod
    def _config(thread, ns, id_):
        return {"configurable": {"thread_id": thread, "checkpoint_ns": ns, "checkpoint_id": id_}}

    def _tuple(self, db, row):
        thread, ns, id_, parent, ct, data, mt, meta = row
        pending = [
            (task, channel, self.serde.loads_typed((typ, value)))
            for task, channel, typ, value in db.execute(
                "SELECT task,channel,type,value FROM writes WHERE thread=? AND ns=? AND id=? ORDER BY task,idx",
                (thread, ns, id_),
            )
        ]
        return CheckpointTuple(
            self._config(thread, ns, id_),
            self.serde.loads_typed((ct, data)),
            self.serde.loads_typed((mt, meta)),
            self._config(thread, ns, parent) if parent else None,
            pending,
        )

    def get_tuple(self, config):
        thread, ns, id_ = self._parts(config)
        with self._conn() as db:
            query = "SELECT * FROM cp WHERE thread=? AND ns=?"
            params = [thread, ns]
            if id_:
                query += " AND id=?"
                params.append(id_)
            row = db.execute(query + " ORDER BY id DESC LIMIT 1", params).fetchone()
            return self._tuple(db, row) if row else None

    def put(self, config, checkpoint, metadata, new_versions):
        thread, ns, parent = self._parts(config)
        id_ = checkpoint["id"]
        ct, data = self.serde.dumps_typed(checkpoint)
        mt, meta = self.serde.dumps_typed(get_checkpoint_metadata(config, metadata))
        with self._conn() as db:
            db.execute(
                "INSERT OR REPLACE INTO cp VALUES(?,?,?,?,?,?,?,?)",
                (thread, ns, id_, parent, ct, data, mt, meta),
            )
        return self._config(thread, ns, id_)

    def put_writes(self, config, writes, task_id, task_path=""):
        thread, ns, id_ = self._parts(config)
        with self._conn() as db:
            for i, (channel, value) in enumerate(writes):
                idx = WRITES_IDX_MAP.get(channel, i)
                typ, blob = self.serde.dumps_typed(value)
                verb = "REPLACE" if idx < 0 else "IGNORE"
                db.execute(
                    f"INSERT OR {verb} INTO writes VALUES(?,?,?,?,?,?,?,?)",
                    (thread, ns, id_, task_id, idx, channel, typ, blob),
                )

    def list(self, config, *, filter=None, before=None, limit=None):
        query, params = "SELECT * FROM cp WHERE 1=1", []
        if config:
            thread, ns, id_ = self._parts(config)
            query += " AND thread=? AND ns=?"
            params.extend((thread, ns))
            if id_:
                query += " AND id=?"
                params.append(id_)
        if before:
            query += " AND id<?"
            params.append(self._parts(before)[2])
        if limit is not None and limit <= 0:
            return
        with self._conn() as db:
            count = 0
            for row in db.execute(query + " ORDER BY id DESC", params):
                item = self._tuple(db, row)
                if filter and any(item.metadata.get(k) != v for k, v in filter.items()):
                    continue
                yield item
                count += 1
                if limit is not None and count >= limit:
                    break

    def delete_thread(self, thread_id):
        with self._conn() as db:
            db.execute("DELETE FROM writes WHERE thread=?", (thread_id,))
            db.execute("DELETE FROM cp WHERE thread=?", (thread_id,))
