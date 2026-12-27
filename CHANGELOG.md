# Changelog

All notable changes to this project will be documented in this file.

## Unreleased (the `durable` branch — docs/durable.md)

The durable variant's first cut: a crash-safety contract for the session
file, applied on this branch until merge-back (the destination is a single
repo where durable is default or one `[durable]` flag away):

- **Atomic session rewrites** (`durable.atomic_write_all`): temp sibling +
  fsync + `os.replace` + directory fsync — a crash or a watcher never sees
  a half-written session file.
- **Fsync'd entry appends** (`[durable] fsync`, default on here): an
  acknowledged turn survives power loss.
- **Torn-tail recovery** (`[durable] recover_torn_tail`, default on here):
  `Session.load` truncates a partial final line to the last complete JSON
  line and records `session.durable_recovery`, so a crash costs a line,
  never the file.
- Merge-back safety: every durable helper reads through
  `durable_settings()`, which degrades to all-off when the schema lacks
  `[durable]` — the branch merges cleanly onto `main` in both directions.

## 0.5.7 - 2026-12-28

### Fixed

- Version resolution under the second dist name: a clean
  `uv tool install eva-code-agent` reported `0.0.0+unknown` — the
  candidate list and the `packages_distributions` sweep predated the
  fork's own PyPI name (0.5.6). `kon-coding-agent`, `eva-code-agent`,
  and the historical `eva-coding-agent` all resolve now.

## 0.5.6 - 2026-12-28

Distribution and docs release:

