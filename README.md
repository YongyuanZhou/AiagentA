# Mini Code Agent 开发指南

本项目是 Python 小学期大作业二的基础代码框架。你们需要在现有框架上继续开发，使其能够完成 Python 项目的代码阅读、问题定位、代码修改、测试运行和结果说明。

本次作业的重点不是让模型一次性生成一段代码，而是理解并实现一个可运行、可追踪、可验证的 Code Agent。最终提交内容包括代码、运行日志、测试结果和设计说明。

建议每组 3—5 人合作完成。

---

## 1. 项目目标

完成本项目后，你们应能够说明并实现以下内容：

1. Agent 如何根据用户任务进行多轮执行。
2. LLM 如何通过结构化输出调用工具。
3. 工具系统如何完成文件读取、代码写入、目录检索、pytest 运行等操作。
4. 代码修改为什么需要 workspace 路径限制、diff、备份或确认机制。
5. 运行轨迹如何记录 Agent 的每一步决策。
6. 如何用测试结果判断 Agent 是否真的完成任务。

---

## 2. 当前框架功能

当前代码已经提供以下基础能力：

* 命令行运行入口。
* JSON 格式的 ReAct 执行循环。
* `mock` 和 `real` 两种 LLM 模式。
* 工具注册与工具调用机制。
* 文件读取、文件写入、目录列表、文本搜索、运行 Python、运行 pytest 等基础工具。
* workspace 路径安全限制。
* `logs/` 运行轨迹保存。
* 多个不同难度的示例项目。

其中，`mock` 模式用于本地演示，不需要 API Key；`real` 模式用于接入真实大模型服务。

---

## 3. 快速开始

进入项目目录：

```bash
cd CodeAgent
```

安装依赖：

```bash
pip install -r requirements.txt
```

运行一个本地演示：

```bash
python -m mini_code_agent --workspace examples/buggy_project "修复 calculator.py 中的 bug，并运行 pytest"
```

默认情况下，程序使用 `LLM_MODE=mock`。该模式不调用真实模型，可以用于检查命令行入口、工具注册、Agent 主循环和日志保存是否正常。

进入交互模式：

```bash
python -m mini_code_agent --workspace examples/buggy_project
```

交互命令：

```text
:tools   查看当前已注册工具
:quit    退出
```

---

## 4. 使用真实模型

正式运行 Code Agent 时，需要切换到真实模型模式。框架使用 OpenAI-compatible Chat Completions API，因此可以接入 OpenAI、DeepSeek、Qwen、Ollama、vLLM、LiteLLM 等兼容服务。

可以复制环境变量模板：

```bash
cp .env.example .env
```

也可以直接设置环境变量：

```bash
export LLM_MODE=real
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_API_KEY=你的密钥
export LLM_MODEL=gpt-4o-mini
```

运行示例：

```bash
python -m mini_code_agent --workspace examples/text_tools_project "根据测试修复 text_tools.py，并说明修改原因"
```

注意事项：

1. 不要把 API Key 写进代码。
2. 不要提交 `.env` 文件。
3. 如果模型输出不是合法 JSON，需要改进 prompt、解析逻辑或重试机制。
4. 如果使用课程统一模型服务，按照课程提供的 `LLM_BASE_URL` 和 `LLM_MODEL` 配置即可。

---

## 5. 项目结构

核心目录如下：

```text
mini_code_agent/
  agent/
    base.py              # Agent 抽象基类
    react_agent.py       # ReAct Code Agent
    plan_agent.py        # Plan-and-Solve 教学骨架
    reflection_agent.py  # Reflection 教学骨架
  tools/
    base.py              # Tool / ToolResult 基类
    registry.py          # 工具注册表
    file_tools.py        # read_file / write_file / list_files
    code_tools.py        # run_python / run_pytest
    search_tools.py      # search_text
  config.py              # 环境变量配置
  llm.py                 # mock / real LLMClient
  logger.py              # 运行轨迹保存
  message.py             # Message / Trace 数据结构
  policy.py              # workspace 路径权限控制
  cli.py                 # 命令行入口与工具注册
```

---

## 6. ReAct Code Agent 工作流程

当前主要使用的 Agent 位于：

```text
mini_code_agent/agent/react_agent.py
```

它的执行流程如下：

```text
用户输入任务
  -> 构造 Prompt
  -> 调用 LLM
  -> LLM 输出 JSON
  -> 根据 action 调用工具
  -> 工具返回 Observation
  -> 将 Observation 加入下一轮上下文
  -> 重复执行，直到输出 final
```

