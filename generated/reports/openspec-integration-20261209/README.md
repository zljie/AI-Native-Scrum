# OpenSpec 接入验收记录 — 2026-12-09

## 结论与来源

本轮完成可选 OpenSpec 规格接入及现有 ANS 需求、Context Pack、证据和验收链路的
融合。固定版本真实 CLI 的隔离闭环通过；真实登录宿主、原生子 Agent 生命周期与
业务项目验收为 **NOT_RUN**。本记录不提升框架发布版本，不代表合并或发布批准。

- 基础 main：`f79a5a5889edf59586cd867c59f238c2e16ad960`，开始及提交前均从 GitHub 核对。
- 开发分支：`feat/openspec-integration-20261209`。
- 本地被测实现提交：`61ee06a306b541db84a761b956016dad17bd0ab6`。
- 远端内容相同的实现提交：`f40b84681d4d6283a479eb3758ed9e4fafd1fb96`。
  二者 Git tree 均为 `140a36e6f5a05e70ee438334f3e42d0495e3cd51`；经已连接的
  GitHub 接口提交，提交元数据不同，代码、模板、锁文件和测试内容相同。
  详见 [source-publication.json](source-publication.json)。
- 本地环境：Python 3.12.16、Node v24.22.3；上游 `@fission-ai/openspec@2.3.0`。
- 完整本地回归在实现冻结、提交前执行；随后在字节未变的上述提交上执行真实 CLI
  复验。CLI 起止 HEAD 相同、工作树 clean，23 个被测来源文件运行中无变化。
- 后续报告提交只增加证据和更新迭代状态。完整来源哈希位于
  [cli-summary.json](cli-summary.json) 的 `ans_source.sha256`。
- 未合并 PR #29 的整套候选功能未作为前提导入；既有工作区保持保留。

## 实际改动

1. `openspec_binding.py` 解析现有 `requirement-contract/v1` 的可选 `openspec`
   字段。保留 AC → TC → Goal 关系，正文由显式 Requirement、Scenario 或设计标题
   提供。检查歧义、缺失、重复、路径、编码和文件大小，禁止自动搜索归档续接。
2. `openspec_bridge.py inspect` 只读调用已安装的固定版本 CLI，读取 status、apply
   instructions 和 strict validation；blocked、all_done、规划产物存在与工程验收
   分开表达。该工具不安装 CLI，不执行 apply/archive，不授权分派。
3. `context` 生成原格式的 `project-context-request/v1`，只补充所选来源；实际快照
   与执行仍复用现有工具。新增 config/变更 metadata、规格漂移及绑定变动会使旧
   Context Pack 或证据失效。Engine 规划与 freshness 使用相同来源解析。
4. 现有 `check_requirements.py`、`evidence.py`、`check_acceptance.py` 接入解析。
   证据自动绑定 Story、规格、设计和有效配置；验收复用原需求契约校验，避免缺失
   映射在实际测试命令成功后被误报为 COVERED。
5. 归档必须显式修改 `change_ref` 和文件引用，沿用既有变更规则重新建上下文并
   执行验证。旧记录保持不变，不能借归档自动获得 CURRENT。
6. 通过原 embed/Bootstrap/升级所有权机制增加工具、短 `ans-openspec` Skill 和
   [Quickstart](../../../docs/openspec-integration.md)。默认不安装上游 CLI、不创建
   OpenSpec 项目配置、不改项目模型、权限、业务规则或全局 Skill。
7. 在原 Collaboration Quality 工作流增加 Node 22/24 固定依赖兼容任务；未改变
   工作流权限。没有新增运行状态库、调度器或独立 Agent 执行系统。

## 本地命令与结果

以下命令在仓库根目录执行；日志及 SHA-256 索引见
[verification.json](verification.json)。44 项 OpenSpec 定向测试包含在 159 项
collaboration 测试中，不重复累计。

| 命令 | 退出码 / 结果 | 证据 |
|---|---|---|
| `python3 scripts/check_bootstrap.py` | 0 / PASS | [bootstrap.log](bootstrap.log) |
| `python3 scripts/check_ui_contracts.py` | 0 / PASS | [ui-contracts.log](ui-contracts.log) |
| `python3 -m unittest discover -s collaboration -p 'test_*.py' -v` | 0 / 159 PASS | [collaboration.log](collaboration.log) |
| `AI_NATIVE_REAL_BOOTSTRAP=1 python3 -m unittest discover -s observability -p 'test_*.py' -v` | 0 / 59 PASS | [observability.log](observability.log) |
| `python3 -m unittest discover -s examples/report_subscription/tests -v` | 0 / 7 PASS | [examples.log](examples.log) |
| `python3 -m unittest discover -s collaboration -p 'test_openspec*.py' -v` | 0 / 44 PASS | [openspec-focused.log](openspec-focused.log) |
| `python3 collaboration/embed.py` | 0 / no drift | [verification.json](verification.json) |
| `python3 observability/embed.py` | 0 / no drift | [observability-embed.log](observability-embed.log) |
| `bash -n initdir.sh` | 0 / PASS | [verification.json](verification.json) |
| `git diff --check` | 0 / PASS | [verification.json](verification.json) |

