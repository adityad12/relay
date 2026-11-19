Status: needs-triage

# Keep chat history and let the employee reopen an old chat (memory design, not built)

Asked 2026-11-19: "how can we implement memory ... keep the history of chats and get back to chatting anytime, continuing the old chat from where we left off". Design discussion only; nothing is implemented.

## What Relay remembers today

| What | Where it lives | Lifetime |
|---|---|---|
| The conversation the model sees | LangGraph `MemorySaver` checkpointer (`relay/agent.py:154`), one history per `thread_id` | Lost on server restart |
| Which conversation is current | `Session.thread_id` (`relay/session.py:33`); New chat and sign-in make a new one (`session.py:48-49`) | Lost on restart or tab close |
| The sessions | `sessions` dict (`relay/app.py:121`), keyed by browser tab | Lost on restart; not freed on tab close (ticket 07) |
| Recents list and on-screen chat | `gr.State` and the Chatbot in the tab (`app.py:205`) | Lost on refresh |

Within one chat the model already remembers earlier turns. Nothing survives a restart or refresh, and an old chat cannot be reopened.

## Kinds of memory

1. Short-term: the current conversation's messages (what `MemorySaver` does).
2. Long-term across chats: facts about a person, in a LangGraph store keyed by employee id, not thread. Optional; has privacy questions.
3. Summary: a rolling summary plus the last few turns, so long threads fit the context. Needed only when chats get long.
4. Retrieved: search past chats like `search_docs` searches documents. Rarely worth it at this size.
5. Knowledge: the company documents in Chroma. Already exists; not chat memory.

"Resume where we left off" needs kind 1 made durable, plus a way to list and reopen chats.

## Three pieces to build

1. **Durable model memory.** Swap `MemorySaver` for a database checkpointer. `build_agent` already takes a `checkpointer` argument (`agent.py:109`). Options: SQLite file (simple, one machine), Postgres (real deployment, many users), keep in-memory for tests.
2. **A list of chats.** A small table: `chat_id (= thread_id), employee_id, title, created_at, updated_at`. Recents reads from it instead of `gr.State`. Title: the first question, or a one-line model summary later.
3. **Reopening a chat.** Clicking a recent sets `Session.thread_id`, loads that thread's messages from the checkpointer, converts them to Gradio chat format (show only the human and final answer messages, not tool calls and results), and the next question continues in the same thread.

## Decisions needed before building (options, no choice made)

- **Storage:** SQLite (fits fake data, one machine) vs Postgres (several people, real sign-in).
- **Who can see which chat:** key every chat by the signed-in employee id and filter every list and load by it, or one employee could open another's chat. Same rule as D9, applied to history.
- **Privacy and retention:** stored chats will hold HR and salary answers, some from restricted documents. Decide how long to keep them and whether people can delete them. If someone's access later changes, their old chat still contains what they were told.
- **Stale answers:** a resumed chat shows answers from older documents, which the model reads as fact. Keep and accept, or label old messages with their date.
- **Long-term personal memory:** do we want it at all? The model could save something wrong or sensitive. If yes, make it visible and editable by the employee.
- **Long chats:** without summarising, cost and delay grow (and replies are already slow, ticket 08). A simple first rule: send only the last N messages to the model, store everything.
- **Pending ticket confirmations:** a pending ticket belongs to the employee in the desk, not the chat (D28). Decide whether a reopened chat should bring back a stale "ready to confirm" card. Suggested: no.

## Suggested order

1. SQLite checkpointer (restart survival, almost no new code).
2. `chats` table; Recents reads from it, filtered by employee.
3. Click a recent to reopen it.
4. Later, only if needed: last-N trimming or summaries, then long-term memory.

Related: ticket 07 (sessions not freed on tab close), ticket 08 (latency), decisions D9, D28, D31.
