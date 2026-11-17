"""A chat-style web page to try Relay's document search (decision D7: Gradio).

    python relay/search_page.py      then open http://127.0.0.1:7860

Desktop layout: a sidebar (new chat, this session's questions, who is signed in) and a wide centred
area (greeting, then the conversation, with the composer below). Sign in as a fake employee, pick a
department, ask a question. There is NO language model yet: the "answer" is the related passages.
The rules are enforced in retrieval.py, not here:
  - which departments you may search (D25), the department scope (D13), the audience wall (D11),
  - and a relevance cutoff, so unrelated passages are never shown (D26).

Design: logic lives in plain functions that tests call directly (`run_search`, `render_results`,
`department_choices`, `employee_choices`, `greeting`, `render_recents`); `build_app` only wires them
to widgets, so the same layout can later host the real agent.
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import ingest  # noqa: E402
import retrieval  # noqa: E402

EMPLOYEES_PATH = BASE / "employees.yaml"
NOTHING_FOUND = "_No related documents._"
EMPTY_RECENTS = "_Your questions will appear here._"


# ---------- Logic (tested without a browser) ----------
def load_employees(path: Path = EMPLOYEES_PATH) -> dict[str, dict]:
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))["employees"]
    return {r["id"]: r for r in rows}


def short_name(department: dict) -> str:
    """'SDE (Software Development Engineering)' -> 'SDE'."""
    return department["name"].split(" (")[0]


def department_choices(employee: dict, registry: dict) -> list[tuple[str, str]]:
    """(label, id) pairs this employee may search. The same rule the search itself enforces (D25)."""
    allowed = set(retrieval.allowed_departments(employee, registry))
    return [(short_name(d), d["id"]) for d in registry["departments"] if d["id"] in allowed]


def employee_choices(employees: dict[str, dict], registry: dict) -> list[tuple[str, str]]:
    names = {d["id"]: short_name(d) for d in registry["departments"]}
    return [(f"{e['name']} · {names[e['department']]}", e["id"]) for e in employees.values()]


def run_search(
    store: Any, employee: dict, department: str, query: str, k: int = 4,
    registry: dict | None = None, max_distance: float | None = retrieval.MAX_DISTANCE,
) -> dict:
    """Search as `employee`. Returns the filter used and the related hits (possibly none)."""
    if not query.strip():
        raise ValueError("Type a question first.")
    where = retrieval.build_filter(department, employee, registry)  # also checks department access
    hits = retrieval.search_chunks(store, query, department, employee, k, max_distance)
    return {
        "employee": employee["name"],
        "groups": employee["groups"],
        "filter": where,
        "results": [
            {
                "title": h.metadata["title"],
                "source": h.metadata["source"],
                "department": h.metadata["department"],
                "page": h.metadata["page"],
                "text": h.page_content,
            }
            for h in hits
        ],
    }


def render_results(view: dict) -> str:
    """Markdown for the answer bubble: each passage labelled with title, file and page (D12)."""
    if not view["results"]:
        return NOTHING_FOUND
    cards = [
        f"**{r['title']}**  \n`{r['source']}` · page {r['page']} · {r['department']}\n\n> "
        + r["text"].replace("\n", "\n> ")
        for r in view["results"]
    ]
    return "\n\n---\n\n".join(cards)


def greeting(employee: dict, hour: int | None = None) -> str:
    """HTML for the heading above the composer, e.g. 'Good afternoon, Priya'."""
    hour = datetime.now().hour if hour is None else hour
    salutation = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    return f"<div class='hero'><span class='spark'>✦</span><h1>{salutation}, {employee['name'].split()[0]}</h1></div>"


def render_recents(asked: list[str], limit: int = 8) -> str:
    """Markdown list of this session's questions, newest first."""
    if not asked:
        return EMPTY_RECENTS
    short = [q if len(q) <= 34 else q[:33] + "…" for q in reversed(asked[-limit:])]
    return "\n".join(f"- {q}" for q in short)


