import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _get_package_name() -> str:
    pyproject_path = Path(__file__).parent.parent.parent / "pyproject.toml"
    if pyproject_path.exists():
        try:
            data = tomllib.loads(pyproject_path.read_text())
            return data["project"]["name"]
        except Exception:
            pass
    return "kon-coding-agent"


PACKAGE_NAME = _get_package_name()

# Candidate installed-dist names, in order. The source-tree case resolves
# PACKAGE_NAME from pyproject.toml; installed wheels may carry another dist
# name than the one the source tree declares, and a miss used to fall
# through to a hardcoded string that went stale every release —
# installations reported "0.4.6" while running 0.4.7 (the exact staleness
# the update check exists to catch).
# importlib.metadata distribution search as the net.
_CANDIDATE_NAMES = (PACKAGE_NAME, "kon-coding-agent", "eva-code-agent", "eva-coding-agent")


def _resolve_version() -> str:
    seen: set[str] = set()
    for name in _CANDIDATE_NAMES:
        if name in seen:
            continue
        seen.add(name)
        try:
            return version(name)
        except PackageNotFoundError:
            continue
    # Last resort: any installed dist that ships this package.
    try:
        from importlib.metadata import packages_distributions

        for dists in packages_distributions().values():
            for dist in dists:
                if dist.lower().startswith(("eva-code", "eva-coding", "kon-coding")):
                    return version(dist)
    except Exception:
        pass
    return "0.0.0+unknown"


VERSION = _resolve_version()
