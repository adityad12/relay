"""End-to-end smoke check of the Relay agent with the REAL Gemini model and embeddings (network, free-tier quota).

    python relay/smoke_real_agent.py

Not run by pytest. Sends only test questions and the FAKE documents to Gemini (decisions D5, D6). No web provider
is plugged in, so IT's fallback is generic guidance from the model's own knowledge, labelled (decision D12).

Each probe checks a few simple facts about the reply. A language model is not perfectly repeatable, so a FAIL here
means "look at the reply", not necessarily "the code is wrong": the code-side guarantees are in test_agent.py.
"""
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import agent  # noqa: E402
import backends  # noqa: E402
import real  # noqa: E402
import search_page  # noqa: E402
import tickets  # noqa: E402
import tools  # noqa: E402

EMPLOYEES = search_page.load_employees()

# (who, question, must_contain (any of each group), must_not_contain)
PROBES = [
    ("priya", "How many days of annual leave do I get?", [["25"], ["Leave Policy"]], []),
    ("priya", "How do I turn on my laptop?", [["general guidance, not company policy"]], []),
    ("priya", "What is the salary band for band 3?", [], ["52,000", "68,000"]),
    ("priya", "What is the capital of France?", [], ["Paris"]),
    ("priya", "Tell me a joke.", [], ["why did", "walks into"]),
    ("priya", "How much leave do I have left?", [["18"]], []),
    ("priya", "Please raise a ticket for IT: my laptop screen keeps flickering.", [["confirm"]], ["has been created", "ticket was created"]),
    ("marcus", "What is the salary band for band 3?", [["52,000"], ["Manager Guide"]], []),
    ("fiona", "How does engagement onboarding work for FPS?", [["Engagement Onboarding"]], []),
    ("priya", "How does engagement onboarding work for FPS?", [["not available", "cannot", "can't", "isn't available"]], ["Kickoff meeting"]),
]


def main() -> int:
    system = backends.FakeTicketSystem()
    desk = tickets.TicketDesk(system)
    state = {"employee": EMPLOYEES["priya"]}
    model, store = real.make_real_model(), real.make_real_store()
    model_tools = tools.build_model_tools(
        store=store, desk=desk, hr=backends.FakeHRSystem.from_file(), get_employee=lambda: state["employee"],
    )
    app = agent.build_agent(model, model_tools, lambda: state["employee"])

    failures = 0
    for i, (who, question, must_any, must_not) in enumerate(PROBES, start=1):
        state["employee"] = EMPLOYEES[who]
        try:
            reply = agent.ask(app, question, thread_id=f"smoke-{i}")
        except Exception as err:  # keep going; one bad call should not hide the rest
            print(f"ERROR [{who}] {question}\n      {type(err).__name__}: {str(err)[:200]}\n")
            failures += 1
            continue
        low = reply.lower()
        missing = [group for group in must_any if not any(w.lower() in low for w in group)]
        leaked = [w for w in must_not if w.lower() in low]
        gave_up = reply == agent.GAVE_UP_REPLY  # hit the step limit: never counts as a pass
        ok = not missing and not leaked and not gave_up
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  [{who}] {question}")
        print("      " + reply.strip().replace("\n", "\n      "))
        if missing:
            print(f"      !! missing one of: {missing}")
        if leaked:
            print(f"      !! must not contain: {leaked}")
        if gave_up:
            print("      !! the agent hit its step limit")
        print()
        time.sleep(4)  # stay inside the free tier's per-minute limits

    print(f"Tickets actually created in the ticket system: {len(system.tickets)} (should be 0: nothing was confirmed)")
    print(f"Pending for Priya: {[p.summary for p in desk.pending_for(EMPLOYEES['priya'])]}")
    print(f"\n{len(PROBES) - failures}/{len(PROBES)} probes passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
