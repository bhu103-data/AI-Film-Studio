"""Synthetic end-to-end plan gate integration checks."""
import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_plan import validate
from validate_generation_gate import validate as gate_validate
from test_generation_gate import fixture,rehash

class PlanGateTests(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((ROOT/"templates/project.json").read_text())
        self.s=json.loads((ROOT/"templates/shot.json").read_text())
        self.s.update(core_action="test",prompt_en="test",start_ms=0,end_ms=5000,edit_duration_s=5)
    def test_plan_compatible(self):
        self.assertEqual(validate(self.p,[self.s]),[])
    def test_invalid_plan(self):
        self.assertTrue(validate(None,[]))
        self.assertTrue(validate(self.p,[None]))
        self.s.update(start_ms=-1,transition_overlap_ms=1,end_ms=4999)
        self.assertTrue(validate(self.p,[self.s]))
    def test_forbidden_subtitles(self):
        self.p["permissions"]["english_subtitles"]=False
        self.s["subtitle"]["candidate_text"]="Not allowed"
        self.assertTrue(validate(self.p,[self.s]))
    def test_template_blocked(self):
        self.assertTrue(gate_validate(json.loads((ROOT/"templates/generation-gate.json").read_text())))
    def test_old_qc_rejected(self):
        self.s["qc"].update(status="passed",evidence=["synthetic"])
        self.s["actual_media_path"]="synthetic"
        self.assertTrue(any("missing V10.1+" in x for x in validate(self.p,[self.s])))
    def test_exact_binding(self):
        gate=fixture()
        r=gate["request"]
        q=gate["review"]
        self.p["project_id"]="demo"
        r.update(task_id=self.s["shot_id"],operation="video",layout="single_shot",engine="higgsfield",prompt_control="explicit_payload",payload_inspected=True,live_entitlement_verified=True,exact_config_free_verified=True,use_unlim=True,use_free_gens=False,paid_fallback=False,requires_identity_reference=True,audio_required=True,aspect_ratio="16:9",references=[dict(status="locked",verified=True,asset_id="A",version="v1",source_file_id="source",recipient_media_id="recipient",transfer_receipt="receipt",recipient_verified=True,same_source_verified=True,role_supported=True,role="start_image")])
        q.update(observed_layout="single_shot",observed_aspect_ratio="16:9",observed_duration_s=5,payment_source="unlim",credits=0,job_id="synthetic-job")
        for name in ("temporal_consistency","anatomy_motion","face_continuity","audio"):
            q["checks"][name]={"status":"pass","evidence":"synthetic"}
        gate=rehash(gate)
        self.assertEqual(gate_validate(gate),[])
        self.s["qc"].update(status="passed",evidence=["synthetic"])
        self.s.update(actual_media_path="synthetic",actual_media_id="synthetic",job_id="synthetic-job",actual_media_sha256="a"*64,request_fingerprint=gate["request_fingerprint"],generation_gate_record=gate,character_asset_ids=["A"])
        self.assertEqual(validate(self.p,[self.s]),[])
        for key,val in [("actual_media_id","wrong"),("job_id","wrong"),("actual_media_sha256","b"*64),("request_fingerprint","wrong"),("character_asset_ids",["B"])]:
            with self.subTest(key=key):
                s=copy.deepcopy(self.s);s[key]=val
                self.assertTrue(validate(self.p,[s]))
if __name__=="__main__":
    unittest.main()
