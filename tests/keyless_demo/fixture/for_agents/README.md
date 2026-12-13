# The For agents prompt, as published

The reference text the lab's own copies are checked against, to the character:

- `PROMPT.md`: the prompt, with its one placeholder, `{version}`.
- `PAGE_BEFORE.md` and `PAGE_AFTER.md`: the page's text (`docs/for-agents.md`), before and
  after the prompt's one fenced block.

The tests hold the lab's copies (`src/poisson_labs/for_agents/PROMPT.md` and
`docs/for-agents.md`) to these. When the published text changes, these files change with it in
the same commit; they are never edited to fit a build.
