# ESES V1.2 · 共事智能企业管理软件工程规范

ESES 是跨项目的工程文档规范库，不是 Agent Skills、插件或服务。保留原 18 条核心原则，新增 6 条自主优化与可信验证规范（共 24 条）。guides 为普通参考文档，不自动注册任何技能。

## 安装

Python 3.9+、Git；无需第三方 Python 包。使用已授权的 Git 凭证获取私有仓库。

```bash
git clone https://github.com/allinai0506/ESES.git
cd ESES
git checkout <审核通过的完整 commit SHA>
python3 eses.py init --project /path/to/project --dry-run
python3 eses.py init --project /path/to/project
```

CLI 从自身所在的干净 Git checkout 读取已提交的文档，记录完整 commit SHA 和内容哈希，不联网，不自动升级。
默认接入 AGENTS.md（Codex）、CLAUDE.md（Claude Code）、GEMINI.md（Gemini/AGY 兼容入口；具体版本须实测）。不创建技能目录，不覆盖既有内容。
可用 --agents codex,claude,gemini 选择接入对象；升级保持首次选择。
已有 AGENTS.md 原生兼容或引用配置由项目负责人检查，避免重复加载。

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

建议提交项目 .eses/ 和指令文件，保证团队版本一致；CLI 不提交 Git。已有手工 .eses/ 安装需先人工迁移，不自动接管。修改过的托管文件须先解决冲突，不强制覆盖。仅在项目根目录执行，运行期间不要并行编辑或运行其他安装器。异常中断后检查 Git diff 和 status，禁止盲目重试。

## Agent 使用

项目入口指向 .eses/CONSTITUTION.md、index.json 和相关 standards、profiles。routing 只是参考，Agent 按实际代码影响选择规范，不能仅依赖关键词。guides 可按需阅读。
交付记录适用规则及证据，未验证不得宣称通过。CLI 仅检查文档接入和完整性，不证明业务合规。
不扩大任务，不强制重构，不绑定技术选型。中央规范变更须评审。

## 验证

python3 checks/validate.py
python3 -m unittest discover -s tests -v

## 版本

V1.0 基线：0ddb26b84ffb95f4dd58a0e50c4b97e12fd5e9d9。
V1.2 发布前须完成结构校验、CLI 测试、V1.1 升级验证及真实项目试点；未完成项须明确记录。
