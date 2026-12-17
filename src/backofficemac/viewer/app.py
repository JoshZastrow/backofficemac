"""`bom view`: Episodes in a marimo app. Read-only: it reads Episode folders and never writes to them.

    marimo run app.py -- --path RUN [--compare EPISODE] [--runs RUNS_FOLDER] [--cache DIR]   (bom view does this)
    marimo edit bom_view.py                                               (bom view --edit: add your own cells)

Overview (where to look), Traces (one row per Episode), Replay (each action on its screenshot, with the
checks, the export, the task, the transcript, a timeline and a filmstrip; Follow live for a running one),
Compare (two Episodes of one instance on one cursor), Report (a written finding checked against its
citations), Metrics (bom report's numbers for the selection), Config (what produced the Episodes) and Logs.
The data comes from runs, records, compare and cite; the cells only lay it out. In edit mode, `shown` (the
filtered rows), `ep` / `ep_b` (open Episodes, records.load) and those modules are there to use.
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="full", app_title="Back Office Mac · Episodes")

with app.setup:
    import html
    import json
    import re
    import struct
    import tempfile
    from pathlib import Path

    import altair as alt
    import marimo as mo
    import pandas as pd
    from PIL import Image

    from backofficemac.viewer import cite, compare, records, runs

    SEEN: dict = {}  # Follow live: the file signature last read for each open Episode


@app.function
def png_size(path: Path) -> tuple[int, int]:
    """Width and height from a PNG's header."""
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


@app.function
def marker(a: dict | None, w: int, h: int) -> str:
    """An SVG over a w x h screenshot that shows where action a acted: a dot for a click, a line for a
    drag, an arrow for a scroll, a box for a zoom. Empty if it acted at no point."""
    if not a:
        return ""
    x, s = (
        a.get("args") or {},
        w / 1280,
    )  # sizes scale with the screen, about 1 at 1280 px wide
    shapes = []

    def dot(p):
        shapes.append(
            f'<circle cx="{p[0]}" cy="{p[1]}" r="{16 * s}" fill="rgba(48,162,230,.3)"/>'
            f'<circle cx="{p[0]}" cy="{p[1]}" r="{7 * s}" fill="#007bbe" stroke="white" stroke-width="{2 * s}"/>'
        )

    def line(p, q):
        shapes.append(
            f'<line x1="{p[0]}" y1="{p[1]}" x2="{q[0]}" y2="{q[1]}" stroke="#82d9ea" '
            f'stroke-width="{3 * s}" stroke-linecap="round"/>'
        )

    if a["name"] == "zoom" and x.get("region"):
        x0, y0, x1, y1 = x["region"]
        shapes.append(
            f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="none" '
            f'stroke="#82d9ea" stroke-width="{2 * s}"/>'
        )
    elif (
        a["name"] == "left_click_drag"
        and x.get("start_coordinate")
        and x.get("coordinate")
    ):
        line(x["start_coordinate"], x["coordinate"])
        dot(x["start_coordinate"])
    elif a["name"] == "scroll" and x.get("coordinate"):
        d = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}.get(
            x.get("scroll_direction"), (0, 0)
        )
        c = x["coordinate"]
        line(c, (c[0] + d[0] * 40 * s, c[1] + d[1] * 40 * s))
        dot(c)
    elif x.get("coordinate"):
        dot(x["coordinate"])
    if not shapes:
        return ""
    return (
        f'<svg viewBox="0 0 {w} {h}" style="position:absolute;inset:0;width:100%;height:100%;'
        f'pointer-events:none">{"".join(shapes)}</svg>'
    )


@app.function
def frame(root: Path, shot: str | None, a: dict | None = None):
    """The screenshot shot (shots/NNNN.png) from root, with action a drawn over it; or why there is none."""
    if not shot:
        return mo.callout(mo.md("This action returned no screenshot."), kind="neutral")
    f = records.asset(root, shot)
    if not f:
        return mo.callout(
            mo.md(f"`{shot}` was not retained in this copy of the Episode."),
            kind="warn",
        )
    w, h = png_size(f)
    url = re.search(r"src=['\"]([^'\"]+)", mo.image(f.read_bytes()).text)[1]  # served once from this Mac, not inlined
    big = "z" + runs.ident(f)  # unique per file: two panes can show the same frame name
    return mo.Html(
        f'<button popovertarget="{big}" title="Enlarge" style="all:unset;cursor:zoom-in;display:block;'
        f'position:relative;max-width:1600px"><img alt="Mac screenshot {html.escape(shot)}" '
        f'src="{url}" style="display:block;width:100%;border-radius:6px">'
        f"{marker(a, w, h)}</button>"
        f'<div id="{big}" popover style="padding:0;border:0;margin:auto;max-width:96vw;max-height:96vh;overflow:auto">'
        f'<img alt="Enlarged Mac screenshot" src="{url}" style="display:block;'
        f'max-width:96vw"></div>'
    )


@app.function
def kept(ep: dict, n: int) -> bool:
    """Is the frame after action n (0: the first screen) in this copy?"""
    if n == 0:
        return "shots/0001.png" in ep["frames"]
    return ep["actions"][n - 1]["after_kept"]


@app.function
def next_kept(ep: dict, n: int, d: int) -> int | None:
    """The nearest action after (d=1) or before (d=-1) n whose frame this copy holds; None if there is none."""
    m = n + d
    while 0 <= m <= len(ep["actions"]) and not kept(ep, m):
        m += d
    return m if 0 <= m <= len(ep["actions"]) else None


@app.function
def args_text(a: dict) -> str:
    x = a.get("args") or {}
    if a["name"] == "left_click_drag":
        return f"{x.get('start_coordinate')} → {x.get('coordinate')}"
    if a["name"] == "scroll":
        return f"{x.get('scroll_direction')} {x.get('scroll_amount')}" + (
            f" at {x['coordinate']}" if x.get("coordinate") else ""
        )
    if a["name"] == "zoom":
        return f"region {x.get('region')}"
    if x.get("coordinate"):
        return f"{x['coordinate']}" + (f" + {x['text']}" if x.get("text") else "")
    if isinstance(x.get("text"), str):
        return x["text"].replace("\t", "  ·  ").rstrip() + (
            f" ×{x['repeat']}" if x.get("repeat", 1) > 1 else ""
        )
    return ", ".join(f"{k}={v}" for k, v in x.items())


