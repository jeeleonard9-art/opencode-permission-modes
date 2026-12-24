#!/usr/bin/env python3
"""Install / reinstall / uninstall safety tests for the bash scripts.

These exercise backup preservation, config-file non-overwrite, and restore.
PowerShell equivalents run in CI on Windows.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASH = shutil.which("bash")


def run_install(config_dir: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["OPENCODE_CONFIG_DIR"] = str(config_dir)
    return subprocess.run(
        [BASH, str(ROOT / "install.sh")],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def run_uninstall(config_dir: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["OPENCODE_CONFIG_DIR"] = str(config_dir)
    return subprocess.run(
        [BASH, str(ROOT / "uninstall.sh"), "--yes"],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


@unittest.skipUnless(BASH, "bash is required for install.sh tests")
class InstallRoundTripTests(unittest.TestCase):
    def test_fresh_install_creates_example_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            run_install(cfg)
            self.assertTrue((cfg / "agent" / "read-only.md").is_file())
            self.assertTrue((cfg / "agent" / "auto-edit.md").is_file())
            self.assertTrue((cfg / "agent" / "full-auto.md").is_file())
            self.assertTrue((cfg / "opencode.jsonc").is_file())
            self.assertTrue((cfg / ".opencode-permission-modes.manifest").is_file())
            run_uninstall(cfg)
            self.assertFalse((cfg / "agent" / "auto-edit.md").exists())
            self.assertFalse((cfg / ".opencode-permission-modes.manifest").exists())
            self.assertTrue((cfg / "opencode.jsonc").is_file())

    def test_existing_json_is_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            original = '{"keep": true}\n'
            (cfg / "opencode.json").write_text(original, encoding="utf-8")
            run_install(cfg)
            self.assertEqual((cfg / "opencode.json").read_text(encoding="utf-8"), original)
            self.assertFalse((cfg / "opencode.jsonc").exists())

    def test_existing_jsonc_is_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            original = '{ /* keep */ "keep": true }\n'
            (cfg / "opencode.jsonc").write_text(original, encoding="utf-8")
            run_install(cfg)
            self.assertEqual((cfg / "opencode.jsonc").read_text(encoding="utf-8"), original)

    def test_reinstall_preserves_original_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            agent = cfg / "agent"
            agent.mkdir()
            (agent / "read-only.md").write_text("ORIGINAL-USER-FILE\n", encoding="utf-8")
            run_install(cfg)
            manifest = (cfg / ".opencode-permission-modes.manifest").read_text(encoding="utf-8")
            first_backup = [
                line.split("\t", 1)[1]
                for line in manifest.splitlines()
                if line.startswith("read-only.md\t")
            ][0]
            self.assertTrue(first_backup)
            self.assertEqual((agent / first_backup).read_text(encoding="utf-8"), "ORIGINAL-USER-FILE\n")

            run_install(cfg)
            manifest2 = (cfg / ".opencode-permission-modes.manifest").read_text(encoding="utf-8")
            second_backup = [
                line.split("\t", 1)[1]
                for line in manifest2.splitlines()
                if line.startswith("read-only.md\t")
            ][0]
            self.assertEqual(second_backup, first_backup)

            run_uninstall(cfg)
            self.assertEqual((agent / "read-only.md").read_text(encoding="utf-8"), "ORIGINAL-USER-FILE\n")

    def test_upgrade_keeps_original_restore_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            agent = cfg / "agent"
            agent.mkdir()
            (agent / "read-only.md").write_text("ORIGINAL-USER-FILE\n", encoding="utf-8")
            run_install(cfg)
            # Pretend the installed file was replaced by an older shipped version
            # or a local edit, then reinstall the current files.
            time.sleep(1)
            (agent / "read-only.md").write_text("previous-shipped-or-user-edit\n", encoding="utf-8")
            run_install(cfg)
            manifest = (cfg / ".opencode-permission-modes.manifest").read_text(encoding="utf-8")
            backup_name = [
                line.split("\t", 1)[1]
                for line in manifest.splitlines()
                if line.startswith("read-only.md\t")
            ][0]
            self.assertEqual((agent / backup_name).read_text(encoding="utf-8"), "ORIGINAL-USER-FILE\n")
            extras = list(agent.glob("read-only.md*.bak"))
            self.assertGreaterEqual(len(extras), 2)
            run_uninstall(cfg)
            self.assertEqual((agent / "read-only.md").read_text(encoding="utf-8"), "ORIGINAL-USER-FILE\n")

    def test_config_dir_with_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "dir with spaces"
            cfg.mkdir()
            run_install(cfg)
            self.assertTrue((cfg / "agent" / "full-auto.md").is_file())


if __name__ == "__main__":
    unittest.main()
