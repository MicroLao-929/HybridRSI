"""Verify legacy C0 manifests without changing their identities. New locks use named roles."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..evaluation.paired import digest
from ..store import atomic, exclusive, get
from ..workspace.git import validate_name, git


def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_manifest(doc):
    body = dict(doc)
    sign = body.pop("checksum",None)
    version = body.get("schema_version",1)
    if version not in (1,2) or digest(body)!=sign:
        raise ValueError("manifest identity mismatch")
    pins = body["pins"]
    if "." not in pins or not all(re.fullmatch("[0-9a-f]{40}",v) for v in pins.values()):
        raise ValueError("invalid commits")
    for key in pins:
        validate_name(key)
    tools = body.get("tool_repos",[])
    if not set(tools)<=set(pins) or "." in tools:
        raise ValueError("invalid tool references")
    # An engine identity is independent of tool-only gitlink changes.
    return dict(schema_version=version,checksum=sign,pins=pins,tools=tools,
                origin=body.get("origin","legacy"),asset_count=len(body.get("assets",{})))


def verify_files(doc,folder,*,deployment=True):
    summary=inspect_manifest(doc)
    for filename,expected in doc.get("bundles",{}).items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.bundle",filename):
            raise ValueError("unsafe bundle")
        path=Path(folder)/filename
        if path.is_symlink() or sha(path)!=expected:
            raise ValueError("bundle changed")
    if deployment:
        for field in ("assets","deployment"):
            for path,expected in doc.get(field,{}).items():
                if sha(path)!=expected:
                    raise ValueError("missing or changed "+field)
    return summary


def archive(root, dest, pins, tag, root_name):
    """Git objects only. No recursive workspace or ignored machine state."""
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*",tag) or not re.fullmatch(r"[\w-]+",root_name):
        raise ValueError("unsafe archive identity")
    dest.mkdir(parents=True,exist_ok=True)
    out={}
    for sub,rev in pins.items():
        repo=root/validate_name(sub)
        ref="refs/tags/"+tag
        if git(repo,"tag","-l",tag):
            if git(repo,"rev-parse",ref)!=rev:
                raise ValueError("immutable tag conflict")
        else:
            git(repo,"tag",tag,rev)
        bundle=dest/((root_name if sub=="." else sub.replace("/","-"))+".bundle")
        if bundle.is_symlink() or bundle.name in out:
            raise ValueError("invalid bundle path")
        if not bundle.exists():
            git(repo,"bundle","create",bundle.resolve(),ref)
        git(repo,"bundle","verify",bundle.resolve())
        if git(repo,"bundle","list-heads",bundle.resolve()).split()[0]!=rev:
            raise ValueError("wrong archive")
        out[bundle.name]=sha(bundle)
    return out


def seal(folder, document):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    if "checksum" in document:
        raise ValueError("already signed")
    doc=dict(document,schema_version=2)
    doc["checksum"]=digest(doc)
    inspect_manifest(doc)
    with exclusive(folder/"seal.lock"):
        path=folder/"checkpoint.json"
        if path.exists() and get(path)!=doc:
            raise ValueError("checkpoint already exists with different identity")
        if not path.exists():
            atomic(path,doc)
    return doc
