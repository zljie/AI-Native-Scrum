# OpenSpec 接入：规格正文与 ANS 执行证据

本适配让一个已选择 OpenSpec 的项目继续使用 ANS 的 Goal、工作单、Context Pack、
执行记录和验收检查。OpenSpec 保存被引用的规格正文；ANS 的
`requirement-contract/v1` 保存 AC → TC → Goal 追踪关系，避免维护两份需求正文。

这是可选能力。没有 `openspec` 绑定的 Story 保持原有检查路径。普通 Bootstrap
只提供桥接工具和指引，不安装 OpenSpec、不创建项目的 `openspec/` 配置。
框架标识仍为 `framework_version: 1.3`；本适配不提升发布版本。

## 责任与边界

| 内容 | 正本或入口 |
|---|---|
| 目标、约束、授权和业务接受 | 现有 Goal 与项目规则 |
| 需求、场景、所选技术设计正文 | 显式引用的 OpenSpec 文件 |
| AC → TC → Goal、依赖和批准变更引用 | Story 的原 `requirement-contract/v1` |
| 实际任务分配、交接、恢复与执行状态 | 原 ANS 工作单和执行机制 |
| 测试命令、退出码、源码/测试/规格哈希 | 原 `evidence.py` 与 `raw/evidence/` |
| 工程覆盖与业务验收 | 原 `check_acceptance.py` 和人工 Acceptance Record |

保持当前主聊天为协调入口，按实际影响选择专业角色。接入不强制每个目标启动所有
角色，也不创建另一套 Journal、调度器、数据库或任务状态同步机制。

OpenSpec 的产物存在、`isPlanningComplete`、`all_done`、任务 checkbox 和 archive
都不能证明测试已执行、ANS Task 已完成或业务已接受。Lifecycle actions 是交给
Agent 的指引；可靠执行与验收继续使用既有检查和 CI。

## 1. 准备固定版本的 CLI

本版兼容目标为 **`@fission-ai/openspec@2.3.0`**。使用 Node 22.20.0 以上的 22 系列
或 Node 24、Python 3。先核实项目现有 CLI 与安装来源；版本不符时明确报告，
不要自动更新全局工具或改动其他项目。

需要安装且已在本轮研发范围内时，可把 CLI 放在独立目录中。以下是已用于隔离
验证的安装方式，目录由命令新建，不修改业务项目的 `package.json`：

```bash
ANS_OPENSPEC_TOOLS="$(mktemp -d)"
npm install --prefix "$ANS_OPENSPEC_TOOLS" --ignore-scripts --no-audit --no-fund \
  --save-exact @fission-ai/openspec@2.3.0
ANS_OPENSPEC_CLI="$ANS_OPENSPEC_TOOLS/node_modules/.bin/openspec"
"$ANS_OPENSPEC_CLI" --version
```

保留本次实际目录和 lockfile。已有经核实的 CLI 时，将 `ANS_OPENSPEC_CLI` 设置为
其可执行文件的绝对路径即可。桥接工具不运行 `npx` 下载，不猜测可执行文件路径。
本仓库可复现实测使用 `examples/openspec-integration/toolchain/package-lock.json`
锁定完整依赖，执行 `npm ci --prefix examples/openspec-integration/toolchain
--ignore-scripts --no-audit --no-fund`。

仅在已选定的项目根目录、且项目尚未初始化 OpenSpec 时执行：

```bash
OPENSPEC_TELEMETRY=0 OPENSPEC_NO_UPDATE_CHECK=1 \
  "$ANS_OPENSPEC_CLI" init --tools none --scope project --no-animation
```

`--tools none` 允许先采用规格与 CLI 接口，避免同时安装另一套实现工作流。
已有 OpenSpec 项目直接使用其现有配置；不要为套用本示例而重新初始化或覆盖它。
后续确需上游 Skills 时，通过 OpenSpec 的项目级配置选择所需工作流，继续保留
一个明确的执行入口。`initdir.sh` 不负责安装或更新上游 Skills。

## 2. 准备一个实际变更

已有目标或变更时复用其 ID。新建时可以使用：

```bash
OPENSPEC_TELEMETRY=0 OPENSPEC_NO_UPDATE_CHECK=1 \
  "$ANS_OPENSPEC_CLI" new change add-report-form --schema spec-driven
```

