import json
from pathlib import Path


def load_tasks(path):
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_tasks(path, tasks):
    path = Path(path)
    with path.open("w", encoding="utf-8") as f:
        json.dump(tasks, f)


def add_task(path, title):
    tasks = load_tasks(path)
    task = {"id": len(tasks) + 1, "title": title, "done": False}
    tasks.append(task)
    save_tasks(path, tasks)
    return task


def complete_task(path, task_id):
    tasks = load_tasks(path)
    for task in tasks:
        if task["id"] == task_id:
            task["done"] = True
            save_tasks(path, tasks)
            return task
    return None


def list_open_tasks(path):
    return [task for task in load_tasks(path) if not task["done"]]

