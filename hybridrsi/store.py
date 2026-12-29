"""Atomic JSON state and exclusive single-writer lock."""
import time, contextlib, json, os, tempfile
from pathlib import Path
class Blocked(RuntimeError):
    pass


class Exhausted(RuntimeError):
    pass


def atomic(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',delete=False,dir=path.parent,encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)
        f.flush()
        os.fsync(f.fileno())
    Path(f.name).replace(path)


def get(path,default=None):
    return json.loads(Path(path).read_text(encoding="utf-8-sig")) if Path(path).is_file() else default


def event(path,**row):
    with Path(path).open('a',encoding='utf8') as f:
        print(json.dumps(dict(utc=time.time(),**row),allow_nan=False,ensure_ascii=False),file=f,flush=True)
        os.fsync(f.fileno())


@contextlib.contextmanager
def exclusive(path):
    if os.name=='nt':
        import msvcrt
        with open(path,'a+b') as f:
            if not f.tell(): f.write(b'0');f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            try:yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
    else:
        import fcntl
        with open(path,'a+b') as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield
