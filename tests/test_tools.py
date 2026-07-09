from pathlib import Path

import pytest

from mini_code_agent.policy import PolicyError
from mini_code_agent.tools import (
    BackupFileTool,
    ListBackupsTool,
    ListFilesTool,
    ReadFileTool,
    RestoreFileTool,
    SearchTextTool,
    ShowDiffTool,
    WriteFileTool,
)


def test_file_tools_roundtrip(tmp_path: Path):
    writer = WriteFileTool(tmp_path)
    reader = ReadFileTool(tmp_path)
    lister = ListFilesTool(tmp_path)
    searcher = SearchTextTool(tmp_path)

    result = writer.run({"path": "src/hello.py", "content": "print('hello')\n"})
    assert result.ok

    assert "print" in reader.run({"path": "src/hello.py"}).output
    assert "src/hello.py" in lister.run({"path": "."}).output
    assert "src/hello.py:1" in searcher.run({"path": ".", "keyword": "hello"}).output


def test_file_tools_block_path_escape(tmp_path: Path):
    reader = ReadFileTool(tmp_path)
    with pytest.raises(PolicyError, match="workspace"):
        reader.run({"path": "../secret.txt"})


# ── Person B: Backup / Restore / ListBackups / Diff tests ──────────────


def test_backup_file_creates_backup(tmp_path: Path):
    """BackupFileTool creates a .bak file under .backups/<path>/."""
    # Prepare
    src = tmp_path / "hello.txt"
    src.write_text("Hello, world!")

    bak = BackupFileTool(tmp_path)
    result = bak.run({"path": "hello.txt"})
    assert result.ok, result.output
    assert "backup created" in result.output
    assert ".backups" in result.output or ".bak" in result.output

    # Verify backup file exists on disk
    backup_dir = tmp_path / ".backups" / "hello.txt"
    bak_files = list(backup_dir.glob("*.bak"))
    assert len(bak_files) == 1, f"expected 1 backup, got {len(bak_files)}"
    assert bak_files[0].read_text() == "Hello, world!"


def test_backup_file_twice_creates_two_backups(tmp_path: Path):
    """Multiple backups of the same file each create a separate .bak file."""
    src = tmp_path / "counter.txt"
    src.write_text("v1")

    bak = BackupFileTool(tmp_path)
    r1 = bak.run({"path": "counter.txt"})
    assert r1.ok

    src.write_text("v2")
    r2 = bak.run({"path": "counter.txt"})
    assert r2.ok

    backup_dir = tmp_path / ".backups" / "counter.txt"
    bak_files = sorted(backup_dir.glob("*.bak"))
    assert len(bak_files) == 2, f"expected 2 backups, got {len(bak_files)}"
    assert bak_files[0].read_text() == "v1"
    assert bak_files[1].read_text() == "v2"


def test_backup_file_missing_path(tmp_path: Path):
    """BackupFileTool returns error for non-existent files."""
    bak = BackupFileTool(tmp_path)
    result = bak.run({"path": "nonexistent.py"})
    assert not result.ok
    assert "not found" in result.output


def test_restore_file_restores_content(tmp_path: Path):
    """RestoreFileTool restores file content from a backup."""
    src = tmp_path / "restore_me.txt"
    src.write_text("original content")

    bak_tool = BackupFileTool(tmp_path)
    bak_result = bak_tool.run({"path": "restore_me.txt"})
    assert bak_result.ok

    # Modify file
    src.write_text("modified content")
    assert src.read_text() == "modified content"

    # List backups to find the filename
    list_tool = ListBackupsTool(tmp_path)
    list_result = list_tool.run({"path": "restore_me.txt"})
    assert list_result.ok
    # Extract backup filename from list output
    lines = list_result.output.splitlines()
    bak_filename = None
    for line in lines:
        if ".bak" in line:
            bak_filename = line.strip().split()[0]
            break
    assert bak_filename, f"could not parse backup filename from:\n{list_result.output}"

    # Restore
    restore_tool = RestoreFileTool(tmp_path)
    restore_result = restore_tool.run({"path": "restore_me.txt", "backup": bak_filename})
    assert restore_result.ok, restore_result.output
    assert src.read_text() == "original content"


def test_restore_file_missing_backup(tmp_path: Path):
    """RestoreFileTool returns clear error for a missing backup."""
    src = tmp_path / "foo.txt"
    src.write_text("data")

    restore_tool = RestoreFileTool(tmp_path)
    result = restore_tool.run({"path": "foo.txt", "backup": "nonexistent.bak"})
    assert not result.ok
    assert "no backups" in result.output or "not found" in result.output


def test_list_backups_shows_backups(tmp_path: Path):
    """ListBackupsTool correctly lists all backups for a file."""
    src = tmp_path / "data.txt"
    src.write_text("version 1")

    bak_tool = BackupFileTool(tmp_path)
    bak_tool.run({"path": "data.txt"})
    src.write_text("version 2")
    bak_tool.run({"path": "data.txt"})

    list_tool = ListBackupsTool(tmp_path)
    result = list_tool.run({"path": "data.txt"})
    assert result.ok
    assert "2 backup(s)" in result.output or "Total:" in result.output


def test_list_backups_no_backups(tmp_path: Path):
    """ListBackupsTool reports no backups when none exist."""
    list_tool = ListBackupsTool(tmp_path)
    result = list_tool.run({"path": "untracked.py"})
    assert result.ok
    assert "no backups" in result.output


def test_show_diff_shows_changes(tmp_path: Path):
    """ShowDiffTool displays unified diff between current and backup."""
    src = tmp_path / "example.py"
    src.write_text("line1\nline2\nline3\n")

    bak_tool = BackupFileTool(tmp_path)
    bak_result = bak_tool.run({"path": "example.py"})
    assert bak_result.ok

    # Modify file
    src.write_text("line1\nline2_modified\nline3\nline4\n")

    # Parse backup filename from the backup result
    # Backup result: "backup created: .backups/example.py/20260708_143000.bak (15 bytes)"
    bak_filename = Path(bak_result.output.split()[-3]).name

    diff_tool = ShowDiffTool(tmp_path)
    result = diff_tool.run({"path": "example.py", "backup": bak_filename})
    assert result.ok, result.output
    assert "+" in result.output  # added/changed lines
    assert "-" in result.output  # removed lines
    # Specific changes
    assert "line2_modified" in result.output
    assert "line4" in result.output


def test_show_diff_no_changes(tmp_path: Path):
    """ShowDiffTool reports no differences when file hasn't changed."""
    src = tmp_path / "stable.txt"
    src.write_text("unchanged")

    bak_tool = BackupFileTool(tmp_path)
    bak_result = bak_tool.run({"path": "stable.txt"})
    bak_filename = Path(bak_result.output.split()[-3]).name

    diff_tool = ShowDiffTool(tmp_path)
    result = diff_tool.run({"path": "stable.txt", "backup": bak_filename})
    assert result.ok
    assert "No differences" in result.output


def test_show_diff_missing_backup(tmp_path: Path):
    """ShowDiffTool returns error for missing backup."""
    diff_tool = ShowDiffTool(tmp_path)
    result = diff_tool.run({"path": "unknown.txt", "backup": "ghost.bak"})
    assert not result.ok


# ── Person B 改进：restore / diff 支持 "latest" ──────────────


def test_restore_file_latest(tmp_path: Path):
    """RestoreFileTool with backup='latest' restores from newest backup."""
    src = tmp_path / "versioned.txt"
    src.write_text("v1")

    bak = BackupFileTool(tmp_path)
    bak.run({"path": "versioned.txt"})
    src.write_text("v2")
    bak.run({"path": "versioned.txt"})
    src.write_text("v3_modified")

    restore = RestoreFileTool(tmp_path)
    result = restore.run({"path": "versioned.txt", "backup": "latest"})
    assert result.ok, result.output
    assert "latest" in result.output or "restored" in result.output
    # Should restore v2 (the latest backup)
    assert src.read_text() == "v2"


def test_show_diff_latest(tmp_path: Path):
    """ShowDiffTool with backup='latest' compares against most recent backup."""
    src = tmp_path / "diff_test.txt"
    src.write_text("original\nline2\n")

    bak = BackupFileTool(tmp_path)
    bak.run({"path": "diff_test.txt"})
    src.write_text("original\nmodified\n")

    diff = ShowDiffTool(tmp_path)
    result = diff.run({"path": "diff_test.txt", "backup": "latest"})
    assert result.ok, result.output
    assert "+" in result.output
    assert "modified" in result.output


def test_backup_max_backups_limit(tmp_path: Path):
    """BackupFileTool only keeps up to max_backups backups per file."""
    src = tmp_path / "limited.txt"
    src.write_text("content")

    # max_backups=3, create 5 backups
    bak = BackupFileTool(tmp_path, max_backups=3)
    for i in range(5):
        src.write_text(f"version_{i}")
        import time
        time.sleep(0.01)
        bak.run({"path": "limited.txt"})

    # Verify only 3 remain
    backup_dir = tmp_path / ".backups" / "limited.txt"
    remaining = list(backup_dir.glob("*.bak"))
    assert len(remaining) == 3, f"expected 3 backups, got {len(remaining)}"


def test_restore_file_no_backups(tmp_path: Path):
    """RestoreFileTool returns clear error when no backups exist."""
    src = tmp_path / "nobackup.txt"
    src.write_text("data")

    restore = RestoreFileTool(tmp_path)
    result = restore.run({"path": "nobackup.txt", "backup": "latest"})
    assert not result.ok
    assert "no backups" in result.output
