#!/usr/bin/env python3
"""Local transactional submission ledger. Requires one authoritative shared SQLite file.
Does not send requests, certify provider responses, or control disconnected workers.
"""
import hashlib
import json
import sqlite3
from pathlib import Path
from validate_generation_gate import validate, fingerprint

class Blocked(RuntimeError):
    pass

def hash_file(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

class Ledger:
    def __init__(self,path,initialize=False):
        path=Path(path)
        if not initialize and not path.is_file():
            raise Blocked("authoritative ledger missing")
        self.db=sqlite3.connect(str(path),timeout=5,isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        if initialize:
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS project(id TEXT PRIMARY KEY, state TEXT NOT NULL, revision INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS attempt(project TEXT NOT NULL, task TEXT NOT NULL, version TEXT NOT NULL,
                fp TEXT NOT NULL, card TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT,
                PRIMARY KEY(project,task,version), FOREIGN KEY(project) REFERENCES project(id));
            """)
    def close(self):
        self.db.close()
    def _tx(self,fn):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result=fn()
            self.db.execute("COMMIT")
            return result
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
    def register(self,project):
        # New projects start blocked; never overwrite an existing state.
        self.db.execute("INSERT INTO project VALUES (?, 'blocked', 0)",(project,))
    def open_initial(self,project,approval_evidence):
        """Initial activation only; cannot clear a later incident."""
        if not isinstance(approval_evidence,str) or not approval_evidence.strip():
            raise Blocked("explicit initial authorization required")
        def op():
            if self.db.execute("SELECT 1 FROM attempt WHERE project=?",(project,)).fetchone():
                raise Blocked("not a new project")
            cur=self.db.execute("UPDATE project SET state='open',revision=1 WHERE id=? AND state='blocked' AND revision=0",(project,))
            if cur.rowcount!=1:
                raise Blocked("initial activation unavailable")
        self._tx(op)
    def block(self,project):
        def op():
            cur=self.db.execute("UPDATE project SET state='blocked',revision=revision+1 WHERE id=?",(project,))
            if cur.rowcount!=1:
                raise Blocked("unknown project")
        self._tx(op)
    def reserve(self,record,expected_revision):
        if record.get("phase")!="preflight" or validate(record):
            raise Blocked("invalid preflight")
        r=record["request"];p=r["project_id"];key=(p,r["task_id"],r["asset_version"])
        def op():
            state=self.db.execute("SELECT state,revision FROM project WHERE id=?",(p,)).fetchone()
            if state!=("open",expected_revision) or record["project"]["circuit_state"]!="open":
                raise Blocked("authoritative state blocked or stale")
            if self.db.execute("SELECT 1 FROM attempt WHERE project=? AND state IN ('reserved','unknown')",(p,)).fetchone():
                raise Blocked("another submission outcome unresolved")
            if self.db.execute("SELECT 1 FROM attempt WHERE project=? AND task=? AND version=?",key).fetchone():
                raise Blocked("attempt already reserved; reconcile instead of retry")
            self.db.execute("INSERT INTO attempt VALUES (?,?,?,?,?,'reserved',NULL)",(*key,fingerprint(r),json.dumps(r,ensure_ascii=False,sort_keys=True)))
            return key
        return self._tx(op)
    def record_outcome(self,key,status,receipt=None):
        if status not in ("submitted","unknown","rejected"):
            raise Blocked("invalid submission outcome")
        if status!="unknown" and (not isinstance(receipt,dict) or not isinstance(receipt.get("evidence"),str) or not receipt["evidence"].strip()):
            raise Blocked("provider receipt required")
        def op():
            row=self.db.execute("SELECT fp,card FROM attempt WHERE project=? AND task=? AND version=? AND state='reserved'",key).fetchone()
            if not row:
                raise Blocked("missing reservation")
            if status!="unknown" and receipt.get("request_fingerprint")!=row[0]:
                raise Blocked("receipt tied to different request")
            if status=="submitted":
                card=json.loads(row[1])
                field="job_id" if card["engine"]=="higgsfield" else "media_id"
                if not isinstance(receipt.get(field),str) or not receipt[field].strip():
                    raise Blocked("missing provider result ID")
            cur=self.db.execute("UPDATE attempt SET state=?,receipt=? WHERE project=? AND task=? AND version=? AND state='reserved'",(status,json.dumps(receipt) if receipt is not None else None,*key))
            if cur.rowcount!=1:
                raise Blocked("reservation missing or already recorded")
            if status=="unknown":
                self.db.execute("UPDATE project SET state='blocked',revision=revision+1 WHERE id=?",(key[0],))
        self._tx(op)
    def verify_review(self,record,media_path):
        if record.get("phase") not in ("review","lock","handoff") or validate(record):
            raise Blocked("invalid review")
        r=record["request"];q=record["review"];key=(r["project_id"],r["task_id"],r["asset_version"])
        row=self.db.execute("SELECT fp,state,receipt FROM attempt WHERE project=? AND task=? AND version=?",key).fetchone()
        if not row or row[:2]!=(fingerprint(r),"submitted"):
            raise Blocked("review not bound to recorded submission")
        receipt=json.loads(row[2])
        field="job_id" if r["engine"]=="higgsfield" else "media_id"
        if q.get(field)!=receipt.get(field):
            raise Blocked("review not bound to provider result")
        if record["phase"] in ("lock","handoff") and self.db.execute("SELECT state FROM project WHERE id=?",(key[0],)).fetchone()!=("open",):
            raise Blocked("current authoritative project blocked")
        if hash_file(media_path)!=q["media_sha256"]:
            raise Blocked("actual source bytes mismatch")
        return True
