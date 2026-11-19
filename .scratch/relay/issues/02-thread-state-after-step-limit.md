Status: needs-triage

# After the step limit the agent starts a new thread, but the page does not say so

Partly fixed (2026-11-17): `Session.ask` (relay/session.py) starts a NEW agent thread when the agent hits its step limit, because the old thread may end mid tool-call and break the next model call. Covered by `test_hitting_the_step_limit_starts_a_new_thread`.

Still open: the page keeps showing the old conversation, but the agent has forgotten it. The employee is not told. Idea: show a short note such as "I lost track of this conversation, so I've started fresh" and clear the chat, or start a new chat on screen.
