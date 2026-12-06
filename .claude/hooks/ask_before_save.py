"""Claude Code PreToolUse hook (spec behavior 17): always ask a person before save_result.

Claude Code sends the tool call as JSON on stdin. For save_result, from the local server (`course`)
or the deployed one (`course-remote`), this answers `ask`, so the permission prompt appears even if
someone has allow-listed every tool. For anything else it prints nothing and Claude Code decides.
Even after a yes, the server only records a pending request; `python confirm.py` finishes it.
"""
import json
import re
import sys

SAVE = re.compile(r"mcp__course(-remote)?__save_result")

event = json.load(sys.stdin)
if SAVE.fullmatch(event.get("tool_name", "")):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": ("save_result asks to save this quiz to the progress log. Even if you "
                                     "allow it, nothing is saved until you run python confirm.py."),
    }}))