@app.function
def fields(ep: dict, ev: dict) -> tuple[list[dict], list[str]]:
    """A check's record: each column's starting value beside its exported value, and notes on missing rows."""
    start, out = ep["task"]["start"], ep["output"]
    cols = (out or start or {"columns": []})["columns"]

    def pick(t, i):
        return t["rows"][i] if t and isinstance(i, int) else None

    def why(t, i, missing):
        return (
            "not available"
            if not t
            else "several rows match"
            if i == "ambiguous"
            else missing
            if i is None
            else None
        )

    a, b = pick(start, ev["start"]), pick(out, ev["out"])
    notes = [
        n
        for n in (
            why(start, ev["start"], "not in the starting table"),
            why(out, ev["out"], "row missing from the export"),
        )
        if n
    ]
    if not a and not b:
        return [], notes
    cell = lambda r, k: r[k] if r and k < len(r) else ""  # noqa: E731
    return [
        {
            "field": c,
            "start": cell(a, k),
            "export": cell(b, k),
            "changed": bool(a and b and cell(a, k) != cell(b, k)),
        }
        for k, c in enumerate(cols)
    ], notes


@app.function
def field_table(rows: list[dict]):
    """A Start / Export table with changed values marked (text and color, not color alone)."""
    esc = html.escape
    body = "".join(
        f"<tr><td style='color:#888;padding:2px 10px 2px 0'>{esc(r['field'])}</td>"
        f"<td style='padding:2px 10px'>{esc(r['start'])}</td>"
        + (
            f"<td style='padding:2px 10px;font-weight:700;color:#b7791f'>{esc(r['export'])} ✎</td>"
            if r["changed"]
            else f"<td style='padding:2px 10px'>{esc(r['export'])}</td>"
        )
        + "</tr>"
        for r in rows
    )
    return mo.Html(
        "<table style='font-size:13px;border-collapse:collapse'><tr><th></th>"
        "<th style='text-align:left;padding:2px 10px'>Start</th>"
        f"<th style='text-align:left;padding:2px 10px'>Export</th></tr>{body}</table>"
    )


@app.function
def document(src: dict, i: int):
    """Task input file i: a PDF in the page, anything else as plain text."""
    f = records.document(src, i)
    if not f:
        return mo.md("_Not available._")
    return (
        mo.pdf(f, height="60vh")
        if f.suffix == ".pdf"
        else mo.plain_text(f.read_text(errors="replace"))
    )


@app.function
def num(x, places: int = 3) -> str:
    return "—" if x is None else f"{x:.{places}f}"


@app.function
def caption(ep: dict, n: int, before: bool) -> str:
    """The line above a screenshot: which action, how it ended, when, and which frame."""
    acts = ep["actions"]
    if n == 0:
        return f"**Start** · the screen the agent saw first · {len(acts)} actions · `shots/0001.png`"
    a = acts[n - 1]
    res = ("✓ ok" if a["ok"] else
           f"✗ **error:** {html.escape((a['error'] or '').partition(chr(10))[0])}" if a["ok"] is False else "no result yet")
    return (f"**Action {n} of {len(acts)} · `{a['name']}`** {html.escape(args_text(a))}  \n{res} · t = {a['t']} s · "
            f"`{(a['before'] if before else a['after']) or 'no image'}`" + (" · zoom returns a crop" if a["crop"] else ""))


@app.function
def screen(ep: dict, src: dict, n: int, before: bool):
    """The caption and screenshot at position n. Past the last action: the last screen, marked Ended or
    Waiting for action (an open Episode may still go on)."""
    acts, root = ep["actions"], Path(src["frames"])
    if n > len(acts):
        last = len(acts)
        note = mo.callout(mo.md(f"**Ended** after action {last}" if ep["end"] else f"**Waiting for action {n}**"),
                          kind="neutral")
        return mo.vstack([note, mo.md(caption(ep, last, False)),
                          frame(root, acts[-1]["after"] if acts else "shots/0001.png")])
    a = acts[n - 1] if n else None
    shot = "shots/0001.png" if a is None else a["before"] if before else a["after"]
    return mo.vstack([mo.md(caption(ep, n, before)), frame(root, shot, a if before else None)])


@app.function
def thumb(root: Path, shot: str, cache: Path) -> Path | None:
    """A small copy of a frame for the filmstrip, made once into the cache folder (never the Episode's)."""
    f = records.asset(root, shot)
    if not f:
        return None
    t = Path(cache) / "thumbs" / f"{runs.ident(f)}.jpg"
    if not t.is_file():
        t.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(f).convert("RGB")
        im.thumbnail((192, 120))
        im.save(t, "JPEG", quality=70)
    return t


@app.function
def short(value: str) -> str:
    """A setting as people read it: an image build stamp keeps its date only."""
    return re.sub(r"T\d\d:\d\d:\d\d(\+00:00|Z)?", "", str(value)).replace(" @ ", ", ")


@app.function
def safe_md(text: str) -> str:
    """A finding as markdown with raw HTML shown as text and links and images reduced to their words."""
    text = html.escape(text, quote=False)
    return re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)


@app.cell
def _():
    _args = mo.cli_args()
    if _args.get("runs"):
        runs_dir = Path(str(_args["runs"])).expanduser()
    else:
        from backofficemac.env import load_config

        runs_dir = Path(load_config()["episode"]["runs"]).expanduser()
    path = Path(str(_args.get("path") or runs_dir)).expanduser()
    other_path = Path(str(_args["compare"])).expanduser() if _args.get("compare") else None
    cache = Path(str(_args.get("cache") or Path(tempfile.gettempdir()) / "bom-view-inputs"))
    query = mo.query_params()
    reload = mo.ui.button(label="↻ Reload", value=0, on_click=lambda n: n + 1, tooltip="Read new or changed Episodes")
    return cache, other_path, path, query, reload, runs_dir


@app.cell
def _(other_path, path, query):
    # What is open. The tables, the Report links and the command line all set these.
    _found = records.find([path])
    _pairs = str(query.get("compare") or "").split(",")
    _pick = (query.get("episode") or (_pairs[0] if len(_pairs) == 2 else None)
             or (runs.ident(_found[0]) if len(_found) == 1 else None))
    _other = (_pairs[1] if len(_pairs) == 2 else None) or (runs.ident(other_path.resolve()) if other_path else None)
    get_pick, set_pick = mo.state(_pick)
    get_other, set_other = mo.state(_other)
    get_goto, set_goto = mo.state(None)  # {"episode", "n", "side"}: where Report sends Replay
    get_version, set_version = mo.state(0)  # bumped when Follow live sees a file change
    get_tab, set_tab = mo.state("Compare" if _other else "Replay" if _pick else "Overview")
    return get_goto, get_other, get_pick, get_tab, get_version, set_goto, set_other, set_pick, set_tab, set_version


