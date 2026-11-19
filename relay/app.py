"""The Relay chat page: the agent behind a desktop chat layout (decision D7: Gradio).

    python relay/app.py      then open http://127.0.0.1:7860

Sign in as a fake employee (sidebar), ask a question. Relay answers in plain English with checked sources.
"What Relay did" lists the tools it called. A ticket Relay prepares shows a Confirm / Cancel card: only your click
creates it (decision D28).

Design: the logic lives in session.py (per-tab state) and agent.py; this file only wires widgets to it. The look comes
from search_page.py, the retrieval tester, which stays available (`python relay/search_page.py`).
"""
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import ingest  # noqa: E402
import search_page  # noqa: E402
from search_page import CSS, employee_choices, greeting, load_employees, render_recents, theme  # noqa: E402

NO_STEPS = "_Relay has not used any tools yet._"
NO_TOOLS_NEEDED = "_No tools were needed for this answer._"
THINKING = "_Thinking…_"  # placeholder assistant bubble while the model works
WORD_PAUSE = 0.035  # seconds between words of a streamed reply, roughly 28 words a second: quick, but readable as typing

# Enter sends, Shift+Enter adds a new line (decision D33). Gradio's own textbox does the opposite for a multi-line box:
# Enter adds a line and only Shift+Enter submits. The listener is on `document` in the capture phase, so it still works
# after Gradio re-renders the textbox and runs before Gradio's own key handling. `isComposing` skips the Enter that
# confirms a character in an input method (Japanese, Chinese...), which must not send.
ENTER_TO_SEND_JS = """() => {
  // Both events: Gradio's textbox submits on `keypress`, and we send on `keydown`.
  for (const type of ['keydown', 'keypress']) {
    document.addEventListener(type, (e) => {
      if (e.key !== 'Enter' || e.isComposing || !e.target.matches || !e.target.matches('#composer textarea')) return;
      e.stopPropagation();           // Gradio never sees Enter or Shift+Enter, so its own "Shift+Enter submits" is off
      if (!e.shiftKey) {
        e.preventDefault();          // no new line; send instead (once: on keydown only)
        if (type === 'keydown') document.querySelector('#send').click();
      }                              // with Shift: no preventDefault, so the browser inserts the new line
    }, true);
  }
}"""

EXTRA_CSS = """
#ticket { background: var(--surface) !important; border: 1px solid var(--accent) !important; border-radius: 16px;
          padding: 14px 18px !important; gap: 10px !important; flex: 0 0 auto !important; }
#ticket p { margin: 0 0 4px; }
#confirm { background: var(--accent) !important; color: #fff !important; border: none !important; border-radius: 999px !important; }
#cancel { background: transparent !important; border: 1px solid var(--border) !important; border-radius: 999px !important;
          color: var(--text) !important; }
#steps { font-size: 13px; }
#steps blockquote { color: var(--muted); border-left: 3px solid var(--border); margin: 4px 0 12px; padding-left: 10px; }
"""


# ---------- Rendering (pure functions, tested without a browser) ----------
def render_steps(steps: list[dict]) -> str:
    """Markdown list of the tools the agent called, with a short preview of each result."""
    if not steps:
        return NO_TOOLS_NEEDED
    blocks = []
    for i, step in enumerate(steps, start=1):
        args = ", ".join(f"{k}={v!r}" for k, v in step["args"].items()) or "no arguments"
        preview = " ".join(step["result"].split())
        if len(preview) > 160:
            preview = preview[:160] + "…"
        blocks.append(f"**{i}. {step['tool']}**({args})\n> {preview}")
    return "\n\n".join(blocks)


def word_prefixes(shown: str, target: str, complete: bool) -> list[str]:
    """The texts to show, one after another, so `shown` grows to `target` one word at a time (a typing effect).

    While the model is still writing (`complete=False`) its last word may be half-arrived, so it is held back until a
    space follows it. If `target` does not continue `shown` (e.g. the verified reply dropped a bad citation), there is
    nothing to type: the new text simply replaces the old.
    """
    if not complete:
        cut = max(target.rfind(" "), target.rfind("\n"))
        target = target[: cut + 1]
    if not target:
        return []
    if not target.startswith(shown):
        return [target]
    return [target[: m.end()] for m in re.finditer(r"\S+\s*", target) if m.end() > len(shown)]


