# academic-minimal-polish — 学术语言润色 Skill（最小编辑 · 语义守恒 · 逐句可核验）

> 本目录即提交物。`SKILL.md` 为入口；`scripts/` 为实际运行脚本；`references/` 为规则；`examples/`、`tests/` 为示例与自查。
> 示例中的输入、输出均为**示意**，不是正式测试案例结果。

## 1. 解决的问题

学术润色最常见的四类失败：改后限定词消失、术语在章节间漂移、数字/引用被顺手改掉、整段重写导致作者认不出自己的句子。本 Skill 把润色拆成两段：

1. **模型只做句级最小编辑并写台账**（原文、改文、类型、理由、风险）；
2. **确定性脚本**校验语义守恒（数字、单位、引用、图表指向、公式、限定词、否定、因果、量词）、按术语表全篇回扫、用“原文 + 台账”重建改稿，并汇总成可核验的 `result.json`。

改稿由台账推导，因此**每一处差异都对应一条记录**，第三方能逐条判断“该不该改”。

## 2. 环境与安装

- Python 3.8+，仅标准库，无需安装依赖。
- 评测环境会把本目录安装到 `/skills/weekly-skill`；本地使用时 `SKILL_DIR` 指向本目录。
- 脚本路径均相对于 `SKILL_DIR`：

```
SKILL_DIR/
├── SKILL.md
├── README.md                      ← 本文件
├── scripts/
│   ├── skilllib.py                分句、行类型、台账读取
│   ├── prepare_input.py           读 case.json/task.md，分句编号，切块
│   ├── term_scan.py               术语表回扫 / 候选术语抽取
│   ├── conservation_check.py      语义守恒校验
│   └── build_result.py            校验台账、重建改稿、汇总 result.json
├── references/
│   ├── edit-types.md              修改类型标签与理由写法
│   ├── semantics-guard.md         守恒词表、标记含义、处置规则
│   ├── style-guide.md             期刊/学位论文/基金/审稿回复/摘要 语域规则
│   └── term-governance.md         术语表格式、建表流程、缩写首现
├── examples/                      最小调用示例（标注为示例）
└── tests/run_example.py           端到端自查
```

## 3. 调用步骤

```bash
SKILL_DIR=/skills/weekly-skill            # 本地使用时改为本目录
WORK=/app/work; OUT=/app/output

# ① 读输入、分句编号、切块
python3 "$SKILL_DIR/scripts/prepare_input.py" --input-dir /input --work-dir $WORK \
        --source /input/<原稿.md|txt|tex> [--sections "Introduction,Methods"] [--genre journal]

# ② 术语候选 / 合并任务给定术语表到 $WORK/terminology.csv
python3 "$SKILL_DIR/scripts/term_scan.py" --text /input/<原稿> --build --out $WORK/term_candidates.csv

# ③（模型）逐块写 $WORK/edits/chunk_NN.json 与 $WORK/review_notes.json —— 格式见 SKILL.md 第 3 节

# ④ 校验、回扫、重建、汇总
python3 "$SKILL_DIR/scripts/build_result.py" --work-dir $WORK --out-dir $OUT --input-dir /input \
        --terms $WORK/terminology.csv [--genre journal] [--sections "..."]
```

Agent 触发方式：用户提出“润色/改稿/校对/统一术语/调整学术语气”并给出文本 → 加载本 Skill；纯内容问答 → 不加载、不改写。

## 4. 输入与输出

**输入**：`case.json`（含 `case_id`、可选 `output_contract`）、`task.md`、原稿文件。原稿按行处理：标题、表格、代码块、公式块、TeX 命令行为受保护行，只读不改。

**输出（`/app/output`）**

| 文件 | 内容 |
|-|-|
| `result.json` | `case_id`、`status`（success/partial/failed）、输入标识与 sha256、主结果、逐条 `change_records`、`summary`、`coverage`、守恒校验、术语回扫、`human_confirm_items`、`gaps`、`anomalies`、`uncertainty`、`output_contract_fields` |
| `revised.<原扩展名>` | 改后全文，可编辑 |
| `original_vs_revised.md` | 逐句原文/改文/类型/理由/校验标记 |
| `change_log.json` / `.md` | 机器可读 / 可读版台账 |
| `terminology.csv` | 实际使用的术语表 |
| `conservation_check.json` / `term_scan.json` | 校验明细 |
| `review_notes.json` | 逐段审阅结论（未改段落也有记录） |

**status 规则**：无未确认高风险项且逐段处理完成 → `success`；有未确认高风险项、未审阅段落、材料缺口或新引入的术语问题 → `partial`；没有原稿或无任何有效输出 → `failed`。

## 5. 关键方法

- **句级最小编辑**：以稳定句号 `Sxxxx` 为单位，禁止整段重写；`rewrite_ratio > 0.6` 自动标记 `extensive_rewrite`。
- **台账即改稿**：`build_result.py` 用原文 + 台账重建改稿，`original` 与原句不符的记录被丢弃并记入 `anomalies`。
- **语义守恒校验**：逐条记录与全文两级检查；`high` 标记未确认即进入 `must_fix`。有依据的有意修改用 `override` 声明，转为“待人工确认”而不是被静默放过。
- **术语表驱动回扫**：区分 `introduced`（润色新引入）与 `pre_existing_unresolved`（原文既有），术语表冲突交人工。
- **逐段覆盖证据**：未修改段落需在 `review_notes.json` 给出审阅结论，否则计入 `not_reviewed`。
- **先落盘再完善**：第一次运行即产出诚实结果，随后按 `must_fix` 迭代。

## 6. 适用场景与限制

适用：中/英学术文本的句级润色与校对；Markdown、纯文本、LaTeX 段落；期刊论文、学位论文章节、基金申请书、审稿回复、英文摘要。
限制：不做事实核查、不补写缺失内容、不整段重写、不调整章节结构；中英日混排中非中英句子保持原样；超长文本按任务指定章节优先，未处理部分写入 `gaps`。Office 产物需环境内工具转换，没有工具时如实报告。

## 7. 失败处理

| 现象 | 处理 |
|-|-|
| `plan.json missing` | 先运行 `prepare_input.py` |
| `source sha256 differs` | 原稿在切块后被改动；重新运行 ① 并重写台账 |
| `original_mismatch` 记录被丢弃 | 记录的 `original` 与该句号原句不一致；按块文件原句重写记录 |
| 脚本异常 | 保留已生成产物，`anomalies` 记录错误原文，状态 partial/failed |

## 8. 自查

```bash
python3 tests/run_example.py            # 英/中示例端到端；应全部 ok
```

自查覆盖：分句正确性、被删限定词/引用/否定范围被拦截、已确认的有意修改不进入 `must_fix`、改稿由台账重建、受保护表格未动、数字与单位守恒、术语变体回扫、`output_contract` 字段映射、篡改 `original` 的记录被丢弃。

## 9. 版本与维护

- 版本：1.0.0；运行环境 Python 3.8+（stdlib only）。
- 守恒词表位于 `scripts/conservation_check.py` 的 `LEX`；新增学科术语时同步更新 `references/semantics-guard.md` 并重跑自查。
- 术语表为独立 CSV，可按学科维护多份；格式见 `references/term-governance.md`。
