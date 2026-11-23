"""read_page: the tool that reads the system our task is about, and enforces the scope rule (spec 2, 5)."""
import pytest

from conftest import call, listed, text

pytestmark = pytest.mark.anyio


async def test_listed_with_the_spec_schema():
    tools = await listed()
    assert "read_page" in tools
    schema = tools["read_page"].input_schema
    assert schema["required"] == ["path"]
    assert schema["properties"]["path"]["type"] == "string"
    assert schema["properties"]["path"]["maxLength"] == 200
    assert "Call this" in tools["read_page"].description        # an instruction, not a label


async def test_reads_a_page_in_scope():
    result = await call("read_page", {"path": "weeks/08/lab.md"})
    assert not result.is_error
    page = result.structured_content
    assert page["found"] is True
    assert page["title"] == "Lab: Your first tool"
    assert "is what the model reads" in page["text"]
    assert "commit" in page


async def test_wrong_type_is_an_error_result():
    result = await call("read_page", {"path": 42})
    assert result.is_error


async def test_path_longer_than_the_limit_is_an_error_result():
    result = await call("read_page", {"path": "weeks/" + "a" * 195 + ".md"})
    assert result.is_error


async def test_page_that_does_not_exist_is_a_normal_result():
    result = await call("read_page", {"path": "weeks/14/lab.md"})
    assert not result.is_error
    assert result.structured_content["found"] is False
    assert "list_pages" in result.structured_content["note"]


@pytest.mark.parametrize("path", [
    "../secret.md",                 # climbs out of the clone
    "weeks/../../secret.md",
    "/etc/passwd.md",               # absolute
    "C:/Windows/win.md",            # drive letter
    ".git/config",                  # inside the clone, but not a course page
    "weeks/08/notes.txt",           # not Markdown
    "README.md",                    # Markdown, but not under weeks/, assignments/ or syllabus.md
])
async def test_paths_outside_the_course_pages_are_refused_before_reading(path):
    result = await call("read_page", {"path": path})
    assert result.is_error
    assert "outside the course pages" in text(result)
    assert "TOP-SECRET-VALUE" not in text(result)


async def test_missing_course_repo_is_an_error_result_the_model_can_act_on(monkeypatch, tmp_path):
    monkeypatch.setenv("COURSE_REPO", str(tmp_path / "no-such-clone"))
    result = await call("read_page", {"path": "weeks/08/lab.md"})
    assert result.is_error
    assert "COURSE_REPO" in text(result)


async def test_long_pages_are_truncated(course):
    (course / "assignments").mkdir()
    (course / "assignments" / "long.md").write_text("# Long\n\n" + "x" * 30_000, encoding="utf-8")
    result = await call("read_page", {"path": "assignments/long.md"})
    assert result.structured_content["truncated"] is True
    assert len(result.structured_content["text"]) == 20_000
