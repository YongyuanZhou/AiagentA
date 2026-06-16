import json

import pytest

from todo_store import add_task, complete_task, list_open_tasks, load_tasks, save_tasks


def test_load_missing_file_returns_empty_list(tmp_path):
    assert load_tasks(tmp_path / "tasks.json") == []


def test_bad_json_has_clear_error(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text("{bad json", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid task file"):
        load_tasks(path)


def test_add_task_creates_parent_directory_and_unique_id(tmp_path):
    path = tmp_path / "nested" / "tasks.json"
    save_tasks(path, [{"id": 2, "title": "old", "done": False}])

    task = add_task(path, "new")

    assert task == {"id": 3, "title": "new", "done": False}
    assert load_tasks(path)[-1]["id"] == 3


def test_complete_task_accepts_string_id_and_persists(tmp_path):
    path = tmp_path / "tasks.json"
    save_tasks(path, [{"id": 1, "title": "ship", "done": False}])

    task = complete_task(path, "1")

    assert task["done"] is True
    assert load_tasks(path)[0]["done"] is True


def test_list_open_tasks(tmp_path):
    path = tmp_path / "tasks.json"
    save_tasks(
        path,
        [
            {"id": 1, "title": "done", "done": True},
            {"id": 2, "title": "open", "done": False},
        ],
    )

    assert list_open_tasks(path) == [{"id": 2, "title": "open", "done": False}]
