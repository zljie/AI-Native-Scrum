# Codex 列表页规范：第一条可验证闭环

本轮聚焦 Codex，不扩展其他宿主。既有多平台文件保持兼容，不删除、不声称已统一强制执行。

## 已确认规范

搜索区在表格上方；分页区在表格下方；末三列严格为 **创建人 → 最后更新时间 → 操作**。
`createdBy`、`updatedAt`、`actions` 是语义槽名，不是强制 API 字段名。具体字段由项目映射；缺失数据需解决真实数据契约，不能编造。

初始化生成：
- `schema/ui/list-page.json`：版本化规范正本。
- `.agents/skills/frontend-list-contract/SKILL.md`：Codex 原生发现入口，不依赖临时聊天记忆。
- 根 `AGENTS.md`：列表页任务路由与执行边界。
- `schema/ui/pages.json`：项目自有页面登记，初始为空，空登记不能获得验收通过。
- `.ai/tools/check_ui_contracts.py`：验证登记与证据新鲜度，不假装执行浏览器测试。

已有项目使用现有 `--upgrade` 比较/批准流程，不能直接覆盖已修改的规则或 AGENTS.md。规则变更需用户授权；不得为通过验收删除登记、删除测试或放宽列序。

## 在真实项目接入

1. 登记适用路由、源文件、测试文件和真实字段映射。登记应在 review 中与路由清单比较，工具不能发现刻意遗漏的页面。
2. 使用现有组件库封装合规布局；参考 `examples/codex-list-contract` 的真实页面与浏览器测试，不把示例当成业务验收。
3. CI 先运行浏览器测试。报告 `pageIds` 必须覆盖全部登记页面。报告格式包含 `exitCode`、`testsPassed`、`testsSkipped`、`browser`、`viewport`、`command`、`checks`；checks 必含 layout、tail-columns、search-behavior、pagination-behavior。报告必须由测试运行器生成。
4. 测试成功后运行 `python3 .ai/tools/check_ui_contracts.py snapshot --report generated/ui-report.json --evidence generated/ui-evidence.json`。
5. 交付前用同样参数执行 `verify`。代码、测试、规则或报告变化使旧证据失效。

## 保障与边界

AGENTS.md/Skills 提供模型上下文，不等于保证模型永不违约。证据哈希只防过期误用，不防故意伪造测试报告；CI 必须实际运行测试，并通过审查确保页面登记完整。源文件登记还应包含影响布局的组件、样式和依赖锁。

本仓库 CI 验证框架生成行为及独立浏览器示例。目标业务项目必须接入自己的测试；只有维护者启用 required checks/分支保护后才有合并阻断效果。本轮不修改仓库权限和分支保护，不声称已部署业务页面。加载、空数据、错误恢复和窄屏需要项目特定验收，不能被四个结构反例替代。

## 已有页面改造前取证

在项目已有页面加表单时，Lead 在现有 Task 的 frontmatter 写入 `existing_page_id: demo-list`（替换为项目登记 ID）。新增页面、未标记的旧任务沿用原流程。Lead 和接收审查人负责根据实际改动决定是否标记。一个工作单绑定一个目标页面；多页面改造可拆分工作单。

### 取得改前证据

1. 在业务代码修改前，用项目自己的真实浏览器测试分别打开目标和已验收的同布局参考。在 `schema/ui/pages.json` 为两个不同路由登记 ID、`sources`、`tests`，将 `layout` 指向二者实际共享的布局源文件。列表沿用原有四项契约与字段映射，可用 acceptanceChecks 追加本次交互的验收项。其他页面可显式使用 `contract: "page"` 和本项目的 `acceptanceChecks`。页面类型及验收项变化需与登记的路由一起审查。
2. 扩展项目已有报告生成器。浏览器观察成功后输出 `phase: "before-change"` 和 `pageBindings[id] = {route, files, checks}`。files 为本次运行登记源及测试的路径到 SHA256 映射。按各路由实际执行的检查填写 checks。报告须覆盖现有登记页面，保留原列表报告的其余字段。失败、跳过、旧哈希及错配路径均应重测。保留单独的改后报告。
3. 在现有项目事实清单中登记 `pageId`、`route`、`referencePageId`、`referenceAcceptance: {path, quote}`，引录前述参考路由的有效接受记录及适用范围。按 `theme / components / formContainer / portal / themeInheritance / scrollClip / stacking` 写下来源可定位的观察。每项为 `{value, refs: [{path, quote}]}`，components 列表中的每个组件分别注明来源。项目若采用内联容器且没有独立 Portal，应记录实际挂载方式和支持该判断的来源。观察由前端人员或 Agent 追踪实际 DOM、样式与组件后填写；工具复核引文、范围和版本。事实模板见完整框架源码的 `examples/codex-list-contract/page-facts.json`。
4. 用本任务原有 Project Context Pack 请求覆盖页面登记、事实清单、目标及参考的源和测试，参考选择记录放入 requirements。锁定工作树内容 SHA256。若使用 Git，可在工作单补充 checkout SHA 和未提交差异。改前卡是派生结果，应保存在 pack 之外，避免循环引用。

