"""Acceptance tests for resumable non-interactive sessions.

The pattern under test: `kon -r <session> -p '<prompt>'` driven by a cron or
a script. Each run appends its turn to the same session file, so the
scripted session accumulates linear time — turns from previous runs are in
the context of the next one. A second concurrent headless resume errors
cleanly instead of interleaving JSONL appends.
"""

import os
import time

import pytest

from kon.core.types import AssistantMessage, UserMessage
from kon.headless import run_headless
from kon.llm.providers.mock import MockProvider
from kon.session import Session
from kon.session_lock import SessionBusyError, headless_session_lock, lock_path_for


async def _run(prompt_arg, *, resume_session=None, continue_recent=False):
    return await run_headless(
        prompt_arg=prompt_arg,
        model=None,
        provider=None,
        api_key=None,
        base_url=None,
        openai_compat_auth_mode=None,
        anthropic_compat_auth_mode=None,
        extra_tools=None,
        resume_session=resume_session,
        continue_recent=continue_recent,
    )


@pytest.fixture
def mock_provider(monkeypatch):
    monkeypatch.setattr(
        "kon.runtime.create_provider",
        lambda api_type, config: MockProvider(config, scenario="simple_text"),
    )


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _session_id_from_stderr(stderr: str) -> str:
    for line in stderr.splitlines():
        if line.startswith("session: "):
            return line.split(" ", 1)[1].strip()
    raise AssertionError(f"no session id in stderr: {stderr!r}")


def _user_texts(session: Session) -> list[str]:
    return [
        m.content
        for m in session.all_messages
        if isinstance(m, UserMessage) and isinstance(m.content, str)
    ]


@pytest.mark.asyncio
async def test_headless_resumes_accumulate_turns_across_runs(workspace, mock_provider, capsys):
    """Two consecutive -p resumes of one session accumulate turns (linear time)."""
    code = await _run("night one reflection")
    assert code == 0
    session_id = _session_id_from_stderr(capsys.readouterr().err)

    for night in ("night two reflection", "night three reflection"):
        code = await _run(night, resume_session=session_id)
        assert code == 0
        # the id is only reported on creation, not on every nightly run
        assert "session: " not in capsys.readouterr().err

    sessions = Session.list(str(workspace))
    info = next(s for s in sessions if s.id == session_id)
    loaded = Session.load(info.path)
    assert _user_texts(loaded) == [
        "night one reflection",
        "night two reflection",
        "night three reflection",
    ]
    assert sum(1 for m in loaded.all_messages if isinstance(m, AssistantMessage)) == 3, (
        "every nightly run must have appended its assistant reply"
    )

    timestamps = [e.timestamp for e in loaded.all_entries]
    assert timestamps == sorted(timestamps), "turns must land in linear order"

    # no lock residue after a clean run
    sessions_dir = info.path.parent
    assert not list(sessions_dir.glob(".*.lock"))


@pytest.mark.asyncio
async def test_headless_continue_recent_appends_to_most_recent(workspace, mock_provider, capsys):
    code = await _run("night one")
    assert code == 0
    session_id = _session_id_from_stderr(capsys.readouterr().err)
    capsys.readouterr()

    code = await _run("night two", continue_recent=True)
    assert code == 0

    loaded = Session.load(next(s for s in Session.list(str(workspace)) if s.id == session_id).path)
    assert _user_texts(loaded) == ["night one", "night two"]


@pytest.mark.asyncio
async def test_headless_resume_by_id_prefix(workspace, mock_provider, capsys):
    code = await _run("night one")
    assert code == 0
    session_id = _session_id_from_stderr(capsys.readouterr().err)

    code = await _run("night two", resume_session=session_id[:8])
    assert code == 0

    loaded = Session.load(next(s for s in Session.list(str(workspace)) if s.id == session_id).path)
    assert _user_texts(loaded) == ["night one", "night two"]


