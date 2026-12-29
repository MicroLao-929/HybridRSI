import time
from pathlib import Path
from ..control import Board, submit
from ..experiment import _write
from ..evaluation.paired import digest, require

class Epoch:
    """A fresh inbox for each attempt. Durable history lives outside the worker."""
    def __init__(self, root, seq, project="campaign", timeout=48*3600):
        self.path=Path(root)/f"board-{seq:06d}"
        self.board=Board(self.path,time.time()+timeout,project)

    def dispatch(self,head,proposal,receipt):
        fingerprint=digest(proposal)
        require(proposal["parent"]==head and len(proposal["why"].strip())>0,"stale proposal")
        # Requests go through the same revision-aware inbox as agent try.
        # Submit after the board publishes the waiting revision.
        import threading
        error=[]
        def request():
            try:
                if not ready.wait(15):
                    raise TimeoutError("board not ready")
                submit(self.path,"try",fingerprint,proposal["why"],self.board.state["revision"])
            except Exception as exc:
                error.append(exc)
                submit(self.path,"stop")
        ready=threading.Event()
        update=self.board.update
        def notify(stage,**changes):
            update(stage,**changes)
            if stage=="waiting":ready.set()
        self.board.update=notify
        t=threading.Thread(target=request,daemon=True)
        t.start()
        try:
            decision=self.board.wait(head,[fingerprint],observation=receipt)
        finally:
            t.join(20)
            self.board.update=update
        if error:raise error[0]
        require(decision.get("candidate")==fingerprint,"mismatched request")
        _write(self.path/"proposal.json",proposal)
        return decision

    def finish(self,head,result):
        won=result.get("promote",False)
        self.board.decision(won,head,result)
        self.board.finish("finished")