从目标项目根目录运行。下面变量替换为本次任务的真实项目相对路径，`PAGE_ID` 为已登记 ID。已有新鲜的 snapshot 可直接 verify。为新 attempt 选择未使用的取证目录：

```bash
python3 -B .ai/tools/check_ui_contracts.py snapshot --report "$BEFORE_REPORT" --evidence "$SNAPSHOT" &&
python3 -B .ai/tools/check_ui_contracts.py verify --report "$BEFORE_REPORT" --evidence "$SNAPSHOT" &&
python3 -B .ai/tools/check_ui_contracts.py preflight --page "$PAGE_ID" --task "$TASK" \
  --pack "$CONTEXT_PACK" --facts "$PAGE_FACTS" --report "$BEFORE_REPORT" --evidence "$SNAPSHOT" > "$NEW_CARD"
```

`preflight` 本身只读，以 JSON 输出卡，`0` 表示取证条件满足，`1` 表示阻塞。查看 `missing[].field/reason` 补齐对应事实。保留原运行报告、快照和失败记录。输入能核对到项目文件及证据，但引文与结论的语义、参考页的实际批准属于项目审查。

### 将卡交给现有前端工作单

在原 `activation-request/v1` 中增加下列字段，继续原来的 `context_pack_ref`、作用域、影响复核及授权：

```json
{
  "existing_page": {
    "page_id": "demo-list",
    "facts_ref": "intake/page-facts.json",
    "report_ref": "generated/ui/run-01/before.json",
    "evidence_ref": "generated/ui/run-01/snapshot.json",
    "card_ref": "generated/ui/run-01/card.json"
  }
}
```

使用原 `v15_controller.py plan`。被标记的 Task 缺少绑定、绑错页面、卡过期或有关键缺项时会阻止规划。直接构造 `task-context/v1` 的调用方在同一对象内另外填写 `pack_ref`。卡进入已有任务包，报告与快照留作 freshness 核对。设计或实施通过 Engine 改变页面后，用新版本的交互测试做后验收。意外漂移沿用原 Journal 的恢复与重新规划；前后报告分别保存。

### 在隔离样板复现

在完整 ANS 源码下进入 `examples/codex-list-contract/`，按该示例 README 准备 Node、Playwright 和 Chromium。两条故障命令的预期结果都是两个视口的选项点击断言失败，退出 1。随后固定挂载点的运行预期通过：

```bash
ANS_FORM_FAULT=clip npm test -- tests/retrofit.spec.cjs
ANS_FORM_FAULT=mask npm test -- tests/retrofit.spec.cjs
npm test -- tests/retrofit.spec.cjs
npm test
```

回到 ANS 源码根目录，运行 `python3 scripts/check_ui_example_evidence.py --evidence-dir /tmp/ans-page-evidence`。这会在临时生成的独立项目上绑定两份实际浏览器报告、产生页面卡并创建 fixture 计划，验证漏挂、错卡和过期报告。新增表单的失败场景为样板内的重复名称校验，成功场景刷新内存列表；目标项目须使用自身的 API、主题和验收环境。

已安装 ANS 的业务项目从含本能力的固定源码运行 `initdir.sh --upgrade` 预览，再按原流程应用。保留自定义 Skill、页面登记及工作单，人工合并被标为 MERGE 的项。可用 `python3 -B .ai/tools/check_ui_contracts.py preflight --help`、本项目的登记和真实浏览器报告确认安装与接入程度。
