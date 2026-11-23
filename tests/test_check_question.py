"""check_question: no question reaches the student unless the program accepts it (spec 6-8)."""
import pytest

from conftest import call, listed, text

pytestmark = pytest.mark.anyio


def question(**changes):
    q = {
        "stem": "According to the Week 8 lab, what does the model read before it calls a tool?",
        "options": {"A": "The tool's schema", "B": "The test file", "C": "The README", "D": "Nothing"},
        "answer": "A",
        "source": "weeks/08/lab.md",
        "quote": "The tool's schema is what the model reads before it calls anything.",
    }
    q.update(changes)
    return q


def resolve(schema, prop):
    """Follow a $ref into $defs, as a host would, to see an argument's full schema."""
    node = schema["properties"][prop]
    if "$ref" in node:
        node = schema["$defs"][node["$ref"].split("/")[-1]]
    return node


async def test_listed_with_the_spec_schema():
    tools = await listed()
    assert "check_question" in tools
    schema = tools["check_question"].input_schema
    assert set(schema["required"]) == {"stem", "options", "answer", "source", "quote"}
    stem, quote = schema["properties"]["stem"], schema["properties"]["quote"]
    assert (stem["minLength"], stem["maxLength"]) == (10, 400)
    assert (quote["minLength"], quote["maxLength"]) == (15, 300)
    assert sorted(schema["properties"]["answer"]["enum"]) == ["A", "B", "C", "D"]
    options = resolve(schema, "options")
    assert sorted(options["properties"]) == ["A", "B", "C", "D"]
    assert options["properties"]["A"]["maxLength"] == 200
    assert "before showing it to the student" in tools["check_question"].description


async def test_a_good_question_is_accepted_and_the_key_is_not_echoed():
    result = await call("check_question", question())
    assert not result.is_error
    assert result.structured_content["accepted"] is True
    assert result.structured_content["question_id"] == "q1"
    assert "answer" not in result.structured_content


async def test_quote_differing_only_in_emphasis_and_whitespace_is_accepted():
    result = await call("check_question", question(quote="Write the tests first, then the tool itself."))
    assert result.structured_content["accepted"] is True


async def test_wrong_type_is_an_error_result():
    result = await call("check_question", question(options="A) schema B) tests C) readme D) nothing"))
    assert result.is_error


@pytest.mark.parametrize("changes", [
    {"stem": "Too short"},                                         # under 10 characters
    {"answer": "E"},                                               # not A-D
    {"quote": "too short"},                                        # under 15 characters
    {"options": {"A": "x", "B": "y", "C": "z"}},                   # a missing option
    {"options": {"A": "x", "B": "y", "C": "z", "D": "w" * 201}},   # an option over 200 characters
])
async def test_values_outside_the_limits_are_error_results(changes):
    result = await call("check_question", question(**changes))
    assert result.is_error


async def test_quote_not_in_the_page_is_a_normal_result_that_says_so():
    result = await call("check_question", question(quote="The model always grades its own answers."))
    assert not result.is_error
    verdict = result.structured_content
    assert verdict["accepted"] is False
    assert any("quote not found in weeks/08/lab.md" in p for p in verdict["problems"])


async def test_every_problem_is_named_at_once():
    result = await call("check_question", question(
        options={"A": "same", "B": "same", "C": "z", "D": "w"}, quote="This sentence is not on the page."))
    problems = " ".join(result.structured_content["problems"])
    assert "different" in problems and "quote not found" in problems


async def test_a_source_page_that_does_not_exist_is_a_normal_result():
    result = await call("check_question", question(source="weeks/14/lab.md"))
    assert not result.is_error
    assert result.structured_content["accepted"] is False
    assert "no page weeks/14/lab.md" in " ".join(result.structured_content["problems"])


async def test_a_source_outside_the_course_pages_is_an_error_result():
    result = await call("check_question", question(source="../secret.md"))
    assert result.is_error
    assert "outside the course pages" in text(result)


async def test_missing_course_repo_is_an_error_result(monkeypatch, tmp_path):
    monkeypatch.setenv("COURSE_REPO", str(tmp_path / "no-such-clone"))
    result = await call("check_question", question())
    assert result.is_error and "COURSE_REPO" in text(result)


async def test_the_ninth_attempt_is_refused_and_rejections_count():
    for _ in range(4):
        await call("check_question", question(quote="This sentence is not on the page."))
    for i in range(4):
        result = await call("check_question", question())
        assert result.structured_content["question_id"] == f"q{i + 1}"
    result = await call("check_question", question())
    assert result.is_error and "question limit reached" in text(result)
