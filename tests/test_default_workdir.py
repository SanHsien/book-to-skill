import os

import pytest

from book_to_skill.config import default_output_dir


def test_default_output_dir_honours_env(monkeypatch, tmp_path):
    monkeypatch.setenv("BOOK_SKILL_WORKDIR", str(tmp_path / "custom"))
    assert default_output_dir() == tmp_path / "custom"


@pytest.mark.skipif(os.name != "nt", reason="WindowsPath cannot be instantiated on POSIX")
def test_default_output_dir_windows_uses_localappdata(monkeypatch, tmp_path):
    monkeypatch.delenv("BOOK_SKILL_WORKDIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert default_output_dir() == tmp_path / "Local" / "book-to-skill" / "work"


@pytest.mark.skipif(os.name != "posix", reason="PosixPath cannot be instantiated on Windows")
def test_default_output_dir_posix_uses_shared_temp(monkeypatch, tmp_path):
    monkeypatch.delenv("BOOK_SKILL_WORKDIR", raising=False)
    monkeypatch.setattr(
        "book_to_skill.config.tempfile.gettempdir",
        lambda: str(tmp_path / "tmp"),
    )
    assert default_output_dir() == tmp_path / "tmp" / "book_skill_work"


def test_metadata_records_the_workdir_the_run_used(monkeypatch, tmp_path):
    """Cleanup deletes what this field names, so it must be the resolved path.

    Re-deriving the workdir at cleanup time can name a different directory --
    a concurrent run's, or the previous one if ``BOOK_SKILL_WORKDIR`` changed
    since the extraction -- and ``rmtree`` does not ask twice. Taken from the
    small, additive half of upstream PR #184.
    """
    import json

    from book_to_skill import utils
    from book_to_skill.utils import main

    workdir = tmp_path / "run-workdir"
    source = tmp_path / "sample.md"
    source.write_text(
        "# Chapter 1\n\nSome body text for the extractor.\n", encoding="utf-8"
    )

    monkeypatch.setattr("sys.argv", ["extract.py", str(source), "--install-missing", "no"])
    monkeypatch.setattr(utils, "OUTPUT_DIR", workdir)
    monkeypatch.setattr(utils, "OUTPUT_TEXT", workdir / "full_text.txt")
    monkeypatch.setattr(utils, "OUTPUT_META", workdir / "metadata.json")
    monkeypatch.setattr(utils, "prepare_dependencies", lambda *a: None)

    main()

    metadata = json.loads((workdir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["workdir"] == str(workdir)
    assert metadata["output_text"] == str(workdir / "full_text.txt")


def test_env_override_expands_tilde(monkeypatch, tmp_path):
    """BOOK_SKILL_WORKDIR="~/x" must mean $HOME/x, not a literal "./~/x".

    Adapted from upstream PR #339 to this fork's default_output_dir().
    """
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # expanduser on Windows
    monkeypatch.setenv("BOOK_SKILL_WORKDIR", "~/bts-work")

    assert default_output_dir() == tmp_path / "bts-work"


def test_relative_env_override_is_made_absolute(monkeypatch, tmp_path):
    """metadata.json records the workdir and cleanup deletes it, so a relative
    value must not change meaning with the current directory (upstream PR #339)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOOK_SKILL_WORKDIR", "rel-work")

    result = default_output_dir()
    assert result.is_absolute()
    assert result == tmp_path / "rel-work"


def test_env_override_does_not_resolve_symlinks(monkeypatch, tmp_path):
    """prepare_output_dir refuses a symlinked workdir; resolving here would hide it."""
    target = tmp_path / "real"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable on this host (WinError 1314 without Developer Mode)")
    monkeypatch.setenv("BOOK_SKILL_WORKDIR", str(link))

    assert default_output_dir() == link
