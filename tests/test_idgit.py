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
            "include_untracked": False,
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
        self.assertFalse(parsed["include_untracked"])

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

                # Untracked config defaults to False and supports on/off/include/ignore
                for val, expected in (("on", True), ("off", False), ("include", True), ("ignore", False)):
                    rc_u = idgit.handle_config_command(["untracked", val])
                    self.assertEqual(rc_u, 0)
                    self.assertEqual(idgit.load_config()["include_untracked"], expected)

    def test_untracked_cli_flags_and_prompt_preservation(self) -> None:
        p1 = idgit.parse_cli_args(["-u", "commit", "all", "changes"], self.base_cfg())
        self.assertTrue(p1["include_untracked"])
        self.assertEqual(p1["prompt"], "commit all changes")

        p2 = idgit.parse_cli_args(["push", "with", "-u", "origin", "main"], self.base_cfg())
        self.assertFalse(p2["include_untracked"])
        self.assertEqual(p2["prompt"], "push with -u origin main")

        cfg_on = {**self.base_cfg(), "include_untracked": True}
        p3 = idgit.parse_cli_args(["commit", "changes", "--no-untracked"], cfg_on)
        self.assertFalse(p3["include_untracked"])

    def test_collect_git_context_untracked_ignore_vs_include(self) -> None:
        import subprocess

        with tempfile.TemporaryDirectory() as tmpdir:
            subprocess.run(["git", "init", "-b", "main"], cwd=tmpdir, check=True, capture_output=True)
            (Path(tmpdir) / "notes.txt").write_text("hello from notes\n", encoding="utf-8")
            (Path(tmpdir) / ".env.local").write_text("SUPER_SECRET_VAL=xyz987\n", encoding="utf-8")
            old_cwd = os.getcwd()
            try:
                os.chdir(tmpdir)
                ctx_ignored = idgit.collect_git_context(include_untracked=False)
                ctx_included = idgit.collect_git_context(include_untracked=True)
            finally:
                os.chdir(old_cwd)

            # Default (ignore): untracked filenames & contents are omitted
            self.assertNotIn("notes.txt", ctx_ignored)
            self.assertNotIn("hello from notes", ctx_ignored)
            self.assertIn("2 ignored", ctx_ignored)

            # Enabled (include): normal untracked files included, sensitive files still skipped in preview
            self.assertIn("notes.txt", ctx_included)
            self.assertIn("hello from notes", ctx_included)
            self.assertNotIn("xyz987", ctx_included)

    def test_rejects_non_git_input_with_exact_message(self) -> None:
        import io

        fake_plan = {
            "can_address_with_git": False,
            "commands": [],
            "explanation": "A pug is a breed of dog.",
            "destructive": False,
            "warning": "",
        }
        for flag in ([], ["-y"], ["-p"]):
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            # Simulate TTY for -p case when checking terminal output
            if flag == ["-p"]:
                stdout_buf.isatty = lambda: True  # type: ignore[attr-defined]
            with (
                mock.patch.object(idgit, "call_gemini", return_value=fake_plan),
                mock.patch("sys.stdout", stdout_buf),
                mock.patch("sys.stderr", stderr_buf),
            ):
                rc = idgit.main([*flag, "What", "is", "a", "pug"])
            self.assertEqual(rc, 1)
            self.assertEqual(stdout_buf.getvalue(), "Cannot be addressed with Git commands.\n")
            self.assertEqual(stderr_buf.getvalue(), "")

    def test_rejects_non_git_input_to_stderr_when_print_piped(self) -> None:
        import io

        fake_plan = {
            "can_address_with_git": False,
            "commands": [],
            "explanation": "Cannot be addressed with Git commands.",
            "destructive": False,
            "warning": "",
        }
        stdout_buf = io.StringIO()  # isatty() is False by default on StringIO
        stderr_buf = io.StringIO()
        with (
            mock.patch.object(idgit, "call_gemini", return_value=fake_plan),
            mock.patch("sys.stdout", stdout_buf),
            mock.patch("sys.stderr", stderr_buf),
        ):
            rc = idgit.main(["-p", "What is a pug"])
        self.assertEqual(rc, 1)
        self.assertEqual(stdout_buf.getvalue(), "")
        self.assertEqual(stderr_buf.getvalue(), "Cannot be addressed with Git commands.\n")

    def test_call_gemini_falls_back_on_generic_400(self) -> None:
        import io
        import json
        import urllib.error

        err_400 = urllib.error.HTTPError(
            url="https://example.com",
            code=400,
            msg="Bad Request",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error": {"code": 400, "message": "Request contains an invalid argument."}}'),
        )
        ok_resp = mock.MagicMock()
        ok_resp.__enter__.return_value.read.return_value = json.dumps(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "can_address_with_git": True,
                                            "commands": ["git log -1"],
                                            "explanation": "Show last commit.",
                                            "destructive": False,
                                            "warning": "",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }
        ).encode("utf-8")

        with mock.patch("urllib.request.urlopen", side_effect=[err_400, ok_resp]) as mocked_open:
            plan = idgit.call_gemini("show the last commit", None, "AQ.key", "gemini-3.5-flash-lite")
            self.assertEqual(mocked_open.call_count, 2)
            self.assertEqual(plan["commands"], ["git log -1"])

    def test_models_subcommand_vs_english_sentence(self) -> None:
        self.assertEqual(idgit.parse_cli_args(["models"], self.base_cfg())["action"], "models")
        self.assertEqual(idgit.parse_cli_args(["models", "--all"], self.base_cfg())["action"], "models")
        gen = idgit.parse_cli_args(["models", "folder", "should", "be", "staged"], self.base_cfg())
        self.assertEqual(gen["action"], "generate")


if __name__ == "__main__":
    unittest.main()