模型调用工具时应输出类似格式：

```json
{
  "thought": "我需要先查看测试文件，确认失败条件。",
  "action": {
    "name": "read_file",
    "arguments": {
      "path": "test_calculator.py"
    }
  }
}
```

任务完成时输出：

```json
{
  "final": "已修复 divide 和 average 的边界条件，并通过 pytest 验证。"
}
```

如果真实模型不能稳定输出上述 JSON，需要对 `SYSTEM_PROMPT`、JSON 解析或错误重试逻辑进行改进。

---

## 7. 工具系统

每个工具都继承 `Tool`，通常包含：

```text
name
description
args_schema
run(arguments)
```

工具在 `mini_code_agent/cli.py` 中注册：

```python
registry.register(ReadFileTool(workspace))
registry.register(WriteFileTool(workspace))
registry.register(ListFilesTool(workspace))
registry.register(RunPythonTool(workspace))
registry.register(RunPytestTool(workspace))
registry.register(SearchTextTool(workspace))
```

新增工具后，也需要在 `build_registry()` 中注册。

所有涉及文件路径的工具都应遵守 `WorkspacePolicy`，只能访问 `--workspace` 指定目录下的文件。

---

## 8. 示例项目

示例项目位于 `examples/` 目录。

| 等级      | 项目                            | 说明               |
| ------- | ----------------------------- | ---------------- |
| Level 1 | `examples/buggy_project`      | 单文件计算器边界条件修复     |
| Level 2 | `examples/text_tools_project` | 文本处理函数修复         |
| Level 3 | `examples/todo_project`       | JSON Todo 存储逻辑修复 |
| Level 4 | `examples/grades_project`     | 跨文件成绩统计包修复       |

运行示例：

```bash
python -m mini_code_agent --workspace examples/buggy_project "修复 calculator.py 中的 bug，并运行 pytest"

python -m mini_code_agent --workspace examples/text_tools_project "根据测试修复 text_tools.py，并说明修改原因"

python -m mini_code_agent --workspace examples/todo_project "修复 todo_store.py 的任务存储逻辑，并运行 pytest"

python -m mini_code_agent --workspace examples/grades_project "修复成绩统计包，让所有测试通过，并输出修复摘要"
```

示例项目初始状态可能无法通过测试，这是正常情况。它们用于测试 Agent 是否能够根据失败信息定位并修复问题。

---

## 9. 作业任务

每组需要完成以下任务。

---

### 任务一：框架阅读与说明

补全或新建 `study_notes.md`，说明以下内容：

1. `Agent / LLM / Message / Tool / Registry / Policy / Logger` 的作用。
2. `ReActCodeAgent` 如何完成 `Thought -> Action -> Observation -> Final`。
3. `mock` 和 `real` 模式的区别。
4. `logs/*.json` 中关键字段的含义。
5. 当前框架中各个模块之间如何配合完成一次代码修复任务。

说明应结合具体代码文件、类名或运行轨迹，不要只复述 README。

---

### 任务二：接入真实 LLM

使用 `LLM_MODE=real` 完成至少一次真实模型运行。

要求：

1. 模型配置通过环境变量完成。
2. 不在代码中硬编码 API Key。
3. 至少完成 Level 1 示例任务。
4. 提交真实模型运行轨迹。
5. 在报告中说明真实模型运行时遇到的问题，例如 JSON 格式错误、工具调用失败、测试未通过等。

---

### 任务三：完成示例修复任务

每组必须完成以下三个项目：

```text
examples/text_tools_project
examples/todo_project
examples/grades_project
```

每个项目都需要体现完整流程：

```text
读取测试
运行 pytest
查看失败信息
读取源码
修改代码
再次运行 pytest
输出修复说明
```

提交内容中需要包含：

```text
Level 2 运行命令
Level 2 运行轨迹
Level 2 pytest 结果
Level 2 修复说明

Level 3 运行命令
Level 3 运行轨迹
Level 3 pytest 结果
Level 3 修复说明

Level 4 运行命令
Level 4 运行轨迹
Level 4 pytest 结果
Level 4 修复说明
```

如果最终没有完全通过测试，需要保留失败日志，并在报告中说明失败原因和后续改进方案。

---

### 任务四：新增至少两个工具

在 `mini_code_agent/tools/` 下新增至少两个工具，并在 `cli.py` 中注册。

其中：

1. 至少一个工具与代码修改安全有关。
2. 至少一个工具与测试诊断、上下文压缩或文件理解有关。