def message_text(message: dict) -> str:
    """A chat message's text. Gradio may give `content` as a plain string or as a list of {"type": "text"} blocks."""
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict))


def render_ticket_card(pending: Any) -> str:
    return (
        f"**Ready to raise a ticket for {pending.department.upper()}**\n\n"
        f"> {pending.summary}\n\nNothing is created until you confirm."
    )


# ---------- The page ----------
def build_app(
    make_session: Callable[[str], Any],
    employees: dict[str, dict] | None = None,
    registry: dict | None = None,
    word_pause: float = WORD_PAUSE,
):
    """`make_session(employee_id)` builds one Session (see session.py); Gradio calls it once per browser tab.
    `word_pause` is the delay between words of a streamed reply; tests pass 0."""
    import gradio as gr

    employees = employees or load_employees()
    registry = registry or ingest.load_registry()
    first = next(iter(employees.values()))
    sessions: dict[str, Any] = {}  # one Session per browser tab, keyed by Gradio's session_hash

    def session_for(request) -> Any:
        """The Session of the tab that made this request, created on first use. Not kept in gr.State, because Gradio
        deep-copies State values and a compiled agent graph cannot be copied."""
        key = request.session_hash if request is not None else "local"
        if key not in sessions:
            sessions[key] = make_session(first["id"])
        return sessions[key]

    def screen(history: list):
        """Greeting while the conversation is empty, the conversation otherwise."""
        return gr.HTML(visible=not history), gr.Chatbot(value=history, visible=bool(history))

    def ticket_card(session):
        pending = session.pending()
        return gr.Column(visible=pending is not None), gr.Markdown(value=render_ticket_card(pending) if pending else "")

    # Sending is TWO events chained with .then (decision D32). Step 1 is instant: it shows the question, a "Thinking…"
    # bubble and clears the box. Step 2 is the slow model call and only swaps the bubble for the answer. If it were
    # one event, Gradio would paint its "processing | 1.6/4.2s" overlay over every output until the model replied.
    def on_send(query: str, history: list, asked: list):
        history, asked = list(history or []), list(asked or [])
        if history and message_text(history[-1]) == THINKING:
            # An answer is still being fetched. A second send now would make two events fight over the chat, so ignore
            # it; the typed text stays in the box. (Pressing Enter makes this easy to do by accident.)
            return gr.skip(), gr.skip(), gr.skip(), gr.skip(), gr.skip()
        if not query.strip():
            return (*screen(history), render_recents(asked), asked, query)
        history += [{"role": "user", "content": query}, {"role": "assistant", "content": THINKING}]
        asked.append(query)
        return (*screen(history), render_recents(asked), asked, "")

    def on_answer(history: list, request: gr.Request):
        """Step 2: answer the question that is waiting behind the "Thinking…" bubble, if there is one. A generator:
        each `yield` is one screen update, so the reply is typed out word by word as the model writes it (D34)."""
        history = list(history or [])
        if len(history) < 2 or message_text(history[-1]) != THINKING:
            yield gr.skip(), gr.skip(), gr.skip(), gr.skip()  # nothing was waiting (e.g. an empty question)
            return
        session = session_for(request)

        def with_reply(text: str) -> list:
            return history[:-1] + [{"role": "assistant", "content": text}]

        shown, turn = "", None
        for item in session.ask_stream(message_text(history[-2])):
            if not isinstance(item, str):
                turn = item
                continue
            for text in word_prefixes(shown, item, complete=False):  # words so far; the model may still be mid-word
                yield with_reply(text), gr.skip(), gr.skip(), gr.skip()
                time.sleep(word_pause)
                shown = text
        for text in word_prefixes(shown, turn.reply, complete=True):  # the rest, e.g. the Sources list
            yield with_reply(text), gr.skip(), gr.skip(), gr.skip()
            time.sleep(word_pause)
        # If the agent had to give up, Session already started a new thread; the on-screen conversation carries on.
        yield (with_reply(turn.reply), render_steps(turn.steps), *ticket_card(session))

    def on_confirm(history: list, request: gr.Request):
        session = session_for(request)
        _, message = session.confirm()
        history = list(history or []) + [{"role": "assistant", "content": message}]
        return (*screen(history), *ticket_card(session))

    def on_cancel(history: list, request: gr.Request):
        session = session_for(request)
        message = session.cancel()
        history = list(history or []) + [{"role": "assistant", "content": message}]
        return (*screen(history), *ticket_card(session))

    def on_new_chat(request: gr.Request):
        session = session_for(request)
        session.new_chat()
        return (*screen([]), [], render_recents([]), NO_STEPS, *ticket_card(session))

    def on_employee_change(employee_id: str, request: gr.Request):
        session = session_for(request)
        session.sign_in(employee_id)  # new person: fresh conversation, their own pending tickets
        return (gr.HTML(value=greeting(session.employee), visible=True), gr.Chatbot(value=[], visible=False),
                [], render_recents([]), NO_STEPS, *ticket_card(session))

    with gr.Blocks(title="Relay", fill_width=True) as demo:
        asked_state = gr.State([])
        with gr.Row(elem_id="app"):
            with gr.Column(elem_id="sidebar", scale=0, min_width=272):
                gr.Markdown("Relay", elem_id="brand")
                new_chat = gr.Button("＋  New chat", elem_id="newchat")
                gr.Markdown("Recents", elem_id="recents-label")
                recents = gr.Markdown(render_recents([]), elem_id="recents")
                who = gr.Dropdown(
                    employee_choices(employees, registry), value=first["id"], label="Signed in as (fake)", elem_id="who",
                )
            with gr.Column(elem_id="main"):
                with gr.Column(elem_id="center"):
                    hero = gr.HTML(greeting(first))
                    chat = gr.Chatbot(value=[], show_label=False, height="58vh", elem_id="chat", visible=False,
                                      render_markdown=True)
                    with gr.Column(elem_id="ticket", visible=False) as ticket_col:
                        ticket_md = gr.Markdown()
                        with gr.Row():
                            confirm_btn = gr.Button("Confirm ticket", elem_id="confirm")
                            cancel_btn = gr.Button("Cancel", elem_id="cancel")
                    with gr.Column(elem_id="composer"):
                        query = gr.Textbox(placeholder="How can Relay help you today?", lines=2, max_lines=8,
                                           show_label=False, container=False)
                        with gr.Row():
                            send = gr.Button("↑", elem_id="send", variant="primary")
                    with gr.Accordion("What Relay did", open=False, elem_id="applied"):
                        steps_md = gr.Markdown(NO_STEPS, elem_id="steps")

        # The Chatbot itself is passed in as the conversation so far; handlers return its next value.
        # show_progress="hidden": no spinner or timer over the chat, recents or composer; the Thinking bubble is the cue.
        send_outputs = [hero, chat, recents, asked_state, query]
        answer_outputs = [chat, steps_md, ticket_col, ticket_md]
        for trigger in (send.click, query.submit):
            trigger(on_send, [query, chat, asked_state], send_outputs, show_progress="hidden").then(
                on_answer, [chat], answer_outputs, show_progress="hidden"
            )

        card_outputs = [hero, chat, ticket_col, ticket_md]
        confirm_btn.click(on_confirm, [chat], card_outputs)
        cancel_btn.click(on_cancel, [chat], card_outputs)

        reset_outputs = [hero, chat, asked_state, recents, steps_md, ticket_col, ticket_md]
        new_chat.click(on_new_chat, [], reset_outputs)
        who.change(on_employee_change, [who], reset_outputs)
        demo.unload(lambda request: sessions.pop(request.session_hash, None))  # free a closed tab's session
    return demo


def main():
    import backends
    import real
    import session as session_mod
    import tickets

    employees, registry = load_employees(), ingest.load_registry()
    model, store = real.make_real_model(), real.make_real_store()
    desk = tickets.TicketDesk(backends.FakeTicketSystem())  # one shared fake ticket system; pending tickets are per employee
    hr = backends.FakeHRSystem.from_file()

    def make_session(employee_id: str):
        return session_mod.Session(model, store, desk, hr, employees, registry, employee_id)

    build_app(make_session, employees, registry).launch(
        server_name="127.0.0.1", server_port=7860, css=CSS + EXTRA_CSS, theme=theme(), js=ENTER_TO_SEND_JS
    )


if __name__ == "__main__":
    main()
