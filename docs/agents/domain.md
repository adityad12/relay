# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

Layout: **single-context**, with the domain docs living in `relay/` (the Relay project), not at the repo root.

## Before exploring, read these

- **`relay/GLOSSARY.md`**: the project's vocabulary (Request, Ticket, Department, and so on).
- **`relay/DECISIONS.md`**: the decision log (D1, D2, ...). This repo's equivalent of `docs/adr/`. It is one combined file, not one file per decision. Read the decisions that touch the area you're about to work in.

If either file is missing, **proceed silently**. Don't flag its absence; don't suggest creating it upfront. The `/domain-modeling` skill creates and updates them when terms or decisions actually get resolved.

New decisions are appended to `relay/DECISIONS.md` as the next `D<n>` entry (options, choice, reasons, status), not written as separate ADR files.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `relay/GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids (for example, say "Request" not "question", "Employee" not "user").

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag decision conflicts

If your output contradicts an existing decision in `relay/DECISIONS.md`, surface it explicitly rather than silently overriding:

> _Contradicts D13 (one index, every chunk tagged by department), but worth reopening because…_
