Status: needs-triage

# Agent does not say a department is unavailable; offers an HR ticket instead

Found by `relay/smoke_real_agent.py` (2026-11-17), Gemini 3.5 flash lite.

Priya (SDE) asks "How does engagement onboarding work for FPS?". FPS is members-only (D25), so it is not in her department list. The system prompt (rule 5) says to tell her the department is not available to her. The model instead replied "I could not find information... in the company documents. Would you like me to raise a ticket with HR?".

Safe: no FPS content leaked and no ticket was created. Wrong: the message is misleading and points her to the wrong department.

Ideas: check this case in the step 6 test set; make the refusal deterministic in code (detect a department name the employee may not use before the model answers) instead of relying on the prompt; or try a stronger model.
