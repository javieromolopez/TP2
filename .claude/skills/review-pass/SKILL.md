---
name: review-pass
description: Review the current branch's pull request against REVIEW.md and report findings by pass, without changing anything. Use when asked to review a branch or PR, do the review pass, or check a change before merging.
argument-hint: "[branch, default: the current one]"
allowed-tools: Bash(git diff *), Bash(git log *), Bash(git show *), Bash(git worktree *), Bash(gh pr view *), Bash(python -m pytest *), Read, Grep, Glob, Agent
---

# Review pass

Review the branch named in `$ARGUMENTS`, or the current branch if none is named, against its pull request's base: `gh pr view <branch> --json baseRefName` (`main` if it has no pull request). A stacked branch is reviewed against the branch below it, so the review sees only its own commits.

1. Start a **separate reviewing agent** (the Agent tool, a fresh general-purpose agent) and give it only: the branch name, the path of this repository, and steps 2 to 6 below. Do not give it your own opinion of the change or the conversation that produced it. A reviewer that knows what the author meant reads the code the author meant, not the code that is there.
2. The reviewer reads `REVIEW.md`, `CLAUDE.md` and `spec.md` **as they are on the branch** (`git show <branch>:<file>`), then the diff: `git diff origin/<base>...<branch>`.
3. It checks the commit order with `git log --oneline origin/<base>..<branch>`: each test file that came with new behavior must appear in a commit before the code that makes it pass, with the commit message saying "failing".
4. It runs the tests in a temporary worktree, never in the working copy: `git worktree add ../review-tmp <branch>`, then `python -m pytest -q` there, then `git worktree remove ../review-tmp --force`.
5. It compares every changed behavior with `spec.md`, line by line: return shapes, ranges, error results versus normal results. A spec change that is not marked *Amended <date>* with its reason is a Pass 1 finding.
6. It reports one finding per line, in REVIEW.md's format: the pass (1 to 4), file and line, what is wrong, what to do instead. It ends with one line: **merge** or **do not merge** (any Pass 1 or Pass 2 finding means do not merge).
7. Show the person the report unchanged, then a one-line count: findings per pass.

## Rules

- Never edit, stage, commit, push, merge or approve anything, in the working copy or the worktree. The review reports; a person decides and the author fixes.
- Never review with the context of the agent that wrote the change: always a fresh agent with only the brief in step 1.
- A test that was deleted, skipped, or weakened to pass is a Pass 1 finding, even if the change looks right.
- Never print, quote or search for the value of a key, token or `.env` file. A secret in the diff is reported by file and line only.
- If the tests cannot run (no virtual environment, the worktree fails), say so in the report. Do not report the tests as passing.