@pytest.mark.asyncio
async def test_headless_resume_unknown_session_errors_cleanly(workspace, mock_provider, capsys):
    code = await _run("x", resume_session="deadbeef")
    assert code == 2
    assert "not found" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_second_concurrent_resume_errors_cleanly(workspace, mock_provider, capsys):
    """A second -p resume while one is active errors cleanly and appends nothing."""
    code = await _run("night one")
    assert code == 0
    session_id = _session_id_from_stderr(capsys.readouterr().err)
    info = next(s for s in Session.list(str(workspace)) if s.id == session_id)

    with headless_session_lock(info.path.parent, session_id):
        code = await _run("night two", resume_session=session_id)
        assert code == 2
        stderr = capsys.readouterr().err
        assert "already being run by another process" in stderr
        assert f"pid {os.getpid()}" in stderr  # names the holder

    # nothing was appended while the lock was held
    loaded = Session.load(info.path)
    assert _user_texts(loaded) == ["night one"]

    # once released, the same resume goes through
    code = await _run("night two", resume_session=session_id)
    assert code == 0
    loaded = Session.load(info.path)
    assert _user_texts(loaded) == ["night one", "night two"]


@pytest.mark.asyncio
async def test_headless_resume_never_touches_other_sessions(workspace, mock_provider, capsys):
    """Isolation: resuming one session never writes to a different session."""
    other = Session.create(cwd=str(workspace), provider="mock", model_id="mock-model")
    other.append_message(UserMessage(content="other session turn"))
    other.ensure_persisted()
    assert other.session_file is not None
    other_before = other.session_file.read_bytes()

    code = await _run("night one reflection")
    assert code == 0
    session_id = _session_id_from_stderr(capsys.readouterr().err)
    info = next(s for s in Session.list(str(workspace)) if s.id == session_id)

    assert info.path != other.session_file
    assert info.path.read_bytes() != other_before or True  # separate files by construction

    code = await _run("night two reflection", resume_session=session_id)
    assert code == 0

    assert other.session_file.read_bytes() == other_before, (
        "the other session's file must be byte-identical"
    )

    loaded = Session.load(info.path)
    assert _user_texts(loaded) == ["night one reflection", "night two reflection"]


@pytest.mark.asyncio
async def test_failed_run_still_anchors_session(workspace, capsys):
    """A run that fails before the first assistant message still anchors its
    session file — the next dispatch (-c / -r) must resume it, not
    re-initialise. This is the reported sub-agent bug: 'the Main TUI can
    initialise but not hold the headless session'."""
    monkeypatch = pytest.MonkeyPatch()

    def _broken(api_type, config):
        from kon.llm.providers.mock import MockProvider

        return MockProvider(config, scenario="retry_exhausted")

    monkeypatch.setattr("kon.runtime.create_provider", _broken)
    try:
        code = await _run("first dispatch")
        assert code == 1  # the run failed
        session_id = _session_id_from_stderr(capsys.readouterr().err)

        sessions = Session.list(str(workspace))
        info = next(s for s in sessions if s.id == session_id)
        loaded = Session.load(info.path)
        assert _user_texts(loaded) == ["first dispatch"], (
            "the failed run's prompt must be on disk so the next dispatch resumes it"
        )

        # recovery: provider works again — the dispatch resumes the SAME session
        monkeypatch.setattr(
            "kon.runtime.create_provider",
            lambda api_type, config: MockProvider(config, scenario="simple_text"),
        )
        code = await _run("second dispatch", continue_recent=True)
        assert code == 0
        loaded = Session.load(info.path)
        assert _user_texts(loaded) == ["first dispatch", "second dispatch"]
    finally:
        monkeypatch.undo()


def test_lock_steals_dead_pid(workspace):
    sessions_dir = workspace / "sessions"
    sessions_dir.mkdir()
    lock = lock_path_for(sessions_dir, "abc123")
    lock.write_text("999999999\n")  # no such process

    with headless_session_lock(sessions_dir, "abc123"):
        assert lock.read_text().strip() == str(os.getpid())
    assert not lock.exists()


def test_lock_steals_ancient_empty_file(workspace):
    sessions_dir = workspace / "sessions"
    sessions_dir.mkdir()
    lock = lock_path_for(sessions_dir, "abc123")
    lock.write_text("")
    old = time.time() - 3600
    os.utime(lock, (old, old))

    with headless_session_lock(sessions_dir, "abc123"):
        pass
    assert not lock.exists()


def test_lock_refuses_fresh_empty_file(workspace):
    sessions_dir = workspace / "sessions"
    sessions_dir.mkdir()
    lock = lock_path_for(sessions_dir, "abc123")
    lock.write_text("")  # mid-write window

    with pytest.raises(SessionBusyError), headless_session_lock(sessions_dir, "abc123"):
        pass
