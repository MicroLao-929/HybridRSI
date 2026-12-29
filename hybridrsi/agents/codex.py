"""Non-interactive outer and inner Codex roles. No shell output is evaluated."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from ..store import atomic, get, Blocked, event

def call(home,folder,role,payload,schema,instructions,timeout=720):
    folder.mkdir(parents=True,exist_ok=True)
    intent=dict(role=role,data=payload,contract=schema)
    record=folder/"request.json"
    previous=get(record)
    if previous is not None and previous!=intent:
        raise Blocked("attempt inputs changed")
    atomic(record,intent)
    result=folder/"result.json"
    if (folder/"success.json").exists():
        return get(result)
    atomic(folder/"schema.json",schema)
    # Codex gets an empty isolated directory and only the referenced source excerpt.
    exe=shutil.which("codex.cmd" if os.name=="nt" else "codex")
    if not exe:raise Blocked("codex not found")
    prompt=instructions+"\n"+json.dumps(payload,ensure_ascii=False)
    for attempt in range(2):
        answer=folder/f"response-{attempt}.json"
        if answer.exists():continue
        command=[exe,"exec","--skip-git-repo-check","--ephemeral","--sandbox","read-only",
                 "--output-schema","schema.json","--output-last-message",answer.name,"--json","-"]
        start=time.time()
        with (folder/f"events-{attempt}.jsonl").open("wb") as out,(folder/f"stderr-{attempt}.log").open("wb") as err:
            proc=subprocess.run(command,cwd=folder,input=prompt.encode(),stdout=out,stderr=err,
                                timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        event(home/"history.jsonl",op="codex",role=role,attempt=attempt,rc=proc.returncode,
              seconds=time.time()-start)
        if proc.returncode or not answer.is_file():continue
        obj=get(answer)
        if (not isinstance(obj,dict) or set(obj)!=set(schema["required"])
                or obj.get("parent")!=payload["parent"]):
            continue
        if any(not isinstance(obj[k],str) or not obj[k].strip()
               for k,v in schema["properties"].items() if v["type"]=="string"):
            continue
        if role=="outer":
            files=obj.get("files")
            if not isinstance(files,list) or not files or any(x not in payload["files"] for x in files):
                continue
        if role=="inner" and not obj.get("edits"):
            continue
        atomic(result,obj)
        atomic(folder/"success.json",dict(ok=True,role=role))
        return obj
    raise Blocked("no valid response from "+role+" after two attempts")
