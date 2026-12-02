# 最小调用示例（示意，非正式案例结果）

本目录的输入、台账与输出均为**示例**，用于说明接口与完整流程；不代表平台固定案例的内容或成绩。

## 输入

- `sample_en.md` / `sample_zh.md`：待润色片段（含故意保留的语法错误、绝对化表述、术语变体）。
- `terminology.csv`：术语表示例（LiDAR / 伪点云 / Metric3D）。
- `edits_example_en.json` / `edits_example_zh.json`：模型写出的台账示例。其中故意包含两类问题用于演示校验：
  - 英文 `S0004` 删掉了限定词 *may*、`S0007` 丢了引用 `[4]` —— 应被拦截；
  - 中英文各有一条“有意的断言强度校正”并带 `override` —— 应进入待人工确认而非 must_fix。
- `review_notes_example.json`：未修改段落的审阅结论。

## 调用

```bash
SKILL_DIR=$(cd "$(dirname "$0")/.." && pwd)
python3 "$SKILL_DIR/tests/run_example.py" --keep /tmp/polish-example
```

或按 README 第 3 节手动执行四步。

## 示意输出（节选，来自示例运行）

```
status: partial                      (英文示例：2 条未确认高风险项)
must_fix:
  - S0004  hedge_removed      weak hedge / modal count 1 -> 0
  - S0007  citation_changed   missing=['[4]'] added=[]
human_confirm_items: 3
term_introduced: []
```

```
status: success                      (中文示例：高风险项均带 override，进入待确认)
human_confirm_items:
  - S0002  claim_weakened   有意的断言强度校正：单一自建数据集
  - S0003  negation_changed “完全不受”与正文冲突，改为限定表述并请作者确认
```

对应 `original_vs_revised.md` 中的一条记录（示例）：

```
### S0007 ｜ word_choice ｜ 第 7 行 ｜ 风险：high
- 原文：Recent works [3], [4] show that vision transformers can improve the accuracy, but they need large memory.
- 改文：Recent works [3] show that vision transformers can improve the accuracy, but they require large memory.
- 理由：need→require 更书面（示例中故意丢失 [4] 以演示引用守恒拦截）。
- 校验：citation_changed（high）
```

处置：把 `S0007` 的 `revised` 改回含 `[3], [4]`，重跑 `build_result.py`，该记录变为 `low` 风险，`status` 变为 `success`。
