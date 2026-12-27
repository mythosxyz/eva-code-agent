# FORK.md — the kon stewardship charter

This repository is the maintained fork of [0xku/kon](https://github.com/0xku/kon),
carried forward after upstream retired. It is developed in the open as
**eva-code-agent** and published to PyPI under kon's original distribution
name, **`kon-coding-agent`**, so every existing kon user upgrades in place:

```bash
uv tool install --upgrade kon-coding-agent
```

kon's last release was **0.4.3** (`b96bda9`). Upstream's final commit
(`f5862a0`, October 2026) is a retirement notice recommending
[pi.dev](https://pi.dev/) instead, and ending with:

> Kon still makes for a great study into how to make a good coding agent.
> Please consider forking and maintaining it if you still decide to use it.

We decided to use it. The notice asks for a fork that maintains kon — that
is this repository. The upstream history is preserved verbatim through the
retirement notice; the `upstream` remote keeps pointing at the original for
provenance.

## The stewardship shape

- **Drop-in replacement.** This fork honours every surface kon users depend
  on: the `kon` command, the `kon-coding-agent` PyPI dist, the
  `~/.config/kon` config directory, session files, skills, themes. A kon
  user upgrades with `uv tool install --upgrade kon-coding-agent` and
  nothing else changes. Versions continue forward from 0.4.3.
- **kon stays the kernel.** The maintainers run this kernel as the agentic
  runtime of their agent stack; fixes that serve the coding agent itself
  flow kon-ward, and every port keeps kon's identity — the `kon` command,
  the `kon` package, the kon config surfaces. Nothing here turns kon into
  a different product.
- **Honor the prior era.** kon's design intentions — tiny core prompt,
  small built-in toolset, minimal harness — are the law here. The fork
  carries kon forward; it does not re-invent it.

## Fork-init provenance (0.5.4)

The fork-init cut (0.5.4) cherry-picked **24 commits** from the
maintainers' internal runtime lineage (the line of kon they had been
running in production before upstream retired), selected under one rule:
**carry kon's intentions, not automation-framework features.** Each pick
keeps its original author and a `(cherry picked from commit …)` trailer.
What came across:

- the durable compaction program — delegate model, chunked oversize guard,
  pre-compaction warning, configurable prompt prose, silent-failure
  surfacing + auto-recovery, the durable retry ladder (segment-based
  summarisation, calibration, deterministic stub fallback, emergency
  over-length recovery), the LLM parameter manifest;
- context-window management — vision compaction, tool call compaction,
  configurable image reduction, the `[vision] images = false` request-surface
  ban, vision delegate + vision-less read refusal;
- agent-loop robustness — loop detection (nudge/stop), stream-level
  watchdog, tool config safety + prose overrides;
- sessions — resumable non-interactive runs (`-p` with `-c`/`-r`) with a
  cross-process session lock, failure-anchored headless sessions;
- UI — live tool-call stream preview;
- plumbing — version resolution across dist-name candidates.

What was deliberately **not** carried: automation-framework surfaces
(heartbeat/scheduled jobs, IPC sockets, persona and identity layers) —
out of scope for a coding-agent kernel. See the 0.5.4 entry in
[CHANGELOG.md](CHANGELOG.md) for the full program.

Conflict resolutions and test adaptations made during the port are recorded
in the follow-up commits of the fork-init series (`fix(session)`, `test:
adapt …`).

## Release engineering

- Public head: `github.com/mythosxyz/eva-code-agent` (this repository).
- Distributions: PyPI **`kon-coding-agent`**, tagged `v<MAJOR.MINOR.PATCH>`
  (kon's update check only understands strict numeric `X.Y.Z`). The same
  code is also published under the fork's own name **`eva-code-agent`**
  (same `kon` command, same sessions — pick either dist);
  `uv tool install eva-code-agent` works today.
- Branches: `main` is the kernel of record; the experimental
  [`durable` branch](https://github.com/mythosxyz/eva-code-agent/tree/durable)
  carries the session-durability contract (see `docs/durable.md` there).
- Project page: [mythos.xyz](https://mythos.xyz).

## License

MIT, as upstream. All credit for the original work belongs to kon's
authors; the retirement notice is honoured by this fork's existence.
