"""Chief durable state. SQLite owns transitions; hc owns real execution facts."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import sqlite3
import time
import uuid


class Conflict(RuntimeError):
    pass


# rook: create/link/update the Rook Task and its collaboration writes; accept: Rook accept/return.
AUTHORITY={"send","launch","worktree","merge","rook","accept"}
# v7 adds Rook links; an RC6 Chief (max 6) refuses to open a v7 profile and so cannot bypass the Rook gate.
SCHEMA_VERSION=10


def now():
    return time.time()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def decode(value):
    return json.loads(value) if value else None


def native_key(value):
    import re
    m=re.fullmatch(r"(claude|codex):(id|thread):([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",value or "",re.I)
    return m.group(1).lower()+":id:"+m.group(3).lower() if m else None


SCHEMA = """
CREATE TABLE IF NOT EXISTS chief (
  slot INTEGER PRIMARY KEY CHECK(slot=1), id TEXT NOT NULL,
  generation INTEGER NOT NULL DEFAULT 0,
  mode TEXT NOT NULL CHECK(mode IN ('auto','manual','stopped')),
  binding TEXT, health TEXT NOT NULL DEFAULT 'unbound', observed_at REAL, activated_at REAL,
  native_session TEXT, worktree TEXT NOT NULL DEFAULT '', transfer_id TEXT
);
CREATE TABLE IF NOT EXISTS topics (
  id TEXT PRIMARY KEY, goal TEXT NOT NULL, brief TEXT NOT NULL DEFAULT '',
  cursor INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, updated REAL NOT NULL,
  source TEXT, cursor_wake TEXT
);
CREATE TABLE IF NOT EXISTS todos (
  id TEXT PRIMARY KEY, goal TEXT NOT NULL, acceptance TEXT NOT NULL,
  priority INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL CHECK(status IN ('pending','active','reviewing','blocked','completed','cancelled')),
  mode TEXT NOT NULL CHECK(mode IN ('auto','manual','paused')),
  revision INTEGER NOT NULL DEFAULT 1, authority TEXT NOT NULL, next_action TEXT NOT NULL,
  evidence TEXT NOT NULL DEFAULT '[]', decision TEXT, updated REAL NOT NULL,
  project TEXT NOT NULL DEFAULT '', spec_ref TEXT NOT NULL DEFAULT '',
  depends_on TEXT NOT NULL DEFAULT '[]', decision_id TEXT, decision_basis TEXT,
  decision_answer TEXT, topic_id TEXT REFERENCES topics(id)
);
CREATE TABLE IF NOT EXISTS workers (
  todo_id TEXT NOT NULL REFERENCES todos(id), address TEXT NOT NULL UNIQUE,
  binding TEXT NOT NULL, observed TEXT, progress_at REAL NOT NULL,
  worktree TEXT NOT NULL DEFAULT '', joined_at REAL,
  worker_id TEXT, native_session TEXT, route_state TEXT NOT NULL DEFAULT 'bound',
  PRIMARY KEY(todo_id,address)
);
CREATE TABLE IF NOT EXISTS wakes (
  id TEXT PRIMARY KEY, generation INTEGER NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('sending','awaiting','uncertain','running','settled','abandoned')),
  created REAL NOT NULL, updated REAL NOT NULL, receipt TEXT, summary TEXT,
  claim_turn INTEGER, claimed INTEGER NOT NULL DEFAULT 0, recoveries INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_wake ON wakes((1))
 WHERE state IN ('sending','awaiting','uncertain','running');
