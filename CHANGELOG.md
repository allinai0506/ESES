# Changelog

## 1.3.0 — 2026-12-05
- **CLI 与工程门禁修复**：修复 `eses.py` 变更托管块后导致旧项目无法 `update`/`check` 的死锁问题（引入 `block_sha256` 校验并兼容 v1.1/v1.2 历史安装）；以 `integration/AGENTS.md` 作为托管块唯一真相源；移除文件数与规则数硬编码；`diff` 支持真实 unified diff；自动兼容无尾换行的既有指令文件；补齐无 mock 真实 Git 端到端单测与 CI 模板（`checks/ci.workflow.yml`）。
- **规范架构收口与分级**：`CONSTITUTION.md` 回归 18 条核心原则并引入 L1/L2/L3 变更分级；将 `autonomous-optimization.md` 迁移至按需 `modules/` 目录，新增 `modules/ai-engineering.md`（确定性边界、结构化校验、HITL 与预算）。
- **可操作性升级**：重写全部 18 条核心规则为基于代码变更信号的明确触发条件（Trigger）；为 Java/Python/TypeScript Profile 补充自动化门禁建议；新增可直接复用的 `integration/pr-template.md`。

## 1.2.0（候选）
新增 6 条自主优化与可信验证规范，保留原 18 条规则；更新索引、任务路由、验收模板与审计指南，适配 CLI 文档数量及结构校验。真实项目试点待验证。

## 1.1.0
保持 18 条原则不变；将五份技能定义转为普通审计参考文档；增加 Python CLI、项目接入、任务路由参考及测试。无技能安装或运行服务。发布与真实 Agent 验证待完成。

## 1.0.0 — 2026-12-04
初版：18 条原则、6 类规范、3 个 Profile、5 个技能、接入与验收模板及结构校验。尚未在真实项目试点。
