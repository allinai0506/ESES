# ESES V1.0 · 共事智能企业管理软件工程规范
面向人类与 Coding Agent 的跨项目工程知识资产。中央仓库建议私有，版本固定为 1.0.0。

## 使用
1. 阅读 CONSTITUTION.md；按 index.json 选择当前任务适用规范。
2. 选择 profiles 中对应技术栈；项目业务约束及性能预算由项目负责人确定，不得降低强制安全/正确性要求。
3. 按需要执行 skills 中的检查流程；输出证据而非口头保证。
4. 使用 `python3 checks/validate.py` 校验规范包结构；它不验证业务系统。
5. 将整个规范包固定版本复制至项目 `.eses/`（不含 Git 元数据）；把 integration/AGENTS.md 的内容合并到原有 Agent 指令，不覆盖已有文件。Claude Code/AGY 等在各自实际支持的项目入口引用同一规范；须实测加载，不假定自动读取。

## 边界
不绑定厂商或框架；事件溯源、本地优先、混沌工程、控制/数据平面分离、持久化对象、国际化复数形式、线性一致性和 TLA+ 均按需求选择。游戏概念不纳入。规则冲突先报告，未经批准不降级或扩大任务。禁止将项目敏感数据写回中央仓库。

## 目录
CONSTITUTION.md / standards / profiles / skills / checks / integration / cases / CHANGELOG.md。
首个试点建议 HAFlow，仅用于下一次真实变更；不进行全量整改。
