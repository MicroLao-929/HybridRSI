"""Run proposal/implementation roles under one immutable parent."""
from ..evaluation.paired import digest
from ..store import get, atomic

def propose_pair(call,home,folder,observation,offered,review,guard):
    parent=observation["parent"]
    guard()
    outer=call(home,folder/"outer","outer",observation)
    name=outer["file"]
    if name not in offered or outer["parent"]!=parent:
        raise ValueError("unapproved source or stale parent")
    guard()
    source=offered[name]["content"]
    inner=call(home,folder/"inner","inner",dict(parent=parent,file=name,source=source,outer=outer))
    if inner["parent"]!=parent or inner["file"]!=name:
        raise ValueError("implementation mismatch")
    patch=dict(inner,why=outer["why"],before_sha=offered[name]["sha"])
    guard()
    review(source,patch)
    return outer,patch,digest([parent,name,patch["old"],patch["new"]])


def propose_changes(call,home,folder,observation,read_sources,review,guard):
    from ..workspace.changes import identity
    parent=observation["parent"]
    guard()
    outer=call(home,folder/"outer","outer",observation)
    if outer["parent"]!=parent or not outer["files"] or not set(outer["files"])<=set(observation["files"]):
        raise ValueError("unknown context request")
    guard()
    source=read_sources(sorted(set(outer["files"])))
    payload=dict(parent=parent,sources=source,outer=outer)
    for attempt in range(2):
        guard()
        inner=call(home,folder/("inner" if attempt==0 else "repair"),"inner",payload)
        try:
            if inner["parent"]!=parent or not inner["edits"]:
                raise ValueError("stale or empty change")
            edits=[]
            for item in inner["edits"]:
                path=item["file"]
                if item["action"]!="add" and path not in source:
                    raise ValueError("edit outside fetched context")
                edits.append(dict(item,before_sha=source.get(path,{}).get("sha")))
            patch=dict(schema_version=2,parent=parent,file=edits[0]["file"],edits=edits,
                       why=outer["why"],explanation=inner["explanation"],validation=inner["validation"])
            review(patch,source)
            return outer,patch,identity(patch)
        except ValueError as exc:
            if attempt:
                raise
            payload=dict(payload,previous=inner,error=str(exc))
