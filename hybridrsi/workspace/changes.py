"""Stage a reviewed change across independent worktrees, publishing the parent last."""
from __future__ import annotations

import ast
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

from ..evaluation.paired import digest
from ..store import Blocked
from .git import git, validate_name, snapshot


def identity(patch):
    if patch.get("schema_version")==2:
        return digest([patch["parent"],patch["edits"]])
    return digest([patch["parent"],patch["file"],patch["old"],patch["new"]])


def edit_text(old, edit):
    action=edit["action"]
    before=edit.get("before_sha")
    if action=="add":
        if old is not None or before not in (None,"") or edit["old"] or not edit["new"]:
            raise ValueError("new path already exists or invalid create")
        new=edit["new"]
    else:
        if old is None or before!=hashlib.sha256(old).hexdigest():
            raise ValueError("source drift: "+edit["file"])
        if action=="delete":
            if edit["new"] or edit["old"]:
                raise ValueError("delete must bind the whole file by SHA")
            return None
        text=old.decode("utf8")
        if action!="edit" or not edit["old"] or text.count(edit["old"])!=1 or edit["old"]==edit["new"]:
            raise ValueError("missing, ambiguous or empty edit")
        new=text.replace(edit["old"],edit["new"],1)
    if "\0" in new or not new.strip():
        raise ValueError("empty or binary source")
    if edit["file"].endswith(".py"):
        ast.parse(new)
    return new.encode("utf8")


def _command(repo,*args,env=None,raw=None):
    return subprocess.check_output(["git","-C",str(repo),*args],input=raw,env=env).decode().strip()


def _entry(repo,revision,rel):
    line=git(repo,"ls-tree",revision,"--",rel)
    if not line:
        return None,None
    meta,name=line.split("\t",1)
    mode,kind,sha=meta.split()
    if name!=rel or kind!="blob" or mode not in ("100644","100755"):
        raise ValueError("not an editable blob")
    return mode,subprocess.check_output(["git","-C",str(repo),"cat-file","blob",sha])


def prepare(root,pins,patch,resolve):
    changes={}
    for edit in patch["edits"]:
        repo,rel,build=resolve(edit["file"])
        validate_name(repo)
        validate_name(rel)
        key=(repo,rel)
        if key not in changes:
            mode,raw=_entry(root/repo,pins[repo],rel)
            changes[key]=[mode or "100644",raw,raw,build]
        item=changes[key]
        if item[1]!=item[2] and edit["action"]!="edit":
            raise ValueError("cannot mix edit and deletion")
        current=edit_text(item[1],edit)
        if item[1]==item[2]:
            item[2]=current
        else:
            if current is None or item[2] is None:
                raise ValueError("conflicting edit")
            previous=item[2].decode()
            if previous.count(edit["old"])!=1:
                raise ValueError("overlapping edit")
            merged=previous.replace(edit["old"],edit["new"],1)
            if rel.endswith(".py"):
                ast.parse(merged)
            item[2]=merged.encode()
    if not changes or any(v[1]==v[2] for v in changes.values()):
        raise ValueError("empty change set")
    return changes


def _tree(repo,base,entries):
    with tempfile.TemporaryDirectory() as td:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(td)/"index"))
        _command(repo,"read-tree",base,env=env)
        for name,(mode,blob) in sorted(entries.items()):
            if blob is None:
                _command(repo,"update-index","--force-remove","--",name,env=env)
            else:
                obj=blob if mode=="160000" else _command(repo,"hash-object","-w","--stdin",raw=blob)
                _command(repo,"update-index","--add","--cacheinfo",f"{mode},{obj},{name}",env=env)
        _command(repo,"diff","--cached","--check",base,env=env)
        return _command(repo,"write-tree",env=env)


def _change_head(repo,before,after):
    # No force checkout or reset. Reject a dirty index and preserve unrelated files.
    git(repo,"read-tree","-u","-m",before,after)
    try:
        git(repo,"update-ref","HEAD",after,before)
    except BaseException:
        git(repo,"read-tree","-u","-m",after,before)
        raise


def stage(root,pins,patch,resolve,*,recover=False):
    root=Path(root).resolve()
    if pins["."]!=patch["parent"]:
        raise ValueError("stale parent")
    changes=prepare(root,pins,patch,resolve)
    entries={}
    for (repo,path),(mode,old,new,build) in changes.items():
        entries.setdefault(repo,{})[path]=(mode,new)
    entries.setdefault(".",{})
    expected=dict(pins)
    if not recover and snapshot(root,pins)!=pins:
        raise ValueError("incorrect candidate root")
    order=sorted(set(entries)-{"."})+["."]
    for key in order:
        repo=root/key
        tree=_tree(repo,pins[key],entries[key])
        if recover:
            new=git(repo,"rev-parse","HEAD")
            if git(repo,"rev-parse","HEAD^")!=pins[key] or git(repo,"rev-parse","HEAD^{tree}")!=tree:
                raise Blocked("candidate tree or parent differs from reviewed changes")
        else:
            new=git(repo,"commit-tree",tree,"-p",pins[key],"-m","RSI trial "+identity(patch)[:16])
        expected[key]=new
        if key!=".":
            entries["."][key]=("160000",new)
    completed=[]
    try:
        if not recover:
            for key in order:
                _change_head(root/key,pins[key],expected[key])
                completed.append(key)
        if snapshot(root,pins)!=expected:
            raise Blocked("unrelated change in staged workspace")
    except BaseException:
        for key in reversed(completed):
            _change_head(root/key,expected[key],pins[key])
        raise
    return dict(pins=expected,source=identity(patch),needs_build=any(v[3] for v in changes.values()),
                affected=sorted(set(e["file"] for e in patch["edits"])))
