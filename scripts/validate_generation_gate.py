#!/usr/bin/env python3
"""Fail-closed metadata/evidence gate. Does not inspect pixels, audio, or provider truth."""
import hashlib
import json
import sys
from pathlib import Path

def fingerprint(card):
    return hashlib.sha256(json.dumps(card, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()

def validate(record):
    errors = []
    def require(ok, message):
        if not ok:
            errors.append(message)
    if not isinstance(record, dict):
        return ["record must be an object"]
    p, r = record.get("project"), record.get("request")
    if not isinstance(p, dict) or not isinstance(r, dict):
        return ["project and request objects required"]
    phase = record.get("phase")
    require(phase in ("preflight", "review", "lock", "handoff"), "invalid phase")
    require(bool(p.get("project_id")) and p.get("project_id") == r.get("project_id"), "project mismatch")
    require(bool(r.get("task_id")) and bool(r.get("asset_version")), "task and asset version required")
    require(record.get("request_fingerprint") == fingerprint(r), "request fingerprint mismatch")
    require(r.get("operation") in ("image", "video"), "invalid operation")
    require(type(r.get("output_count")) is int and r["output_count"] == 1, "one output only")
    ids = r.get("subject_ids")
    require(isinstance(ids, list) and all(isinstance(x,str) and x for x in ids)
            and len(ids) == len(set(ids)) and type(r.get("subject_count")) is int and r["subject_count"] == len(ids), "subject count/IDs mismatch")
    for field in ("layout", "framing", "aspect_ratio", "objective"):
        require(isinstance(r.get(field),str) and bool(r[field].strip()), "missing "+field)
    for field in ("locked_attributes", "allowed_changes", "allowed_text", "forbidden_elements"):
        require(isinstance(r.get(field), dict if field=="locked_attributes" else list), "missing/invalid "+field)
    require(bool(r.get("forbidden_elements")), "explicit forbidden elements required")
    if r.get("layout") == "single_cast":
        require(r.get("subject_count") == 1 and r.get("operation") == "image", "single cast requires one subject")
        require(r.get("framing") == "full_body" and r.get("allowed_text") == [], "full-body casting/no text required")
    require(p.get("ordinary_credit_cap") == 0 and p.get("allow_paid_fallback") is False, "zero-credit default violated")
    require(p.get("circuit_state") in ("open", "blocked", "recovery_probe"), "missing circuit state")
    require(p.get("unknown_submission") is False, "unknown previous submission or missing status")
    if p.get("circuit_state") == "blocked":
        require(False, "generation circuit blocked")
    if p.get("circuit_state") == "recovery_probe":
        require(p.get("recovery_authorized") is True and bool(p.get("changed_condition"))
                and r.get("operation") == "image" and bool(p.get("probe_task_id"))
                and p.get("probe_task_id") == r.get("task_id")
                and ((phase == "preflight" and p.get("probe_used") is False)
                     or (phase == "review" and p.get("probe_used") is True)),
                "recovery requires one authorized isolated image probe")
    retries = p.get("retry_count")
    require(type(retries) is int and 0 <= retries <= 2, "retry cap exceeded or missing")
    require(r.get("engine") in ("higgsfield", "chatgpt_native"), "unsupported engine")
    if r.get("engine") == "higgsfield":
        for flag in ("live_entitlement_verified", "exact_config_free_verified", "use_unlim"):
            require(r.get(flag) is True, "missing "+flag)
        require(r.get("use_free_gens") is False and r.get("paid_fallback") is False, "free-only route violated")
        require(r.get("prompt_control") == "explicit_payload" and r.get("payload_inspected") is True, "explicit payload not inspected")
    elif r.get("engine") == "chatgpt_native":
        require(r.get("operation") == "image" and p.get("native_images_authorized") is True
                and r.get("no_additional_payment_verified") is True, "native image exception not authorized/verified")
        require(r.get("prompt_control") == "isolated_native" and r.get("dedicated_context_verified") is True
                and r.get("payload_inspected") is False, "opaque native context not isolated or payload claim invalid")
    refs = r.get("references")
    require(isinstance(refs,list), "references must be a list")
    if isinstance(refs,list):
        for ref in refs:
            if not isinstance(ref,dict):
                errors.append("malformed reference")
                continue
            require(ref.get("status") == "locked" and ref.get("verified") is True
                    and bool(ref.get("asset_id")) and bool(ref.get("version"))
                    and bool(ref.get("source_file_id")), "unlocked or unverified source reference")
            if r.get("operation") == "video":
                require(bool(ref.get("recipient_media_id")) and bool(ref.get("transfer_receipt"))
                        and ref.get("recipient_verified") is True and ref.get("same_source_verified") is True
                        and ref.get("role_supported") is True and bool(ref.get("role")), "unverified cross-engine reference handoff")
    if r.get("operation") == "video" and r.get("requires_identity_reference") is not False:
        require(bool(refs), "identity-dependent video needs actual locked reference")
    if phase in ("review","lock","handoff"):
        q = record.get("review")
        if not isinstance(q,dict):
            return errors+["actual output review required"]
        require(q.get("media_inspected") is True and bool(q.get("media_id")) and bool(q.get("reviewer")), "actual media/reviewer required")
        require(q.get("request_fingerprint") == fingerprint(r), "review tied to different request")
        require(q.get("observed_subject_ids") == ids and q.get("observed_subject_count") == r.get("subject_count"), "observed subject mismatch")
        require(q.get("observed_layout") == r.get("layout") and q.get("observed_framing") == r.get("framing"), "observed layout/framing mismatch")
        require(q.get("hard_failures") == [], "hard failure or unverified hard-failure status")
        require(q.get("quarantined") is False, "quarantined candidate cannot pass")
        checks = q.get("checks")
        required = {"identity","count","layout","framing","locked_attributes","allowed_changes","forbidden_content","text","style"}
        if r.get("framing") == "full_body":
            required |= {"hands","feet"}
        if r.get("photorealism_required") is True:
            required.add("realism")
        if r.get("product_present") is True:
            required |= {"product_geometry","product_typography"}
        if r.get("operation") == "video":
            required.add("temporal_consistency")
            if r.get("audio_required") is True:
                required.add("audio")
        require(isinstance(checks,dict), "check evidence map required")
        for name in sorted(required):
            item = checks.get(name) if isinstance(checks,dict) else None
            require(isinstance(item,dict) and item.get("status") == "pass"
                    and isinstance(item.get("evidence"),str) and bool(item["evidence"].strip()), "missing or failed evidence: "+name)
        if r.get("engine") == "higgsfield":
            require(q.get("payment_source") == "unlim" and type(q.get("credits")) is int and q["credits"] == 0, "zero-credit receipt required")
        if phase in ("lock","handoff"):
            require(q.get("user_approved") is True and bool(q.get("approval_record")), "explicit asset approval missing")
            require(p.get("circuit_state") == "open", "circuit must be cleared before lock/handoff")
        if phase == "handoff":
            require(q.get("same_source_verified") is True and q.get("recipient_verified") is True
                    and bool(q.get("recipient_media_id")) and bool(q.get("transfer_receipt")), "handoff not verified")
    return errors

def main():
    try:
        if len(sys.argv)!=2:
            raise ValueError("usage: validate_generation_gate.py CARD.json")
        errors=validate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError) as e:
        errors=[str(e)]
    print(json.dumps({"valid":not errors,"errors":errors,"limitation":"Declared metadata only; actual media and receipts require verification."},ensure_ascii=False))
    return 1 if errors else 0

if __name__=="__main__":
    sys.exit(main())
