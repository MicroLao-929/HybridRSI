"""Offline, named multi-repository snapshots with isolated indexes."""
from pathlib import Path, PurePosixPath
import re
import subprocess


def git(root, *args):
    return subprocess.check_output(["git","-C",str(root),*map(str,args)],text=True).strip()


def validate_name(name):
    path = PurePosixPath(name)
    if (not name or not re.fullmatch(r"[A-Za-z0-9_./-]+", name) or
            path.is_absolute() or ".." in path.parts or ".git" in path.parts or
            ".npu-pool" in path.parts or path.as_posix()!=name):
        raise ValueError("unsafe repository path")
    return name


def order(names):
    names=list(names)
    if "." not in names or len(names)!=len(set(names)):
        raise ValueError("invalid repository list")
    return sorted(map(validate_name,names),key=lambda k:(len(PurePosixPath(k).parts),k))


def snapshot(root, names):
    root=Path(root).resolve()
    pins={}
    for key in order(names):
        folder=root/key
        if (folder.resolve()!=folder or Path(git(folder,"rev-parse","--show-toplevel")).resolve()!=folder
                or git(folder,"status","--porcelain","--untracked-files=normal")):
            raise ValueError(f"dirty or aliased checkout {key}")
        sha=git(folder,"rev-parse","HEAD")
        if key!=".":
            parent=max((k for k in pins if (root/k) in folder.parents),key=len)
            link=folder.relative_to(root/parent).as_posix()
            if git(root/parent,"rev-parse","HEAD:"+link)!=sha:
                raise ValueError(f"gitlink mismatch {key}")
        pins[key]=sha
    return pins


def materialize(root,dest,pins,branch,*,allowed_parent):
    root,dest=Path(root).resolve(),Path(dest).resolve()
    if (Path(allowed_parent).resolve() not in dest.parents or root in dest.parents or
            dest==root or dest in root.parents or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9/_-]*",branch)):
        raise ValueError("unsafe candidate location or branch")
    for key in order(pins):
        source,out=root/key,dest/key
        if source.resolve()!=source or out.resolve()!=out or not re.fullmatch("[a-f0-9]{40}",pins[key]):
            raise ValueError("unsafe pin")
        if not (out/".git").exists():
            if out.exists() and any(out.iterdir()):
                raise ValueError(f"nonempty path {key}")
            out.parent.mkdir(parents=True,exist_ok=True)
            git(source,"worktree","add","--quiet","-b",branch,out,pins[key])
        if (git(out,"rev-parse","HEAD")!=pins[key] or
                git(out,"rev-parse","--absolute-git-dir")==git(source,"rev-parse","--absolute-git-dir")):
            raise ValueError("wrong candidate revision or shared index")
    if snapshot(dest,pins)!=pins:
        raise ValueError("candidate does not match manifest")
    return dict(path=str(dest),branch=branch,pins=pins)
