# 语义守恒规则（semantics guard）

润色的底线是“没改坏”：作者主张的强度、范围、条件和指向不能变。本文件说明脚本 `conservation_check.py` 检查什么、各标记的含义与处置方式。

## 1. 受保护片段（原样保留）

| 片段 | 识别方式 | 改动后果 |
|-|-|-|
| 数字 | 所有数值 token（含千分位、小数、科学计数） | `number_changed`（high） |
| 数值+单位 | `32 ms`、`1435 mm`、`31.2 FPS`、`5毫米` | `unit_changed`（high） |
| 引用 | `[12]`、`[3], [4]`、`(Smith et al., 2020)`、`\cite{key}` | `citation_changed`（high） |
| 图表/公式/章节指向 | `Fig. 3`、`Figure 2`、`图 2`、`Table S1`、`Eq. (4)`、`第 3 节`、`\ref{}` | `reference_changed`（high）；只改写法不改编号 → `reference_form_changed`（low） |
| 公式与符号 | `$...$`、`\(...\)`、`\[...\]`、equation 环境 | `math_changed`（high） |
| URL / DOI / 代码 | 作为不可编辑片段保留 | 出现在 `original_mismatch` 时整条记录被丢弃 |

## 2. 断言强度（hedging）三层词表

| 层级 | 英文 | 中文 | 变化方向 | 标记 |
|-|-|-|-|-|
| 弱限定 / 情态 | may, might, could, can, possibly, appear, seem, suggest, imply, likely, generally, often, tend to | 可能、或许、似乎、初步、提示、暗示、往往、通常、有助于 | 减少 | `hedge_removed`（high） |
| | | | 增加 | `hedge_added`（medium） |
| 近似词 | about, around, roughly, approximately, nearly, on the order of | 约（后接数字）、大约、约为、左右 | 任何变化 | `approximator_changed`（medium） |
| 中等断言动词 | show, indicate, reveal, report, observe, find, achieve, validate | 表明、显示、说明、发现、观察到 | 与强动词联动判断 | `claim_strength_changed` |
| 强断言动词 | prove, confirm, verify, establish, demonstrate | 证明、证实、确证 | 增加 | `claim_strengthened`（high） |
| | | | 减少 | `claim_weakened`（high） |
| 增强词 | significantly, dramatically, greatly, highly, extremely, completely, entirely, fully, always, never, obviously, undoubtedly, very | 显著、大大、大幅、极大、高度、完全、彻底、始终、从不、所有、全部、均、显然、无疑、非常 | 增加 | `booster_added`（medium） |
| | | | 减少 | `booster_removed`（low，通常是正确修改） |

注意：`significantly` 既可能是统计显著性也可能是修辞；脚本只报告计数变化，由修改者在 `reason` 中说明是哪一种。

## 3. 否定、因果、量词、相关

| 维度 | 英文线索 | 中文线索 | 标记 |
|-|-|-|-|
| 否定范围 | not, no, non-, un-, cannot, never, without, neither, nor, unable, fail to, lack | 不、未、无、非、没有、无法、不能、并非 | `negation_changed`（high） |
| 因果连接 | because, therefore, thus, hence, consequently, lead to, cause, due to, result in, attribute to | 因为、由于、因此、因而、故、导致、造成、引起、归因于、所以、从而 | 增加 `causality_added`（medium）；减少 `causality_removed`（low） |
| 全称/量词 | all, every, each, most, many, some, few, several, majority, both, half | 所有、每个、各自、各种、大多数、多数、部分、少数、全部、一半、两者 | `quantifier_changed`（medium） |
| 相关表述 | correlate, associated with, related to, relationship | 相关、关联 | `correlation_wording_changed`（low） |

常见“相关性→因果”漂移：`X was associated with Y` → `X caused Y`；`与 X 相关` → `导致 X`。脚本会同时报 `causality_added` 与 `correlation_wording_changed`。

## 4. 最小编辑度量

`rewrite_ratio` = Levenshtein 距离 ÷ 较长句长度。> 0.6 报 `extensive_rewrite`（medium）：这说明是重写而不是润色，应拆成多条更小的修改或回退。

## 5. 标记处置规则

1. `high` 且未确认 → 进入 `must_fix`，结果状态降为 `partial`。两种出路：
   - 误改：改回原文（删记录或修正 `revised`）；
   - 有意且有依据：记录加 `"override": "<依据>"`，标记变为 `acknowledged`，进入 `human_confirm_items`，仍需作者确认。
2. `medium` → 检查是否属于标签声明的修改类型；不是则回退。
3. `low` → 记录在台账中即可。
4. 禁止：修改脚本词表以消除告警、手写 `result.json`、把 `original` 改成与原文不一致的文本（会被 `original_mismatch` 丢弃）。

## 6. 词表维护

词表在 `scripts/conservation_check.py` 的 `LEX` 字典。新增学科术语（例如医学的 `may be associated with`、材料学的 `significantly enhances`）时：
- 只加“会改变断言强度”的词，不加中性动词；
- 英文用词干 + 后缀正则（`suggest(?:s|ed|ing)?`），避免匹配 `suggestion`；
- 中文注意排除复合词（“不同”“不仅”不是否定）；
- 修改后运行 `python tests/run_example.py`，确保示例拦截项仍被检出。

## 7. 示例（标注为示例）

| 原文 | 改文 | 标记 | 处置 |
|-|-|-|-|
| The results **prove** that the method improves accuracy. | The results **show** that … | `claim_weakened` | 若摘要仅有单组实验，override 写明“按证据强度校正”，并请作者确认 |
| This **may** reduce latency. | This reduces latency. | `hedge_removed` | 回退；或作者确认有数据支持 |
| The method is **not** sensitive to noise. | The method is sensitive to noise. | `negation_changed` | 回退 |
| Accuracy improved **from 85.3% to 91.2%** [12]. | … from 85.3% to 91.2% [13]. | `citation_changed` | 回退 |
| … **as shown in Fig. 3**. | … as shown in Fig. 4. | `reference_changed` | 回退 |
| We propose a **very novel** framework. | We propose a novel framework. | `booster_removed` | 保留（正确的去宣传化） |
