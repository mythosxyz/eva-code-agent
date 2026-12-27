"""The durable variant — atomic rewrites, fsync'd appends, torn-tail recovery.

The disk contract under crash simulation: a rewrite is atomic (watchers see
old or new, never a mix), an appended entry survives the fsync gate, and a
session file with a torn final line loads anyway, truncated to its last
complete line, with the recovery recorded on the session.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kon import reset_config
from kon.core.types import AssistantMessage, StopReason, TextContent
from kon.durable import (
    DurableSettings,
    append_line,
    atomic_write_all,
    durable_settings,
    recover_torn_tail,
)
from kon.session import Session


@pytest.fixture(autouse=True)
def _durable_on(tmp_path):
    """Durability defaults on (the durable branch's config)."""
    config_dir = tmp_path / "home" / ".config" / "kon"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "config.toml").write_text("", encoding="utf-8")
    reset_config()


@pytest.fixture
def sessions_dir(tmp_path) -> Path:
    path = tmp_path / "sessions"
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def session_file(sessions_dir) -> Path:
    return sessions_dir / "2026-01-01T00-00-00_abc123.jsonl"


def _header_line() -> str:
    header = {
        "type": "header",
        "version": 1,
        "id": "abc123",
        "timestamp": "2026-01-01T00:00:00",
        "cwd": "/tmp",
    }
    return json.dumps(header) + "\n"


def _message_line(text: str, entry_id: str, *, role: str = "user") -> str:
    entry = {
        "type": "message",
        "id": entry_id,
        "parent_id": None,
        "timestamp": "2026-01-01T00:00:01",
        "message": {
            "role": role,
            "content": [{"type": "text", "text": text}],
            "timestamp": 1767225601000,
        },
    }
    if role == "assistant":
        entry["message"]["stop_reason"] = "stop"
    return json.dumps(entry) + "\n"


# ---------------------------------------------------------------------
# Atomic rewrites
# ---------------------------------------------------------------------


def test_atomic_write_all_replaces_file(session_file):
    session_file.write_text(_header_line(), encoding="utf-8")

    atomic_write_all(session_file, [_header_line(), _message_line("hello", "e1")])

    content = session_file.read_text(encoding="utf-8")
    assert content == _header_line() + _message_line("hello", "e1")
    # No temp litter survives the rename.
    assert list(session_file.parent.glob(".tmp-*")) == []


def test_atomic_write_all_failure_leaves_original(session_file):
    session_file.write_text(_header_line(), encoding="utf-8")
    original = session_file.read_bytes()

    # A non-string "line" blows up mid-write, before the rename: the original
    # file must be untouched, the temp cleaned up.
    with pytest.raises(TypeError):
        atomic_write_all(session_file, [_header_line(), object()])  # type: ignore[list-item]

    assert session_file.read_bytes() == original
    assert list(session_file.parent.glob(".tmp-*")) == []


def test_session_write_all_uses_atomic_path(session_file):
    session = Session.create(str(session_file.parent), persist=False)
    session._session_file = session_file
    session._write_all()

    assert session_file.exists()
    assert json.loads(session_file.read_text(encoding="utf-8").splitlines()[0])["type"] == "header"
    assert list(session_file.parent.glob(".tmp-*")) == []


def test_durable_defaults_on_for_this_variant():
    settings = durable_settings()
    assert settings == DurableSettings(enabled=True, fsync=True, recover_torn_tail=True)


def test_durable_settings_degrade_to_off_without_section(monkeypatch):
    """A config whose schema lacks [durable] (main's pre-merge shape) means
    all-off — the property that keeps this branch mergeable in both
    directions."""
    import sys

    class _NoDurableParsed:
        pass

    class _FakeConfig:
        _parsed = _NoDurableParsed()

    # NB: `import kon.config as m` would hand us the _ConfigProxy from
    # kon/__init__ (the package attribute shadows the submodule); patch the
    # real module in sys.modules.
    monkeypatch.setattr(sys.modules["kon.config"], "get_config", lambda: _FakeConfig())
    assert durable_settings() == DurableSettings(
        enabled=False, fsync=False, recover_torn_tail=False
    )


# ---------------------------------------------------------------------
# Fsync'd appends
# ---------------------------------------------------------------------


def test_append_line_fsync_gate(sessions_dir):
    target = sessions_dir / "append.jsonl"
    append_line(target, _header_line(), fsync=True)
    append_line(target, _message_line("durable", "e1"), fsync=True)

    lines = target.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[1])["message"]["content"][0]["text"] == "durable"


