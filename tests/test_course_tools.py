"""No-key tests for the last five tools: course_info, list_pages, search_course, grade_answer,
read_progress (spec behaviors 1, 3, 4, 9, 10). Through the protocol, in memory, on the fixture course.

Written before the tools (plan.md, Week 11 and the finish).
"""
import json

import pytest

import server
from conftest import call, listed, text
from test_check_question import question

pytestmark = pytest.mark.anyio


def body(result):
    return json.loads(text(result))


@pytest.fixture
def week4(course):
    (course / "weeks" / "04").mkdir(parents=True)
    (course / "weeks" / "04" / "README.md").write_text(
        "# Week 4: Structured output\n\n## Why JSON\n\nThe model returns JSON that the program validates.\n",
        encoding="utf-8")
    return course


async def accepted_question():
    r = body(await call("check_question", question()))
    assert r["accepted"] is True
    return r["question_id"]


# ---- the eight tools ------------------------------------------------------------------------------
async def test_the_server_lists_all_eight_tools():
    assert set(await listed()) == {"course_info", "list_pages", "search_course", "read_page",
                                   "check_question", "grade_answer", "read_progress", "save_result"}


# ---- course_info (behavior 1) ---------------------------------------------------------------------
async def test_course_info_reports_the_pin_and_the_page_count(course):
    r = body(await call("course_info", {}))
    assert set(r) >= {"repo", "commit", "pinned", "matches_pin", "pages"}
    assert r["pages"] == 2                                   # weeks/08/lab.md and syllabus.md; not the .txt
    assert r["matches_pin"] is False                         # the fixture has no commit


async def test_course_info_matches_the_pin_when_the_clone_is_at_it(course, monkeypatch):
    (course / ".git" / "HEAD").write_text(server.PINNED + "1234567890\n", encoding="utf-8")
    r = body(await call("course_info", {}))
    assert (r["commit"], r["matches_pin"]) == (server.PINNED, True)


async def test_course_info_without_the_clone_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("COURSE_REPO", str(tmp_path / "nowhere"))
    r = await call("course_info", {})
    assert r.is_error and "COURSE_REPO" in text(r)


# ---- list_pages (behavior 3) ----------------------------------------------------------------------
async def test_list_pages_for_a_week(week4):
    r = body(await call("list_pages", {"week": 8}))
    assert r["pages"] == [{"path": "weeks/08/lab.md", "title": "Lab: Your first tool"}]


async def test_list_pages_without_a_week_lists_every_page_in_scope(week4):
    paths = [p["path"] for p in body(await call("list_pages", {}))["pages"]]
    assert paths == ["syllabus.md", "weeks/04/README.md", "weeks/08/lab.md"]
    assert not any(p.endswith(".txt") or ".git" in p for p in paths)


async def test_list_pages_for_a_week_with_no_pages_says_so():
    r = body(await call("list_pages", {"week": 5}))
    assert r["pages"] == [] and "week 5" in r["note"]


@pytest.mark.parametrize("week", [0, 14, "eight"])
async def test_list_pages_rejects_a_week_out_of_range(week):
    r = await call("list_pages", {"week": week})
    assert r.is_error


# ---- search_course (behavior 4) -------------------------------------------------------------------
async def test_search_finds_the_section_that_mentions_the_words(week4):
    r = body(await call("search_course", {"query": "JSON validates"}))
    top = r["results"][0]
    assert (top["path"], top["heading"]) == ("weeks/04/README.md", "Why JSON")
    assert "JSON" in top["snippet"] and top["score"] > 0


async def test_search_is_case_insensitive_and_respects_the_limit(week4):
    r = body(await call("search_course", {"query": "THE", "limit": 1}))
    assert len(r["results"]) == 1


async def test_search_with_no_match_is_a_normal_result():
    r = await call("search_course", {"query": "blockchain"})
    assert not r.is_error
    b = body(r)
    assert (b["results"], b["note"]) == ([], "no page mentions blockchain")
    assert "pinned" in b["warning"]                         # behavior 1: the fixture is off the pin


