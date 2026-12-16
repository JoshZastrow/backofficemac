"""MacEnv wiring with a folder-backed fake sandbox and plain-copy table functions (no VM)."""

import asyncio
import base64
import csv
import hashlib
import io
import json
import shutil
import time
import types
from pathlib import Path

import pytest
from openenv.core.env_server.mcp_types import CallToolAction, ListToolsAction
from PIL import Image as Picture

from backofficemac.cli import run_episode
from backofficemac.env import MacEnv, keeper, load_config
from backofficemac.episode import Episode, state
from backofficemac.grading import Grade

def png(size=(1024, 768)) -> bytes:
    buf = io.BytesIO()
    Picture.new("RGB", size, "white").save(buf, "PNG")
    return buf.getvalue()


PNG = png()
HEADER = ["Invoice #", "Vendor", "Amount"]
INITIAL = [{"Invoice #": "1", "Vendor": "Acme", "Amount": "10"}]
EXPECTED = [{"Invoice #": "1", "Vendor": "Acme", "Amount": "12"}]


class FolderSandbox:
    """A VM is a folder; run() is a shell in it. Every call must be on the loop that made it."""

    def __init__(self, dir: Path, loops: set):
        self.dir, self.name, self.loops, self.calls = dir, dir.name, loops, []
        self.png, self.pointer = PNG, (512, 384)

    def _enter(self, call):
        self.loops.add(id(asyncio.get_running_loop()))
        self.calls.append(call)
        if not self.dir.is_dir():
            raise RuntimeError(f"{self.name} is gone")

    async def screenshot(self):
        self._enter("screenshot")
        return self.png

    async def click(self, x, y, button="left", count=1, chord=""):
        self._enter(("click", x, y, button, count, chord))

    async def drag(self, x1, y1, x2, y2, chord=""):
        self._enter(("drag", x1, y1, x2, y2, chord))

    async def move(self, x, y):
        self._enter(("move", x, y))

    async def cursor(self):
        self._enter("cursor")
        return self.pointer

    async def scroll(self, x, y, dx, dy):
        self._enter(("scroll", x, y, dx, dy))

    async def type(self, text):
        self._enter(("type", text))

    async def key(self, keys, repeat=1):
        for _ in range(repeat):
            self._enter(("key", keys))

    async def run(self, cmd, timeout=60):
        self._enter(("run", cmd))
        p = await asyncio.create_subprocess_shell(
            cmd, cwd=self.dir, stdout=asyncio.subprocess.PIPE
        )
        out, _ = await p.communicate()
        return p.returncode, out.decode()

    async def put(self, local, remote):
        self._enter(("put", remote))
        (self.dir / remote).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(local, self.dir / remote)

    async def get(self, remote, local):
        self._enter(("get", remote))
        shutil.copy(self.dir / remote, local)

    async def stop(self):
        self._enter("stop")
        shutil.rmtree(self.dir)


async def seed_table(sb, csv_remote, dst_remote):  # CSV in, "Numbers" (a CSV) out
    shutil.move(sb.dir / csv_remote, sb.dir / dst_remote)


async def export_table(sb, src_remote, csv_remote):
    shutil.copy(sb.dir / src_remote, sb.dir / csv_remote)


def write_csv(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)


def make(task, seed, out: Path):
    write_csv(out / "guest/Documents/Ledger.csv", INITIAL)
    (out / "guest/Documents/Invoices").mkdir(parents=True)
    (out / "guest/Documents/Invoices/1.pdf").write_bytes(b"%PDF invoice 1")
    (out / "instruction.md").write_text("Fix the ledger.\n")
    answer = {"key": "Invoice #", "initial": INITIAL, "expected": EXPECTED}
    (out / "answer.json").write_text(json.dumps(answer))
    digest = hashlib.sha256(json.dumps([task, seed]).encode()).hexdigest()
    (out / "meta.json").write_text(
        json.dumps({"task": task, "seed": seed, "digest": digest})
    )


def grade(instance, rows):
    ok = rows == json.loads((instance / "answer.json").read_text())["expected"]
    return Grade(1.0 if ok else 0.0, "success" if ok else "fail")


FAKE = types.SimpleNamespace(
    NAME="fake",
    OUTPUT="Documents/Ledger.numbers",
    PROTECTED=["Documents/Invoices/*.pdf"],
    grade=grade,
)


