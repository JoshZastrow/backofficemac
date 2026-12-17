"""bom view, many Episodes at once: the numbers match bom report's run.json, filters and groups recompute
from the selected Episodes, Episodes that are not scored stay out of every average, and the notebook runs."""

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from backofficemac.viewer import runs

RUN = Path(__file__).parents[1] / "results/2026-12-16-invoice-hard-agents"
SEED1 = RUN / "invoice_hard-1-89452f33"


def episode(folder: Path, events: list[dict], reward=None, transcript=None) -> Path:
    folder.mkdir(parents=True)
    (folder / "events.jsonl").write_text(
        "".join(
            json.dumps({"schema": "bom.event/1", "seq": i, "at": 100.0 + i, **e}) + "\n"
            for i, e in enumerate(events)
        )
    )
    if reward is not None:
        (folder / "reward.json").write_text(json.dumps(reward))
    if transcript is not None:
        (folder / "transcript.jsonl").write_text(
            json.dumps({"kind": "init", "model": transcript}) + "\n"
        )
    return folder


def started(**kw):
    return {
        "kind": "episode_started",
        "data": {
            "task": "invoice",
            "seed": 0,
            "digest": "d",
            "deadline": 160.0,
            "max_steps": 10,
            "version": "v1",
            **kw,
        },
    }


ENDED = {"kind": "ended", "data": {"reason": "submit"}}


def scored(folder, reward, **kw):
    label = "success" if reward == 1 else "partial" if reward > 0 else "fail"
    return episode(
        folder,
        [started(**kw), ENDED],
        {"reward": reward, "label": label, "checks": []},
        "m",
    )


def test_overview_matches_run_json_for_the_nine_episode_run():
    o = runs.overview(runs.rows([RUN]))
    h, archived = o["headline"], json.loads((RUN / "run.json").read_text())
    assert (
        h["total"],
        h["scored"],
        h["fail"],
        h["partial"],
        h["masked"],
        h["success"],
    ) == (9, 7, 6, 1, 2, 0)
    assert (round(h["mean"], 3), round(h["std"], 3)) == (0.095, 0.233)
    assert {"n": 7, "mean": 0.095, "std": 0.233} == archived["rewards"][
        "agent invoice_hard"
    ]
    assert o["archived"][0]["episodes"] == 9 and not o["archived"][0]["subset"]


def test_group_status_text_for_each_case():
    assert runs.status([0.5]) == "Insufficient samples"
    assert runs.status([0, 0, 0]) == "All zero"
    assert runs.status([1, 1]) == "All passed"
    assert runs.status([0.5, 0.5]) == "Same partial reward"
    assert (
        runs.status([0.1 + 0.2, 0.3]) == "Mixed rewards"
    )  # unrounded: 0.30000000000000004 is not 0.3


def test_groups_key_by_run_digest_policy_and_model(tmp_path):
    gs = runs.groups(runs.rows([RUN]))
    assert [g["seed"] for g in gs][0] == 1  # the most varied group comes first
    seed1 = gs[0]
    assert (
        seed1["n"],
        seed1["scored"],
        seed1["status"],
        seed1["mixed"],
        len(seed1["versions"]),
    ) == (3, 3, "Mixed rewards", True, 3)
    assert math.isclose(seed1["mean"], 2 / 9) and round(seed1["std"], 3) == 0.314
    a = episode(
        tmp_path / "r" / "a", [started(digest=None), ENDED]
    )  # no digest: a group of its own
    b = episode(tmp_path / "r" / "b", [started(digest=None), ENDED])
    c = episode(tmp_path / "r" / "c", [started(), ENDED])  # an agent with no transcript
    rs = [runs.row(f) for f in (a, b, c)]
    assert rs[0]["group"] != rs[1]["group"]
    assert rs[2]["model"] == "Unknown model"
    assert (
        runs.row(episode(tmp_path / "r" / "d", [started(policy="oracle"), ENDED]))[
            "model"
        ]
        is None
    )


