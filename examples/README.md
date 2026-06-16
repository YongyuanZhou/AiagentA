# Examples

这些示例用于拉开大作业完成层次。所有项目都可以作为 `--workspace` 传给 Mini Code Agent。

## Level 1: buggy_project

难度：入门

推荐任务：

```bash
python -m mini_code_agent --workspace examples/buggy_project "修复 calculator.py 中的 bug，并运行 pytest"
```

考察点：

- 读取单个 Python 文件。
- 根据测试定位边界条件。
- 修改源码并运行 pytest。
- 保存完整运行轨迹。

适合完成基础要求的同学。

## Level 2: text_tools_project

难度：基础进阶

推荐任务：

```bash
python -m mini_code_agent --workspace examples/text_tools_project "根据测试修复 text_tools.py，并说明修改原因"
```

考察点：

- 从测试中理解文本处理规则。
- 处理大小写、标点、空白字符、排序稳定性。
- 需要读源代码和测试文件。

适合已经掌握 ReAct + 文件工具的同学。

## Level 3: todo_project

难度：中等

推荐任务：

```bash
python -m mini_code_agent --workspace examples/todo_project "修复 todo_store.py 的任务存储逻辑，并运行 pytest"
```

考察点：

- 跨多个函数定位状态管理 bug。
- 理解 JSON 文件读写。
- 处理缺失文件、坏 JSON、ID 生成、状态更新。
- 需要避免破坏已有接口。

适合希望做出较完整 Code Agent 展示的同学。

## Level 4: grades_project

难度：挑战

推荐任务：

```bash
python -m mini_code_agent --workspace examples/grades_project "修复成绩统计包，让所有测试通过，并输出修复摘要"
```

考察点：

- 多文件项目定位。
- CSV 解析、数据清洗、统计计算。
- 排名规则和异常处理。
- 需要在 `student_grades/` 包内维护清晰结构。

适合愿意扩展工具、Prompt、上下文工程或评估能力的同学。

## 建议评分区分

- 只跑通 Level 1：完成最小闭环。
- 跑通 Level 2：能从测试推断规则。
- 跑通 Level 3：能处理小项目状态逻辑。
- 跑通 Level 4：具备跨文件代码库维护能力。
- 额外加分：为这些示例新增自己的测试集、轨迹评估脚本、人工确认写文件、patch 工具、Markdown 报告导出。
