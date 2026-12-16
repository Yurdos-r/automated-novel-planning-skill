# 变更摘要

本仓库当前是重新发布后的单提交仓库，Git 历史里没有保留早期版本演进记录。本文件只记录当前仓库相对于公开说明需要强调的内容，不声称存在可追溯的历史发布链。

本文件随 GitHub `main` 分支内容同步更新。

## 当前仓库内容

- 保留 `novel-control-station` 作为机器技能名，用于兼容 skill 加载与调用。
- README 展示名改为“自动化规划写小说skill”。
- 移除了与本项目无关的小说链接、旧仓库展示链接和外部星标图区块。
- 移除了 README 中未经验证的升级式表述，改为说明仓库实际包含的文件、规则和脚本模板。
- 将 `RELEASE_NOTES.md` 改为当前 main 分支发布说明，不再列出不可由 Git 历史验证的历史版本。
- 新增 `references/full-project-audit.md`，并在 `SKILL.md` 中接入全面审查、全书体检、阶段复盘和完结前验收的触发条件。
- 强化章节续写前的源章节读取规则：写下一章前必须读取上一章正文、上一章控制卡和本章涉及的源章节，不能只凭动态状态、章节摘要、写作日志或记忆续写。
- 新增 `references/project-anti-ai-profile.md`，把项目专属反 AI 味分析库抽象为通用配置层：允许词、病灶句式、动作库存、母题句式、场景卡、评分线和过度防御风险。
- 将项目反 AI 味配置接入 `SKILL.md`、章节控制卡、标准文档模板、真实性修订、预落盘门禁、章节审查、全面审查、连续创作脚本模板和质量写回规则。

## 更新（2026-12-08）

- `scripts/chapter_lint.py` 新增检测向检查：对白占比 `dialogue_ratio`、开头复述上章 `opening_recap`、套路收尾 `stock_gaze_exit`、纯叙述占比 `narration_stretch_share`，以及不影响退出码的 `narration_stretch` 复核提示；阈值可用命令行参数调整。
- `references/pre-landing-gates.md` 补充上述检查说明。
- 依据：一个历史争霸项目第1-9章的腾讯朱雀检测片段分数。

## 更新（2026-12-09）

- `scripts/chapter_lint.py` 按真人基线重新校准：`dialogue_ratio` 默认不再报 C（`--dialogue-block` 默认 0），只在低于 25% 时报 B；`opening_recap` 门槛从 2 个共享短语提到 3 个，并改为不影响退出码的复核提示；`narration_stretch_share` 改为复核提示。
- `references/pre-landing-gates.md` 同步说明，并加一条：新增检测向检查前，先在没参与挑选的片段上验证。
- 依据：360 章真人网文（2005-2016 年作品）对白中位 19.7%、52% 低于 20%，纯叙述占比超过 30% 的有 60%，相邻章触发旧 `opening_recap` 的有 41%；三章对白 2.4%-6.1% 的真人章节在朱雀上全部判人工。

## 更新（2026-12-09 第二轮）

- `scripts/chapter_lint.py` 新增 `prose_metrics`（引号外叙述的"着""的"、口语连接词、"了一下"类每千字，句长与小句长变异系数，句长中位数）；读到真人区间文件时标出落在 P5-P95 外的指标，同时 3 项以上出界才报 `human_band` 复核提示。
- 新增句式检查（改写自 oh-story-claudecode，MIT）：`trailer_ending`（B，末三行预告腔/总结腔）、`voice_label`（B，语气标签）、`negation_pair`（提示，"没A，也没B"一章 3 处以上）、`negation_parade`（提示，否定排比）；均只查引号外叙述。
- 新增 `scripts/human_band.py`：从整本 txt（按"第N章"切分、均匀抽样）或单章文件生成真人区间 JSON。
- `references/pre-landing-gates.md` 补充上述检查说明，并写明检测器分数只是一路证据；`references/project-anti-ai-profile.md` 模板加可选的"证据分级"和"多源验收"两节；`references/logging-rules.md` 示例加 `acceptance` 一项。
- 依据：辰东六部 360 章上，新 B 项命中 `trailer_ending` 0.3%、`voice_label` 3.6%；同时 3 项以上出界 3.1%（同一语料内估计）。连接词密度在 67 个朱雀片段上 AUC 0.54，未当作检测信号使用。
- 新增 `scripts/blind_review.py`：`make` 按两段节选出成对盲评包（每对两种顺序，前后文相同，提示词只问"更想接着读""更像真人写的"和出戏句，不打绝对分）；`tally` 揭盲，换序后翻转的判断不计，认出出处的评委该条作废，至少两位评委一致、无人反向才下结论。依据：LLM 评委与人类偏好一致率最好约 73%（LitBench），长篇创意写作 0.51-0.64（LongJudgeBench），中文网文盲测里 AI 打分与读者投票负相关。
- `scripts/blind_review.py` 加评委配置 `<project>/review/blind/judges.json`（`command` 评委自动调用，例如 `claude -p --model <型号>`，提示走标准输入、在空临时目录运行；`manual` 评委另出 `manual-<评委>.md` 合集）和 `run` 子命令（同名同型号的评委按当前 `judges.json` 的命令执行，参数修正对旧包也生效）；有评委未交回复时结论标"暂定"。Claude Code 命令行评委建议参数：`-p --model <型号> --safe-mode --tools "" --strict-mcp-config --no-session-persistence`（2.1.340 没有 `--max-turns`；不要用 `--bare`，它不读订阅登录）。
- `SKILL.md` 章节流程：第 14 步在去 AI 味改写前存草稿（项目启用盲评时）；新增第 20 步盲评（草稿 vs 定稿，跑自动评委、交手动提示，结果记进 `acceptance`，不作落盘门槛），原第 20 步顺延为 21。
- `scripts/blind_review.py` 盲评提示词 v2（`PROMPT_VERSION` 2026-12-10.1）：写明 A、B 先后随机；先列差别、逐处比较，再下总判断；两段各有得失或差别不影响阅读时答 tie，并说明 tie 是正常答案；出戏句要求标点也照抄；JSON 示例改成不偏向 A 或 B 的占位（旧示例填的是 continue A、human_like B，且只有 A 列了出戏句）。依据：第一次试评里两位评委都找对了差别，却按所在位置给出相反评价（Sonnet 4.6 四次全选 B，Opus 4.6 在一组里两次都选 A）。旧包的提示词不变，`key.json` 记有版本号。同样两组片段用 v2 重跑，位置偏差基本没变（Sonnet 4.6"更想接着读"仍四次全选 B，Opus 4.6 第2章仍两次都选 A），说明差别小时评委按位置选，改措辞压不住，要靠换序翻转不计来挡。
- `scripts/blind_review.py` 解析回复更宽容：评委常在 JSON 字符串里用英文双引号引原文，导致解析失败；新增 `escape_inner_quotes`，第一次解析失败时，把前后都不挨着 JSON 结构符号的双引号转义后重试。

