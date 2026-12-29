"""Run bounded, side-effect-free RSI source decisions in a disposable process.

Only simple expressions over typed observations are exposed to a policy.
Agents can change code, not the independent process controlling the lease.
"""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def load_source(raw):
    if len(raw)>32768:raise ValueError("oversized policy")
    tree=ast.parse(raw)
    functions=[n for n in tree.body if isinstance(n,ast.FunctionDef)]
    if len(functions)!=1 or functions[0].name!="propose" or len(functions[0].args.args)!=1:
        raise ValueError("expected propose(observation)")
    name=functions[0].args.args[0].arg
    allowed=(ast.Module,ast.Expr,ast.FunctionDef,ast.arguments,ast.arg,ast.If,ast.IfExp,
             ast.Compare,ast.Eq,ast.NotEq,ast.Lt,ast.Gt,ast.LtE,ast.GtE,
             ast.Name,ast.Load,ast.Subscript,ast.Constant,ast.BoolOp,ast.And,ast.Or,
             ast.UnaryOp,ast.Not,ast.Return,ast.Dict,ast.List,ast.Tuple,ast.In,ast.NotIn)
    for node in ast.walk(tree):
        if not isinstance(node,allowed) or (isinstance(node,ast.Name) and node.id!=name):
            raise ValueError("untrusted policy operation")
    fn=functions[0]
    if fn.decorator_list or fn.args.defaults or fn.returns is not None:
        raise ValueError("unexpected signature")
    return tree


def run_child():
    inputs=json.load(sys.stdin)
    raw=Path(sys.argv[1]).read_bytes()
    tree=load_source(raw)
    scope={"__builtins__":{}}
    exec(compile(tree,"<glm54-rsi-policy>","exec"),scope)
    actions=[scope["propose"](o) for o in inputs]
    print(json.dumps(dict(sha=hashlib.sha256(raw).hexdigest(),actions=actions)))


def shadow(file,inputs):
    path=Path(file).resolve()
    proc=subprocess.run([sys.executable,"-I","-B",__file__,str(path)],input=json.dumps(inputs),
                        text=True,capture_output=True,timeout=15,check=True)
    result=json.loads(proc.stdout)
    if result["sha"]!=hashlib.sha256(path.read_bytes()).hexdigest() or len(inputs)!=len(result["actions"]):
        raise ValueError("source or action mismatch")
    for obs,action in zip(inputs,result["actions"],strict=True):
        valid={"cold"}
        if obs["compatible"]:
            valid.add("rebuild")
            if obs["same_graph"]: valid.add("keep")
        if action not in valid:
            raise ValueError("must rebuild changed graph or restart incompatible ABI")
    return result


if __name__=="__main__":
    run_child()
