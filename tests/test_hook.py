"""The Claude Code hook (spec behavior 17): `ask` for save_result from either registration of the
server, nothing for any other tool. Runs the hook as Claude Code does: JSON on stdin, JSON on stdout.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "ask_before_save.py"


def hook(tool_name):
    event = {"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": {"topic": "Week 8"}}
    done = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                          text=True, timeout=10)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else None


@pytest.mark.parametrize("name", ["mcp__course__save_result", "mcp__course-remote__save_result"])
def test_a_save_always_asks_the_person(name):
    out = hook(name)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse" and out["permissionDecision"] == "ask"
    assert "confirm.py" in out["permissionDecisionReason"]


@pytest.mark.parametrize("name", ["mcp__course__read_page", "mcp__course__grade_answer", "Bash"])
def test_any_other_tool_is_left_to_claude_code(name):
    assert hook(name) is None


def test_settings_register_the_hook_for_both_servers():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entry = settings["hooks"]["PreToolUse"][0]
    import re
    assert re.fullmatch(entry["matcher"], "mcp__course__save_result")
    assert re.fullmatch(entry["matcher"], "mcp__course-remote__save_result")
    assert not re.fullmatch(entry["matcher"], "mcp__course__read_page")
    hook = entry["hooks"][0]
    assert "ask_before_save.py" in " ".join([hook["command"], *hook.get("args", [])])


def test_the_hook_runs_the_program_with_no_shell_in_between():
    """In a real session Git Bash was not found, so Claude Code ran the hook's command line in PowerShell,
    which read $CLAUDE_PROJECT_DIR as an unset PowerShell variable (CHECKS.md, Claude Code on December 6).
    Its own warning names the fix: the program in "command" and its arguments in "args", so no shell
    parses the line. The path is relative to the project folder, where Claude Code runs hooks."""
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]
    assert hook["command"] == "python"
    assert hook["args"] == [".claude/hooks/ask_before_save.py"]
