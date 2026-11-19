Status: needs-triage

# Answers take 10-30 s, almost all of it in the Gemini model calls

Measured 2026-11-19 with the real `gemini-3.5-flash-lite` and the fake company data (scratch scripts, not in the repo):

| What | Time |
|---|---|
| Startup: model + Chroma + "index missing chunks" check | 5.7-8.4 s (once, not per question) |
| `search_docs` (embedding + Chroma) | 0.3-0.4 s |
| Model call that decides to call a tool | 13.7-17.4 s |
| Model call that writes the answer | 9.0-10.0 s |
| One question end to end ("annual leave") | 23-28 s |
| "hi" (one model call, no tools) | 10.6-16.3 s |
| Raw call, 5 output tokens, `thinking_level="minimal"`, no agent at all | 8.8-9.3 s |
| Raw call, default settings | 503 "model is currently experiencing high demand" (twice, under 1.1 s) |

So our own code (search, graph, citation check) is under half a second. The model endpoint is slow and was returning 503s. `real.make_real_model` uses `max_retries=3`, which probably hides 503s as retries with backoff (not measured separately).

Observations, not yet acted on:
- `thinking_level="low"` helped only a little (about 17 -> 14 s and 10 -> 9 s); "minimal" could not be compared because of the 503.
- Every document question costs TWO model calls (decide to search, then answer) by design (D19).
- `temperature=0` is ignored by this model (warning in the log: "uses fixed sampling defaults"); harmless, but misleading.
- `gemini-2.5-flash-lite` returned 404 for this key.
- Only a handful of calls at one time of day: re-measure before drawing firm conclusions.

Options to weigh (no choice made): (a) `thinking_level` low/minimal; (b) another model or API tier; (c) fewer model calls, e.g. retrieve first and answer in one call (changes D19's agent shape); (d) stream the answer so words appear sooner; (e) lower `max_retries` so a 503 fails fast.