@app.cell
def _(get_tab, set_tab):
    nav = mo.ui.tabs({k: mo.md("") for k in ("Overview", "Traces", "Replay", "Compare", "Report", "Metrics", "Config",
                                              "Logs")}, value=get_tab(), on_change=set_tab)
    return (nav,)


@app.cell
def _(other_path, path, reload, runs_dir):
    reload.value  # rerun on Reload; unchanged folders come from the cache
    all_rows = runs.rows([path] + ([other_path] if other_path else []), runs_dir)
    return (all_rows,)


@app.cell
def _(all_rows):
    def _options(k):
        vals = {str(v) for r in all_rows for v in (r["failed"] if k == "check" else [r[k]]) if v is not None}
        return sorted(vals, key=lambda v: (len(v), v))

    filters = mo.ui.dictionary({k: mo.ui.multiselect(_options(k), label=k.capitalize())
                                for k in ("run", "task", "seed", "policy", "model", "label", "stop", "check")})
    return (filters,)


@app.cell
def _(all_rows, filters):
    shown = runs.select(all_rows, filters.value)
    ov = runs.overview(shown)
    return ov, shown


@app.cell
def _(ov):
    group_table = mo.ui.table(
        [
            {
                "group": g["id"],
                "task": g["task"],
                "seed": g["seed"],
                "policy / model": f"{g['policy']} / {g['model'] or '—'}",
                "scored": f"{g['scored']} of {g['n']}",
                "mean": num(g["mean"]),
                "SD": num(g["std"]),
                "range": "—" if g["min"] is None else f"{num(g['min'], 2)} – {num(g['max'], 2)}",
                "status": g["status"],
                "versions": f"⚠ Mixed ({len(g['versions'])})" if g["mixed"] else (g["versions"] or ["—"])[0],
            }
            for g in ov["groups"]
        ],
        selection="multi",
        label="Groups (same task inputs, policy and model), most varied first. Select to narrow Traces.",
        show_download=False,
        show_data_types=False,
        pagination=False,
    )
    check_table = mo.ui.table(
        ov["failed_checks"] or [{"check": "none failed", "episodes": 0}],
        selection="multi" if ov["failed_checks"] else None,
        label="Failed checks. Select to narrow Traces.",
        show_download=False,
        show_data_types=False,
        page_size=10,
    )
    return check_table, group_table


@app.cell
def _(check_table, get_pick, group_table, set_goto, set_pick, shown):
    _narrow = {
        "group": [r["group"] for r in group_table.value],
        "check": [r["check"] for r in (check_table.value or [])] if check_table.value is not None else [],
    }
    trace_rows = runs.sort(runs.select(shown, _narrow), "stream")
    _first = [i for i, r in enumerate(trace_rows) if r["id"] == get_pick()]

    def _open(rows):
        if rows:
            set_goto(None)
            set_pick(rows[0]["id"])

    traces = mo.ui.table(
        [
            {
                "id": r["id"],
                "episode": r["name"],
                "kind": r["policy"],
                "task": r["task"],
                "seed": r["seed"],
                "group": r["group"],
                "model": r["model"] or "—",
                "actions": r["actions"],
                "agent time (s)": num(r["agent_s"], 0),
                "stop": r["stop"] or "open",
                "label": r["label"],
                "reward": num(r["reward"]),
            }
            for r in trace_rows
        ],
        selection="single",
        initial_selection=_first or None,
        on_change=_open,
        hidden_columns=["id"],
        label="Episodes, newest first. Select one to open it in Replay, Compare and Logs; click a column to sort.",
        show_data_types=False,
        page_size=25,
    )
    return trace_rows, traces


@app.cell
def _(all_rows, cache, get_follow, get_pick, get_version, runs_dir, set_n):
    get_version()  # Follow live bumps it when a file changed
    episode = next((r for r in all_rows if r["id"] == get_pick()), None)
    src = records.sources(Path(episode["path"]), runs_dir, cache) if episode else None
    ep = records.load(Path(episode["path"]), src) if episode else None
    phase = records.phase(ep) if ep else None
    if episode:
        SEEN["a"] = runs.signature(Path(episode["path"]))
    if ep and get_follow():
        set_n(len(ep["actions"]))
    return ep, episode, phase, src


@app.cell
def _(get_goto, get_pick, query):
    # One position per open Episode. The slider, buttons, Actions list, Timeline, Filmstrip, player, Follow
    # live and Report links all set it.
    _pick, _g = get_pick(), get_goto()
    if _g and _g.get("episode") == _pick:
        _at, _side = _g.get("n") or 0, _g.get("side") or "After"
    else:
        try:
            _at = int(query.get("action") or 0) if query.get("episode") in (None, _pick) else 0
        except ValueError:
            _at = 0
        _side = "After"
    get_n, set_n = mo.state(max(_at, 0))
    get_side, set_side = mo.state(_side)
    get_play, set_play = mo.state(False)
    get_follow, set_follow = mo.state(False)
    return get_follow, get_n, get_play, get_side, set_follow, set_n, set_play, set_side


@app.cell
def _(ep, get_n, get_side, set_follow, set_n, set_side):
    # Made again when another control moves the position; not when you move it, so arrow keys keep working.
    _n = len(ep["actions"]) if ep else 0

    def _seek(v):
        set_follow(False)
        set_n(v)

    step = mo.ui.slider(start=0, stop=max(_n, 1), step=1, value=min(get_n(), _n), label="Action", full_width=True,
                        disabled=not _n, on_change=_seek)
    side = mo.ui.radio(["Before", "After"], value=get_side(), inline=True, on_change=set_side)
    return side, step


@app.cell
def _(ep, get_n, get_play, set_follow, set_n, set_play, set_side):
    _M = len(ep["actions"]) if ep else 0

    def _go(n):
        if n is not None:
            set_follow(False)
            set_side("After")
            set_n(max(0, min(_M, n)))

    def _play(on):
        set_play(on)
        if on:
            set_follow(False)
            set_side("After")
            if get_n() >= _M:
                set_n(0)

    play = mo.ui.switch(value=get_play(), label="Play", on_change=_play, disabled=not _M)
    moves = mo.hstack(
        [
            mo.ui.button(label="←", tooltip="Previous action", on_click=lambda _: _go(get_n() - 1)),
            mo.ui.button(label="→", tooltip="Next action", on_click=lambda _: _go(get_n() + 1)),
            mo.ui.button(label="‹ Previous frame", tooltip="The nearest earlier frame this copy holds",
                         on_click=lambda _: _go(next_kept(ep, get_n(), -1)) if ep else None),
            mo.ui.button(label="Next frame ›", tooltip="The nearest later frame this copy holds",
                         on_click=lambda _: _go(next_kept(ep, get_n(), 1)) if ep else None),
            mo.ui.button(label="Last action", on_click=lambda _: _go(_M)),
        ],
        justify="start",
        gap=0.5,
    )
    return moves, play


