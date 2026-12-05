"""Synthetic regression cases: no media generation, account calls, or real approvals."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from validate_generation_gate import validate,fingerprint

def fixture():
    p=dict(project_id="demo",ordinary_credit_cap=0,allow_paid_fallback=False,
           circuit_state="open",unknown_submission=False,retry_count=0,native_images_authorized=True)
    r=dict(project_id="demo",task_id="cast-A",asset_version="v1",operation="image",
           output_count=1,subject_ids=["A"],subject_count=1,layout="single_cast",
           framing="full_body",aspect_ratio="2:3",objective="one casting portrait",
           locked_attributes={"A":{"hair":"waves","wardrobe":"fixed coat"}},allowed_changes=[],allowed_text=[],
           forbidden_elements=["collage","logo"],engine="chatgpt_native",no_additional_payment_verified=True,
           prompt_control="isolated_native",dedicated_context_verified=True,payload_inspected=False,
           references=[],photorealism_required=True,product_present=False,audio_required=False,requires_identity_reference=False)
    checks={k:{"status":"pass","evidence":"synthetic fixture evidence"} for k in
            ("identity","count","layout","framing","locked_attributes","allowed_changes",
             "forbidden_content","text","style","hands","feet","realism")}
    q=dict(media_inspected=True,media_id="synthetic",reviewer="fixture",
           observed_subject_ids=["A"],observed_subject_count=1,observed_layout="single_cast",
           observed_framing="full_body",observed_aspect_ratio="2:3",media_sha256="a"*64,hard_failures=[],quarantined=False,checks=checks,
           user_approved=True,approval_record="synthetic fixture approval",approved_media_id="synthetic",approved_media_sha256="a"*64)
    rec=dict(project=p,request=r,phase="lock",review=q)
    return rehash(rec)

def rehash(rec):
    rec["request_fingerprint"]=fingerprint(rec["request"])
    rec["review"]["request_fingerprint"]=rec["request_fingerprint"]
    rec["review"]["approved_request_fingerprint"]=rec["request_fingerprint"]
    return rec

class GateTests(unittest.TestCase):
    def test_good_record(self):
        self.assertEqual(validate(fixture()),[])
    def test_reject_cases(self):
        cases=[
            ("wrong subject",lambda x:x["review"].update(observed_subject_ids=["B"])),
            ("six-person collage",lambda x:x["review"].update(observed_subject_count=6,observed_layout="collage")),
            ("incorrect framing",lambda x:x["review"].update(observed_framing="closeup")),
            ("wrong hair/clothes",lambda x:x["review"]["checks"]["locked_attributes"].update(status="fail")),
            ("wrong logo or text",lambda x:x["review"]["checks"]["text"].update(status="fail")),
            ("missing realism evidence",lambda x:x["review"]["checks"]["realism"].update(evidence="")),
            ("no actual media",lambda x:x["review"].update(media_inspected=False)),
            ("quarantined",lambda x:x["review"].update(quarantined=True)),
            ("hard failure",lambda x:x["review"].update(hard_failures=["wrong product"])),
            ("no approval",lambda x:x["review"].update(user_approved=False)),
            ("blocked route",lambda x:x["project"].update(circuit_state="blocked")),
            ("opaque polluted context",lambda x:x["request"].update(dedicated_context_verified=False)),
            ("false prompt verification",lambda x:x["request"].update(payload_inspected=True)),
            ("missing native consent",lambda x:x["project"].update(native_images_authorized=False)),
            ("paid fallback",lambda x:x["project"].update(allow_paid_fallback=True)),
            ("unknown submission",lambda x:x["project"].update(unknown_submission=True)),
            ("retry cap",lambda x:x["project"].update(retry_count=3)),
            ("missing hand check",lambda x:x["review"]["checks"].pop("hands")),
            ("unverified handoff",lambda x:x.update(phase="handoff")),
            ("unlocked reference",lambda x:x["request"].update(references=[{"status":"candidate","verified":True}])),
            ("unauthorized reset",lambda x:x["project"].update(circuit_state="recovery_probe")),
        ]
        for name,modify in cases:
            with self.subTest(case=name):
                rec=fixture()
                modify(rec)
                self.assertTrue(validate(rehash(rec)),name)
    def test_changed_request(self):
        rec=fixture()
        rec["request"]["objective"]="different task"
        self.assertIn("request fingerprint mismatch",validate(rec))
    def test_video_reference(self):
        rec=fixture()
        rec["phase"]="preflight"
        r=rec["request"]
        r.update(operation="video",layout="single_shot",engine="higgsfield",prompt_control="explicit_payload",
                 payload_inspected=True,live_entitlement_verified=True,exact_config_free_verified=True,
                 use_unlim=True,use_free_gens=False,paid_fallback=False,requires_identity_reference=True,
                 references=[dict(status="locked",verified=True,asset_id="A",version="v1",source_file_id="source",
                                  recipient_media_id="recipient",transfer_receipt="receipt",recipient_verified=True,
                                  same_source_verified=True,role_supported=True,role="start_image")])
        self.assertEqual(validate(rehash(rec)),[])
        for field in ("recipient_media_id","transfer_receipt","recipient_verified","same_source_verified","role_supported"):
            with self.subTest(field=field):
                bad=copy.deepcopy(rec)
                bad["request"]["references"][0].pop(field)
                self.assertTrue(validate(rehash(bad)))
        r["use_unlim"]=False
        self.assertTrue(validate(rehash(rec)))
    def test_recovery_probe(self):
        rec=fixture()
        rec["phase"]="preflight"
        rec["project"].update(circuit_state="recovery_probe",recovery_authorized=True,
                              changed_condition="isolated dedicated context",
                              probe_task_id="cast-A",probe_used=False)
        self.assertEqual(validate(rec),[])
        rec["project"]["probe_used"]=True
        self.assertTrue(validate(rec))
        rec["phase"]="review"
        self.assertEqual(validate(rec),[])
        rec["phase"]="lock"
        self.assertTrue(validate(rec))
        rec["phase"]="preflight"
        rec["project"]["probe_used"]=False
        rec["project"]["probe_task_id"]="wrong-task"
        self.assertTrue(validate(rec))
    def test_missing_unknown_status_and_bool_count(self):
        rec=fixture()
        del rec["project"]["unknown_submission"]
        self.assertTrue(validate(rec))
        rec=fixture()
        rec["request"]["output_count"]=True
        self.assertTrue(validate(rehash(rec)))
    def test_audit_regressions(self):
        cases=[
            lambda x:x["request"].pop("photorealism_required"),
            lambda x:x["request"].update(locked_attributes={}),
            lambda x:x["review"].pop("observed_aspect_ratio"),
            lambda x:x["review"].update(observed_aspect_ratio="16:9"),
            lambda x:x["project"].update(ordinary_credit_cap=False),
            lambda x:x["review"].update(media_id="different-output"),
            lambda x:x["review"].update(media_sha256="b"*64),
            lambda x:x["request"].pop("audio_required"),
            lambda x:x["request"].update(product_present=True),
        ]
        for i,modify in enumerate(cases):
            with self.subTest(case=i):
                r=fixture()
                modify(r)
                self.assertTrue(validate(rehash(r)))
    def test_subject_reference_coverage(self):
        rec=fixture()
        rec["phase"]="preflight"
        r=rec["request"]
        r.update(operation="video",layout="single_shot",engine="higgsfield",prompt_control="explicit_payload",
                 payload_inspected=True,live_entitlement_verified=True,exact_config_free_verified=True,
                 use_unlim=True,use_free_gens=False,paid_fallback=False,requires_identity_reference=False,references=[])
        self.assertTrue(validate(rehash(rec)))
        r.update(requires_identity_reference=True,references=[dict(status="locked",verified=True,asset_id="B",version="v1",source_file_id="source",recipient_media_id="recipient",transfer_receipt="receipt",recipient_verified=True,same_source_verified=True,role_supported=True,role="start_image")])
        self.assertTrue(validate(rehash(rec)))
        r["references"][0]["asset_id"]="A"
        self.assertEqual(validate(rehash(rec)),[])
        r.update(subject_ids=["A","C"],subject_count=2,locked_attributes={"A":{"hair":"waves"},"C":{"hair":"short"}})
        self.assertTrue(validate(rehash(rec)))
    def test_malformed(self):
        self.assertTrue(validate(None))
        self.assertTrue(validate({"project":{},"request":{}}))
if __name__=="__main__":
    unittest.main(verbosity=2)
