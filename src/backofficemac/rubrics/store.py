"""The store a recursive judge searches (ADR0030): the repo as a small graph in SQLite, in memory.

    nodes(id, kind, seq, label, text, chars)   kind: file | section (a markdown heading, a Python def)
    edges(src, dst, rel)                       rel: contains | links (one file names another) | imports
    nodes_fts(id, label, text)                 full-text search

Loading is pure: files in, rows out. The judge reads it only through `sql`, which is read-only and
capped, so no result can flood its context.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path, PurePosixPath

from .submission import texts, tracked

ROWS, CHARS = 200, 8_000  # the most one sql call returns
SECTION = {
    ".md": r"(?m)^#{1,4} .+",
    ".mdx": r"(?m)^#{1,4} .+",
    ".py": r"(?m)^(?:async def|def|class) \w+",
}
SCHEMA = """CREATE TABLE nodes(id TEXT PRIMARY KEY, kind TEXT, seq INT, label TEXT, text TEXT, chars INT);
CREATE TABLE edges(src TEXT, dst TEXT, rel TEXT);
CREATE VIRTUAL TABLE nodes_fts USING fts5(id UNINDEXED, label, text);"""


class Store:
    def __init__(self, files: list[tuple[str, str]], binaries: list[str] = ()):
        """`files` are (path, text); `binaries` are tracked files with no text (images, PDFs): listed,
        so the judge knows they exist, as the whole-repo judge's file list shows them."""
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(SCHEMA)
        names = {n for n, _ in files} | set(binaries)
        for name in binaries:
            self._add(name, "binary", -1, name, "")
        for seq, (name, text) in enumerate(files):
            self._add(name, "file", seq, name, text)
            for i, (label, body) in enumerate(_sections(name, text)):
                self._add(f"{name}#{i}", "section", seq, label, body)
                self.db.execute(
                    "INSERT INTO edges VALUES (?,?,'contains')", (name, f"{name}#{i}")
                )
            for dst, rel in _links(name, text, names):
                self.db.execute("INSERT INTO edges VALUES (?,?,?)", (name, dst, rel))
        self.db.execute("PRAGMA query_only = ON")

    def _add(self, id: str, kind: str, seq: int, label: str, text: str) -> None:
        self.db.execute(
            "INSERT INTO nodes VALUES (?,?,?,?,?,?)",
            (id, kind, seq, label, text, len(text)),
        )
        self.db.execute("INSERT INTO nodes_fts VALUES (?,?,?)", (id, label, text))

    def sql(self, query: str) -> str:
        """Rows as JSON objects: at most ROWS rows and CHARS characters, saying what was cut."""
        try:
            cur = self.db.execute(query)
        except sqlite3.Error as e:
            return f"error: {e}"
        cols = [c[0] for c in cur.description or []]
        rows = [dict(zip(cols, r)) for r in cur.fetchmany(ROWS + 1)]
        out = json.dumps(rows[:ROWS], ensure_ascii=False)
        notes = [f"more than {ROWS} rows; add LIMIT or WHERE"] * (len(rows) > ROWS)
        if len(out) > CHARS:
            out, notes = (
                out[:CHARS],
                notes
                + [f"cut at {CHARS} characters; select substr(text, start, 6000)"],
            )
        return out + "".join(f"\n[{n}]" for n in notes)

    def text(self, ids: list[str], limit: int) -> str:
        """The named nodes' text, for a sub-call, up to `limit` characters in all."""
        marks = ",".join("?" * len(ids))
        rows = self.db.execute(
            f"SELECT id, text FROM nodes WHERE id IN ({marks})", ids
        ).fetchall()
        return "".join(f"\n===== {i} =====\n{t}" for i, t in rows)[:limit]

    def overview(self) -> str:
        """What the judge sees instead of the input: the schema, counts and every file with its size."""
        kinds = Counter(k for (k,) in self.db.execute("SELECT kind FROM nodes"))
        rels = Counter(r for (r,) in self.db.execute("SELECT rel FROM edges"))
        files = self.db.execute(
            "SELECT id, chars FROM nodes WHERE kind = 'file' ORDER BY seq"
        ).fetchall()
        total = sum(c for _, c in files)
        binaries = [n for (n,) in self.db.execute("SELECT id FROM nodes WHERE kind = 'binary' ORDER BY id")]
        # A run's Episode folders (those with events.jsonl) are one line, so committing Episodes keeps this short.
        eps = {n.removesuffix("events.jsonl"): n.rsplit("/", 2)[0] + "/*/" for n, _ in files if n.endswith("/events.jsonl")}
        fold = lambda n: next((run for e, run in eps.items() if n.startswith(e)), n)
        sizes, count = Counter(), Counter()
        for n, c in files:
            sizes[fold(n)] += c
            count[fold(n)] += 1
        imgs = Counter(map(fold, binaries))
        return (
            f"The submission is a repository of {len(files)} text files, {total:,} characters, held in SQLite:\n"
            f"{SCHEMA}\nNodes: {dict(kinds)}. Edges: {dict(rels)}.\n"
            "Files, in reading order (docs, then results, then code), with their size in characters:\n"
            + "\n".join(f"{n} {c}" + (f" in {count[n]} files" if n.endswith("/*/") else "") for n, c in sizes.items())
            + "\nTracked files with no text (images, PDFs and the like), so not in the database's text:\n"
            + "\n".join(n + (f" {k} files" if n.endswith("/*/") else "") for n, k in imgs.items())
        )


def load_repo(repo: Path) -> Store:
    names = tracked(repo)
    files = texts(repo, names)
    return Store(files, sorted(set(names) - {n for n, _ in files}))


def _sections(name: str, text: str) -> list[tuple[str, str]]:
    pattern = SECTION.get(PurePosixPath(name).suffix)
    heads = list(re.finditer(pattern, text)) if pattern else []
    ends = [m.start() for m in heads[1:]] + [len(text)]
    return [(m.group(0).strip("# "), text[m.start() : end]) for m, end in zip(heads, ends)]


def _links(name: str, text: str, names: set[str]) -> set[tuple[str, str]]:
    """Files this one names: by path, by a file name no other file shares, by ADR number, or by import."""
    base = Counter(PurePosixPath(n).name for n in names)
    out = {(n, "links") for n in names - {name} if n in text}
    out |= {
        (n, "links")
        for n in names - {name}
        if base[PurePosixPath(n).name] == 1
        and "." in PurePosixPath(n).name[1:]
        and PurePosixPath(n).name in text
    }
    for num in set(re.findall(r"ADR ?(\d{4})", text)):
        out |= {
            (n, "links") for n in names if n.startswith(f"docs/design/adr/{num}-")
        } - {(name, "links")}
    here = PurePosixPath(name).parent
    for mod in re.findall(r"(?m)^\s*from (?:backofficemac)?\.(\w+)", text):
        for n in (
            str(here / f"{mod}.py"),
            f"src/backofficemac/{mod}.py",
            str(here / mod / "__init__.py"),
        ):
            if n in names and n != name:
                out.add((n, "imports"))
                break
    return out
