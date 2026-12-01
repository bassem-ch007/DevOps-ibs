import pytest
from pydantic import ValidationError

from app.document import ActionItem, Document, Question, Section, labels, render_markdown


def full_document():
    return Document(
        title="Weekly sync",
        summary="The team reviewed the release.",
        sections=[Section(heading="Release", points=["Version 2 ships Friday", "QA is done"])],
        key_points=["Release on Friday"],
        action_items=[ActionItem(task="Write release notes", owner="Sara", due="Thursday"), ActionItem(task="Tag")],
        questions=[Question(question="When is the release?", answer="Friday")],
    )


def test_markdown_has_every_part_in_a_fixed_order():
    markdown = render_markdown(full_document(), "en")

    assert markdown.startswith("# Weekly sync\n")
    order = ["## Summary", "## Release", "## Key points", "## Action items", "## Revision questions"]
    positions = [markdown.index(heading) for heading in order]
    assert positions == sorted(positions)
    assert "- [ ] Write release notes (Owner: Sara; Due: Thursday)" in markdown
    assert "- [ ] Tag\n" in markdown
    assert "1. **When is the release?**\n   - Answer: Friday" in markdown
    assert markdown.endswith("\n") and not markdown.endswith("\n\n")


def test_rendering_is_deterministic():
    assert render_markdown(full_document(), "en") == render_markdown(full_document(), "en")


def test_empty_parts_are_left_out():
    markdown = render_markdown(Document(title="T", summary="S"), "en")
    assert "Key points" not in markdown
    assert "Action items" not in markdown
    assert "Revision" not in markdown


def test_headings_follow_the_language_with_english_fallback():
    assert "## Résumé" in render_markdown(full_document(), "fr")
    assert "## الملخص" in render_markdown(full_document(), "ar")
    assert labels("xx") == labels("en")


def test_note_is_shown_under_the_title():
    markdown = render_markdown(full_document(), "fr", note="Ce contenu ressemble à un cours.")
    assert markdown.startswith("# Weekly sync\n\n> **Remarque:** Ce contenu ressemble à un cours.\n")


def test_llm_text_cannot_break_the_markdown_structure():
    document = Document(
        title="Title\n## Injected", summary="S", key_points=["one\n# two"], action_items=[ActionItem(task="a\nb")]
    )
    markdown = render_markdown(document, "en")
    assert "\n## Injected" not in markdown
    assert "\n# two" not in markdown
    assert "- one # two" in markdown
    assert "- [ ] a b" in markdown


@pytest.mark.parametrize(
    "bad",
    [
        {"title": ""},
        {"summary": ""},
        {"title": "x" * 151},
        {"sections": [{"heading": "h", "points": []}]},
        {"key_points": ["k"] * 21},
    ],
)
def test_invalid_documents_are_rejected(bad):
    with pytest.raises(ValidationError):
        Document.model_validate({"title": "T", "summary": "S", **bad})