def test_filters_recompute_from_the_selected_episodes():
    rs = runs.rows([RUN])
    h = runs.overview(runs.select(rs, {"seed": ["1"]}))["headline"]
    assert (h["scored"], round(h["mean"], 3), round(h["std"], 3)) == (3, 0.222, 0.314)
    assert len(runs.select(rs, {"seed": ["1", "2"]})) == 6  # one key: OR
    assert (
        len(runs.select(rs, {"seed": ["1"], "label": ["partial"]})) == 1
    )  # two keys: AND
    assert {
        r["seed"] for r in runs.select(rs, {"check": ["fix missing INV-8364"]})
    } == {1}
    with pytest.raises(ValueError, match="unknown filter"):
        runs.select(rs, {"colour": ["red"]})


def test_not_scored_episodes_stay_out_of_denominators(tmp_path):
    r = tmp_path / "run"
    scored(r / "ok", 1.0)
    episode(
        r / "tampered",
        [started(), ENDED],
        {
            "reward": 0.0,
            "label": "fail",
            "checks": [{"name": "unchanged Documents/Ledger.csv", "ok": False}],
        },
        "m",
    )
    episode(
        r / "lost",
        [started(), {"kind": "ended", "data": {"reason": "sandbox_lost"}}],
        {"reward": 0.0, "label": "fail", "checks": []},
        "m",
    )
    episode(r / "masked", [started(), ENDED], {"masked": "host failure"}, "m")
    episode(r / "open", [started()], None, "m")
    episode(r / "ungraded", [started(), ENDED], None, "m")
    (episode(r / "broken", [started(), ENDED], None, "m") / "reward.json").write_text(
        "{not json"
    )
    rs = runs.rows([r])
    assert sorted(x["label"] for x in rs) == [
        "fail",
        "fail",
        "masked",
        "not graded",
        "open",
        "success",
        "unreadable",
    ]
    h = runs.overview(rs)["headline"]
    assert (h["total"], h["scored"]) == (7, 3) and math.isclose(
        h["mean"], 1 / 3
    )  # zeros count; the rest do not


def test_traces_sorts(tmp_path):
    r = tmp_path / "run"
    rs = [
        runs.row(f)
        for f in (
            scored(r / "a", 0.5),
            scored(r / "b", 1.0),
            episode(r / "c", [started()], None, "m"),
            scored(r / "d", 0.0),
        )
    ]
    (
        rs[0]["started_at"],
        rs[1]["started_at"],
        rs[2]["started_at"],
        rs[3]["started_at"],
    ) = 1, 4, 3, 2
    names = lambda key: [x["name"] for x in runs.sort(rs, key)]  # noqa: E731
    assert names("stream") == ["b", "c", "d", "a"]
    assert names("reward_asc") == ["d", "a", "b", "c"]  # no reward: last
    assert names("reward_desc") == ["b", "a", "d", "c"]
    assert names("total_desc")[-1] == "c"
    assert len(runs.sort(rs, "group")) == 4
    with pytest.raises(ValueError, match="unknown sort"):
        runs.sort(rs, "colour")


def test_open_episode_has_no_stop_and_a_last_event_time(tmp_path):
    row = runs.row(
        episode(
            tmp_path / "e",
            [started(), {"kind": "tool_call", "data": {"name": "wait", "args": {}}}],
        )
    )
    assert (row["stop"], row["label"], row["reward"], row["last_event_at"]) == (
        None,
        "open",
        None,
        101.0,
    )


def test_archived_run_json_is_reported_apart_for_a_subset(tmp_path):
    part = tmp_path / "part"
    part.mkdir()
    shutil.copy(RUN / "run.json", part / "run.json")
    for name in (
        "invoice_hard-1-89452f33",
        "invoice_hard-1-cb2fcea1",
        "invoice_hard-1-f32abd2a",
    ):
        shutil.copytree(RUN / name, part / name, ignore=shutil.ignore_patterns("shots"))
    a = runs.overview(runs.rows([part]))["archived"][0]
    assert (a["episodes"], a["present"], a["subset"]) == (9, 3, True)