@app.cell
def _(get_play):
    # Exists only while Play is on; each tick moves to the next frame.
    tick = (mo.ui.refresh(options=["0.5s", "1s", "1.5s", "3s"], default_interval="1.5s", label="Speed")
            if get_play() else None)
    return (tick,)


@app.cell
def _(ep, set_n, set_play, tick):
    if tick is not None and ep:
        _to = {}

        def _advance(n):
            _to["n"] = next_kept(ep, n, 1)
            return _to["n"] if _to["n"] is not None else n

        set_n(_advance)
        if _to["n"] is None or _to["n"] >= len(ep["actions"]):
            set_play(False)
    return


@app.cell
def _(get_follow, phase, phase_b, set_follow):
    # Follow live: while an open Episode is not complete, read its folder again every 2 s and show the newest
    # action. Moving the position yourself turns it off; only this switch turns it on.
    _waiting = any(p not in (None, "complete") for p in (phase, phase_b))
    follow = mo.ui.switch(value=get_follow() and _waiting, label="Follow live", on_change=set_follow,
                          disabled=not _waiting and not get_follow())
    live = mo.ui.refresh(options=["2s"], default_interval="2s", label="") if get_follow() and _waiting else None
    return follow, live


@app.cell
def _(episode, episode_b, live, set_version):
    if live is not None:
        _now = {k: runs.signature(Path(r["path"])) for k, r in (("a", episode), ("b", episode_b)) if r}
        if any(SEEN.get(k) != v for k, v in _now.items()):
            SEEN.update(_now)
            set_version(lambda v: v + 1)
    return


@app.cell
def _(cache, ep, episode, set_follow, set_n, set_side, src):
    rail = None
    if ep:
        _M = len(ep["actions"])

        def _seek(n):
            set_follow(False)
            set_side("After")
            set_n(int(n))

        _list = [{"#": 0, "t (s)": 0.0, "action": "Starting screen", "": "▣" if kept(ep, 0) else ""}] + [
            {
                "#": a["n"],
                "t (s)": a["t"],
                "action": f"{a['name']} {args_text(a)}"[:60]
                + ("" if a["ok"] is not False else " · ✗ " + (a["error"] or "error").partition(chr(10))[0][:80]),
                "": ("▣" if a["after_kept"] else "") + (" ✓" if a["ok"] else ""),
            }
            for a in ep["actions"]
        ]
        _actions = mo.ui.table(_list, selection="single", on_change=lambda rows: rows and _seek(rows[0]["#"]),
                               page_size=25, show_data_types=False, wrapped_columns=["action"],
                               label="Select an action to show it. ▣: this copy holds its frame. ✓: it ran without error.")
        _checks = []
        for _c in sorted(ep["reward"].get("checks", []), key=lambda c: c["ok"]):
            _ev = ep["evidence"].get(_c["name"], {"start": None, "out": None, "docs": [], "key": ""})
            _rows, _notes = fields(ep, _ev)
            _docs = {ep["task"]["files"][i].split("/")[-1]: document(src, i) for i in _ev["docs"]}
            _checks.append(mo.vstack([
                mo.md(("✓ **Pass**" if _c["ok"] else "✗ **Fail**") + f" · **{html.escape(_c['name'])}**"
                      + (f"  \nGrader: {html.escape(_c['detail'])}" if _c.get("detail") else "")
                      + ("  \n_" + "; ".join(_notes) + "_" if _notes else "")),
                field_table(_rows) if _rows else mo.md(""),
                mo.accordion(_docs) if _docs else mo.md(""),
            ]))
        _r = ep["reward"]
        _score = ("**Masked:** " + str(_r["masked"]) if "masked" in _r
                  else "**Grade pending**: the grade file is still being written" if _r.get("pending")
                  else f"**{_r.get('label', 'not graded')}** · reward {num(_r.get('reward'))}" if _r
                  else "Not graded yet")
        _passed = sum(c["ok"] for c in _r.get("checks", []))
        _out = ep["output"]
        _absent = [ep["evidence"][c["name"]]["key"] for c in _r.get("checks", [])
                   if not c["ok"] and ep["evidence"].get(c["name"], {}).get("out", 0) is None]
        _task, _h = ep["task"], ep["header"]
        _note = {
            "here": "Task inputs from this folder.",
            "local": "Task inputs from the full record of this Episode in the runs folder.",
            "regenerated": "Task inputs made again from task and seed; their digest matches the Episode's.",
        }.get(ep["sources"]["inputs_from"], f"Task inputs: {ep['sources']['inputs_from']}.")

        _tr = records.transcript(Path(episode["path"]), ep)
        if _tr is None:
            _transcript = mo.callout(mo.md("**Transcript unavailable:** this Episode has no transcript.jsonl."),
                                     kind="neutral")
        else:
            _transcript = mo.ui.table(
                [{"#": t["i"], "kind": t["kind"], "action": t["n"] if t["n"] is not None else "",
                  "what": (t.get("text") or (f"{t.get('name')} {json.dumps(t.get('args') or {})} → {t.get('result') or ''}"
                           if t["kind"] == "call" else t.get("model") or
                           f"turns {t.get('turns')}, ${t.get('cost_usd')}" if t["kind"] in ("init", "end") else ""))[:400]}
                 for t in _tr],
                selection="single", on_change=lambda rows: rows and rows[0]["action"] != "" and _seek(rows[0]["action"]),
                page_size=25, show_data_types=False, wrapped_columns=["what"],
                label="The agent's own record. A call with an action number opens that action; the others are not "
                      "matched to one.")

        _pts, _backwards = records.timeline(ep)
        if _pts:
            _sel = alt.selection_point(fields=["n"], on="click", nearest=True)
            _chart = mo.ui.altair_chart(
                alt.Chart(pd.DataFrame(_pts)).mark_point(filled=True, size=70).encode(
                    x=alt.X("t:Q", title="seconds from start"),
                    y=alt.Y("kind:N", title=None, sort=["call", "result", "error", "collect", "end"]),
                    color=alt.Color("kind:N", legend=None),
                    shape=alt.Shape("kind:N", legend=None),
                    tooltip=["what:N", "t:Q"],
                ).add_params(_sel).properties(width="container", height=170),
                on_change=lambda df: len(df) and _seek(int(df["n"].iloc[0])),
            )
            _timeline = mo.vstack([
                mo.md("Select a point to show its action." + (
                    "  \n⚠ **The clock ran backwards** in this log: times are as recorded." if _backwards else "")),
                _chart])
        else:
            _timeline = mo.md("No actions yet.")

        _strip, _prev = [], 0
        for _k in [0] + [a["n"] for a in ep["actions"] if a["after_kept"]]:
            _shot = "shots/0001.png" if _k == 0 else ep["actions"][_k - 1]["after"]
            _t = thumb(Path(src["frames"]), _shot, cache) if (_k or kept(ep, 0)) else None
            if _k - _prev > 1:
                _strip.append(mo.md(f"_… {_k - _prev - 1} not retained …_"))
            if _t:
                _crop = _k and ep["actions"][_k - 1]["crop"]
                _strip.append(mo.vstack([mo.image(str(_t), width=150),
                                         mo.ui.button(label=f"{_k}" + (" · crop" if _crop else ""),
                                                      on_click=lambda _, k=_k: _seek(k))], gap=0.2))
            _prev = _k
        _M_gap = _M - _prev
        if _M_gap > 0:
            _strip.append(mo.md(f"_… {_M_gap} not retained …_"))
        _filmstrip = mo.hstack(_strip, justify="start", wrap=True, gap=0.5)

        rail = mo.ui.tabs(
            {
                f"Actions ({_M})": _actions,
                f"Checks ({_passed} of {len(_r.get('checks', []))})": mo.vstack([
                    mo.md(_score), *_checks,
                    mo.md("_Start is the table copied into the Mac; Export is out.csv. "
                          "Expected values (the answer key) are never shown._")]),
                "Output": mo.vstack([
                    mo.callout(mo.md("**Rows missing from the export:** " + ", ".join(_absent)), kind="danger")
                    if _absent else mo.md(""),
                    mo.ui.table([dict(zip(_out["columns"], r)) for r in _out["rows"]], selection=None,
                                show_data_types=False,
                                label=f"out.csv: the table the Mac exported · {len(_out['rows'])} rows"),
                ]) if _out else mo.md("No out.csv: the Episode exported no table."),
                "Task": mo.vstack([
                    mo.md(f"**{_h.get('task', '?')} · seed {_h.get('seed', '?')}**  \n{_note}"),
                    mo.md(_task["instruction"] or "_No instruction available._"),
                    mo.md(f"Task digest `{_h.get('digest') or '—'}` · package `{_h.get('version') or '—'}` · "
                          f"image `{_h.get('build') or _h.get('golden') or '—'}`  \n"
                          f"{_M} actions · limit {_h.get('max_steps', '?')} steps · {len(ep['frames'])} frames"),
                    mo.accordion({f: document(src, i) for i, f in enumerate(_task["files"])})
                    if _task["files"] else mo.md(""),
                ]),
                "Transcript": _transcript,
                "Timeline": _timeline,
                "Filmstrip": _filmstrip,
            }
        )
    return (rail,)


