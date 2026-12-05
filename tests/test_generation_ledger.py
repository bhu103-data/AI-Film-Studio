"""Local ledger regression tests using synthetic files only."""
import tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from generation_ledger import Ledger,Blocked,hash_file
from test_generation_gate import fixture,rehash
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"state.db"
        self.l=Ledger(self.path,initialize=True)
        self.l.register("demo")
        self.l.open_initial("demo","synthetic initial approval")
        self.rec=fixture();self.rec["phase"]="preflight"
    def tearDown(self):
        self.l.close();self.tmp.cleanup()
    def test_missing_and_blocked(self):
        with self.assertRaises(Blocked): Ledger(self.path.with_name("missing.db"))
        self.l.block("demo")
        with self.assertRaises(Blocked):self.l.reserve(self.rec,1)
    def test_duplicate_and_unresolved(self):
        key=self.l.reserve(self.rec,1)
        other=Ledger(self.path)
        try:
            with self.assertRaises(Blocked):other.reserve(self.rec,1)
            new=fixture();new["phase"]="preflight";new["request"]["task_id"]="cast-B"
            with self.assertRaises(Blocked):other.reserve(rehash(new),1)
            self.l.record_outcome(key,"submitted",{"evidence":"synthetic receipt","request_fingerprint":self.rec["request_fingerprint"],"media_id":"synthetic"})
            with self.assertRaises(Blocked):other.reserve(self.rec,1)
            self.assertTrue(other.reserve(rehash(new),1))
        finally:other.close()
    def test_unknown_blocks(self):
        key=self.l.reserve(self.rec,1)
        self.l.record_outcome(key,"unknown")
        self.assertEqual(self.l.db.execute("SELECT state FROM project").fetchone()[0],"blocked")
        with self.assertRaises(Blocked):self.l.reserve(self.rec,1)
    def test_wrong_receipt_and_no_implicit_reset(self):
        key=self.l.reserve(self.rec,1)
        with self.assertRaises(Blocked):
            self.l.record_outcome(key,"submitted",{"evidence":"synthetic","request_fingerprint":"wrong","media_id":"synthetic"})
        self.l.record_outcome(key,"submitted",{"evidence":"synthetic","request_fingerprint":self.rec["request_fingerprint"],"media_id":"wrong-output"})
        file=Path(self.tmp.name)/"media.bin";file.write_bytes(b"synthetic media")
        r=fixture();r["review"]["media_sha256"]=r["review"]["approved_media_sha256"]=hash_file(file)
        with self.assertRaises(Blocked): self.l.verify_review(r,file)
        self.l.block("demo")
        with self.assertRaises(Blocked): self.l.open_initial("demo","synthetic second approval")
    def probe(self):
        r=fixture();r["phase"]="preflight"
        r["request"]["asset_version"]="v2"
        r["project"].update(circuit_state="recovery_probe",recovery_authorized=True,
            changed_condition="synthetic isolated context",probe_task_id="cast-A",probe_used=False)
        return rehash(r)
    def test_reconcile_unknown_keeps_block(self):
        key=self.l.reserve(self.rec,1);self.l.record_outcome(key,"unknown")
        with self.assertRaises(Blocked):self.l.authorize_recovery(self.probe(),2,"synthetic approval")
        receipt={"provider_verified":True,"evidence":"synthetic lookup","request_fingerprint":self.rec["request_fingerprint"],"media_id":"synthetic"}
        bad=dict(receipt,request_fingerprint="wrong")
        with self.assertRaises(Blocked):self.l.reconcile(key,"submitted",bad,2)
        self.assertEqual(self.l.reconcile(key,"submitted",receipt,2),3)
        self.assertEqual(self.l._state("demo"),("blocked",3))
        with self.assertRaises(Blocked):self.l.reserve(self.rec,3)
    def test_recovery_exact_one_probe(self):
        self.l.block("demo","synthetic P0")
        probe=self.probe()
        rev=self.l.authorize_recovery(probe,2,"synthetic explicit approval")
        self.assertEqual(rev,3)
        bad=self.probe();bad["request"]["objective"]="wrong prompt"
        with self.assertRaises(Blocked):self.l.reserve(rehash(bad),rev)
        key=self.l.reserve(probe,rev)
        with self.assertRaises(Blocked):self.l.reserve(probe,rev)
        self.l.record_outcome(key,"submitted",{"evidence":"synthetic receipt","request_fingerprint":probe["request_fingerprint"],"media_id":"synthetic"})
        with self.assertRaises(Blocked):self.l.reserve(probe,rev)
        file=Path(self.tmp.name)/"probe.bin";file.write_bytes(b"synthetic")
        probe["phase"]="review";probe["project"]["probe_used"]=True
        q=probe["review"];q["media_sha256"]=q["approved_media_sha256"]=hash_file(file)
        with self.assertRaises(Blocked):self.l.finish_recovery(probe,file,rev,"")
        q["user_approved"]=False
        with self.assertRaises(Blocked):self.l.finish_recovery(probe,file,rev,"synthetic clearance")
        q["user_approved"]=True
        self.assertEqual(self.l.finish_recovery(probe,file,rev,"synthetic clearance"),4)
        self.assertEqual(self.l._state("demo"),("open",4))
        with self.assertRaises(Blocked):self.l.finish_recovery(probe,file,rev,"synthetic clearance")
    def test_failed_probe_remains_blocked(self):
        self.l.block("demo","synthetic P0")
        probe=self.probe();rev=self.l.authorize_recovery(probe,2,"synthetic approval")
        key=self.l.reserve(probe,rev)
        self.l.record_outcome(key,"rejected",{"evidence":"synthetic definitive rejection","request_fingerprint":probe["request_fingerprint"]})
        self.assertEqual(self.l._state("demo"),("blocked",4))
    def test_handoff_byte_binding(self):
        key=self.l.reserve(self.rec,1)
        self.l.record_outcome(key,"submitted",{"evidence":"synthetic receipt","request_fingerprint":self.rec["request_fingerprint"],"media_id":"synthetic"})
        source=Path(self.tmp.name)/"source.bin";source.write_bytes(b"synthetic media")
        dest=Path(self.tmp.name)/"recipient.bin";dest.write_bytes(source.read_bytes())
        review=fixture();review["phase"]="handoff";q=review["review"]
        q["media_sha256"]=q["approved_media_sha256"]=hash_file(source)
        q.update(same_source_verified=True,recipient_verified=True,recipient_media_id="synthetic-recipient",
                 transfer_receipt="synthetic receipt",transferred_source_sha256=q["media_sha256"])
        self.assertTrue(self.l.verify_handoff_bytes(review,source,dest))
        dest.write_bytes(b"wrong media")
        with self.assertRaises(Blocked):self.l.verify_handoff_bytes(review,source,dest)
    def test_actual_bytes(self):
        key=self.l.reserve(self.rec,1)
        self.l.record_outcome(key,"submitted",{"evidence":"synthetic receipt","request_fingerprint":self.rec["request_fingerprint"],"media_id":"synthetic"})
        file=Path(self.tmp.name)/"media.bin";file.write_bytes(b"synthetic media")
        review=fixture();q=review["review"]
        q["media_sha256"]=q["approved_media_sha256"]=hash_file(file)
        self.assertTrue(self.l.verify_review(review,file))
        file.write_bytes(b"changed")
        with self.assertRaises(Blocked):self.l.verify_review(review,file)
if __name__=="__main__":unittest.main()
