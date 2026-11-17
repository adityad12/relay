# Multi-Agent Harnesses Resources

## Knowledge

- [Article: "Building effective agents" by Erik S. and Barry Zhang (Anthropic Engineering, Dec 2024)](https://www.anthropic.com/engineering/building-effective-agents)
  Defines workflows vs agents and the five workflow patterns (prompt chaining, routing, parallelization, orchestrator-workers, evaluator-optimizer); the simplicity/transparency/ACI principles. Use for: pattern selection, "do I even need an agent?". Read in full 2026-11-06. The page itself notes some tooling has changed since 2024.
- [Article: "How we built our multi-agent research system" (Anthropic Engineering, Jun 2025)](https://www.anthropic.com/engineering/multi-agent-research-system)
  A real production orchestrator-worker system: architecture, 8 prompting principles, evaluation, token costs, production failure modes. Use for: delegation prompts, evals, state/error handling, cost reasoning. Read in full 2026-11-06.
- [Docs: Subagents in the Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/subagents.md)
  Official docs on defining subagents (`agents` option, `.claude/agents/`, the built-in general-purpose subagent, `description` drives delegation). Use for: the concrete build phase. Not yet read in full.
- [Article: "Effective harnesses for long-running agents" (Anthropic Engineering)](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)
  Reported (secondhand) to cover an initializer agent plus incremental coding agent, state in files, progress artifacts. URL is a guess from the title and is unverified. Use for: state/handoff across context windows. Verify before citing.
- [Article: "Harness design for long-running application development" (Anthropic Engineering, Mar 2026)](https://www.anthropic.com/engineering)
  Secondhand reports only; locate the exact URL on the engineering index and read it before relying on it.

- [Docs: Handle tool calls (Anthropic)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
  Exact tool-loop protocol: tool_use / tool_result shapes, ordering rules, is_error, parallel calls. Use for: writing and debugging the loop. Read 2026-11-06 (tool-runner and parallel pages partly via summary).
- [Course: Second Brain OS (user-provided)](https://secondbrainos.dev/#/read/course-0-map)
  Free markdown course: 7-module agents course (incl. Loop, Harness), handbooks on agent harnesses and loop engineering. Author handle @undefinedKi; source repo https://github.com/undefined-ui/second-brain-os. Lesson text NOT yet read (page is a JS shell); read the repo's markdown before citing. Unvetted: treat as a candidate.
- [LangGraph docs](https://docs.langchain.com/oss/python/quickstart)
  Needed for the build phase in LangGraph. Seen only in search results; status of `create_react_agent` (deprecated?) unresolved. Read before building.

## Wisdom (Communities)

User wants communities. All candidates below are UNVERIFIED (found via blog/directory search results, which are commercially motivated). Check each is active before joining.

- LangChain community (Discord, possibly moving to Slack/forum). Use for: LangGraph questions.
- r/LangGraph (small subreddit, ~3k members reported). Use for: LangGraph usage questions.
- Anthropic Discord. Use for: Claude API and Agent SDK questions.

## Gaps
- Evaluation of multi-agent teams beyond Anthropic's own write-up (independent, peer-reviewed or practitioner sources).
- Framework-neutral comparison of harness designs (the Anthropic posts are one vendor's view).
- The Anthropic building-effective-agents page points to a newer "managed agents" article; read it for the current approach.
