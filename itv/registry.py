"""The Tool/Idea Registry: ITV's one SQLite store (PLAN rev 7 § Tool/Idea Registry, I9).

This module owns the schema. Other lanes keep their own domain SQL in their own modules and run it
inside `Registry.transaction()`; they do not create or alter tables.

Every write is safe to repeat: replaying the same inputs adds no rows. A mention without a URL stays
on the entity it first reached, even if another same-named one appears later. Entities merge on their own
only on an exact canonical repo/URL or exact normalized name (within one entity type); anything
ambiguous stays separate and is recorded in `merge_candidate` for `confirm_merge`/`reject_merge`.
One process-local connection, single thread. Do not `await` inside `transaction()`.
"""
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from itv.records import (Lifecycle, canonical_json, digest, identity_key, is_code_host,
                         normalize_name, squash_name, utc_iso)

SCHEMA_VERSION = 1
AUTO_URL_ACTOR = "auto:exact-url"

SCHEMA = """
CREATE TABLE drive_receipt (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stream TEXT NOT NULL CHECK (stream IN ('saved', 'backfill', 'watchlist')),
    doc_id TEXT NOT NULL,
    path TEXT NOT NULL DEFAULT '',
    modified_time TEXT NOT NULL,
    content_digest TEXT NOT NULL,
    first_observed_at TEXT NOT NULL,
    last_observed_at TEXT NOT NULL,
    parse_state TEXT NOT NULL DEFAULT 'pending'
        CHECK (parse_state IN ('pending', 'parsed', 'partial', 'failed')),
    gap_reason TEXT NOT NULL DEFAULT '',
    UNIQUE (doc_id, content_digest)
);
CREATE TABLE post (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL CHECK (platform IN ('instagram', 'youtube')),
    external_id TEXT NOT NULL,          -- BINARY collation: case-preserved and case-sensitive
    canonical_url TEXT NOT NULL,
    creator TEXT NOT NULL DEFAULT '',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    selected INTEGER NOT NULL DEFAULT 0 CHECK (selected IN (0, 1)),
    selected_at TEXT,
    disposition TEXT,                   -- advisory, current; e.g. comment_bait, no_action
    disposition_reason TEXT NOT NULL DEFAULT '',
    UNIQUE (platform, external_id)
);
CREATE TABLE post_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES post(id),
    receipt_id INTEGER REFERENCES drive_receipt(id),
    bot_update_id TEXT,
    locator TEXT NOT NULL DEFAULT '',
    fields_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    revision INTEGER NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    CHECK ((receipt_id IS NOT NULL AND bot_update_id IS NULL)
        OR (receipt_id IS NULL AND bot_update_id IS NOT NULL AND trim(bot_update_id) != '')),
    UNIQUE (post_id, revision)
);
CREATE UNIQUE INDEX post_evidence_once
    ON post_evidence (post_id, receipt_id IS NOT NULL, payload_hash);
CREATE TABLE gap (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id INTEGER REFERENCES drive_receipt(id),
    post_id INTEGER REFERENCES post(id),
    locator TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX gap_once ON gap (ifnull(receipt_id, 0), ifnull(post_id, 0), locator, reason);
CREATE TABLE entity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,   -- never reused, also after a merge
    type TEXT NOT NULL CHECK (type IN ('tool', 'technique', 'prompt_rule')),
    display_name TEXT NOT NULL,
    canonical_key TEXT NOT NULL UNIQUE,
    repo_url TEXT,
    homepage_url TEXT,
    resolved INTEGER NOT NULL DEFAULT 1 CHECK (resolved IN (0, 1)),
    lifecycle TEXT NOT NULL DEFAULT 'Untried'
        CHECK (lifecycle IN ('Untried', 'Tried', 'Adopted', 'Rejected')),
    created_at TEXT NOT NULL
);
CREATE TABLE alias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id INTEGER NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('name', 'url')),
    scope TEXT NOT NULL DEFAULT '',     -- the entity type a name was seen under; '' for URLs
    normalized TEXT NOT NULL,
    squashed TEXT NOT NULL DEFAULT '',
    original TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    bare INTEGER NOT NULL DEFAULT 0 CHECK (bare IN (0, 1)),  -- URL-less mentions go here
    UNIQUE (entity_id, kind, scope, normalized)
);
CREATE UNIQUE INDEX alias_bare ON alias (scope, normalized) WHERE bare = 1;
CREATE UNIQUE INDEX alias_url ON alias (normalized) WHERE kind = 'url';
CREATE INDEX alias_name ON alias (kind, scope, normalized);
CREATE INDEX alias_squashed ON alias (squashed) WHERE kind = 'name';
CREATE TABLE merge_candidate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    low_id INTEGER NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    high_id INTEGER NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'rejected')),
    decided_by TEXT,
    decided_at TEXT,
    created_at TEXT NOT NULL,
    CHECK (low_id < high_id),
    UNIQUE (low_id, high_id)
);
CREATE TABLE entity_merge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kept_id INTEGER NOT NULL REFERENCES entity(id),
    dropped_id INTEGER NOT NULL UNIQUE,     -- the row is gone; this is the record, not a redirect
    dropped_name TEXT NOT NULL,
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE entity_save (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id INTEGER NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    post_id INTEGER NOT NULL REFERENCES post(id),
    snippet TEXT NOT NULL DEFAULT '',
    evidence_id INTEGER REFERENCES post_evidence(id),
    created_at TEXT NOT NULL,
    UNIQUE (entity_id, post_id)
);
CREATE TABLE claim (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id INTEGER REFERENCES entity(id),    -- NULL: a bundle claim, attached to the post only
    post_id INTEGER REFERENCES post(id),
    evidence_id INTEGER REFERENCES post_evidence(id),
    source_url TEXT NOT NULL DEFAULT '',
    source_date TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    stance TEXT NOT NULL CHECK (stance IN ('supports', 'counters', 'context')),
    metric TEXT NOT NULL DEFAULT '',
    conditions TEXT NOT NULL DEFAULT '',
    verification TEXT NOT NULL DEFAULT 'unverified',
    created_at TEXT NOT NULL,
    CHECK (entity_id IS NOT NULL OR post_id IS NOT NULL OR source_url != '')
);
CREATE UNIQUE INDEX claim_once
    ON claim (ifnull(entity_id, 0), ifnull(post_id, 0), source_url, stance, text);
CREATE TABLE audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_key TEXT NOT NULL UNIQUE,     -- caller's replay key, e.g. entity + trigger + evidence
    entity_id INTEGER NOT NULL REFERENCES entity(id),
    at TEXT NOT NULL,
    trigger TEXT NOT NULL DEFAULT '',
    disposition TEXT NOT NULL
        CHECK (disposition IN ('shortlist', 'compare', 'defer', 'no_action', 'unresolved')),
    findings_json TEXT NOT NULL DEFAULT '{}',
    profile_facts_json TEXT NOT NULL DEFAULT '[]',
    alternatives_json TEXT NOT NULL DEFAULT '[]',
    uncertainty TEXT NOT NULL DEFAULT ''
);
CREATE TABLE entity_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,   -- order of events; `at` is informational
    entity_id INTEGER NOT NULL REFERENCES entity(id),
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL CHECK (to_status IN ('Untried', 'Tried', 'Adopted', 'Rejected')),
    actor TEXT NOT NULL CHECK (trim(actor) != ''),
    reason TEXT NOT NULL CHECK (trim(reason) != ''),
    scope TEXT NOT NULL DEFAULT 'global',
    at TEXT NOT NULL
);
CREATE TRIGGER entity_starts_untried BEFORE INSERT ON entity WHEN NEW.lifecycle != 'Untried'
BEGIN SELECT RAISE(ABORT, 'lifecycle changes only through entity_event'); END;
CREATE TRIGGER entity_lifecycle_guard BEFORE UPDATE OF lifecycle ON entity
WHEN NEW.lifecycle != OLD.lifecycle AND NEW.lifecycle IS NOT
     (SELECT to_status FROM entity_event WHERE entity_id = NEW.id ORDER BY id DESC LIMIT 1)
BEGIN SELECT RAISE(ABORT, 'lifecycle changes only through entity_event'); END;
CREATE TRIGGER entity_event_applies AFTER INSERT ON entity_event
BEGIN UPDATE entity SET lifecycle = NEW.to_status WHERE id = NEW.entity_id; END;

CREATE TABLE approval (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK (scope IN ('privileged_eval', 'persistent_apply')),
    entity_id INTEGER REFERENCES entity(id),
    plan_hash TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    effect_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    decision TEXT NOT NULL DEFAULT 'pending'
        CHECK (decision IN ('pending', 'approved', 'declined', 'notes')),
    decided_by TEXT,
    decided_at TEXT,
    bot_update_id TEXT,
    note TEXT NOT NULL DEFAULT '',
    UNIQUE (plan_id, version, scope)
);
CREATE TRIGGER approval_plan_immutable
BEFORE UPDATE OF plan_id, version, scope, plan_hash, plan_json, effect_key, created_at, expires_at
ON approval
BEGIN SELECT RAISE(ABORT, 'an approval plan version is immutable'); END;
CREATE TRIGGER approval_decided_once
BEFORE UPDATE OF decision, decided_by, decided_at, bot_update_id, note ON approval
WHEN OLD.decision != 'pending'
BEGIN SELECT RAISE(ABORT, 'this approval is already decided'); END;
CREATE TRIGGER approval_kept BEFORE DELETE ON approval
BEGIN SELECT RAISE(ABORT, 'approvals are never deleted'); END;

CREATE TABLE trial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    approval_id INTEGER NOT NULL UNIQUE REFERENCES approval(id),
    entity_id INTEGER REFERENCES entity(id),
    target_sessions INTEGER NOT NULL CHECK (target_sessions > 0),
    baseline_json TEXT NOT NULL DEFAULT '{}',
    state TEXT NOT NULL DEFAULT 'observing',
    result_json TEXT NOT NULL DEFAULT '{}',
    decision TEXT,
    decided_by TEXT,
    decided_at TEXT,
    started_at TEXT NOT NULL
);
CREATE TABLE trial_session (                    -- one row per observed real session
    trial_id INTEGER NOT NULL REFERENCES trial(id),
    session_id TEXT NOT NULL,
    observed_json TEXT NOT NULL DEFAULT '{}',
    observed_at TEXT NOT NULL,
    PRIMARY KEY (trial_id, session_id)
);
CREATE TABLE outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    intent_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    state TEXT NOT NULL DEFAULT 'pending'
        CHECK (state IN ('pending', 'in_flight', 'done', 'uncertain', 'failed')),
    result_json TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE lane_state (                       -- small durable values, e.g. a bot update offset
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (namespace, key)
);
"""

