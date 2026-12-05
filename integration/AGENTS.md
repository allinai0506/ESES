# ESES 项目接入规范

本项目遵循 `.eses/` 中固定版本的企业工程规范。
1. 开始任务前读取 `.eses/CONSTITUTION.md` 与 `.eses/index.json`，先判定变更等级（L1/L2/L3），再按代码影响与触发条件加载适用 `standards/`、`profiles/` 及按需 `modules/`；`guides/` 仅供审计参考。
2. 无法读取规范文件须立即报告，不得假定加载成功；禁止借规范扩大任务范围或进行无关重构。
3. L2/L3 交付时须逐项记录适用规则 ID、状态（PASS/FAIL/N/A/UNVERIFIED）、可复现命令/退出码证据及剩余风险；出现 FAIL 或关键 UNVERIFIED 不得宣称验收通过。例外须负责人批准；共性经验仅提议更新中央规范，不直接修改 `.eses/`。
