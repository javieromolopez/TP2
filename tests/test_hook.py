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
    assert "ask_before_save.py" in entry["hooks"][0]["command"]


def test_the_hook_command_needs_no_shell_variable():
    """Claude Code on Windows ran the command without expanding $CLAUDE_PROJECT_DIR, so the hook failed
    (CHECKS.md, Claude Code on December 6). Hooks run from the project folder, so a relative path works
    in every shell."""
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert "$" not in command and "%" not in command
    assert command.split()[-1].replace("\\", "/") == ".claude/hooks/ask_before_save.py"