@pytest.mark.parametrize("args", [{"query": "x"}, {"query": "y" * 201}, {"query": "tool", "limit": 0},
                                  {"query": "tool", "limit": 11}, {"query": 42}])
async def test_search_rejects_arguments_out_of_range(args):
    assert (await call("search_course", args)).is_error


async def test_search_never_reads_a_page_out_of_scope(course):
    r = body(await call("search_course", {"query": "TOP-SECRET-VALUE"}))
    assert r["results"] == []


# ---- grade_answer (behavior 9) --------------------------------------------------------------------
async def test_a_right_answer_is_graded_correct_in_code():
    qid = await accepted_question()
    key = question()["answer"]
    r = body(await call("grade_answer", {"question_id": qid, "letter": key.lower()}))   # case-insensitive
    assert r["correct"] is True and r["correct_letter"] == key
    assert r["source"] == question()["source"] and r["quote"] == question()["quote"]


async def test_a_wrong_answer_is_graded_wrong_and_names_the_right_letter():
    qid = await accepted_question()
    wrong = next(x for x in "ABCD" if x != question()["answer"])
    r = body(await call("grade_answer", {"question_id": qid, "letter": wrong}))
    assert r["correct"] is False and r["correct_letter"] == question()["answer"]


async def test_grading_an_unknown_id_is_an_error():
    r = await call("grade_answer", {"question_id": "q7", "letter": "A"})
    assert r.is_error and "q7" in text(r)


async def test_a_question_can_be_graded_only_once():
    qid = await accepted_question()
    await call("grade_answer", {"question_id": qid, "letter": "A"})
    r = await call("grade_answer", {"question_id": qid, "letter": "B"})
    assert r.is_error and f"{qid} was already graded" in text(r)


@pytest.mark.parametrize("letter", ["E", "AB", "", 1])
async def test_grading_rejects_a_letter_that_is_not_a_to_d(letter):
    qid = await accepted_question()
    assert (await call("grade_answer", {"question_id": qid, "letter": letter})).is_error


# ---- read_progress (behavior 10) ------------------------------------------------------------------
async def test_read_progress_with_no_log_is_empty():
    assert body(await call("read_progress", {})) == {"sessions": []}


async def test_read_progress_returns_the_last_sessions(progress):
    lines = [json.dumps({"topic": f"Week {i}", "score": i, "total": 5}) for i in range(1, 8)]
    progress.write_text("\n".join(lines) + "\nnot json\n", encoding="utf-8")
    r = body(await call("read_progress", {"limit": 2}))
    assert [s["topic"] for s in r["sessions"]] == ["Week 6", "Week 7"]      # the broken line is skipped


@pytest.mark.parametrize("limit", [0, 21])
async def test_read_progress_rejects_a_limit_out_of_range(limit):
    assert (await call("read_progress", {"limit": limit})).is_error


async def test_read_progress_writes_nothing(progress, pending):
    await call("read_progress", {})
    assert not progress.exists() and not pending.exists()


# ---- review of server/last-tools: a link must land on a page in scope (behavior 2) ----------------
def link(at, target):
    try:
        at.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("this machine cannot create symbolic links without extra privilege")


async def test_a_linked_syllabus_that_points_outside_the_course_is_not_listed(course, tmp_path):
    (course / "syllabus.md").unlink()
    link(course / "syllabus.md", tmp_path / "secret.md")
    paths = [p["path"] for p in body(await call("list_pages", {}))["pages"]]
    assert "syllabus.md" not in paths
    assert body(await call("search_course", {"query": "TOP-SECRET-VALUE"}))["results"] == []


async def test_a_linked_page_that_points_to_a_file_out_of_scope_is_refused(course):
    link(course / "weeks" / "08" / "x.md", course / "weeks" / "08" / "notes.txt")
    assert "weeks/08/x.md" not in [p["path"] for p in body(await call("list_pages", {"week": 8}))["pages"]]
    assert (await call("read_page", {"path": "weeks/08/x.md"})).is_error


async def test_read_progress_on_a_log_it_cannot_read_is_an_error_naming_it(progress):
    progress.mkdir()                                                           # a folder where the log should be
    r = await call("read_progress", {})
    assert r.is_error and "STUDY_LOG" in text(r)