@app.cell
def _(ep, follow, live, moves, phase, play, rail, side, src, step, tick):
    if not ep:
        replay_view = mo.callout(mo.md("Select an Episode in **Traces** to replay it."), kind="info")
    else:
        _acts = ep["actions"]
        _shot = screen(ep, src, min(step.value, len(_acts)), side.value == "Before")
        _frames = ("Full record from the runs folder" if ep["sources"]["frames_from"] == "local"
                   else f"{len(ep['frames'])} of {len(_acts) + 1} frames in this copy")
        _r = ep["reward"]
        _label = (f"masked: {_r['masked']}" if "masked" in _r else f"{_r['label']} · {num(_r.get('reward'))}"
                  if _r.get("label") else "grade pending" if phase == "grade pending" else "not graded")
        _state = {"open": "🟢 **open**: still running", "grade pending": "⏳ **grade pending**: ended, no grade yet",
                  "source error": f"⚠ **source error**: line {ep['bad_line']} of events.jsonl is bad, or the grade "
                                  "belongs to other task inputs; showing what came before"}.get(phase)
        replay_view = mo.vstack([
            mo.md(f"### {html.escape(ep['name'])}  \n{ep['header'].get('task')} · seed {ep['header'].get('seed')} · "
                  f"{ep['model'] or ep['header'].get('policy', 'agent')} · `{ep['header'].get('version') or '—'}` · "
                  f"{_frames} · **{_label}** · stopped: {(ep['end'] or {}).get('reason', 'still running')}"
                  + (" · _partial last line skipped_" if ep.get("partial_line") else "")),
            mo.callout(mo.md(_state), kind="warn" if phase == "source error" else "neutral") if _state else mo.md(""),
            mo.hstack([step, side], widths=[6, 1], align="center"),
            mo.hstack([play, tick if tick is not None else mo.md(""), moves, follow,
                       live if live is not None else mo.md("")], justify="start", align="center"),
            mo.Html(  # a grid, not hstack: the list must not squeeze the screen
                '<div style="display:grid;grid-template-columns:minmax(0,7fr) minmax(0,3fr);gap:1rem;align-items:start">'
                f"<div>{_shot.text}</div><div>{rail}</div></div>"),
        ])
    return (replay_view,)


@app.cell
def _(all_rows, ep, get_other, get_pick, set_other):
    # Compare with: only Episodes of the same task inputs (digest).
    _digest = ep["header"].get("digest") if ep else None
    _same = {f"{r['name']} · {r['run']}": r["id"] for r in all_rows
             if _digest and r["digest"] == _digest and r["id"] != get_pick()}
    _now = next((k for k, v in _same.items() if v == get_other()), None)
    other = mo.ui.dropdown(_same, value=_now, label="Compare with", on_change=set_other)
    return (other,)


@app.cell
def _(all_rows, cache, ep, get_follow, get_other, get_version, runs_dir, set_cn):
    get_version()
    episode_b = next((r for r in all_rows if r["id"] == get_other()), None)
    src_b = records.sources(Path(episode_b["path"]), runs_dir, cache) if episode_b else None
    ep_b = records.load(Path(episode_b["path"]), src_b) if episode_b else None
    phase_b = records.phase(ep_b) if ep_b else None
    why = compare.pair(ep, ep_b) if ep and ep_b else None
    if episode_b:
        SEEN["b"] = runs.signature(Path(episode_b["path"]))
    if ep and ep_b and get_follow():
        set_cn(max(len(ep["actions"]), len(ep_b["actions"])))
    return ep_b, episode_b, phase_b, src_b, why


