# TypeScript / JavaScript Profile
- MUST：TypeScript 边界输入运行时校验；新 TS 代码优先严格类型，禁止无理由 any 或断言绕过；JS 使用项目既有类型检查或契约校验。
- MUST：明确异步取消、异常和超时；禁止浮动 Promise 和阻塞关键事件循环。
- MUST：业务决策与 UI、网络及存储副作用分离；前端权威状态与乐观状态明确区分。
- 验收：执行项目既有类型检查、lint、单元及适用 E2E 测试；不得擅自更换工具链。
