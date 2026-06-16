from pathlib import Path

from mini_code_agent.tools import ListFilesTool, ReadFileTool, SearchTextTool, WriteFileTool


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
    result = reader.run({"path": "../secret.txt"})
    assert not result.ok
    assert "workspace" in result.output
