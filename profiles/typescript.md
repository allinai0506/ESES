# TypeScript / JavaScript Profile

- **MUST：** TypeScript 边界输入运行时校验；新 TS 代码优先严格类型，禁止无理由 `any` 或断言绕过；JS 使用项目既有类型检查或契约校验。
- **MUST：** 明确异步取消、异常和超时；禁止浮动 Promise 和阻塞关键事件循环。
- **MUST：** 业务决策与 UI、网络及存储副作用分离；前端权威状态与乐观状态明确区分。
- **自动化门禁建议（项目按需接入 CI，不擅自替换现有工具链）：**
  - 编译与严格类型：`tsc --noEmit`（新项目默认 `strict: true`）。
  - 静态规则：ESLint 开启 `@typescript-eslint/no-floating-promises`、`no-explicit-any`（固化异步与类型约束）。
  - 边界与端到端：Zod/Valibot 运行时解析外部输入；关键交互用 Playwright 校验真实状态而非仅 HTTP 200（固化 `ESES-VER-001`、`ESES-UX-002`）。
- **验收：** 执行项目既有类型检查、lint、单元及适用 E2E 测试；不得擅自更换工具链。
