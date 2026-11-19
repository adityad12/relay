"""Check the model's citations against what the tools really returned (decision D29).

A language model can invent a source that looks real. So the agent never trusts its citations:
  - `parse_passages` / `parse_urls` read what search_docs and web_search returned IN THIS TURN;
  - `verify` keeps a citation only if it matches one of those, and replaces any other with a marker;
  - `render` builds the final text, with the Sources list written by this code, not by the model.
Document citations look like [Leave Policy, p.1]; web citations are markdown links [Title](https://...).
"""
import re
from dataclasses import dataclass, field

UNVERIFIED = "[source not verified]"
WEB_LABEL = "General guidance, not company policy."

# What search_docs prints above each passage: "[Title (folder/file.pdf), page 3]" (retrieval.search_docs).
_PASSAGE_LABEL = re.compile(r"^\[(?P<title>.+?) \((?P<file>[^()]+)\), page (?P<page>\d+)\]$", re.M)
# What the model writes: "[Title, p.3]" / "[Title, page 3]".
_DOC_CITE = re.compile(r"\[(?P<title>[^\[\]]+?),\s*(?:p\.?|page)\s*(?P<page>\d+)\]", re.I)
_WEB_CITE = re.compile(r"\[(?P<text>[^\[\]]+)\]\((?P<url>https?://[^)\s]+)\)")
_URL = re.compile(r"https?://[^\s)\]>]+")


@dataclass(frozen=True)
class Passage:
    title: str
    file: str
    page: int


@dataclass
class Verified:
    text: str
    doc_sources: list[Passage] = field(default_factory=list)
    web_sources: list[tuple[str, str]] = field(default_factory=list)  # (link text, url)
    removed: int = 0


def parse_passages(tool_text: str) -> list[Passage]:
    return [Passage(m["title"], m["file"], int(m["page"])) for m in _PASSAGE_LABEL.finditer(tool_text)]


def parse_urls(tool_text: str) -> list[str]:
    return [m.group(0).rstrip(".,;:!?") for m in _URL.finditer(tool_text)]


def verify(text: str, passages: list[Passage], urls: list[str]) -> Verified:
    """Keep citations that match retrieved passages or URLs; replace the rest with UNVERIFIED."""
    result = Verified(text)
    known_urls = set(urls)
    by_key = {(p.title.lower(), p.page): p for p in passages}

    def check_web(m: re.Match) -> str:
        if m["url"].rstrip(".,;:!?") in known_urls:
            if (m["text"], m["url"]) not in result.web_sources:
                result.web_sources.append((m["text"], m["url"]))
            return m.group(0)
        result.removed += 1
        return UNVERIFIED

    def check_doc(m: re.Match) -> str:
        passage = by_key.get((m["title"].strip().lower(), int(m["page"])))
        if passage:
            if passage not in result.doc_sources:
                result.doc_sources.append(passage)
            return m.group(0)
        result.removed += 1
        return UNVERIFIED

    result.text = _DOC_CITE.sub(check_doc, _WEB_CITE.sub(check_web, text))
    return result


def render(text: str, passages: list[Passage], urls: list[str]) -> str:
    """The final answer: verified text, a code-built Sources list, and the general-guidance label for web answers."""
    v = verify(text, passages, urls)
    out = v.text
    if v.web_sources and WEB_LABEL.lower() not in out.lower():
        out = f"{WEB_LABEL}\n\n{out}"
    lines = [f"- {p.title} ({p.file}), page {p.page}" for p in v.doc_sources]
    lines += [f"- {label}: {url}" for label, url in v.web_sources]
    if lines:
        out += "\n\nSources:\n" + "\n".join(lines)
    if v.removed:
        out += "\n\n_Some citations could not be verified and were removed._"
    return out