# ---------- Real store (network, API key) ----------
def make_real_store():
    """Chroma on disk with real Gemini embeddings. Indexes any chunks not stored yet."""
    import os

    from dotenv import load_dotenv
    from langchain_chroma import Chroma
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    load_dotenv(BASE / ".env")
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("Put GEMINI_API_KEY in relay/.env (it is git-ignored).")
    store = Chroma(
        collection_name="relay-docs",
        embedding_function=GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001"),
        persist_directory=str(BASE / "chroma_db"),
    )
    chunks, ids = ingest.load_chunks()
    ingest.index_missing(store, chunks, ids)
    return store


# ---------- Look and feel ----------
CSS = """
:root { --bg:#ffffff; --sidebar:#f7f7f6; --surface:#ffffff; --text:#1f1e1d; --muted:#73726c;
        --border:#e5e5e3; --accent:#c96442; --hover:#efefed; --thumb:rgba(0,0,0,0.20); --thumb-hover:rgba(0,0,0,0.38); }
.dark { --bg:#262624; --sidebar:#1f1e1d; --surface:#30302e; --text:#faf9f5; --muted:#a6a39a;
        --border:#3d3d3a; --accent:#d97757; --hover:#2d2c2a; --thumb:rgba(255,255,255,0.20); --thumb-hover:rgba(255,255,255,0.38); }
html, body, gradio-app, .gradio-container, .app, .main, .wrap, .contain { background: var(--bg) !important; color: var(--text); }
.gradio-container { max-width: none !important; padding: 0 !important; margin: 0 !important; }
.gradio-container > .main, .gradio-container .main .wrap, .gradio-container .fillable { padding: 0 !important; }
footer { display: none !important; }

/* Natural scrollbars: thin, no arrows, transparent track, a soft rounded thumb that darkens on hover. */
/* Chrome and Edge ignore the ::-webkit-scrollbar rules below if these standard properties are set, so only
   browsers without ::-webkit-scrollbar (Firefox) get them. */
@supports not selector(::-webkit-scrollbar) { * { scrollbar-width: thin; scrollbar-color: var(--thumb) transparent; } }
::-webkit-scrollbar { width: 10px; height: 10px; background: transparent; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background-color: var(--thumb); border-radius: 999px; border: 3px solid transparent;
                            background-clip: content-box; }
::-webkit-scrollbar-thumb:hover { background-color: var(--thumb-hover); background-clip: content-box; }
::-webkit-scrollbar-button, ::-webkit-scrollbar-corner { display: none; width: 0; height: 0; }

/* Gradio draws its own boxes and fills; switch them off with its colour variables. */
#sidebar, #main { --block-background-fill: transparent; --background-fill-primary: transparent;
                  --background-fill-secondary: transparent; --block-border-width: 0px; --panel-border-width: 0px;
                  --input-border-width: 0px; --input-background-fill: transparent; --input-shadow: none;
                  --input-shadow-focus: none; --block-shadow: none; --block-padding: 0px;
                  --block-label-background-fill: transparent; --block-label-border-width: 0px;
                  --block-label-text-color: var(--muted); --block-label-padding: 0px 0px 6px; }

#app { gap: 0 !important; min-height: 100vh; flex-wrap: nowrap !important; align-items: stretch; }

/* ---- sidebar ---- */
#sidebar { flex: 0 0 272px !important; min-width: 272px !important; max-width: 272px; background: var(--sidebar) !important;
           border-right: 1px solid var(--border) !important; padding: 18px 14px !important; gap: 10px !important;
           min-height: 100vh; }
#brand, #brand * { font-family: Georgia, 'Times New Roman', serif !important; font-size: 26px !important;
                   letter-spacing: -0.01em; margin: 0 !important; color: var(--text); }
#newchat { justify-content: flex-start; background: transparent !important; color: var(--accent) !important;
           border: none !important; box-shadow: none !important; font-weight: 600; border-radius: 10px !important;
           text-align: left; padding: 10px 12px !important; }
#newchat:hover { background: var(--hover) !important; }
#recents-label, #recents-label * { color: var(--muted) !important; font-size: 12px !important; margin: 14px 0 0 4px !important;
                                    text-transform: uppercase; letter-spacing: 0.06em; }
#recents, #recents * { color: var(--text); font-size: 14px; }
#recents ul { list-style: none; padding: 0 4px; margin: 0; }
#recents li { padding: 7px 8px; border-radius: 8px; color: var(--text); }
#recents li:hover { background: var(--hover); }
#recents em { color: var(--muted); padding-left: 4px; }
#sidebar { display: flex !important; flex-direction: column !important; height: 100vh; position: sticky; top: 0; overflow-y: auto; overflow-x: hidden; }
/* Gradio adds an `auto-margin` class that centres blocks sideways; reset it, then pin the account chip to the bottom. */
#who, #dept { margin: 0 !important; background: transparent !important; border: none !important; }
#who { position: absolute !important; left: 14px; right: 14px; bottom: 18px; }
#who *, #dept * { background-color: transparent !important; }
#who .secondary-wrap { background-color: var(--hover) !important; border-radius: 12px !important; }
/* The list that opens under a dropdown must be solid: the rule above makes everything inside transparent.
   Gradio's markup: a wrapper `.options` around `ul.option-list > li.item`. */
#who .options, #dept .options, #who ul.option-list, #dept ul.option-list { background-color: var(--surface) !important; }
#who .options, #dept .options { border: 1px solid var(--border) !important; border-radius: 12px !important;
        box-shadow: 0 8px 28px rgba(0,0,0,0.14) !important; z-index: 1000; overflow: hidden; }
#who ul.option-list, #dept ul.option-list { padding: 6px !important; }
#who li.item, #dept li.item { border-radius: 8px; color: var(--text); }
#who li.item:hover, #dept li.item:hover, #who li.item.active, #dept li.item.active { background-color: var(--hover) !important; }
#who li.item.selected, #dept li.item.selected { background-color: var(--hover) !important; font-weight: 600; }

/* ---- main area ---- */
#main { padding: 0 32px !important; justify-content: center; align-items: center; min-height: 100vh; }
#center { width: 100%; max-width: 720px; margin: 0 auto; gap: 18px !important; }
#center > * { flex: 0 0 auto !important; }
.hero { display: flex; align-items: center; justify-content: center; gap: 14px; padding: 8px 0 4px; margin-top: 20vh; }
.hero h1 { font-family: Georgia, 'Times New Roman', serif; font-weight: 400; font-size: 40px; margin: 0;
           color: var(--text); letter-spacing: -0.01em; }
.hero .spark { color: var(--accent); font-size: 34px; line-height: 1; }

#chat { background: transparent !important; border: none !important; }

#composer { background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: 24px;
            padding: 14px 18px 12px !important; box-shadow: 0 2px 16px rgba(0,0,0,0.07); gap: 8px !important; }
#composer { flex: 0 0 auto !important; height: auto !important; min-height: 0 !important; }
#composer > * { flex: 0 0 auto !important; min-height: 0 !important; }
#composer textarea { font-size: 16px; line-height: 1.5; min-height: 56px !important; max-height: 220px; resize: none; }
#composer .row { justify-content: space-between; align-items: center; flex-wrap: nowrap; }
#dept { flex: 0 0 auto !important; width: 200px; min-width: 200px; margin-right: auto !important; }
#dept input { font-size: 13px; }
#dept .secondary-wrap { background-color: var(--hover) !important; border-radius: 999px !important; }
#send { border-radius: 999px !important; min-width: 40px !important; max-width: 40px; height: 40px; padding: 0 !important;
        background: var(--accent) !important; color: #fff !important; border: none !important; margin-left: auto; }
#applied, #applied * { overflow-x: hidden !important; }
#applied { font-size: 13px; background: transparent !important; border: 1px solid var(--border) !important;
           border-radius: 12px; }

@media (max-width: 820px) { #sidebar { display: none !important; } }
"""


