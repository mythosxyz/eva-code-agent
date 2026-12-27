"""The durable variant's disk contract: atomic rewrites, fsync'd appends,
torn-tail recovery.

pi's durability thesis (earendil.com/posts/pi-durable) applied to kon's
session layer: the JSONL session file is the load-bearing artifact and a
crash at any instant must leave a resumable session. kon's classic gaps —
a truncating rewrite, unsynced appends, silently-skipped torn tails — are
closed here; ``kon.session`` calls into this module when ``[durable]``
asks for it. See ``docs/durable.md`` for the variant charter and the
merge-back roadmap (durable as standard, or one config flag on main).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DurableSettings:
    """The ``[durable]`` section, as the session layer consumes it."""

    enabled: bool = False
    fsync: bool = False
    recover_torn_tail: bool = False


@dataclass
class TailRecovery:
    """What ``recover_torn_tail`` found and did, for surface and logs."""

    truncated_bytes: int = 0
    truncated_line: str = ""

    @property
    def recovered(self) -> bool:
        return self.truncated_bytes > 0


def durable_settings() -> DurableSettings:
    """The configured ``[durable]`` section, degraded to all-off.

    On ``main`` (pre-merge-back) the config schema has no ``[durable]``
    section; a missing section or attribute means "off" — this is what
    keeps the durable branch mergeable in both directions.
    """
    try:
        from .config import get_config

        section = getattr(get_config()._parsed, "durable", None)
    except Exception:
        return DurableSettings()
    if section is None:
        return DurableSettings()
    return DurableSettings(
        enabled=bool(getattr(section, "enabled", False)),
        fsync=bool(getattr(section, "fsync", False)),
        recover_torn_tail=bool(getattr(section, "recover_torn_tail", False)),
    )


def _fsync_dir(directory: Path) -> None:
    """Fsync a directory entry so a rename/create survives power loss.

    Best-effort by nature: some filesystems (and every platform without
    ``O_DIRECTORY``) refuse directory fds; failure there is not a durability
    regression worth raising over.
    """
    try:
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except (OSError, AttributeError):
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write_all(path: Path, lines: list[str]) -> None:
    """Rewrite ``path`` with ``lines`` atomically, fsync'd.

    Writes a ``.tmp-*`` sibling in the same directory (same filesystem, so
    the rename is atomic), flushes and fsyncs it, ``os.replace``s over the
    target, then fsyncs the directory. A crash or a watcher never observes
    a half-written session file — the old file or the new one, never a mix.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".tmp-{path.name}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            for line in lines:
                f.write(line)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        _fsync_dir(path.parent)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def append_line(path: Path, line: str, *, fsync: bool) -> None:
    """Append one JSONL line; ``fsync=True`` makes it survive power loss."""
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)
        f.flush()
        if fsync:
            os.fsync(f.fileno())


def recover_torn_tail(path: Path) -> TailRecovery:
    """Truncate a torn final line so the session always parses.

    A crash mid-append leaves a final line that is either cut short or not
    newline-terminated; left in place, every later load silently skips it
    while the garbage stays in the file under the next appends. This scan
    keeps the longest prefix of complete, JSON-parsable lines and truncates
    the remainder. A file with no torn tail is left byte-identical.
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return TailRecovery()

    good_end = 0
    start = 0
    torn = False
    while start < len(raw):
        newline = raw.find(b"\n", start)
        if newline == -1:
            # A trailing chunk without a newline: torn unless it parses as a
            # complete JSON value (a final line a writer forgot to terminate).
            chunk = raw[start:]
            try:
                json.loads(chunk.decode("utf-8"))
                good_end = len(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                torn = True
            break
        try:
            json.loads(raw[start:newline].decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            # The first invalid complete line ends the scan: everything after
            # a corrupt line is unverifiable (tree parent ids live backward,
            # so entries themselves are self-contained — but a corrupt line
            # means the writer was interrupted; keep only the clean prefix).
            torn = True
            break
        good_end = newline + 1
        start = newline + 1

    if not torn or good_end == len(raw):
        return TailRecovery()

    truncated = raw[good_end:]
    try:
        truncated_text = truncated.decode("utf-8", errors="replace")
    except Exception:  # pragma: no cover - decode with replace cannot fail
        truncated_text = ""
    with open(path, "r+b") as f:
        f.truncate(good_end)
        f.flush()
        os.fsync(f.fileno())
    return TailRecovery(truncated_bytes=len(truncated), truncated_line=truncated_text[:200])
