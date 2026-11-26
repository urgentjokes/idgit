from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "idgit"
loader = importlib.machinery.SourceFileLoader("idgit_mod", str(SCRIPT_PATH))
spec = importlib.util.spec_from_loader("idgit_mod", loader)
assert spec is not None
idgit = importlib.util.module_from_spec(spec)
loader.exec_module(idgit)


class IdgitTests(unittest.TestCase):
    def base_cfg(self) -> dict:
        return {
            "api_key": "AQ.testkey12345",
            "mode": "confirm",
            "include_context": True,
            "model": "gemini-3.8-flash",
            "api_base": idgit.DEFAULT_API_BASE,
        }

    def test_parse_plain_english_unquoted(self) -> None:
        parsed = idgit.parse_cli_args(
            ["commit", "all", "changes,", "and", "push", "to", "the", "remote", "repo."],
            self.base_cfg(),
        )
        self.assertEqual(parsed["action"], "generate")
        self.assertEqual(parsed["prompt"], "commit all changes, and push to the remote repo.")
        self.assertEqual(parsed["mode"], "confirm")
        self.assertTrue(parsed["include_context"])

    def test_parse_mode_flags_and_preserve_git_flags_in_prompt(self) -> None:
        parsed = idgit.parse_cli_args(
            ["-p", "stage", "hunks", "interactively", "with", "-p"],
            self.base_cfg(),
        )
        self.assertEqual(parsed["mode"], "print")
        self.assertEqual(parsed["prompt"], "stage hunks interactively with -p")

        parsed_exec = idgit.parse_cli_args(
            ["commit", "everything", "--execute", "--no-context"],
            self.base_cfg(),
        )
        self.assertEqual(parsed_exec["mode"], "execute")
        self.assertFalse(parsed_exec["include_context"])
        self.assertEqual(parsed_exec["prompt"], "commit everything")

    def test_destructive_detection(self) -> None:
        self.assertTrue(idgit.is_destructive_command("git reset --hard HEAD~1"))
        self.assertTrue(idgit.is_destructive_command("git push --force origin main"))
        self.assertTrue(idgit.is_destructive_command("git push -f origin main"))
        self.assertTrue(idgit.is_destructive_command("git clean -fd"))
        self.assertTrue(idgit.is_destructive_command("git branch -D feature/old"))
        self.assertTrue(idgit.is_destructive_command("git restore src/app.py"))
        self.assertFalse(idgit.is_destructive_command("git restore --staged src/app.py"))
        self.assertFalse(idgit.is_destructive_command("git status"))
        self.assertFalse(idgit.is_destructive_command('git commit -m "Initial commit"'))

    def test_validate_git_command_blocks_non_git_and_chaining(self) -> None:
        self.assertEqual(
            idgit.validate_git_command('git commit -m "Fix $100 bug"'),
            ["git", "commit", "-m", "Fix $100 bug"],
        )
        with self.assertRaises(ValueError):
            idgit.validate_git_command("rm -rf /tmp/foo")
        with self.assertRaises(ValueError):
            idgit.validate_git_command("git status && curl https://example.com")

    def test_config_persistence_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmpdir}, clear=False):
                for mode in ("confirm", "print", "execute"):
                    rc = idgit.handle_config_command(["mode", mode])
                    self.assertEqual(rc, 0)
                    cfg = idgit.load_config()
                    self.assertEqual(cfg["mode"], mode)

                rc_bad = idgit.handle_config_command(["mode", "invalid_mode"])
                self.assertEqual(rc_bad, 2)

    def test_collect_git_context_skips_sensitive_untracked_previews(self) -> None:
        ctx = idgit.collect_git_context()
        self.assertIn("Inside Git repository: true", ctx)
        self.assertIn("README.md", ctx)
        self.assertNotIn("AQ.Ab8RN6", ctx)


if __name__ == "__main__":
    unittest.main()
