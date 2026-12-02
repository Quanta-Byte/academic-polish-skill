# 术语治理（term governance）

目标：同一概念全篇一种写法；中英双语对齐；缩写首现规范；跨章节不漂移。脚本 `term_scan.py` 按术语表回扫全文，并把问题分为“原文既有、尚未解决”和“润色新引入”。

## 1. 术语表格式（UTF-8 CSV，`terminology.csv`）

```
concept,canonical_zh,canonical_en,variants_zh,variants_en,abbr,long_en,note
lidar,激光雷达,LiDAR,,LIDAR|lidar|Lidar,,light detection and ranging,英文首现写 light detection and ranging (LiDAR)
pseudo point cloud,伪点云,pseudo point cloud,虚拟点云,pseudo-point cloud|virtual point cloud,,,中英对齐条目
monocular depth estimation,单目深度估计,monocular depth estimation,,monocular depth estimation (MDE),MDE,monocular depth estimation,首现后统一 MDE
```

| 列 | 必填 | 说明 |
|-|-|-|
| `concept` | 建议 | 概念标识（可中文可英文），用于同一概念的中英两行关联 |
| `canonical_zh` | 中文文本必填 | 中文规范形 |
| `canonical_en` | 英文文本必填 | 英文规范形；大小写与连字符按规范形 |
| `variants_zh` / `variants_en` | 否 | 需要被替换的非规范写法，用 `|` 分隔 |
| `abbr` | 否 | 规范缩写；给出后脚本检查首现定义 |
| `long_en` | 否 | 英文全称；与 `abbr` 搭配检查 `long (ABBR)` 首现 |
| `note` | 否 | 来源/规则说明 |

变体为空时仍可用 `canonical` 做大小写回扫：规范形含内部大写（LiDAR、OpenCV）时，任何大小写不同的出现都会报 `case_mismatch`；规范形全小写时，句首大写 tolerated。

## 2. 建表流程

1. 任务给了术语表：原样使用（`work/terminology.csv`），只能追加行，不能改规范形。
2. 没给术语表：先跑候选抽取
   `python3 term_scan.py --text <原稿> --build --out work/term_candidates.csv`
   候选来源：`Long Form (ABBR)` 定义句、出现 ≥2 次且未定义的缩写、连字符不一致（real-time / real time）、大小写漂移（LiDAR / Lidar / lidar）。
3. 逐条确认候选，补充中英对应行，写入 `work/terminology.csv`。规范形选择优先级：任务指定 > 原文多数派 > 领域惯例（如 LiDAR、GPU、mAP）。
4. 同义混用（如“伪点云/虚拟点云”）需要人工判断是否同一概念；确认后再加为 `variants_zh`，不得仅凭字面相似合并。

## 3. 缩写首现规则

- 英文：首次出现 `long form (ABBR)`，此后统一 `ABBR`；全称在定义后再出现 → `long_form_after_definition`（low，新章节开头可例外）。
- 中文：首次出现 `中文全称（ABBR）`，此后可用 `ABBR`；中英混排时以术语表 `canonical_zh` 为准。
- 缩写未定义即使用 → `abbr_undefined_at_first_use`（medium）。
- 重复定义 → `abbr_redefined`（low）。
- 摘要与正文通常分别计首现；若期刊无要求，正文首次出现再定义一次是可接受的（可在 `review_notes` 说明）。

## 4. 扫描输出与分类

| 字段 | 含义 | 处置 |
|-|-|-|
| `introduced` | 润色后新出现的变体/大小写问题 | 必须修正记录或 override |
| `pre_existing_unresolved` | 原文就有、润色未解决的变体 | 若任务要求统一术语，应修正；否则写入 `gaps` 说明 |
| `table_conflicts` | 同一缩写/全称对应多个规范形 | 不裁决，进入 `human_confirm_items` |
| `heuristics` | 无术语表时的启发式漂移线索 | 供建表参考 |

## 5. 跨学科复用

- 术语表是纯 CSV，可按学科维护多份（如 `terms_cv.csv`、`terms_medicine.csv`），调用时 `--terms` 指定。
- 规范形来源建议写入 `note`（期刊风格指南、ISO 标准、领域综述），便于复核。
- 词表（守恒校验）与术语表分离：前者是“强度/逻辑”词，后者是“概念”词；不要把术语加进 `LEX`。
