# 已有前端页面改造前取证 · 本地工程验收

日期为 2026-12-03，北京时间。目标是在已存在的列表增加表单前取得项目上下文，并在同一路由验证新增交互及原布局。主线为 78be107c2a6b271c48d37d7cb8a12c3655dc3f2b。开发起点为 PR #28 的 ceee9b889a78554b5c1cad51af03be4681013b66，包含 #27 前端方法及主线列表规范。作业位于独立 worktree。修改范围是 ANS 框架和隔离样板。

## 实施与 Review

- 复用页面登记和 UI 证据 snapshot/verify，新增只读 preflight。目标、同布局参考、既有参考选择依据、事实引文与真实改前浏览器输出共同绑定到同一任务和 Context Pack。工作单前端基线、原生列表 Skill、项目 Task 模板和升级入口同步接入。
- 在原 Activation 与 Engine 规划前复算卡。带 existing_page_id 的 Task 漏绑、错绑、卡与事实不一致时拒绝。卡随既有 inputs 进入工作单，报告/快照保留在原引擎的版本检查中。已完成任务可从旧 Journal 受控恢复。
- 使用三个实际独立协作子任务，分别负责 Playwright 实施、卡片协议及独立 QA/Review。审查发现过事实自引、无关登记文件被放入任务包、前端任务漏传绑定等问题，修复并回归。隔离 Engine 的测试回执为 fixture。

## 复现与结果

| 命令或独立检查 | 实际结果 |
|---|---|
| 在 examples/codex-list-contract 中用 ANS_FORM_FAULT=clip 运行 npm test -- tests/retrofit.spec.cjs | FAIL 如预期，exit 1，两个视口实际点中 report-dialog，选值未变 |
| 同一命令，ANS_FORM_FAULT=mask | FAIL 如预期，exit 1，两个视口均被原生模态层截获 |
| 同一命令，移除故障变量 | PASS，exit 0，两个视口点中 BUTTON，选值为“归档” |
| npm test | PASS，13/13，5.2 秒，Playwright 1.64.1、Node 24.22.3、真实 Chromium 158.0.8127.0 |
| python3 scripts/check_ui_example_evidence.py --evidence-dir /tmp/ans-page-results | PASS。两种页面、两阶段报告、PASS/局部 BLOCKED 卡、工作单规划及过期拒绝 |
| python3 scripts/check_ui_contracts.py | PASS。生成项目中实测只读、错任务/路由、缺项、过期重拍、循环引用、报告矛盾、缺少逐页证明和非列表登记 |
| python3 -m unittest discover -s collaboration -p 'test_*.py' -v | PASS，151 项，254.912 秒 |
| python3 scripts/check_bootstrap.py | PASS，最终生成器的隔离初始化、升级及已有门禁均通过 |
| 旧 #28 真实初始化 → 定制 → --upgrade → --upgrade --apply | PASS。预览前后 128 个文件一致。保留已定制 Skill、页面登记、业务 HTML 和业务测试；未定制 checker 升级，备份与旧版相同 |
| 独立 QA 将原 #28 HTML 和改后样板放进 Chromium 比较 | PASS。1280×800 和 390×844 的区域位置、尺寸、表头、滚动、搜索和翻页一致 |
| 独立 QA 通过 Engine 的 FixtureAdapter 修改隔离文件、重开 Journal、再次改源 | PASS。受控变更保留原卡，重开后 attempt 仍为 1，旧卡无法启动新计划，外部变更触发 SOURCE_DRIFT |
| 生成器同步、shell 语法、Skill 格式、diff whitespace | PASS |

详细指针命中、滚动边界和绑定的报告 SHA256 见 [browser.json](browser.json)。旧版升级分类、定制与备份 SHA256 见 [upgrade.json](upgrade.json)。运行上述示例命令可在指定输出目录保留 page-card.json、blocked-card.json、两个实际浏览器报告、快照和工作单。完整 traces/日志随本轮复现包提供。

开发过程中曾在生成器嵌入区刷新期间同时运行初始化回归，读到写入中的脚本而报 shell 语法错误。最终固定输入的 bash -n、完整 bootstrap、定制升级探针已独立通过。

真实浏览器操作覆盖文件样板及模拟数据。失败提交通路为重复名称，成功从内存集合重绘列表；未连接业务 API。JLCASE、真实登录宿主委派、生产、部署与发布均为 NOT_RUN。本地开发提交没有远端 CI。项目仍负责确认适用范围、登记完整性及事实引文的含义。
