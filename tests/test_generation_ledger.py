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