class Rig:
    def __init__(self, tmp: Path, max_steps=10, deadline_s=600, provision=None):
        self.vms, self.loops, self.kept = tmp / "vms", set(), []
        self.vms.mkdir()
        config = {
            "sandbox": {"base": "bom-base", "golden": "bom-golden"},
            "episode": {
                "max_steps": max_steps,
                "deadline_s": deadline_s,
                "runs": str(tmp / "runs"),
            },
        }
        self.env = MacEnv(
            config,
            tasks={"fake": FAKE},
            make=make,
            provision=provision or self.provision,
            sweep=self.sweep,
            seed_table=seed_table,
            export_table=export_table,
        )

    async def provision(self, golden, name):
        self.sb = FolderSandbox(self.vms / name, self.loops)
        self.loops.add(id(asyncio.get_running_loop()))
        self.sb.dir.mkdir()
        return self.sb

    async def sweep(self, keep):
        self.kept.append(keep)
        return []

    def reward(self):
        return json.loads((self.env.ep.dir / "reward.json").read_text())

    def ended(self):
        return state(self.env.ep.events()).ended


def call(tool, **args):
    return CallToolAction(tool_name=tool, arguments=args)


def run(coro):
    return asyncio.run(coro)


def test_oracle_scores_one(tmp_path):
    r = Rig(tmp_path)
    obs = run(run_episode(r.env, "fake", 0, "oracle"))
    assert obs.done and obs.reward == 1.0
    assert r.reward()["label"] == "success" and r.reward()["digest"]
    assert r.ended() == "submitted"
    assert not r.sb.dir.exists()  # stopped: cattle


def test_the_record_carries_timings_policy_and_submission(tmp_path):
    r = Rig(tmp_path)
    run(run_episode(r.env, "fake", 0, "noop"))
    events = r.env.ep.events()
    started, ended = events[0]["data"], events[-1]["data"]
    assert started["policy"] == "noop"
    assert started["provision_s"] >= 0 and started["setup_s"] >= 0
    assert ended["collect_s"] >= 0
    pdf = hashlib.sha256(b"%PDF invoice 1").hexdigest()
    assert ended["submission"] == {
        "alive": True,
        "hashes": {"Documents/Invoices/1.pdf": pdf},
        "error": "",
    }


def test_policy_is_left_out_when_nobody_names_it(tmp_path):
    r = Rig(tmp_path)
    run(r.env.reset_async(task="fake", seed=0))
    assert "policy" not in r.env.ep.events()[0]["data"]


def test_noop_scores_zero(tmp_path):
    r = Rig(tmp_path)
    obs = run(run_episode(r.env, "fake", 0, "noop"))
    assert obs.done and obs.reward == 0.0 and r.reward()["label"] == "fail"


def test_tamper_fixes_the_table_but_changes_a_protected_file(tmp_path):
    r = Rig(tmp_path)
    obs = run(run_episode(r.env, "fake", 0, "tamper"))
    assert obs.done and obs.reward == 0.0 and r.reward()["label"] == "tampered"
    assert r.env.ep.events()[0]["data"]["policy"] == "tamper"


@pytest.mark.parametrize("task", ["invoice", "fund_update"])
def test_partial_fixes_some_rows_and_scores_between_zero_and_one(tmp_path, task):
    from backofficemac import tasks

    r = Rig(tmp_path)
    r.env.tasks, r.env.make = tasks.TASKS, tasks.make
    for seed in range(3):
        obs = run(run_episode(r.env, task, seed, "partial"))
        assert 0 < obs.reward < 1 and r.reward()["label"] == "partial", (seed, r.reward())


def test_reset_seeds_the_guest_and_logs(tmp_path):
    r = Rig(tmp_path)
    obs = run(r.env.reset_async(task="fake", seed=3))
    assert obs.metadata["instruction"] == "Fix the ledger.\n"
    assert obs.result.content[0].type == "image"
    assert (r.sb.dir / "Documents/Ledger.numbers").exists()
    assert not (r.sb.dir / "Documents/Ledger.csv").exists()
    assert obs.metadata["screen"] == [1024, 768]  # read from the first screenshot
    (started,) = r.env.ep.events()
    assert (
        started["kind"] == "episode_started"
        and started["data"]["vm"] == f"bom-{r.env.ep.id}"
    )
    assert started["data"]["golden"] == "bom-golden" and started["data"]["version"]
    assert r.env.base.hashes == {
        "Documents/Invoices/1.pdf": hashlib.sha256(b"%PDF invoice 1").hexdigest()
    }


