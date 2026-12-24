#!/usr/bin/env python3
"""Unit tests for the stdlib validator and JSONC/YAML helpers.

Run from the repo root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_config as vc  # noqa: E402


class JsoncTests(unittest.TestCase):
    def parse(self, text: str):
        return json.loads(vc.strip_jsonc(text))

    def test_line_and_block_comments(self) -> None:
        data = self.parse(
            '{\n  // line\n  "a": 1, /* block */\n  "url": "https://opencode.ai/config.json"\n}\n'
        )
        self.assertEqual(data["a"], 1)
        self.assertEqual(data["url"], "https://opencode.ai/config.json")

    def test_trailing_comma_before_closing_brace(self) -> None:
        self.assertEqual(self.parse('{"a": 1,}'), {"a": 1})

    def test_trailing_comma_followed_by_line_comment(self) -> None:
        self.assertEqual(self.parse('{\n  "a": 1, // keep\n}\n'), {"a": 1})

    def test_trailing_comma_followed_by_block_comment(self) -> None:
        self.assertEqual(self.parse('{\n  "a": 1, /* keep */\n}\n'), {"a": 1})

    def test_escaped_quote_in_string(self) -> None:
        self.assertEqual(self.parse('{"a": "say \\"hi\\"",}'), {"a": 'say "hi"'})

    def test_shipped_examples_parse(self) -> None:
        v1 = self.parse((ROOT / "examples" / "opencode.jsonc").read_text(encoding="utf-8"))
        v2 = self.parse((ROOT / "examples" / "opencode.v2.jsonc").read_text(encoding="utf-8"))
        self.assertEqual(v1["default_agent"], "auto-edit")
        self.assertTrue(v1["agent"]["build"]["disable"])
        self.assertEqual(v2["default_agent"], "auto-edit")
        self.assertTrue(v2["agents"]["build"]["disabled"])


class FrontmatterTests(unittest.TestCase):
    def test_shipped_modes_parse(self) -> None:
        for name in ("read-only.md", "auto-edit.md", "full-auto.md"):
            data, body = vc.parse_frontmatter(ROOT / "agent" / name)
            self.assertEqual(data["mode"], "primary")
            self.assertEqual(data["permission"]["question"], "allow")
            self.assertTrue(body)

    def test_hardened_preset_parses(self) -> None:
        data, _body = vc.parse_frontmatter(ROOT / "presets" / "hardened-full-auto.md")
        self.assertEqual(data["permission"]["bash"]["rm -rf*"], "deny")

    def test_rejects_missing_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.md"
            path.write_text("no frontmatter\n", encoding="utf-8")
            with self.assertRaises(vc.YamlError):
                vc.parse_frontmatter(path)

    def test_rejects_tab_indentation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tabs.md"
            path.write_text("---\ndescription: x\nmode: primary\npermission:\n\tbash: deny\n---\nbody\n", encoding="utf-8")
            with self.assertRaises(vc.YamlError):
                vc.parse_frontmatter(path)


class PermissionCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        vc.errors.clear()
        vc.warnings.clear()

    def test_unknown_key_is_an_error(self) -> None:
        vc.check_permission(ROOT / "agent" / "auto-edit.md", {"shell": "allow"})
        self.assertTrue(any("unknown permission key" in msg for _p, _l, msg in vc.errors))

    def test_invalid_action_is_an_error(self) -> None:
        vc.check_permission(ROOT / "agent" / "auto-edit.md", {"bash": "maybe"})
        self.assertTrue(any("allow/ask/deny" in msg for _p, _l, msg in vc.errors))

    def test_repo_validator_passes(self) -> None:
        self.assertEqual(vc.main(), 0)


if __name__ == "__main__":
    unittest.main()
