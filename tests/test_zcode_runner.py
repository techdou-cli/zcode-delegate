import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class ZCodeRunnerTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.cwd = Path(self._temp.name)
        self.registry = self.cwd / "state" / "registry.json"
        self.registry.parent.mkdir()

    def worker(self, fake: str, *args: str) -> list[str]:
        host = (
            f"import sys; from pathlib import Path; sys.path.insert(0, {str(SCRIPTS)!r}); import run; "
            f"run.REGISTRY_PATH=Path({str(self.registry)!r}); "
            f"run.resolve_entry=lambda _: ([sys.executable, '-B', '-c', {fake!r}], 'fake', 'test'); "
            "sys.argv.pop(0); sys.argv.insert(0, 'run.py'); raise SystemExit(run.main())"
        )
        return [sys.executable, "-B", "-c", host, *args]

    def task(self, session: str, key: str) -> tuple[str, ...]:
        return ("--cwd", str(self.cwd), "--mode", "ask", "--task", "offline", "--session", session, "--session-key", key)

    def invoke(self, cmd):
        return subprocess.run(cmd, cwd=self.cwd, capture_output=True, encoding="utf-8", errors="replace", timeout=20)

    def test_doctor_rejects_missing_json_and_nonzero_exit_codes(self):
        help_text = "-p --json --mode --resume --attach --cwd --no-color"
        for text, help_code, version_code, expected in (
            (help_text, 0, 0, 0),
            (help_text.replace("--json", "--json-schema"), 0, 0, 1),
            (help_text, 8, 0, 1),
            (help_text, 0, 8, 1),
        ):
            with self.subTest(text=text, help_code=help_code, version_code=version_code):
                fake = (f"import sys\nif sys.argv[1] == '--version': print('0.18.0'); sys.exit({version_code})\n"
                        f"print({text!r}, file=sys.stderr); sys.exit({help_code})")
                result = self.invoke(self.worker(fake, "--doctor"))
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertIn(f"help exit: {help_code}", result.stdout)
                self.assertIn('"--json": ' + ("false" if "--json-schema" in text else "true"), result.stdout)

    def test_parallel_processes_preserve_both_session_keys(self):
        def command(name):
            # Rendezvous inside each fake CLI, after both wrappers took the pre-launch snapshot.
            fake = (
                "import json, pathlib, time\n"
                f"pathlib.Path({name!r}).touch()\n"
                "end = time.monotonic() + 8\n"
                "while not all(pathlib.Path(f'{x}.ready').exists() for x in ('a', 'b')):\n"
                "    if time.monotonic() > end: raise RuntimeError('rendezvous timed out')\n"
                "    time.sleep(.01)\n"
                f"print(json.dumps({{'sessionId': {'sess_' + name!r}, 'response': 'OK'}}))\n"
            )
            return self.worker(fake, *self.task("auto", name.removesuffix(".ready")))

        def start(name):
            return subprocess.Popen(command(name), cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    encoding="utf-8", errors="replace")

        with start("a.ready") as a, start("b.ready") as b:
            try:
                for proc in (a, b):
                    out, err = proc.communicate(timeout=20)
                    self.assertEqual(proc.returncode, 0, out + err)
            finally:
                for proc in (a, b):
                    if proc.poll() is None:
                        proc.kill()
        rows = json.loads(self.registry.read_text(encoding="utf-8"))["sessions"]
        self.assertEqual({row["session_key"]: row["session_id"] for row in rows.values()},
                         {"a": "sess_a.ready", "b": "sess_b.ready"})
        self.assertEqual(list(self.registry.parent.glob("*.tmp")), [])

    def test_late_auto_resume_does_not_revert_newer_new_session_mapping(self):
        key = "shared"
        reg_key = f"{key}::{self.cwd.resolve()}"
        self.registry.write_text(json.dumps({
            "schema": 1,
            "sessions": {
                reg_key: {
                    "session_key": key,
                    "cwd": str(self.cwd.resolve()),
                    "session_id": "sess_old",
                    "runs": 1,
                    "usage_totals": {"inputTokens": 5, "outputTokens": 0, "cacheReadTokens": 0},
                }
            },
        }), encoding="utf-8")
        started_flag = self.cwd / "auto.started"
        release_flag = self.cwd / "new.done"
        old_fake = (
            "import json, pathlib, sys, time\n"
            "assert sys.argv[sys.argv.index('--resume') + 1] == 'sess_old'\n"
            f"pathlib.Path({str(started_flag)!r}).touch()\n"
            "end = time.monotonic() + 8\n"
            f"while not pathlib.Path({str(release_flag)!r}).exists():\n"
            "    if time.monotonic() > end: raise RuntimeError('release timed out')\n"
            "    time.sleep(0.01)\n"
            "print(json.dumps({'sessionId': 'sess_old', 'response': 'OLD_OK', 'usage': {'inputTokens': 10}}))\n"
        )
        new_fake = (
            "import json, sys\n"
            "assert '--resume' not in sys.argv\n"
            "print(json.dumps({'sessionId': 'sess_new', 'response': 'NEW_OK', 'usage': {'inputTokens': 20}}))\n"
        )
        old_proc = subprocess.Popen(
            self.worker(old_fake, *self.task("auto", key)),
            cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace",
        )
        try:
            import time
            deadline = time.monotonic() + 8
            while not started_flag.exists():
                if time.monotonic() > deadline:
                    self.fail("old auto process did not launch in time")
                time.sleep(0.01)

            new_res = self.invoke(self.worker(new_fake, *self.task("new", key)))
            self.assertEqual(new_res.returncode, 0, new_res.stdout + new_res.stderr)
            release_flag.touch()
            old_out, old_err = old_proc.communicate(timeout=20)
            self.assertEqual(old_proc.returncode, 0, old_out + old_err)
            self.assertIn("OLD_OK", old_out)
        finally:
            if old_proc.poll() is None:
                old_proc.kill()

        row = json.loads(self.registry.read_text(encoding="utf-8"))["sessions"][reg_key]
        self.assertEqual(row["session_id"], "sess_new")
        self.assertEqual(row["runs"], 1)
        self.assertEqual(row["usage_totals"]["inputTokens"], 20)

    def test_mapped_resume_rejects_missing_and_mismatched_id(self):
        key = "resume"
        value = {"schema": 1, "sessions": {f"{key}::{self.cwd.resolve()}": {"session_id": "sess_expected"}}}
        original = json.dumps(value)
        self.registry.write_text(original, encoding="utf-8")
        for policy in ("auto", "continue"):
            for session in ({}, {"sessionId": "sess_other"}):
                with self.subTest(policy=policy, session=session):
                    meta = self.cwd / "meta.json"
                    fake = ("import json, sys; assert sys.argv[sys.argv.index('--resume')+1] == 'sess_expected'; "
                            f"print(json.dumps({dict(session, response='must not print')!r}))")
                    result = self.invoke(self.worker(fake, *self.task(policy, key), "--meta-output", str(meta)))
                    self.assertEqual(result.returncode, 5, result.stdout + result.stderr)
                    self.assertIn("session mismatch", result.stderr)
                    if not session:
                        self.assertIn("missing sessionId", result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertFalse(meta.exists())
                    self.assertEqual(self.registry.read_text(encoding="utf-8"), original)

    def test_refuses_batch_entry(self):
        entry = self.cwd / "zcode.CMD"
        entry.write_text("@echo unsafe %*\n", encoding="utf-8")
        cmd = [sys.executable, "-B", str(SCRIPTS / "run.py"), "--entry", str(entry), *self.task("off", "x")]
        result = self.invoke(cmd)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing cmd /c", result.stderr)

    @unittest.skipUnless(os.name == "nt", "native Windows argv limit")
    def test_long_task_file_fails_before_launch(self):
        task_file = self.cwd / "large.txt"
        task_file.write_text("\U0001f600" * 17000, encoding="utf-8")
        result = self.invoke(self.worker("raise RuntimeError('CLI must not be launched')", *self.task("off", "x"),
                                         "--task-file", str(task_file)))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Windows command line is too long", result.stderr)


if __name__ == "__main__":
    unittest.main()
