"""MacEnv wiring with a folder-backed fake sandbox and plain-copy table functions (no VM)."""

import asyncio
import csv
import hashlib
import json
import shutil
import types
from pathlib import Path

import pytest
from openenv.core.env_server.mcp_types import CallToolAction, ListToolsAction

from backofficemac.cli import run_episode
from backofficemac.env import MacEnv, keeper
from backofficemac.episode import Episode, state
from backofficemac.grading import Grade

PNG = b"\x89PNG\r\n\x1a\nfake"
HEADER = ["Invoice #", "Vendor", "Amount"]
INITIAL = [{"Invoice #": "1", "Vendor": "Acme", "Amount": "10"}]
EXPECTED = [{"Invoice #": "1", "Vendor": "Acme", "Amount": "12"}]


class FolderSandbox:
    """A VM is a folder; run() is a shell in it. Every call must be on the loop that made it."""

    def __init__(self, dir: Path, loops: set):
        self.dir, self.name, self.loops, self.calls = dir, dir.name, loops, []

    def _enter(self, call):
        self.loops.add(id(asyncio.get_running_loop()))
        self.calls.append(call)
        if not self.dir.is_dir():
            raise RuntimeError(f"{self.name} is gone")

    async def screenshot(self):
        self._enter("screenshot")
        return PNG

    async def click(self, x, y, button="left", count=1):
        self._enter(("click", x, y, button, count))

    async def drag(self, x1, y1, x2, y2):
        self._enter(("drag", x1, y1, x2, y2))

    async def scroll(self, x, y, dx, dy):
        self._enter(("scroll", x, y, dx, dy))

    async def type(self, text):
        self._enter(("type", text))

    async def key(self, keys):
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
        self.vms, self.loops, self.kept, self.mailed = tmp / "vms", set(), [], []
        self.vms.mkdir()
        config = {
            "sandbox": {"base": "bom-base", "golden": "bom-golden"},
            "episode": {
                "max_steps": max_steps,
                "deadline_s": deadline_s,
                "runs": str(tmp / "runs"),
            },
            "mail": {"inbox": "slot@example.com"},
        }
        self.env = MacEnv(
            config,
            tasks={"fake": FAKE},
            make=make,
            provision=provision or self.provision,
            sweep=self.sweep,
            seed_table=seed_table,
            export_table=export_table,
            seed_mail=self.seed_mail,
        )

    async def provision(self, golden, name):
        self.sb = FolderSandbox(self.vms / name, self.loops)
        self.loops.add(id(asyncio.get_running_loop()))
        self.sb.dir.mkdir()
        return self.sb

    async def seed_mail(self, inbox, emails):
        self.mailed.append((inbox, emails))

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


def test_reset_seeds_the_guest_and_logs(tmp_path):
    r = Rig(tmp_path)
    obs = run(r.env.reset_async(task="fake", seed=3))
    assert obs.metadata["instruction"] == "Fix the ledger.\n"
    assert obs.result.content[0].type == "image"
    assert (r.sb.dir / "Documents/Ledger.numbers").exists()
    assert not (r.sb.dir / "Documents/Ledger.csv").exists()
    (started,) = r.env.ep.events()
    assert (
        started["kind"] == "episode_started"
        and started["data"]["vm"] == f"bom-{r.env.ep.id}"
    )
    assert r.env.base.hashes == {
        "Documents/Invoices/1.pdf": hashlib.sha256(b"%PDF invoice 1").hexdigest()
    }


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
    assert names == {
        "screenshot",
        "left_click",
        "double_click",
        "right_click",
        "left_click_drag",
        "scroll",
        "type",
        "key",
        "wait",
        "submit",
    }
    assert not obs.done and obs.result.content[0].mime_type == "image/png"
    assert ("click", 10, 20, "left", 1) in r.sb.calls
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


def test_step_limit(tmp_path):
    r = Rig(tmp_path, max_steps=2)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return [await r.env.step_async(call("screenshot")) for _ in range(3)]

    obs = run(go())
    assert [o.done for o in obs] == [False, False, True]
    assert r.ended() == "max_steps" and obs[-1].metadata["reason"] == "max_steps"
    assert r.env.state.step_count == 2


def test_deadline(tmp_path):
    r = Rig(tmp_path, deadline_s=0)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        return await r.env.step_async(call("screenshot"))

    obs = run(go())
    assert obs.done and r.ended() == "deadline" and r.env.state.step_count == 0


def test_tampered_when_a_protected_file_changes(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        (r.sb.dir / "Documents/Invoices/1.pdf").write_bytes(b"edited")
        return await r.env.step_async(call("submit"))

    obs = run(go())
    assert obs.reward == 0.0 and r.reward()["label"] == "tampered"


def test_deleted_protected_file_is_tampered(tmp_path):
    r = Rig(tmp_path)

    async def go():
        await r.env.reset_async(task="fake", seed=0)
        (r.sb.dir / "Documents/Invoices/1.pdf").unlink()
        return await r.env.step_async(call("submit"))

    run(go())
    assert r.reward()["label"] == "tampered"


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


def make_with_mail(task, seed, out):
    make(task, seed, out)
    (out / "mail.json").write_text('[{"from_name": "A", "subject": "s", "text": "t"}]')


def test_mail_json_is_seeded_into_the_configured_inbox(tmp_path):
    r = Rig(tmp_path)
    r.env.make = make_with_mail
    run(r.env.reset_async(task="fake", seed=0))
    assert r.mailed == [("slot@example.com", [{"from_name": "A", "subject": "s", "text": "t"}])]


def test_masked_when_seeding_mail_fails(tmp_path):
    async def broken(inbox, emails):
        raise RuntimeError("AgentMail said no")

    r = Rig(tmp_path)
    r.env.make, r.env.seed_mail = make_with_mail, broken
    with pytest.raises(RuntimeError):
        run(r.env.reset_async(task="fake", seed=0))
    assert r.ended() == "masked" and not r.sb.dir.exists()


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
