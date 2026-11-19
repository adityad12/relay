"""One browser tab's state: who is signed in, the conversation, and ticket confirmation (decisions D9, D10, D28).

A Session owns its own agent so that "who is signed in" is per tab. Two people using the page at once must never
share an identity, so it is NOT a global. The page (app.py) only calls these methods; every rule lives here or below.

Confirm and cancel are methods of the Session, called by the page's buttons. They are not tools: the model has no way
to call them (decision D28).
"""
import uuid
from typing import Any, Iterator

import agent
import retrieval
import tools


class Session:
    def __init__(
        self,
        model: Any,
        store: Any,
        desk: Any,
        hr: Any,
        employees: dict[str, dict],
        registry: dict,
        employee_id: str,
        web: Any = None,
        max_distance: float | None = retrieval.MAX_DISTANCE,
    ):
        self._employees = employees
        self._desk = desk
        self.employee = employees[employee_id]
        self.thread_id = self._new_thread_id()
        # get_employee reads self.employee at call time, so sign_in changes who the tools act for immediately.
        model_tools = tools.build_model_tools(
            store=store, desk=desk, hr=hr, get_employee=lambda: self.employee, max_distance=max_distance, web=web,
        )
        self._app = agent.build_agent(
            model, model_tools, lambda: self.employee, registry=registry, web_enabled=web is not None
        )

    # ---- identity and conversation ----
    def sign_in(self, employee_id: str) -> None:
        """Switch the signed-in employee. Starts a fresh conversation so nothing carries over between people."""
        self.employee = self._employees[employee_id]  # KeyError for an unknown id
        self.new_chat()

    def new_chat(self) -> None:
        self.thread_id = self._new_thread_id()

    @staticmethod
    def _new_thread_id() -> str:
        return uuid.uuid4().hex[:12]

    # ---- asking ----
    def ask(self, question: str) -> agent.TurnResult:
        try:
            turn = agent.run(self._app, question, self.thread_id)
        except Exception as err:  # model quota, network, a bad tool call: tell the employee, keep the session alive
            return agent.TurnResult(
                f"Sorry, I couldn't reach the assistant just now ({type(err).__name__}). Please try again in a moment.", []
            )
        if turn.reply == agent.GAVE_UP_REPLY:
            self.new_chat()  # the old thread may end mid tool-call and break the next call (issue 02)
        return turn

    def ask_stream(self, question: str) -> Iterator["str | agent.TurnResult"]:
        """Like `ask`, but yields the growing answer text, then the TurnResult last. Same failure handling as `ask`."""
        turn = None
        try:
            for item in agent.stream(self._app, question, self.thread_id):
                if isinstance(item, agent.TurnResult):
                    turn = item
                else:
                    yield item
        except Exception as err:
            turn = agent.TurnResult(
                f"Sorry, I couldn't reach the assistant just now ({type(err).__name__}). Please try again in a moment.", []
            )
        if turn.reply == agent.GAVE_UP_REPLY:
            self.new_chat()
        yield turn

    # ---- tickets: the employee's own decision, made on the page ----
    def pending(self):
        """The oldest ticket this employee has prepared but not yet confirmed, or None."""
        waiting = self._desk.pending_for(self.employee)
        return waiting[0] if waiting else None

    def confirm(self):
        """Create the pending ticket. Returns (ticket or None, message for the chat)."""
        pending = self.pending()
        if pending is None:
            return None, "There is nothing waiting for confirmation."
        try:
            ticket = self._desk.confirm(self.employee, pending.id)
        except (LookupError, PermissionError) as err:
            return None, f"That ticket could not be created: {err}"
        return ticket, f"Ticket {ticket.id} has been created for {ticket.owner}: {ticket.summary}"

    def cancel(self) -> str:
        pending = self.pending()
        if pending is None:
            return "There is nothing waiting for confirmation."
        self._desk.cancel(self.employee, pending.id)
        return "Cancelled. No ticket was created."
