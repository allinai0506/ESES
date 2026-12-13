# ESES V1.3.2 · 共事智能企业管理软件工程规范

ESES 是面向人类与 Coding Agent 的跨项目工程文档规范库（非 Skills 插件或运行服务）：
- **核心宪法（18 条）**：位于 `CONSTITUTION.md` 与 `standards/`，作为日常业务开发的常驻基线，并配合 **L1/L2/L3 变更分级**控制合规成本。
- **专项扩展模块（按需加载）**：位于 `modules/`，包含 AI-Native 企业软件边界（`ai-engineering.md`）与自主工程优化验证（`autonomous-optimization.md`）。
- **语言 Profile 与审计参考**：位于 `profiles/` 与 `guides/`，提供自动化门禁建议与审计清单。

## 安装与升级

要求 Python 3.9+、Git；零第三方依赖。使用已授权的 Git 凭证获取仓库。

```bash
git clone https://github.com/allinai0506/ESES.git
cd ESES
git checkout <审核通过的完整 commit SHA>
python3 eses.py init --project /path/to/project --dry-run
python3 eses.py init --project /path/to/project
```

- CLI 从干净 Git checkout 读取文档，记录完整 commit SHA、文件哈希与托管指令块哈希（`block_sha256`），不联网、不自动升级。
- 注入项目指令文件的托管块以 `integration/AGENTS.md` 为唯一真相源；支持从 v1.1/v1.2 平滑升级并自动同步更新托管块。
- 默认接入 `AGENTS.md`、`CLAUDE.md`、`GEMINI.md`。**若项目中的 Claude/Gemini 已配置原生读取或引用 `AGENTS.md`，建议使用 `--agents codex` 避免重复加载上下文**；升级保持首次选择。
- 写操作在 POSIX 平台（macOS/Linux）使用 `fcntl.flock` 防止并发冲突；**非 POSIX 平台（如 Windows）无跨进程文件锁保护**，执行时会向 `stderr` 输出明确告警，请勿并发执行写操作（仍保留写前与回滚前快照比对以防静默覆盖）。
- 建议将 `integration/pr-template.md` 合并到业务项目的 `.github/pull_request_template.md`。

```bash
python3 eses.py status --project /path/to/project
python3 eses.py check --project /path/to/project
python3 eses.py diff --project /path/to/project
# 先在 ESES checkout 切换至审核通过的目标 commit
python3 eses.py update --project /path/to/project --dry-run
python3 eses.py update --project /path/to/project
python3 eses.py uninstall --project /path/to/project --dry-run
python3 eses.py uninstall --project /path/to/project
```

建议将业务项目的 `.eses/` 与指令文件提交至 Git 以保证团队版本一致；CLI 自身不执行 Git 提交。已有手工 `.eses/` 目录需先人工迁移，修改过的托管文件须先解决冲突，不强制覆盖。

## Agent 使用

1. 读取 `.eses/CONSTITUTION.md` 与 `.eses/index.json`，先判定变更等级（L1/L2/L3）。
2. 按实际代码影响和规则触发条件加载命中的 `standards/`、`profiles/` 与按需 `modules/`（`routing` 仅作参考，不得仅凭关键词决定）。
3. L2/L3 交付记录适用规则 ID、状态（`PASS/FAIL/N/A/UNVERIFIED`）、原始命令/退出码证据及风险；存在 `FAIL` 或关键 `UNVERIFIED` 不得宣称通过。
4. CLI 仅校验规范文档与托管块完整性，不证明业务代码合规。

## 验证与 CI

本地验证命令：

```bash
python3 checks/validate.py
python3 -m unittest discover -s tests -v
```

仓库提供 GitHub Actions 模板 `checks/ci.workflow.yml`，复制至 `.github/workflows/ci.yml` 即可在每次 Push/PR 自动运行结构校验、无 mock 端到端单测与实仓 CLI 冒烟测试。

## 版本

- V1.0 基线：`0ddb26b84ffb95f4dd58a0e50c4b97e12fd5e9d9`
- V1.1：`ce8473f267afad75e25745a5cea76f9206b9e600`
- V1.2：`c1aa776122bf3bd6ffab3923e7033aa67e5c3b35`
- V1.3：修复 CLI 托管块升级死锁与硬编码校验，新增 CI 模板、L1-L3 分级、明确触发条件及 `modules/` 扩展体系。
- V1.3.2：完善共享代码变更的依赖影响分析，并明确项目知识复用与经验证经验的沉淀要求；不改变 CLI、默认 Agent 安装行为及 18 条核心规则。