该命令创建变更入口，不代表已经写完 proposal、spec、design 或 tasks。由当前
Agent 按上游内置 `spec-driven` 指引和项目约束准备所需文件。下面的正文仅用于
说明绑定格式，实际需求和验收应来自当前项目。

`openspec/changes/add-report-form/specs/reports/spec.md`：

```markdown
## ADDED Requirements

### Requirement: Create a report
The system SHALL accept a unique report name and reject a duplicate name.

#### Scenario: Valid submission
- WHEN the user submits a unique report name
- THEN the report is created and appears in the refreshed list

#### Scenario: Rejected submission
- WHEN the user submits a duplicate report name
- THEN creation is rejected and the entered name remains available for correction
```

若绑定设计条目，`design.md` 中应有唯一的对应标题，例如 `## Decisions`。
proposal 与 design 的其他必需内容仍按上游格式和实际项目填写。

## 3. 在现有 Story 中绑定正文

将下面的 `openspec` 对象加入 Story 已有的 `requirement-contract/v1`。保留原
`views`、`links`、`revision` 和 Goal 引用；不要新建第二个 requirement-contract。
示例假设原契约已有 `AC-01`、`TC-P-01`、`TC-N-01` 和 `ARCH-01`：

```json
{
  "openspec": {
    "schema": "openspec-binding/v1",
    "change": "add-report-form",
    "context_refs": [
      "openspec/changes/add-report-form/proposal.md",
      "openspec/changes/add-report-form/design.md"
    ],
    "items": {
      "AC-01": {
        "ref": "openspec/changes/add-report-form/specs/reports/spec.md",
        "requirement": "Create a report"
      },
      "TC-P-01": {
        "ref": "openspec/changes/add-report-form/specs/reports/spec.md",
        "requirement": "Create a report",
        "scenario": "Valid submission"
      },
      "TC-N-01": {
        "ref": "openspec/changes/add-report-form/specs/reports/spec.md",
        "requirement": "Create a report",
        "scenario": "Rejected submission"
      },
      "ARCH-01": {
        "ref": "openspec/changes/add-report-form/design.md",
        "heading": "Decisions"
      }
    }
  }
}
```

原追踪关系仍由 `links` 表达，例如 `AC-01` 的 `goal` 为
`["GOAL-001#GSC-01"]`，`tests` 为 `["TC-P-01", "TC-N-01"]`，
`verification` 为 `automated`。六个视图的适用性规则保持不变；不适用的视图
仍需明确理由。这里只改变正文的来源，不改变审批或业务接受规则。

绑定要求：

- 使用项目内实际文件、完整 Requirement/Scenario 名称；Scenario 在指定
  Requirement 下解析，以避免同名场景串联到另一项需求。
- 同一 ID 不能同时在 Story 本地正文和 `openspec.items` 中定义。移动正文前
  检查当前契约及项目变更授权；不批量迁移历史 Story。
- `context_refs` 只列出本轮实际需要的背景文件。已存在的 `openspec/config.yaml`
  和当前变更的 `.openspec.yaml` 会自动加入来源集合。
- 默认绑定当前 active change；已归档变更可按下文设置精确的 `change_ref`。
  条目只能引用所选变更目录或显式选定的 `openspec/specs/` 基线。不存在、
  歧义、越界或归档后移动的引用都必须处理，不能搜索同名文件自动续接。
- `tasks.md` 不作为本适配的行为正文来源。OpenSpec checkbox 不回写 ANS 执行
  状态，ANS 也不自动回写上游 checkbox。

先运行现有检查器：

```bash
python3 .ai/tools/check_requirements.py --root . --json
```

结构通过只说明声明和引用可解析，不能证明需求合理、测试已运行或专业角色已参与。

## 4. 检查上游状态并建立 Context Pack

从当前项目根调用桥接工具。`inspect` 只读取所选变更，通过固定 CLI 的 JSON
接口核对版本、产物状态、apply 指引和严格格式校验：

```bash
python3 .ai/tools/openspec_bridge.py --root . inspect \
  --change add-report-form --cli "$ANS_OPENSPEC_CLI"
```

检查返回的诊断与上游状态。上游 `instructions apply` 在 `blocked` 状态下也可能
退出 0；产物状态可在规格内容无效时仍显示完成，因此必须同时核对严格验证结果。
本命令不执行 apply 指引，不调用模型，不记录审批或修改任务状态。

