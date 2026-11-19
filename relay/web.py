"""The web-search plug-in point (decisions D12, D29).

`tools.build_model_tools(..., web=<provider>)` offers the model a web_search tool only when a provider is given.
A provider is any object with `search(query) -> list[WebResult]`. No real provider is wired in yet: sending query
text to a third-party search service needs the user's approval and an API key in relay/.env.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class WebResult:
    title: str
    url: str
    snippet: str


class FakeWebSearch:
    """Returns fixed results and records every query, so tests can prove what was (not) sent out."""

    def __init__(self, results=()):
        self._results = list(results)
        self.queries: list[str] = []

    def search(self, query: str, max_results: int = 3) -> list[WebResult]:
        self.queries.append(query)
        return self._results[:max_results]


def format_results(results: list[WebResult]) -> str:
    """Numbered results with the URL on its own line, so the citation checker can read the URLs back."""
    return "\n".join(f"{i}. {r.title}\n   {r.url}\n   {r.snippet}" for i, r in enumerate(results, start=1))