def test_config_flags_settings_that_differ_inside_a_group():
    c = runs.config(runs.select(runs.rows([RUN]), {"seed": ["1"]}))
    (g,) = c["groups"]  # seed 1: one group, three attempts
    assert g["n"] == 3 and g["mixed"] == ["version"] and len(g["cells"]["version"]["values"]) == 3
    assert g["cells"]["limits"] == {"values": {"100 steps, 1200 s": 3}, "missing": 0}
    assert c["mixed"] == {"version": 1, "build": 0, "limits": 0}
    whole = runs.config(runs.rows([RUN]))
    assert [x["mixed"] for x in whole["groups"]][0] == ["version"]  # flagged groups first
    assert whole["missing"] == {"version": 0, "build": 0, "limits": 0} and whole["distinct"]["build"] == 1


def test_logs_number_actions_and_mark_errors():
    lg = runs.logs(SEED1)
    ev = lg["events"]
    assert len(ev) == 202 and ev[-1]["kind"] == "ended" and lg["stop"] == "max_steps"
    bad = [e for e in ev if e["ok"] is False]
    assert [(e["seq"], e["action"]) for e in bad] == [(48, 24)] and bad[0]["error"]
    call = next(e for e in ev if e["seq"] == 47)
    assert (call["kind"], call["action"]) == ("tool_call", 24)


def test_row_cache_reads_a_folder_again_only_when_it_changes(tmp_path, monkeypatch):
    f = scored(tmp_path / "e", 0.5)
    first = runs.row(f)
    reads = []
    monkeypatch.setattr(runs, "_read", lambda *a: reads.append(a) or {"changed": True})
    assert runs.row(f) is first and not reads
    with (f / "events.jsonl").open("a") as out:
        out.write(
            json.dumps({"seq": 9, "at": 200.0, "kind": "note", "data": {}}) + "\n"
        )
    assert runs.row(f) == {"changed": True} and len(reads) == 1


def test_filter_values_are_never_paths():
    rs = runs.rows([RUN])
    assert runs.select(rs, {"run": ["../.."]}) == []
    assert runs.select(rs, {"run": [RUN.name]}) == rs


def test_marker_draws_where_the_action_acted():
    from backofficemac.viewer.app import marker

    svg = marker({"name": "left_click", "args": {"coordinate": [865, 737]}}, 1024, 768)
    assert 'viewBox="0 0 1024 768"' in svg and 'cx="865"' in svg
    assert "<line" in marker(
        {
            "name": "left_click_drag",
            "args": {"start_coordinate": [1, 2], "coordinate": [3, 4]},
        },
        1024,
        768,
    )
    assert "<rect" in marker(
        {"name": "zoom", "args": {"region": [0, 0, 10, 10]}}, 1024, 768
    )
    assert marker({"name": "type", "args": {"text": "x"}}, 1024, 768) == ""


def test_previous_and_next_frame_skip_frames_the_copy_does_not_hold():
    from backofficemac.viewer.app import next_kept

    act = lambda kept: {"after_kept": kept}  # noqa: E731
    ep = {"frames": ["shots/0001.png"], "actions": [act(False), act(True), act(False), act(True)]}
    assert [next_kept(ep, 0, 1), next_kept(ep, 2, 1), next_kept(ep, 4, 1)] == [2, 4, None]
    assert [next_kept(ep, 4, -1), next_kept(ep, 2, -1)] == [2, 0]
    assert next_kept({"frames": [], "actions": [act(False)]}, 1, -1) is None


