"""Atomic JSON state and exclusive single-writer lock."""
import time, contextlib, json, os, tempfile
from pathlib import Path
class Blocked(RuntimeError):
    pass


class Exhausted(RuntimeError):
    pass


def contention(exc):
    return (getattr(exc,"winerror",None) in (5,32,33) or
            (os.name=="nt" and isinstance(exc,PermissionError)
             and getattr(exc,"winerror",None) is None and exc.errno==13))


def retry_io(fn,*args,**kwargs):
    # Windows readers may briefly hold the destination without FILE_SHARE_DELETE.
    # Retry the already-synced file. Never unlink or truncate the last good snapshot.
    for attempt in range(16):
        try:
            return fn(*args,**kwargs)
        except OSError as exc:
            if not contention(exc) or attempt == 15:
                raise
            time.sleep(min(0.01 * 2**attempt, 0.5))


def atomic(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    pending=None
    try:
        with tempfile.NamedTemporaryFile('w',delete=False,dir=path.parent,encoding='utf8') as f:
            pending=Path(f.name)
            json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)
            f.flush()
            os.fsync(f.fileno())
        retry_io(pending.replace, path)
        pending=None
    finally:
        if pending is not None:
            with contextlib.suppress(OSError):
                pending.unlink(missing_ok=True)


def get(path,default=None):
    try:
        return json.loads(retry_io(Path(path).read_text,encoding="utf-8-sig"))
    except FileNotFoundError:
        return default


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
