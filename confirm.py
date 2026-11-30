"""The other half of the gate: a person, not the model, decides what reaches the progress log.

    python confirm.py

`save_result` in server.py only appends a request to pending.jsonl, because the server cannot see
the student to ask. This script shows each pending request and appends it to progress.jsonl only
on "y". Every answered request leaves the pending file; "n" discards it. The server never runs this.
"""
import json

from server import log_path, pending_path


def main(ask=input, out=print) -> None:
    pending = pending_path()
    lines = pending.read_text(encoding="utf-8").splitlines() if pending.exists() else []
    requests = [json.loads(line) for line in lines if line.strip()]
    if not requests:
        out("Nothing pending.")
        return
    for r in requests:
        missed = ", ".join(r["missed"]) or "none"
        answer = ask(f"Save {r['topic']}: {r['score']} of {r['total']} (missed {missed}) "
                     f"to your progress log? (y/n) ").strip().lower()
        if answer == "y":
            with open(log_path(), "a", encoding="utf-8") as f:
                f.write(json.dumps(r) + "\n")
            out(f"Saved {r['id']}.")
        else:
            out(f"Discarded {r['id']}; nothing saved.")
    pending.write_text("", encoding="utf-8")


if __name__ == "__main__":
    main()
