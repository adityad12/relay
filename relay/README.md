# Relay

A company-wide support assistant. One front door for employee questions that
belong to many departments: IT, HR, Compliance, FPS (Financial Service
Process), RIS (Research and Investment Services), DIG (Data Intelligence
Groups), CFO Office Services, FMS, LND, Legal, Finance and SDE.

## Status (build order: DECISIONS.md D21)
1. Fake data: done. `registry.yaml`, `docs/` (27 PDFs + `manifest.yaml`), `fixtures/` (generator).
2. Loader and `search_docs`: done. `ingest.py` (PDFs to tagged chunks), `retrieval.py` (department + audience filter).
Search test page: done. `search_page.py` (chat-style desktop page; run it, open http://127.0.0.1:7860), `employees.yaml`.
3. Fake tools with confirmation: done. `backends.py` + `fake_hr.yaml`, `tickets.py` (prepare, confirm, cancel), `tools.py` (the three model tools).
4. The single Relay agent: done. `agent.py` (graph), `citations.py` (checked citations), `web.py` (web-search plug-in), `real.py` (Gemini and Chroma), `fakes.py` (test model).
5. The chat page: done. `app.py` (run `python relay/app.py`), `session.py` (per-tab state). Search-only tester: `search_page.py`.
6. Baseline run of the test set: next.

Run the tests from this folder: `python -m pytest -q`

See `DECISIONS.md` for the reasoning, `GLOSSARY.md` for the language.
