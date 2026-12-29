"""Match reusable code separately from binary compatibility and candidate evidence."""
from pathlib import Path
from ..evaluation.paired import digest
from ..store import atomic, get

MATCH=("model","backend","architecture","weights","quantization","kv","speculation",
       "topology","hardware","abi","contract")


def plan(spec,catalog):
    if spec.get("schema_version")!=1 or not spec.get("model") or not spec.get("backend"):
        raise ValueError("model and target required")
    choices=[]
    for entry in catalog:
        fields=entry["features"]
        misses=[k for k in MATCH if not spec.get(k) or spec.get(k)!=fields.get(k)]
        exact=not misses and entry.get("verified") is True and bool(entry.get("evidence"))
        same=not {"model","backend"}.intersection(misses)
        rank=0 if exact else 1 if same else 2 if not {"architecture","backend"}.intersection(misses) else 3
        choices.append(dict(rank=rank,id=entry["id"],pins=entry["pins"],gaps=misses,
                            binary_reuse=exact,mode=("verified","revalidate","reference","skeleton")[rank]))
    choices.sort(key=lambda r:(r["rank"],len(r["gaps"]),r["id"]))
    return dict(schema_version=1,identity=digest([spec,choices]),target=spec["backend"],
                selected=choices[0] if choices else None,choices=choices,
                steps=["reference","select","direct","adapt","qualify","seal","handoff"],
                validation="unverified",start_optimization=False)


def execute(folder, spec, catalog, provider, attempts=2):
    """Trusted project provider owns the real build, evidence checks and capped repairs."""
    folder=Path(folder)
    flow=plan(spec,catalog)
    if not flow["selected"]:
        raise ValueError("no baseline available")
    dest=folder/flow["identity"]
    atomic(dest/"plan.json",flow)
    previous={}
    for phase in flow["steps"]:
        k=digest([flow["identity"],phase,previous])
        receipt=dest/(phase+".json")
        row=get(receipt)
        if row is None:
            for index in range(attempts):
                row=provider.perform(phase,spec,flow,previous,k,index)
                if row.get("ok") and provider.verify(phase,row,previous):
                    break
                atomic(dest/f"{phase}-failed-{index}.json",row)
                if not row.get("repairable"):
                    raise ValueError("unresolved "+phase)
            else:
                raise ValueError("repair limit "+phase)
            if row.get("target")!=flow["target"] or row.get("identity")!=k:
                raise ValueError("provider changed target or version")
            atomic(receipt,row)
        if (not row.get("ok") or row.get("target")!=flow["target"] or row.get("identity")!=k
                or not provider.verify(phase,row,previous)):
            raise ValueError("stale step "+phase)
        previous[phase]=row
    return previous
