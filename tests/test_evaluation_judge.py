"""The judge of the evaluation: what it may see, when it is not believed, and the questions it is asked about."""

from __future__ import annotations

import shlex
import sys

from evaluation.judge import _numbers, judge, prompt
from evaluation.records import Question, load
from team_assistant.knowledge.pages import PAGES_DIR

LEAVE = Question(id="leave", question="How long is new parent leave?", answer="12 weeks.", pages=["New Parent Leave"])
RIGHT = "You get twelve weeks.\nSource: New Parent Leave"


def test_a_judge_that_fails_after_writing_a_verdict_is_not_believed():
    command = [sys.executable, "-c", "print('{\"reason\": \"\", \"verdict\": \"right\"}'); raise SystemExit(1)"]
    assert judge(command, LEAVE, RIGHT).wording == "no_verdict"


def test_the_judge_sees_no_page_no_score_and_nothing_of_ours(monkeypatch):
    for text in (RIGHT, "You get twelve weeks. (Source: New Parent Leave)"):
        read = prompt(LEAVE, text)
        assert "twelve weeks" in read and "12 weeks." in read and "New Parent Leave" not in read
    monkeypatch.setenv("LLM_API_KEY", "secret")
    look = "import json,os;print(json.dumps({'reason': repr((sorted(os.environ), os.listdir())), 'verdict': 'wrong'}))"
    seen = judge(shlex.split(f"{shlex.quote(sys.executable)} -c {shlex.quote(look)}"), LEAVE, RIGHT).reason
    assert "PATH" in seen and "LLM_API_KEY" not in seen and "KNOWLEDGE_PATH" not in seen and seen.endswith("[])")


def test_the_questions_fit_the_handbook():
    """Twenty of them, and every number of a known answer stands on its page."""
    questions = load()
    assert len(questions) == 20
    assert sum(not q.answer for q in questions) == 4 and sum(q.planted is not None for q in questions) == 4
    for question in questions:
        for page in question.pages:
            text = (PAGES_DIR / f"{page}.md").read_text(encoding="utf-8")
            assert _numbers(question.answer) <= _numbers(text), question.id
