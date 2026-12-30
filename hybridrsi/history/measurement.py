"""Publish the candidate measurement associated with a single round decision."""
import math
from statistics import mean

from ..evaluation.paired import PairedDecision, pairs_ok, require


def round_measurement(verdict, sample=None):
    """Prefer the final decision's B arms. Never average across rounds or phases."""
    if verdict.get("contract")=="adaptive-v1":
        from ..evaluation.adaptive import judge
        require(sample is not None,"missing arm evidence")
        if verdict.get("scope")=="screen":
            from ..evaluation.adaptive import screen
            d=screen(sample["rows"],sample["policy"],verdict["rejection_bp"])
            require(d["action"]=="rejected" and not verdict.get("promote") and
                    d["gain"]==verdict["gain"],"screen cannot be promoted")
            return dict(comparison=dict(phase="quick_reject",a=d["a"],b=d["b"],pairs=1),
                        candidate_ms=d["b"]["tpot_ms"],performance_verified=False,gain=d["gain"])
        d=judge(sample["rows"],sample["policy"],parts=sample.get("parts"))
        require(d["gain"]==verdict["gain"] and d["pairs"]==verdict["pairs"],"changed adaptive result")
        return dict(comparison=dict(phase="adaptive",pairs=d["pairs"],a=d["a"],b=d["b"]),
                    candidate_ms=d["b"]["tpot_ms"],performance_verified=True,gain=d["gain"])
    confirmed = "gain" in verdict
    gain = verdict.get("gain" if confirmed else "screen_gain")
    if gain is None or not math.isfinite(gain):
        return {}
    if sample is None:
        # Some adapters persist only the verified aggregate in the verdict.
        ms = verdict.get("candidate_ms")
        if confirmed and isinstance(ms, (float, int)) and 0 < ms < math.inf:
            return dict(phase="confirm", candidate_ms=ms, performance_verified=True, gain=gain)
        return {}

    rows = sample["rows"]
    if confirmed:
        # Confirmation ends with N paired A/B measurements in either order.
        # The preceding native anchor and A/A calibration do not belong to them.
        count = verdict.get("n", 0)
        require(type(count) is int and count >= 3 and len(rows) >= 2 * count, "incomplete confirmation")
        tail = rows[-2 * count:]
        pairs = []
        for i in range(0, len(tail), 2):
            x, y = tail[i:i+2]
            pairs.append((y, x) if x["role"] == "candidate" else (x, y))
        pairs_ok(pairs, ("incumbent", "candidate"))
        require(pairs[0][1]["fingerprint"] == verdict["candidate"], "wrong confirmed candidate")
    else:
        a, b = rows
        PairedDecision().screen(a, b)
        pairs = [(a, b)]

    def metrics(side):
        return {k: mean(p[side][k] for p in pairs) for k in ("tpot_ms", "ttft_ms")}

    a, b = metrics(0), metrics(1)
    ms = b["tpot_ms"]
    require(math.isclose(1-ms/a["tpot_ms"], gain, abs_tol=1e-10), "round gain differs")
    if confirmed and "candidate_ms" in verdict:
        require(math.isclose(ms, verdict["candidate_ms"], abs_tol=1e-10), "candidate TPOT differs")
    phase = "confirm" if confirmed else "screen"
    return dict(comparison=dict(phase=phase, pairs=len(pairs), a=a, b=b),
                performance_verified=True, gain=gain, **({"candidate_ms": ms} if confirmed else {}))


def reference_metrics(rows):
    """Only the verified, frozen reference pair can supply initial and native lines."""
    if not isinstance(rows,list):
        return {}
    pair={}
    for row in rows:
        if not isinstance(row,dict) or row.get("verified") is not True:
            continue
        name={"candidate":"initial","native":"native"}.get(row.get("role"))
        ms=row.get("tpot_ms")
        if name and type(ms) in (int,float) and 0<ms<math.inf:
            if name in pair:
                return {}
            pair[name]={k:row[k] for k in ("tpot_ms","ttft_ms","verified") if k in row}
    return pair
