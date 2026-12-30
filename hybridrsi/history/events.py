"""One local event store per campaign. Source files and receipts remain immutable."""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from ..evaluation.paired import digest


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def _reject(value):
    raise ValueError("invalid JSON constant " + value)


def decode(raw):
    return json.loads(raw, parse_constant=_reject)


def validate(r):
    if not isinstance(r, dict) or r.get("schema_version") not in (1, 2):
        raise ValueError("unknown event schema")
    if not all(isinstance(r.get(k), str) and r[k] for k in ("event_id", "campaign_id", "type", "at")):
        raise ValueError("missing event identity")
    if not isinstance(r.get("data"), dict):
        raise ValueError("event payload must be an object")
    if type(r.get("seq")) is not int or r["seq"] < 0:
        raise ValueError("invalid source sequence")
    return r


def read_events(path, *, tail=False):
    with Path(path).open("rb") as stream:
        for n, line in enumerate(stream, 1):
            if not line.strip():
                continue
            if tail and not line.endswith(b"\n"):
                break
            try:
                yield validate(decode(line))
            except (ValueError, UnicodeError) as exc:
                raise ValueError(f"bad history line {n}: {exc}") from exc


class Journal:
    def __init__(self, home):
        self.home = Path(home).resolve()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.home / "events.sqlite3"
        with contextlib.closing(sqlite3.connect(self.path,timeout=10)) as db:
            db.execute("pragma journal_mode=WAL")
            db.executescript("""
              create table if not exists events(
                seq integer primary key, id text not null unique,
                campaign text not null, hash text not null, entry text not null,
                received real not null);
              create table if not exists offsets(
                source text primary key, identity text, cursor integer, prefix text);
              create table if not exists commands(
                id text primary key, action text, revision integer, status text, result text);
              create table if not exists controller_wakeup(
                id integer primary key check(id=1), port integer);
              create table if not exists control(
                id integer primary key check(id=1), revision integer, state text);
            """)

    @contextlib.contextmanager
    def connect(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("begin immediate" if write else "begin")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def insert(db, record):
        validate(record)
        data = dict(record)
        key = data["event_id"]
        # The local cursor is independent of the producer's sequence.
        data["seq"] = data.pop("source_seq", data["seq"])
        h = digest(data)
        old = db.execute("select hash from events where id=?", (key,)).fetchone()
        if old:
            if old[0] != h:
                raise ValueError("conflicting event " + key)
            return 0
        head = db.execute("select campaign from events limit 1").fetchone()
        if head and head[0] != data["campaign_id"]:
            raise ValueError("mixed campaign")
        db.execute("insert into events(id,campaign,hash,entry,received) values(?,?,?,?,?)",
                   (key, data["campaign_id"], h, json.dumps(data, ensure_ascii=False, allow_nan=False), time.time()))
        return 1

    def ingest(self, rows):
        with self.connect(write=True) as db:
            return sum(self.insert(db, item) for item in rows)

    def append(self, kind, payload, *, identity, campaign, at=None, number=None, source="controller", db=None):
        if db is None:
            with self.connect(write=True) as writer:
                return self.append(kind, payload, identity=identity, campaign=campaign,
                                   at=at, number=number, source=source, db=writer)
        if at is None:
            old = db.execute("select entry from events where id=?", (identity,)).fetchone()
            at = decode(old[0])["at"] if old else now()
        return self.insert(db, dict(schema_version=2, event_id=identity, campaign_id=campaign,
                           at=at, type=kind, round_id=number, key=identity, source=source, seq=0, data=payload))

    def follow(self, path):
        """Commit the byte offset with complete records. Replaced files replay idempotently."""
        path = Path(path).resolve(strict=True)
        source = str(path)
        with path.open("rb") as f, self.connect(write=True) as db:
            st = os.fstat(f.fileno())
            identity = f"{st.st_dev}:{st.st_ino}"
            old = db.execute("select * from offsets where source=?", (source,)).fetchone()
            pos = 0
            if old and old["identity"] == identity and st.st_size >= old["cursor"]:
                end = old["cursor"]
                f.seek(max(0, end-512))
                if hashlib.sha256(f.read(min(512,end))).hexdigest() == old["prefix"]:
                    pos = end
            f.seek(pos)
            added = 0
            while True:
                raw = f.readline()
                if not raw.endswith(b"\n"):
                    break
                if raw.strip():
                    try:
                        added += self.insert(db, decode(raw))
                    except ValueError as exc:
                        raise ValueError(f"history conflict at byte {pos}") from exc
                pos = f.tell()
            f.seek(max(0,pos-512))
            prefix = hashlib.sha256(f.read(min(512,pos))).hexdigest()
            db.execute("insert or replace into offsets values(?,?,?,?)", (source,identity,pos,prefix))
            return added

    @staticmethod
    def records(db, after=0, limit=-1):
        for r in db.execute("select seq,entry from events where seq>? order by seq limit ?", (after,limit)):
            entry = decode(r[1])
            yield dict(entry, source_seq=entry["seq"], seq=r[0])

    def dump(self, path):
        path = Path(path)
        if path.resolve() == self.path or path.suffix.lower()!=".jsonl" or path.is_symlink():
            raise ValueError("invalid export destination")
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db, tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            for record in self.records(db):
                f.write((json.dumps(record,ensure_ascii=False,allow_nan=False)+"\n").encode())
        Path(f.name).replace(path)
