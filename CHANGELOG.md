# Changelog

## 1.3.1 — 2026-12-06
规范正文零改动，仅修复 CLI 与校验器的三项工具缺陷并补齐回归测试：
- **并发写保护（`eses.py`）**：`plan()` 通过 `ChangePlan` 携带单次读取的预变更快照，`apply()` 严格以该快照作为写入前校验基线，消除 `plan()` 与 `apply()` 之间覆盖外部并发修改的窗口；对写操作增加按项目隔离的非阻塞 `fcntl.flock` 进程锁。
- **失败回滚无残留（`eses.py`）**：将空 `.eses/` 目录清理移入 `apply()` 的 `finally` 块，安装或升级中途异常回滚后不再残留空目录阻塞重装。
- **校验器非空字段检查（`checks/validate.py`）**：剥离末尾非规则二级标题并校验每条规则的四个必填字段各恰好出现一次且包含非空有效内容；新增 `tests/test_validate.py` 与并发/回滚/四代历史升级（`v1.1 -> v1.2 -> v1.3.0 -> v1.3.1`）回归测试。

## 1.3.0 — 2026-12-05
- **CLI 与工程门禁修复**：修复 `eses.py` 变更托管块后导致旧项目无法 `update`/`check` 的死锁问题（引入 `block_sha256` 校验并兼容 v1.1/v1.2 历史安装）；以 `integration/AGENTS.md` 作为托管块唯一真相源；实现无尾换行指令文件的字节级可逆卸载（`added_newlines`）；移除文件数与规则数硬编码；`diff` 支持真实 unified diff。
- **校验与测试补强**：`checks/validate.py` 实现 `index.json` 与规范文档标题、`CONSTITUTION.md` 核心规则的双向严格一致性校验；`tests/test_cli.py` 新增真实 Git 历史链路测试（`v1.1.0 -> v1.2.0 -> 当前版本 -> check -> uninstall` 全量字节级比对）；提供 `checks/ci.workflow.yml`（Python 3.9/3.12 矩阵）。
- **规范架构收口与解耦**：`CONSTITUTION.md` 回归 18 条核心原则并引入 L1/L2/L3 变更分级；将通用 L3 独立验证与防作弊下沉至 `ESES-VER-003`，解除普通 L3 任务与 `ESES-OPT-005/006` 的耦合；将 `autonomous-optimization.md` 迁移至按需 `modules/`，新增 `modules/ai-engineering.md`。
- **可操作性升级**：重写全部 18 条核心规则为基于代码变更信号的明确触发条件（Trigger）；为 Java/Python/TypeScript Profile 补充自动化门禁建议；新增可直接复用的 `integration/pr-template.md`。

## 1.2.0（候选）
新增 6 条自主优化与可信验证规范，保留原 18 条规则；更新索引、任务路由、验收模板与审计指南，适配 CLI 文档数量及结构校验。真实项目试点待验证。

## 1.1.0
保持 18 条原则不变；将五份技能定义转为普通审计参考文档；增加 Python CLI、项目接入、任务路由参考及测试。无技能安装或运行服务。发布与真实 Agent 验证待完成。

## 1.0.0 — 2026-12-04
初版：18 条原则、6 类规范、3 个 Profile、5 个技能、接入与验收模板及结构校验。尚未在真实项目试点。