@app.cell
def _(get_other, get_pick):
    # One position for both panes.
    get_pick(), get_other()
    get_cn, set_cn = mo.state(0)
    get_cside, set_cside = mo.state("After")
    get_cplay, set_cplay = mo.state(False)
    get_ccheck, set_ccheck = mo.state(None)
    return get_ccheck, get_cn, get_cplay, get_cside, set_ccheck, set_cn, set_cplay, set_cside


@app.cell
def _(ep, ep_b, get_cn, get_cside, set_cn, set_cside, set_follow):
    _M = max(len(ep["actions"]), len(ep_b["actions"])) if ep and ep_b else 0

    def _seek(v):
        set_follow(False)
        set_cn(v)

    cstep = mo.ui.slider(start=0, stop=max(_M, 1), step=1, value=min(get_cn(), _M), label="Action (both)",
                         full_width=True, disabled=not _M, on_change=_seek)
    cside = mo.ui.radio(["Before", "After"], value=get_cside(), inline=True, on_change=set_cside)
    return cside, cstep


@app.cell
def _(ep, ep_b, get_cn, get_cplay, set_ccheck, set_cn, set_cplay, set_cside, set_follow):
    _M = max(len(ep["actions"]), len(ep_b["actions"])) if ep and ep_b else 0
    _fa = compare.first_action(ep, ep_b) if ep and ep_b else None
    _fc = compare.first_check(ep["reward"], ep_b["reward"]) if ep and ep_b else None

    def _go(n):
        set_follow(False)
        set_cside("After")
        set_cn(max(0, min(_M, n)))

    def _play(on):
        set_cplay(on)
        if on:
            set_follow(False)
            set_cside("After")
            if get_cn() >= _M:
                set_cn(0)

    cplay = mo.ui.switch(value=get_cplay(), label="Play", on_change=_play, disabled=not _M)
    cmoves = mo.hstack([
        mo.ui.button(label="←", on_click=lambda _: _go(get_cn() - 1)),
        mo.ui.button(label="→", on_click=lambda _: _go(get_cn() + 1)),
        mo.ui.button(label="Last action", on_click=lambda _: _go(_M)),
        mo.ui.button(label=f"First different action{f' ({_fa})' if _fa else ''}", disabled=_fa is None,
                     tooltip="The first position where the two did different things (tool or arguments)",
                     on_click=lambda _: _go(_fa) if _fa else None),
        mo.ui.button(label="First different check", disabled=_fc is None,
                     tooltip="The first check whose presence, result or detail differs",
                     on_click=lambda _: set_ccheck(_fc)),
    ], justify="start", gap=0.5)
    return cmoves, cplay


@app.cell
def _(get_cplay):
    ctick = (mo.ui.refresh(options=["0.5s", "1s", "1.5s", "3s"], default_interval="1.5s", label="Speed")
             if get_cplay() else None)
    return (ctick,)


@app.cell
def _(ctick, ep, ep_b, set_cn, set_cplay):
    if ctick is not None and ep and ep_b:
        _M = max(len(ep["actions"]), len(ep_b["actions"]))
        set_cn(lambda n: min(n + 1, _M))
        set_cplay(lambda on: on and not _M <= 1)  # stops below, at the end
    return


@app.cell
def _(cmoves, cplay, cside, cstep, ctick, ep, ep_b, follow, get_ccheck, live, other, src, src_b, why):
    if not ep:
        compare_view = mo.callout(mo.md("Select an Episode in **Traces**, then choose one to compare with here."),
                                  kind="info")
    elif not ep_b:
        compare_view = mo.vstack([other, mo.callout(mo.md(
            "Choose an Episode of the same task inputs to compare with." if other.options
            else "No other Episode here has the same task inputs (digest), so none can be compared."), kind="info")])
    elif why:
        compare_view = mo.vstack([other, mo.callout(mo.md(f"**Cannot compare:** {why}."), kind="danger")])
    else:
        _n, _before = cstep.value, cside.value == "Before"
        _mixed = compare.mixed(ep, ep_b)
        _rows = compare.checks(ep["reward"], ep_b["reward"])

        def _res(x):
            return ("—" if x is None else "ambiguous (repeated name)" if x == "ambiguous"
                    else ("✓ " if x["ok"] else "✗ ") + str(x.get("detail") or ""))

        def _head(e):
            r = e["reward"]
            return (f"**{html.escape(e['name'])}** · `{e['header'].get('version') or '—'}` · build "
                    f"`{e['header'].get('build') or '—'}` · " + (f"masked: {r['masked']}" if "masked" in r else
                    f"{r.get('label', 'not graded')} {num(r.get('reward'))}") + f" · {len(e['actions'])} actions")

        compare_view = mo.vstack([
            other,
            mo.callout(mo.md(f"⚠ **Mixed {' and '.join(_mixed)}:** the two ran on different code or images."),
                       kind="warn") if _mixed else mo.md(f"Same task inputs · digest `{ep['header']['digest'][:12]}`"),
            mo.hstack([cstep, cside], widths=[6, 1], align="center"),
            mo.hstack([cplay, ctick if ctick is not None else mo.md(""), cmoves, follow,
                       live if live is not None else mo.md("")], justify="start", align="center"),
            mo.Html('<div style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem;'
                    f'align-items:start"><div>{mo.md(_head(ep)).text}{screen(ep, src, _n, _before).text}</div>'
                    f"<div>{mo.md(_head(ep_b)).text}{screen(ep_b, src_b, _n, _before).text}</div></div>"),
            mo.ui.table([{"check": ("▶ " if c["name"] == get_ccheck() else "") + c["name"],
                          "A": _res(c["a"]), "B": _res(c["b"]), "differs": "✎" if c["differ"] else ""}
                         for c in _rows] or [{"check": "no checks to compare yet", "A": "", "B": "", "differs": ""}],
                        selection=None, show_data_types=False, pagination=False, wrapped_columns=["A", "B"],
                        label="Checks, A then B. ✎ marks a difference; ▶ marks the first one when you ask for it."),
        ])
    return (compare_view,)


@app.cell
def _(all_rows):
    _dirs = sorted({Path(r["dir"]) for r in all_rows})
    _found = cite.find(_dirs)
    report_pick = mo.ui.dropdown({f"{m.parent.parent.name} / {m.name}": str(m) for m in _found},
                                 value=f"{_found[0].parent.parent.name} / {_found[0].name}" if _found else None,
                                 label="Report")
    return (report_pick,)


