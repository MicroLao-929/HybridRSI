"""First independent source revision. It has no scheduler or filesystem privilege."""
def propose(observation):
    # A policy recommends work; the immutable control path enforces eligibility.
    if observation["compatible"] and observation["same_graph"]:
        return "rebuild"
    if observation["compatible"]:
        return "rebuild"
    return "cold"