## 更新（2026-12-11）

- `references/pre-landing-gates.md` 新增"按逐段检测器改已落盘章节"一节：旧稿存 `drafts/superseded/`、变体存 `drafts/experiments/`；只改判疑似的片段；分段会挪，多个改法一致变化才归因；疑似段拆块各试；四种以上措辞仍疑似就换场面写法或写明保留理由；挪动对白或动作归属时先核对人物、主线、动态状态记录；落盘后旧稿 vs 新稿跑盲评，只有检测器降分的改动只算一路证据。
- 依据：同一项目第2、7、9章的朱雀对照试验（第7章连改判人工的段落 30.8%→43.5%、只改疑似段降到 10.65%；第2章刘瘸子段四种改法全章都落在 13% 左右；第2章东屋段拆块后只改后院现身降到 0%；第9章郑管事一场四版都判疑似；第9章一版把对白挪给别人，与主线记录冲突）。

## 当前能力文件

- `SKILL.md` 定义标准项目文件、章节流程、段落模式、章节标题控制、真实性修订、风格模块加载和写回规则。
- `references/` 提供章节控制、文档模板、连续性检查、状态健康检查、真实性修订、章节验收等参考文档。
- `references/full-project-audit.md` 提供全项目文件盘点、跨文件一致性、章节控制对齐、线热度、伏笔压力、风格漂移和继续/完结准备度审查。
- `references/project-anti-ai-profile.md` 提供可选的项目级反 AI 味配置模板与评分规则，用于避免通用去 AI 味规则误删必要类型质感。
- `references/style-modules/` 提供按需加载的风格模块文档。
- `assets/codex-continue-novel.ps1` 提供 Windows 连续创作恢复脚本模板，包含 UTF-8 设置、停止信号、项目文件快照比对和源章节读取提示约束。
- `scripts/chapter_lint.py` 提供章节文本的轻量检查入口。
- `scripts/human_band.py` 从真人语料生成 `chapter_lint.py` 用的叙述指标区间（P5-P95）。
- `scripts/blind_review.py` 生成成对盲评包，自动调用命令行评委，生成手动评委提示合集，并揭盲统计。

## 已知限制

- 当前仓库没有自动化测试套件。
- 当前仓库没有 Git tag 或 GitHub Release。
- 当前说明不代表已经完成所有真实小说项目场景的端到端验证。

## 更新（2026-12-11，用户定）

- `scripts/blind_review.py` 新增 `gate` 子命令：每位自动评委（默认 judges.json 里全部 command 评委，至少两位）读本章全文（附前一章作衔接参考），给出 通过 / 基本通过 / 打回 和必改项；全部“通过/基本通过”且无必改项才返回 0（可写回），有打回或必改项返回 2（打回修改），评委失败或回复解析不了返回 1。每轮存进 `review/blind/<日期>-gate-<章节>-r<轮次>/`。
- `SKILL.md`：第 20 步改为评委过关（原成对盲评保留为实验工具），第 21 步写回必须等过关；朱雀等检测器只在用户要求时、在过关与写回之间跑；新增硬规则——08 的接续项逐条回源章节核对原文、新会话或压缩后第一章重读第 7 步执行参考与第 19 步审稿协议、控制卡一律用完整模板。
- （同日补充，用户定）`gate` 改为等手动评委：自动评委全部通过后退出码 3，生成 `manual-<评委>.md`；用户手动跑 Gemini、把回复存进 `replies/<评委>.txt` 后，用新增的 `gate-tally <包>` 重新判定；自动和手动评委全部“通过/基本通过”且无必改项才返回 0（可写回）。起因：第10章两位 Claude 基本通过，Gemini 打回并指出饼价与前章冲突，核对属实。