@app.cell
def _(report_pick):
    verdict = cite.verify(Path(report_pick.value)) if report_pick.value else None
    cite_table = mo.ui.table(
        [{"marker": f"[{c['id']}]", "kind": c["kind"],
          "status": {"Verified": "✓ Verified", "Changed": "✗ Changed"}.get(c["status"], "⚠ " + c["status"]),
          "reason": c["reason"]} for c in verdict["citations"]] if verdict else [],
        selection="single", show_data_types=False, pagination=False, wrapped_columns=["reason"],
        label="Select a citation to see its evidence.") if verdict else None
    return cite_table, verdict


@app.cell
def _(all_rows, cite_table, report_pick, runs_dir, cache, set_goto, set_pick, set_tab, verdict):
    if verdict is None:
        report_view = mo.callout(mo.md(
            "No reports here. A report is `<run>/reports/<name>.md` with `[1]`-style markers and "
            "`<name>.citations.json` (schema `bom.citations/1`) beside it."), kind="info")
    else:
        _st = {c["id"]: c["status"] for c in verdict["citations"]}
        _sym = {"Verified": "✓", "Changed": "✗"}
        _text = re.sub(r"\[(\d+)\]", lambda m: f"[{m.group(1)} {_sym.get(_st.get(m.group(1)), '⚠')}]",
                       safe_md(verdict["markdown"]))
        _totals = " · ".join(f"{k} {v}" for k, v in verdict["totals"].items())
        _ev = mo.md("")
        _sel = cite_table.value[0] if cite_table.value else None
        _row = next((r for r in all_rows if r["name"] == verdict["episode"] and r["run"] == verdict["run"]), None)
        if _sel and _row:
            _c = next(c for c in verdict["citations"] if f"[{c['id']}]" == _sel["marker"])
            _t = _c["target"] or {}
            _e = records.load(Path(_row["path"]), records.sources(Path(_row["path"]), runs_dir, cache))
            _src = records.sources(Path(_row["path"]), runs_dir, cache)
            if _t.get("view") == "Replay" and _t.get("n"):
                _body = screen(_e, _src, _t["n"], _t.get("side") == "Before")
            elif _t.get("view") == "Output" and _e["output"]:
                _body = mo.ui.table([dict(zip(_e["output"]["columns"], r)) for r in _e["output"]["rows"]],
                                    selection=None, show_data_types=False, label="out.csv")
            elif _t.get("view") == "Checks":
                _body = mo.md("".join(f"{'✓' if x['ok'] else '✗'} **{html.escape(x['name'])}** · "
                                      f"{html.escape(str(x.get('detail') or ''))}  \n"
                                      for x in _e["reward"].get("checks", []) if x["name"] == _t.get("check")))
            else:
                _body = mo.md("_No evidence to show for this citation._")

            def _open(_):
                set_goto({"episode": _row["id"], "n": _t.get("n") or 0, "side": _t.get("side") or "After"})
                set_pick(_row["id"])
                set_tab("Replay")

            _ev = mo.vstack([mo.md(f"**[{_c['id']}] {_c['status']}:** {html.escape(_c['reason'])}"), _body,
                             mo.ui.button(label="Open in Replay", on_click=_open)])
        report_view = mo.vstack([
            report_pick,
            mo.callout(mo.md("**The index has problems:** " + "; ".join(verdict["errors"])), kind="danger")
            if verdict["errors"] else mo.md(""),
            mo.md(f"**{verdict['run']} / {verdict['episode']}** · {_totals}  \n"
                  "Verified: the source agrees. Changed: a readable source contradicts the citation. Unavailable: a "
                  "source is missing, unreadable or ambiguous. A matching image hash proves the file; read the "
                  "image to confirm what it shows."),
            mo.md(_text),
            cite_table,
            _ev,
        ])
    return (report_view,)


@app.cell
def _(check_table, group_table, ov):
    _h = ov["headline"]
    _tiles = mo.hstack(
        [
            mo.stat(f"{_h['scored']} of {_h['total']}", label="Scored", bordered=True),
            mo.stat(num(_h["mean"]), label="Mean reward", bordered=True),
            mo.stat(num(_h["std"]), label="SD (population)", bordered=True),
            *[
                mo.stat(str(_h[k]), label=k.capitalize(), bordered=True)
                for k in ("success", "partial", "fail", "masked", "open")
                if _h[k] or k in ("success", "fail")
            ],
        ],
        justify="start",
        wrap=True,
    )
    _arch = [
        mo.callout(
            mo.md(
                f"**Archived run.json · {a['run']}:** {a['episodes']} archived, {a['present']} present"
                + (
                    " (a subset: the numbers above cover only those present)"
                    if a["subset"]
                    else ""
                )
                + "".join(
                    f"  \n{k}: n {v.get('n')}, mean {v.get('mean')}, SD {v.get('std')}"
                    for k, v in a["rewards"].items()
                )
            ),
            kind="warn" if a["subset"] else "neutral",
        )
        for a in ov["archived"]
    ]
    overview_view = mo.vstack([_tiles, group_table, check_table, *_arch], gap=1.2)
    return (overview_view,)


@app.cell
def _(shown):
    _m = runs.metrics(shown)
    _r, _t, _c = _m["rewards"], _m["throughput"], _m["cost"]
    _kmax = max((g["n"] for g in _m["pass_at_k"]), default=0)

    def _tbl(rows, label):
        return mo.ui.table(rows, selection=None, show_data_types=False, pagination=False, show_download=False,
                           label=label)

    metrics_view = mo.vstack([
        mo.md(f"**{_m['scope']['selected']} Episodes selected** (the filters above apply)"
              + (f" · {_m['scope']['excluded']} still open or unreadable, left out of times, throughput and cost"
                 if _m["scope"]["excluded"] else "")),
        mo.hstack([
            mo.stat(f"{_r['scored']} of {_m['scope']['selected']}", label="Scored", bordered=True),
            mo.stat(num(_r["mean"]), label="Mean reward", caption=f"n = {_r['scored']}", bordered=True),
            mo.stat(num(_r["std"]), label="SD (population)", bordered=True),
            mo.stat("—" if _t["per_hour"] is None else f"{_t['per_hour']}", label="Episodes per hour",
                    caption="No overlapping Episodes" if _t["per_hour"] is None else
                    f"{_t['episodes']} overlapping in {_t['busy_s']} s; {_t['isolated']} on their own", bordered=True),
            mo.stat(f"${_c['usd']:.4f}", label="Agent cost", caption=f"known for {_c['known']} of {_c['selected']}",
                    bordered=True),
        ], justify="start", wrap=True),
        _tbl([{"reward": k, "episodes": v, "share": "—" if not _r["scored"] else f"{v / _r['scored']:.0%}"}
              for k, v in _r["bins"].items()], f"Rewards of the {_r['scored']} scored Episodes (masked and open ones "
             "are not scores; a tampered or lost-sandbox 0 is)"),
        _tbl([{"group": g["group"], "n": g["n"], "c (reward 1)": g["c"],
               **{f"pass@{k}": num(g["pass@k"][k], 3) if k in g["pass@k"] else "— (k > n)" for k in range(1, _kmax + 1)}}
              for g in _m["pass_at_k"]]
             or [{"group": "—", "n": 0, "c (reward 1)": 0}],
             "pass@k for agents: n scored attempts, c of them with reward 1, 1 − C(n−c,k)/C(n,k) for k ≤ n"),
        _tbl([{"phase": p["phase"].removesuffix("_s"), "n": p["n"], "p50 (s)": p["p50_s"], "p95 (s)": p["p95_s"]}
              for p in _m["phases"]] or [{"phase": "—", "n": 0}], "Phase times (nearest rank)"),
    ], gap=1)
    return (metrics_view,)


