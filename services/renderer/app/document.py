"""The structured document the agent fills in, and its Markdown rendering.

The LLM never writes Markdown directly: it fills a validated Document through a tool,
and this module turns it into Markdown the same way every time.
"""

from pydantic import BaseModel, Field


class Section(BaseModel):
    heading: str = Field(min_length=1, max_length=120)
    points: list[str] = Field(min_length=1, max_length=15)


class ActionItem(BaseModel):
    task: str = Field(min_length=1, max_length=300)
    owner: str | None = Field(default=None, max_length=80, description="Person responsible, only if said")
    due: str | None = Field(default=None, max_length=80, description="Deadline, only if said")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=400)
    answer: str = Field(min_length=1, max_length=1500)


class Document(BaseModel):
    """Everything a rendered document can contain; each policy says which parts are required."""

    title: str = Field(min_length=1, max_length=150)
    summary: str = Field(min_length=1, max_length=3000)
    sections: list[Section] = Field(default_factory=list, max_length=12)
    key_points: list[str] = Field(default_factory=list, max_length=20)
    action_items: list[ActionItem] = Field(default_factory=list, max_length=30)
    questions: list[Question] = Field(default_factory=list, max_length=30)


# Section headings in the output language; any other language falls back to English.
LABELS = {
    "en": {
        "summary": "Summary",
        "key_points": "Key points",
        "action_items": "Action items",
        "questions": "Revision questions",
        "answer": "Answer",
        "owner": "Owner",
        "due": "Due",
        "note": "Note",
    },
    "fr": {
        "summary": "Résumé",
        "key_points": "Points clés",
        "action_items": "Actions à mener",
        "questions": "Questions de révision",
        "answer": "Réponse",
        "owner": "Responsable",
        "due": "Échéance",
        "note": "Remarque",
    },
    "ar": {
        "summary": "الملخص",
        "key_points": "النقاط الرئيسية",
        "action_items": "المهام",
        "questions": "أسئلة المراجعة",
        "answer": "الإجابة",
        "owner": "المسؤول",
        "due": "الموعد",
        "note": "ملاحظة",
    },
}


def labels(language: str) -> dict[str, str]:
    return LABELS.get(language, LABELS["en"])


def _one_line(text: str) -> str:
    """Keeps list items on one line so text from the LLM cannot break the Markdown structure."""
    return " ".join(text.split())


def render_markdown(document: Document, language: str, note: str | None = None) -> str:
    """Deterministic Markdown: the same document always gives the same text."""
    t = labels(language)
    lines = [f"# {_one_line(document.title)}", ""]
    if note:
        lines += [f"> **{t['note']}:** {_one_line(note)}", ""]
    lines += [f"## {t['summary']}", "", document.summary.strip(), ""]

    for section in document.sections:
        lines += [f"## {_one_line(section.heading)}", ""]
        lines += [f"- {_one_line(point)}" for point in section.points] + [""]

    if document.key_points:
        lines += [f"## {t['key_points']}", ""]
        lines += [f"- {_one_line(point)}" for point in document.key_points] + [""]

    if document.action_items:
        lines += [f"## {t['action_items']}", ""]
        for item in document.action_items:
            extras = []
            if item.owner:
                extras.append(f"{t['owner']}: {_one_line(item.owner)}")
            if item.due:
                extras.append(f"{t['due']}: {_one_line(item.due)}")
            suffix = f" ({'; '.join(extras)})" if extras else ""
            lines.append(f"- [ ] {_one_line(item.task)}{suffix}")
        lines.append("")

    if document.questions:
        lines += [f"## {t['questions']}", ""]
        for number, item in enumerate(document.questions, start=1):
            lines += [f"{number}. **{_one_line(item.question)}**", f"   - {t['answer']}: {_one_line(item.answer)}"]
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
