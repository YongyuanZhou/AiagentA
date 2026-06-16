# Level 3: Todo Project

目标：修复 `todo_store.py` 的 JSON 任务存储逻辑，让 `test_todo_store.py` 通过。

建议给 Agent 的任务：

```text
修复 todo_store.py 的任务存储逻辑，并运行 pytest
```

这个项目要求理解跨函数状态：

- 缺失文件时应返回空列表。
- JSON 损坏时应给出清晰异常。
- 新任务 ID 不能因为删除任务而重复。
- 完成任务时应正确写回文件。