- **The `durable` branch is public.** The experimental durability branch —
  atomic session rewrites, fsync'd appends, torn-tail recovery, charter at
  `docs/durable.md` — is now published alongside `main` at
  [github.com/mythosxyz/eva-code-agent/tree/durable](https://github.com/mythosxyz/eva-code-agent/tree/durable)
  and linked from the README. It merges back into `main` once proven (the
  destination is a single repo where durable is the default or one
  `[durable]` flag away).
- **MCP + CodeMode documented.** The elective two-faced MCP support that
  shipped in 0.5.5 has its README section: direct `mcp.<server>[.<tool>]`
  tools (schemas in the window) vs the single `codemode` tool over
  `[mcp_pools.*]` (schemas never enter the window).
- **The fork claims its own PyPI name.** The same code ships as
  **`eva-code-agent`** on PyPI (the `kon-coding-agent` project is still
  owned by upstream, pending transfer). Same `kon` command, same config
  layout and session files: `uv tool install eva-code-agent` installs the
  current release.

## 0.5.5 - 2026-12-27

The steward release — kon carried forward. Upstream kon retired at 0.4.3;
this is the fork's first public release, published to PyPI as
`kon-coding-agent` with the public head at
[github.com/mythosxyz/eva-code-agent](https://github.com/mythosxyz/eva-code-agent)
(project page: [mythos.xyz](https://mythos.xyz)). A kon user upgrades with
`uv tool install --upgrade kon-coding-agent` and nothing else changes.

Relative to upstream's final cut (0.4.3), the steward program delivers the
durable compaction system, context-window management, agent-loop
robustness, resumable headless sessions, and the live tool-call stream
preview — the full detail is in the 0.5.4 entry below. This cut also fixes
the CI lanes for the public head: the GitHub-hosted lanes (test + PyPI
trusted publishing) now run on github.com, while the self-contained lane
keeps covering self-hosted act_runner mirrors.

## 0.5.4 - 2026-12-26

The fork-init cut. Upstream kon retired at 0.4.3 (its final commit asks the
community to fork and maintain it — see `FORK.md`); this release carries kon
forward as that fork, porting the kon-serving improvements hardened in the
maintainers' production agent fleet while leaving that fleet's automation
surfaces (heartbeat, cron, IPC, day/sleep, personas) out of the kernel.
Version jumps to mark the fork's first release.

### Added

- **The durable compaction program.** Compaction is no longer one fragile LLM call:
  - a compaction **delegate model** (`[compaction].model/provider/base_url/api_key`) so a cheap long-context model summarises instead of the main one, with a chunked oversize guard for inputs past the delegate's window;
  - a **pre-compaction warning** (`compaction.warning_threshold_percent` + `warning_prompt`): one full turn to flush state to external memory before raw turns are summarised away, with a `⚠ Context at N%` TUI banner;
  - configurable prose for every compaction prompt (`manual_summary_prompt`, `auto_summary_prompt`, `continue_prompt` — empty = built-in default);
  - failure is no longer silent or fatal: stream errors surface, empty responses auto-recover, and the **durable retry ladder** (single call → chunked reduction → fine chunked → deterministic stub, `compaction.stub_fallback`) always lands a boundary so the window actually shrinks;
  - summarisation reads the **post-boundary segment** (`segment_messages`) with the previous briefing threaded through (`last_summary`), sizes requests by the summariser's own dialect (**LLM parameter manifest**), calibrates its estimator against the provider's real token counts, and caps tool-result replay (`summary_tool_result_chars`);
  - **emergency over-length recovery** (`compaction.emergency_overflow_retry`): an over-length request compacts immediately and retries the turn once instead of ending the run above the window;
  - ESC/cancel aborts compaction cleanly (cancel_event plumbed through the summary path).
- **Vision, handled.** A **vision delegate** (`[vision]` config) diverts image reads to a vision-capable model so raw base64 never reaches a vision-less main model (the read tool refuses with an explanation instead of breaking the session); **vision compaction** (`[vision].max_images`/`keep_last`, `/compactvision [keep]`) redacts old images from the LLM view with loud `[IMAGE REDACTED]` placeholders that survive resume while the session file keeps every payload; configurable image reduction (`[vision].max_dimension`/`max_bytes`); and a request-surface ban (`[vision] images = false`) that empties the window of base64 entirely.
- **Tool call compaction** (`[tool_compaction].max_chars`, `/compacttools [keep]`): stale tool output — huge, replayed every request, needed once — is redacted from the LLM view behind a loud `[TOOL OUTPUT REDACTED]` pointer (tool name, size, how to get it back) while the session file keeps the verbatim text. Hysteresis on both redaction paths: after a compaction the window rebuilds from `keep_last` instead of re-firing per message.
- **Tool config safety + prose overrides.** Any tool can be disabled via `[tools].disabled` (not advertised, refuses execution if called anyway), and per-tool `[tools.overrides.<name>]` tables redefine the description sent to the model and the prompt guidelines appended to the system prompt.
- **Loop detection** — stop agents that are genuinely stuck. Every tool call is fingerprinted (name + canonical argument JSON); `loop_nudge_repetitions` (3) consecutive identical calls inject a "you are repeating yourself" nudge, `loop_stop_repetitions` (6) end the run with the new `StopReason.LOOP` (headless exit code 4). A different call resets the streak; streaks reset at compaction boundaries.
- **Stream-level watchdog** (`llm.stream_stall_timeout_seconds`, default 120s, `0` disables): a stream that goes silent mid-response — alive at TCP, fed by keep-alives, invisible to every existing timeout — is cancelled and retried instead of hanging the turn for hours.
- **Resumable non-interactive sessions.** `-p/--prompt` now combines with `-c/--continue` and `-r/--resume`: a headless run appends its turn to an existing session instead of vanishing (the first run reports `session: <id>` on stderr). A pid-stamped cross-process lock (`kon.session_lock`, stale-lock self-healing) makes a second concurrent resume of the same session exit 2 cleanly instead of interleaving JSONL appends, and a run that fails before the first reply still anchors its session file so the next dispatch resumes it.
- **Live tool-call stream preview.** While the model streams tool arguments, the TUI header now shows the identifying value as it completes (path / command / URL — home-shortened, first line, 64 chars) plus streamed line progress (`~/docs/PRD.md · 132 lines`), instead of minutes of dead air.
- `kon.version` resolves the installed dist by candidate names (`kon-coding-agent`, `eva-coding-agent`) plus a `packages_distributions` sweep, so version reporting can't go stale when the package ships under another dist name.

### Fixed

- Silent TUI during long tool-call streams — the "asked for two lengthy PRDs, no feedback until both writes landed (~250 lines each)" report. kon collects tool calls while the model streams them, and the TUI only showed the tool block after the whole stream finished: during a 250-line `write` the header sat at `✎ write ...` with nothing but the status-line token counter for the entire generation — minutes of apparent dead air. The runner was already emitting `ToolArgsDeltaEvent`s that no UI surface consumed; now the TUI distils the partial JSON into a live header preview (`kon.ui.agent_runner._preview_from_partial_args`): the identifying value (path / command / URL / query — preferred over big content fields the model may order first, home-shortened, first line only, truncated at 64 chars) appears as soon as its string completes in the stream, followed by streamed line progress counted from `\n` escapes (`~/docs/PRD.md · 132 lines`). `ToolBlock.update_stream_preview` renders it dim in the running header in place of the bare `...`, and it is dropped when the final formatted call (`ToolEndEvent`) lands. Updates are throttled — every delta until the first usable preview lands (identity values complete early), then every 4th delta; per-call buffers reset at ToolEnd and at run start, so nothing accumulates. Runner and helper pinned by `tests/ui/test_tool_stream_preview.py`.

- **Compaction sent image base64 to the summarisation delegate** — the production failure this program answers (`/compact` on a fleet workstation, 400 "Input too long 1072467 input tokens, limit is 1048576" against a long-context DeepSeek delegate on an OpenAI-compatible endpoint while the status line showed a comfortable 289K/1M). The session carried two sidecar screenshots (934KB + 1.4MB base64, re-inlined in memory on load); the compaction path summarises `all_messages` (unredacted by design), the OpenAI-compatible provider serialised both images as `data:` payloads, and DeepInfra's endpoint tokenised the base64 as text at ~2.2 chars/token — the two pictures alone were the million-token request. Nothing could see them coming: `estimate_tokens` counted only `.text`, so the `summary_input_token_cap` gate (tuned to 900K on that host) measured ~183K tokens and took the single-call path, and the operator's `/compacttools 0` + `/compactvision 0` rescue couldn't help because redaction markers only rewrite the LLM window (`session.messages`), never `all_messages` — every retry re-sent the same bytes and failed the same way. Three changes: **(1)** `_strip_tool_machinery` now swaps image payloads for `[image omitted: <name>]` text placeholders (a summary can't describe pixels; delegates on text endpoints just burn tokens on base64) — the summarisation request is text-only by construction, for both the auto-overflow and `/compact` paths; **(2)** `estimate_tokens` counts image base64 at the tokenizer's real rate (~2 chars/token, deliberately over-counted) and tool-call arguments, so any future sizing decision sees megabytes that used to be invisible; **(3)** `build_summary` sizes the cap gate on the sanitised messages — the exact text that reaches the delegate — so stripped images neither push a small request onto the chunked path nor hide behind it. Verified against the failing session: the compaction request drops from ~1.07M tokens to ~781K chars of text (~200-310K real tokens), single call, zero base64. Regression tests in `tests/test_compaction_image_payloads.py`.

- Stream-level watchdog — stalled API streams no longer hang the turn forever. An established stream that goes silent mid-response (tokens partially delivered, upstream stops sending) stays alive at the TCP level, and SSE keep-alive comments keep resetting the transport read timeout, so neither `tool_call_idle_timeout_seconds` (idle *between* tool calls) nor `request_timeout_seconds` (connection establishment/errors) ever fires. `LLMStream` now bounds the gap between consecutive stream parts with `llm.stream_stall_timeout_seconds` (default 120s, `0` disables): on expiry the underlying read is cancelled and a `StreamStallError` part (a `StreamError` subtype) is delivered, so every stream consumer fails fast — including the compaction and vision delegates, which used to hang just as silently. In the turn runner a mid-stream stall outside a tool call discards the partial response (nothing is persisted mid-turn, so the turn context is intact), retries the request with the normal backoff, and only after the retries are exhausted ends the turn with a surfaced error (`StopReason.ERROR`). Stalls while tool-call arguments are streaming keep the existing lenient finalize-and-continue behavior (truncated calls are skipped at execution time). Default is generous on purpose: some models think for minutes before their first token, and the timeout also bounds time-to-first-token, so raise it (or disable) for slow-thinking models.
- Loop detection — stop agents that are genuinely stuck. Every tool call is fingerprinted (tool name + canonical argument JSON) and tracked across turns; `loop_nudge_repetitions` (default 3) consecutive identical calls inject a synthetic user message telling the agent it is repeating itself and to change approach (once per streak, prose overridable via `agent.loop_nudge_prompt` with `{tool}`/`{count}` placeholders), and `loop_stop_repetitions` (default 6) ends the run with the new `StopReason.LOOP` (headless exit code 4) instead of burning the remaining `max_turns` on identical retries. Any different tool call resets the streak, and streaks are reset at compaction boundaries since the context that produced them is gone. A new `loop_detected` event (nudge and stop phases) is rendered in the TUI, and loop-stopped headless runs exit with code 4 and raise an error-style desktop notification. Tool results are deliberately not inspected — a polling agent legitimately waits on identical calls whose results only change at the end — and the nudge-first staging is what keeps healthy agents from being stopped. Either stage disables with `0`.
- Config safety for the whole toolset: any tool can now be disabled via `[tools].disabled` in `config.toml` (not just the extra ones). Disabled tools are not advertised to the model and refuse execution if the model tries to call them anyway.
- Tool prose is now configurable. Per-tool `[tools.overrides.<name>]` tables redefine the `description` sent to the model and the `prompt_guidelines` appended to the system prompt, the same way the compaction prompts are overridable (empty = built-in defaults).
- Vision delegate (`[vision]` config section): the second delegate, after the compaction delegate. When configured, the read tool diverts images to a vision-capable model and returns its text description — raw base64 never reaches the main model. The description prompt is redefinable via `[vision].description_prompt`. Delegate failures never fall back to base64 (that is what breaks vision-less sessions).
- The read tool now refuses image reads with an explanatory message when the main model is known (via the model catalog) to lack vision support and no vision delegate is configured, instead of returning base64 data that the API rejects — which used to break the whole session until the offending turns were removed from the session file by hand.
- Compaction prompt prose is now fully configurable. Three new `[compaction]` keys override the previously hardcoded prompts (empty = built-in default): `manual_summary_prompt` (sent to the compaction delegate on `/compact`), `auto_summary_prompt` (sent to the delegate on automatic overflow compaction, including the chunked-reduction path), and `continue_prompt` (the synthetic user message injected into the agent's context after an auto-compaction when `on_overflow = "continue"`). This is a safety valve: a small delegate model plus ambiguous default prose has led agents to misread their post-compaction instructions.

## 0.4.3 - 2026-09-21

### Added

- Added an OpenRouter provider alias with support for arbitrary OpenRouter model IDs - @clach04.
- Added configurable cooldowns between agent turns for provider rate limiting - @s3rj1k.
- Added `--register-skills` and `KON_AUTO_REGISTER_SKILLS` to expose skills as slash commands without changing their frontmatter - @clach04.
- Added `KON_RG_PATH` and `KON_FD_PATH` overrides for managed binary locations - @sukhbinder.
- Added GLM-5.3, GLM-5.3 Flash, DeepSeek Flash, and Grok 4.6 model definitions.
- Added Ctrl+Backspace support for deleting the previous word in the prompt editor.

### Changed

- Synced Kon's theme palette with Ghostty and added a theme synchronization script.
- Improved slash-command completion, styling, Tab behavior, and registered-skill recall from history.
- Show a waiting status immediately after prompt submission, then switch to working when model output starts - @clach04.

### Fixed

- Fixed OpenAI Codex Responses Lite reasoning context and prevented `default_base_url` from misrouting non-default providers - @Kreijstal.
- Fixed OpenRouter provider routing and model switching across custom base URLs.
- Fixed Windows paths in Git Bash commands and cross-platform path handling in the find tool - @sukhbinder.
- Fixed Windows `/copy` failures for responses containing Unicode characters - @sukhbinder.
- Fixed empty streaming blocks, active-worker permission updates, and waiting-status transitions.
- Fixed Windows test coverage and restored tests that were incorrectly skipped - @skarasov.
- Declared `httpx` as a direct dependency.

## 0.4.2 - 2026-07-20

### Added

- Added xAI OAuth login for SuperGrok and X Premium subscriptions, with Grok support through the Responses API.
- Added GPT-5.6 Codex, xAI Grok 4.5, and GLM-5.2 model support.
- Added image attachments from the clipboard and clearer attachment highlighting.
- Added shell prompt modes and support for opening URLs from assistant responses.
- Added `ui.hidden_models` config to hide models from the `/model` picker. Use a provider name to hide all its models, or `provider:model` to hide a specific model.

### Changed

- Synced the UI theme palette and subtle greys with Relay.
- Updated config path references from `~/.kon` to `~/.config/kon`.
- Made PyPI publishing skip files that already exist.

### Fixed

- Fixed editor selection visibility and color stability across thinking levels.
- Fixed auto permission mode and tool output styling.
- Fixed compaction summary output budgeting and spacing after summary-only tool calls.
- Fixed a Windows skill test assertion - @skarasov.

## 0.4.1 - 2026-06-13

### Added

- Added Windows audio notification support without volume control - @clach04.
- Added slash-only skills support.
- Added skill-relative path resolution against each skill directory.

### Changed

- Split UI monoliths and restructured the turn streaming loop.
- Improved markdown streaming performance with cached rendered blocks.
- Kept blocking I/O off the UI event loop.
- Updated CI, PyPI publishing, and pre-commit workflows.

### Fixed

- Skipped mkfifo-dependent tests on Windows - @clach04.
- Fixed slash-command args for skills without `$ARGUMENTS` placeholders.
- Updated e2e auth/config/session paths to `~/.config/kon`.
- Persisted manual shell commands for export and resume.
- Improved Windows Git Bash path handling.
- Fixed manually triggered custom skill body expansion.
- Skipped tool calls with stream-stalled truncated arguments.
- Preserved error context and retried transient network failures.
- Fixed skill frontmatter inline comment parsing.
- Buffered partial streaming markdown lines.

### Docs / Tests

- Aligned web tools docs with default config.
- Updated stale `.kon/skills` references to `.agents/skills`.
- Added testing guide, local model guidance, and permission clarifications.
- Improved Windows path and notification test coverage.

## 0.4.0 - 2026-05-31

### Added

- Added non-interactive `-p`/`--prompt` headless mode - @Meltedd.
- Added pull request autocomplete.
- Added review slash skill and updated review rubric.
- Added thinking display settings.
- Added diff rendering improvements.
- Added git context toggle to settings UI and exported `set_git_context`.

### Changed

- Extracted Textual-free CLI entry point.

### Fixed

- Aligned agent context paths.
- Clipped diff output lines.
- Used warning symbol for chat notices.
- Replaced `math.fma` for Python 3.12 compatibility.
- Removed unsupported GLM-4.7 and GPT models below 5.5 from Copilot and Codex providers.

## 0.3.11 - 2026-05-29

### Added

- Added `insecure_skip_verify` for local providers using self-signed certificates - @s3rj1k.
- Added per-model Anthropic capability registry and thinking config improvements.
- Added Claude Opus 4.7 Azure model entry.
- Added migration of user data from `~/.kon` to `~/.config/kon` and `~/.agents`.
- Added bash command header highlighting.
- Added persisted UI settings toggles.

### Changed

- Migrated context system paths for skills and `AGENTS.md` to `.agents`.
- Centralized internal path handling and removed legacy Kon path migration.
- Updated default Codex model and authentication guidance.
- Refined `/init`, `/resume`, thinking UI, and theme styling.

### Fixed

- Honored `request_timeout_seconds` in insecure-skip-verify HTTP clients - @s3rj1k.
- Fixed loaded resource display before agent initialization.
- Fixed OpenAI Codex transport, websocket interrupt handling, and SSE fallback behavior.
- Fixed UI completion path handling.
- Fixed empty thinking block handling and empty-compaction error display.
- Fixed duplicate home skill loading and skill frontmatter parsing.
- Fixed stale OAuth login state and completion popup info bar behavior - @Meltedd.

### Tests

- Updated config, login, migration, and compaction test coverage.

## 0.3.10 - 2026-05-21

### Added

- Increased completion popup rows from 5 to 8.

### Changed

- Redesigned the editor to match user message styling with panel user background and prefix.
- Reordered the info bar to show provider, model, and thinking state.

### Fixed

- Stabilized completion popup scrolling.
- Reverted textual image display to avoid freezing issues.
- Corrected the image resize test expectation.

## 0.3.9 - 2026-05-20

### Added

- Added inline image display from tool results in chat UI.
- Added tree view for handoff navigation.
- Added ability to edit queued messages.
- Added Kanagawa Dragon theme.
- Added lazy provider loading for faster startup - @Meltedd.

### Changed

- Swapped thinking block keybindings.
- Grouped preferences under settings.
- Refreshed startup resource display.
- Smoother streaming experience.
- Updated permission mode symbols — single tick for auto, stop icon for prompt.
- Lowercase slash command descriptions, `L` prefix for queue items.
- Updated README with ASCII art title, new screenshot, and refined styling.

### Fixed

- Fixed Codex provider event handling, transport, and tracking - @Meltedd.
- Fixed tool expansion crash on startup - @0xku.
- Fixed Enter key not submitting permission prompts.
- Fixed manual shell output expand behavior.
- Fixed streaming cursor removal.
- Fixed tool output top padding missing blank line.
- Fixed tree selector display and empty tree state alignment.
- Fixed input cursor visibility in light themes.
- Fixed floating list popup styling.
- Fixed selected color alignment across themes and solarized-light dim color.
- Fixed legacy Shift+Enter mapping.
- Fixed Windows startup warning by delaying textual image import - @sukhbinder.

## 0.3.8 - 2026-05-08

### Added

- Added DeepSeek provider support - @Kreijstal.
- Added Codex websocket streaming with SSE fallback.
- Added expandable tool output.
- Added session handoff tree display in the resume list.
- Added config migration v5→v6 to replace legacy system prompts with the current default.
- Added dynamic tool guidelines in the system prompt via `prompt_guidelines` on `BaseTool`.

### Changed

- Deduplicated tool prompt guidelines in the system prompt.
- Simplified prefix formatting in the session tree display.
- Added skills registration guidance to `AGENTS.md`.
- Removed old architectural review docs.
- Adjusted info bar pause icon spacing.

### Fixed

- Fixed provider-specific OpenAI-compatible API key selection.
- Patched vulnerable dependencies - @Meltedd.
- Restored web fetch extraction compatibility with `html-to-markdown` 3.3.
- Handled `html-to-markdown` dict return types and raised the minimum supported version.
- Fixed info bar git branch refreshing.
- Marked GLM-5.1 as supporting native vision.
- Hardened `web_fetch` against SSRF - @Meltedd.
- Enforced output caps on shell-mode bash - @Meltedd.
- Used themed notice color for launch warning block borders.

## 0.3.7 - 2026-05-02

### Added

- Added shell command execution from within Kon - @sukhbinder, with review help from @Meltedd.
- Added shell command input highlighting.
- Added shell command execution state handling, cancellation support, and output truncation/display controls - @sukhbinder, with review help from @Meltedd.
- Added slash controls for runtime modes.
- Added persisted runtime setting helpers.
- Added permission mode display in the info bar.
- Added standardized thinking levels.
- Added audio notifications with configurable volume.
- Added textual bell notifications for approval prompts - @sukhbinder.
- Added keyboard navigation to the permission approval popup - @mvanhorn, with review help from @Meltedd.
- Added GPT-5.5 models.
- Added more built-in themes.

### Changed

- Centralized conversation runtime orchestration.
- Made permission and notification toggles session-scoped.
- Restored minimal thinking level across providers.
- Unified `/help` and `/session` output formatting with aligned columns.
- Refined help/session column spacing.
- Used `batch_update` to reduce completion list transition flicker.
- Deduplicated command selection pickers.
- Removed dead disk-persisting permission/notification helpers.
- Removed `show_full_output` from bash parameters - @sukhbinder, based on review feedback from @Meltedd.

### Fixed

- Fixed safe escaping for diff markup.
- Fixed interrupted and long-running shell command handling - @sukhbinder, with review help from @Meltedd.
- Fixed actual line-count handling for output truncation and display limits - @sukhbinder.
- Fixed keyboard event forwarding for approval popup navigation - @mvanhorn, based on review feedback from @Meltedd.
- Fixed InfoBar row label assignment.
- Fixed status hint layout updates.
- Fixed streaming markdown to defer until newline.
- Fixed notification sound behavior and switched to WAV notification sounds.
- Fixed Textual theme updates.
- Refined Everforest theme colors.
- Fixed markdown heading and table header styling to use bold-only formatting.
- Fixed scroll-to-bottom behavior on new user message submit.
- Fixed file change totals placement in modal title.
- Worked around `html-to-markdown` 3.3.x regression - @bkutasi.
- Reverted thinking block left border color to `colors.border`.

### Docs / Tests

- Added e2e coverage review documentation.
- Expanded tmux e2e runtime coverage.
- Updated README notification config example.
- Updated shell command tests - @sukhbinder, based on review feedback from @Meltedd.
- Added approval keyboard navigation tests - @mvanhorn, based on review feedback from @Meltedd.

## 0.3.6 - 2026-04-23

### Added

- Configurable terminal bell notifications on response completion.
- Render LaTeX math as Unicode in markdown output - @toojays.
- Style approval popup with button-like controls and panel background.
- Permission popup title card and improved UI formatting.

### Changed

- Improved UI for approval popup.
- Reduce LaTeX preprocessing overhead.
- Improved Codex SSE error extraction and retry on transient errors.

### Fixed

- Rewrite web_fetch to bypass bot-detection, preserve indentation, and harden against SSRF - @Meltedd (#28, #29).
- Remove unused turn streaming state.
- Remove unused tool imports.
- Remove empty blocks.

## 0.3.5 - 2026-04-18

### Added

- Standalone session HTML export with self-contained styling.
- Configurable request timeout for API calls - @jspruit.
- GitHub CI tests for Python 3.12–3.13 - @sukhbinder.
- Width-aware popup lists and queue display.

### Changed

- Highlight color applied to the second column in floating lists.
- Batch scroll during streaming, cache query_one lookups, pause spinner timer when idle.
- Diff line length capped at 200 characters.

### Fixed

- Persist thinking level in session header and change all defaults to high.
- Normalize OpenAI provider imports.
- Widen resume popup labels.
- Remove unused UI app import.

### Performance

- Added `gc.freeze()` and `PAUSE_GC_ON_SCROLL` to reduce GC stutters.

## 0.3.4 - 2026-04-10

### Fixed

- Fixed Windows UTF-8 encoding errors in file operations - @sukhbinder.
- Fixed local Gemma model thinking block compatibility.
- Removed duplicate force-include for builtin skills in build config.

### Changed

- Updated local model documentation.

## 0.3.3 - 2026-04-08

### Added

- Added queued agent steering between turns - @0xku.
- Added bundled `/init` slash command for project scaffolding - @0xku.
- Added help info for queue and steer queue commands.
- Added GLM-5.1 support for zai provider.

### Changed

- Improved read tool directory listings.
- Updated README with steer queue documentation.
- Added `$` icon for bash, `%` for web tools, and `←` for edit tool.
- Used muted color for shortcut key hints in exit/delete prompts.

### Fixed

- Let ESC interrupt retry backoff immediately - @0xku.
- Fixed OpenAI login stdin leak by removing orphaned thread - @Meltedd.
- Fixed OpenAI and Anthropic local compat with auth flags.
- Fixed interrupt handling before handoff thread switch.
- Fixed subprocess communication drain on cancellation/timeout.
- Added zipfile path traversal validation.
- Removed token throughput metrics.

## 0.3.2 - 2026-03-22

### Added

- Added a `collapse_thinking` config flag to control thinking block display.
- Added a Ghostty theme preview script.

### Changed

- Improved theme and model picker indicators.
- Refactored tool display helpers into shared `truncate_text` and `shorten_path` utilities.

### Fixed

- Fixed duplicate skill warnings coming from the home directory.

## 0.3.1 - 2026-03-21

### Added

- Added optional built-in web tools (`web_search`, `web_fetch`) configurable via `--extra-tools` and config - @Meltedd.
- Added tool permission controls with bash safety analysis - @Meltedd.
- Added popular built-in themes.
- Added tool previews in approval prompts.

### Changed

- Updated the default config shape to use `ui.theme`, add `tools` and `permissions` sections, and simplify agent loop defaults.
- Refreshed README/config/local-model docs and clarified custom skill slash commands.
- Improved plain-text tool call displays, approval UI presentation, and thinking/input styling.

### Fixed

- Fixed session loading to rebuild the agent and persist the session system prompt.
- Fixed session file handling by tightening session directory permissions and tarfile path filtering.
- Fixed update-version check behavior and shortened web fetch extraction errors.
- Fixed collapsed thinking block rendering, exit summary theming, and summary formatting polish.
- Fixed skill collision warning path formatting to display consistently.

## 0.3.0 - 2026-03-15

### Added

- Added `/handoff` to start a focused handoff in a new session, including handoff links between sessions.
- Added Azure AI Foundry provider support for Anthropic models.
- Added configurable Git context controls in the system prompt.
- Added startup launch warnings for provider/config/skill initialization issues.
- Added dotted spinner statuses for handoff and auto-compaction.
- Added resume-list improvements for skill-trigger sessions and session deletion.
- Added file change tracking from edit/write tools, including InfoBar counters and details modal.
- Added incremental markdown rendering during streaming with heading color support.
- Added adaptive thinking support for Claude 4.6 models.
- Added richer exit summary with KON logo, elapsed duration, and file-change totals.

### Changed

- Improved model picker ordering by provider and model id.
- Improved status line token display to show raw streaming token counts.
- Improved handoff marker/link rendering for cleaner output.
- Updated README intro/config guidance and model/provider documentation.

### Fixed

- Fixed Anthropic stream handling by dropping unsigned thinking blocks, leading empty text chunks, and empty assistant messages.
- Fixed tool error propagation so failures are sent back to the model in tool result content.
- Fixed file change stats reset behavior on `/new` and `/clear`.
- Fixed markdown finalization to preserve block-level structure after streaming.
- Fixed editor/input UX regressions (newline border flicker and truncation/history cycling conflicts).
- Fixed git-status prompt spacing and reduced git-context prompt cap for stability.

## 0.2.7 - 2026-03-14

### Added

- Added automatic user config migration with schema versioning and backup creation (`~/.kon/config.toml.bak.<timestamp>`).
- Added migration tests for legacy config key upgrades and no-op behavior on current schema versions.
- Added provider error-format tests to ensure empty upstream exceptions render with readable fallback text.

### Fixed

- Fixed blank error notifications (`✗` with no message) by normalizing empty provider/UI error messages.

## 0.2.6 - 2026-03-14

### New Features

- Added slash-triggered skill workflow in the TUI.

### Added

- Added clearer UI highlighting for informational/system notices.
- Added regression tests for compaction behavior and update notice behavior.
- Added a direct changelog link in update-available notices.

### Changed

- Improved tool output presentation, including truncated output labels and bash previews.
- Refined loaded resource headers in chat (`[Context]` and `[Skills]`) for better scanning.
- Renamed warning color usage to `notice` in UI color configuration for consistency.
- Simplified update notifications to always show the repository changelog URL.
- Updated README skills docs with `register_cmd` and `cmd_info` front matter fields and validation rules.

### Fixed

- Fixed compaction usage accounting by backtracking token usage correctly.
- Fixed markdown heading rendering by sanitizing inline code ticks.
- Fixed skill-trigger prompt formatting edge cases in UI messages.
- Removed italic styling from thinking blocks in both TUI and exported transcripts.

## 0.2.5 - 2026-03-14

- Added update-available notice in TUI.
- Improved configuration and context loading behavior.
- Added tests for update notice behavior.
