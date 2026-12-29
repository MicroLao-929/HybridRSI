"""Offline commands are deliberately separate from the installed project launcher."""
import argparse
import importlib
import json
from pathlib import Path

from .store import get, atomic
from .history.events import Journal, read_events


def parser(parent):
    for name,help_text in (("campaign","Import or replay offline evidence"),
                           ("dashboard","Local observer and complete HTML export"),
                           ("onboard","Plan project adaptation (unverified)")):
        commands=parent.add_parser(name,help=help_text).add_subparsers(dest="operation",required=True)
        if name=="dashboard":
            for action in ("serve","export"):
                p=commands.add_parser(action)
                p.add_argument("--run",type=Path,required=True)
                if action=="serve":
                    p.add_argument("--port",type=int,default=0)
                    p.add_argument("--controller",type=Path,help="Explicitly opt into control of a trusted run")
                    p.add_argument("--follow",type=Path,help="Tail one local JSONL file")
                else:
                    p.add_argument("--out",type=Path,required=True)
        if name=="campaign":
            p=commands.add_parser("import")
            p.add_argument("--source",type=Path)
            p.add_argument("--history",type=Path)
            p.add_argument("--bundles",type=Path)
            p.add_argument("--dest",type=Path,required=True)
            p.add_argument("--paused",action="store_true",help="Imports are always read-only")
            p=commands.add_parser("restore-sources")
            p.add_argument("--manifest",type=Path,required=True)
            p.add_argument("--bundles",type=Path,required=True)
            p.add_argument("--dest",type=Path,required=True)
            for action in ("status","replay","dump"):
                p=commands.add_parser(action)
                p.add_argument("--run",type=Path,required=True)
                if action=="dump":
                    p.add_argument("--out",type=Path,required=True)
                elif action=="replay":
                    p.add_argument("--no-dispatch",action="store_true",help="Replay never dispatches")
        if name=="onboard":
            for action in ("plan","apply"):
                p=commands.add_parser(action)
                p.add_argument("--spec",type=Path,required=True)
                p.add_argument("--catalog",type=Path,required=True)
                p.add_argument("--out",type=Path,required=True)
                if action=="apply":
                    p.add_argument("--provider",required=True,help="Explicit trusted module:factory")


def run(args):
    op=args.operation
    if args.action=="onboard":
        from .onboarding.selection import plan, execute
        spec,catalog=get(args.spec),get(args.catalog)
        if op=="plan":
            result=plan(spec,catalog)
            atomic(args.out/"plan.json",result)
            return result
        module,entry=args.provider.split(":",1)
        return execute(args.out,spec,catalog,getattr(importlib.import_module(module),entry)())
    if op=="restore-sources":
        from .checkpoint.restore import restore_sources
        return restore_sources(args.manifest,args.bundles,args.dest)
    if op=="import":
        if args.source:
            from .history.importer import import_run
            return import_run(args.dest,args.source,history=args.history,bundles=args.bundles)
        if not args.history:
            raise ValueError("--history or --source required")
        return dict(inserted=Journal(args.dest).ingest(read_events(args.history)),access="archive")
    if not (args.run/"events.sqlite3").is_file() and not (
            op=="serve" and (args.follow or args.controller)):
        raise ValueError("initialize or import a campaign first")
    if op=="serve":
        from .dashboard.server import LocalDashboard
        with LocalDashboard(args.run,port=args.port,history=args.follow,controller=args.controller) as server:
            print(f"http://127.0.0.1:{server.server_port}/",flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return
    journal=Journal(args.run)
    if op=="dump":
        journal.dump(args.out)
        return dict(output=str(args.out))
    if op=="export":
        from .dashboard.report import report
        return report(journal,args.out)
    from .history.replay import replay
    return replay(journal,verify=op=="replay")
