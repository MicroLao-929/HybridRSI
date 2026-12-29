"""Versioned strategy selection with evidence and explicit activation."""
from __future__ import annotations

from ..evaluation.paired import digest, strategy_trial
from ..history.events import decode
from ..store import Blocked


class Evolution:
    def __init__(self, journal, campaign):
        self.journal=journal
        self.campaign=campaign

    def append(self, kind, evo, **data):
        return self.journal.append(kind,dict(evolution_id=evo,**data),
            identity=f"evolution:{evo}:{kind}",campaign=self.campaign)

    def evaluate(self, component, before, after, metric, *, hypothesis, scope):
        key=digest([component,before,after,metric,hypothesis,scope])
        self.append("evolution_proposed",key,component=component,parent_version=before["version"],
                    candidate_version=after["version"],hypothesis=hypothesis)
        result=strategy_trial(before,after,metric)
        self.append("evolution_evaluated",key,metric=metric,timing_scope=scope,baseline=before[metric],
                    trial=after[metric],holdout_digest=before["holdout"],budget=before["budget"])
        self.append("evolution_decided",key,verdict=result,engine_changed=False)
        return key,result

    def activate(self,key,*,active,expected_round,rollback=False):
        # Both state check and pointer change take place in the same writer transaction.
        with self.journal.connect(write=True) as db:
            def lookup(kind):
                row=db.execute("select entry from events where id=?",(f"evolution:{key}:{kind}",)).fetchone()
                if row is None:
                    raise Blocked("missing evolution evidence")
                return decode(row[0])["data"]
            proposal=lookup("evolution_proposed")
            if not lookup("evolution_decided")["verdict"]["promote"]:
                raise Blocked("not approved")
            component=proposal["component"]
            db.execute("create table if not exists policies(component text primary key, version text)")
            previous=db.execute("select version from policies where component=?",(component,)).fetchone()
            if previous and previous[0]!=active:
                raise Blocked("concurrent policy change")
            prior,version=proposal["parent_version"],proposal["candidate_version"]
            if rollback:
                if not previous:
                    raise Blocked("never active")
                prior,version=version,prior
            if active!=prior:
                raise Blocked("wrong active version")
            row=db.execute("select entry from events where campaign=? order by seq desc",(self.campaign,))
            boundary=next((q["data"] for q in map(lambda x: decode(x[0]),row)
                           if q["type"] in ("round_boundary","round_started")),None)
            if not boundary or boundary["round"]!=expected_round or boundary.get("active",True):
                raise Blocked("not at an idle round boundary")
            kind="evolution_rolled_back" if rollback else "evolution_activated"
            self.journal.append(kind,dict(evolution_id=key,component=component,previous_version=prior,
                                active_version=version,effective_round=expected_round+1),
                                identity=f"evolution:{key}:{kind}",campaign=self.campaign,db=db)
            db.execute("insert or replace into policies values(?,?)",(component,version))
            return version
