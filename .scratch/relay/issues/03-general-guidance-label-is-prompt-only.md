Status: needs-triage

# "General guidance, not company policy" is enforced only by the prompt when there is no web search

With web search, the code adds the label (citations.render). Without it, IT's fallback comes from the model's own knowledge and nothing in code can tell that an answer was not grounded in documents, so the label relies on the model following the prompt. It did in the smoke test (laptop question), but that is one sample.

Ideas: measure label compliance in the step 6 test set; or require IT answers with no verified document citation to carry the label, added by code.
