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
            CREATE TABLE IF NOT EXISTS recovery(project TEXT NOT NULL, revision INTEGER NOT NULL,
                task TEXT NOT NULL, version TEXT NOT NULL, fp TEXT NOT NULL,
                approval TEXT NOT NULL, state TEXT NOT NULL, review_hash TEXT,
                PRIMARY KEY(project,revision), FOREIGN KEY(project) REFERENCES project(id));
            CREATE TABLE IF NOT EXISTS event(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                project TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            """)
        # Old ledgers require an explicit schema migration via initialize=True on the
        # same authorized database; this never resets existing project/attempt rows.
        tables={row[0] for row in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"project","attempt","recovery","event"}.issubset(tables):
            self.db.close()
            raise Blocked("ledger schema incomplete; migrate the same authoritative database")
    def _event(self,project,kind,detail):
        self.db.execute("INSERT INTO event(project,kind,detail) VALUES (?,?,?)",
                        (project,kind,json.dumps(detail,ensure_ascii=False,sort_keys=True)))
    def _state(self,project):
        row=self.db.execute("SELECT state,revision FROM project WHERE id=?",(project,)).fetchone()
        if not row:
            raise Blocked("unknown project")
        return row
    def _pending(self,project):
        return self.db.execute("SELECT 1 FROM attempt WHERE project=? AND state IN ('reserved','unknown')",(project,)).fetchone()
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
            self._event(project,"initial_activation",{"approval":approval_evidence})
        self._tx(op)
    def block(self,project,reason="manual stop"):
        def op():
            cur=self.db.execute("UPDATE project SET state='blocked',revision=revision+1 WHERE id=?",(project,))
            if cur.rowcount!=1:
                raise Blocked("unknown project")
            self.db.execute("UPDATE recovery SET state='aborted' WHERE project=? AND state IN ('authorized','reserved','submitted')",(project,))
            self._event(project,"blocked",{"reason":reason})
        self._tx(op)
    def authorize_recovery(self,record,expected_revision,approval_evidence):
        """Authorize one exact changed-condition probe. Does not dispatch it."""
        if record.get("phase")!="preflight" or validate(record):
            raise Blocked("invalid recovery card")
        p=record["project"];r=record["request"];project=r["project_id"]
        if p.get("circuit_state")!="recovery_probe" or p.get("probe_used") is not False:
            raise Blocked("one fresh recovery probe required")
        if not isinstance(approval_evidence,str) or not approval_evidence.strip():
            raise Blocked("explicit recovery approval evidence required")
        def op():
            if self._state(project)!=("blocked",expected_revision) or expected_revision<=0:
                raise Blocked("incident revision stale or initial project")
            if self._pending(project):
                raise Blocked("reconcile unresolved submissions before recovery")
            key=(project,r["task_id"],r["asset_version"])
            if self.db.execute("SELECT 1 FROM attempt WHERE project=? AND task=? AND version=?",key).fetchone():
                raise Blocked("probe must have a new approved version")
            rev=expected_revision+1
            self.db.execute("INSERT INTO recovery VALUES (?,?,?,?,?,?,'authorized',NULL)",
                            (project,rev,r["task_id"],r["asset_version"],fingerprint(r),approval_evidence))
            self.db.execute("UPDATE project SET state='recovery_probe',revision=? WHERE id=?",(rev,project))
            self._event(project,"recovery_authorized",{"revision":rev,"approval":approval_evidence,"changed_condition":p["changed_condition"],"fingerprint":fingerprint(r)})
            return rev
        return self._tx(op)
    def reserve(self,record,expected_revision):
        if record.get("phase")!="preflight" or validate(record):
            raise Blocked("invalid preflight")
        r=record["request"];p=r["project_id"];key=(p,r["task_id"],r["asset_version"])
        def op():
            state=self.db.execute("SELECT state,revision FROM project WHERE id=?",(p,)).fetchone()
            if state not in (("open",expected_revision),("recovery_probe",expected_revision)) or state[0]!=record["project"]["circuit_state"]:
                raise Blocked("authoritative state blocked or stale")
            probe=state[0]=="recovery_probe"
            if probe:
                expected=self.db.execute("SELECT task,version,fp,state FROM recovery WHERE project=? AND revision=?",(p,expected_revision)).fetchone()
                if expected!=(r["task_id"],r["asset_version"],fingerprint(r),"authorized"):
                    raise Blocked("recovery probe not authorized or already used")
            if self.db.execute("SELECT 1 FROM attempt WHERE project=? AND state IN ('reserved','unknown')",(p,)).fetchone():
                raise Blocked("another submission outcome unresolved")
            if self.db.execute("SELECT 1 FROM attempt WHERE project=? AND task=? AND version=?",key).fetchone():
                raise Blocked("attempt already reserved; reconcile instead of retry")
            self.db.execute("INSERT INTO attempt VALUES (?,?,?,?,?,'reserved',NULL)",(*key,fingerprint(r),json.dumps(r,ensure_ascii=False,sort_keys=True)))
            if probe:
                self.db.execute("UPDATE recovery SET state='reserved' WHERE project=? AND revision=?",(p,expected_revision))
            self._event(p,"reserved",{"task":r["task_id"],"version":r["asset_version"],"fingerprint":fingerprint(r),"revision":expected_revision})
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
            project=key[0]
            state,rev=self._state(project)
            if state=="recovery_probe":
                self.db.execute("UPDATE recovery SET state=? WHERE project=? AND revision=? AND task=? AND version=? AND state='reserved'",
                                ("submitted" if status=="submitted" else "aborted",project,rev,key[1],key[2]))
            if status=="unknown" or (state=="recovery_probe" and status=="rejected"):
                self.db.execute("UPDATE project SET state='blocked',revision=revision+1 WHERE id=?",(project,))
            self._event(project,"outcome",{"task":key[1],"version":key[2],"status":status})
        self._tx(op)
    def reconcile(self,key,status,receipt,expected_revision):
        """Read-verified definitive provider result only. Never unlocks the project."""
        if status not in ("submitted","rejected") or not isinstance(receipt,dict) or receipt.get("provider_verified") is not True or not isinstance(receipt.get("evidence"),str) or not receipt["evidence"].strip():
            raise Blocked("definitive provider reconciliation evidence required")
        def op():
            project=key[0]
            if self._state(project)!=("blocked",expected_revision):
                raise Blocked("reconciliation requires current blocked revision")
            row=self.db.execute("SELECT fp,card,state FROM attempt WHERE project=? AND task=? AND version=?",key).fetchone()
            if not row or row[2] not in ("unknown","reserved") or receipt.get("request_fingerprint")!=row[0]:
                raise Blocked("receipt not bound to unresolved attempt")
            card=json.loads(row[1])
            field="job_id" if card["engine"]=="higgsfield" else "media_id"
            if status=="submitted" and (not isinstance(receipt.get(field),str) or not receipt[field].strip()):
                raise Blocked("missing reconciled provider ID")
            self.db.execute("UPDATE attempt SET state=?,receipt=? WHERE project=? AND task=? AND version=?",(status,json.dumps(receipt),*key))
            self.db.execute("UPDATE project SET revision=revision+1 WHERE id=?",(project,))
            self._event(project,"reconciled",{"task":key[1],"version":key[2],"status":status,"evidence":receipt["evidence"]})
            return expected_revision+1
        return self._tx(op)
    def finish_recovery(self,record,media_path,expected_revision,clearance_evidence):
        """Clear only after the exact submitted probe has passed real-media review.
        Host must establish the truth of approval and inspection evidence separately.
        """
        if record.get("phase")!="review" or record.get("project",{}).get("circuit_state")!="recovery_probe" or validate(record):
            raise Blocked("valid used-probe review required")
        if not isinstance(clearance_evidence,str) or not clearance_evidence.strip():
            raise Blocked("explicit recovery clearance required")
        r=record["request"];q=record["review"];project=r["project_id"]
        if q.get("user_approved") is not True or not q.get("approval_record") or q.get("approved_media_id")!=q.get("media_id") or q.get("approved_media_sha256")!=q.get("media_sha256") or q.get("approved_request_fingerprint")!=fingerprint(r):
            raise Blocked("exact probe media approval required")
        def op():
            if self._state(project)!=("recovery_probe",expected_revision) or self._pending(project):
                raise Blocked("probe state stale or unresolved")
            row=self.db.execute("SELECT task,version,fp,state FROM recovery WHERE project=? AND revision=?",(project,expected_revision)).fetchone()
            if row!=(r["task_id"],r["asset_version"],fingerprint(r),"submitted"):
                raise Blocked("review is not the authorized probe")
            self.verify_review(record,media_path)
            self.db.execute("UPDATE recovery SET state='passed',review_hash=? WHERE project=? AND revision=?",(q["media_sha256"],project,expected_revision))
            self.db.execute("UPDATE project SET state='open',revision=revision+1 WHERE id=?",(project,))
            self._event(project,"recovery_passed",{"approval":clearance_evidence,"media_id":q["media_id"],"sha256":q["media_sha256"]})
            return expected_revision+1
        return self._tx(op)
    def verify_handoff_bytes(self,record,source_path,recipient_path):
        """Check byte-exact handoff for a downloaded recipient file; no remote upload is performed."""
        if record.get("phase")!="handoff":
            raise Blocked("handoff phase required")
        self.verify_review(record,source_path)
        if hash_file(recipient_path)!=record["review"]["media_sha256"]:
            raise Blocked("recipient file differs from approved source bytes")
        return True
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