def build_app(store: Any, employees: dict[str, dict] | None = None, registry: dict | None = None,
              initial_history: list | None = None):
    import gradio as gr

    employees = employees or load_employees()
    registry = registry or ingest.load_registry()
    first = next(iter(employees.values()))
    first_choices = department_choices(first, registry)
    history0 = initial_history or []

    def screen(history: list):
        """Greeting when the conversation is empty, the conversation otherwise."""
        return gr.HTML(visible=not history), gr.Chatbot(value=history, visible=bool(history))

    def on_employee_change(employee_id: str):
        """New sign-in: department list for this employee, a fresh conversation, no recents."""
        employee = employees[employee_id]
        choices = department_choices(employee, registry)
        _, chat = screen([])
        return (
            gr.Dropdown(choices=choices, value=choices[0][1]),
            gr.HTML(value=greeting(employee), visible=True), chat,
            render_recents([]), [], {},
        )

    def on_new_chat():
        hero, chat = screen([])
        return hero, chat, {}

    def on_send(employee_id: str, department: str, query: str, history: list, asked: list):
        history, asked = list(history or []), list(asked or [])
        if not query.strip():
            hero, chat = screen(history)
            return hero, chat, render_recents(asked), asked, query, {}
        try:
            view = run_search(store, employees[employee_id], department, query, registry=registry)
            reply, applied = render_results(view), view["filter"]
        except ValueError as err:  # e.g. a department this employee may not search
            reply, applied = f"_{err}_", {}
        history += [{"role": "user", "content": query}, {"role": "assistant", "content": reply}]
        asked.append(query)
        hero, chat = screen(history)
        return hero, chat, render_recents(asked), asked, "", applied

    with gr.Blocks(title="Relay", fill_width=True) as demo:
        asked_state = gr.State([])
        with gr.Row(elem_id="app"):
            with gr.Column(elem_id="sidebar", scale=0, min_width=272):
                gr.Markdown("Relay", elem_id="brand")
                new_chat = gr.Button("＋  New chat", elem_id="newchat")
                gr.Markdown("Recents", elem_id="recents-label")
                recents = gr.Markdown(render_recents([]), elem_id="recents")
                who = gr.Dropdown(
                    employee_choices(employees, registry), value=first["id"], label="Signed in as (fake)",
                    elem_id="who",
                )
            with gr.Column(elem_id="main"):
                with gr.Column(elem_id="center"):
                    hero = gr.HTML(greeting(first), visible=not history0)
                    chat = gr.Chatbot(
                        value=history0, show_label=False, height="58vh", elem_id="chat", visible=bool(history0),
                        render_markdown=True,
                    )
                    with gr.Column(elem_id="composer"):
                        query = gr.Textbox(
                            placeholder="How can Relay help you today?", lines=2, max_lines=8,
                            show_label=False, container=False,
                        )
                        with gr.Row():
                            department = gr.Dropdown(
                                first_choices, value=first_choices[0][1], label="Department",
                                elem_id="dept", container=False,
                            )
                            send = gr.Button("↑", elem_id="send", variant="primary")
                    with gr.Accordion("What the code enforced", open=False, elem_id="applied"):
                        applied_filter = gr.JSON(label="Filter applied to this search")

        send_inputs = [who, department, query, chat, asked_state]
        send_outputs = [hero, chat, recents, asked_state, query, applied_filter]
        send.click(on_send, send_inputs, send_outputs)
        query.submit(on_send, send_inputs, send_outputs)
        new_chat.click(on_new_chat, [], [hero, chat, applied_filter])
        who.change(on_employee_change, [who], [department, hero, chat, recents, asked_state, applied_filter])
    return demo


def theme():
    import gradio as gr

    return gr.themes.Base(
        primary_hue="orange", neutral_hue="stone",
        font=[gr.themes.Font("ui-sans-serif"), gr.themes.Font("system-ui"), gr.themes.Font("sans-serif")],
    )


def main():
    build_app(make_real_store()).launch(server_name="127.0.0.1", server_port=7860, css=CSS, theme=theme())


if __name__ == "__main__":
    main()
