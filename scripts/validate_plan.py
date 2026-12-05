#!/usr/bin/env python3
"""Validate planning invariants; not a media quality or payment verifier."""
import json,sys,math
from pathlib import Path
from validate_generation_gate import validate as validate_generation

def _validate(p,shots):
    errors=[]
    def check(ok,msg):
        if not ok: errors.append(msg)
    ids=[s.get('shot_id') for s in shots]
    check(all(isinstance(x,str) and x.strip() for x in ids),'invalid shot ID')
    check(len(set(ids))==len(ids) and all(ids),'unique shot IDs required')
    check(type(p.get('approved_credit_cap')) in (int,float) and math.isfinite(p['approved_credit_cap']) and p['approved_credit_cap']>=0,'nonnegative credit cap required')
    if all(type(p.get(k)) in (int,float) and math.isfinite(p[k]) for k in ('spent_credits','reserved_credits','approved_credit_cap')):
        check(p['spent_credits']>=0 and p['reserved_credits']>=0 and p['spent_credits']+p['reserved_credits']<=p['approved_credit_cap'],'credit cap exceeded')
    else: errors.append('missing budget fields')
    if p.get('funding_policy')=='verified_unlimited_only':
        check(p.get('approved_credit_cap')==0 and p.get('spent_credits')==0 and p.get('reserved_credits')==0,'free-only project cannot authorize/spend/reserve credits')
        check(p.get('allow_paid_fallback') is False,'paid fallback must be disabled')
        check(p.get('allow_free_gens_counters') is False,'separate free counters must not be used automatically')
        check(not p.get('permissions',{}).get('paid_generation'),'paid generation permission conflicts with free-only mode')
    check(p.get('schema_version')=='10.0','current project schema 10.0 required')
    if p.get('schema_version')=='10.0':
        check(p.get('funding_policy')=='verified_unlimited_only','default funding must remain unlimited only')
        check(p.get('engine_preference')=='higgsfield','default engine must be Higgsfield')
        check(p.get('required_entitlement')=='higgsfield_3day_unlimited_trial','incorrect entitlement')
        check(p.get('generation_use_unlim') is True,'unlimited flag must be true')
        check(p.get('allow_other_generation_engines') is False,'other engines disabled by default')
        check(p.get('entitlement_recheck_required') is True,'live entitlement check required')
        check(p.get('on_unlimited_unavailable')=='block_generation_preserve_assets','must stop on unavailable unlimited')
        check(p.get('exception_authorization') is None,'record bounded one-off exceptions separately; no standing exception')
        check(p.get('queue_policy')=='fill_verified_available_free_slots','queue must use verified free slots')
        check(p.get('batch_item_limit')==6 and p.get('poll_group_limit')==8,'incorrect current tool limits')
        check(p.get('allow_dependency_bypass') is False,'dependency bypass forbidden')
        q=p.get('account_queue_limit')
        check(q is None or (isinstance(q,int) and q>0),'invalid account queue limit')
        if isinstance(q,int) and q>0:
            check(len(p.get('active_jobs',[]))+len(p.get('unknown_submission_jobs',[]))<=q,'queue capacity exceeded')
    if p.get('schema_version')=='10.0':
        check(p.get('generation_duration_policy')=='max_verified_unlimited_useful_duration','maximum verified free duration policy required')
        check(p.get('duration_limit_recheck_required') is True,'live duration eligibility check required')
        check(p.get('preserve_final_runtime') is True,'final runtime must be preserved')
        check(p.get('allow_shorter_for_user_or_quality') is True,'shorter justified shots must remain possible')
        d=p.get('verified_free_duration_limit_seconds')
        check(d is None or (isinstance(d,int) and not isinstance(d,bool) and d>0),'invalid verified duration limit')
    integrity=p.get('generation_integrity') or {}
    if p.get('status')=='ready':
        check(integrity.get('circuit_state')=='open' and integrity.get('unknown_submission') is False,'generation integrity state not cleared')
    end=0
    assets={a.get('id') for a in p.get('assets',[]) if isinstance(a,dict) and a.get('id')}
    for s in shots:
        sid=s.get('shot_id'); a=s.get('start_ms');b=s.get('end_ms')
        check(bool(s.get('core_action')),f'{sid}: missing core action')
        check(bool(s.get('prompt_en')),f'{sid}: missing prompt')
        if type(a) is int and type(b) is int:
            overlap=s.get('transition_overlap_ms',0)
            check(type(overlap) is int and 0<=overlap<=end and overlap<b-a and a>=0 and a==end-overlap and b>end and b>a,f'{sid}: timeline gap/overlap')
            check(abs((b-a)/1000-(s.get('edit_duration_s') or 0))<.002,f'{sid}: duration mismatch');end=b
        else: errors.append(f'{sid}: missing timecodes')
        for d in s.get('dependencies',[]): check(d in ids[:ids.index(sid)],f'{sid}: missing or forward dependency {d}')
        for ref in s.get('reference_bindings',[]): check(ref.get('asset_id') in assets,f'{sid}: unknown asset {ref.get("asset_id")}')
        if not p.get('permissions',{}).get('music'): check(not s.get('audio_policy',{}).get('music'),f'{sid}: unauthorized music')
        if not p.get('permissions',{}).get('narration'): check(not s.get('audio_policy',{}).get('narration'),f'{sid}: unauthorized narration')
        if p.get('permissions',{}).get('english_subtitles') is False: check(not s.get('subtitle',{}).get('candidate_text') and not s.get('subtitle',{}).get('verified_against_audio'),f'{sid}: forbidden subtitles')
        if s.get('qc',{}).get('status')=='passed': check(bool(s.get('actual_media_path')) and bool(s['qc'].get('evidence')) and not s['qc'].get('hard_failures'),f'{sid}: unsubstantiated pass')
        if s.get('qc',{}).get('status')=='passed' or p.get('status')=='ready':
            gate=s.get('generation_gate_record')
            if not isinstance(gate,dict):
                errors.append(f'{sid}: missing V10.1+ generation gate record')
            else:
                req=gate.get('request') or {}; rev=gate.get('review') or {}
                check(gate.get('phase') in ('lock','handoff'),f'{sid}: generation gate not locked')
                check(req.get('project_id')==p.get('project_id') and req.get('task_id')==sid,f'{sid}: gate project/shot mismatch')
                check(req.get('operation')=='video' and gate.get('request_fingerprint')==s.get('request_fingerprint'),f'{sid}: gate request mismatch')
                check(rev.get('job_id')==s.get('job_id') and bool(s.get('job_id')) and rev.get('media_id')==s.get('actual_media_id') and bool(s.get('actual_media_id')) and rev.get('media_sha256')==s.get('actual_media_sha256'),f'{sid}: gate media/job mismatch')
                check(set(req.get('subject_ids',[]))==set(s.get('character_asset_ids',[])),f'{sid}: gate subjects differ from shot')
                check(req.get('aspect_ratio')==p.get('format',{}).get('aspect_ratio'),f'{sid}: gate ratio differs from project')
                check(type(rev.get('observed_duration_s')) in (int,float) and rev['observed_duration_s']>=s.get('edit_duration_s',0),f'{sid}: source shorter than edited shot')
                if p.get('permissions',{}).get('ambience') is True or s.get('dialogue',{}).get('line_en'): check(req.get('audio_required') is True,f'{sid}: required sound omitted')
                errors.extend(f'{sid}: {err}' for err in validate_generation(gate))
        if s.get('subtitle',{}).get('verified_against_audio'): check(s.get('dialogue',{}).get('actual_recording_verified') and s.get('actual_media_path') and isinstance(s['subtitle'].get('in_ms'),int) and isinstance(s['subtitle'].get('out_ms'),int) and s['subtitle']['out_ms']>s['subtitle']['in_ms'],f'{sid}: unverified subtitle')
    if p.get('duration_seconds') is not None: check(abs(end/1000-p['duration_seconds'])<.002,'total runtime mismatch')
    if p.get('status')=='ready':
        r=p.get('qc',{}).get('award_review') or {}; c=r.get('criteria',{}); scores=[v.get('score') for v in c.values()]
        check(bool(shots) and all(s.get('qc',{}).get('status')=='passed' for s in shots) and r.get('actual_media_reviewed') and not r.get('hard_failures') and len(scores)==6 and all(isinstance(x,(int,float)) and 8<=x<=10 for x in scores) and sum(x for x in scores if isinstance(x,(int,float)))>=54,'ready status without qualifying actual review')
    if p.get('schema_version')=='10.0' and p.get('status')=='ready':
        route=p.get('genre_route') or {}; primary=route.get('primary'); types=[primary]+route.get('secondary',[])
        check(bool(primary) and len(types)==len(set(types)),'genre route must be locked')
        qc=p.get('qc',{}); tech=qc.get('technical_review') or {}
        check(tech.get('actual_media_reviewed') is True and isinstance(tech.get('score'),(int,float)) and 95<=tech['score']<=100 and bool(tech.get('evidence')) and not tech.get('hard_failures'),'technical highest-quality gate failed')
        check(not qc.get('hard_failures'),'project hard failures remain')
        for genre in types:
            review=(qc.get('genre_reviews') or {}).get(genre) or {}
            criteria=review.get('criteria') or {}; locked=(route.get('locked_criteria') or {}).get(genre) or []
            check(len(locked)==6 and len(set(locked))==6 and set(criteria)==set(locked),'genre criteria missing or changed')
            scores=[v.get('score') for v in criteria.values()]
            check(review.get('actual_media_reviewed') is True and not review.get('hard_failures') and len(scores)==6 and all(isinstance(x,(int,float)) and 8<=x<=10 for x in scores) and sum(x for x in scores if isinstance(x,(int,float)))>=54 and all(bool(v.get('evidence')) for v in criteria.values()),'genre highest-quality gate failed')
        check(all(bool(v.get('evidence')) for v in ((qc.get('award_review') or {}).get('criteria') or {}).values()),'universal review evidence missing')
    return errors
def validate(p,shots):
    try:
        return _validate(p,shots)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError, OverflowError, RecursionError) as exc:
        return ['malformed plan: '+type(exc).__name__]

if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_text());shots=json.loads(Path(sys.argv[2]).read_text());e=validate(p,shots)
    print('PASS: plan structure only' if not e else '\n'.join(e));sys.exit(bool(e))