@app.cell
def _(shown):
    # One row per group (same task inputs, policy and model: the Episodes you compare). A setting that differs
    # inside a group can change a score for reasons other than the agent.
    cfg = runs.config(shown)
    _names = {"version": "versions", "build": "builds", "limits": "limits"}

    def _cell(k, c):
        vals, miss = c["values"], c["missing"]
        if not vals:
            return "not recorded"
        text = f"⚠ {len(vals)} {_names[k]}" if len(vals) > 1 else short(next(iter(vals)))
        return text + (f" · {miss} not recorded" if miss else "")

    def _style(_row, col, value):
        if col in runs.SETTINGS and str(value).startswith("⚠"):
            return {"backgroundColor": "#FDF1D6", "fontWeight": "600"}
        if col in runs.SETTINGS and value == "not recorded":
            return {"color": "#6B7280", "fontStyle": "italic"}
        return {}

    config_table = None if not cfg["groups"] else mo.ui.table(
        [{"gid": g["id"], "group": f"{g['task']} · seed {g['seed']}", "policy / model": f"{g['policy']} / {g['model'] or '—'}",
          "Episodes": g["n"], **{k: _cell(k, g["cells"][k]) for k in runs.SETTINGS}} for g in cfg["groups"]],
        selection="single", hidden_columns=["gid"], style_cell=_style, show_data_types=False, show_download=False,
        page_size=20, wrapped_columns=list(runs.SETTINGS),
        label="Each group: the Episodes you compare with each other. ⚠ marks a setting that differs inside the group. "
              "Select a group to see which Episode ran on what.")
    return cfg, config_table


@app.cell
def _(cfg, config_table, shown):
    _G, _mx = len(cfg["groups"]), cfg["mixed"]
    _flagged = sum(bool(g["mixed"]) for g in cfg["groups"])
    _which = ", ".join(f"{k}s in {n}" if k != "limits" else f"limits in {n}" for k, n in _mx.items() if n)
    _missing = ", ".join(f"{k} for {n}" for k, n in cfg["missing"].items() if n)
    _verdict = (mo.md("No group here has two or more Episodes to compare.") if not _G else mo.callout(mo.md(f"⚠ **{_flagged} of {_G} groups mixed settings inside the group** ({_which}). Their "
                                 "attempts ran on different code, images or limits, so a score difference there may not "
                                 "come from the agent."), kind="warn") if _flagged
                else mo.callout(mo.md(f"✓ **Comparable.** In each of the {_G} groups, every Episode ran on one version, "
                                      "build and limit."), kind="success"))
    _span = " · ".join(f"{n} {dict(version='version', build='build', limits='limit setting')[k]}{'' if n == 1 else 's'}"
                       for k, n in cfg["distinct"].items())
    _sel = config_table.value[0]["gid"] if config_table is not None and config_table.value else None
    if _sel:
        _eps = [r for r in shown if r["group"] == _sel]
        _detail = mo.ui.table(
            [{"episode": r["name"], **{k: short(runs.setting(r, k) or "not recorded") for k in runs.SETTINGS},
              "label": r["label"], "reward": num(r["reward"])} for r in _eps],
            selection=None, show_data_types=False, show_download=False, pagination=False,
            label=f"The {len(_eps)} Episodes of this group")
    else:
        _detail = mo.md("")
    config_view = mo.vstack([
        _verdict,
        mo.md(f"Across all {len(shown)} Episodes: {_span}."
              + (f" Not recorded: {_missing} Episodes (older runs did not record it)." if _missing else "")
              + (f" {cfg['single']} groups with one Episode are not listed: there is nothing to compare inside them."
                 if cfg["single"] else "")),
        config_table if config_table is not None else mo.md(""),
        _detail,
    ], gap=1)
    return (config_view,)


@app.cell
def _(episode, get_version):
    get_version()
    if not episode:
        logs_view = mo.callout(mo.md("Select an Episode in **Traces** to see its events."), kind="info")
    else:
        _l = runs.logs(Path(episode["path"]))
        logs_view = mo.vstack([
            mo.md(f"**{len(_l['events'])} events** · stopped: {_l['stop'] or 'still running'}"
                  + (" · a half-written last line was left out" if _l["partial_line"] else "")
                  + "  \nThe **action** column is the number to choose on Replay's slider."),
            mo.ui.table([{"seq": e["seq"], "t (s)": e["t"], "kind": e["kind"], "action": e["action"],
                          "result": "✗ error" if e["ok"] is False else "✓" if e["ok"] else "", "summary": e["summary"]}
                         for e in _l["events"]], selection=None, show_data_types=False, page_size=50,
                        wrapped_columns=["summary"]),
        ])
    return (logs_view,)


@app.cell
def _(all_rows, compare_view, config_view, filters, logs_view, metrics_view, nav, overview_view, path, reload,
      replay_view, report_view, shown, traces):
    _views = {"Overview": overview_view, "Traces": traces, "Replay": replay_view, "Compare": compare_view,
              "Report": report_view, "Metrics": metrics_view, "Config": config_view, "Logs": logs_view}
    mo.vstack([
        mo.hstack([mo.md(f"## Back Office Mac · Episodes  \n{len(shown)} of {len(all_rows)} Episodes from `{path.name}`"),
                   reload], align="center"),
        filters.hstack(justify="start", wrap=True),
        nav,
        _views[nav.value],
    ])
    return


if __name__ == "__main__":
    app.run()
