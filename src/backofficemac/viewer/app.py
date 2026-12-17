"""`bom view`: Episodes in a marimo app. Read-only: it reads Episode folders and never writes to them.

    marimo run app.py -- --path RUN [--runs RUNS_FOLDER] [--cache DIR]    (bom view does this)
    marimo edit bom_view.py                                               (bom view --edit: add your own cells)

Overview (where to look), Traces (one row per Episode), Replay (each action on its screenshot, with the
checks, the exported table and the task inputs), Config (what produced the Episodes) and Logs (every event).
The data comes from runs.py and records.py; the cells only lay it out. In edit mode, `shown` (the filtered
rows), `ep` (the open Episode, records.load) and `runs` / `records` are there to use.
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="full", app_title="Back Office Mac · Episodes")

with app.setup:
    import base64
    import html
    import struct
    import tempfile
    from pathlib import Path

    import marimo as mo

    from backofficemac.viewer import records, runs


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
    data = base64.b64encode(f.read_bytes()).decode()
    return mo.Html(
        f'<div style="position:relative;max-width:1100px"><img alt="Mac screenshot {html.escape(shot)}" '
        f'src="data:image/png;base64,{data}" style="display:block;width:100%;border-radius:6px">'
        f"{marker(a, w, h)}</div>"
    )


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
def compare(rows: list[dict]):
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


@app.cell
def _():
    _args = mo.cli_args()
    if _args.get("runs"):
        runs_dir = Path(str(_args["runs"])).expanduser()
    else:
        from backofficemac.env import load_config

        runs_dir = Path(load_config()["episode"]["runs"]).expanduser()
    path = Path(str(_args.get("path") or runs_dir)).expanduser()
    cache = Path(
        str(_args.get("cache") or Path(tempfile.gettempdir()) / "bom-view-inputs")
    )
    query = mo.query_params()
    reload = mo.ui.button(
        label="↻ Reload",
        value=0,
        on_click=lambda n: n + 1,
        tooltip="Read new or changed Episodes",
    )
    _one = query.get("episode") or len(records.find([path])) == 1
    nav = mo.ui.tabs({k: mo.md("") for k in ("Overview", "Traces", "Replay", "Config", "Logs")},
                     value="Replay" if _one else "Overview")
    return cache, nav, path, query, reload, runs_dir


@app.cell
def _(path, reload, runs_dir):
    reload.value  # rerun on Reload; unchanged folders come from the cache
    all_rows = runs.rows([path], runs_dir)
    return (all_rows,)


@app.cell
def _(all_rows):
    def _options(k):
        vals = {
            str(v)
            for r in all_rows
            for v in (r["failed"] if k == "check" else [r[k]])
            if v is not None
        }
        return sorted(vals, key=lambda v: (len(v), v))

    filters = mo.ui.dictionary(
        {
            k: mo.ui.multiselect(_options(k), label=k.capitalize())
            for k in (
                "run",
                "task",
                "seed",
                "policy",
                "model",
                "label",
                "stop",
                "check",
            )
        }
    )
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
                "range": "—"
                if g["min"] is None
                else f"{num(g['min'], 2)} – {num(g['max'], 2)}",
                "status": g["status"],
                "versions": f"⚠ Mixed ({len(g['versions'])})"
                if g["mixed"]
                else (g["versions"] or ["—"])[0],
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
def _(all_rows, check_table, group_table, query, shown):
    _narrow = {
        "group": [r["group"] for r in group_table.value],
        "check": [r["check"] for r in (check_table.value or [])]
        if check_table.value is not None
        else [],
    }
    trace_rows = runs.sort(runs.select(shown, _narrow), "stream")
    _want = query.get("episode") or (all_rows[0]["id"] if len(all_rows) == 1 else None)
    _first = [i for i, r in enumerate(trace_rows) if r["id"] == _want]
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
        hidden_columns=["id"],
        label="Episodes, newest first. Select one to open it in Replay and Logs; click a column to sort.",
        show_data_types=False,
        page_size=25,
    )
    return trace_rows, traces


@app.cell
def _(all_rows, cache, runs_dir, traces):
    _pick = traces.value[0]["id"] if traces.value else None
    episode = next((r for r in all_rows if r["id"] == _pick), None)
    src = records.sources(Path(episode["path"]), runs_dir, cache) if episode else None
    ep = records.load(Path(episode["path"]), src) if episode else None
    return ep, episode, src


@app.cell
def _(ep, query):
    _n = len(ep["actions"]) if ep else 0
    try:
        _at = min(max(int(query.get("action") or 0), 0), _n)
    except ValueError:
        _at = 0
    step = mo.ui.slider(
        start=0,
        stop=max(_n, 1),
        step=1,
        value=_at,
        label="Action",
        full_width=True,
        disabled=not _n,
    )
    side = mo.ui.radio(["Before", "After"], value="Before", inline=True)
    return side, step


@app.cell
def _(ep, src):
    rail = None
    if ep:
        _checks = []
        for _c in ep["reward"].get("checks", []):
            _ev = ep["evidence"].get(
                _c["name"], {"start": None, "out": None, "docs": [], "key": ""}
            )
            _rows, _notes = fields(ep, _ev)
            _docs = {
                ep["task"]["files"][i].split("/")[-1]: document(src, i)
                for i in _ev["docs"]
            }
            _checks.append(
                mo.vstack(
                    [
                        mo.md(
                            ("✓ **Pass**" if _c["ok"] else "✗ **Fail**")
                            + f" · **{html.escape(_c['name'])}**"
                            + (
                                f"  \nGrader: {html.escape(_c['detail'])}"
                                if _c.get("detail")
                                else ""
                            )
                            + ("  \n_" + "; ".join(_notes) + "_" if _notes else "")
                        ),
                        compare(_rows) if _rows else mo.md(""),
                        mo.accordion(_docs) if _docs else mo.md(""),
                    ]
                )
            )
        _r = ep["reward"]
        _score = (
            ("**Masked:** " + str(_r["masked"]))
            if "masked" in _r
            else (
                f"**{_r.get('label', 'not graded')}** · reward {num(_r.get('reward'))}"
                if _r
                else "Not graded yet"
            )
        )
        _passed = sum(c["ok"] for c in _r.get("checks", []))
        _out = ep["output"]
        _task = ep["task"]
        _note = {
            "here": "Task inputs from this folder.",
            "local": "Task inputs from the full record of this Episode in the runs folder.",
            "regenerated": "Task inputs made again from task and seed; their digest matches the Episode's.",
        }.get(
            ep["sources"]["inputs_from"],
            f"Task inputs: {ep['sources']['inputs_from']}.",
        )
        rail = mo.ui.tabs(
            {
                f"Checks ({_passed} of {len(_r.get('checks', []))})": mo.vstack(
                    [
                        mo.md(_score),
                        *_checks,
                        mo.md(
                            "_Start is the table copied into the Mac; Export is out.csv. "
                            "Expected values (the answer key) are never shown._"
                        ),
                    ]
                ),
                "Output": mo.ui.table(
                    [dict(zip(_out["columns"], r)) for r in _out["rows"]],
                    selection=None,
                    show_data_types=False,
                    label="out.csv: the table the Mac exported",
                )
                if _out
                else mo.md("No out.csv: the Episode exported no table."),
                "Task": mo.vstack(
                    [
                        mo.md(_note),
                        mo.md(_task["instruction"] or "_No instruction available._"),
                        mo.accordion(
                            {f: document(src, i) for i, f in enumerate(_task["files"])},
                            
                        )
                        if _task["files"]
                        else mo.md(""),
                    ]
                ),
            }
        )
    return (rail,)


@app.cell
def _(ep, rail, side, src, step):
    if not ep:
        replay_view = mo.callout(
            mo.md("Select an Episode in **Traces** to replay it."), kind="info"
        )
    else:
        _acts, _n = ep["actions"], step.value
        _a = _acts[_n - 1] if 0 < _n <= len(_acts) else None
        _root = Path(src["frames"])
        if _a is None:
            _title = mo.md(
                f"**Start** · the screen the agent saw first · {len(_acts)} actions"
            )
            _shot = frame(_root, "shots/0001.png")
        else:
            _before = side.value == "Before"
            _title = mo.md(
                f"**Action {_n} of {len(_acts)} · `{_a['name']}`** {html.escape(args_text(_a))}  \n"
                + (
                    "✓ ok"
                    if _a["ok"]
                    else f"✗ **error:** {html.escape((_a['error'] or '').partition(chr(10))[0])}"
                    if _a["ok"] is False
                    else "no result"
                )
                + f" · t = {_a['t']} s"
                + (" · zoom returns a crop" if _a["crop"] else "")
            )
            _shot = frame(
                _root, _a["before"] if _before else _a["after"], _a if _before else None
            )

        _frames = (
            "Full record from the runs folder"
            if ep["sources"]["frames_from"] == "local"
            else f"{len(ep['frames'])} of {len(_acts) + 1} frames in this copy"
        )
        replay_view = mo.vstack(
            [
                mo.md(
                    f"### {html.escape(ep['name'])}  \n{ep['header'].get('task')} · seed {ep['header'].get('seed')} · "
                    f"{ep['model'] or ep['header'].get('policy', 'agent')} · {_frames} · "
                    f"stopped: {(ep['end'] or {}).get('reason', 'still running')}"
                ),
                mo.hstack([step, side], widths=[6, 1], align="center"),
                _title,
                mo.hstack([_shot, rail], widths=[3, 2], align="start"),
            ]
        )
    return (replay_view,)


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
    _c = runs.config(shown)

    def _counts(title, d):
        return mo.ui.table(
            [{title: k, "episodes": n} for k, n in d.items()]
            or [{title: "—", "episodes": 0}],
            selection=None,
            show_download=False,
            show_data_types=False,
            pagination=False,
        )

    _mixed = [k for k, v in _c["mixed"].items() if v]
    config_view = mo.vstack(
        [
            mo.callout(
                mo.md(
                    f"⚠ **Mixed {', '.join(_mixed)}:** these Episodes ran on different settings; compare them "
                    "with care."
                ),
                kind="warn",
            )
            if _mixed
            else mo.md("✓ One version, build and limit."),
            mo.hstack(
                [
                    _counts("version", _c["versions"]),
                    _counts("build", _c["builds"]),
                    _counts("limits", _c["limits"]),
                ],
                widths="equal",
                align="start",
            ),
            mo.hstack(
                [
                    _counts("task", _c["tasks"]),
                    _counts("policy", _c["policies"]),
                    _counts("model", _c["models"]),
                ],
                widths="equal",
                align="start",
            ),
            mo.ui.table(
                _c["instances"],
                selection=None,
                show_data_types=False,
                label="Instances (task, seed, digest)",
            ),
        ],
        gap=1,
    )
    return (config_view,)


@app.cell
def _(episode):
    if not episode:
        logs_view = mo.callout(
            mo.md("Select an Episode in **Traces** to see its events."), kind="info"
        )
    else:
        _l = runs.logs(Path(episode["path"]))
        logs_view = mo.vstack(
            [
                mo.md(
                    f"**{len(_l['events'])} events** · stopped: {_l['stop'] or 'still running'}"
                    + (
                        " · a half-written last line was left out"
                        if _l["partial_line"]
                        else ""
                    )
                    + "  \nThe **action** column is the number to choose on Replay's slider."
                ),
                mo.ui.table(
                    [
                        {
                            "seq": e["seq"],
                            "t (s)": e["t"],
                            "kind": e["kind"],
                            "action": e["action"],
                            "result": "✗ error"
                            if e["ok"] is False
                            else "✓"
                            if e["ok"]
                            else "",
                            "summary": e["summary"],
                        }
                        for e in _l["events"]
                    ],
                    selection=None,
                    show_data_types=False,
                    page_size=50,
                    wrapped_columns=["summary"],
                ),
            ]
        )
    return (logs_view,)


@app.cell
def _(all_rows, config_view, filters, logs_view, nav, overview_view, path, reload, replay_view, shown, traces):
    _views = {"Overview": overview_view, "Traces": traces, "Replay": replay_view, "Config": config_view,
              "Logs": logs_view}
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