# Which outbox states a claimed or parked intent may move to. 'done' is final.
_SETTLE = {"in_flight": ("done", "failed", "uncertain"),
           "uncertain": ("done", "failed", "pending"),
           "failed": ("pending",)}


@dataclass(frozen=True)
class Upsert:
    id: int
    created: bool


@dataclass(frozen=True)
class Receipt:
    id: int
    created: bool
    parse_state: str

    @property
    def needs_processing(self):
        return self.parse_state == "pending"


class Registry:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, isolation_level=None, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._depth = 0
        try:
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._create_schema()
        except BaseException:
            self._conn.close()
            raise

    def _create_schema(self):
        with self.transaction() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError(f"registry schema {version} is newer than {SCHEMA_VERSION}")
            if version == 0:
                # executescript() would commit first, so run the statements one at a time.
                statement = ""
                for line in SCHEMA.splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        conn.execute(statement)
                        statement = ""
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def transaction(self):
        """All-or-nothing block yielding the connection (rows are `sqlite3.Row`).

        Registry methods called inside join it. A nested block that raises undoes only itself.
        """
        depth = self._depth
        self._conn.execute(f"SAVEPOINT s{depth}" if depth else "BEGIN IMMEDIATE")
        self._depth += 1
        try:
            yield self._conn
            self._conn.execute(f"RELEASE s{depth}" if depth else "COMMIT")
        except BaseException:
            if self._conn.in_transaction:
                if depth:
                    self._conn.execute(f"ROLLBACK TO s{depth}")
                    self._conn.execute(f"RELEASE s{depth}")
                else:
                    self._conn.execute("ROLLBACK")
            raise
        finally:
            self._depth -= 1

    def _one(self, sql, *params):
        with self.transaction() as conn:
            row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def _all(self, sql, *params):
        with self.transaction() as conn:
            return [dict(row) for row in conn.execute(sql, params)]

    def counts(self):
        """Row count of every table, to prove that a replay changed nothing."""
        with self.transaction() as conn:
            names = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
                " AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            return {n: conn.execute(f"SELECT count(*) FROM {n}").fetchone()[0] for n in names}

    # --- receipts, posts, evidence, gaps -----------------------------------------------------

    def record_receipt(self, document):
        """Register an exported report. Same document and content: only the observation moves on."""
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT id, parse_state FROM drive_receipt WHERE doc_id = ? AND content_digest = ?",
                (document.doc_id, document.content_digest)).fetchone()
            if row:
                conn.execute(
                    "UPDATE drive_receipt SET last_observed_at = max(last_observed_at, ?),"
                    " modified_time = max(modified_time, ?) WHERE id = ?",
                    (document.observed_at, document.modified_time, row["id"]))
                return Receipt(row["id"], False, row["parse_state"])
            receipt_id = conn.execute(
                "INSERT INTO drive_receipt (stream, doc_id, path, modified_time, content_digest,"
                " first_observed_at, last_observed_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (document.stream, document.doc_id, document.path, document.modified_time,
                 document.content_digest, document.observed_at, document.observed_at)).lastrowid
            return Receipt(receipt_id, True, "pending")

    def set_receipt_state(self, receipt_id, state, gap_reason=""):
        with self.transaction() as conn:
            conn.execute("UPDATE drive_receipt SET parse_state = ?, gap_reason = ? WHERE id = ?",
                         (state, gap_reason, receipt_id))

    def upsert_post(self, key, *, seen_at=None, creator="", selected=False):
        seen_at = utc_iso(seen_at)
        with self.transaction() as conn:
            row = conn.execute("SELECT id FROM post WHERE platform = ? AND external_id = ?",
                               (key.platform, key.external_id)).fetchone()
            if not row:
                post_id = conn.execute(
                    "INSERT INTO post (platform, external_id, canonical_url, creator,"
                    " first_seen_at, last_seen_at, selected, selected_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (key.platform, key.external_id, key.canonical_url, creator, seen_at, seen_at,
                     int(selected), seen_at if selected else None)).lastrowid
                return Upsert(post_id, True)
            conn.execute(
                "UPDATE post SET first_seen_at = min(first_seen_at, ?),"
                " last_seen_at = max(last_seen_at, ?), selected = max(selected, ?),"
                " selected_at = CASE WHEN ? THEN min(ifnull(selected_at, ?), ?)"
                " ELSE selected_at END,"
                " creator = CASE WHEN creator = '' THEN ? ELSE creator END WHERE id = ?",
                (seen_at, seen_at, int(selected), int(selected), seen_at, seen_at, creator,
                 row["id"]))
            return Upsert(row["id"], False)

    def get_post(self, post_id):
        return self._one("SELECT * FROM post WHERE id = ?", post_id)

    def find_post(self, key):
        return self._one("SELECT * FROM post WHERE platform = ? AND external_id = ?",
                         key.platform, key.external_id)

    def set_disposition(self, post_id, disposition, reason=""):
        with self.transaction() as conn:
            conn.execute("UPDATE post SET disposition = ?, disposition_reason = ? WHERE id = ?",
                         (disposition, reason, post_id))

    def add_evidence(self, post_id, fields, *, receipt_id=None, bot_update_id=None, locator="",
                     seen_at=None):
        """A new revision only for content this post has not had. Exactly one source is needed."""
        fields_json = canonical_json(dict(fields))
        payload_hash = digest(fields_json)
        seen_at = utc_iso(seen_at)
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT id FROM post_evidence WHERE post_id = ? AND (receipt_id IS NOT NULL) = ?"
                " AND payload_hash = ?",
                (post_id, int(receipt_id is not None), payload_hash)).fetchone()
            if row:
                conn.execute("UPDATE post_evidence SET last_seen_at = max(last_seen_at, ?)"
                             " WHERE id = ?", (seen_at, row["id"]))
                return Upsert(row["id"], False)
            evidence_id = conn.execute(
                "INSERT INTO post_evidence (post_id, receipt_id, bot_update_id, locator,"
                " fields_json, payload_hash, revision, first_seen_at, last_seen_at)"
                " VALUES (?, ?, ?, ?, ?, ?,"
                " (SELECT ifnull(max(revision), 0) + 1 FROM post_evidence WHERE post_id = ?),"
                " ?, ?)",
                (post_id, receipt_id, bot_update_id, locator, fields_json, payload_hash, post_id,
                 seen_at, seen_at)).lastrowid
            return Upsert(evidence_id, True)

    def current_evidence(self, post_id):
        """The most recently seen report revision (latest revision on a tie), with `fields` decoded.

        Bot submissions are evidence of selection only and are never returned here. The text of a
        video a post refers to (`itv.references`, marked `ref:`) counts as a report's does.
        """
        row = self._one("SELECT * FROM post_evidence WHERE post_id = ? AND (receipt_id IS NOT NULL"
                        " OR bot_update_id LIKE 'ref:%')"
                        " ORDER BY last_seen_at DESC, revision DESC LIMIT 1", post_id)
        if row:
            row["fields"] = json.loads(row.pop("fields_json"))
        return row

    def record_gap(self, gap, *, receipt_id=None, post_id=None):
        with self.transaction() as conn:
            return conn.execute(
                "INSERT OR IGNORE INTO gap (receipt_id, post_id, locator, reason, detail,"
                " created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (receipt_id, post_id, gap.locator, gap.reason, gap.detail, utc_iso())).rowcount == 1

    # --- entities ----------------------------------------------------------------------------

    def get_entity(self, entity_id):
        return self._one("SELECT * FROM entity WHERE id = ?", entity_id)

    def find_entity(self, name, type):
        """The entity a bare mention of `name` would attach to, or None if none or ambiguous."""
        with self.transaction() as conn:
            normalized = normalize_name(name)
            chosen = (self._bound(conn, normalized, str(type))
                      or self._choose(self._by_name(conn, normalized, str(type))))
            return dict(chosen) if chosen else None

    def upsert_entity(self, candidate, *, source="", post_id=None):
        """Attach a pointer to its entity, creating one when no exact and unambiguous match.

        An entity that posts other than `post_id` have saved gains no new address this way: the
        two stay separate and Dan is asked. Only a pointer with its exact repo may add a homepage.
        """
        normalized = normalize_name(candidate.name)
        repo_url, home_url = candidate.repo_url, candidate.homepage_url
        if not identity_key(repo_url) and is_code_host(home_url):
            repo_url, home_url = home_url, ""
        repo_key, home_key = identity_key(repo_url), identity_key(home_url)
        bare_mention = not (repo_key or home_key)

        def conflicts(entity):
            return any(new and old and new != old for new, old in (
                (repo_key, identity_key(entity["repo_url"])),
                (home_key, identity_key(entity["homepage_url"]))))

        with self.transaction() as conn:
            by_repo, by_home = (self._by_url(conn, k) for k in (repo_key, home_key))
            entity, url_clash = by_repo, None
            if by_home:
                if entity is None:
                    # A shared homepage does not join two different repositories.
                    old_repo = identity_key(by_home["repo_url"])
                    if repo_key and old_repo and old_repo != repo_key:
                        url_clash = by_home
                    else:
                        entity = by_home
                elif entity["id"] != by_home["id"]:
                    url_clash = by_home

            same_name = self._by_name(conn, normalized, candidate.type)
            if bare_mention:
                entity = (self._bound(conn, normalized, candidate.type)
                          or self._choose(same_name))
            elif entity is None and url_clash is None and not any(map(conflicts, same_name)):
                entity = self._choose(same_name, has_url=True)

            unsure = None
            if entity and not by_repo and any(
                    key and not identity_key(entity[column]) for key, column in (
                        (repo_key, "repo_url"), (home_key, "homepage_url"))):
                if conn.execute("SELECT 1 FROM entity_save WHERE entity_id = ? AND post_id IS NOT ?",
                                (entity["id"], post_id)).fetchone():
                    unsure, entity = entity, None
                    # A later mention without an address still means the established one.
                    conn.execute("UPDATE OR IGNORE alias SET bare = 1 WHERE entity_id = ?"
                                 " AND kind = 'name' AND scope = ? AND normalized = ?",
                                 (unsure["id"], candidate.type, normalized))

            created = entity is None
            if created:
                key = repo_key or home_key or f"{candidate.type}:{normalized}"
                if self._by_key(conn, key):   # e.g. a homepage shared by two repositories
                    key = f"{candidate.type}:{normalized}#{repo_key or home_key}"
                entity_id = conn.execute(
                    "INSERT INTO entity (type, display_name, canonical_key, resolved, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (candidate.type, candidate.name.strip(), key, int(candidate.resolved),
                     utc_iso())).lastrowid
            else:
                entity_id = entity["id"]

            self._add_alias(conn, entity_id, "name", candidate.type, normalized, candidate.name,
                            source)
            if bare_mention:
                conn.execute("UPDATE OR IGNORE alias SET bare = 1 WHERE entity_id = ?"
                             " AND kind = 'name' AND scope = ? AND normalized = ?",
                             (entity_id, candidate.type, normalized))
            for key, url in ((repo_key, repo_url), (home_key, home_url)):
                if key:
                    self._add_alias(conn, entity_id, "url", "", key, url, source)
            self._fill_identity(conn, entity_id, repo_url if repo_key else None,
                                home_url if home_key else None, candidate.resolved)

            if url_clash and url_clash["id"] != entity_id:
                self.add_merge_candidate(entity_id, url_clash["id"], "same_url")
            if unsure:
                self.add_merge_candidate(entity_id, unsure["id"],
                                         "same_url" if unsure == by_home else "same_name")
            if created:
                for other in same_name:
                    self.add_merge_candidate(entity_id, other["id"], "same_name")
                for row in conn.execute(
                        "SELECT DISTINCT entity_id, normalized FROM alias WHERE kind = 'name'"
                        " AND squashed = ? AND entity_id != ?",
                        (squash_name(candidate.name), entity_id)).fetchall():
                    reason = ("same_name_other_type" if row["normalized"] == normalized
                              else "similar_name")
                    self.add_merge_candidate(entity_id, row["entity_id"], reason)
            return Upsert(entity_id, created)

    def set_identity(self, entity_id, *, repo_url=None, homepage_url=None, source=""):
        """Attach a verified URL to an entity and return the surviving id.

        An exact URL already held by another entity merges this one into it, unless the two have
        different repositories: then they stay separate and become a merge candidate.
        """
        with self.transaction() as conn:
            for kind, url in (("repo", repo_url), ("homepage", homepage_url)):
                if not url:
                    continue
                if kind == "homepage" and is_code_host(url):
                    kind = "repo"
                key = identity_key(url)
                if not key:
                    raise ValueError(f"not an identifying URL: {url}")
                entity = self._require(conn, entity_id)
                holder = self._by_url(conn, key)
                if holder and holder["id"] != entity_id:
                    mine, theirs = (identity_key(e["repo_url"]) for e in (entity, holder))
                    if mine and theirs and mine != theirs:
                        self.add_merge_candidate(entity_id, holder["id"], "same_url")
                        continue
                    self._merge(conn, holder["id"], entity_id, AUTO_URL_ACTOR,
                                f"exact URL match: {key}")
                    entity_id = holder["id"]
                self._add_alias(conn, entity_id, "url", "", key, url, source)
                self._fill_identity(conn, entity_id, url if kind == "repo" else None,
                                    url if kind == "homepage" else None, True)
        return entity_id

    def add_merge_candidate(self, entity_a, entity_b, reason):
        """Record an ambiguous pair once; a rejected pair stays rejected. True if newly added."""
        low, high = sorted((entity_a, entity_b))
        if low == high:
            return False
        with self.transaction() as conn:
            return conn.execute(
                "INSERT OR IGNORE INTO merge_candidate (low_id, high_id, reason, created_at)"
                " VALUES (?, ?, ?, ?)", (low, high, reason, utc_iso())).rowcount == 1

    def merge_candidates(self, *, status="pending"):
        return self._all("SELECT * FROM merge_candidate WHERE status = ? ORDER BY id", status)

    def reject_merge(self, candidate_id, *, actor):
        if not actor.strip():
            raise ValueError("a merge decision needs an actor")
        with self.transaction() as conn:
            conn.execute("UPDATE merge_candidate SET status = 'rejected', decided_by = ?,"
                         " decided_at = ? WHERE id = ? AND status = 'pending'",
                         (actor, utc_iso(), candidate_id))

    def confirm_merge(self, keep_id, drop_id, *, actor, reason):
        """Move aliases, saves, claims and history from `drop_id` onto `keep_id`, then delete it.

        Returns the surviving id. Repeating a merge already made does nothing.
        """
        if not actor.strip() or not reason.strip():
            raise ValueError("a merge needs an actor and a reason")
        if keep_id == drop_id:
            raise ValueError("cannot merge an entity with itself")
        with self.transaction() as conn:
            def survivor(entity_id):
                row = conn.execute("SELECT kept_id FROM entity_merge WHERE dropped_id = ?",
                                   (entity_id,)).fetchone()
                return row["kept_id"] if row else entity_id

            if survivor(drop_id) != drop_id:
                if survivor(keep_id) != survivor(drop_id):
                    raise ValueError(f"entity {drop_id} was already merged elsewhere")
                return survivor(drop_id)
            self._require(conn, keep_id)
            self._require(conn, drop_id)
            self._merge(conn, keep_id, drop_id, actor, reason)
            return keep_id

    def _merge(self, conn, keep_id, drop_id, actor, reason):
        keep, drop = self._require(conn, keep_id), self._require(conn, drop_id)
        status = keep["lifecycle"]
        if status == Lifecycle.UNTRIED:
            status = drop["lifecycle"]
        bindings = conn.execute("SELECT scope, normalized FROM alias WHERE entity_id = ?"
                                " AND bare = 1", (drop_id,)).fetchall()
        # OR IGNORE: what the survivor already has stays; the duplicate goes with the old entity.
        for table in ("alias", "entity_save", "claim"):
            conn.execute(f"UPDATE OR IGNORE {table} SET entity_id = ? WHERE entity_id = ?",
                         (keep_id, drop_id))
        conn.execute("DELETE FROM claim WHERE entity_id = ?", (drop_id,))
        for table in ("audit", "entity_event", "approval", "trial"):
            conn.execute(f"UPDATE {table} SET entity_id = ? WHERE entity_id = ?",
                         (keep_id, drop_id))
        latest = conn.execute("SELECT to_status FROM entity_event WHERE entity_id = ?"
                              " ORDER BY id DESC LIMIT 1", (keep_id,)).fetchone()
        if latest and (status != keep["lifecycle"] or latest["to_status"] != status):
            self._add_event(conn, keep_id, keep["lifecycle"], status, actor,
                            f"merged {drop['display_name']}: {reason}", "global", utc_iso())

        pairs = conn.execute("SELECT * FROM merge_candidate WHERE low_id = ? OR high_id = ?",
                             (drop_id, drop_id)).fetchall()
        for pair in pairs:
            conn.execute("DELETE FROM merge_candidate WHERE id = ?", (pair["id"],))
            other = pair["high_id"] if pair["low_id"] == drop_id else pair["low_id"]
            if other != keep_id:
                conn.execute(
                    "INSERT OR IGNORE INTO merge_candidate (low_id, high_id, reason, status,"
                    " decided_by, decided_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (*sorted((keep_id, other)), pair["reason"], pair["status"], pair["decided_by"],
                     pair["decided_at"], pair["created_at"]))

        conn.execute("UPDATE entity_merge SET kept_id = ? WHERE kept_id = ?", (keep_id, drop_id))
        conn.execute("INSERT INTO entity_merge (kept_id, dropped_id, dropped_name, actor, reason,"
                     " at) VALUES (?, ?, ?, ?, ?, ?)",
                     (keep_id, drop_id, drop["display_name"], actor, reason, utc_iso()))
        conn.execute("DELETE FROM entity WHERE id = ?", (drop_id,))
        for row in bindings:   # a duplicate alias went with the old entity; keep its binding
            conn.execute("UPDATE alias SET bare = 1 WHERE entity_id = ? AND kind = 'name'"
                         " AND scope = ? AND normalized = ?",
                         (keep_id, row["scope"], row["normalized"]))
        self._fill_identity(conn, keep_id, drop["repo_url"], drop["homepage_url"],
                            drop["resolved"])

    def _require(self, conn, entity_id):
        row = conn.execute("SELECT * FROM entity WHERE id = ?", (entity_id,)).fetchone()
        if not row:
            raise ValueError(f"no entity {entity_id}")
        return row

    def _by_key(self, conn, canonical_key):
        return conn.execute("SELECT * FROM entity WHERE canonical_key = ?",
                            (canonical_key,)).fetchone()

    def _by_url(self, conn, key):
        if not key:
            return None
        return conn.execute(
            "SELECT e.* FROM alias a JOIN entity e ON e.id = a.entity_id"
            " WHERE a.kind = 'url' AND a.normalized = ?", (key,)).fetchone()

    def _by_name(self, conn, normalized, type):
        return conn.execute(
            "SELECT * FROM entity WHERE id IN (SELECT entity_id FROM alias WHERE kind = 'name'"
            " AND scope = ? AND normalized = ?) ORDER BY id", (type, normalized)).fetchall()

    def _bound(self, conn, normalized, type):
        return conn.execute(
            "SELECT e.* FROM alias a JOIN entity e ON e.id = a.entity_id"
            " WHERE a.bare = 1 AND a.scope = ? AND a.normalized = ?", (type, normalized)).fetchone()

    @staticmethod
    def _choose(matches, *, has_url=False):
        """The one entity an exact name points to: the only match, or for a mention without a URL
        the only match that has none. None means ambiguous or absent."""
        if len(matches) == 1:
            return matches[0]
        if has_url:
            return None
        bare = [m for m in matches if not m["repo_url"] and not m["homepage_url"]]
        return bare[0] if len(bare) == 1 else None

    @staticmethod
    def _add_alias(conn, entity_id, kind, scope, normalized, original, source):
        squashed = squash_name(original) if kind == "name" else ""
        conn.execute(
            "INSERT OR IGNORE INTO alias (entity_id, kind, scope, normalized, squashed, original,"
            " source) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (entity_id, kind, scope, normalized, squashed, original, source))

    def _fill_identity(self, conn, entity_id, repo_url, homepage_url, resolved):
        """Fill missing URLs (never replace one) and move the canonical key to the best of them."""
        conn.execute(
            "UPDATE entity SET repo_url = coalesce(repo_url, ?),"
            " homepage_url = coalesce(homepage_url, ?), resolved = max(resolved, ?) WHERE id = ?",
            (repo_url or None, homepage_url or None, int(bool(resolved or repo_url or homepage_url)),
             entity_id))
        entity = self._require(conn, entity_id)
        key = identity_key(entity["repo_url"]) or identity_key(entity["homepage_url"])
        if key:
            conn.execute("UPDATE OR IGNORE entity SET canonical_key = ? WHERE id = ?",
                         (key, entity_id))

    def survivor(self, entity_id):
        """The entity a merged one went into, or None."""
        with self.transaction() as conn:
            row = conn.execute("SELECT kept_id FROM entity_merge WHERE dropped_id = ?",
                               (entity_id,)).fetchone()
        return self.get_entity(row["kept_id"]) if row else None

    # --- saves, claims, lifecycle ------------------------------------------------------------

    def link_save(self, entity_id, post_id, snippet="", *, evidence_id=None):
        with self.transaction() as conn:
            row = conn.execute("SELECT id FROM entity_save WHERE entity_id = ? AND post_id = ?",
                               (entity_id, post_id)).fetchone()
            if row:
                return Upsert(row["id"], False)
            save_id = conn.execute(
                "INSERT INTO entity_save (entity_id, post_id, snippet, evidence_id, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (entity_id, post_id, snippet, evidence_id, utc_iso())).lastrowid
            return Upsert(save_id, True)

    def add_claim(self, claim, *, entity_id=None, post_id=None, evidence_id=None):
        """Store a claim once per (entity, post, source, stance, text). A replay changes nothing,
        so a verification state set later survives. Never touches lifecycle."""
        with self.transaction() as conn:
            row = conn.execute(
                "SELECT id FROM claim WHERE entity_id IS ? AND post_id IS ? AND source_url = ?"
                " AND stance = ? AND text = ?",
                (entity_id, post_id, claim.source_url, claim.stance, claim.text)).fetchone()
            if row:
                return Upsert(row["id"], False)
            claim_id = conn.execute(
                "INSERT INTO claim (entity_id, post_id, evidence_id, source_url, source_date, text,"
                " stance, metric, conditions, verification, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (entity_id, post_id, evidence_id, claim.source_url, claim.source_date, claim.text,
                 claim.stance, claim.metric, claim.conditions, claim.verification,
                 utc_iso())).lastrowid
            return Upsert(claim_id, True)

    def set_lifecycle(self, entity_id, status, *, actor, reason, scope="global", at=None):
        """Record a lifecycle event. Returns False (no event) if the entity already has `status`."""
        status = Lifecycle(status)
        if not actor.strip() or not reason.strip():
            raise ValueError("a lifecycle change needs an actor and a reason")
        with self.transaction() as conn:
            current = self._require(conn, entity_id)["lifecycle"]
            if current == status:
                return False
            self._add_event(conn, entity_id, current, status, actor, reason, scope, utc_iso(at))
            return True

    @staticmethod
    def _add_event(conn, entity_id, from_status, to_status, actor, reason, scope, at):
        conn.execute(
            "INSERT INTO entity_event (entity_id, from_status, to_status, actor, reason, scope, at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (entity_id, from_status, to_status, actor, reason, scope, at))

    def lifecycle_view(self):
        """Every Tried/Adopted/Rejected entity with the event that put it there."""
        return self._all(
            "SELECT e.id, e.type, e.display_name, e.canonical_key, e.lifecycle, v.actor, v.reason,"
            " v.scope, v.at FROM entity e JOIN entity_event v ON v.id ="
            " (SELECT max(id) FROM entity_event WHERE entity_id = e.id)"
            " WHERE e.lifecycle != 'Untried' ORDER BY e.lifecycle, e.display_name, e.id")

    # --- outbox and lane state ---------------------------------------------------------------

    def add_intent(self, key, kind, payload=None):
        """Queue one logical delivery or job. A repeated key is ignored; True if newly added."""
        now = utc_iso()
        with self.transaction() as conn:
            return conn.execute(
                "INSERT OR IGNORE INTO outbox (intent_key, kind, payload_json, created_at,"
                " updated_at) VALUES (?, ?, ?, ?, ?)",
                (key, kind, canonical_json(payload or {}), now, now)).rowcount == 1

    def claim_intent(self, key):
        """pending -> in_flight, for exactly one caller. Commit this before the external effect."""
        with self.transaction() as conn:
            return conn.execute(
                "UPDATE outbox SET state = 'in_flight', attempts = attempts + 1, updated_at = ?"
                " WHERE intent_key = ? AND state = 'pending'", (utc_iso(), key)).rowcount == 1

    def settle_intent(self, key, state, result=None):
        """Record an outcome. An uncertain effect must be reconciled before it goes to pending."""
        with self.transaction() as conn:
            row = conn.execute("SELECT state FROM outbox WHERE intent_key = ?", (key,)).fetchone()
            if not row or state not in _SETTLE.get(row["state"], ()):
                raise ValueError(f"intent {key!r}: cannot move "
                                 f"{row['state'] if row else 'missing'} -> {state}")
            conn.execute(
                "UPDATE outbox SET state = ?, result_json = coalesce(?, result_json),"
                " updated_at = ? WHERE intent_key = ?",
                (state, None if result is None else canonical_json(result), utc_iso(), key))

    def recover_intents(self, *, kind=None):
        """On restart: what was in flight may or may not have happened, so mark it uncertain.

        Pass `kind` when another process dispatches other kinds.
        """
        with self.transaction() as conn:
            stuck = self.intents(state="in_flight", kind=kind)
            for intent in stuck:
                self.settle_intent(intent["key"], "uncertain")
                intent["state"] = "uncertain"
        return stuck

    def intents(self, *, state=None, kind=None):
        rows = self._all(
            "SELECT * FROM outbox WHERE (?1 IS NULL OR state = ?1)"
            " AND (?2 IS NULL OR kind = ?2) ORDER BY id", state, kind)
        return [{"key": r["intent_key"], "kind": r["kind"], "state": r["state"],
                 "payload": json.loads(r["payload_json"]),
                 "result": json.loads(r["result_json"]) if r["result_json"] else None,
                 "attempts": r["attempts"], "created_at": r["created_at"],
                 "updated_at": r["updated_at"]} for r in rows]

    def get_state(self, namespace, key, default=None):
        row = self._one("SELECT value_json FROM lane_state WHERE namespace = ? AND key = ?",
                        namespace, key)
        return json.loads(row["value_json"]) if row else default

    def set_state(self, namespace, key, value):
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO lane_state (namespace, key, value_json, updated_at)"
                " VALUES (?, ?, ?, ?) ON CONFLICT (namespace, key) DO UPDATE SET"
                " value_json = excluded.value_json, updated_at = excluded.updated_at",
                (namespace, key, canonical_json(value), utc_iso()))
