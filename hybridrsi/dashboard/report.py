"""One event projection for the loopback UI and the network-free report."""
from __future__ import annotations

from collections import Counter
import hashlib
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import tempfile

from ..evaluation.paired import digest
from ..history.events import Journal, now

# No generic serialization of config, code, prompts, source records, secrets or hosts.
FIELDS=set("""
as_of stage best_version n_decided noise_bound budget all_device_seconds remaining_seconds
limit_seconds preparation_seconds search_seconds measurement model topology concurrency tokens
mtp dtype goal tpot_ratio_max ttft_ratio_max exact_ids scope ticket error_us sign_match changed_knobs missing worker_ms_per_token sync_replay_ms_per_token sensitivity saved_us family reduction
queue files mode predicted_delta_us slowest_us suggested_order trace_digest requested_minutes max_concurrency
goal_reached target_tpot_ms ttft_cap_ms reference initial mk native verified tpot_ms ttft_ms role metrics
mean_ttft_ms mean_tpot_ms mean_itl_ms median_tpot_ms median_ttft_ms output_throughput completed
failed input_length input_len output_count rounds accepted_fraction rank_matches case trial
version identity source_sha256 revision candidate_id group_ok complete_marker launch_complete
audited evidence_sha256 role phase needs_build rank_id_match weights_same_as_initial resident_same_as_initial
epoch kind graph_digest graph_id trial_s build_s compiled agreement strategy retired
build_s_by_rank rank_trial_s variant outcome status last_outcome last_exit_code stop_at_epoch
started_at finished_at requested_minutes attempt attempts attempt_count runtime_s seconds
charged_seconds exit_code provisional op rc logged_events committed replay_ms replays
rank rank_count rank0_observed_rounds diagnostic_only nodes slots loop_pairs peak
file actual_change focus hypothesis why prediction disproof explanation reason
decision_reason gain scope issue_codes lesson lease_seconds performance_verified promoted
promote reached parent tested commit sha256 dataset checksum noise asset_count name
metric timing_scope verdict engine_changed observations rebuild keep selected versions
interval baseline trial comparison a b pairs vote actions recommended allowed executed
component parent_version candidate_version previous_version active_version effective_round
override_reason validation execution_status engine_version active_reservations
checkpoint change_id change_source verification_status engine_changed tpot_ratio ttft_ratio
new_version control_version best_after best_before ratio candidate_ms screen_gain precision
arm total success slot generation experiment_id submission_id lease progress_unavailable
time_basis backend command action effective_at round source_digest activation_verified
intro accepted_requests total_requests active rollback_of digest source_sha
misses deferred_count threshold_bp gains risk checks reused revisit candidate_count untested
direction_warning qualified activation rollback members shared_seconds sampled_seconds
proposal_id evolution_id validation_status contract_sha metric_scope request_count segment_count allocation queue_seconds wall_seconds
activation_seconds precision_seconds client_setup_seconds warmup_seconds measurement_seconds cleanup_seconds arm_count reuse_count
""".split())
CLASSIFIED={"host","assigned_host","lease_id","reservation_id","id","current","lease",
            "submission_id","experiment_id","command","artifact","evidence_refs","note","historical_note"}
TEXT={"hypothesis","actual_change","explanation","why","lesson","decision_reason",
      "disproof","prediction","reason","override_reason","validation"}
DANGER=re.compile(r"(?i)(password|passphrase|credential|authorization|bearer|private.key|api.?key|secret|token\s*[:=]|"
                  r"\b(?:\d{1,3}\.){3}\d{1,3}\b|\b[a-z]:[\\/]|[/\\]{2}|"
                  r"(?<![\w.])/(?:[\w.-]+/|tmp\b|root\b)|[\w.-]+@[\w.-]+|"
                  r"\b(?:gh[pousr]_|github_pat_|sk-)[\w-]+|\b(?:ssh|curl|powershell|cmd\.exe)\s+|"
                  r"\b(?:import |from \w+ import |def \w+\(|class \w+:)|[\x00-\x08])")


def anonymous(value):
    return "ref-"+digest(value)[:16]


def safe_string(s, key=""):
    if (DANGER.search(s) or len(s)>1500 or
            re.search(r"(?i)(?:[a-z]\d{8}\b|https?://|(?:key|access_token|session)\s*=|-----BEGIN|[\\/]{1}(?:home|mnt|etc|Users|workspace)[\\/])",s)):
        return anonymous(s)
    if key in TEXT:
        return s
    if key=="file":
        return s if re.fullmatch(r"(?:infer|mk|ops)/[\w./-]+",s) and ".." not in s else anonymous(s)
    if re.fullmatch(r"[\w .,:+@%#()=\-]{1,164}",s):
        return s
    return anonymous(s)


def sanitize(value,key=""):
    if key in CLASSIFIED and value is not None:
        return anonymous(value)
    if isinstance(value,dict):
        return {k:sanitize(v,k) for k,v in value.items() if k in FIELDS or k in CLASSIFIED}
    if isinstance(value,list):
        return [sanitize(x,key) for x in value]
    if isinstance(value,str):
        return safe_string(value,key)
    return value


def project(r):
    x={k:safe_string(v) if isinstance(v,str) else v for k,v in r.items()
       if k in {"event_id","seq","schema_version","at","campaign_id","round_id","type","source_seq"}
       and isinstance(v,(str,int,type(None)))}
    x["data"]=sanitize(r["data"])
    x["digest"]=digest(r["data"])
    x["restricted"]=x["data"]!=r["data"]
    return x


def view(db, *, after=0, limit=-1):
    cursor=db.execute("select coalesce(max(seq),0) from events").fetchone()[0]
    if after<0 or after>cursor:
        raise ValueError("reset cursor")
    events=[project(x) for x in Journal.records(db,after,limit)]
    through=events[-1]["seq"] if events else after
    return dict(rows=events,cursor=through,cutoff=cursor,more=through<cursor,
                counts=dict(Counter(x["type"] for x in events)),
                switches=dict(Counter(x["data"].get("kind","unknown") for x in events if x["type"]=="hot_event")),
                restricted=sum(x["restricted"] for x in events),schema=2,
                generated=now(),sha256=digest(events),format="hybridrsi.report/1")


def html(payload, *, live=False, token=""):
    text=files("hybridrsi").joinpath("templates","campaign.html.tpl").read_text(encoding="utf8")
    # Never embed data before expanding trusted template placeholders.
    data=json.dumps(payload,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    data=data.replace("&","\\u0026").replace("<","\\u003c").replace(">","\\u003e")
    client=files("hybridrsi").joinpath("templates","live.js.tpl").read_text(encoding="utf8") if live else ""
    return text.replace("__NETWORK__","'self'" if live else "'none'").replace(
        "__LIVE__",client.replace("__CSRF__",token)).replace("__DATA__",data)


def report(journal, output):
    path=Path(output)
    if path.suffix.lower()!=".html" or path.is_symlink():
        raise ValueError("expected a local HTML file")
    with journal.connect() as db:
        payload=view(db)
        payload["source_count"]=db.execute("select count(*) from events").fetchone()[0]
        if len(payload["rows"])!=payload["source_count"]:
            raise ValueError("incomplete projection")
    if not payload["rows"]:
        raise ValueError("no records")
    data=html(payload).encode("utf8")
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    temp=Path(stream.name)
    try:
        if hashlib.sha256(temp.read_bytes()).digest()!=hashlib.sha256(data).digest():
            raise ValueError("report write incomplete")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return dict(path=str(path),events=payload["source_count"],through=payload["cursor"],
                types=len(payload["counts"]),sha256=hashlib.sha256(data).hexdigest())