| 桥接退出码 | 含义 |
|---|---|
| `0` | 严格结构校验通过，且上游状态为 `ready` 或 `all_done` |
| `1` | 上游状态为 `blocked`，或严格结构校验未通过 |
| `2` | CLI 缺失、版本不匹配、JSON/路径/绑定不符合接口要求等输入问题 |

结果包含 `upstream_state`、`structural_validation`、`cli_exit_codes`、
`context_refs` 和 `tasks`。`execution_authorized`、`implementation_verified`
及 `business_accepted` 始终为 `false`。`inspect` 仅检查 active change；归档引用
使用下面的显式重绑定和原 ANS 检查，不将归档名称传给上游 active-change 接口。

复用项目已有的 `project-context-request/v1`，在保留实现、接口和测试来源的基础上，
增补当前 Story 的规格来源。以下路径需换成实际已存在的项目工作单和请求：

```bash
python3 .ai/tools/openspec_bridge.py --root . context \
  --story wiki/workitems/STORY-001.md \
  --spec intake/report-context-request.json \
  --output intake/report-context-request-with-spec.json

python3 .ai/tools/project_context.py --root . build \
  --spec intake/report-context-request-with-spec.json \
  --output intake/report-context-pack.json

python3 .ai/tools/project_context.py --root . check \
  --pack intake/report-context-pack.json
```

输出采用现有 Context Pack 格式，并且写入一次，不覆盖已有请求或快照。新一轮输入
应使用新路径并保留旧记录。桥接步骤不遍历所有规格，也不把所有专业规范正文加载
到每个 Agent；只补入当前绑定解析出的来源。

Context Pack 校验会重新解析已绑定 Story 的必要来源；新增当前项目的
`openspec/config.yaml` 或所选变更的 `.openspec.yaml` 时，缺少这些新来源的旧包
会失效。它不做未声明文件的语义依赖发现。新增配置或改变绑定后，重新运行
`context` 并构建新包，再由原执行机制处理旧计划失效。

## 5. 复用实际测试与验收

继续使用项目的现有测试命令和 `evidence.py`。工具从 `--covers` 指向的 Story
以及 Task 的 `parent_story` 自动补入已绑定的规格来源和 Story 本身，避免调用者
漏写 OpenSpec 文件。使用 `TASK-*` 形式的 covers 也不能跳过父 Story 来源。

新行为按已有 RED → 实现 → GREEN 流程执行；GREEN 使用同一测试命令、同一批
测试文件和对应 covers。已有实现的后置独立验证可用显式 `--phase verify`。
下面仅展示后置验证的调用形式，所有文件、用例和命令需换成当前项目真实入口：

```bash
python3 .ai/tools/evidence.py --root . run \
  --task TASK-001 --phase verify \
  --tests tests/test_reports.py \
  --covers STORY-001#TC-P-01 STORY-001#TC-N-01 \
  --inputs src/reports.py \
  -- python3 -m unittest discover -s tests -p test_reports.py -v

python3 .ai/tools/evidence.py --root . verify --task TASK-001
python3 .ai/tools/check_acceptance.py --root . check
```

检查行为及边界：

| 变化或结果 | 应如何处理 |
|---|---|
| 绑定的规格、设计或配置改变 | 已绑定旧证据变为 STALE；按影响更新计划并重验 |
| 旧证据未包含当前必需来源 | 不能继续声明 CURRENT，重新记录适用验证 |
| 场景缺失、引用歧义或同一 ID 双定义 | 修正绑定或规格，不以未知项通过 |
| OpenSpec 任务全部勾选 | 仍需实际工程证据和原 ANS 完成流程 |
| 变更归档、文件移动 | 原 active 绑定失效；核实实际归档目录后显式重绑并复验，不自动改写旧证据 |
| 测试通过 | 只形成工程证据；Goal 的业务接受仍由原规则记录 |

本适配使用文件级哈希，能识别已绑定文件的内容变化；它不证明语义等价，也不自动
发现所有跨规格依赖。需要的基线规格、约束及测试应由当前项目明确选择。

### 归档后的显式重绑定

归档前完成本轮适用验证并保留报告。归档移动文件后，旧绑定失效；原始日志仍是
历史执行记录，不会自动转换为归档路径上的 CURRENT 证据。

若需在归档后继续检查该 Story，先核实真实归档目录。在同一 `openspec` 对象中
保留原 `change` 名称，并显式添加 `change_ref`，例如：