可重跑真实 CLI 检查：

```bash
npm ci --prefix examples/openspec-integration/toolchain --ignore-scripts --no-audit --no-fund
python3 scripts/check_openspec_cli.py --output /tmp/ans-openspec-new-evidence
```

输出目录必须尚不存在。CLI 检查器不自行安装软件，不修改全局工具配置。
本轮最终执行使用同一检查器，输出到
`/workspace/scratch/c3807fc3e011/openspec-cli-qa/final-61ee06a`，退出码 **0**；
**43 条真实命令符合预期退出结果，23 项行为检查 PASS**。

上游 CLI 及 ANS 生成工具在临时项目实际执行；既有 report_subscription 的 7 项
业务样例测试运行两轮（active change、归档显式重绑定后），产生两份真实 VERIFY。
原始逐命令记录汇集为 [cli-commands.jsonl](cli-commands.jsonl)，每行保留 argv、
cwd、真实退出码、预期退出码、stdout、stderr 与时长。非零的预期负例不是跳过。
原证据保存在 [cli-ans-evidence](cli-ans-evidence/)，上下文保存为
[context-pack.json](context-pack.json) 和
[archived-context-pack.json](archived-context-pack.json)。临时项目已按测试流程
清理；记录中的原路径用于追溯，同一命令可生成新的独立结果。

## 独立审查与实际修复

本轮通过当前聊天环境实际调用了独立协作 Agent：架构/解析、真实 CLI QA、文档
与使用验收。Root 读取、检查并整合了结果。这不等于在用户 Codexhost 中证明了
ANS 的原生子 Agent 委派。

| 问题 | 修复前实际观察 | 修复与复测 |
|---|---|---|
| P1：不完整 AC/TC 映射仍被验收为覆盖 | 缺 TC、缺 AC、AC 声明不符时，需求检查失败，但样例测试成功后 acceptance 仍显示 COVERED/READY_FOR_REVIEW | 复用原需求结构和引用检查；定向 RED 见 [acceptance-mapping-red.json](acceptance-mapping-red.json)，同命令修复后通过。独立审查复测本地重复 TC、未声明 AC、AC 缺 links：acceptance 全部退出 1 并为 GAPS；合法本地/外部混用退出 0 |
| P1：后来新增配置未使旧 Pack 失效 | 原无 config 的项目建 Pack 后新增 `openspec/config.yaml`，旧 Pack 仍 current | 动态重算必要来源；独立同命令复测 current=false，changed_refs 包含 config；新增 `.openspec.yaml` 也拒绝旧 Pack |
| P2：无关文档影响旧任务 | 没有绑定的旧 Task 因无关超大、非 UTF-8 或 symlink Markdown 触发来源错误 | 先有界读取 frontmatter 定位，命中后严格读取；27 项解析专测通过，文档 QA 以同一 2,000,001-byte 反例复测前后均返回空额外输入集合 |

初始外部正文支持也先取得行为失败，再修复通过，见
[initial-implementation-red.log](initial-implementation-red.log)。这些 RED 文件
保留修复前真实失败，不代表最终提交仍存在失败。最终 44 项定向和全部回归通过。
架构与文档独立审查范围内无剩余已复现的代码阻塞。

## CI 与验收边界

基础 main 的全部四个最新工作流均通过：

- [P0 Example Scenarios](https://github.com/zljie/AI-Native-Scrum/actions/runs/48209303259)
- [Observability Quality](https://github.com/zljie/AI-Native-Scrum/actions/runs/48209303260)
- [Framework Quality](https://github.com/zljie/AI-Native-Scrum/actions/runs/48209303302)
- [Collaboration Quality](https://github.com/zljie/AI-Native-Scrum/actions/runs/48209303369)

上述结果只对应基础提交。提交后的 PR 描述记录最终 head 的工作流链接与结果；
任何新的 head 都应重新检查，不以本地记录或旧 main 的绿灯替代。

| 范围 | 状态 |
|---|---|
| 固定 OpenSpec CLI 与 ANS 生成工具的隔离闭环 | PASS |
| 框架、上下文、验收、升级及既有回归 | PASS，限于上列实测 |
| 项目定制、规格与工作单在隔离升级前后保持哈希 | PASS |
| 真实登录宿主、真实已安装业务项目升级 | NOT_RUN |
| 项目内真正原生 `spawn_agent` 生命周期 | NOT_RUN；`runtime_session` 不可替代 |
| 真实业务接受、生产数据库、部署、发布 | NOT_RUN |
| 成本、Token、时间或生产率收益 | 未测量 |

下一个真实项目接入需要：选定项目与工作区，绑定该项目的接口/框架/组件规则和
实际 Goal/Story，保留升级预览与定制差异，再在真实登录宿主执行完整实现、独立
QA/Review、上下文失效/恢复及原生委派验收。此后才有证据讨论发布门槛。

仓库要求的 Tolaria MyWIKI Intake 同步未执行：当前环境未提供对应 `get_note`
或写入能力。本报告和既有 LRN-001/LRN-004 复用记录保留了交付与学习证据。
