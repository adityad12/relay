Status: needs-triage

# Two errors in the chat page's server log (2026-11-17, end of day)

User reported "there is an error" on the new chat page. The server log (`relay/app_server.log`, git-ignored) shows:

1. `AttributeError: 'NoneType' object has no attribute 'session_hash'` (twice). Cause (certain, my bug): in `relay/app.py` the cleanup handler `demo.unload(lambda request: sessions.pop(request.session_hash, None))` has an untyped `request` parameter, so Gradio does not inject the request and it is None. It fires when a tab closes or reloads. Effect: noisy log, and closed tabs' sessions are never freed. Fix: define it as a function with `request: gr.Request`. Add a test.
2. `pydantic ValidationError for ChatbotDataMessages: Input should be a valid list, input_value='it'` (once). Hypothesis (unconfirmed): a browser tab left open from the OLD search page (which had a Department dropdown whose value was "it") reconnected to the restarted server and sent its old form data to the new handlers, so the department string landed in the Chatbot input. A refresh should clear it. Not yet reproduced; the user's exact on-screen error is unknown.

Next step: ask the user what the error looked like on screen (message text or screenshot) and whether it appeared in a tab opened before the page was restarted.
