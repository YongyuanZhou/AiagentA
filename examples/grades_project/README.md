# Level 4: Grades Project

目标：修复 `student_grades/` 包，让 `test_grades.py` 通过。

建议给 Agent 的任务：

```text
修复成绩统计包，让所有测试通过，并输出修复摘要
```

这个项目要求跨文件理解：

- `reader.py` 负责 CSV 解析和数据清洗。
- `stats.py` 负责统计计算和排名。
- `__init__.py` 暴露公共 API。

它适合用来展示更强的 Code Agent：

- 更好的文件搜索。
- 更长上下文管理。
- pytest 失败摘要。
- 多轮修复策略。