推荐方向：

```text
show_diff              展示修改前后的差异
apply_patch            使用 patch 修改文件
backup_file            修改前备份文件
restore_file           从备份恢复文件
safe_write_file        带安全检查的写文件工具
summarize_pytest       提取 pytest 失败摘要
read_many_files        一次读取多个文件
inspect_python_symbols 提取 Python 文件中的函数和类
find_related_files     根据关键词查找相关文件
summarize_file         对长文件进行摘要或截断
```

每个新增工具需要满足：

1. 有清晰的 `name / description / args_schema / run()`。
2. 有错误处理。
3. 遵守 workspace 路径限制。
4. 有测试或运行日志证明可用。

---

### 任务五：改进 Agent 执行流程

至少完成以下三项改进：

1. 改进 `SYSTEM_PROMPT`，提高 JSON 输出稳定性。
2. 增加 JSON 解析失败后的重试机制。
3. 增加 pytest 输出摘要，减少长日志对上下文的干扰。
4. 增加写文件前 diff、备份或确认机制。
5. 增加 Markdown 格式运行轨迹导出。
6. 记录任务状态，例如已读文件、已修改文件、失败测试列表。
7. 增加工具调用错误后的恢复策略，例如参数缺失时要求模型重新生成 action。

这些改进需要体现在代码中，并通过日志、测试或报告说明效果。

---

### 任务六：实现一个高阶 Agent

从以下两个方向中选择一个实现。

#### 方向 A：PlanAndSolveCodeAgent

将 `plan_agent.py` 扩展为能够调用工具的 Code Agent。

建议流程：

```text
Planner：生成修复计划
Executor：按计划调用工具
Verifier：运行 pytest 验证
Reporter：输出修复总结
```

要求：

1. 能生成明确计划。
2. 能按计划调用工具。
3. 能根据测试结果更新计划或给出下一步。
4. 至少在 Level 2 或 Level 3 上成功运行一次。
5. 提交对应运行轨迹。

#### 方向 B：ReflectionCodeAgent

将 `reflection_agent.py` 扩展为能够调用工具的 Code Agent。

建议流程：

```text
运行 pytest
  -> 读取失败信息
  -> 修改代码
  -> 再次运行 pytest
  -> 反思修改是否有效
  -> 必要时继续修订
```

要求：

1. 有明确的反思步骤。
2. 能判断测试是否通过。
3. 能指出上一次修改的问题或不足。
4. 至少在 Level 2 或 Level 3 上成功运行一次。
5. 提交对应运行轨迹。

---

## 10. 测试要求

运行框架测试：

```bash
python -m pytest tests
```

如果环境中没有 pytest，可以先运行：

```bash
python tests/smoke_test.py
```

运行示例项目测试：

```bash
python -m pytest examples/buggy_project
python -m pytest examples/text_tools_project
python -m pytest examples/todo_project
python -m pytest examples/grades_project
```

每组需要新增至少 10 个测试，建议覆盖：

1. 新增工具。
2. workspace 路径限制。
3. JSON 解析失败处理。
4. pytest 摘要工具。
5. 写文件前 diff、备份或确认机制。
6. PlanAndSolveCodeAgent 或 ReflectionCodeAgent。

---

## 11. 提交内容

最终提交建议包含：

```text
project/
  README.md
  DESIGN.md
  study_notes.md
  report.md
  requirements.txt
  mini_code_agent/
  examples/
    buggy_project/
    text_tools_project/
    todo_project/
    grades_project/
  tests/
  logs/
```

### `study_notes.md`

说明对框架的理解，包括核心模块、执行流程、工具系统和运行轨迹。

### `DESIGN.md`

说明系统设计，包括：

1. 整体架构。
2. Agent Loop。
3. 工具系统。
4. 新增工具。
5. 模型接入方式。
6. 路径安全机制。
7. Plan 或 Reflection 的实现方式。

### `report.md`

说明：

1. 小组分工。
2. 完成了哪些任务。
3. 哪些示例项目成功修复。
4. 哪些任务失败，原因是什么。
5. 模型在哪些地方表现不稳定。
6. 如何改进框架。
7. 对 Code Agent 原理的理解。

### `logs/`

至少包含：

```text
Level 1 真实模型运行轨迹
Level 2 运行轨迹
Level 3 运行轨迹
Level 4 运行轨迹
Plan 或 Reflection Agent 运行轨迹
```

不要提交：

```text
.env
API Key
__pycache__/
.pytest_cache/
无关大文件
```
