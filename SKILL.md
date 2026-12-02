---
name: academic-minimal-polish
description: 学术语言润色（最小编辑 + 语义守恒 + 逐句修改台账）。当用户要求对论文摘要、引言、方法、基金申请书、审稿回复、学位论文章节等学术文本做语法修正、术语统一、学术语气调整、中/英文表达润色、改稿或校对，并需要“改后全文 + 逐句修改说明”时使用。工作方式：按段落分句编号分块，只做句级最小编辑，脚本校验数字/单位/引用/图表指向/限定词强度是否被改坏，术语表驱动全篇一致性回扫，输出改稿、原文-改文台账与 result.json。不适用于：纯内容问答、文献解读、从零写作、翻译整篇文稿（除非任务明确要求润色译文）。
---

# 学术语言润色：最小编辑 · 语义守恒 · 逐句可核验

本 Skill 解决一个具体问题：**润色时“改得对、说得像”，同时“没改坏、讲得清”**。
实现方式是把润色拆成两段：模型只做**句级最小编辑**并写明理由；确定性脚本负责**守恒校验、术语回扫、重建改稿与汇总 result.json**。

脚本只依赖 Python 3.8+ 标准库。`SKILL_DIR` 表示本文件所在目录（评测环境通常为 `/skills/weekly-skill`）。

## 0. 先判断要不要润色（触发边界）

| 输入情况 | 处理 |
|-|-|
| 要求改稿 / 润色 / 校对 / 统一术语 / 调整语气，并给了文本或文件 | 执行本流程 |
| 只问内容（“这段讲了什么”“这个方法原理是什么”） | **不润色**，直接回答；不得擅自改写 |
| 文本缺失、只有题目描述 | 报告 `status=failed`、材料缺口，不编造原文 |
| 目标文体/语言不明且无法从 task.md 判定 | 先按“与原文同语域的期刊论文正文”处理，并在 `uncertainty` 中标注，不阻断 |

## 1. 读取输入并切块（1 次调用）

```bash
python3 "$SKILL_DIR/scripts/prepare_input.py" --input-dir /input --work-dir /app/work --source /input/<原稿文件> [--sections "Introduction,Methods"]
```

- 先完整读 `/input/case.json` 与 `task.md`，以实际文件为事实依据（不按标签猜内容）。`case.json` 若含 `output_contract`，其中每个字段都必须出现在最终 `result.json` 中。
- `--source` 指向被润色的原稿（.md/.txt/.tex）。文件编码混乱时脚本自动尝试 UTF-8/GB18030/UTF-16；仍失败则按 `anomalies` 报告。
- 输出 `work/plan.json` 与 `work/chunks/chunk_NN.md`。每个可编辑句子有稳定编号 `[Sxxxx]`，所属段落有 `Pxxxx`；`[#]` 开头的行是标题/表格/公式/命令行，**只读不改**。
- 打印信息里有：语言、段落数、句数、块数、任务要求的章节。之后不要重复打印整篇原文，只按块读取。
- 原稿若不是 .md/.txt/.tex（PDF、.docx 等）：先用环境内已有工具提取为纯文本（PDF 用 pdf-text-tool 或 `pdftotext -layout`；docx 用 pandoc 或 python-docx），保存为 `work/source.md`，**保留段落换行**，再让 `--source` 指向它；在 `work/extra_fields.json` 的 `sources` 中记录提取工具、原始文件名与页码→段落对应（可按分页符粗略给出）。提取失败或版面乱序时，在 `gaps` 中说明并只处理可可靠提取的章节。

预算提示（评测环境每案例约 64 次请求 / 900 s / 单次响应 16k tokens）：每块只处理 600–900 词；每块一次模型调用完成“读块 → 写台账 JSON → 写文件”，不要在回复里复述改后全文。

## 2. 术语表（有则合并，无则候选）

