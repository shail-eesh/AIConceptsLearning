"""Versioned prompt loader.

CONCEPT: prompts as versioned artifacts (see docs/concepts/prompt-versioning-caching.md)

Prompts live in `/prompts/<name>/vN.md`, version-controlled and reviewed like code
(ADR-006): never inlined in Python, never edited in production. This loader reads a named
prompt at a specific version (or the latest), and returns it with a `ref` string
(`"chat_system@v1"`) that gets stamped into traces/logs — so every LLM call is
attributable to an exact prompt version, and a prompt change is a diff in a PR.

WHY version in the filename (not just git history): it lets two versions coexist (e.g. for
an A/B eval), and makes the version an explicit, testable value rather than an implicit
"whatever HEAD says".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Repo-root/prompts, resolved from this file so it works regardless of cwd.
# prompts.py -> agents -> portfoliopilot -> src -> <repo root>
_DEFAULT_PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"

_VERSION_RE = re.compile(r"^v(\d+)\.md$")


@dataclass(frozen=True)
class LoadedPrompt:
    """A prompt's text plus its identity, for stamping into traces."""

    name: str
    version: str  # e.g. "v1"
    text: str

    @property
    def ref(self) -> str:
        """Stable reference for observability, e.g. 'chat_system@v1'."""
        return f"{self.name}@{self.version}"


class PromptLibrary:
    """Loads versioned prompts from the `/prompts` directory."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base = base_dir or _DEFAULT_PROMPTS_DIR

    def load(self, name: str, version: str | None = None) -> LoadedPrompt:
        """Load `name` at `version` (e.g. 'v1'), or the latest version if omitted."""
        folder = self._base / name
        if not folder.is_dir():
            raise FileNotFoundError(f"No prompt folder: {folder}")

        resolved = version or self._latest_version(folder)
        path = folder / f"{resolved}.md"
        if not path.is_file():
            raise FileNotFoundError(f"No prompt file: {path}")
        return LoadedPrompt(name=name, version=resolved, text=path.read_text("utf-8").strip())

    def _latest_version(self, folder: Path) -> str:
        """Pick the highest vN.md in a prompt folder."""
        versions: list[int] = []
        for child in folder.iterdir():
            match = _VERSION_RE.match(child.name)
            if match:
                versions.append(int(match.group(1)))
        if not versions:
            raise FileNotFoundError(f"No versioned prompts (vN.md) in {folder}")
        return f"v{max(versions)}"
