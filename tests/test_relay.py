"""Behavior tests for the portable, local AI Relay ledger.

All state lives in a TemporaryDirectory. No model, network service, or personal
ledger is used, and these tests do not claim that an AI App has loaded a skill.
"""

import copy
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "ai-relay" / "scripts"
RELAY = SCRIPTS / "relay.py"
FILES = SCRIPTS / "report_files.py"
DAY = "2030-06-15"


class RelayTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ai-relay-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "ledger-home"
        self.env = os.environ.copy()
        self.env["AI_RELAY_HOME"] = str(self.home)
        self.env["AI_RELAY_TZ"] = "UTC"
        self.env["PYTHONIOENCODING"] = "utf-8"

    def cli(self, *args, payload=None, script=RELAY, env=None, expected=0):
        raw = None if payload is None else json.dumps(payload, ensure_ascii=False)
        process = subprocess.run(
            [sys.executable, str(script), *args],
            input=raw,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env or self.env,
            timeout=40,
        )
        if expected == 0:
            self.assertEqual(process.returncode, 0, process.stderr or process.stdout)
        else:
            self.assertNotEqual(process.returncode, 0, process.stdout)
        content = process.stdout if process.returncode == 0 else process.stderr
        try:
            return json.loads(content)
        except json.JSONDecodeError as error:
            self.fail("CLI did not return JSON: %r (%s)" % (content, error))

    def init(self):
        return self.cli("init")

    def apply(self, payload, expected=0):
        content = dict(payload)
        content.setdefault("note", "Isolated behavior test")
        content.setdefault("evidence", "Synthetic report supplied by this test")
        return self.cli("apply", "--input", "-", payload=content, expected=expected)

    def import_reports(self, *reports, expected=0):
        return self.apply({"op": "import_reports", "reports": list(reports)}, expected)

    def show(self, *args):
        return self.cli("show", "--date", DAY, *args)

    def report(self, identifier, app="App A", session="Session A", day=DAY,
               at="2030-06-15T20:00:00+00:00", raw=None):
        return {
            "report_id": identifier,
            "app": app,
            "session": {"title": session, "locator": "session:" + session},
            "report_date": day,
            "as_of": at,
            "raw_report": raw if raw is not None else "# Progress\n" + identifier + "\n",
            "tasks": [{
                "project": "Example project",
                "title": "Revise a document",
                "status": "review",
                "current_state": "Draft saved; review remains",
                "completed": ["Earlier research"],
                "completed_today": ["Saved the draft"],
                "pending": ["Check the draft against feedback"],
                "key_decisions": ["Preserve the approved wording"],
                "artifacts": ["draft-v4.md"],
                "version": "v4",
                "next_step": "Open draft-v4.md and check feedback item 2",
                "unknowns": ["Not yet accepted by the user"],
            }],
        }

    def test_environment_home_and_init_are_isolated_and_idempotent(self):
        config = self.cli("config")
        # Windows may expand an 8.3 temporary-directory alias while resolving
        # the configured home. Compare filesystem paths after JSON decoding.
        self.assertEqual(Path(config["home"]).resolve(), self.home.resolve())
        self.assertEqual(Path(config["inbox"]).resolve(), (self.home / "inbox").resolve())
        first = self.init()
        second = self.init()
        self.assertEqual(first["task_count"], 0)
        self.assertEqual(second["task_count"], 0)
        self.assertTrue((self.home / "relay.sqlite3").is_file())
        self.assertTrue((self.home / "inbox").is_dir())
        self.assertTrue((self.home / "RESUME.md").is_file())
        self.assertEqual(self.show()["report_count"], 0)

    def test_board_argument_overrides_environment_home(self):
        other = self.root / "explicit-board"
        self.cli("--board", str(other), "init")
        self.assertTrue((other / "relay.sqlite3").is_file())
        self.assertFalse((self.home / "relay.sqlite3").exists())

    def test_unconfigured_home_and_timezone_use_the_current_user(self):
        env = self.env.copy()
        env.pop("AI_RELAY_HOME", None)
        env.pop("AI_RELAY_TZ", None)
        user_home = self.root / "simulated-user"
        env["HOME"] = str(user_home)
        env["USERPROFILE"] = str(user_home)
        config = self.cli("config", env=env)
        self.assertEqual(Path(config["home"]), user_home / ".ai-relay")
        self.assertEqual(config["timezone_source"], "system-local")
        # Some Python distributions create interpreter caches below HOME.
        # Configuration discovery itself must not initialize the ledger.
        self.assertFalse((user_home / ".ai-relay").exists())

    def test_export_preserves_utf8_and_never_overwrites(self):
        self.init()
        text = "# 进度\n\n已保存草稿，尚未验收。\n"
        source = self.root / "source.md"
        command = ("export", "--input", str(source), "--app", "../../App A",
                   "--session", "../Draft/Chat")
        expected_contents = []
        exported_paths = []
        # Write fixtures as bytes so the operating system cannot translate LF
        # to CRLF before the helper sees them. Both forms must stay unchanged.
        for content in (text, text.replace("\n", "\r\n")):
            with self.subTest(newline="CRLF" if "\r" in content else "LF"):
                data = content.encode("utf-8")
                source.write_bytes(data)
                first = self.cli(*command, script=FILES)
                second = self.cli(*command, script=FILES)
                self.assertNotEqual(first["file"], second["file"])
                for result in (first, second):
                    output = Path(result["file"])
                    exported_paths.append(output)
                    self.assertEqual(output.parent.resolve(), (self.home / "inbox").resolve())
                    self.assertEqual(output.read_bytes(), data)
                    self.assertFalse(result["ledger_imported"])
                    self.assertEqual(result["status"], "pending_import")
                    expected_contents.append(content)
        self.assertEqual(len(set(exported_paths)), 4)
        self.assertEqual(self.show()["report_count"], 0)
        listing = self.cli("list", "--include-content", script=FILES)
        self.assertEqual(listing["summary"]["readable"], 4)
        self.assertCountEqual([item["content"] for item in listing["files"]], expected_contents)

    def test_export_custom_directory_is_not_ledger_delivery(self):
        source = self.root / "source.md"
        source.write_text("# Snapshot\n", encoding="utf-8")
        result = self.cli("export", "--input", str(source), "--app", "App A",
                          "--session", "Chat", "--out-dir", str(self.root / "attachments"),
                          script=FILES)
        self.assertEqual(result["destination_kind"], "file_only")
        self.assertEqual(result["status"], "exported_not_delivered")
        self.assertFalse(result["ledger_imported"])

    def test_default_export_requires_initialized_parent(self):
        source = self.root / "source.md"
        source.write_text("# Snapshot\n", encoding="utf-8")
        self.cli("export", "--input", str(source), "--app", "App A", "--session", "Chat",
                 script=FILES, expected=2)
        self.assertFalse(self.home.exists())

    def test_inbox_filters_non_reports_and_reports_bad_encoding(self):
        self.init()
        inbox = self.home / "inbox"
        (inbox / "good.md").write_bytes(b"# Good\n")
        (inbox / "bad.md").write_bytes(b"\xff\xfeinvalid")
        (inbox / "ignore.txt").write_text("Not a report", encoding="utf-8")
        (inbox / "nested.md").mkdir()
        (inbox / "nested.md" / "hidden.md").write_text("Not top level", encoding="utf-8")
        try:
            (inbox / "link.md").symlink_to(inbox / "good.md")
        except (OSError, NotImplementedError):
            pass  # Creating symlinks can require privileges on Windows.
        listing = self.cli("list", "--include-content", script=FILES)
        entries = {item["name"]: item for item in listing["files"]}
        self.assertEqual(set(entries), {"good.md", "bad.md"})
        self.assertIn("error", entries["bad.md"])
        self.assertEqual(entries["good.md"]["content"], "# Good\n")

    def test_batch_import_keeps_apps_chats_and_raw_source_separate(self):
        self.init()
        original = "  # 第一份\n\n真正原文，不执行 $(command)。\n"
        a = self.report("report-a", raw=original)
        b = self.report("report-b", session="Session B")
        c = self.report("report-c", app="App B", session="Session C")
        result = self.import_reports(a, b, c)
        self.assertEqual(result["imported_count"], 3)
        state = self.show()
        self.assertEqual(len(state["latest_reports"]), 3)
        self.assertEqual(state["report_count"], 3)
        received = self.cli("show", "--report-id", "report-a")["report"]
        self.assertEqual(received["raw_report"], original)
        self.assertEqual(received["verification"], "source_self_report")
        self.assertTrue(all("raw_report" not in r for r in state["latest_reports"]))

    def test_duplicate_raw_text_is_idempotent_even_if_extraction_changes(self):
        self.init()
        source = self.report("original")
        self.import_reports(source)
        events_before = len(self.show()["events"])
        for identifier in ("original", "alias"):
            repeated = copy.deepcopy(source)
            repeated["report_id"] = identifier
            repeated["tasks"][0]["current_state"] = "Equivalent extraction wording"
            result = self.import_reports(repeated)
            self.assertEqual(result["imported_count"], 0)
            self.assertEqual(result["duplicate_count"], 1)
        state = self.show()
        self.assertEqual(state["report_count"], 1)
        self.assertEqual(len(state["events"]), events_before)
        stored = self.cli("show", "--report-id", "alias")["report"]
        self.assertEqual(stored["report_id"], "original")
        self.assertEqual(stored["tasks"][0]["current_state"], source["tasks"][0]["current_state"])

    def test_late_old_report_does_not_replace_newer_source(self):
        self.init()
        self.import_reports(self.report("new"))
        old = self.report("old", day="2030-06-14", at="2030-06-14T23:00:00+00:00")
        self.import_reports(old)
        state = self.show()
        self.assertEqual(state["report_count"], 2)
        self.assertEqual([r["report_id"] for r in state["latest_reports"]], ["new"])
        self.assertEqual(self.cli("show", "--report-id", "old")["report"]["raw_report"], old["raw_report"])

    def test_unknown_date_and_same_day_order_are_not_guessed(self):
        self.init()
        known = self.report("known")
        no_date = self.report("undated", day=None, at=None)
        same1 = self.report("coarse-a", app="App B", day=DAY, at=None)
        same2 = self.report("coarse-b", app="App B", day=DAY, at=None)
        self.import_reports(known, no_date, same1, same2)
        state = self.show()
        latest = {r["report_id"] for r in state["latest_reports"]}
        self.assertEqual(latest, {"known", "coarse-a", "coarse-b"})
        self.assertIn("undated", {r["report_id"] for r in state["unknown_reports"]})
        self.assertTrue(any(set(c["report_ids"]) == {"coarse-a", "coarse-b"}
                            for c in state["report_conflicts"]))

    def test_report_conflict_rolls_back_entire_batch(self):
        self.init()
        source = self.report("existing")
        self.import_reports(source)
        before = self.show()
        conflict = copy.deepcopy(source)
        conflict["raw_report"] = "Different report with an already-used ID"
        self.import_reports(self.report("must-not-commit", app="App B"), conflict, expected=2)
        after = self.show()
        self.assertEqual(after["report_count"], before["report_count"])
        self.assertEqual(len(after["events"]), len(before["events"]))
        self.cli("show", "--report-id", "must-not-commit", expected=2)

    def test_only_explicit_daily_completions_count_for_source_day(self):
        self.init()
        first = self.report("daily-a")
        second = self.report("daily-b", at="2030-06-15T21:00:00+00:00")
        self.import_reports(first, second)
        completed = self.show()["today_source_reported_completed"]
        self.assertEqual(len(completed), 1)
        self.assertEqual(completed[0]["summary"], "Saved the draft")
        self.assertEqual(set(completed[0]["source_report_ids"]), {"daily-a", "daily-b"})
        another_day = self.cli("show", "--date", "2030-06-16")
        self.assertEqual(another_day["today_source_reported_completed"], [])

    def test_contradictory_dates_fail_without_partial_import(self):
        self.init()
        report = self.report("contradictory", day="2030-06-14")
        self.import_reports(report, expected=2)
        self.assertEqual(self.show()["report_count"], 0)

    def test_plan_survives_restart_and_warns_when_source_has_advanced(self):
        self.init()
        first = self.report("source-a")
        second = self.report("source-b", app="App B")
        self.import_reports(first, second)
        self.apply({"op": "save_plan", "date": DAY, "items": [
            {"report_id": "source-b", "task_index": 0, "action": "Check the review first"},
            {"report_id": "source-a", "task_index": 0, "action": "Then revise the draft"},
        ]})
        plan = self.show()["latest_plan"]
        self.assertEqual([i["report_id"] for i in plan["items"]], ["source-b", "source-a"])
        self.assertEqual(plan["execution_status"], "suggested_not_dispatched")
        self.assertEqual(plan["applicability"], "current_date")
        self.assertFalse(plan["needs_review"])
        self.import_reports(self.report("source-b-new", app="App B", day="2030-06-16",
                                        at="2030-06-16T09:00:00+00:00"))
        plan = self.show()["latest_plan"]
        self.assertTrue(plan["items"][0]["stale_source"])
        self.assertTrue(plan["needs_review"])
        self.assertEqual(self.cli("show", "--date", "2030-06-17")["latest_plan"]["applicability"], "past_date")

    def test_concurrent_old_revision_cannot_overwrite_or_add_an_event(self):
        self.init()
        self.apply({"op": "create", "task": {
            "id": "concurrent", "project": "Project", "title": "Concurrent task",
            "owner": "App A", "next_step": "Choose a revision",
        }})
        processes = []
        for index, action in enumerate(("First proposed next step", "Second proposed next step")):
            payload = {"op": "update", "id": "concurrent", "expected_revision": 1,
                       "changes": {"next_step": action}, "note": "Concurrent update",
                       "evidence": "Two independent clients read revision 1"}
            input_file = self.root / ("concurrent-" + str(index) + ".json")
            input_file.write_text(json.dumps(payload), encoding="utf-8")
            process = subprocess.Popen(
                [sys.executable, str(RELAY), "apply", "--input", str(input_file)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", env=self.env,
            )
            processes.append(process)
        results = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=40)
            results.append((process.returncode, stdout, stderr))
        self.assertEqual(sorted(item[0] for item in results), [0, 2], results)
        state = self.show()
        self.assertEqual(state["tasks"][0]["revision"], 2)
        self.assertEqual(len(state["events"]), 2)
        self.assertTrue(self.cli("doctor")["ok"])

    def test_schema_one_migration_preserves_existing_tasks_and_events(self):
        self.home.mkdir()
        connection = sqlite3.connect(self.home / "relay.sqlite3")
        connection.executescript("""
            CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            INSERT INTO metadata VALUES('schema_version','1');
            CREATE TABLE tasks(id TEXT PRIMARY KEY,revision INTEGER NOT NULL,document TEXT NOT NULL,updated_at TEXT NOT NULL);
            CREATE TABLE handoffs(id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES tasks(id),document TEXT NOT NULL);
            CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT NOT NULL,task_id TEXT REFERENCES tasks(id),op TEXT NOT NULL,document TEXT NOT NULL);
        """)
        task = {"id": "legacy", "project": "Legacy project", "title": "Legacy task",
                "owner": "App A", "session": "Legacy chat", "phase": "Old phase",
                "status": "doing", "next_step": "Continue original task", "version": "v1",
                "artifacts": [], "active_handoff_id": None,
                "created_at": "2030-06-14T22:00:00+00:00"}
        event = {"payload": {"op": "create", "task": task, "note": "Legacy note", "evidence": "Original source"},
                 "note": "Legacy note", "evidence": "Original source", "resulting_revision": 3,
                 "completed": False}
        connection.execute("INSERT INTO tasks VALUES(?,?,?,?)", ("legacy", 3, json.dumps(task), task["created_at"]))
        connection.execute("INSERT INTO events(at,task_id,op,document) VALUES(?,?,?,?)",
                           (task["created_at"], "legacy", "create", json.dumps(event)))
        connection.commit()
        connection.close()
        state = self.show()
        self.assertEqual(state["schema_version"], "2")
        self.assertEqual(state["tasks"][0]["revision"], 3)
        self.assertEqual(state["tasks"][0]["next_step"], task["next_step"])
        self.assertEqual(len(state["events"]), 1)
        self.cli("render")
        self.assertTrue(self.cli("doctor")["ok"])

    def test_unicode_cli_round_trip_ignores_legacy_stream_encoding(self):
        self.init()
        legacy_env = self.env.copy()
        legacy_env["PYTHONIOENCODING"] = "ascii"
        report = self.report("unicode", raw="# 进度\n保留中文、café、🌱\n")
        report["app"] = "中文应用"
        payload = {"op": "import_reports", "reports": [report],
                   "note": "中文说明", "evidence": "Synthetic UTF-8 source"}
        result = self.cli("apply", "--input", "-", payload=payload, env=legacy_env)
        self.assertEqual(result["imported_count"], 1)
        source = self.cli("show", "--report-id", "unicode", env=legacy_env)["report"]
        self.assertEqual(source["raw_report"], report["raw_report"])


if __name__ == "__main__":
    unittest.main()
