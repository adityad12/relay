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

### D22. Fake-data format: YAML registry, Markdown documents with front matter
- **Date:** 2026-11-16 · **Status:** Proposed (HR drafted; awaiting your review before the other 11)
- **Options:** (a) YAML registry + Markdown docs with a front-matter block (`title`, `department`, `audience`); (b) JSON registry + a sidecar metadata file per document; (c) PDFs like `exercises/docs_agent/docs/docs.pdf`.
- **Choice:** (a). Reasons: one file per document keeps its metadata next to its text, so they can't drift apart; YAML allows comments (the registry explains itself); Markdown is easy to read and review. PDFs add page-extraction work that teaches nothing new here (you already did that in `exercises/`), though D12's "(source, page)" label would then become "(source, section)" for now.
- **Files:** `relay/registry.yaml`, `relay/docs/<department-id>/*.md`, `relay/test_fake_data.py`.
- **Gotcha found while testing:** an unquoted YAML value containing `: ` is parsed as a nested mapping (Finance's `covers` line); values with colons must be quoted.
- **Ticket:** D21 says "13 departments" but the glossary lists 12; Relay uses 12 plus the `company-wide` folder (possibly the origin of 13). Please confirm.
