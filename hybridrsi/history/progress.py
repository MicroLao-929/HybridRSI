"""Project-neutral completions. Keep attempts, phases and arms separate."""
from ..evaluation.paired import digest
from .events import now


def report(journal,campaign,scope,row):
    if row.get("phase") not in ("precision","measure","warmup"):
        raise ValueError("unknown phase")
    if (type(row["slot"])!=int or type(row["total"])!=int or not 1<=row["slot"]<=row["total"]
            or type(row["success"])!=bool):
        raise ValueError("invalid progress slot")
    fields=("generation","experiment_id","submission_id","lease","attempt","round","stage")
    identity=[scope[k] for k in fields]+[row["phase"],row["arm"],row["slot"]]
    if not all(str(v) if v is not None else "" for v in identity):
        raise ValueError("missing progress identity")
    data={k:scope[k] for k in fields}
    data.update({k:row.get(k) for k in ("phase","role","total","success","slot","arm")})
    return journal.append("request_completed",data,campaign=campaign,
                          identity="request:"+digest(identity),number=str(scope["round"]),
                          at=row.get("at"),source="client")


def summarize(rows):
    groups={}
    for entry in rows:
        if entry["type"]!="request_completed":
            continue
        x=entry["data"]
        if x["phase"]=="warmup":
            continue
        key=tuple(x[k] for k in ("generation","experiment_id","submission_id","attempt","lease","stage","arm","phase"))
        group=groups.setdefault(key,{**x,"slots":{}})
        if group["total"]!=x["total"] or group["slots"].get(x["slot"],x["success"])!=x["success"]:
            raise ValueError("inconsistent request slot")
        group["slots"][x["slot"]]=x["success"]
    for group in groups.values():
        slots=group.pop("slots")
        group.update(completed=sum(slots.values()),failed=len(slots)-sum(slots.values()))
    return list(groups.values())