CREATE TABLE IF NOT EXISTS inbox (
  id TEXT PRIMARY KEY, todo_id TEXT REFERENCES todos(id), kind TEXT NOT NULL,
  payload TEXT NOT NULL, created REAL NOT NULL, wake_id TEXT REFERENCES wakes(id),
  settled INTEGER NOT NULL DEFAULT 0, disposition TEXT, topic_id TEXT REFERENCES topics(id)
);
CREATE TABLE IF NOT EXISTS timers (
  id TEXT PRIMARY KEY, todo_id TEXT REFERENCES todos(id), due REAL NOT NULL,
  payload TEXT NOT NULL, fired INTEGER NOT NULL DEFAULT 0,
  cancelled INTEGER NOT NULL DEFAULT 0, topic_id TEXT REFERENCES topics(id)
);
CREATE TABLE IF NOT EXISTS actions (
  id TEXT PRIMARY KEY, wake_id TEXT REFERENCES wakes(id), todo_id TEXT NOT NULL REFERENCES todos(id),
  generation INTEGER NOT NULL, revision INTEGER NOT NULL, kind TEXT NOT NULL,
  target TEXT NOT NULL, intent TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('prepared','unknown','confirmed','absent','cancelled')),
  receipt TEXT, updated REAL NOT NULL, association TEXT,
  sender TEXT NOT NULL DEFAULT 'chief', created REAL,
  worker_id TEXT, native_session TEXT
);
CREATE TABLE IF NOT EXISTS outbox (
  id TEXT PRIMARY KEY, todo_id TEXT REFERENCES todos(id),
  kind TEXT NOT NULL, body TEXT NOT NULL, created REAL NOT NULL,
  seen INTEGER NOT NULL DEFAULT 0, notice TEXT
);
CREATE TABLE IF NOT EXISTS group_inputs (
  id TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS group_streams (
  member TEXT PRIMARY KEY, session_id TEXT NOT NULL, path TEXT NOT NULL,
  format TEXT NOT NULL, cursor INTEGER NOT NULL DEFAULT 0,
  inode TEXT NOT NULL DEFAULT '', relation TEXT
);
CREATE TABLE IF NOT EXISTS group_native (
  id TEXT PRIMARY KEY, member TEXT NOT NULL, todo_id TEXT REFERENCES todos(id),
  role TEXT NOT NULL, address TEXT NOT NULL, session_id TEXT,
  kind TEXT NOT NULL, body TEXT NOT NULL, source TEXT NOT NULL,
  relation TEXT, created REAL NOT NULL, captured REAL NOT NULL, worker_id TEXT
);
CREATE INDEX IF NOT EXISTS group_native_time ON group_native(created,id);
CREATE TABLE IF NOT EXISTS binding_history (
  id TEXT PRIMARY KEY, member_id TEXT NOT NULL, todo_id TEXT,
  binding TEXT NOT NULL, native_session TEXT, joined_at REAL, retired_at REAL NOT NULL,
  reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS binding_history_member ON binding_history(member_id);
CREATE TABLE IF NOT EXISTS launch_profiles (
  name TEXT PRIMARY KEY, argv TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, scope TEXT NOT NULL,
  body TEXT NOT NULL, source TEXT NOT NULL, updated REAL NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS waits (
  id TEXT PRIMARY KEY, todo_id TEXT NOT NULL REFERENCES todos(id), topic_id TEXT REFERENCES topics(id),
  condition TEXT NOT NULL, due REAL NOT NULL, generation INTEGER NOT NULL, wake_id TEXT,
  opened REAL NOT NULL, closed REAL, closed_by TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_wait ON waits(todo_id) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS watches (
  todo_id TEXT PRIMARY KEY REFERENCES todos(id), topic_id TEXT NOT NULL REFERENCES topics(id), armed REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS topic_reads (
  wake_id TEXT NOT NULL REFERENCES wakes(id), topic_id TEXT NOT NULL REFERENCES topics(id), upto INTEGER NOT NULL,
  PRIMARY KEY(wake_id,topic_id)
);
"""

# An explicit external wait is answered by its due check or a real change. These routine
# observations of an unchanged wait are recorded for the Topic history but never wake the Chief.
WAIT_QUIET={"worker.inspect","rook.unavailable"}
# A user's input, a Spec version change or the due check releases the wait it answers.
WAIT_RELEASE={"decision.answered","todo.changed","rook.spec_changed","human.takeover","wait.due"}


# A quiet settlement has no wake outbox entry. Only pure inspection events
# qualify; a user/worker/decision event or an effect is never routine patrol.
# Reuse the durable journal rather than classify the model's prose.
QUIET_PATROL_WAKES = """SELECT w.id FROM wakes w
 WHERE w.state='settled'
 AND NOT EXISTS (SELECT 1 FROM outbox o WHERE o.id='wake:'||w.id)
 AND NOT EXISTS (SELECT 1 FROM actions a WHERE a.wake_id=w.id)
 AND EXISTS (SELECT 1 FROM inbox i WHERE i.wake_id=w.id)
 AND NOT EXISTS (SELECT 1 FROM inbox i WHERE i.wake_id=w.id
                 AND i.kind NOT IN ('timer.due','worker.inspect','wait.due'))"""


class Store:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        # The state directory is personal data, not a repository or shared workspace.
        if self.root.stat().st_mode & 0o077:
            raise Conflict("state directory must be private (chmod 700)")
        self.db = sqlite3.connect(self.root / "chief.db", timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        from . import lifecycle, delivery, rook
        if self.db.execute("PRAGMA user_version").fetchone()[0]>SCHEMA_VERSION:
            raise Conflict("state schema is newer than this Chief")
        self.db.executescript(SCHEMA+lifecycle.DDL+delivery.DDL+rook.DDL)
        with self.tx(allow_frozen=True):
            version=self.db.execute("PRAGMA user_version").fetchone()[0]
            if version>SCHEMA_VERSION:
                raise Conflict("state schema is newer than this Chief")
            if version==0:
                # Preserve profiles from the initial prototype. New databases
                # already contain these columns.
                for table,column,decl in (("inbox","disposition","TEXT"),("timers","cancelled","INTEGER NOT NULL DEFAULT 0")):
                    columns={r[1] for r in self.db.execute("PRAGMA table_info("+table+")")}
                    if column not in columns:
                        self.db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+decl)
                self.db.execute("UPDATE timers SET cancelled=1 WHERE fired=0 AND todo_id IN (SELECT id FROM todos WHERE status IN ('completed','cancelled'))")
                self.db.execute("UPDATE inbox SET settled=1,disposition='terminal todo during upgrade' WHERE settled=0 AND wake_id IS NULL AND todo_id IN (SELECT id FROM todos WHERE status IN ('completed','cancelled'))")
                self.db.execute("PRAGMA user_version=1")
            if version<2:
                additions=(("chief","observed_at","REAL"),
                           ("todos","project","TEXT NOT NULL DEFAULT ''"),
                           ("todos","spec_ref","TEXT NOT NULL DEFAULT ''"),
                           ("todos","depends_on","TEXT NOT NULL DEFAULT '[]'"),
                           ("todos","decision_id","TEXT"),("todos","decision_basis","TEXT"),
                           ("todos","decision_answer","TEXT"),
                           ("workers","worktree","TEXT NOT NULL DEFAULT ''"),
                           ("actions","association","TEXT"))
                for table,column,decl in additions:
                    if column not in {r[1] for r in self.db.execute("PRAGMA table_info("+table+")")}:
                        self.db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+decl)
                for r in self.rows("SELECT id FROM todos WHERE decision IS NOT NULL AND decision<>'' AND decision_id IS NULL"):
                    self.db.execute("UPDATE todos SET decision_id=? WHERE id=?",(uuid.uuid4().hex,r["id"]))
                self.db.execute("PRAGMA user_version=2")
            if version<3:
                for table,column,decl in (("chief","activated_at","REAL"),("workers","joined_at","REAL"),
                                          ("actions","sender","TEXT NOT NULL DEFAULT 'chief'"),("actions","created","REAL")):
                    if column not in {r[1] for r in self.db.execute("PRAGMA table_info("+table+")")}:
                        self.db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+decl)
                self.db.execute("UPDATE chief SET activated_at=? WHERE activated_at IS NULL AND binding IS NOT NULL",(now(),))
                self.db.execute("UPDATE workers SET joined_at=? WHERE joined_at IS NULL",(now(),))
                self.db.execute("UPDATE actions SET created=updated WHERE created IS NULL")
                self.db.execute("PRAGMA user_version=3")
            if version<4:
                additions=(("chief","native_session","TEXT"),("chief","worktree","TEXT NOT NULL DEFAULT ''"),
                           ("workers","worker_id","TEXT"),("workers","native_session","TEXT"),
                           ("actions","worker_id","TEXT"),("actions","native_session","TEXT"),
                           ("group_native","worker_id","TEXT"))
                for table,column,decl in additions:
                    if column not in {r[1] for r in self.db.execute("PRAGMA table_info("+table+")")}:
                        self.db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+decl)
                import hashlib
                for w in self.rows("SELECT * FROM workers"):
                    b=decode(w["binding"]);wid=w["worker_id"] or "w-"+uuid.uuid4().hex
                    mk=hashlib.sha256(encode(("worker",w["todo_id"],b,w["joined_at"])).encode()).hexdigest()
                    stream=self.row("SELECT format,session_id FROM group_streams WHERE member=?",(mk,))
                    sid=(stream["format"]+":id:"+stream["session_id"]) if stream else native_key(b.get("session"))
                    self.db.execute("UPDATE workers SET worker_id=?,native_session=? WHERE address=?",(wid,sid,w["address"]))
                    self.db.execute("UPDATE actions SET worker_id=?,native_session=? WHERE kind='send' AND todo_id=? AND target=?",(wid,sid,w["todo_id"],w["binding"]))
                    self.db.execute("UPDATE group_native SET worker_id=? WHERE member=?",(wid,mk))
                c=self.row("SELECT * FROM chief WHERE slot=1")
                if c and c["binding"]:
                    b=decode(c["binding"])
                    mk=hashlib.sha256(encode(("chief",None,b,c["activated_at"])).encode()).hexdigest()
                    stream=self.row("SELECT format,session_id FROM group_streams WHERE member=?",(mk,))
                    sid=(stream["format"]+":id:"+stream["session_id"]) if stream else native_key(b.get("session"))
                    self.db.execute("UPDATE chief SET native_session=? WHERE slot=1",(sid,))
                self.db.execute("PRAGMA user_version=4")
            if version<5:
                for table,column,decl in (("chief","transfer_id","TEXT"),("workers","route_state","TEXT NOT NULL DEFAULT 'bound'")):
                    if column not in {r[1] for r in self.db.execute("PRAGMA table_info("+table+")")}:
                        self.db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+decl)
                self.db.execute("PRAGMA user_version=5")
            if version<6:self.db.execute("PRAGMA user_version=6")
            if version<7:
                # v7: Rook link tables (created above) and the Rook Spec version each effect was admitted against.
                if "rook_spec" not in {r[1] for r in self.db.execute("PRAGMA table_info(actions)")}:
                    self.db.execute("ALTER TABLE actions ADD COLUMN rook_spec TEXT")
                self.db.execute("PRAGMA user_version=7")
            if version<8:
                # v8: a Topic owns the direction, brief and event cursor; a Todo is one task under it.
                if "topic_id" not in {r[1] for r in self.db.execute("PRAGMA table_info(todos)")}:
                    self.db.execute("ALTER TABLE todos ADD COLUMN topic_id TEXT REFERENCES topics(id)")
                self.db.execute("PRAGMA user_version=8")
            if version<9:
                # v9: an inbox event records the Topic it belonged to when it happened, so moving a
                # Todo later cannot re-attribute or replay its history.
                if "topic_id" not in {r[1] for r in self.db.execute("PRAGMA table_info(inbox)")}:
                    self.db.execute("ALTER TABLE inbox ADD COLUMN topic_id TEXT REFERENCES topics(id)")
                    self.db.execute("UPDATE inbox SET topic_id=(SELECT topic_id FROM todos WHERE todos.id=inbox.todo_id)"
                                    " WHERE topic_id IS NULL")
                self.db.execute("PRAGMA user_version=9")
            if version<10:
                # v10: explicit waits/watches, Topic provenance and a settle-guarded cursor, Topic check-ins, notices.
                for table,column,decl in (("topics","source","TEXT"),("topics","cursor_wake","TEXT"),
                                          ("timers","topic_id","TEXT REFERENCES topics(id)"),("outbox","notice","TEXT")):
                    if column not in {r[1] for r in self.db.execute("PRAGMA table_info("+table+")")}:
                        self.db.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+decl)
                self.db.execute("PRAGMA user_version=10")
            self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS workers_logical_id ON workers(worker_id)")
            self.db.execute("INSERT OR IGNORE INTO chief(slot,id,mode) VALUES(1,?,'stopped')",
                            (uuid.uuid4().hex,))
        os.chmod(self.root / "chief.db", 0o600)

    def close(self):
        self.db.close()

    @contextmanager
    def tx(self,allow_frozen=False):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if not allow_frozen and self.db.execute("SELECT transfer_id FROM chief WHERE slot=1").fetchone()[0]:
                raise Conflict("profile exported; source is fenced")
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        else:
            self.db.execute("COMMIT")

    def row(self, query, args=()):
        row = self.db.execute(query, args).fetchone()
        return dict(row) if row else None

    def rows(self, query, args=()):
        return [dict(r) for r in self.db.execute(query, args)]

    def profile(self):
        r = self.row("SELECT * FROM chief WHERE slot=1")
        r["binding"] = decode(r["binding"])
        return r

    def open_wake(self):
        return self.row("SELECT * FROM wakes WHERE state IN ('sending','awaiting','uncertain','running')")

    def topics(self):
        return self.rows("SELECT * FROM topics ORDER BY updated DESC,id")

    def topic(self, topic_id):
        r = self.row("SELECT * FROM topics WHERE id=?", (topic_id,))
        if not r:
            raise Conflict("unknown topic: " + topic_id)
        r["todos"] = [x["id"] for x in self.rows(
            "SELECT id FROM todos WHERE topic_id=? ORDER BY priority DESC,updated DESC,id", (topic_id,))]
        return r

    def create_topic(self, topic_id, goal, brief="", generation=None):
        if not topic_id.strip() or not goal.strip():
            raise Conflict("topic id and goal are required")
        if generation is not None:
            raise Conflict("an automatic Chief cannot create a Topic direction; ask the user")
        with self.tx():
            if self.row("SELECT id FROM topics WHERE id=?", (topic_id,)):
                raise Conflict("topic id already used")
            self.db.execute("INSERT INTO topics(id,goal,brief,cursor,created,updated) VALUES(?,?,?,0,?,?)",
                            (topic_id, goal, brief, now(), now()))
        return self.topic(topic_id)

    def change_topic(self, topic_id, brief=None, goal=None, generation=None):
        if goal is not None and not goal.strip():
            raise Conflict("topic goal cannot be empty")
        with self.tx():
            t = self.topic(topic_id)
            if brief is None and goal is None:
                raise Conflict("nothing to change")
            if goal is not None and generation is not None:
                raise Conflict("an automatic Chief cannot change the user's Topic direction; use ask")
            self.db.execute("UPDATE topics SET goal=?,brief=?,updated=? WHERE id=?",
                            (t["goal"] if goal is None else goal, t["brief"] if brief is None else brief, now(), topic_id))
        return self.topic(topic_id)

    def topic_events(self, topic_id, advance=False, wake_id=None, generation=None):
        """Since last turn: this Topic's inbox events after its persisted cursor.

        A human read advances the cursor at once. An automatic Chief's read inside a claimed wake
        only records how far it read; settling that wake is the evidence that moves the cursor, so a
        turn that dies before settling sees the same events again.
        """
        t = self.topic(topic_id)
        rows = self.rows("SELECT i.rowid AS seq,i.* FROM inbox i WHERE i.topic_id=? AND i.rowid>? ORDER BY i.rowid",
                         (topic_id, t["cursor"]))
        for r in rows:
            r["payload"] = decode(r["payload"])
        if advance and (generation is not None or wake_id):
            with self.tx():
                self.check_generation(generation)
                w = self.row("SELECT * FROM wakes WHERE id=?", (wake_id,)) if wake_id else None
                if not w or w["generation"] != generation or w["state"] != "running":
                    raise Conflict("an automatic Topic read advances only inside the current claimed wake")
                if rows:
                    self.db.execute("INSERT INTO topic_reads(wake_id,topic_id,upto) VALUES(?,?,?)"
                                    " ON CONFLICT(wake_id,topic_id) DO UPDATE SET upto=MAX(upto,excluded.upto)",
                                    (wake_id, topic_id, rows[-1]["seq"]))
        elif advance and rows:
            with self.tx():
                self.db.execute("UPDATE topics SET cursor=?,cursor_wake='human' WHERE id=?", (rows[-1]["seq"], topic_id))
        return rows

    def delegation_topic(self, message_id, topic=None):
        """Inside a tx. The Topic a delegated goal is filed under.

        A named existing Topic is associated. Otherwise the user's own delegation message is the
        direction: the same message always maps to the same Topic, and the Chief never invents one.
        """
        if isinstance(topic, str):
            if not self.row("SELECT id FROM topics WHERE id=?", (topic,)):
                raise Conflict("unknown topic: " + topic)
            return topic
        if topic is not None and (not isinstance(topic, dict) or set(topic) - {"id", "brief"}):
            raise Conflict("topic is an existing Topic id or {id?, brief?} for this delegation's own Topic")
        m = self.row("SELECT body FROM group_inputs WHERE id=?", (message_id,))
        if not m:
            raise Conflict("a delegation Topic needs the user's group input message")
        existing = self.row("SELECT id FROM topics WHERE source=?", (message_id,))
        if existing:
            return existing["id"]
        tid = (topic or {}).get("id") or "T-" + message_id[:8]
        if not isinstance(tid, str) or not tid.strip() or self.row("SELECT id FROM topics WHERE id=?", (tid,)):
            raise Conflict("topic id %r is already another direction; name it or choose a new id" % tid)
        brief = (topic or {}).get("brief", "")
        if not isinstance(brief, str):
            raise Conflict("topic brief must be text")
        self.db.execute("INSERT INTO topics(id,goal,brief,cursor,created,updated,source) VALUES(?,?,?,0,?,?,?)",
                        (tid, m["body"], brief, now(), now(), message_id))
        self.db.execute("UPDATE inbox SET topic_id=? WHERE id=? AND topic_id IS NULL", (tid, "group:" + message_id))
        return tid

    def todo(self, todo_id):
        r = self.row("SELECT * FROM todos WHERE id=?", (todo_id,))
        if not r:
            raise Conflict("unknown todo: " + todo_id)
        for k in ("authority", "evidence", "depends_on", "decision_answer"):
            r[k] = decode(r[k])
        r["unmet_dependencies"]=[d for d in r["depends_on"] if self.row("SELECT status FROM todos WHERE id=?",(d,))["status"]!="completed"]
        from .rook import summary
        r["rook"]=summary(self.row("SELECT * FROM rook_tasks WHERE todo_id=?",(todo_id,)))
        return r

    def ready(self,t):
        return (t["mode"]=="auto" and t["status"] not in ("completed","cancelled")
                and not t["decision"] and not t["unmet_dependencies"])

    def _dependencies(self,todo_id,items):
        if not isinstance(items,list) or any(not isinstance(d,str) or not d for d in items):
            raise Conflict("dependencies must be existing Todo ids")
        deps=list(dict.fromkeys(items))
        graph={r["id"]:decode(r["depends_on"]) for r in self.rows("SELECT id,depends_on FROM todos")}
        graph[todo_id]=deps
        if any(d not in graph for d in deps):
            raise Conflict("unknown dependency")
        seen=set()
        def visit(n,path):
            if n in path:raise Conflict("cyclic Todo dependency")
            if n in seen:return
            for d in graph[n]:visit(d,path|{n})
            seen.add(n)
        visit(todo_id,set())
        return deps

    def _dependent_change(self,todo_id,revision):
        for r in self.rows("SELECT id,depends_on FROM todos WHERE status NOT IN ('completed','cancelled')"):
            if todo_id in decode(r["depends_on"]):
                self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE todo_id=? AND state='prepared'",(now(),r["id"]))
                self._event("dependency:"+r["id"]+":"+todo_id+":"+str(revision),r["id"],"dependency.changed",{"dependency":todo_id,"revision":revision})

    def _publish(self,key,todo_id,kind,body):
        self.db.execute("INSERT OR IGNORE INTO outbox(id,todo_id,kind,body,created) VALUES(?,?,?,?,?)",
                        (key,todo_id,kind,body,now()))

    def ask(self,todo_id,expected,generation,question,basis):
        if not question.strip() or not basis.strip():raise Conflict("decision requires question and impact/recommendation")
        with self.tx():
            self.check_generation(generation)
            t=self.todo(todo_id)
            if t["revision"]!=expected or not self.ready(t):
                raise Conflict("Todo changed or not eligible for a new decision")
            did=uuid.uuid4().hex
            self.db.execute("UPDATE todos SET decision=?,decision_id=?,decision_basis=?,decision_answer=NULL,status='blocked',next_action='await user decision',revision=revision+1,updated=? WHERE id=?",
                            (question,did,basis,now(),todo_id))
            self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE todo_id=? AND state='prepared'",(now(),todo_id))
            self._publish("decision:"+did,todo_id,"decision",question+"\n"+basis)
        return self.todo(todo_id)

    def answer(self,todo_id,expected,decision_id,answer):
        if not answer.strip():raise Conflict("answer is required")
        with self.tx():
            t=self.todo(todo_id)
            if t["revision"]!=expected or not t["decision"] or t["decision_id"]!=decision_id or t["status"] in ("completed","cancelled"):
                raise Conflict("decision is stale or already answered")
            result={"id":decision_id,"question":t["decision"],"answer":answer,"source":"user"}
            self.db.execute("UPDATE todos SET decision=NULL,decision_answer=?,status='active',next_action='apply user decision',revision=revision+1,updated=? WHERE id=?",
                            (encode(result),now(),todo_id))
            self._event("answer:"+decision_id,todo_id,"decision.answered",result)
            self._publish("answer:"+decision_id,todo_id,"decision.answered",answer)
            self.db.execute("UPDATE outbox SET seen=1 WHERE id=?",("decision:"+decision_id,))
        return self.todo(todo_id)

    def ack(self,ids):
        with self.tx():
            self.db.executemany("UPDATE outbox SET seen=1 WHERE id=?",[(i,) for i in ids])

    def save_launch_profile(self,name,argv):
        if not name or not isinstance(argv,list) or not argv or any(not isinstance(a,str) or not a for a in argv):
            raise Conflict("profile requires a name and explicit argv array")
        with self.tx():
            self.db.execute("INSERT INTO launch_profiles(name,argv) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET argv=excluded.argv",(name,encode(argv)))

    def launch_profile(self,name):
        r=self.row("SELECT argv FROM launch_profiles WHERE name=?",(name,))
        if not r:raise Conflict("unknown user-configured launch profile")
        return decode(r["argv"])


    def check_generation(self, generation, auto=True):
        p = self.profile()
        if p["transfer_id"]:raise Conflict("profile exported; source is fenced")
        if p["generation"] != generation or not p["binding"]:
            raise Conflict("stale or unbound chief generation")
        if auto and p["mode"] != "auto":
            raise Conflict("chief is not in automatic mode")
        return p

    def activate(self, binding, auto=False, replace=False, worktree=""):
        with self.tx():
            p = self.profile()
            if p["transfer_id"]:raise Conflict("profile exported; source is fenced")
            if self.row("SELECT address FROM workers WHERE address=?",(binding["address"],)):
                raise Conflict("detach the Worker before using it as Chief")
            same = p["binding"] == binding
            if same:
                if not auto:
                    self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE state='prepared' AND sender='chief'", (now(),))
                self.db.execute("UPDATE chief SET mode=?,health='ready',worktree=CASE WHEN ?<>'' THEN ? ELSE worktree END WHERE slot=1",
                                ("auto" if auto else "manual",worktree,worktree))
                return self.profile()
            if p["binding"] and (p["mode"] == "auto" or not replace):
                raise Conflict("pause old chief and explicitly replace its binding")
            # Old in-flight effects retain their identity. A replacement must
            # reconcile them, never silently put them back in the dispatch queue.
            if p["binding"] and self.row("SELECT id FROM actions WHERE state='unknown' LIMIT 1"):
                raise Conflict("reconcile unknown external actions before replacing chief")
            self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE state='prepared' AND sender='chief'", (now(),))
            w = self.open_wake()
            if w:
                self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE wake_id=? AND state='prepared'",
                                (now(), w["id"]))
                self._release_wake(w["id"])
                self.db.execute("UPDATE wakes SET state='abandoned',updated=?,summary='explicit replacement' WHERE id=?",
                                (now(), w["id"]))
            if p["binding"]:
                self._archive_binding(p["id"],None,p["binding"],p["native_session"],p["activated_at"],"explicit replacement")
            self.db.execute("UPDATE chief SET generation=generation+1,binding=?,mode=?,health='ready',activated_at=?,native_session=?,worktree=? WHERE slot=1",
                            (encode(binding), "auto" if auto else "manual",now(),native_key(binding.get("session")),worktree))
            return self.profile()

    def set_mode(self, mode):
        if mode not in ("auto", "manual", "stopped"):
            raise Conflict("invalid chief mode")
        with self.tx():
            if self.profile()["transfer_id"]:raise Conflict("profile exported; source is fenced")
            if mode == "auto" and not self.profile()["binding"]:
                raise Conflict("activate a chief first")
            self.db.execute("UPDATE chief SET mode=? WHERE slot=1", (mode,))
            if mode != "auto":
                self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE state='prepared' AND sender='chief'", (now(),))
        return self.profile()

    def set_health(self, message):
        with self.tx():
            self.db.execute("UPDATE chief SET health=?,observed_at=? WHERE slot=1", (message,now()))

    def _release_wake(self, wake_id):
        self.db.execute("UPDATE inbox SET settled=1,disposition='terminal todo on wake release' WHERE wake_id=? AND settled=0"
                        " AND todo_id IN (SELECT id FROM todos WHERE status IN ('completed','cancelled'))",(wake_id,))
        self.db.execute("UPDATE inbox SET wake_id=NULL WHERE wake_id=? AND settled=0",(wake_id,))

    def _event(self, event_id, todo_id, kind, payload, topic=None):
        terminal = None
        if todo_id:
            t = self.todo(todo_id)
            terminal = t["status"] in ("completed","cancelled")
            # The Topic that armed the latest watch on this Todo owns its follow-ups.
            watch = self.row("SELECT topic_id FROM watches WHERE todo_id=?", (todo_id,))
            topic = watch["topic_id"] if watch else t["topic_id"]
        added = self.db.execute("INSERT OR IGNORE INTO inbox(id,todo_id,topic_id,kind,payload,created,settled,disposition) VALUES(?,?,?,?,?,?,?,?)",
                                (event_id, todo_id, topic, kind, encode(payload), now(),int(bool(terminal)),
                                 "terminal todo on event arrival" if terminal else None)).rowcount
        if added and todo_id and kind in WAIT_RELEASE:
            self._close_wait(todo_id, kind)

    def _close_wait(self, todo_id, by):
        w = self.row("SELECT id FROM waits WHERE todo_id=? AND closed IS NULL", (todo_id,))
        if w:
            self.db.execute("UPDATE waits SET closed=?,closed_by=? WHERE id=?", (now(), by, w["id"]))
            self.db.execute("UPDATE timers SET cancelled=1 WHERE id=? AND fired=0", ("wait:" + w["id"],))
        return w

    def open_wait(self, todo_id):
        return self.row("SELECT * FROM waits WHERE todo_id=? AND closed IS NULL", (todo_id,))

    def _wake_guard(self, generation, wake_id):
        if wake_id:
            w = self.row("SELECT * FROM wakes WHERE id=?", (wake_id,))
            if not w or w["generation"] != generation or w["state"] != "running":
                raise Conflict("wake is not running")

    def set_wait(self, todo_id, expected, generation, condition, due_seconds, wake_id=None):
        """An explicit external wait: work outside a build turn that fires no wake of its own.

        The due check is the promise to look again; until then routine observations of the
        unchanged Todo are recorded without waking the Chief. Re-arming the same condition is a no-op.
        """
        if not isinstance(condition, str) or not condition.strip() or len(condition) > 2000:
            raise Conflict("a wait needs a self-contained condition naming what to check (<=2000 chars)")
        if not 30 <= due_seconds <= 30 * 86400:
            raise Conflict("a wait's due check must be 30s..30d away")
        with self.tx():
            self.check_generation(generation)
            t = self.todo(todo_id)
            if t["revision"] != expected or not self.ready(t):
                raise Conflict("Todo changed or not eligible for a wait")
            self._wake_guard(generation, wake_id)
            old = self.open_wait(todo_id)
            if old and old["condition"] == condition.strip():
                return old
            if old:
                self._close_wait(todo_id, "replaced")
            wid = uuid.uuid4().hex
            watch = self.row("SELECT topic_id FROM watches WHERE todo_id=?", (todo_id,))
            topic = watch["topic_id"] if watch else t["topic_id"]
            self.db.execute("INSERT INTO waits(id,todo_id,topic_id,condition,due,generation,wake_id,opened) VALUES(?,?,?,?,?,?,?,?)",
                            (wid, todo_id, topic, condition.strip(), now() + due_seconds, generation, wake_id, now()))
            # The due check replaces the generic follow-up; it is the one promise to look again.
            self.db.execute("UPDATE timers SET cancelled=1 WHERE todo_id=? AND fired=0 AND id LIKE 'watch:%'", (todo_id,))
            self.db.execute("INSERT INTO timers(id,todo_id,due,payload,topic_id) VALUES(?,?,?,?,?)",
                            ("wait:" + wid, todo_id, now() + due_seconds, encode({"wait": wid, "condition": condition.strip()}), topic))
            return self.open_wait(todo_id)

    def close_wait(self, todo_id, generation, reason=None, message_id=None):
        """Close the Todo's waiting: an external wait the Chief saw resolved, or a user decision the
        user settled in the group chat (message_id is that verbatim user input, never a Chief answer)."""
        with self.tx():
            self.check_generation(generation)
            t = self.todo(todo_id)
            if message_id:
                if not t["decision"]:
                    raise Conflict("this Todo has no pending user decision")
                asked = self.row("SELECT created FROM outbox WHERE id=?", ("decision:" + t["decision_id"],))
                m = self.row("SELECT body,created FROM group_inputs WHERE id=?", (message_id,))
                if not m or (asked and m["created"] < asked["created"]):
                    raise Conflict("a user decision closes only on the user's own group message sent after the question")
                result = {"id": t["decision_id"], "question": t["decision"], "answer": m["body"],
                          "source": "user group message " + message_id}
                self.db.execute("UPDATE todos SET decision=NULL,decision_answer=?,status='active',next_action='apply user decision',revision=revision+1,updated=? WHERE id=?",
                                (encode(result), now(), todo_id))
                self.db.execute("UPDATE outbox SET seen=1 WHERE id=?", ("decision:" + t["decision_id"],))
                self._event("answer:" + t["decision_id"], todo_id, "decision.answered", result)
                return {"todo": todo_id, "closed": "decision", "source": message_id}
            if not reason or not reason.strip():
                raise Conflict("closing a wait needs the observed reason")
            if not self._close_wait(todo_id, "chief: " + reason.strip()):
                raise Conflict("this Todo has no open wait")
            return {"todo": todo_id, "closed": "wait", "reason": reason.strip()}

    def watch(self, todo_ids, topic_id, generation=None):
        """watch_todos: this Topic owns the Todos' follow-ups from now on; past events keep their Topic."""
        with self.tx():
            if generation is not None:
                self.check_generation(generation)
            self.topic(topic_id)
            for todo_id in todo_ids:
                if self.todo(todo_id)["status"] in ("completed", "cancelled"):
                    raise Conflict("cannot watch a terminal Todo: " + todo_id)
                self.db.execute("INSERT INTO watches(todo_id,topic_id,armed) VALUES(?,?,?)"
                                " ON CONFLICT(todo_id) DO UPDATE SET topic_id=excluded.topic_id,armed=excluded.armed",
                                (todo_id, topic_id, now()))
        return {"topic": topic_id, "watching": list(todo_ids)}

    def event(self, event_id, todo_id, kind, payload, topic=None):
        with self.tx():
            self._event(event_id, todo_id, kind, payload, topic)

    def create_todo(self, todo_id, goal, acceptance, authority, priority=0, auto=False, project="",spec_ref="",depends_on=None,topic=""):
        with self.tx():
            return self._create_todo(todo_id,goal,acceptance,authority,priority,auto,project,spec_ref,depends_on,topic)

    def _create_todo(self, todo_id, goal, acceptance, authority, priority=0, auto=False, project="",spec_ref="",depends_on=None,topic=""):
        """Same canonical create operation, callable inside a batch transaction."""
        if not goal.strip() or not acceptance.strip():
            raise Conflict("goal and acceptance are required")
        if not set(authority) <= AUTHORITY:
            raise Conflict("unknown automatic action scope")
        if topic and not self.row("SELECT id FROM topics WHERE id=?", (topic,)):
            raise Conflict("unknown topic: " + topic)
        deps=self._dependencies(todo_id,depends_on or [])
        self.db.execute(
            "INSERT INTO todos(id,goal,acceptance,priority,status,mode,authority,next_action,updated,project,spec_ref,depends_on,topic_id)"
            " VALUES(?,?,?,?,'pending',?,?,?,?,?,?,?,?)",
            (todo_id, goal, acceptance, priority, "auto" if auto else "manual", encode(authority),
             "inspect current facts", now(),project,spec_ref,encode(deps),topic or None))
        self._event("todo:"+todo_id+":1", todo_id, "todo.changed", {"revision": 1})
        return self.todo(todo_id)

    def change_todo(self, todo_id, expected, *, generation=None, mode=None, status=None,
                    next_action=None, evidence=None, decision=None, goal=None,
                    acceptance=None, authority=None, priority=None,project=None,spec_ref=None,depends_on=None,topic=None):
        with self.tx():
            t = self.todo(todo_id)
            if t["revision"] != expected:
                raise Conflict("todo revision changed")
            if generation is not None:
                self.check_generation(generation)
                if t["mode"] != "auto" or t["status"] in ("completed", "cancelled"):
                    raise Conflict("todo is not automatically managed")
                if status == "cancelled":
                    raise Conflict("only the user can cancel a goal")
                if any(x is not None for x in (mode,goal,acceptance,authority,priority,project,spec_ref,depends_on,decision)):
                    raise Conflict("automatic chief cannot change user authority or goal; use ask for decisions")
                if topic is not None and t["topic_id"] and topic != t["topic_id"]:
                    raise Conflict("an automatic Chief cannot move a Todo to another Topic; ask the user")
                if not self.ready(t):
                    raise Conflict("Todo awaits dependency or user decision")
            if authority is not None and not set(authority) <= AUTHORITY:
                raise Conflict("unknown automatic action scope")
            if status == "completed":
                if generation is not None and "merge" in t["authority"]:
                    from .delivery import completion_ready
                    completion_ready(self,t)
                if generation is not None:
                    from .rook import completion_ready as rook_done
                    rook_done(self,t)
                if t["decision"] or t["unmet_dependencies"]:
                    raise Conflict("resolve dependencies and decisions before completion")
                if not evidence or not all(isinstance(e,str) and e.strip() for e in evidence):
                    raise Conflict("completion requires explicit acceptance evidence")
                if self.row("SELECT id FROM actions WHERE todo_id=? AND state='unknown' LIMIT 1",(todo_id,)):
                    raise Conflict("reconcile unknown actions before completing the todo")
            if t["status"] in ("completed","cancelled") and generation is not None:
                raise Conflict("terminal todo")
            if decision is not None:
                raise Conflict("use ask/answer for versioned decisions")
            new = dict(t)
            for k,v in dict(mode=mode,status=status,next_action=next_action,evidence=evidence,
                            goal=goal,acceptance=acceptance,authority=authority,priority=priority,
                            project=project,spec_ref=spec_ref).items():
                if v is not None:
                    new[k] = v
            if topic is not None:
                new["topic_id"] = topic or None
            if new["topic_id"] and not self.row("SELECT id FROM topics WHERE id=?", (new["topic_id"],)):
                raise Conflict("unknown topic: " + new["topic_id"])
            if depends_on is not None:
                new["depends_on"]=self._dependencies(todo_id,depends_on)
            if not new["goal"].strip() or not new["acceptance"].strip():
                raise Conflict("goal and acceptance are required")
            if new["status"]=="completed" and any(self.todo(d)["status"]!="completed" for d in new["depends_on"]):
                raise Conflict("unmet dependency")
            if any(new[k]!=t[k] for k in ("goal","acceptance","spec_ref","depends_on","authority","project")) or new["status"]=="cancelled":
                if t["decision"]:
                    self._publish("superseded:"+t["decision_id"],todo_id,"decision.superseded","Decision superseded by a user change: "+t["decision"])
                    self.db.execute("UPDATE outbox SET seen=1 WHERE id=?",("decision:"+t["decision_id"],))
                    new["decision"]=None
                    new["decision_id"]=None
                    new["decision_basis"]=None
                new["decision_answer"]=None
                if new["status"]=="completed" and status!="completed":
                    new["status"]="reviewing"
                    new["evidence"]=[]
            new["revision"] += 1
            self.db.execute(
                "UPDATE todos SET goal=?,acceptance=?,status=?,mode=?,authority=?,next_action=?,evidence=?,decision=?,revision=?,updated=?,priority=?,project=?,spec_ref=?,depends_on=?,decision_id=?,decision_basis=?,decision_answer=?,topic_id=? WHERE id=?",
                (new["goal"], new["acceptance"], new["status"], new["mode"], encode(new["authority"]),
                 new["next_action"], encode(new["evidence"]), new["decision"], new["revision"], now(),new["priority"],
                 new["project"],new["spec_ref"],encode(new["depends_on"]),new["decision_id"],new["decision_basis"],
                 encode(new["decision_answer"]) if new["decision_answer"] else None,new["topic_id"],todo_id))
            self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE todo_id=? AND state='prepared'",
                            (now(), todo_id))
            if new["status"] in ("completed","cancelled"):
                self._close_wait(todo_id,"todo "+new["status"])
                self.db.execute("UPDATE timers SET cancelled=1 WHERE todo_id=? AND fired=0",(todo_id,))
                self.db.execute("UPDATE inbox SET settled=1,disposition=? WHERE todo_id=? AND settled=0 AND wake_id IS NULL",
                                ("todo terminal: "+new["status"],todo_id))
            # Agent-authored progress is not a new external wake.
            elif generation is None:
                self._event("todo:"+todo_id+":"+str(new["revision"]),todo_id,"todo.changed",{"revision":new["revision"]})
            if (new["status"]=="completed")!=(t["status"]=="completed"):
                self._dependent_change(todo_id,new["revision"])
        return self.todo(todo_id)

    def _archive_binding(self,member_id,todo_id,binding,native_session,joined_at,reason):
        self.db.execute("INSERT INTO binding_history(id,member_id,todo_id,binding,native_session,joined_at,retired_at,reason) VALUES(?,?,?,?,?,?,?,?)",
                        (uuid.uuid4().hex,member_id,todo_id,encode(binding),native_session,joined_at,now(),reason))

    def remember_native(self,member_id,expected,native_session):
        native_session=native_key(native_session)
        if not native_session:return False
        with self.tx():
            p=self.profile()
            if member_id==p["id"]:
                if p["binding"]!=expected or p["native_session"] not in (None,native_session):return False
                if p["native_session"] is None:
                    self.db.execute("UPDATE chief SET native_session=? WHERE slot=1",(native_session,))
                return True
            w=self.row("SELECT * FROM workers WHERE worker_id=?",(member_id,))
            if not w or decode(w["binding"])!=expected or w["native_session"] not in (None,native_session):return False
            if w["native_session"] is None:
                self.db.execute("UPDATE workers SET native_session=? WHERE worker_id=?",(native_session,member_id))
                self.db.execute("UPDATE actions SET native_session=? WHERE worker_id=? AND target=? AND native_session IS NULL",
                                (native_session,member_id,w["binding"]))
            return True

    def rebind_worker(self,worker_id,expected,binding,native_session,reason,worktree=None):
        """The caller has verified unique hc-session or managed-label continuity.
        Preserve logical ownership; historical effects retain the actual target."""
        with self.tx():
            return self._rebind_worker(worker_id,expected,binding,native_session,reason,worktree)

    def _rebind_worker(self,worker_id,expected,binding,native_session,reason,worktree=None):
        w=self.row("SELECT * FROM workers WHERE worker_id=?",(worker_id,))
        if not w or decode(w["binding"])!=expected:return False
        t=self.todo(w["todo_id"])
        if t["status"] in ("completed","cancelled"):return False
        other=self.row("SELECT worker_id FROM workers WHERE address=?",(binding["address"],))
        p=self.profile()
        if (other and other["worker_id"]!=worker_id) or (p["binding"] and p["binding"]["address"]==binding["address"]):
            raise Conflict("replacement address is already managed")
        native_session=native_key(native_session)
        if expected==binding and w["native_session"]==native_session:return False
        if w["route_state"]=="bound":
            self._archive_binding(worker_id,w["todo_id"],expected,w["native_session"],w["joined_at"],reason)
        binding={**binding,"route_epoch":uuid.uuid4().hex}
        joined=w["joined_at"] if native_session and native_session==w["native_session"] else now()
        self.db.execute("UPDATE workers SET address=?,binding=?,native_session=?,observed=NULL,progress_at=?,joined_at=?,route_state='bound',worktree=? WHERE worker_id=?",
                        (binding["address"],encode(binding),native_session,now(),joined,w["worktree"] if worktree is None else worktree,worker_id))
        # Only never-invoked or positively not-sent human mail follows the
        # same logical member. Unknown/confirmed effects never retarget.
        self.db.execute("UPDATE actions SET target=?,native_session=?,updated=? WHERE worker_id=? AND state='prepared' AND sender='human'",
                        (encode(binding),native_session,now(),worker_id))
        self.db.execute("UPDATE actions SET state='cancelled',receipt=?,updated=? WHERE worker_id=? AND state='prepared' AND sender='chief'",
                        (encode({"reason":"physical Worker binding changed; revalidate goal"}),now(),worker_id))
        self._event("rebound:"+uuid.uuid4().hex,w["todo_id"],"worker.rebound",
                    {"worker_id":worker_id,"previous":expected["address"],"address":binding["address"],"same_native_session":bool(native_session and native_session==w["native_session"]),"reason":reason})
        return True

    def rebind_chief(self,expected,binding,native_session,reason):
        """Recover an existing authorized Chief; fence the old controller."""
        with self.tx():
            p=self.profile()
            native_session=native_key(native_session)
            if p["binding"]!=expected or p["mode"]=="stopped" or (expected==binding and p["native_session"]==native_session):return False
            binding={**binding,"route_epoch":uuid.uuid4().hex}
            if self.row("SELECT address FROM workers WHERE address=?",(binding["address"],)):
                raise Conflict("replacement Chief is a managed Worker")
            self._archive_binding(p["id"],None,expected,p["native_session"],p["activated_at"],reason)
            self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE state='prepared' AND sender='chief'",(now(),))
            w=self.open_wake()
            if w:
                self._release_wake(w["id"])
                self.db.execute("UPDATE wakes SET state='abandoned',summary=?,updated=? WHERE id=?",("controller recovered: "+reason,now(),w["id"]))
            self.db.execute("UPDATE chief SET binding=?,generation=generation+1,native_session=?,activated_at=?,health='recovered; reconcile pending work' WHERE slot=1",
                            (encode(binding),native_session,now()))
            self._event("chief-rebound:"+uuid.uuid4().hex,None,"chief.rebound",
                        {"previous":expected["address"],"address":binding["address"],"same_native_session":bool(native_session and native_session==p["native_session"]),"reason":reason})
            return True

    def _bind(self,todo_id,binding,worktree=""):
        t=self.todo(todo_id)
        if t["status"] in ("completed","cancelled"):raise Conflict("cannot bind to terminal todo")
        p=self.profile()
        if p["binding"] and p["binding"]["address"]==binding["address"]:raise Conflict("Chief cannot bind itself as worker")
        current=self.row("SELECT * FROM workers WHERE address=?",(binding["address"],))
        if current and current["todo_id"]!=todo_id:raise Conflict("worker belongs to another Todo; explicitly unbind first")
        if current and decode(current["binding"])==binding and current["worktree"]==worktree:return False
        wid=current["worker_id"] if current else "w-"+uuid.uuid4().hex
        if current:self._archive_binding(wid,todo_id,decode(current["binding"]),current["native_session"],current["joined_at"],"explicit rebind")
        self.db.execute("INSERT INTO workers(todo_id,address,binding,progress_at,worktree,joined_at,worker_id,native_session) VALUES(?,?,?,?,?,?,?,?)"
                        " ON CONFLICT(todo_id,address) DO UPDATE SET binding=excluded.binding,observed=NULL,progress_at=excluded.progress_at,worktree=excluded.worktree,joined_at=excluded.joined_at,native_session=excluded.native_session",
                        (todo_id,binding["address"],encode(binding),now(),worktree,now(),wid,native_key(binding.get("session"))))
        self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE todo_id=? AND state='prepared'",(now(),todo_id))
        return True

    def bind(self,todo_id,binding,worktree=""):
        with self.tx():self._bind(todo_id,binding,worktree)

    def unbind(self,todo_id,address):
        with self.tx():
            if self.row("SELECT id FROM actions WHERE todo_id=? AND state='unknown' LIMIT 1",(todo_id,)):
                raise Conflict("reconcile uncertain effects before unbinding")
            w=self.row("SELECT * FROM workers WHERE todo_id=? AND address=?",(todo_id,address))
            if not w:raise Conflict("worker not bound to this Todo")
            self._archive_binding(w["worker_id"],todo_id,decode(w["binding"]),w["native_session"],w["joined_at"],"explicit release")
            self.db.execute("DELETE FROM workers WHERE todo_id=? AND address=?",(todo_id,address))
            self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE todo_id=? AND state='prepared'",(now(),todo_id))
            self._event("unbind:"+uuid.uuid4().hex,todo_id,"worker.unbound",{"address":address})

    def pending_launches(self):
        return [{**r,"target":decode(r["target"]),"receipt":decode(r["receipt"])} for r in self.rows(
            "SELECT * FROM actions WHERE kind='launch' AND state='confirmed' AND association IS NULL ORDER BY updated")]

    def associate_launch(self,action_id,binding=None,worktree="",reason=None,native_status=None):
        with self.tx():
            a=self.row("SELECT * FROM actions WHERE id=? AND kind='launch' AND state='confirmed' AND association IS NULL",(action_id,))
            if not a:return False
            t=self.todo(a["todo_id"])
            if t["status"] in ("completed","cancelled"):
                self.db.execute("UPDATE actions SET association='ignored' WHERE id=?",(action_id,))
                return False
            if binding is not None:
                intent=decode(a["intent"])
                recovering=intent.get("recover_worker")
                if recovering:
                    old=self.row("SELECT * FROM workers WHERE worker_id=? AND todo_id=?",(recovering,a["todo_id"]))
                    if not old or decode(old["binding"])!=intent.get("previous_binding"):
                        raise Conflict("recovery binding changed; inspect the launched Worker")
                    if not self._rebind_worker(recovering,decode(old["binding"]),binding,binding.get("session"),
                                               "verified recovery launch",worktree):
                        raise Conflict("recovery Worker did not establish a new binding")
                else:self._bind(a["todo_id"],binding,worktree)
                result="bound"
                kind="worker.ready" if native_status in ("idle","done") else "worker.associated"
                payload={"action":action_id,"address":binding["address"],"worktree":worktree,"status":native_status}
            else:
                result="failed"
                kind="worker.launch_failed"
                payload={"action":action_id,"reason":reason}
            self.db.execute("UPDATE actions SET association=? WHERE id=?",(result,action_id))
            self._event("launch:"+action_id,a["todo_id"],kind,payload)
            return True

    def workers(self, active_only=True):
        rs=self.rows("SELECT w.*,t.mode,t.status,t.revision FROM workers w JOIN todos t ON w.todo_id=t.id"
                     +(" WHERE t.status NOT IN ('completed','cancelled')" if active_only else ""))
        for r in rs:
            r["binding"]=decode(r["binding"]); r["observed"]=decode(r["observed"])
        return rs

    def observe(self, todo_id, address, observed, stamp=None, expected_binding=None):
        with self.tx():
            w=self.row("SELECT * FROM workers WHERE todo_id=? AND address=?", (todo_id,address))
            if not w or self.todo(todo_id)["status"] in ("completed","cancelled"):
                return
            if expected_binding is not None and decode(w["binding"])!=expected_binding:
                return
            old=decode(w["observed"])
            if old == observed:
                return
            status=observed.get("status")
            self.db.execute("UPDATE workers SET observed=?,progress_at=? WHERE todo_id=? AND address=?",
                            (encode(observed),stamp or now(),todo_id,address))
            kind=None
            if status in ("done","blocked","error","finished","missing","identity_changed","unavailable"):
                kind="worker."+status
            elif status in ("idle","working") and (old or {}).get("status") in ("blocked","error","unavailable","identity_changed","missing"):
                kind="worker.resumed"
            if kind:
                # The previous observation epoch distinguishes separate real
                # recovery/failure transitions; equal consecutive observations
                # already returned above.
                import hashlib
                digest=hashlib.sha256(encode([decode(w["binding"]),w["progress_at"],observed]).encode()).hexdigest()
                self._event("hc:"+digest,todo_id,kind,{"address":address,**observed})

    def timer(self, timer_id, todo_id, due, payload, topic=None):
        if timer_id=="survey.watch" or timer_id.startswith(("wait:","watch:")) or timer_id=="rook.poll":
            raise Conflict("reserved timer id")
        with self.tx():
            if todo_id and self.todo(todo_id)["status"] in ("completed","cancelled"):
                raise Conflict("cannot schedule terminal todo")
            if not todo_id and not topic:
                raise Conflict("a check-in belongs to a Todo or a Topic")
            if topic:self.topic(topic)
            if self.row("SELECT id FROM timers WHERE id=?", (timer_id,)):
                raise Conflict("timer id already used")
            self.db.execute("INSERT INTO timers(id,todo_id,due,payload,topic_id) VALUES(?,?,?,?,?)",
                            (timer_id,todo_id,due,encode(payload),topic))

    def fire_timers(self, stamp=None):
        with self.tx():
            rs=self.rows("SELECT * FROM timers WHERE fired=0 AND cancelled=0 AND id NOT IN ('survey.watch','rook.poll') AND due<=?",(now() if stamp is None else stamp,))
            for r in rs:
                payload=decode(r["payload"])
                if r["id"].startswith("wait:"):
                    self._event("timer:"+r["id"],r["todo_id"],"wait.due",payload)
                else:
                    # A check-in set from a Topic wakes that Topic, not the Todo's owner.
                    self._event("timer:"+r["id"],r["todo_id"],"timer.due",payload,r["topic_id"])
                    if r["topic_id"]:
                        self.db.execute("UPDATE inbox SET topic_id=? WHERE id=?",(r["topic_id"],"timer:"+r["id"]))
                self.db.execute("UPDATE timers SET fired=1 WHERE id=?",(r["id"],))
        return len(rs)

    def next_timer_due(self):
        return self.row("SELECT MIN(due) AS due FROM timers WHERE fired=0 AND cancelled=0")["due"]

    def waiting_after_quiet_patrol(self,t):
        """Stop implicit polling of an unchanged, quiescent blocked goal.

        An explicit timer, fresh evidence, or a goal revision still re-enters
        normal management. Do not suppress a running/unverified Worker.
        """
        if t["status"]!="blocked":return False
        if self.row("SELECT id FROM actions WHERE todo_id=? AND state IN ('prepared','unknown')",(t["id"],)):
            return False
        for w in self.rows("SELECT observed,route_state FROM workers WHERE todo_id=?",(t["id"],)):
            if w["route_state"]!="bound" or (decode(w["observed"]) or {}).get("status") not in ("idle","done","finished"):
                return False
        event=self.row("SELECT kind,wake_id,settled FROM inbox WHERE todo_id=? ORDER BY created DESC,id DESC LIMIT 1",(t["id"],))
        if not event or event["kind"]!="timer.due" or not event["settled"]:return False
        return bool(self.row("SELECT created FROM wakes WHERE id=? AND created>=? AND id IN ("+
                             QUIET_PATROL_WAKES+")",(event["wake_id"],t["updated"])))

    def ensure_followups(self,delay=900,stamp=None):
        """Eligible goals get a follow-up unless an unchanged blocked goal is waiting on evidence."""
        stamp=now() if stamp is None else stamp
        created=[]
        with self.tx():
            if self.profile()["mode"]!="auto":return created
            for row in self.rows("SELECT id FROM todos WHERE status NOT IN ('completed','cancelled')"):
                t=self.todo(row["id"])
                if not self.ready(t):continue
                if self.row("SELECT id FROM inbox WHERE todo_id=? AND settled=0 LIMIT 1",(t["id"],)):continue
                if self.row("SELECT id FROM timers WHERE todo_id=? AND fired=0 AND cancelled=0 LIMIT 1",(t["id"],)):continue
                if self.waiting_after_quiet_patrol(t) or self.open_wait(t["id"]):continue
                key="watch:"+uuid.uuid4().hex
                self.db.execute("INSERT INTO timers(id,todo_id,due,payload) VALUES(?,?,?,?)",
                                (key,t["id"],stamp+delay,encode({"reason":"unresolved goal periodic reconciliation; inspect evidence, do not merely repeat prompts"})))
                created.append(key)
        return created

    def prepare_wake(self, generation):
        with self.tx():
            self.check_generation(generation)
            if self.open_wake():
                return None
            # Paused/manual/terminal tasks remain visible but do not trigger
            # autonomous work; pending events can be handled after resume.
            events=[e for e in self.rows("SELECT i.id,i.todo_id,i.kind FROM inbox i LEFT JOIN todos t ON t.id=i.todo_id"
                             " WHERE i.settled=0 AND i.wake_id IS NULL ORDER BY COALESCE(t.priority,0) DESC,i.created,i.id")
                    if e["todo_id"] is None or self.ready(self.todo(e["todo_id"])) or
                       (e["kind"]=="worker.post" and self.todo(e["todo_id"])["mode"]=="auto" and self.todo(e["todo_id"])["status"] not in ("completed","cancelled"))]
            quiet=[]
            for e in events:
                w=e["todo_id"] and self.open_wait(e["todo_id"])
                if w and e["kind"] in WAIT_QUIET:
                    quiet.append((e["id"],w["id"]))
            for event_id,wait_id in quiet:
                self.db.execute("UPDATE inbox SET settled=1,disposition=? WHERE id=?",("recorded during wait "+wait_id+"; no wake",event_id))
            events=[e for e in events if e["id"] not in {q[0] for q in quiet}]
            if not events:
                return None
            wake_id=uuid.uuid4().hex
            self.db.execute("INSERT INTO wakes(id,generation,state,created,updated) VALUES(?,?,'sending',?,?)",
                            (wake_id,generation,now(),now()))
            self.db.executemany("UPDATE inbox SET wake_id=? WHERE id=?",[(wake_id,e["id"]) for e in events])
            return wake_id

    def delivery(self, wake_id, result, receipt):
        if result not in ("awaiting","uncertain","not_sent"):
            raise Conflict("invalid delivery result")
        with self.tx():
            w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
            if not w or w["state"] not in ("sending","awaiting","uncertain"):
                return False # actual claim/settlement beats the transport response
            if result == "not_sent":
                if w["claimed"]:
                    self.db.execute("UPDATE wakes SET state='uncertain',receipt=?,updated=? WHERE id=?",
                                    (encode(receipt),now(),wake_id))
                    return True
                self._release_wake(wake_id)
                result="abandoned"
            self.db.execute("UPDATE wakes SET state=?,receipt=?,updated=? WHERE id=?",
                            (result,encode(receipt),now(),wake_id))
            return True

    def supersede_unclaimed(self,wake_id,generation,minimum_age=120):
        """Fence an inert notification before requeuing its events; never retry an external effect."""
        with self.tx():
            self.check_generation(generation)
            w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
            if not w or w["generation"]!=generation or w["state"]!="uncertain" or w["claimed"] or now()-w["updated"]<minimum_age:
                return False
            # At most one automatic supersession of an identical event batch.
            # Subsequent unresolved transport stays visible for operator reconciliation.
            ids=[r["id"] for r in self.rows("SELECT id FROM inbox WHERE wake_id=? AND settled=0 ORDER BY id",(wake_id,))]
            fingerprint=encode(ids)
            if self.row("SELECT id FROM wakes WHERE generation=? AND summary=? LIMIT 1",(generation,"superseded notification:"+fingerprint)):
                return False
            self._release_wake(wake_id)
            self.db.execute("UPDATE wakes SET state='abandoned',summary=?,updated=? WHERE id=?",
                            ("superseded notification:"+fingerprint,now(),wake_id))
            return True

    def recover_transport(self):
        with self.tx():
            self.db.execute("UPDATE wakes SET state='uncertain',updated=? WHERE state IN ('sending','awaiting')",(now(),))

    def claim(self, wake_id, generation, turn=None):
        with self.tx():
            self.check_generation(generation)
            w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
            if not w or w["generation"] != generation or w["state"] not in ("sending","awaiting","uncertain"):
                raise Conflict("wake not claimable")
            self.db.execute("UPDATE wakes SET state='running',claimed=1,claim_turn=?,updated=? WHERE id=?",(turn,now(),wake_id))
            return self.events_for(wake_id)

    def events_for(self, wake_id):
        return [{**r,"payload":decode(r["payload"])} for r in self.rows(
            "SELECT i.* FROM inbox i LEFT JOIN todos t ON i.todo_id=t.id WHERE i.wake_id=? AND i.settled=0 ORDER BY COALESCE(t.priority,0) DESC,i.created,i.id",(wake_id,))]

    def recover_running(self, wake_id, generation, evidence):
        if not evidence.strip():
            raise Conflict("recovery requires evidence of ended control turn")
        with self.tx():
            self.check_generation(generation,auto=False)
            w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
            if not w or w["generation"]!=generation or w["state"]!="running":
                raise Conflict("wake not running")
            self.db.execute("UPDATE wakes SET state='uncertain',receipt=?,updated=? WHERE id=?",
                            (encode({"interrupted":evidence}),now(),wake_id))

    def resume_claimed(self, wake_id, generation):
        with self.tx():
            self.check_generation(generation)
            w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
            if not w or w["generation"]!=generation or w["state"]!="uncertain" or not w["claimed"] or w["recoveries"]>=2:
                return False
            self.db.execute("UPDATE wakes SET state='sending',recoveries=recoveries+1,updated=? WHERE id=?",(now(),wake_id))
            return True

    def cancel_action(self, action_id, reason):
        with self.tx():
            self.db.execute("UPDATE actions SET state='cancelled',receipt=?,updated=? WHERE id=? AND state='prepared'",
                            (encode({"reason":reason}),now(),action_id))

    def prepare_action(self, generation, todo_id, revision, action_id, kind, target, intent, wake_id=None, reply_to=None):
        with self.tx():
            self.check_generation(generation)
            t=self.todo(todo_id)
            if t["revision"] != revision or not self.ready(t):
                raise Conflict("todo changed or not automatically managed")
            if kind not in t["authority"]:
                raise Conflict("action not authorized for todo")
            from .rook import gate,gated
            spec=gate(self,t,kind) if gated(kind,intent) else None
            wid=None;sid=None
            if kind=="send":
                bound=self.row("SELECT binding,worker_id,native_session FROM workers WHERE todo_id=? AND address=? AND route_state='bound'",(todo_id,target["address"]))
                if not bound or decode(bound["binding"])!=target:
                    raise Conflict("worker identity is not bound to this todo")
                wid=bound["worker_id"];sid=bound["native_session"]
            association=None
            if reply_to:
                if kind!="send" or intent.get("reply_to")!=reply_to or not wake_id:
                    raise Conflict("a queued reply must be a claimed, scoped send")
                post=self.row("SELECT * FROM group_native WHERE id=? AND kind='worker_post'",(reply_to,))
                if not post or post["todo_id"]!=todo_id or post["worker_id"]!=wid:
                    raise Conflict("reply must target the original Worker and Todo")
                association="reply:"+reply_to
            if wake_id:
                w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
                if not w or w["generation"]!=generation or w["state"]!="running":
                    raise Conflict("wake is not running")
            else:
                w=self.open_wake()
                if w:
                    raise Conflict("an open automatic wake must be claimed before acting")
            if self.row("SELECT id FROM actions WHERE todo_id=? AND state IN ('prepared','unknown') AND id<>? LIMIT 1",(todo_id,action_id)):
                raise Conflict("another action on this todo remains unresolved")
            if self.row("SELECT id FROM actions WHERE todo_id=? AND kind=? AND intent=? AND state='confirmed' AND ((? IS NOT NULL AND worker_id=?) OR (worker_id IS NULL AND target=?)) LIMIT 1",
                        (todo_id,kind,encode(intent),wid,wid,encode(target))):
                raise Conflict("same logical action already confirmed; inspect its receipt")
            previous=self.row("SELECT * FROM actions WHERE id=?",(action_id,))
            if previous:
                if ((previous["todo_id"],previous["kind"],previous["intent"]) != (todo_id,kind,encode(intent)) or
                    (previous["worker_id"]!=wid if wid else previous["target"]!=encode(target))):
                    raise Conflict("action id already belongs to different intent")
                if previous["state"] not in ("absent","cancelled"):
                    raise Conflict("action already recorded: "+previous["state"])
                self.db.execute("UPDATE actions SET generation=?,revision=?,wake_id=?,state='prepared',receipt=NULL,target=?,native_session=?,updated=?,association=?,rook_spec=? WHERE id=?",
                                (generation,revision,wake_id,encode(target),sid,now(),association,spec,action_id))
            else:
                self.db.execute("INSERT INTO actions(id,wake_id,todo_id,generation,revision,kind,target,intent,state,updated,created,worker_id,native_session,association,rook_spec)"
                                " VALUES(?,?,?,?,?,?,?,?,'prepared',?,?,?,?,?,?)",
                                (action_id,wake_id,todo_id,generation,revision,kind,encode(target),encode(intent),now(),now(),wid,sid,association,spec))

    def begin_action(self, action_id, generation):
        with self.tx():
            self.check_generation(generation)
            a=self.row("SELECT * FROM actions WHERE id=?",(action_id,))
            if not a or a["generation"]!=generation or a["state"]!="prepared":
                raise Conflict("action not prepared by current generation")
            t=self.todo(a["todo_id"])
            if t["revision"]!=a["revision"] or not self.ready(t) or a["kind"] not in t["authority"]:
                raise Conflict("action lost authority")
            from .rook import admitted
            admitted(self,t,a)
            if a["wake_id"]:
                w=self.row("SELECT * FROM wakes WHERE id=?",(a["wake_id"],))
                if not w or w["state"]!="running" or w["generation"]!=generation:
                    raise Conflict("action lost its wake")
            if a["kind"]=="send":
                target=decode(a["target"])
                bound=self.row("SELECT binding FROM workers WHERE todo_id=? AND address=? AND route_state='bound'",(a["todo_id"],target["address"]))
                if not bound or decode(bound["binding"])!=target:
                    raise Conflict("worker identity no longer bound")
            if a["kind"]=="launch":
                intent=decode(a["intent"])
                if intent.get("recover_worker"):
                    bound=self.row("SELECT binding,route_state FROM workers WHERE worker_id=? AND todo_id=?",(intent["recover_worker"],a["todo_id"]))
                    if not bound or bound["route_state"]!="bound" or decode(bound["binding"])!=intent.get("previous_binding"):
                        raise Conflict("recovery binding changed before launch admission")
            # This commit is the boundary at which the external call is in
            # flight. A later takeover cannot recall an already started call.
            self.db.execute("UPDATE actions SET state='unknown',updated=? WHERE id=?",(now(),action_id))
        return {**a,"target":decode(a["target"]),"intent":decode(a["intent"])}

    def group_input(self,body,message_id=None):
        if not body.strip():raise Conflict("message is empty")
        mid=message_id or uuid.uuid4().hex
        with self.tx():
            if self.row("SELECT id FROM actions WHERE id=?",(mid,)):
                raise Conflict("message id belongs to a Worker instruction")
            old=self.row("SELECT body FROM group_inputs WHERE id=?",(mid,))
            if old:
                if old["body"]!=body:raise Conflict("message id belongs to different content")
                return mid
            if not self.profile()["binding"]:raise Conflict("activate Chief before sending a group message")
            self.db.execute("INSERT INTO group_inputs(id,body,created) VALUES(?,?,?)",(mid,body,now()))
            self._event("group:"+mid,None,"human.message",{"message_id":mid,"body":body,"source":"explicit local group input"})
        return mid

    def queue_human_send(self,todo_id,binding,expected,body,message_id=None):
        """Durably accept a user message; no hc call on the composer path."""
        if not body.strip():raise Conflict("message is empty")
        with self.tx():
            t=self.todo(todo_id)
            w=self.row("SELECT binding,worker_id,native_session FROM workers WHERE todo_id=? AND address=?",(todo_id,binding["address"]))
            if not w or decode(w["binding"])!=binding:raise Conflict("Worker binding changed")
            if message_id:
                if self.row("SELECT id FROM group_inputs WHERE id=?",(message_id,)):
                    raise Conflict("message id belongs to a Chief instruction")
                previous=self.row("SELECT * FROM actions WHERE id=?",(message_id,))
                if previous:
                    if previous["sender"]!="human" or previous["worker_id"]!=w["worker_id"] or decode(previous["intent"])!={"message":body}:
                        raise Conflict("message id belongs to another recipient or content")
                    return message_id
            if t["revision"]!=expected or t["status"] in ("completed","cancelled"):
                raise Conflict("Todo changed or ended")
            revision=expected
            if t["mode"]!="manual":
                revision+=1
                self.db.execute("UPDATE todos SET mode='manual',revision=?,updated=? WHERE id=?",(revision,now(),todo_id))
                self.db.execute("UPDATE actions SET state='cancelled',updated=? WHERE todo_id=? AND state='prepared'",(now(),todo_id))
            aid=message_id or uuid.uuid4().hex
            # The user's own message skips the Chief dispatch gate but stays bound to the Rook Spec version it was written against.
            from .rook import version
            link=self.row("SELECT * FROM rook_tasks WHERE todo_id=?",(todo_id,))
            self.db.execute("INSERT INTO actions(id,todo_id,generation,revision,kind,target,intent,state,updated,sender,created,worker_id,native_session,rook_spec)"
                            " VALUES(?,?,?,?,'send',?,?,'prepared',?,'human',?,?,?,?)",
                            (aid,todo_id,self.profile()["generation"],revision,encode(binding),encode({"message":body}),now(),now(),w["worker_id"],w["native_session"],
                             version(link) if link else None))
            self._event("takeover:"+aid,todo_id,"human.takeover",{"action":aid,"address":binding["address"]})
            return aid

    def queued_human(self):
        return [{**r,"target":decode(r["target"]),"intent":decode(r["intent"])} for r in self.rows(
            "SELECT * FROM actions WHERE sender='human' AND kind='send' AND state='prepared' ORDER BY created,id")]

    def admit_human_send(self,aid):
        """One in-flight effect per Todo; queued messages stay explicit."""
        with self.tx():
            if self.profile()["mode"]=="stopped" or self.profile()["transfer_id"]:return False
            a=self.row("SELECT * FROM actions WHERE id=? AND sender='human' AND state='prepared'",(aid,))
            if not a:return False
            t=self.todo(a["todo_id"]);b=decode(a["target"])
            w=self.row("SELECT binding FROM workers WHERE todo_id=? AND address=?",(a["todo_id"],b["address"]))
            detached=self.row("SELECT route_state FROM workers WHERE worker_id=?",(a["worker_id"],))
            if detached and detached["route_state"]=="detached":return False
            if (t["mode"]!="manual" or t["revision"]!=a["revision"] or t["status"] in ("completed","cancelled")
                    or not w or decode(w["binding"])!=b):
                self.db.execute("UPDATE actions SET state='cancelled',receipt=?,updated=? WHERE id=?",
                                (encode({"reason":"user scope or binding changed while queued"}),now(),aid))
                return False
            if t["rook"] and a["rook_spec"]!=t["rook"]["spec_version"]:
                reason="Rook Spec changed from %s to %s after this message was written; read RK and resend"%(a["rook_spec"],t["rook"]["spec_version"])
                self.db.execute("UPDATE actions SET state='cancelled',receipt=?,updated=? WHERE id=?",(encode({"reason":reason}),now(),aid))
                self._event("human-send-stale:"+aid,a["todo_id"],"human.send_cancelled",{"action":aid,"reason":reason})
                return False
            if self.row("SELECT id FROM actions WHERE todo_id=? AND state='unknown' LIMIT 1",(a["todo_id"],)):return False
            # Preserve FIFO and do not send a second message to the same target
            # while an earlier accepted turn has not yielded a native response.
            earlier=self.row("SELECT id FROM actions WHERE todo_id=? AND sender='human' AND state='prepared' AND (created<? OR (created=? AND id<?)) LIMIT 1",
                             (a["todo_id"],a["created"],a["created"],aid))
            if earlier:return False
            self.db.execute("UPDATE actions SET state='unknown',updated=? WHERE id=?",(now(),aid))
            return {**a,"target":b,"intent":decode(a["intent"])}

    def defer_human_send(self,aid,reason):
        # Only called when the adapter proves that no send was attempted.
        with self.tx():
            self.db.execute("UPDATE actions SET state='prepared',receipt=?,updated=? WHERE id=? AND sender='human' AND state='unknown'",
                            (encode({"reason":reason}),now(),aid))

    def post_worker(self,member,message_id,body,kind,relation):
        """A verified member submits evidence, never a grant of authority."""
        if kind not in ("progress","help","decision","complete","review") or not body.strip() or len(body)>16000:
            raise Conflict("post requires a supported kind and 1..16000 characters")
        with self.tx():
            self._current_member(member)
            if self.todo(member["todo_id"])["status"] in ("completed","cancelled"):
                raise Conflict("Worker's goal has ended")
            if relation:
                a=self.row("SELECT * FROM actions WHERE id=? AND kind='send'",(relation,))
                if (not a or a["worker_id"]!=member["member_id"] or a["todo_id"]!=member["todo_id"]
                        or a["state"] not in ("confirmed","unknown")
                        or not (decode(a["target"])==member["binding"] or
                                (a["native_session"] and a["native_session"]==member["native_session"]))):
                    raise Conflict("post reply-to is not a delivered or in-flight instruction for this Worker")
            source="worker post / "+kind
            linked="chief-msg:"+relation if relation else None
            old=self.row("SELECT * FROM group_native WHERE id=?",(message_id,))
            if old:
                if (old["kind"],old["worker_id"],old["todo_id"],old["body"],old["source"],old["relation"])!=(
                    "worker_post",member["member_id"],member["todo_id"],body,source,linked):
                    raise Conflict("message id belongs to different content")
                return message_id
            stamp=now()
            self.db.execute("INSERT INTO group_native(id,member,todo_id,role,address,session_id,kind,body,source,relation,created,captured,worker_id)"
                            " VALUES(?,?,?,'worker',?,?, 'worker_post',?,?,?,?,?,?)",
                            (message_id,member["key"],member["todo_id"],member["address"],member["native_session"],
                             body,source,linked,stamp,stamp,member["member_id"]))
            self._event("post:"+message_id,member["todo_id"],"worker.post",
                        {"message_id":message_id,"worker_id":member["member_id"],"address":member["address"],"kind":kind,"relation":linked})
            return message_id

    def _current_member(self,member):
        w=self.row("SELECT * FROM workers WHERE worker_id=? AND route_state='bound'",(member["member_id"],))
        if not w or decode(w["binding"])!=member["binding"] or w["todo_id"]!=member["todo_id"]:
            raise Conflict("Worker membership changed")
        return w

    def queued_replies(self):
        return [{**r,"target":decode(r["target"]),"intent":decode(r["intent"])} for r in self.rows(
            "SELECT * FROM actions WHERE kind='send' AND sender='chief' AND state='prepared' AND association LIKE 'reply:%' ORDER BY created,id")]

    def admit_reply(self,aid,member=None,read_mail=False):
        """Exactly one path claims a queued reply: native send or Worker pull.
        A pull receipt is retrievable again after a lost CLI response.
        """
        with self.tx():
            a=self.row("SELECT * FROM actions WHERE id=? AND kind='send' AND sender='chief' AND association LIKE 'reply:%'",(aid,))
            if not a:return None
            t=self.todo(a["todo_id"]);b=decode(a["target"])
            w=self.row("SELECT * FROM workers WHERE worker_id=? AND route_state='bound'",(a["worker_id"],))
            if member:
                self._current_member(member)
                if a["worker_id"]!=member["member_id"] or a["todo_id"]!=member["todo_id"]:raise Conflict("reply belongs to another Worker")
            p=self.profile()
            receipt=decode(a["receipt"]) or {}
            # Do not surface an old instruction as new work after scope changes.
            valid=(p["mode"]=="auto" and p["generation"]==a["generation"] and t["revision"]==a["revision"]
                   and self.ready(t) and "send" in t["authority"] and w and decode(w["binding"])==b)
            if valid and a["state"]=="prepared":
                from .rook import admitted
                try:admitted(self,t,a)
                except Conflict:valid=False
            if a["state"]=="confirmed":
                if read_mail and valid and receipt.get("mail_read"):
                    return {**a,"target":b,"intent":decode(a["intent"]),"receipt":receipt}
                return None
            if a["state"]!="prepared":return None
            if not valid:
                self.db.execute("UPDATE actions SET state='cancelled',receipt=?,updated=? WHERE id=?",
                                (encode({"reason":"queued reply no longer has current authority or binding"}),now(),aid))
                return None
            if self.row("SELECT id FROM actions WHERE todo_id=? AND state='unknown' LIMIT 1",(a["todo_id"],)):return None
            if read_mail:
                if not member:raise Conflict("verified Worker required")
                receipt={"mail_read":True,"worker_id":a["worker_id"],"address":member["address"]}
                self.db.execute("UPDATE actions SET state='confirmed',receipt=?,updated=? WHERE id=?",(encode(receipt),now(),aid))
                a["state"]="confirmed"
            else:
                self.db.execute("UPDATE actions SET state='unknown',updated=? WHERE id=?",(now(),aid))
                a["state"]="unknown"
            return {**a,"target":b,"intent":decode(a["intent"]),"receipt":receipt}

    def defer_reply(self,aid,reason):
        with self.tx():
            self.db.execute("UPDATE actions SET state='prepared',receipt=?,updated=? WHERE id=? AND association LIKE 'reply:%' AND state='unknown'",
                            (encode({"reason":reason}),now(),aid))

    def coordinate(self,generation,wake,source_id,target,expected,note):
        """Persist a cross-goal observation, not an implicit dependency/authority edit."""
        if not note.strip() or len(note)>4000:raise Conflict("coordination requires a bounded specific finding")
        with self.tx():
            self.check_generation(generation)
            w=self.open_wake()
            if not w or w["id"]!=wake or w["state"]!="running" or w["generation"]!=generation:
                raise Conflict("coordination requires the current claimed wake")
            src=self.row("SELECT * FROM group_native WHERE id=? AND role='worker' AND kind IN ('worker_post','native_reply')",(source_id,))
            if not src or not src["todo_id"] or src["todo_id"]==target:raise Conflict("coordinate from actual evidence in another goal")
            t=self.todo(target)
            if t["revision"]!=expected or not self.ready(t) or "send" not in t["authority"]:
                raise Conflict("target goal is not currently delegated")
            import hashlib
            ident="coord:"+hashlib.sha256(encode([source_id,target]).encode()).hexdigest()
            payload={"source_message":source_id,"source_todo":src["todo_id"],"finding":note}
            old=self.row("SELECT payload FROM inbox WHERE id=?",(ident,))
            if old:
                if decode(old["payload"])!=payload:raise Conflict("coordination already recorded for this evidence")
                return ident
            self._event(ident,target,"goal.coordination",payload)
            self._publish(ident,target,"coordination","From "+src["todo_id"]+" / "+source_id+": "+note)
            return ident

    def capture_group(self,member,records,stream=None):
        """Atomically persist actual native records and their worker wake events."""
        with self.tx():
            # Fence a scan against a concurrent membership replacement or release.
            archive=None
            if member.get("archive_id"):
                archive=self.row("SELECT * FROM binding_history WHERE id=?",(member["archive_id"],))
                native=stream["format"]+":id:"+stream["session_id"] if stream else None
                if (not archive or archive["member_id"]!=member.get("member_id") or
                    decode(archive["binding"])!=member["binding"] or archive["native_session"]!=native):
                    return 0
                records=[r for r in records if r["kind"]=="native_reply" and
                         archive["joined_at"]<=r["created"]<=archive["retired_at"]]
            elif member["role"]=="chief":
                p=self.profile()
                if p["binding"]!=member["binding"] or p["activated_at"]!=member["joined"]:return 0
            else:
                w=self.row("SELECT * FROM workers WHERE todo_id=? AND address=?",(member["todo_id"],member["address"]))
                if not w or decode(w["binding"])!=member["binding"] or w["joined_at"]!=member["joined"]:return 0
                t=self.todo(member["todo_id"])
                if t["status"] in ("completed","cancelled"):
                    records=[r for r in records if r["created"]<=t["updated"] and r["kind"]=="native_reply"]
            if stream:
                native=stream["format"]+":id:"+stream["session_id"]
                if archive:pass
                elif member["role"]=="worker":
                    if w["native_session"] not in (None,native):return 0
                    self.db.execute("UPDATE workers SET native_session=? WHERE worker_id=?",(native,w["worker_id"]))
                    self.db.execute("UPDATE actions SET native_session=? WHERE worker_id=? AND target=? AND native_session IS NULL",
                                    (native,w["worker_id"],w["binding"]))
                else:
                    if p["native_session"] not in (None,native):return 0
                    self.db.execute("UPDATE chief SET native_session=? WHERE slot=1",(native,))
            added=0
            for r in records:
                n=self.db.execute("INSERT OR IGNORE INTO group_native(id,member,todo_id,role,address,session_id,kind,body,source,relation,created,captured,worker_id)"
                                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (r["id"],member["key"],member["todo_id"],member["role"],member["address"],r.get("session_id"),
                                 r["kind"],r["body"],r["source"],r.get("relation"),r["created"],now(),member.get("member_id"))).rowcount
                added+=n
                if n and member["role"]=="worker" and r["kind"]=="native_reply":
                    relation=r.get("relation") or ""
                    if relation.startswith("chief-msg:"):
                        aid=relation.split(":",1)[1]
                        a=self.row("SELECT * FROM actions WHERE id=? AND state='unknown' AND kind='send'",(aid,))
                        if a and a["todo_id"]==member["todo_id"] and (decode(a["target"])==member["binding"] or
                                (a["worker_id"]==member.get("member_id") and stream and a["native_session"]==native)) :
                            self.db.execute("UPDATE actions SET state='confirmed',receipt=?,updated=? WHERE id=? AND state='unknown'",
                                            (encode({"native_reply":r["id"],"source":r["source"],"transport_uncertain":True}),now(),aid))
                    if not archive or self.row("SELECT worker_id FROM workers WHERE worker_id=?",(member.get("member_id"),)):
                        self._event("reply:"+r["id"],member["todo_id"],"worker.reply",
                                    {"message_id":r["id"],"address":member["address"],"relation":r.get("relation")})
            if stream:
                self.db.execute("INSERT INTO group_streams(member,session_id,path,format,cursor,inode,relation) VALUES(?,?,?,?,?,?,?)"
                                " ON CONFLICT(member) DO UPDATE SET session_id=excluded.session_id,path=excluded.path,format=excluded.format,cursor=excluded.cursor,inode=excluded.inode,relation=excluded.relation",
                                (member["key"],stream["session_id"],stream["path"],stream["format"],stream["cursor"],stream["inode"],stream.get("relation")))
            return added

    def action_result(self, action_id, state, receipt):
        if state not in ("confirmed","absent","unknown"):
            raise Conflict("invalid action receipt")
        if not receipt:
            raise Conflict("receipt/evidence required")
        with self.tx(allow_frozen=True):
            a=self.row("SELECT * FROM actions WHERE id=?",(action_id,))
            if a and a["state"]=="confirmed" and (decode(a["receipt"]) or {}).get("native_reply"):
                return
            if not a or a["state"]!="unknown":
                raise Conflict("only in-flight/uncertain actions can be reconciled")
            self.db.execute("UPDATE actions SET state=?,receipt=?,updated=? WHERE id=?",
                            (state,encode(receipt),now(),action_id))

    def settle(self, wake_id, generation, summary, defer_unknown=False, quiet=False, notice=None):
        if not summary.strip():
            raise Conflict("settlement requires a disposition")
        if notice is not None and (quiet or not notice.strip() or len(notice)>80 or "\n" in notice):
            raise Conflict("a notice is one line of at most 80 characters on a visible settlement")
        with self.tx():
            self.check_generation(generation,auto=False)
            w=self.row("SELECT * FROM wakes WHERE id=?",(wake_id,))
            if not w or w["generation"]!=generation or w["state"]!="running":
                raise Conflict("wake not running")
            if self.row("SELECT id FROM actions WHERE wake_id=? AND state='prepared' AND COALESCE(association,'') NOT LIKE 'reply:%' LIMIT 1",(wake_id,)):
                raise Conflict("prepared actions remain")
            unknown=self.rows("SELECT id,todo_id FROM actions WHERE wake_id=? AND state='unknown'",(wake_id,))
            if unknown and not defer_unknown:
                raise Conflict("unknown actions remain; reconcile or explicitly defer")
            for a in unknown:
                self.db.execute("INSERT OR IGNORE INTO outbox(id,todo_id,kind,body,created) VALUES(?,?,'attention',?,?)",
                                ("action:"+a["id"],a["todo_id"],"Uncertain action requires reconciliation: "+a["id"],now()))
            if quiet and self.row("SELECT id FROM actions WHERE wake_id=? LIMIT 1",(wake_id,)):
                raise Conflict("a wake with external actions must have a visible disposition")
            if not quiet:
                self.db.execute("INSERT INTO outbox(id,kind,body,created,notice) VALUES(?,'wake',?,?,?)",
                                ("wake:"+wake_id,summary,now(),notice.strip() if notice else None))
            for r in self.rows("SELECT topic_id,upto FROM topic_reads WHERE wake_id=?",(wake_id,)):
                self.db.execute("UPDATE topics SET cursor=MAX(cursor,?),cursor_wake=? WHERE id=?",(r["upto"],wake_id,r["topic_id"]))
            self.db.execute("UPDATE inbox SET settled=1,disposition=? WHERE wake_id=?",("wake:"+wake_id,wake_id))
            self.db.execute("UPDATE wakes SET state='settled',summary=?,updated=? WHERE id=?",(summary,now(),wake_id))

    def note(self, note_id, kind, scope, body, source):
        if kind not in ("preference","project","lesson") or not body.strip() or not source.strip():
            raise Conflict("memory needs type, content and a source; authority is not memory")
        with self.tx():
            self.db.execute("INSERT INTO memory(id,kind,scope,body,source,updated) VALUES(?,?,?,?,?,?)"
                            " ON CONFLICT(id) DO UPDATE SET kind=excluded.kind,scope=excluded.scope,body=excluded.body,"
                            " source=excluded.source,updated=excluded.updated,active=1",
                            (note_id,kind,scope,body,source,now()))

    def retire_note(self,note_id):
        with self.tx():
            self.db.execute("UPDATE memory SET active=0,updated=? WHERE id=?",(now(),note_id))

    def snapshot(self):
        return {"chief":self.profile(),"todos":[self.todo(x["id"]) for x in self.rows("SELECT id FROM todos ORDER BY priority DESC,updated DESC")],
                "workers":self.workers(active_only=False),"wake":self.open_wake(),"pending":self.rows("SELECT id,todo_id,kind,wake_id FROM inbox WHERE settled=0 ORDER BY created"),
                "uncertain":self.rows("SELECT * FROM actions WHERE state IN ('unknown','prepared') ORDER BY updated"),
                "outbox":self.rows("SELECT * FROM outbox ORDER BY created DESC LIMIT 20"),
                "memory":self.rows("SELECT id,kind,scope,source,updated FROM memory WHERE active=1 ORDER BY updated DESC"),
                "launch_profiles":[r["name"] for r in self.rows("SELECT name FROM launch_profiles ORDER BY name")],
                "timers":self.rows("SELECT id,todo_id,due,payload FROM timers WHERE fired=0 AND cancelled=0 ORDER BY due"),
                "pending_launches":self.pending_launches()}
