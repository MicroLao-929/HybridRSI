"""Read legacy campaign files. Never call the project, resource client or agent."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from pathlib import Path

from ..evaluation.paired import digest, strategy_trial, noise_bound
from ..checkpoint.manifest import inspect_manifest, sha
from ..scheduler.ledger import charge
from ..store import get
from .events import Journal, read_events
from ..workspace.changes import identity
from .measurement import reference_metrics, round_measurement


def iso(ts):
    return dt.datetime.fromtimestamp(ts,dt.timezone.utc).isoformat(timespec="milliseconds")


def _import_run(output, source, *, history=None, bundles=None):
    output,source=Path(output).resolve(),Path(source).resolve()
    if output==source or source in output.parents:
        raise ValueError("use a separate validation directory")
    state=get(source/"state.json")
    cfg=get(source/"configuration.json")
    campaign=cfg["campaign"]
    budget=get(source/"budget.json")
    signed=get(source/"C0.json")
    c0=inspect_manifest(signed)
    if c0["checksum"]!=state.get("c0",{}).get("checksum"):
        raise ValueError("state does not reference this checkpoint")
    if bundles:
        for name,value in signed["bundles"].items():
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.bundle",name) or sha(Path(bundles)/name)!=value:
                raise ValueError("bundle differs")
    if any(a["ended_at"] is None for a in budget["attempts"]):
        raise ValueError("unsettled attempts")
    if any(j["status"] in ("running","queued","admitted") for j in budget["jobs"]):
        raise ValueError("not a quiescent snapshot")
    spent=charge(budget["attempts"],budget["updated_at"])
    if abs(budget["budget"]-spent-budget["remaining"])>0.01:
        raise ValueError("inconsistent accounting")
    journal=Journal(output)
    added=0
    has_baseline=False
    if history:
        def legacy():
            nonlocal has_baseline
            for record in read_events(history):
                if record["type"]=="baseline_comparison":
                    has_baseline=True
                if record["campaign_id"]!=campaign:
                    raise ValueError("wrong historical campaign")
                yield record
        added=journal.ingest(legacy())
    # Before importing a legacy strategy decision, replay its paired interval
    # using the independently bound rank maxima, not the headline percentage.
    aa=get(source/"samples"/"aa-before-c0.json")
    if aa:
        rows=aa["rows"]
        actual=noise_bound(list(zip(rows[::2],rows[1::2],strict=True)))
        if abs(actual-signed["noise"])>1e-10:
            raise ValueError("calibration drift")
    rounds=[]
    stamp=iso(state["updated"])
    def add(kind,key,data,number=None):
        nonlocal added
        added+=journal.append(kind,data,identity=f"import:{kind}:{key}",number=number,
                              campaign=campaign,at=stamp,source="verified-import")
    # Add only new source facts. Prior historical snapshots stay immutable.
    for item in budget["jobs"]:
        add("reservation_update",item["id"]+":"+digest(item),item)
    for item in budget["attempts"]:
        add("attempt_update",item["lease_id"]+":"+digest(item),item)
    for folder in sorted((source/"rounds").glob("[0-9]"*5)):
        seq=folder.name
        outer=get(folder/"outer/result.json",{})
        inner=get(folder/"inner/result.json",{})
        candidate=get(folder/"candidate.json",{})
        staged=get(folder/"staged.json",{})
        if candidate:
            patch=candidate["patch"]
            expected=identity(patch)
            if expected!=candidate["identity"]:
                raise ValueError("candidate identity drift")
        dec=get(folder/"decision.json",{})
        rejected=get(folder/"rejected.json",{})
        if dec and dec.get("tested") and dec["tested"]!=staged.get("pins",{}).get("."):
            raise ValueError("decision version drift")
        if dec and dec.get("proposal") and dec["proposal"]!=candidate.get("identity"):
            raise ValueError("decision proposal drift")
        refs=[j for j in budget["jobs"] if j["task_key"].endswith("-e"+seq) or
              re.search("-e"+seq+"-g[0-9]+$",j["task_key"])]
        group=[a for a in budget["attempts"] if a["reservation_id"] in {j["id"] for j in refs}]
        reason=dec.get("reason",rejected.get("reason"))
        outcome="undecided"
        if dec:
            outcome="promoted" if dec.get("promote") else "rejected"
        elif int(seq)<=state["round"]:
            # Legacy static rejections had no decision file. Keep their evidence distinct.
            history_rows=state.get("recent",[])
            offset=int(seq)-state["round"]+len(history_rows)-1
            if not reason and 0<=offset<len(history_rows):
                reason=history_rows[offset].get("reason")
            outcome="rejected_static" if reason and not staged else "unconfirmed"
        elif state["stage"]=="paused":
            outcome="paused"
        row=dict(status=outcome,file=inner.get("file",outer.get("file")),hypothesis=outer.get("why"),
                 actual_change=inner.get("explanation"),scope=outer.get("focus"),decision_reason=reason,
                 commit=staged.get("pins",{}).get("."),attempt_count=len(group),
                 lease_seconds=charge(group,budget["updated_at"]),promoted=dec.get("promote"),
                 performance_verified=False,gain=None)
        phase="confirm" if "gain" in dec else "screen"
        sample=get(source/"samples"/(phase+"-e"+seq+".json"))
        if sample and ("gain" in dec or "screen_gain" in dec):
            if not any(j["id"]==sample["job"]["id"] and j["status"]=="done" for j in refs):
                raise ValueError("round receipt not settled")
            row.update(round_measurement(dec,sample))
        add("experiment_summary",seq+":"+digest(row),row,seq)
        vote=get(folder/"policy.json",{}).get("vote")
        if vote:
            if vote["sha"]!=state["strategy"]["versions"][state["strategy"]["selected"]]:
                raise ValueError("unrecognized policy")
            add("policy_vote",seq+":"+digest(vote),dict(version=vote["sha"],recommended=vote["actions"],
                                                     executed=None),seq)
        rounds.append(row)
    policy=get(source/"strategy-decision.json",{})
    if policy:
        obs=policy["observations"]
        audit=get(source/"hot-audit-rms.json")
        if audit:
            if sorted(r["rank"] for r in audit["ranks"])!=list(range(8)):
                raise ValueError("missing ranks")
            real={"rebuild":[],"keep":[]}
            for i,t in enumerate(audit["strategies"]):
                real[t["action"]].append(max(r["timings_s"][16+i] for r in audit["ranks"]))
            if obs!=real:
                raise ValueError("strategy sample drift")
        control=dict(origin=c0["checksum"],budget=1800,holdout="legacy",quality_failures=0,
                     missing=0,missed=0,unauthorized=0,shadow_jobs=0)
        policy_trials=[dict(control,version=policy["versions"][i],spent=sum(obs[k]),switch_seconds=obs[k])
                       for i,k in enumerate(("rebuild","keep"))]
        actual=strategy_trial(*policy_trials,"switch_seconds")
        if actual!=policy["verdict"] or int(actual["promote"])!=policy["selected"]:
            raise ValueError("policy decision drift")
        selected=policy["versions"][policy["selected"]]
        if policy!=state["strategy"] or sha(Path(state["active_policy"]))!=selected:
            raise ValueError("active policy not verified")
        evidence=dict(component="switch_policy",evolution_id=selected,
            parent_version=policy["versions"][0],candidate_version=policy["versions"][1])
        add("evolution_proposed",selected,evidence)
        add("evolution_evaluated",selected,dict(evidence,baseline=obs["rebuild"],trial=obs["keep"],
            metric="switch_seconds",timing_scope="switch_1k_audit"))
        add("evolution_decided",selected,dict(evidence,verdict=policy["verdict"],engine_changed=False))
        add("evolution_activated",selected,dict(evidence,active_version=selected))
    refs=reference_metrics(signed.get("benchmark"))
    if not has_baseline and refs:
        add("baseline_comparison",c0["checksum"],dict(mk=refs.get("initial"),native=refs.get("native")))
    add("run_state",str(state["updated"]),dict(stage=state["stage"],as_of=stamp,n_decided=state["round"],
        current=state.get("current"),active_reservations=0,checkpoint=signed["name"],
        best_version=state.get("best",{}).get("pins",{}).get("."),
        budget=dict(limit_seconds=budget["budget"],all_device_seconds=spent,remaining_seconds=budget["remaining"])))
    return dict(campaign=campaign,inserted=added,source_stage=state["stage"],access="archive",
                rounds=len(rounds),remaining=budget["remaining"],dispatches=0)


def import_run(output,source,*,history=None,bundles=None):
    # Validate the entire import in a scratch journal before touching the destination.
    import tempfile
    output,source=Path(output).resolve(),Path(source).resolve()
    if output==source or source in output.parents:
        raise ValueError("use a separate validation directory")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        result=_import_run(td,source,history=history,bundles=bundles)
        src=Journal(td)
        with src.connect() as db:
            result["inserted"]=Journal(output).ingest(Journal.records(db))
    return result
