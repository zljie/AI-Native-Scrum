# Draft 正式评审推进｜2026-12-07

## Sprint Goal 与边界

将 #17–#28 共 12 个 Draft PR 的既有研发范围推进到 Ready for review，提供可访问、可重复验证的集成候选。用户已授权制定计划并执行；本轮不推送或合并 main、不发布、不改生产数据库、部署、权限或安全设置。

正式评审、评审批准、main 合并、真实宿主验收和发布分别记录。Ready 不替代真实验收；runtime_session、原生 spawn_agent 和 fixture 仍分别报告。FRAMEWORK_VERSION 保持 1.3。

## 本轮输入基线

- main：`78be107c2a6b271c48d37d7cb8a12c3655dc3f2b`。
- Lead / 专业方法栈：#25 → #26 → #27 → #28，顶端 `ceee9b889a78554b5c1cad51af03be4681013b66`。
- 前端取证：本地归档提交 `aee34f9a604e829f7d91fc62311acad32bcf7acf`。恢复后工作区干净；本轮将它纳入可访问的开发分支，不复做已完成实现。
- 宿主证据栈：#17 → #18 → #19 → #20，顶端 `4492ffa3b96e5b75a9d58a6db596b1430837fc2c`。
- 类型加固和初始化：#21 → #23 → #24，顶端 `c1699fc2753c6d43eba5d27631b928971276562c`。
- Sprint RFC：#22，`7522a637b8bece5cf61c91a78e0917b325d9d034`。
- 集成分支：`integration/draft-ready-20261207`。本地合并保留原提交祖先；原 PR 堆叠关系不变，不改写源分支历史。

本地 Git 缺少 GitHub 写入凭据，本轮通过已连接的 GitHub Git Data API 发布同一文件树，保留 #28/#20/#24/#22 四个远端栈顶作为父提交。API 新提交的身份和时间元数据会产生不同 SHA；`aee34f9` 及本轮本地合并提交继续作为本地来源记录。以完整 Git tree 与逐文件哈希一致证明发布内容，不把本地 SHA 冒充远端提交。

已有但未在上述 PR 中的 `a03cf2a` Journal-host binding 与 `c4f3b9c` named-permissions diagnostics 分支不纳入本轮：前者增加可选运行绑定，后者增加受限读取诊断；原 #20 的离线声明预检仍在缺少必要字段时拒绝。它们不是这 12 项既有研发范围的完成证明，后续应独立评审。

## 实施计划与出口

| 工作包 | 实施与责任 | 验收出口 |
|---|---|---|
| READY-01 | Lead 固定 head/base、当前 CI 和 Review；导演定义主路径，产品/架构独立审查 | 12 项范围、依赖和真实门槛清楚，旧 CI 不借给新 SHA |
| READY-02 | Lead 在独立 worktree 整合四组候选和前端取证，保留输入类型检查与页面绑定 | 所有源 head 均为候选祖先；合并冲突不丢既有能力；生成器一致 |
| READY-03 | 研发修复上下文预算检查过晚、Markdown 成本口径不一致 | 先复现，再用同一限制提前拒绝；无 Journal/运行实例；费用未知继续 unknown |
| READY-04 | 独立 QA / Review，执行当前组合的框架、协作、观测、场景与浏览器检查 | 固定源码的实际结果；负例确实拒绝，定制升级保留，真实宿主未运行仍 NOT_RUN |
| READY-05 | Lead 更新 Quickstart 与各 PR 当前状态块；按依赖转 Ready 并重查 | GitHub `draft=false`，候选 PR/证据可访问；main 未变化 |

## 原有 PR 的当前提交 CI

本表是源 PR 的现有 CI 核查，不是集成分支的 CI。检查时各 PR 无 review submissions 或 inline review threads；不将没有 Review 记作批准。

