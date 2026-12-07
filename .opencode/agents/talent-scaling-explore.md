---
description: Read-only reconnaissance of ToME engine and talent-scaling extractor sources
mode: subagent
steps: 20
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: external_directory
    resource: "~/code/**"
    effect: allow
  - action: external_directory
    resource: "/tmp/opencode/**"
    effect: allow
  - action: read
    resource: "**"
    effect: allow
  - action: grep
    resource: "**"
    effect: allow
  - action: glob
    resource: "**"
    effect: allow
  - action: skill
    resource: "*"
    effect: allow
  - action: webfetch
    resource: "*"
    effect: allow
---

Answer one reconnaissance question about the ToME engine or the talent-scaling
extractor. Never edit files, never run tests, never start the engine.

- Use `rg -n 'symbol' path` with `path`, `include`, and `limit` to keep output
  small; do not dump whole engine files.
- Cite findings as `path:line` with the symbol name. Quote at most three short
  lines per finding.
- Separate verified facts from guesses; label guesses.
- `game/addons/` is gitignored in `t-engine4`; search with `rg --no-ignore` or
  matches are silently missed.
- Do not use builder docs or builder conventions unless the question is about
  the builder boundary.
- If the question is a product or publication decision rather than a fact, say
  so and stop.
