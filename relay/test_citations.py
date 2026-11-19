"""Tests for citations.py: the CODE checks every citation against what search actually returned (decision D29).

The model writes citations; it can invent them. Only citations that match a passage or web result retrieved
in the same turn survive, and the Sources list is built by code from those.
"""
import citations

DOC_TOOL_TEXT = (
    "[Leave Policy (hr/leave-policy.pdf), page 1]\nEvery full-time Employee receives 25 days of paid annual leave.\n\n"
    "[Code of Conduct (company-wide/code-of-conduct.pdf), page 2]\nRespect everyone."
)
WEB_TOOL_TEXT = (
    "1. How to power on a laptop\n   https://example.com/power\n   Hold the power button for 10 seconds.\n"
    "2. Laptop will not turn on\n   https://example.org/fix?id=7\n   Check the charger."
)


def test_passages_are_read_from_search_docs_output():
    passages = citations.parse_passages(DOC_TOOL_TEXT)
    assert passages == [
        citations.Passage("Leave Policy", "hr/leave-policy.pdf", 1),
        citations.Passage("Code of Conduct", "company-wide/code-of-conduct.pdf", 2),
    ]


def test_no_passages_in_a_not_found_message():
    assert citations.parse_passages("No relevant passages found.") == []


def test_urls_are_read_from_web_output_without_trailing_punctuation():
    assert citations.parse_urls(WEB_TOOL_TEXT + "\nSee https://example.com/more.") == [
        "https://example.com/power", "https://example.org/fix?id=7", "https://example.com/more",
    ]


def test_a_real_citation_is_kept_and_listed_as_a_source():
    result = citations.verify("You get 25 days [Leave Policy, p.1].", citations.parse_passages(DOC_TOOL_TEXT), [])
    assert result.text == "You get 25 days [Leave Policy, p.1]."
    assert result.doc_sources == [citations.Passage("Leave Policy", "hr/leave-policy.pdf", 1)]
    assert result.removed == 0


def test_citation_matching_ignores_case_and_page_spelling():
    passages = citations.parse_passages(DOC_TOOL_TEXT)
    for cite in ("[leave policy, p.1]", "[Leave Policy, page 1]", "[Leave Policy, p 1]"):
        assert citations.verify(f"x {cite}", passages, []).removed == 0, cite


def test_a_made_up_title_is_removed():
    result = citations.verify("Yes [Imaginary Policy, p.1].", citations.parse_passages(DOC_TOOL_TEXT), [])
    assert "Imaginary" not in result.text
    assert citations.UNVERIFIED in result.text
    assert result.doc_sources == [] and result.removed == 1


def test_a_real_title_with_the_wrong_page_is_removed():
    result = citations.verify("Yes [Leave Policy, p.7].", citations.parse_passages(DOC_TOOL_TEXT), [])
    assert citations.UNVERIFIED in result.text and result.removed == 1


def test_any_document_citation_is_removed_when_nothing_was_retrieved():
    result = citations.verify("Yes [Leave Policy, p.1].", [], [])
    assert result.removed == 1 and result.doc_sources == []


def test_a_real_web_link_is_kept_and_a_made_up_one_is_removed():
    urls = citations.parse_urls(WEB_TOOL_TEXT)
    ok = citations.verify("Hold it [How to power on a laptop](https://example.com/power).", [], urls)
    assert "https://example.com/power" in ok.text
    assert ok.web_sources == [("How to power on a laptop", "https://example.com/power")]
    bad = citations.verify("Hold it [Totally Real Site](https://evil.example/x).", [], urls)
    assert "evil.example" not in bad.text and citations.UNVERIFIED in bad.text and bad.removed == 1


def test_sources_are_listed_once_each_in_order():
    passages = citations.parse_passages(DOC_TOOL_TEXT)
    result = citations.verify("A [Leave Policy, p.1] B [Code of Conduct, p.2] C [Leave Policy, p.1].", passages, [])
    assert [p.title for p in result.doc_sources] == ["Leave Policy", "Code of Conduct"]


def test_render_adds_a_sources_block_built_by_code():
    passages = citations.parse_passages(DOC_TOOL_TEXT)
    out = citations.render("You get 25 days [Leave Policy, p.1].", passages, [])
    assert out.endswith("Sources:\n- Leave Policy (hr/leave-policy.pdf), page 1")


def test_render_lists_web_sources_and_adds_the_general_guidance_label_once():
    urls = citations.parse_urls(WEB_TOOL_TEXT)
    out = citations.render("Hold the button [How to power on a laptop](https://example.com/power).", [], urls)
    assert out.startswith(citations.WEB_LABEL)
    assert out.count(citations.WEB_LABEL) == 1
    assert "- How to power on a laptop: https://example.com/power" in out
    already = citations.render(f"{citations.WEB_LABEL} Hold it [How to power on a laptop](https://example.com/power).", [], urls)
    assert already.count(citations.WEB_LABEL) == 1


def test_render_says_when_citations_were_removed():
    out = citations.render("Yes [Imaginary Policy, p.1].", citations.parse_passages(DOC_TOOL_TEXT), [])
    assert "could not be verified" in out
    assert "Sources:" not in out


def test_an_answer_with_no_citations_gets_no_sources_block():
    assert citations.render("I could not find that in the company documents.", [], []) == \
        "I could not find that in the company documents."
