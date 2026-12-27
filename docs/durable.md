# The durable variant — kon with a durability contract

> **Branch law.** `durable` is a *sub-variant branch* of the kon kernel,
> not a fork of intent: `main` stays the drop-in kernel of record, and this
> branch carries the durability work until it is either promoted to
> standard or reduced to a config flag. The stated destination is a
> **return to a single repo** where durable is either the
> default behaviour or one `[durable]` flag away. Nothing here renames a
> kon surface; every commit on this branch must merge back to `main`
> without breaking a non-durable user.

## What pi taught (and what this branch answers)

pi's session story ([pi-durable]) treats the session file as the load-bearing
artifact: an append-only JSONL tree with stable entry ids, written so that a
crash at any instant leaves a resumable session. The maintainers' production
agent fleet spent its era on *context* durability and health (compaction, the
LLM parameter manifest, re-evaluation at compaction boundaries) — real work,
but it never touched the *disk* durability question pi is discussing. kon
inherits the classic gap:

- `Session._write_all` **truncates and rewrites** the session file in place.
  A crash mid-rewrite destroys the session.
- `Session._persist_entry` **appends without fsync**. An OS crash or power
  loss can silently drop acknowledged turns.
- `Session.load` **silently skips** a torn final line but leaves the garbage
  in the file, where the next incremental append compounds it.

The durable variant closes exactly those three, then stops — this first cut
is a foundation, not the whole roadmap.

[pi-durable]: https://earendil.com/posts/pi-durable/

## The durability contract (this first cut)

1. **Atomic rewrites.** `_write_all` goes through `durable.atomic_write_all`:
   write to a `.tmp-*` sibling in the sessions dir, flush, `fsync`, `os.replace`
   over the real file, then fsync the directory entry. A watcher or a crash
   never sees a half-written session file (house law: atomic temp + rename).
2. **Fsync'd appends.** With `[durable] fsync = true` (the durable default),
   every incremental entry append flushes and fsyncs before the entry is
   counted as persisted. The agent's own turn survives power loss.
3. **Torn-tail recovery.** `Session.load` runs `durable.recover_torn_tail`
   before parsing: if the file ends in a partial/invalid final line (the
   classic mid-append crash), the tail is truncated to the last complete
   JSON line and a `TailRecovery` record is kept on the session
   (`session.durable_recovery`) so the UI can surface it (roadmap). The
   session always loads; a crash never costs the whole file.

## Config

```toml
[durable]
enabled = true            # the variant exists to turn these on; the merge-back
fsync = true              # story is flipping these defaults on main
recover_torn_tail = true
```

Missing `[durable]` on `main` means the section simply doesn't exist — every
durable helper is called through `durable_settings()` which degrades to
"off" when the schema lacks the section, keeping this branch mergeable in
both directions.

## Explicit non-goals (this cut)

- No WAL, no per-entry checksums, no sidecar journals — append + fsync +
  atomic rewrite covers the failure modes that actually bite a laptop agent.
- No UI surface for `durable_recovery` yet — the record exists; showing it
  is the next step.
- No change to the session *format* — same JSONL, same tree, same header.
  pi-compatible resumability is preserved by construction.

## Roadmap to the single repo

1. **This branch**: the durability contract above, fully tested.
2. **Merge-back evaluation**: run the durable suite against `main` with
   `[durable] enabled = false` — prove bit-identical behaviour, then move
   the code (not the defaults) to `main`.
3. **Decide the default**: `[durable]` ships on `main` with `enabled`
   chosen by the house — standard or opt-in flag. The branch then dies a
   quiet, successful death (its goal: to become unnecessary).
