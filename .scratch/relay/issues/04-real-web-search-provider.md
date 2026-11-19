Status: wontfix

# Choose and approve a real web-search provider

Closed by the user (2026-11-17): web search is not necessary. IT's fallback uses the model's own knowledge, labelled "General guidance, not company policy" (D12).

The `web_search` tool, its gates and the link checking stay in the code (`relay/web.py`, `relay/tools.py`) as an optional plug-in. Reopen if a real provider is ever wanted: it needs the user's approval and a key in `relay/.env`, because query text leaves the company.
