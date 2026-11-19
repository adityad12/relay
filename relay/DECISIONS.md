# Relay: Decision Log

The significant decisions behind Relay, each with the options, the choice, the reasons, and what to study to understand it. `NOTES.md` (repo root) holds the working notes; this file is the curated version for learning. Newest decisions go at the bottom of each section.

Status: **Decided**, **Parked** (deliberately postponed), **Open** (still to choose).

---

## Project shape

### D1. Multi-agent shape: supervisor + workers
- **Date:** 2026-11-13 · **Status:** Decided
- **Options:** (A) a supervisor routes requests to specialist worker agents; (B) planner, parallel researchers, synthesizer; (C) generator plus critic.
- **Choice:** A.
- **Why:** it matches the job (pass each request to the right department); it reuses the existing RAG agent as the first worker; it teaches delegation and context handoff, whose failure modes the mission wants named. B and C stay available later, and C also helps measure team vs single agent.
- **Study:** Anthropic, "Building effective agents" (orchestrator-workers) and "How we built our multi-agent research system".
- **Revisit when:** the single agent's department-routing mistakes show up in the test set.

### D2. Start with one agent, add complexity step by step
- **Date:** 2026-11-13 · **Status:** Decided (user's requirement)
- **Why:** you can only judge whether more agents help if you have a single-agent baseline to beat.
- **Study:** the mission goal "evaluate whether my team is better than a single agent".

### D3. Scope: Relay both answers and acts
- **Date:** 2026-11-13 · **Status:** Decided
- **Options:** answer-only; answer and act.
- **Choice:** both. (Claude had recommended answer-only first.)
- **Why / cost:** acting needs tools with side effects, so it needs confirmation (D9) and identity (D8).
- **Study:** tool design and the cost of side effects.

### D4. Knowledge comes from documents and live tools
- **Date:** 2026-11-13 · **Status:** Decided
- **Options:** documents; live tools/APIs; model knowledge only.
- **Choice:** documents and tools (tools call fake backends while learning).
- **First tools:** `search_docs`, `get_leave_balance` (fake HR system), `raise_ticket` (fake).
- **Why:** these three teach retrieval, a live lookup, and a side effect.

### D5. Fake data while learning
- **Date:** 2026-11-13 · **Status:** Decided
- **Why:** Relay is a prototype that may be shown to the company later; real company documents shouldn't go to a hosted model API until the company's data rules are known.
- **Study:** data handling for LLM apps.

### D6. Chat model: Gemini, passed in as a parameter
- **Date:** 2026-11-13 · **Status:** Decided
- **Options:** Gemini (free tier), Claude (paid), swappable.
- **Choice:** Gemini now; the model is a parameter so it can change.

### D7. GUI: Gradio
- **Date:** 2026-11-13 · **Status:** Decided
- **Options:** Streamlit, Gradio, custom FastAPI + HTML.
- **Choice:** Gradio. (Claude had suggested Streamlit; either is fine.)

### D8. Departments are data, not code
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** code per department; a registry file plus one folder per department.
- **Choice:** registry (id, name, coverage, answer policy, ticket owner) plus a documents folder per department; the folder name becomes the tag.
- **Why:** adding a department needs no code change, which is the user's scalability requirement.
- **Known limit:** with dozens of departments the model's choice gets harder; that is when a router earns its place.
- **Study:** configuration-driven design.

---

## Trust, safety and access

### D9. Identity comes from the system, never from the model
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** the model passes an `employee_id`; the app injects identity.
- **Choice:** a `current_employee()` seam. A fake dropdown now; real Microsoft Entra ID sign-in at deployment.
- **Why:** if the model supplies the id, it can be talked into asking for someone else's data.
- **Study:** authorization belongs in tool code, not the prompt. LangChain's own docs say the security model is "trust the LLM", so boundaries must live in the tools.

### D10. Writes need the employee's confirmation
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** run at once; confirm first.
- **Why:** side effects are costly to undo; confirmation is cheap to add early.
- **Study:** human-in-the-loop, LangGraph interrupts, checkpointers.

### D11. Restricted documents: audience filter inside the search tool
- **Date:** 2026-11-14 · **Status:** Decided
- **Choice:** each document has an audience (everyone or named groups); `search_docs` filters by the signed-in employee's groups. We test it with restricted fake documents.
- **Trade-off:** a filter is a "soft" wall (a bug could leak); a separate store is a "hard" wall. Very sensitive departments can move to their own collection later.

### D12. Answer policy: documents only, IT may use general knowledge
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** documents only; general knowledge everywhere; per-department rule.
- **Choice:** documents only by default; general knowledge for IT only, and only generic troubleshooting (never security-weakening advice or company-specific details); every answer labeled "from company documents (source, page)" or "general guidance, not company policy".
- **Why:** a made-up HR or compliance answer costs more than "not found".
- **Study:** hallucination risk by domain; provenance labels.

---

## Retrieval design

### D13. One index, every chunk tagged by department
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** one index with tags; a separate index per department; search everything every time; a router step before searching.
- **Choice:** one index; `search_docs` searches the requested department plus company-wide documents, and adds the audience filter itself.
- **Why not separate indexes:** a new department becomes a code change; cross-department questions need several searches; re-embedding (e.g. if we change embedding model) means rebuilding every store; company-wide documents need duplicating. Its one real advantage is hard isolation (see D11).
- **Why not search everything:** wrong-department rules get mixed in.
- **Why not a router first:** that is the multi-agent step, added later once we have evidence.
- **Study:** metadata filtering in vector search.

### D14. Embedding model: stay on Gemini for now
- **Date:** 2026-11-13 · **Status:** Parked
- **Options:** Gemini (free but rate-limited); local sentence-transformers; local Ollama.
- **Why parked:** only retrieval speed/cost is affected; the multi-agent work is the priority. Switching requires re-indexing into a fresh store.

---

## Building and measuring

### D15. Write the agent loop by hand first
- **Date:** 2026-11-06 · **Status:** Decided
- **Options:** hand-written loop; Anthropic `tool_runner` (beta); LangGraph prebuilt agent.
- **Why:** the mission is understanding; Anthropic advises starting with the raw API.

### D16. Make the RAG agent a worker: new file, dependencies injected
- **Date:** 2026-11-13 · **Status:** Decided
- **Choice:** new `exercises/docs_agent/docs_agent.py`; the model and store are passed in; nothing runs at import.
- **Why:** tests use fakes (no API key or quota), and a supervisor can import it as a worker.
- **Study:** dependency injection; fakes vs mocks.

### D17. Measure with a fixed test set
- **Date:** 2026-11-14 · **Status:** Decided
- **Choice:** about 20 requests generated with the fake documents, each with expected department, expected tool, and must/must-not facts, including traps (an unanswerable HR question, a cross-department request, a restricted document). Tool and department checks are automatic; answer text is checked by hand at first, then by an LLM judge.
- **Why:** it is the only way to answer "is the team better than a single agent?" with evidence.
- **Study:** evals for agents.

### D18. Deep Agents: not for the single-agent phase
- **Date:** 2026-11-14 · **Status:** Decided; revisit at the supervisor phase
- **Options:** (A) hand-built LangGraph; (B) LangChain `create_agent`; (C) `deepagents`.
- **Choice:** not C yet.
- **Why:** phase one uses almost none of its features; it is Beta (0.x); the model picks the subagent, while Relay needs explicit, testable routing and access control; test-with-fakes is unverified there. A hand-built graph can later act as one of its subagents.
- **Study:** LangChain docs on deep agents and multi-agent patterns.

### D19. Single-agent graph: hand-built, then compare with `create_agent`
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** (A) hand-built `StateGraph`, as in `docs_agent.py`; (B) `create_agent`, which builds the same loop and adds middleware (human approval, retry, summarization).
- **Choice:** A first.
- **Why:** you can see every edge and place the confirmation pause yourself; A matches what you already understand. Rebuild with B later and compare.
- **Study:** `gemini_first.py` lines 131-135 are the loop that `create_agent` builds for you.

### D20. Relay never touches client data
- **Date:** 2026-11-14 · **Status:** Decided
- **Options:** Relay can look up a client's records; Relay only answers policy and process questions.
- **Choice:** policy and process only; client records stay in their own systems.
- **Why:** FPS and CFO Office Services handle client financial data, so retrieval would need strong access controls and compliance review. Keeps v1 safe and small.
- **Revisit when:** proper access controls and the company's data rules exist.

### D21. Build order
- **Date:** 2026-11-14 · **Status:** Decided
- **Steps (each with tests and a lesson):** (1) fake data: registry, 13 departments, 2 fake documents each, ~20 test requests; (2) loader that tags chunks by department and audience, plus `search_docs` with filters; (3) fake tools with confirmation, plus `current_employee()`; (4) the single Relay agent; (5) Gradio GUI; (6) run the test set and record the baseline.
- **Why this order:** the GUI comes after the agent works, so you aren't debugging two things at once; step 6 gives the baseline the multi-agent phase must beat.

### D22. Fake-data format: PDFs, with audience recorded in a manifest
- **Date:** 2026-11-16 · **Status:** Decided (user chose PDFs, to mimic a company handing over PDF files)
- **Options for the documents:** (a) YAML registry + Markdown with front matter (Claude's first proposal); (b) JSON registry + sidecar metadata files; (c) PDFs, like `exercises/docs_agent/docs/docs.pdf`.
- **Choice:** (c). Reason (user's): a real company would supply PDFs, so Relay's loader should be built and tested against PDF extraction and page numbers from the start. Side benefit: D12's "(source, page)" label works as written.
- **Consequence:** a PDF can't carry `audience` (a company's PDFs have no Relay metadata), so a second decision followed.
- **Options for where audience lives:** (1) one manifest file; (2) folder names (`hr/restricted/people-managers/x.pdf`); (3) a sidecar `x.pdf.meta.yaml` per PDF.
- **Choice:** (1) `relay/docs/manifest.yaml`. Reasons: one place to review every access rule; a PDF missing from the manifest is not indexed (fails closed, the safe default for a soft-wall filter, see D11); matches reality, where whoever ingests documents decides who may see them. Folder names hide access rules in paths (moving a file silently changes who sees it); sidecars scatter the rules over 27 files.
- **Department** still comes from the folder name (D13).
- **How the PDFs are made:** `relay/fixtures/fake_docs_content.py` (the text) and `relay/fixtures/build_fake_docs.py` (renders PDFs with `fpdf2`, a dev-only dependency, and writes the manifest). The PDFs and manifest are committed; the script is only needed to change the fake content.
- **Content:** 27 PDFs: 25 across the 12 departments (Finance has 3) plus 2 company-wide. Traps for the test set: overlaps (expenses HR vs Finance; mandatory training LND vs Compliance; guest Wi-Fi IT vs FMS; contract signing Legal vs Finance), four restricted documents (HR salary review, Compliance investigations, Legal litigation hold, Finance budget guidance), and FPS / CFO Office documents that are process-only (D20).
- **Gotcha:** an unquoted YAML value containing `: ` parses as a nested mapping (found in the first registry draft); quote such values.
- **Open ticket:** D21 says "13 departments" but the glossary lists 12. Relay uses 12 plus the `company-wide` folder. Adding a 13th later is only a registry entry and a folder.
- **Tests:** `relay/test_fake_data.py` (46 pass): registry fields; manifest matches the PDFs exactly; every PDF's extracted text contains its title; at least two documents per department; restricted documents exist; the expenses overlap exists.

### D23. Audience stored as one flag per group; filter applied before search
- **Date:** 2026-11-16 · **Status:** Decided (user chose option 1)
- **Problem:** Chroma metadata holds only strings, numbers and booleans, so a list like `[people-managers, hr-staff]` can't be stored directly, yet `search_docs` must keep restricted chunks from employees outside those groups (D11).
- **Options:** (1) one boolean flag per group (`aud_hr-staff: True`) and a `where` filter "department matches AND (everyone OR any of my groups)", applied inside the vector search; (2) store the audience as a string, search first, then filter in Python; (3) a separate Chroma collection per sensitive audience.
- **Choice:** (1). Reasons: restricted chunks are never retrieved for the wrong person, and they don't use up the top-k slots (option 2 can return 1 useful chunk out of 4 requested, because the other 3 are dropped after retrieval); option 3 is the separate-stores route D13 already deferred.
- **Costs:** a restricted document gets a metadata key per group, so a new group adds keys, not code. This is still a soft wall: a bug in `build_filter` would leak, which is why it has its own tests.
- **Where:** `relay/ingest.py` (`audience_flags`, `load_chunks`), `relay/retrieval.py` (`build_filter`, `search_docs`).
- **Small decisions made along the way:** pages are numbered from 1 for humans (pypdf counts from 0); chunk ids are `file:p<page>:<position>`, not a global counter as in `docs_agent.py`, so adding or removing a PDF never renames the other chunks' ids (a global counter would, and `index_missing` would then re-embed or skip the wrong chunks); only PDFs listed in the manifest are indexed, and a listed PDF that is missing raises an error; `company-wide` can't be requested as a department because it is always searched.
- **Tests:** `test_ingest.py`, `test_retrieval.py` run against real in-memory Chroma with `DeterministicFakeEmbedding` (no network or API key). Mutation check: deleting the audience clause from the filter fails 4 tests, including both wall tests. The wall tests ask for k=50, more than a department's chunk count, so they inspect everything the filter allows; if a department ever grows past 50 chunks they need rethinking.
- **Not yet run:** the real Gemini embedding path. Fake embeddings test the filtering, not search quality (retrieval relevance is judged at step 6).
- **Real-embedding smoke check (2026-11-16):** `relay/smoke_real_embeddings.py` indexed the 27 fake PDFs (27 chunks) with `gemini-embedding-001` and ran 11 probes: 7 "expected PDF in top 3" (all rank 1), 3 audience-wall probes (restricted PDF absent), 1 wrong-department trap (the expense question sent to HR does not surface Finance's policy). 11/11 passed. Relay has its own `relay/.env` (git-ignored, copied locally from the exercises' `.env`; the value was never displayed). Limits: the corpus is tiny (one chunk per PDF), and the department filter shrinks the candidate pool to a handful of chunks, so "top 3" is an easy bar. This checks the plumbing with real vectors, not retrieval quality; hard cases (overlaps, vague questions, multi-page documents) belong to the step 6 test set. The wrong-department result also shows the trap's real risk: the agent, not the search, must choose the department correctly.

### D24. Search-only test page before the agent
- **Date:** 2026-11-16 · **Status:** Decided (user asked for the page first)
- **Options:** (a) keep D21's order (agent first, then the chat GUI); (b) a small search-only Gradio page now, with no language model.
- **Choice:** (b). Reasons: it lets you see the department scope and the audience wall with real embeddings immediately, and the GUI skeleton (employee dropdown, department dropdown) is reused by the chat page. Cost: the results panel is throwaway once the chat page exists; the employees file and the pure functions carry over.
- **Where:** `relay/search_page.py` (run `python relay/search_page.py`, open http://127.0.0.1:7860), `relay/employees.yaml` (6 fake employees with groups, the seed of `current_employee()`, D9), `relay/test_search_page.py`.
- **Design:** logic is in plain functions (`run_search`, `render_results`) that tests call; `build_app` only wires them to widgets. The employee's groups come from the employee record, never from the question text. The page shows the filter that was applied.
- **Verified:** 8 tests; and through the live server's API with real Gemini embeddings: HR salary question as Priya (no groups) hides the restricted guide, as Marcus (people-managers) shows it.
- **Deliberately not shown:** how many restricted chunks were hidden. Telling an employee that a restricted document exists would itself leak information.
- **Dependency added:** `gradio` 6.32.

### D25. Department access: shared vs members-only, enforced in the search code
- **Date:** 2026-11-16 · **Status:** Decided
- **Question:** FPS, CFO Office Services, DIG and RIS should not be open to everyone, but an employee of one of them should be able to search their own department plus the shared ones.
- **Options:** (a) only hide the department in the dropdown; (b) one rule `allowed_departments(employee)` = shared departments plus the employee's own, used for the dropdown AND checked inside `search_docs`; (c) reuse the audience groups (an `fps-staff` group on FPS documents).
- **Choice:** (b), proposed by Claude after the user asked "why not just add and remove options from the dropdown?". Reason: a dropdown only controls what a person sees. The earlier API test proved that a typed-in department value skips the menu, and once the agent exists the model chooses the department as a tool argument, so the menu is not involved at all. (c) was not chosen: "who is in FPS" would live in two places (group and dropdown rule) and drift.
- **How:** `registry.yaml` gets `visibility: shared | members_only` per department; `employees.yaml` gets `department` per employee; `retrieval.allowed_departments` and `build_filter` enforce it; the page's dropdown uses the same function. Members-only today: fps, cfo-office, dig, ris. This is separate from the document-level audience groups (D11): the department rule says who may ask a department at all, the audience says who may read a given document inside it.
- **Naming:** "client-facing" is not the criterion. The glossary says only FPS and CFO Office Services are client-facing; DIG and RIS are not. The registry says `members_only`, so no one has to decide who counts as client-facing.
- **Two layers over the web page:** Gradio rejects a department that is not in the employee's current dropdown; `build_filter` refuses it again in code (unit-tested).
- **Later:** at deployment the employee's department would come from Microsoft Entra ID sign-in (D9). An employee currently belongs to one department; a list is possible later.
- **Deferred (separate index per sensitive department):** acceptable later, before real sensitive data arrives. Triggers: real data, or documents whose leak would be an incident (likely Legal, Compliance investigations, HR salary). To keep the switch cheap: access decisions stay in `build_filter` and `allowed_departments`, all searches go through `retrieval.py`, the manifest stays the only place access rules are written. A separate collection inside the same app is a better-organised soft wall; a hard wall also needs separate permissions.

### D26. Relevance cutoff: unrelated questions return nothing
- **Date:** 2026-11-16 · **Status:** Decided (user: "if nothing is returned just show empty; it should not show things that are not even related")
- **Problem:** vector search always returns the k nearest chunks, even for "What is the capital of France?".
- **Options:** (a) always show the top k; (b) drop chunks whose vector distance is above a cutoff; (c) ask a language model whether each passage is relevant.
- **Choice:** (b), with `retrieval.MAX_DISTANCE = 0.72`. (c) adds a model call per search for no gain at this scale.
- **Measured** with `relay/calibrate_cutoff.py` (real `gemini-embedding-001`, Chroma's default L2 distance): 12 related questions scored 0.512 to 0.669; 12 unrelated scored 0.780 to 0.969; 0.72 sits in the gap. Held-out check on 12 unseen questions: all 6 related kept (0.490 to 0.669), all 6 unrelated dropped (0.821 to 0.957).
- **Limits:** a small sample and a tiny corpus (27 chunks); the gap is 0.11, so borderline phrasing may fall on the wrong side. The value is only valid for this embedding model and distance metric: re-run `calibrate_cutoff.py` if either changes (this also covers D14, the parked embedding-model decision). The cutoff is a parameter (`max_distance`); fake-embedding tests pass `None`.
- **Empty result:** `search_docs` still returns "No relevant passages found." for the agent to read. The page shows the italic line "No related documents." in place of a blank bubble. A fully blank answer looked like a hang; making it blank is one line (`NOTHING_FOUND` in `search_page.py`).
- **Smoke check:** `smoke_real_embeddings.py` now has 17 probes (wall, wrong department, members-only access, unrelated returns empty): 17/17.

### D27. Page design: desktop chat layout, similar to claude.ai
- **Date:** 2026-11-17 · **Status:** Decided; first version rejected by the user
- **What went wrong:** the first version was a single narrow column (about 330 px), which the user rightly called a phone interface. The second attempt fixed that.
- **Layout (`search_page.py`):** left sidebar (Relay, New chat, Recents = this session's questions, the signed-in employee pinned at the bottom) and a wide centred area (greeting by time of day, the conversation, a rounded composer with the department pill at the left and a send button at the right). The "What the code enforced" panel shows the filter applied to the last search. Light and dark themes both work.
- **Not an exact copy:** claude.ai sits behind a login, so the page could not be opened and was built from knowledge of that layout. It uses a plain "✦" and a serif title, no Claude logo or branding. A screenshot of the real page would let us match it more closely.
- **Gradio facts learned:** `css` and `theme` go in `launch()`, not `Blocks()`; theme fonts must be `gr.themes.Font` objects; Gradio adds an `auto-margin` class that centres blocks sideways (reset it with `margin: 0 !important`); `gr.State` is not exposed over the API; a Dropdown validates against its current choices per session.
- **Checked by:** 109 tests, live API calls with real embeddings, and headless-Chrome screenshots (light and dark).
- **Dropdown lists were see-through (2026-11-17):** cause was my own CSS: `#who *, #dept * { background-color: transparent }` (to make the pills blend in) also made the open list transparent, and `--background-fill-primary: transparent` did the same for Gradio's `.options` wrapper. Fix: a solid `var(--surface)` fill, a border and a shadow on `.options` and `ul.option-list`. Gradio's real markup is `.options > ul.option-list > li.item` (the first fix targeted guessed class names, `ul.options`, and changed nothing; found by asking the browser for the open list's HTML). Verified by opening both dropdowns with real mouse events in headless Chrome: computed background is rgb(255,255,255) in light and rgb(48,48,46) in dark. Lesson: a blanket `* { transparent }` rule needs explicit exceptions for popups.

### D28. Writes: two-step ticket (prepare, then confirm), confirm is not a model tool
- **Date:** 2026-11-17 · **Status:** Decided (user chose option 1 after asking whether it was better only because there is no LLM yet)
- **Options:** (1) `raise_ticket` only PREPARES a pending ticket; a separate `confirm(pending_id)` that the app calls when the employee clicks Confirm creates it; (2) LangGraph `interrupt()` inside the tool, pausing the graph until a human approves; (3) the model asks "shall I raise it?" in chat, then calls the tool.
- **Choice:** (1). Reasons: the guarantee is structural, because the model has no tool that confirms, so no prompt can make it confirm for itself (option 3's safety is only a prompt); it works with any model or framework (D6, D19); it is testable with plain functions and no graph or LLM. Not only because there is no LLM yet. Costs: the page needs a Confirm/Cancel card (step 5); it does not pause the conversation the way `interrupt()` does. It is not a dead end: `interrupt()` can later wait for the click while the pending ticket stays the thing being approved.
- **Rules built in (`relay/tickets.py`):** prepare has no side effect on the ticket system; only the employee who prepared a pending ticket can confirm or cancel it (another employee gets `PermissionError` and the ticket stays); confirm works once; pending tickets expire after 15 minutes (injectable clock); at most 3 pending per employee, so a model cannot flood the queue; the department must be one the employee may use (the same `allowed_departments` rule as search, D25, which could be loosened later if outsiders should be able to raise tickets for a members-only department); summary is required and capped at 500 characters.
- **The model's tools (`relay/tools.py`):** exactly `search_docs(query, department)`, `get_leave_balance()`, `raise_ticket(department, summary)`. No tool takes an employee or groups parameter; identity comes from `get_employee()`, a function the app supplies, read at call time (D9). Problems come back as "Error: ..." text so the model can adjust instead of crashing the loop.
- **Small decisions made along the way:** fake systems are plain in-memory classes (`relay/backends.py`, seed data in `relay/fake_hr.yaml`) with the interface a real system would implement; identity is passed in as a function (dependency injection, D16) and not a global; errors inside tools are text, errors inside the desk are exceptions (the app handles those).
- **Tests:** `test_backends.py`, `test_tickets.py`, `test_tools.py` (38). The structural tests inspect the tools' names and parameters. Mutation checks: skipping the owner check fails 2 tests, creating the ticket inside `prepare` fails 8, and giving a tool an `employee_id` parameter fails 2.
- **Not yet done:** the Confirm/Cancel card in the page (step 5) and the agent that calls these tools (step 4).

### D29. The single agent: hand-built graph, code-verified citations
- **Date:** 2026-11-17 · **Status:** Decided (user: hand-built graph; documents get citations; `gemini-3.5-flash-lite`; the rules as proposed)
- **Graph (`relay/agent.py`, per D19):** `agent` (model call) -> `tools` -> `agent` ... -> `finalize` -> END. The model, tools and "who is signed in" are injected, so tests use a fake model (`relay/fakes.py`) and nothing in the agent touches the network (the real Gemini and Chroma setup is in `relay/real.py`). The system prompt is rebuilt on every model call for the employee signed in at that moment, listing only the departments they may use (D25).
- **Options for citations:** (a) trust what the model writes; (b) the model writes inline citations like `[Leave Policy, p.1]` and the CODE checks each one against the passages the tools returned in the same turn, drops the ones that don't match, and builds the Sources list itself; (c) skip model citations and always append every retrieved passage as a source.
- **Choice:** (b). Reasons: a model can invent a believable source, so a citation that no tool returned never reaches the employee; (c) would list passages the answer never used. Web answers use markdown links, checked the same way against the URLs the web tool returned (`relay/citations.py`).
- **Answer rules (the prompt):** company topics only; documents first, cited by title and page; where the registry policy is `documents_then_general` (IT only, D12) a labelled "General guidance, not company policy." fallback; every other department says "not found" and offers a ticket; raise_ticket only prepares (D28); keep it short; read tool errors and do not repeat a call. The step limit is 12 graph steps (`MAX_STEPS`), and a model that loops gets a polite "start a new chat" reply.
- **Web fallback (user: use the documents when they answer, go online only if necessary):** the agent supports a `web_search(query, department)` tool, offered only when a provider is plugged in (`relay/web.py`). Code-side gates: the department's registry policy must be `documents_then_general`, the employee must be allowed that department, queries are 1 to 200 characters, and a query containing the employee's name or id is refused, so nothing is sent out. No real provider is wired in yet; see the issue in `.scratch/relay/issues/04-...`. Gemini Google Search grounding returned a 429 on this key (possibly a free-tier limit; unconfirmed).
- **Tests:** `test_citations.py` (14), `test_agent.py` (16), and the web cases in `test_tools.py`; 190 in all. Mutation checks: skipping verification fails 6 tests; listing every department in the prompt fails 1; trusting passages from the whole conversation instead of this turn fails 1.
- **Real-model smoke test (`relay/smoke_real_agent.py`, real Gemini and embeddings, fake documents only):** 9 of 10. It found two problems that the fake-model tests could not: the model answered trivia ("capital of France") because the prompt had no scope rule (fixed: rule 1), and a refused department made it retry until the step limit (fixed: tool errors now list the departments the employee may use, and the smoke check treats the give-up reply as a failure; it had passed by accident before). Remaining failure: the model offers an HR ticket instead of saying a members-only department is not available to the employee. No data leaked. See issue 01.
- **Known limits:** a language model is not perfectly repeatable, so the smoke test is a spot check, and a larger test set is step 6; the label for knowledge-only IT answers is enforced only by the prompt (issue 03).

### D30. Web search shelved: IT answers from the model's own knowledge
- **Date:** 2026-11-17 · **Status:** Decided (user: "not necessary web search, I meant LLM knowledge")
- **Options:** (a) plug in a real web-search provider for online citations; (b) IT's fallback uses the model's own knowledge, labelled "General guidance, not company policy" (D12), with no links.
- **Choice:** (b). It already works (see the laptop question in the D29 smoke test). It also sends no question text to a search service, so no new data flow needs approval.
- **Kept:** the optional `web_search` plug-in and its gates stay in the code, tested with a fake provider, in case it is wanted later (issue 04, closed as wontfix).

### D31. The chat page runs the agent; sessions live on the server, keyed by browser tab
- **Date:** 2026-11-17 · **Status:** Decided (step 5 of D21)
- **What it is:** `relay/app.py` (`python relay/app.py`, http://127.0.0.1:7860): sidebar (New chat, Recents, signed-in employee), a greeting, the conversation, a composer, a "What Relay did" panel listing the tools the agent called, and a Confirm / Cancel card for prepared tickets. `relay/search_page.py` stays as the retrieval tester and supplies the shared look.
- **Logic out of the page:** `relay/session.py` holds one tab's state (signed-in employee, conversation thread, the agent, confirm and cancel); `agent.run` returns the answer plus a trace of tool calls. The page only wires widgets to these, so most of it is tested without a browser.
- **Bug found by driving the real app, not by the unit tests:** the first version kept the `Session` in `gr.State`. Gradio deep-copies State values, and a compiled LangGraph cannot be deep-copied, so in the browser the agent threw `InvalidUpdateError` before calling the model (the code caught it and showed "Sorry, I couldn't reach the assistant"). The plain tests had passed because they never went through Gradio.
- **Options:** (a) make the Session copyable; (b) keep only a small id in `gr.State` and store sessions server-side; (c) a global session. **Choice:** (b), keyed by Gradio's per-tab `session_hash` (`session_for` in `app.py`), freed when the tab closes. (c) would share one identity between two people using the page at once. Regression test: `test_asking_shows_the_answer_the_recents_and_the_steps`; re-introducing the deep copy fails 5 tests. A second test checks that tab A signing in as Marcus does not change tab B.
- **Confirm and cancel are page buttons that call `Session.confirm` / `Session.cancel`** (D28): the model has no tool for them. Switching employee gives a fresh conversation and the new person never sees the previous person's pending ticket.
- **Failure handling:** a model error (quota, network) becomes "Sorry, I couldn't reach the assistant just now (ErrorName)" and the session keeps working; hitting the step limit starts a fresh thread (issue 02 is partly fixed).
- **Verified:** 218 tests; the real page through its API with real Gemini (IT laptop question answered from model knowledge with the label, leave answer cited, ticket prepared then created only after Confirm, Marcus sees the salary band); and a real headless browser typing, clicking send and clicking Confirm.
- **Known cosmetic issue:** issue 06.

### D32. Sending a message is two chained events, with Gradio's progress overlay hidden
- **Date:** 2026-11-19 · **Status:** Decided (user reported: the chat vanished on send, "processing" timers appeared over Recents, no scrolling while waiting)
- **Cause (reproduced in headless Chrome with a slow fake model):** one event did everything. Gradio paints a translucent "processing | 1.6/4.2s" layer over every component an event outputs to, so the chat, Recents and composer were covered until the model replied, and the user's own message was not shown until then.
- **Options:** (a) keep one event and only set `show_progress="hidden"` (cures the overlay, but the question still does not appear until the answer does); (b) two events: `on_send` (instant: show the question and a "Thinking…" bubble, clear the box, update Recents) then `.then(on_answer)` (slow: the model call, swaps the bubble for the answer), both with `show_progress="hidden"`; (c) make the handler a generator that yields twice (same effect as b, but one function that is harder to test in pieces).
- **Choice:** (b). Reasons: the user sees their message immediately, each half is a plain function the tests can call (`/on_send`, `/on_answer`), and an empty question simply never reaches step 2 because there is no "Thinking…" bubble waiting.
- **Where:** `relay/app.py` (`on_send`, `on_answer`, `THINKING`, `message_text`). Tests: `test_sending_shows_the_question_and_a_thinking_bubble_before_the_model_is_called`, `test_the_answer_replaces_the_thinking_bubble_instead_of_adding_a_third_message`.
- **Not changed:** the Department dropdown stays gone. D25 and D31 made the model choose the department as a tool argument; bringing it back is an open question for the user. Latency is tracked in `.scratch/relay/issues/08-chat-answers-take-10-to-30-seconds.md`.

### D33. Natural-sounding answers (prompt rule) and Enter-to-send (a small script)
- **Date:** 2026-11-19 · **Status:** Decided (user: answers "should be more natural language instead of giving back the exact same thing"; wanted Enter to send)
- **Answers, options:** (a) tighten rule 8 of the system prompt: lead with the answer, own words, no copied headings or lists, keep numbers exact, keep the citation; (b) a second model call that rewrites the answer (costs another 10+ s, see ticket 08, and the rewrite could change a number); (c) a different, larger model. **Choice:** (a). It costs nothing extra and citations are unaffected: `citations.py` only checks the `[Title, p.N]` markers against what the search returned, not the wording.
- **Limit:** this is a prompt, so the model can still ignore it. Spot check with the real model as Hana Ito (HR), "What percent is allowed for salary increment per year?": two plain sentences, numbers right (6 percent per person needing a written justification, 3.5 percent pool, HR Director approval above band), cited. One word is looser than the document: it says increases are "capped at 6 percent unless you provide a written justification", where the document says an increase above 6 percent *needs* a written justification. One sample only; a wider check belongs with the test set (D17).
- **Enter, options:** (a) `max_lines=1` on the textbox (Enter sends natively, but no multi-line questions); (b) a small script on the page: Enter sends, Shift+Enter makes a new line; (c) Gradio's default, where Enter makes a new line and Shift+Enter sends. **Choice:** (b), so long questions are still possible. `ENTER_TO_SEND_JS` in `relay/app.py`, passed to `launch(js=...)`.
- **Found by driving a real browser:** Gradio's textbox submits on the `keypress` event, not `keydown`, so intercepting `keydown` alone left Shift+Enter sending. The script now stops both events. It also ignores the Enter that confirms an input-method character (`isComposing`).
- **Guard added with it:** pressing Enter while an answer is still being fetched is ignored and the typed text stays in the box (otherwise a second send overwrote the first). Tests: `test_a_second_send_while_an_answer_is_pending_is_ignored`, `test_the_enter_key_script_clicks_send_unless_shift_is_held`, `test_system_prompt_asks_for_a_natural_answer_in_the_models_own_words`. The key behaviour itself is only verified by hand in headless Chrome, not by an automated test.

### D34. Answers typed out word by word, and a stronger push towards natural wording
- **Date:** 2026-11-19 · **Status:** Decided (user: answers "still not natural, they are the exact from the docs"; wanted the reply to "come word by word ... like someone is talking")
- **Why D33 was not enough:** real-model runs after D33 still reworded the document only sentence by sentence, added related facts nobody asked about (the leave answer volunteered sick and parental leave), put a citation after every sentence, and for the salary question returned the document sentence word for word. The prompt rule sat at the top; the passage was the last thing the model read before answering.
- **Natural wording, options:** (a) stronger prompt: answer only what was asked, in 2-3 short sentences, one citation per thought, plus a worked example; AND a one-line reminder appended after the tool result on the answer-writing call only (not saved in the chat history); (b) after the answer, check in code how much of it is copied from the passages and, above a threshold, ask the model to rewrite (another 10 s model call, see ticket 08); (c) a larger model. **Choice:** (a) first: free and quick to try. (b) and (c) stay open if copying remains.
- **Measured with the real model (HR, 4 questions, after the change):** reworded answers ("Salary reviews happen every year in April", "grab a medical certificate") and one citation per sentence group. Not perfect: the same salary question gave "An individual increase above 6 percent needs a written justification" in one run and a differently framed answer in another. A prompt cannot guarantee this; wording varies between runs.
- **Streaming, options:** (a) `app.stream` with `stream_mode=["messages", "values"]` and show model tokens as they arrive; (b) fake it: wait for the whole answer, then type it out; (c) stream and also pace it. **Choice:** (c). Real Gemini sends only 3-6 pieces of 50-100 characters per answer, so (a) alone looks like a few jumps, not words. `agent.stream` yields the whole text so far; `app.word_prefixes` turns that into one-word steps; `WORD_PAUSE` (0.035 s) sets the speed.
- **Verified answer, shown last:** `finalize` still checks citations and adds the Sources list after the model finishes. The streamed text is the raw model text; when the final reply continues it (the normal case) the Sources are typed on at the end; when a made-up citation was replaced, the corrected text replaces what was shown.
- **Not improved by this:** the wait before the FIRST word is still the first model call (it decides to search), about 6-17 s in these runs (ticket 08). Streaming only improves the second call, so the page shows "Thinking…" until then. Possible next step: show "Searching the documents…" when the tool starts.
- **Test double fixed:** `fakes.FakeChatModel` streamed text but dropped tool calls, so a streamed turn that used a tool broke; it now sends them as a chunk like a real model.
- **Tests:** `test_stream_*` (agent), `test_ask_stream_*` (session), `test_words_appear_one_at_a_time` and friends (page), `test_the_write_your_own_words_reminder_...`. The typing effect itself was checked by sampling the real page in headless Chrome, not by an automated test.