| PR | head | base | 当前 head CI |
|---|---|---|---|
| [#17](https://github.com/zljie/AI-Native-Scrum/pull/17) | `2c630e1` | `main` | 4 / 4 PASS |
| [#18](https://github.com/zljie/AI-Native-Scrum/pull/18) | `9f07c76` | `fix/v15-host-contract-v20-roadmap-20261112` | 4 / 4 PASS |
| [#19](https://github.com/zljie/AI-Native-Scrum/pull/19) | `36d6743` | `fix/v20-host-contract-review-20261112` | 4 / 4 PASS |
| [#20](https://github.com/zljie/AI-Native-Scrum/pull/20) | `4492ffa` | `test/v20-native-evidence-boundaries-20261112` | 4 / 4 PASS |
| [#21](https://github.com/zljie/AI-Native-Scrum/pull/21) | `011cb82` | `main` | 4 / 4 PASS |
| [#22](https://github.com/zljie/AI-Native-Scrum/pull/22) | `7522a63` | `main` | 4 / 4 PASS |
| [#23](https://github.com/zljie/AI-Native-Scrum/pull/23) | `cb6a110` | `fix/v1.5-evidence-type-hardening-20261112` | 4 / 4 PASS |
| [#24](https://github.com/zljie/AI-Native-Scrum/pull/24) | `c1699fc` | `feat/project-agent-initialization-s1` | 4 / 4 PASS |
| [#25](https://github.com/zljie/AI-Native-Scrum/pull/25) | `51681fe` | `main` | 4 / 4 PASS |
| [#26](https://github.com/zljie/AI-Native-Scrum/pull/26) | `ee58891` | `feat/ans-lead-codexhost-quickstart-20261124` | 4 / 4 PASS |
| [#27](https://github.com/zljie/AI-Native-Scrum/pull/27) | `68c408e` | `feat/ans-closed-loop-sprint-20261124` | 4 / 4 PASS |
| [#28](https://github.com/zljie/AI-Native-Scrum/pull/28) | `ceee9b8` | `feat/ans-engineering-practices-20261124` | 4 / 4 PASS |

逐工作流 run ID、URL 和核查时的原 Draft 状态见 [source-pr-checks.json](../../generated/reports/2026-12-07-draft-readiness/source-pr-checks.json)。后续 Ready 状态以 GitHub 实际回查为准。

## 集成与文档边界

- 生成器资产以源 Python 文件为正本重新嵌入；保留 #21 的输入类型拒绝和 aee 的 existing-page 绑定，不以选择整边版本消除冲突。
- INIT-S2 和 Sprint 源码已在同一候选中，但仍是显式选用入口；默认 Bootstrap 不自动变为八角色 Sprint，也不代表专业角色已初始化。
- 全局 Lead 安装、项目专业 Skill 升级、运行时加载、真实角色执行是不同步骤。
- Quickstart 指向本次候选分支，使用者必须记录实际 SHA 并检查该提交的评审和 CI。

## 真实宿主与发布待办

| 验收 | 状态与继续条件 |
|---|---|
| 真实登录 Codexhost 与有效权限 | NOT_RUN；需在获准真实开发宿主核对实际版本与接口 |
| 原生 spawn_agent 生命周期 | NOT_RUN；必须取得真实父子实例、启动和完成证据 |
| V15-AT-001 / 真实项目业务接受 | NOT_RUN；按现有真实宿主验收计划执行，fixture 不代替 |
| 已安装真实项目升级与回退 | NOT_RUN；隔离 Bootstrap 结果不外推用户项目 |
| 完整端到端 Token 与收益 | unknown / unmeasured；保留用量覆盖缺口 |
| main 合并、生产、部署和发布 | 本轮未授权执行 |

执行入口和所需证据继续复用 [V1.5 宿主验收计划](V1.5-HOST-ACCEPTANCE-PLAN.md)、[发布门槛](V1.5-RELEASE-GATES.md) 和 [Lead Quickstart](../lead-quickstart.md)，不建立新的权威状态系统。

## 本轮执行证据

实际研发修复、独立 Review、本地 251 项协作回归、59 项观测检查、Bootstrap 和浏览器环境阻塞见 [本轮证据报告](../../generated/reports/2026-12-07-draft-readiness/README.md)。远端当前提交 CI 与最终 Ready 回查在集成 PR 的当前状态块记录；旧 head 的绿色结果不外推，未实际执行的检查不填为 PASS。