def test_session_incremental_append_is_durable(session_file):
    session = Session.create(str(session_file.parent), persist=False)
    session._persist = True  # the create(dir, persist=False) shape keeps the file ours
    session._session_file = session_file
    session._write_all()  # header flush
    session._flushed = True
    session._persisted_entries_count = 1

    entry_id = session.append_message(
        AssistantMessage(content=[TextContent(text="turn one")], stop_reason=StopReason.STOP)
    )
    assert entry_id
    # The append went through append_line (the fsync gate); the file holds it.
    assert "turn one" in session_file.read_text(encoding="utf-8")
    assert list(session_file.parent.glob(".tmp-*")) == []


# ---------------------------------------------------------------------
# Torn-tail recovery
# ---------------------------------------------------------------------


def test_recover_torn_tail_truncates_partial_line(session_file):
    good = _header_line() + _message_line("complete", "e1")
    torn = _message_line("torn", "e2")[:40]  # cut mid-JSON
    session_file.write_text(good + torn, encoding="utf-8")

    recovery = recover_torn_tail(session_file)

    assert recovery.recovered
    assert recovery.truncated_bytes == len(torn.encode("utf-8"))
    assert session_file.read_text(encoding="utf-8") == good


def test_recover_torn_tail_keeps_valid_unterminated_line(session_file):
    """A final line without its newline but valid JSON is a complete entry —
    kept, and NOT counted as torn."""
    good = _header_line() + _message_line("complete", "e1")
    unterminated = _message_line("complete too", "e2", role="assistant").rstrip("\n")
    session_file.write_text(good + unterminated, encoding="utf-8")

    recovery = recover_torn_tail(session_file)

    assert not recovery.recovered
    assert session_file.read_text(encoding="utf-8") == good + unterminated


def test_recover_torn_tail_stops_at_first_corrupt_line(session_file):
    good = _header_line() + _message_line("complete", "e1")
    corrupt = "this is not json at all\n"
    after = _message_line("written after corruption", "e3")
    session_file.write_text(good + corrupt + after, encoding="utf-8")

    recovery = recover_torn_tail(session_file)

    assert recovery.recovered
    assert session_file.read_text(encoding="utf-8") == good


def test_recover_torn_tail_noop_on_clean_file(session_file):
    good = _header_line() + _message_line("complete", "e1")
    session_file.write_text(good, encoding="utf-8")
    before = session_file.read_bytes()

    recovery = recover_torn_tail(session_file)

    assert not recovery.recovered
    assert session_file.read_bytes() == before


def test_recover_torn_tail_missing_file(session_file):
    assert not recover_torn_tail(session_file).recovered


def test_session_load_recovers_torn_tail(session_file):
    good = _header_line() + _message_line("complete", "e1", role="assistant")
    torn = _message_line("torn", "e2")[:40]
    session_file.write_text(good + torn, encoding="utf-8")

    session = Session.load(session_file)

    assert session.durable_recovery is not None
    assert session.durable_recovery.recovered
    assert len(session._entries) == 1
    # The file is clean for the next incremental append:
    assert session_file.read_text(encoding="utf-8") == good


def test_session_load_clean_file_has_no_recovery(session_file):
    session_file.write_text(_header_line() + _message_line("hi", "e1"), encoding="utf-8")

    session = Session.load(session_file)

    assert session.durable_recovery is None


# ---------------------------------------------------------------------
# The classic path still exists (merge-back safety)
# ---------------------------------------------------------------------


def test_disabled_durable_keeps_classic_write_path(session_file, monkeypatch):
    settings = DurableSettings(enabled=False, fsync=False, recover_torn_tail=False)
    monkeypatch.setattr("kon.durable.durable_settings", lambda: settings)

    session = Session.create(str(session_file.parent), persist=False)
    session._session_file = session_file
    session._write_all()

    assert session_file.exists()
    assert session_file.read_text(encoding="utf-8").startswith("{")
    assert list(session_file.parent.glob(".tmp-*")) == []


def test_disabled_durable_skips_recovery(session_file, monkeypatch):
    settings = DurableSettings(enabled=False, fsync=False, recover_torn_tail=False)
    monkeypatch.setattr("kon.durable.durable_settings", lambda: settings)
    good = _header_line() + _message_line("complete", "e1")
    torn = _message_line("torn", "e2")[:40]
    session_file.write_text(good + torn, encoding="utf-8")

    session = Session.load(session_file)

    # Classic behaviour: the torn line is skipped on parse, left on disk.
    assert session.durable_recovery is None
    assert len(session._entries) == 1
    assert torn in session_file.read_text(encoding="utf-8")
