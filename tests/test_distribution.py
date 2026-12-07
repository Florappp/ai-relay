"""Verify install and package behavior without touching installed AI apps."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "ai-relay"
INSTALLER = ROOT / "tools" / "install.py"
PACKAGER = ROOT / "tools" / "package.py"


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ai-relay-dist-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = os.environ.copy()
        self.env["AI_RELAY_HOME"] = str(self.root / "never-used-ledger")
        self.env["PYTHONIOENCODING"] = "utf-8"

    def command(self, script, *args, expected=0, env=None):
        process = subprocess.run([sys.executable, str(script), *args], capture_output=True,
                                 text=True, encoding="utf-8", timeout=30, env=env or self.env)
        if expected == 0:
            self.assertEqual(process.returncode, 0, process.stderr or process.stdout)
        else:
            self.assertNotEqual(process.returncode, 0, process.stdout)
        try:
            return json.loads(process.stdout if process.returncode == 0 else process.stderr)
        except json.JSONDecodeError:
            self.fail("Tool did not return JSON: " + process.stdout + process.stderr)

    def minimal_source(self):
        source = self.root / "source" / "ai-relay"
        source.mkdir(parents=True)
        (source / "SKILL.md").write_text(
            "---\nname: ai-relay\ndescription: Synthetic packaging fixture.\n---\n\n# Fixture\n",
            encoding="utf-8")
        (source / "scripts").mkdir()
        (source / "scripts" / "fixture.py").write_text("print('fixture')\n", encoding="utf-8")
        return source

    def test_install_dry_run_does_not_create_destination(self):
        destination = self.root / "new-parent" / "ai-relay"
        result = self.command(INSTALLER, "--dest", str(destination), "--dry-run")
        self.assertTrue(result["dry_run"])
        self.assertEqual(Path(result["destination"]), destination)
        self.assertFalse(destination.parent.exists())

    def test_existing_skill_is_preserved_until_explicit_replacement(self):
        destination = self.root / "skills" / "ai-relay"
        result = self.command(INSTALLER, "--dest", str(destination))
        self.assertEqual(result["action"], "install")
        self.assertEqual((destination / "SKILL.md").read_bytes(), (SKILL / "SKILL.md").read_bytes())
        self.assertEqual((destination / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
        marker = destination / "local-note.txt"
        marker.write_text("Existing local customization", encoding="utf-8")
        self.command(INSTALLER, "--dest", str(destination), expected=2)
        self.assertEqual(marker.read_text(encoding="utf-8"), "Existing local customization")
        replacement = self.command(INSTALLER, "--dest", str(destination), "--replace")
        backup = Path(replacement["backup"])
        self.assertTrue(backup.is_dir())
        self.assertEqual((backup / "local-note.txt").read_text(encoding="utf-8"), "Existing local customization")
        self.assertFalse(marker.exists())
        self.assertTrue((destination / "scripts" / "relay.py").is_file())
        self.assertTrue((destination / "scripts" / "relay_common.py").is_file())

    def test_installer_rejects_ambiguous_destination(self):
        target = self.root / "unrelated-home"
        self.command(INSTALLER, "--dest", str(target), expected=2)
        self.assertFalse(target.exists())

    def test_unicode_paths_work_with_legacy_output_encoding(self):
        env = self.env.copy()
        env["PYTHONIOENCODING"] = "ascii"
        destination = self.root / "技能安装" / "ai-relay"
        result = self.command(INSTALLER, "--dest", str(destination), "--dry-run", env=env)
        self.assertEqual(Path(result["destination"]), destination)
        self.assertFalse(destination.exists())
        output = self.root / "分发包" / "ai-relay.zip"
        package = self.command(PACKAGER, "--output", str(output), env=env)
        self.assertEqual(Path(package["package"]), output)
        self.assertTrue(output.is_file())

    def test_package_is_deterministic_and_contains_only_installable_payload(self):
        first = self.command(PACKAGER, "--output", str(self.root / "first.zip"))
        second = self.command(PACKAGER, "--output", str(self.root / "second.zip"))
        a, b = Path(first["package"]), Path(second["package"])
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertEqual(hashlib.sha256(a.read_bytes()).hexdigest(), first["sha256"])
        with zipfile.ZipFile(a) as archive:
            names = archive.namelist()
            self.assertIn("ai-relay/SKILL.md", names)
            self.assertIn("ai-relay/LICENSE", names)
            self.assertIn("ai-relay/scripts/relay_common.py", names)
            self.assertTrue(all(name.startswith("ai-relay/") for name in names))
            self.assertFalse(any("__pycache__" in name or name.endswith((".sqlite3", ".db", ".pyc")) for name in names))
            for name in names:
                content = archive.read(name).decode("utf-8")
                self.assertNotIn("/" + "Users/", content)
        self.assertFalse(Path(self.env["AI_RELAY_HOME"]).exists())

    def test_packager_refuses_a_database_even_if_it_is_inside_the_skill(self):
        source = self.minimal_source()
        (source / "relay.sqlite3").write_bytes(b"Synthetic database marker")
        self.command(PACKAGER, "--source", str(source), "--output", str(self.root / "bad.zip"), expected=2)
        self.assertFalse((self.root / "bad.zip").exists())

    def test_packager_refuses_personal_paths_in_shipped_templates(self):
        source = self.minimal_source()
        references = source / "references"
        references.mkdir()
        personal_path = "/" + "Users/fixture-person/private-project/report.md"
        (references / "report.md").write_text("Use " + personal_path, encoding="utf-8")
        self.command(PACKAGER, "--source", str(source), "--output", str(self.root / "bad.zip"), expected=2)
        self.assertFalse((self.root / "bad.zip").exists())


if __name__ == "__main__":
    unittest.main()