def test_the_notebook_runs_every_cell(tmp_path):
    code = (
        "import sys\n"
        f"sys.argv = ['app', '--', '--path', {str(SEED1)!r}, '--runs', {str(tmp_path / 'none')!r},"
        f" '--cache', {str(tmp_path / 'cache')!r}]\n"
        "from backofficemac.viewer.app import app\n"
        "_, defs = app.run()\n"
        "assert defs['ep']['name'] == 'invoice_hard-1-89452f33', defs['ep']\n"
        "assert len(defs['ep']['actions']) == 100 and defs['nav'].value == 'Replay'\nassert defs['step'].value == 0 and defs['side'].value == 'After' and defs['tick'] is None\n"
        "assert defs['rail'] is not None and defs['phase'] == 'complete' and defs['replay_view'] is not None\n"
        "print('ok')\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=300
    )
    assert out.returncode == 0 and out.stdout.strip().endswith("ok"), out.stderr[-2000:]


def test_metrics_give_bom_reports_numbers_with_what_each_counts():
    m = runs.metrics(runs.rows([RUN]))
    assert m["scope"] == {"selected": 9, "read": 9, "excluded": 0}
    assert m["rewards"]["scored"] == 7 and m["rewards"]["bins"] == {"zero": 6, "partial": 1, "one": 0}
    assert {p["phase"]: (p["n"], p["p50_s"], p["p95_s"]) for p in m["phases"]} == {
        "provision_s": (9, 48.747, 75.219), "setup_s": (9, 31.537, 46.617),
        "agent_s": (9, 342.202, 558.656), "collect_s": (7, 6.412, 9.04)}
    assert m["throughput"] == {"episodes": 7, "busy_s": 1550.2, "per_hour": 16.3, "isolated": 2}
    assert m["cost"] == {"usd": 6.0932, "known": 7, "selected": 9}
    seed1 = next(g for g in m["pass_at_k"] if g["group"] == "invoice_hard 1")
    assert (seed1["n"], seed1["c"], seed1["pass@k"]) == (3, 0, {1: 0.0, 2: 0.0, 3: 0.0})  # k never above n


def test_metrics_of_a_selection_with_no_scores_or_no_overlap_say_so():
    rs = runs.rows([RUN])
    masked = runs.metrics([r for r in rs if r["reward"] is None])
    assert masked["rewards"]["scored"] == 0 and masked["rewards"]["mean"] is None and masked["pass_at_k"] == []
    assert masked["cost"] == {"usd": 0, "known": 0, "selected": 2}  # no cost known is not $0 known
    alone = runs.metrics([r for r in rs if r["name"] == "invoice_hard-1-89452f33"])
    assert alone["throughput"]["per_hour"] is None and alone["throughput"]["isolated"] == 1
    assert runs.metrics([])["scope"] == {"selected": 0, "read": 0, "excluded": 0}


def run_notebook(tmp_path, args, checks):
    code = (
        "import sys\n"
        f"sys.argv = ['app', '--', *{args!r}, '--runs', {str(tmp_path / 'none')!r}, '--cache', {str(tmp_path / 'c')!r}]\n"
        "from backofficemac.viewer.app import app\n"
        "_, defs = app.run()\n" + checks + "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    assert out.returncode == 0 and out.stdout.strip().endswith("ok"), out.stderr[-2000:]


def test_the_notebook_opens_a_pair_on_compare(tmp_path):
    run_notebook(tmp_path, ["--path", str(SEED1), "--compare", str(RUN / "invoice_hard-1-cb2fcea1")],
                 "assert defs['nav'].value == 'Compare' and defs['why'] is None\n"
                 "assert defs['ep_b']['name'] == 'invoice_hard-1-cb2fcea1' and defs['cstep'].value == 0\n"
                 "assert defs['live'] is None and defs['follow'].value is False and defs['compare_view'] is not None\n")


def test_the_notebook_shows_the_report_and_metrics_of_a_run(tmp_path):
    run_notebook(tmp_path, ["--path", str(RUN)],
                 "assert defs['nav'].value == 'Overview' and defs['verdict']['totals'] == {'Verified': 4}\n"
                 "assert defs['ep'] is None and defs['metrics_view'] is not None and defs['report_view'] is not None\n")