```bash
python3 "$SKILL_DIR/scripts/term_scan.py" --text /input/<原稿> --build --out work/term_candidates.csv
```

- 若任务给了术语表：复制到 `work/terminology.csv`，保留原列；可用候选补充缺项，**不得改写任务给定术语表的规范形**。
- 若没给：从候选 CSV 中挑选“同一概念多种写法 / 缩写首现 / 大小写与连字符不一致”的条目，人工确认后写成 `work/terminology.csv`（列格式见 `references/term-governance.md`）。中英双语任务必须含 `canonical_zh` 与 `canonical_en`。
- 术语表内部冲突（同一概念两个规范形）时：不自行裁决，写入 `human_confirm_items`，两种写法暂不改动。

## 3. 分块做句级最小编辑（每块 1 次调用）

对每个 `work/chunks/chunk_NN.md`：逐句判断，**只改必须改的**，写入 `work/edits/chunk_NN.json`：

```json
[
  {"sid": "S0007", "original": "原句（与块中完全一致）", "revised": "改后句",
   "edit_types": ["grammar"], "reason": "具体理由：改了什么、为什么必须改",
   "risk": "low", "human_confirm": false}
]
```

- 不需要改的句子不写记录；但每个段落必须在 `work/review_notes.json` 中有审阅结论：`[{"pid":"P0003","reviewed":true,"note":"术语与语气已符合，未改"}]`。没有编辑记录也没有审阅结论的段落会被判为“未逐段处理”。
- 合并两句：第一句记录写合并后的整句，第二句记录 `"revised": ""`、`edit_types` 含 `merge`。拆分长句：`revised` 可含多个句子。
- `original` 必须与该 `sid` 的原句一致（空白差异可忽略），否则记录无效，不会进入改稿。
- `risk` 取 low / medium / high。凡涉及下列任一项，必须 `risk: "high"`、`human_confirm: true` 并写明理由：改动了数字、单位、引用、图表编号；增删限定词（may/可能、suggest/提示 等）；改了否定范围、因果连接、全称量词；依据材料外知识改术语含义。
- 术语改写只按术语表执行；术语表没覆盖而上下文显示同一概念漂移时，可改但标 `term_consistency`、`human_confirm: true`。

**最小编辑规则（逐条执行）**

1. 保留句子承载的全部信息：主语、限定词强度、数字与单位、引用编号、图表指向、公式与符号、缩写首现形式。
2. 优先修硬错误：主谓一致、时态语态、冠词介词、单复数、悬垂修饰、搭配、标点、拼写。
3. 不做“顺手美化”：不换没有错的同义词，不调整没有歧义的语序，不把主动改被动或反之，不合并/拆分信息完整的句子。
4. 语气与语域按 `references/style-guide.md` 对应文体处理：去掉口语化、宣传化、绝对化表述，但要把它降为“原文已有的证据强度”，不是降为零。
5. 中译英直译腔：只重组主语与信息重心、去冗余名词化、删滥用的逻辑连接词；术语和数字不动。
6. 公式 `$...$`、`\(...\)`、`\cite{}`、`\ref{}`、代码、URL、DOI 原样保留。
7. 拿不准就不改，并在 `review_notes.json` 该段落 `note` 里写明疑点。

修改类型标签（`edit_types`，可多选；细则见 `references/edit-types.md`）：
`grammar` 语法句法 · `punctuation` 标点 · `word_choice` 用词搭配 · `term_consistency` 术语统一 · `register_tone` 语气语域 · `hedge_guard` 限定词/断言强度 · `sentence_split` 长句切分 · `merge` 合并 · `redundancy` 冗余/直译腔 · `typo` 拼写 · `format` 格式/缩写首现 · `other`（须说明）

## 4. 校验、回扫、重建（1–2 次调用 + 脚本）

```bash
python3 "$SKILL_DIR/scripts/build_result.py" --work-dir /app/work --out-dir /app/output \
  --input-dir /input --terms work/terminology.csv [--genre journal] [--sections "Introduction,Methods"]
```