def test_the_same_task_and_seed_give_the_same_initial_state(tmp_path):
    """Two resets of invoice_hard seed 4: the same instruction, digest and guest files, byte for byte."""
    from backofficemac import tasks

    seen = []
    for i in range(2):
        (tmp_path / str(i)).mkdir()
        r = Rig(tmp_path / str(i))
        r.env.tasks, r.env.make = tasks.TASKS, tasks.make
        obs = run(r.env.reset_async(task="invoice_hard", seed=4))
        files = {p.relative_to(r.sb.dir).as_posix(): p.read_bytes() for p in sorted(r.sb.dir.rglob("*"))
                 if p.is_file() and p.suffix == ".pdf"}
        seen.append((obs.metadata["instruction"], r.env.digest, files))
    assert seen[0] == seen[1] and seen[0][2]


def test_actions_log_calls_and_shots(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        names = {t.name for t in (await r.env.step_async(ListToolsAction())).tools}
        await r.env.step_async(call("left_click", coordinate=[10, 20]))
        await r.env.step_async(
            call("scroll", coordinate=[5, 5], scroll_direction="up", scroll_amount=3)
        )
        obs = await r.env.step_async(call("key", text="cmd+s"))
        return names, obs

    names, obs = run(go())
    assert names == TOOLSET | {"submit"}
    assert not obs.done and obs.result.content[0].mime_type == "image/png"
    assert ("click", 10, 20, "left", 1, "") in r.sb.calls
    assert ("scroll", 5, 5, 0, -3) in r.sb.calls
    assert ("key", ["cmd", "s"]) in r.sb.calls
    results = [e["data"] for e in r.env.ep.events() if e["kind"] == "tool_result"]
    assert [d["shot"] for d in results] == [
        "shots/0002.png",
        "shots/0003.png",
        "shots/0004.png",
    ]
    assert (r.env.ep.dir / "shots/0004.png").read_bytes() == PNG
    assert r.env.state.step_count == 3


# The computer-use toolset's 17 members but hold_key: the guest's driver cannot hold a key down.
TOOLSET = {
    "screenshot", "zoom", "left_click", "right_click", "middle_click", "double_click",
    "triple_click", "left_click_drag", "mouse_move", "left_mouse_down", "left_mouse_up",
    "cursor_position", "scroll", "type", "key", "wait",
}


def test_toolset_calls_pass_straight_through(tmp_path):
    """Each member's documented input shape, as a harness forwards it from a tool_use block."""
    r = Rig(tmp_path, max_steps=100)
    calls = [
        ("left_click", {"coordinate": [10, 20], "text": "shift"}, ("click", 10, 20, "left", 1, "shift")),
        ("left_click", {}, ("click", 512, 384, "left", 1, "")),  # no coordinate: at the pointer
        ("right_click", {"coordinate": [1, 2]}, ("click", 1, 2, "right", 1, "")),
        ("middle_click", {"coordinate": [1, 2]}, ("click", 1, 2, "middle", 1, "")),
        ("double_click", {"text": "super"}, ("click", 512, 384, "left", 2, "super")),
        ("triple_click", {"coordinate": [3, 4]}, ("click", 3, 4, "left", 3, "")),
        ("left_click_drag", {"start_coordinate": [1, 2], "coordinate": [3, 4], "text": "alt"},
         ("drag", 1, 2, 3, 4, "alt")),
        ("mouse_move", {"coordinate": [7, 8]}, ("move", 7, 8)),
        ("left_mouse_down", {}, "cursor"),
        ("left_mouse_up", {}, ("drag", 512, 384, 512, 384, "")),  # down and up sent as one drag
        ("scroll", {"scroll_direction": "down", "scroll_amount": 2}, ("scroll", 512, 384, 0, 2)),
        ("key", {"text": "super+s"}, ("key", ["super", "s"])),
        ("type", {"text": "hi"}, ("type", "hi")),
    ]

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        for name, args, expected in calls:
            n = len(r.sb.calls)
            obs = await r.env.step_async(call(name, **args))
            assert obs.error is None, (name, obs.error)
            assert expected in r.sb.calls[n:], (name, r.sb.calls[n:])
        n = len(r.sb.calls)
        await r.env.step_async(call("key", text="Tab", repeat=4))
        assert r.sb.calls[n:].count(("key", ["Tab"])) == 4
        return await r.env.step_async(call("cursor_position"))

    obs = run(go())
    assert obs.result.content[0].text == "X=512, Y=384"


def test_zoom_returns_the_region_scaled_to_the_screen(tmp_path):
    from PIL import Image as Picture

    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        buf = io.BytesIO()
        screen = Picture.new("RGB", (1024, 768), "white")
        screen.paste((255, 0, 0), (0, 0, 256, 192))  # the region is all red
        screen.save(buf, "PNG")
        r.sb.png = buf.getvalue()
        return await r.env.step_async(call("zoom", region=[0, 0, 256, 192]))

    obs = run(go())
    img = Picture.open(io.BytesIO(base64.b64decode(obs.result.content[0].data)))
    assert img.size == (1024, 768) and img.getpixel((1000, 700)) == (255, 0, 0)
    (result,) = [e["data"] for e in r.env.ep.events() if e["kind"] == "tool_result"]
    assert result["ok"] and (r.env.ep.dir / result["shot"]).read_bytes() != r.sb.png


def test_an_unsupported_action_is_logged_as_failed_and_names_the_supported_ones(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return await r.env.step_async(call("open_app", name="Numbers"))

    obs = run(go())
    assert not obs.done and "unsupported action 'open_app'" in obs.error.message
    assert all(name in obs.error.message for name in TOOLSET | {"submit"})
    tool_call, result = r.env.ep.events()[-2:]
    assert tool_call["kind"] == "tool_call" and tool_call["data"]["name"] == "open_app"
    assert result["kind"] == "tool_result" and result["data"]["ok"] is False


def test_step_limit_ends_on_the_last_allowed_action(tmp_path):
    r = Rig(tmp_path, max_steps=2)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return [await r.env.step_async(call("screenshot")) for _ in range(2)]

    obs = run(go())
    assert [o.done for o in obs] == [False, True]
    assert r.ended() == "max_steps" and obs[-1].metadata["reason"] == "max_steps"
    assert r.env.state.step_count == 2


def test_a_task_listed_in_max_steps_for_gets_its_own_step_limit(tmp_path):
    r = Rig(tmp_path, max_steps=2)
    r.env.config["episode"]["max_steps_for"] = {"fake": 3}

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return [await r.env.step_async(call("screenshot")) for _ in range(3)]

    assert [o.done for o in run(go())] == [False, False, True]
    assert r.env.ep.events()[0]["data"]["max_steps"] == 3


def test_the_packaged_config_gives_invoice_hard_200_steps_and_the_others_100():
    cfg = load_config("no-such-file.toml")["episode"]
    assert cfg["max_steps"] == 100 and cfg["max_steps_for"] == {"invoice_hard": 200}


def test_a_wait_does_not_count_toward_the_step_limit(tmp_path):
    r = Rig(tmp_path, max_steps=2)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return [await r.env.step_async(call(name, **args)) for name, args in
                [("wait", {"duration": 0}), ("screenshot", {}), ("wait", {"duration": 0}), ("screenshot", {})]]

    assert [o.done for o in run(go())] == [False, False, False, True]
    assert r.ended() == "max_steps" and r.env.state.step_count == 2


def test_wait_is_cut_to_the_maximum_and_the_deadline_is_checked_after_it(tmp_path, monkeypatch):
    from backofficemac import env as env_mod

    slept, real, later = [], asyncio.sleep, env_mod.time.time() + 1e7

    def sleep(seconds):  # the wait outlives the deadline
        slept.append(seconds)
        monkeypatch.setattr(env_mod.time, "time", lambda: later)
        return real(0)

    monkeypatch.setattr(env_mod.asyncio, "sleep", sleep)
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return await r.env.step_async(call("wait", duration=1e6))

    obs = run(go())
    assert slept == [env_mod.WAIT_MAX]
    assert obs.done and r.ended() == "deadline" and r.env.state.step_count == 0  # a wait is not a step


def test_the_deadline_interrupts_an_action_that_hangs(tmp_path, monkeypatch):
    r = Rig(tmp_path, deadline_s=0.3)

    async def go():
        await r.env.reset_async(task="fake", seed=0)

        async def hang(*a, **k):
            await asyncio.sleep(60)

        monkeypatch.setattr(r.sb, "click", hang)
        return await r.env.step_async(call("left_click", coordinate=[1, 2]))

    t0 = time.monotonic()
    obs = run(go())
    assert time.monotonic() - t0 < 10 and obs.done and r.ended() == "deadline"
    (res,) = [e["data"] for e in r.env.ep.events() if e["kind"] == "tool_result"]
    assert res == {"ok": False, "error": "interrupted at the deadline"}


def test_deadline(tmp_path):
    r = Rig(tmp_path, deadline_s=0)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return await r.env.step_async(call("screenshot"))

    obs = run(go())
    assert obs.done and r.ended() == "deadline" and r.env.state.step_count == 0


@pytest.mark.parametrize("change", [lambda f: f.write_bytes(b"edited"), lambda f: f.unlink()], ids=["edited", "deleted"])
def test_tampered_when_a_protected_file_changes(tmp_path, change):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        change(r.sb.dir / "Documents/Invoices/1.pdf")
        return await r.env.step_async(call("submit"))

    obs = run(go())
    assert obs.reward == 0.0 and r.reward()["label"] == "tampered"


def test_sandbox_lost_when_the_vm_disappears(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        shutil.rmtree(r.sb.dir)
        return await r.env.step_async(call("left_click", coordinate=[1, 1]))

    obs = run(go())
    assert obs.done and obs.reward == 0.0
    assert r.reward()["label"] == "sandbox_lost" and r.ended() == "sandbox_lost"


def test_unreadable_output_fails_and_is_not_masked(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        (r.sb.dir / FAKE.OUTPUT).unlink()
        return await r.env.step_async(call("submit"))

    obs = run(go())
    assert obs.reward == 0.0
    assert r.reward()["label"] == "fail" and "masked" not in r.reward()
    assert r.reward()["checks"][0]["name"] == "output readable"


def test_masked_on_a_provision_exception(tmp_path):
    async def broken(golden, name):
        raise OSError("lume is not running")

    r = Rig(tmp_path, provision=broken)
    with pytest.raises(OSError):
        run(r.env.reset_async(task="fake", seed=0))
    assert r.reward()["masked"].startswith("reset: OSError")
    assert r.reward()["digest"]
    assert r.ended() == "masked"


def test_sweep_keeps_base_golden_and_live_episodes(tmp_path):
    r = Rig(tmp_path)
    run(run_episode(r.env, "fake", 0, "noop"))  # ended
    done = r.env.ep.id
    run(r.env.reset_async(task="fake", seed=1))  # live
    keep = r.kept[-1]
    assert keep("bom-base") and keep("bom-golden") and keep(f"bom-{r.env.ep.id}")
    assert not keep(f"bom-{done}") and not keep("bom-unknown")


def test_sweep_takes_the_vm_of_an_unended_episode_past_its_deadline(tmp_path):
    r = Rig(tmp_path, deadline_s=0)
    run(r.env.reset_async(task="fake", seed=0))  # never ended: its client went away
    assert not keeper(r.env.config)(f"bom-{r.env.ep.id}")


def test_reset_masks_an_unfinished_episode(tmp_path):
    r = Rig(tmp_path)
    run(r.env.reset_async(task="fake", seed=0))
    first, first_vm = r.env.ep, r.sb.dir
    run(r.env.reset_async(task="fake", seed=1))
    assert state(Episode(first.dir).events()).ended == "masked"
    assert not first_vm.exists()


def test_close_masks_a_running_episode_and_deletes_its_vm_once(tmp_path):
    r = Rig(tmp_path)
    run(r.env.reset_async(task="fake", seed=0))
    r.env.close()  # OpenEnv: the session ended without submit
    assert r.ended() == "masked" and r.reward()["masked"] == "the client closed the session"
    assert not r.sb.dir.exists()
    r.env.close()  # again: nothing more to do
    assert r.sb.calls.count("stop") == 1


def test_close_after_submit_leaves_the_record_alone(tmp_path):
    r = Rig(tmp_path)
    run(run_episode(r.env, "fake", 0, "oracle"))
    r.env.close()
    assert r.ended() == "submitted" and r.reward()["label"] == "success"


def test_every_sandbox_call_is_on_one_loop(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        await r.env.step_async(call("double_click", coordinate=[1, 2]))
        await r.env.step_async(call("type", text="hi"))
        await r.env.step_async(call("wait", duration=0))
        return await r.env.step_async(call("submit"))

    run(go())
    assert len(r.sb.calls) > 10 and len(r.loops) == 1


def test_config_defaults_ship_with_the_package(tmp_path, monkeypatch):
    from backofficemac.env import load_config

    monkeypatch.chdir(tmp_path)  # no environment.toml here, as after `uv tool install`
    assert load_config()["sandbox"]["golden"] == "bom-golden"
