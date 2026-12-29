"""Cold source-only recovery into an empty directory from locked Git bundles."""
from __future__ import annotations
from pathlib import Path
import subprocess

from .manifest import verify_files
from ..workspace.git import order, git
from ..store import get


def restore_sources(manifest,bundles,target):
    target=Path(target).absolute()
    bundles=Path(bundles).resolve(strict=True)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    doc=get(manifest)
    proof=verify_files(doc,bundles,deployment=False)
    pins=doc["pins"]
    files={}
    for name in doc["bundles"]:
        bundle=bundles/name
        raw=subprocess.check_output(["git","bundle","list-heads",str(bundle)],text=True)
        ids={line.split()[0] for line in raw.splitlines()}
        matches=[key for key,rev in pins.items() if rev in ids]
        if len(matches)!=1 or matches[0] in files:
            raise ValueError("ambiguous bundle references")
        files[matches[0]]=bundle
    if set(files)!=set(pins):
        raise ValueError("incomplete source set")
    for key in order(pins):
        path=target/key
        if path.resolve()!=path or (path.exists() and any(path.iterdir())):
            raise ValueError("unsafe destination")
        if key!=".":
            parent=max((p for p in pins if target/p in path.parents),key=len)
            link=path.relative_to(target/parent).as_posix()
            if git(target/parent,"rev-parse","HEAD:"+link)!=pins[key]:
                raise ValueError("parent gitlink mismatch")
        subprocess.run(["git","clone","-q","--no-checkout",str(files[key]),str(path)],check=True)
        # Remain offline even on machines with Git LFS installed; never download weights.
        git(path,"-c","filter.lfs.required=false","-c","filter.lfs.smudge=",
            "-c","filter.lfs.process=","-c","core.autocrlf=false","checkout","-q","--detach",pins[key])
        if git(path,"rev-parse","HEAD")!=pins[key]:
            raise ValueError("source identity mismatch")
    return dict(checksum=proof["checksum"],repositories=len(files),source_only=True,
                deployment_verified=False,dispatches=0)