脚本会：校验台账 → 用“原文 + 台账”重建改稿（因此改稿里每一处差异都对应一条记录）→ 逐条与全文跑守恒校验（数字、单位、引用、图表/公式引用、公式、限定词、否定、因果、量词）→ 术语回扫（区分原文既有问题与润色新引入问题）→ 写出全部产物。

**先落盘再完善**：第一次跑完即使有 high 风险项，也已经有一份诚实的 partial 结果在 `/app/output`。之后按打印的 `must_fix` 列表回到第 3 步修正对应块，重跑本命令，直到没有未确认的 high 项，或预算用尽。

对脚本标出的 high 项：
- 属于误改 → 改回原样，删掉或修改该记录；
- 属于有意修改且有依据 → 在记录中加 `"override": "<依据>"`，该项进入 `human_confirm_items`，不会被视为错误；
- 不得通过修改脚本、删掉校验或手写 result.json 来消除告警。

## 5. 产物与 result.json（由脚本生成，勿手改）

```
/app/output/
  result.json                 # 输入标识、主结果、证据定位、状态、不确定性、output_contract 全部字段
  revised.<原扩展名>          # 改后全文（可编辑）
  original_vs_revised.md      # 逐句原文/改文/类型/理由对照
  change_log.json / .md       # 机器可读与可读版修改台账
  terminology.csv             # 实际使用的术语表
  conservation_check.json     # 守恒校验明细
  term_scan.json              # 术语回扫明细
```

`result.json` 关键字段：`case_id`、`status`（success / partial / failed）、`input`（文件与 sha256）、`main_result`（改稿路径、章节、句数统计）、`change_records`、`summary`（各修改类型计数）、`conservation_check`、`terminology`、`human_confirm_items`、`gaps`、`anomalies`、`uncertainty`、`output_contract_fields`。
`status` 规则：无未确认 high 项且章节逐段处理完成 → success；有未确认 high 项、未审阅段落或材料缺口 → partial；没有原稿或无任何有效输出 → failed。partial 必须在 `gaps` / `human_confirm_items` 中写清边界。

如任务要求 Office 产物（.docx）：把 `revised` 文件用环境内已有工具（如 pandoc / python-docx）转出，并渲染 PDF/PNG 预览；没有工具则在 `anomalies` 中说明，不伪造预览。

## 6. 异常处理

| 情况 | 处置 |
|-|-|
| 超长输入（> 8000 词） | 优先处理任务指定章节；未处理章节写入 `gaps`，状态 partial |
| 中英日混排 | 按句自动判语言；非中英句子若不在任务范围内，保持原样并在 `uncertainty` 注明 |
| 公式与引用密集 | 公式/引用是受保护片段；校验报 `math_changed` / `citation_changed` 时必须改回 |
| 术语表冲突 | 不裁决，写入 `human_confirm_items` |
| 目标文体不明 | 按期刊正文处理并标注；若 task.md 指定了文体（journal / thesis / grant / rebuttal / abstract），用 `--genre` 传入 |
| 重复运行漂移 | 不依赖记忆；每次以 `plan.json` 的句子编号为准，只做有规则支撑的修改 |
| 脚本报错 | 保留已生成的部分产物，`anomalies` 记录错误原文，状态 partial/failed |

## 7. 自查与限制

```bash
python3 "$SKILL_DIR/tests/run_example.py"     # 端到端示例：应检出数字/引用/限定词被改坏等拦截项
```

- 适用：中、英文学术文本的句级润色；Markdown、纯文本、LaTeX 段落。
- 不做：事实核查、补写缺失内容、整段重写、跨段落结构调整；这些要交人工。
- 维护：术语表为 CSV，可按学科扩展；守恒词表在 `scripts/conservation_check.py` 顶部，新增学科术语时同步补充。
