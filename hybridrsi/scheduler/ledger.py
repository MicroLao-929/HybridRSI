"""Deduplicate real lease attempts. Queued time is not a charge."""
import math
from ..store import Blocked
def charge(rows,now):
    amounts={}
    for r in rows:
        if r['exit_code']==75:continue
        key=(r['reservation_id'],r['attempt'],r['lease_id'])
        if not all(key) or r['started_at'] is None:
            raise Blocked("missing attempt identity")
        if r['ended_at'] is None:
            if r['outcome']!='running':raise Blocked("incomplete lease record")
            seconds=now-r['started_at']
        else:
            if r['runtime_s'] is None:raise Blocked("missing runtime")
            seconds=r['runtime_s']
        if seconds<0 or not math.isfinite(seconds):raise Blocked("bad clock")
        if key in amounts and amounts[key]!=seconds:raise Blocked("conflicting receipt")
        amounts[key]=seconds
    return sum(amounts.values())
