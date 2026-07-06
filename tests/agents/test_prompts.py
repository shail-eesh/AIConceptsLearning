"""Tests for the versioned prompt loader."""

from __future__ import annotations

from pathlib import Path

import pytest

from portfoliopilot.agents.prompts import PromptLibrary


def test_loads_real_chat_system_prompt() -> None:
    # Loads the actual /prompts/chat_system/v1.md from the repo.
    prompt = PromptLibrary().load("chat_system")
    assert prompt.version == "v1"
    assert prompt.ref == "chat_system@v1"
    assert "NEVER compute" in prompt.text  # the hard rule is present


def test_latest_version_selection(tmp_path: Path) -> None:
    folder = tmp_path / "greeting"
    folder.mkdir()
    (folder / "v1.md").write_text("hello v1", encoding="utf-8")
    (folder / "v2.md").write_text("hello v2", encoding="utf-8")

    lib = PromptLibrary(base_dir=tmp_path)
    assert lib.load("greeting").version == "v2"  # latest
    assert lib.load("greeting", version="v1").text == "hello v1"  # pinned


def test_missing_prompt_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        PromptLibrary(base_dir=tmp_path).load("nope")
