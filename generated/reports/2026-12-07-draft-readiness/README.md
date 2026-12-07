# Draft 正式评审｜本地研发与集成证据

日期：2026-12-07，北京时间。对应计划：[DRAFT-READINESS-20261207](../../../docs/iterations/DRAFT-READINESS-20261207.md)。本文件记录推送前的实际本地验证；远端当前提交的 CI、浏览器 artifact 和最终 Ready 状态以集成 PR 的当前状态块为准。

## 基线与实际集成

- main 为 `78be107c2a6b271c48d37d7cb8a12c3655dc3f2b`，没有更改。
- 从 `aee34f9`（包含 #25–#28 和已有页面取证）建立本地 `integration/draft-ready-20261207`，依次合入 #20、#24、#22。原 12 个 PR 的 head 与 aee 均核实为本地集成候选祖先。
- 原分支和用户既有 worktree 保留；未 force push、未改变堆叠 base。
- INIT-S2 合并冲突同时保留 `INPUTS_INVALID` 与 existing-page 预检；host/Lead 两侧诊断、显式 registry/policy 和历史 LRN 均保留。`initdir.sh` 从合并后的源码重新生成。

本地 Git 推送因缺少写入凭据未成功，发布改用已连接的 GitHub Git Data API。远端集成提交保留 #28/#20/#24/#22 四个既有栈顶作为父提交；本地 aee 和后续整合提交作为来源保留。API 提交元数据不同，SHA 不同；发布时核对完整 tree 及所有文件哈希与最终本地候选一致。CI 只归属实际远端 SHA。

## 实际修复与 RED / GREEN

1. **预算检查过晚。** 128001-byte 源原来能通过 Pack 和 plan，到 packet 才拒绝。新增 7 项预算回归中原有 3 项 FAIL；修复后 PASS。规划与 packet 复用静态引用和同一预算读取逻辑，单文件 128000 bytes、总正文 500000 characters 的限制不变。普通 activation/start_plan 在输出 context 和 Journal 前拒绝，所有选中角色均检查；未来产物仍在执行／Review 时检查。
2. **成本口径不一致。** 原 Markdown 声称 Review 未聚合，而 JSON 已有已知小计。两个新增断言原 FAIL；统一 `execution_cost_coverage` 后通过。已知值、缺失分母、coverage 与端到端 unknown 均保留。
3. **跨栈测试冲突。** 原 INIT-S2 测试在依赖未完成时取 analysis 执行包，被 #26 的依赖门禁正确拒绝。现在先断言拒绝，再实际通过 FixtureAdapter 完成 architecture_pre、交接与独立 Review，最后取包；未降低引擎门槛。
4. **CI 负例证据收口。** 原 job 仅跑正常浏览器套件。增加 clip/mask 的普通点击失败观察、修正后的同命令通过、完整 13 项零跳过和各组两份可读 trace 校验。下载／启动失败、缺附件、错误失败位置、skip 或 trace 缺失均不能算预期负例。

INIT-S2 可能在完整任务包预算被拒绝前保留未使用的生成 brief/context；没有 Journal，也不启动 Agent。当前没有实现按需上下文检索，也未改变上下文失效算法。

## 本地验证结果

核心 Python 冻结提交：`111a5c609fd432c1713655b1728ddaa3ed957669`。后续仅增加 CI 证据检查与本报告；实际源哈希见 [reviewed-source-hashes.json](reviewed-source-hashes.json)。

| 命令 | 实际结果 | 证据 |
|---|---|---|
| `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s collaboration -p 'test_*.py' -v` | PASS，251/251，285.218 秒，无跳过 | [collaboration.log](collaboration.log) |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B scripts/check_bootstrap.py` | PASS，实际初始化、升级、定制保留及负例 | [bootstrap.log](bootstrap.log) |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s observability -p 'test_*.py' -v` | 55 PASS、4 个集成用例因开关未启用跳过；随后按下行单独完成 | [observability.log](observability.log) |
| `AI_NATIVE_REAL_BOOTSTRAP=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=observability python3 -B -m unittest test_target_integration -v` | PASS，4/4，19.488 秒；观测共 59 个不同用例已执行通过 | [observability-integration.log](observability-integration.log) |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s examples/report_subscription/tests -v` | PASS，7/7 | [scenarios.log](scenarios.log) |
| `PYTHONDONTWRITEBYTECODE=1 python3 -B scripts/check_ui_contracts.py` | PASS，生成入口、只读卡、过期/错误绑定拒绝与保留定制 | [ui-protocol.log](ui-protocol.log) |
| `python3 -B collaboration/embed.py`、`python3 -B observability/embed.py`、`bash -n initdir.sh`、`git diff --check` | PASS，嵌入无漂移 | 源码与本提交 |
| Playwright 历史报告解析、缺附件/错误视口/错误失败/跳过/损坏 trace 等拒绝 | PASS；是历史/合成报告解析，不是本轮浏览器执行 | [解析检查](local-browser-negative-checker-tests.json)、[CI 收口检查](local-browser-ci-closure-tests.json) |

原 12 个 PR 各自当前 head 的 48 项 CI 已核实成功，来源见 [source-pr-checks.json](source-pr-checks.json)。这些旧运行不作为新集成提交的 CI。

## 浏览器环境与真实验收边界

本地 Node 24.22.3、npm 11.19.1、Playwright 1.64.1；`npm ci` 和 13 项测试发现成功。系统 Chromium 是缺少实际二进制的包装脚本；正常 `npx playwright install chromium` 从官方 CDN 下载返回 HTTP 403。没有调整网络／安全策略，未把安装失败当作产品负例。

本地 clip、mask、fixed、13 项浏览器交互全部为 **NOT_RUN**。改由原 Framework CI 浏览器 job 真实执行；其 artifact 名为 `existing-page-browser-evidence-not-live-agents`，包含各组 JSON、日志与 traces。详情见 [本地浏览器状态](local-browser-summary.json)。

本轮没有用户真实登录 Codexhost 的项目访问。真实宿主原生 spawn_agent、真实业务 API、V15-AT-001、两个已安装真实项目及发布验收均 **NOT_RUN**；这不影响源码范围进入正式代码评审。没有提效或成本节约测量。

## 实际协作与 Review

主聊天实际调用 `collaboration.spawn_agent`／续接工具，回收了 `/root/draft_director` 的 B1→D1 场景、`/root/draft_product` 的产品范围与浏览器 QA、`/root/draft_architect` 的架构和独立源码 Review、`/root/draft_budget_fix` 的实现与 RED/GREEN。输入采用同一 B1/D1，问题回原任务修正。

独立 Review 确认预算与费用核心代码未放宽权限或运行门槛，并指出完整浏览器套件需要零 skip 与 trace 完整性校验，已纳入 CI 增量。这些是本聊天实际研发协作；不构成另一个用户宿主的原生委派验收，也不是 GitHub 人工 APPROVED review。

## 后续操作边界

按依赖更新原 PR 说明并转 Ready，保留旧实施/失败记录；最后从 GitHub 再查实际 `draft=false`。main 合并和发布分别等待授权及真实验收，不由状态转换自动执行。