```json
{
  "change": "add-report-form",
  "change_ref": "openspec/changes/archive/2026-12-09-add-report-form"
}
```

这是已有绑定的字段增量，不是第二个契约。日期和目录必须来自实际归档结果；
工具不搜索归档目录、不按名称或日期猜测新位置。随后按项目原有 CR/审批规范处理
来源变化、契约 revision 和影响范围，并完成以下步骤：

1. 将 `items` 与 `context_refs` 更新为已核实的精确归档路径，或明确选择已同步的
   `openspec/specs/` 基线；Requirement/Scenario 内容仍需存在且唯一。
2. 运行 `check_requirements.py`，使用 `context` 输出新请求，再建立并检查新
   Context Pack。所选归档目录的 `.openspec.yaml` 在存在时同样参与来源绑定。
3. 对已有实现重新执行适用的 `evidence.py run --phase verify` 与
   `check_acceptance.py`。保留旧证据，不重写旧哈希、日志或批准记录。

归档、重新绑定或 CLI 返回成功均不能代替实际测试，也不会授予新的执行权限或
自动完成 ANS Task。新行为仍使用原 RED/GREEN 流程，不能借重绑定改为后置验证。

## 6. 已安装项目的升级与退出

固定一个已审阅的 ANS 提交，从同一提交获取 `initdir.sh` 和 `00_AI_WARMUP.md`。
PR 尚未合入时，不能把开发分支能力描述为 main 已有。沿用 README 中的安全升级：

```bash
bash "$BOOTSTRAP_DIR/initdir.sh" --upgrade
bash "$BOOTSTRAP_DIR/initdir.sh" --upgrade --apply
```

先检查实际差异。`NEW` 与未编辑的 `UPDATE` 可按已有授权应用；`LOCAL` 保留，
`MERGE`/`REVIEW` 逐项比较后处理。项目的 OpenSpec 配置、specs、changes、工作单、
规范和未提交修改均属于项目资产。普通重跑只补缺，不升级非空旧检查器。

本次工具应成组核对：`openspec_binding.py`、`openspec_bridge.py`、
`check_requirements.py`、`evidence.py` 与 `check_acceptance.py`。局部升级保留了旧
检查器时，应完成兼容核验，不能只看到新 Skill 文件就宣称接入已生效。

没有 OpenSpec 绑定的项目可以继续原流程。已经启用的 Story 如需退出，应明确
规格正文的新位置、更新契约并按原变更流程重验；不要删除绑定来隐藏失效项。
回退框架文件时依据升级备份逐个比较恢复，保留业务正文、历史执行记录与证据，
并重新检查依赖。回退工具不自动回退业务状态。

## 7. 验证与状态报告

在框架源码仓库运行：

```bash
python3 scripts/check_bootstrap.py
python3 -m unittest discover -s collaboration -p 'test_*.py' -v
npm ci --prefix examples/openspec-integration/toolchain --ignore-scripts --no-audit --no-fund
python3 scripts/check_openspec_cli.py \
  --openspec examples/openspec-integration/toolchain/node_modules/.bin/openspec
```

最后一项在隔离项目中执行真实固定版本 CLI 和生成的 ANS 工具。测试 fixture
证明对应的 CLI、引用和证据行为；不等于真实业务项目或已登录宿主验收。
实际执行结果及独立 Review 见本轮迭代记录，未运行项使用 NOT_RUN。

分别报告源码变更、单元/集成测试、当前提交 CI、已安装项目升级、真实宿主和业务
验收。Codex app-server `runtime_session`、真正 `spawn_agent` 原生子 Agent 和
fixture 分开记录。成本或效率收益没有同基线测量时仍为 unmeasured。

## 参考来源

- [OpenSpec CLI](https://openspec.dev/docs/cli)：公开 JSON 命令与项目初始化。
- [Project configuration](https://openspec.dev/docs/project-config)：项目约束与操作约定。
- [Profiles](https://openspec.dev/docs/profiles)：选择安装的工作流。
- [Lifecycle actions](https://openspec.dev/docs/lifecycle-actions)：动作指引及可靠执行边界。
- [Schemas](https://openspec.dev/docs/customize-schemas)：定制方式与 fork 的维护成本。
- [OpenSpec v2.3.0](https://github.com/Fission-AI/OpenSpec/releases/tag/v2.3.0)：本版固定兼容目标。
