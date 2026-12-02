# 文体与语域规则（style guide）

润色的“说得像”取决于目标文体。先判定文体（task.md 指定 > 原文自身特征 > 默认期刊正文），再只应用该文体的规则。所有规则都服从最小编辑：规则用于判断“这处必须改”，不用于“顺手美化”。

## 0. 文体判定线索

| 文体 | 线索 | 默认语气 |
|-|-|-|
| journal（期刊论文） | IMRaD 结构、Abstract/Introduction/Methods | 客观、精确、过去时叙述实验、现在时陈述事实 |
| thesis（学位论文） | “本文/本章/第 N 章”、文献综述章节 | 可稍详尽，但保持正式；“本文”为主语 |
| grant（基金申请书） | “拟解决的关键科学问题”“研究基础”“预期成果” | 有说服力但不夸大；可行性与创新性并重；避免 "will definitely" |
| rebuttal（审稿回复） | “Reviewer #1 Comment / Response” | 礼貌、直接、逐点回应；感谢+回应+修改位置 |
| abstract（英文摘要） | 单段、150–300 词、无引用或极少引用 | 独立可读；目的-方法-结果-结论；数字必须与正文一致 |

## 1. 通用规则（所有文体）

1. 去口语化：a lot of / kind of / stuff / get（→obtain）；中文“然后”“这样的话”“挺好的”→“随后”“因此”“良好”。
2. 去宣传化：very novel / state-of-the-art（无对比依据时）/ revolutionary；中文“填补空白”“国际领先”（无证据时）→ 删除或改为可核验表述。
3. 去绝对化（须标 `hedge_guard`）：always / never / completely / fully / all；中文“完全”“始终”“所有”“均”。有数据支持则保留。
4. 人称统一：英文 we / our 或被动，一篇内一致；中文“本文/本研究”与“我们”不混用（学位论文常用“本文”）。
5. 时态：方法与结果用过去时；普适事实与本文贡献用现在时；摘要中结论用现在时。
6. 不逐词替换同义词来“避免重复”：术语必须重复；只有非术语的普通词才可替换，且意义完全一致。
7. 连接词不堆叠：Notably / Moreover / Furthermore 连续出现时只删多余的，不改逻辑关系（删除后须确认不改变因果/转折）。
8. 不改动句子的信息重心（主语）除非原句主语是弱形式（There is/There are 且可无损转换）。

## 2. 英文摘要（abstract）专项

- 不引入正文没有的数字；不删正文也有的限定词。
- 避免 "This paper is organized as follows" 之外的元话语。
- 缩写首次出现写全称（术语表有 `long_en` 时按表）。
- 结果句优先“指标 + 数值 + 对比对象”，不改为 "significantly better" 之类无数据的评价。

## 3. 基金申请书（grant）专项

- 科学问题句要具体，不用 "We will study some problems in X"；改写时不得替换研究对象。
- “预期”类表述保留预期语气（expected to / 有望），不得改成已完成（we have proven）。
- 可行性表述以已有数据为基础；不得新增 "preliminary data show" 等材料外内容。

## 4. 审稿回复（rebuttal）专项

- 保留逐点结构；不合并审稿人意见。
- 回应语气：Thank the reviewer → We have revised → Location of change。不得把审稿人的批评改写为中性。
- 引用修改位置（Page/Line/Section）属受保护指向，不得改。

## 5. 中译英直译腔（常见模式 → 处理）

| 直译腔 | 处理 | 标签 |
|-|-|-|
| The experiment proves that … （单一实验） | shows / indicates | `hedge_guard` |
| It can be seen that / As we all know | 删元话语，直接陈述 | `redundancy` |
| make a comparison of / conduct research on | compare / study | `redundancy` |
| 名词化堆叠：the implementation of the optimization of | restructure，保留全部修饰关系 | `redundancy` |
| 主语过长（中文话题句直译） | 把核心主语前移，修饰成分后置为从句 | `word_choice`（+`register_tone`） |
| 连接词滥用：Besides / What's more / On the other hand（无对比） | 删或改为正确逻辑词 | `redundancy` |
| 中式量词：a lot of researches → extensive research | 固定搭配 | `word_choice` |
| 被动堆叠：It is found by us that → We find that | 改为主动，不改断言强度 | `register_tone` |

## 6. 中文学术写作常见问题

| 问题 | 处理 | 标签 |
|-|-|-|
| “然后”“接着”“这样的话” | “随后”“继而”“因此” | `register_tone` |
| “我们觉得/我们认为” 在正文 | “本文认为”（有论证时）或删除 | `register_tone` |
| “大大的提升了” | “显著提升”（有统计检验）或“明显提升” | `grammar` / `register_tone` |
| 口语量词：“一些”“很多东西” | “若干”“大量”（保留原量级） | `word_choice` |
| 英文与中文标点混用 | 统一为中文全角标点 | `punctuation` |
| 长句（> 80 字）多动词并列 | 按逻辑切分，补“其中”“该”等指代 | `sentence_split` |
| “证明了” 用于单一实验 | “表明” | `hedge_guard` |

## 7. 英文常见硬错误速查

| 错误 | 示例 | 修正 |
|-|-|-|
| 主谓一致 | the method improve → improves | `grammar` |
| 冠词 | propose lightweight network → a lightweight network | `grammar` |
| 可数/不可数 | equipments, informations, researches → equipment, information, research | `grammar` |
| 悬垂修饰 | Using deep learning, the errors were reduced → Using deep learning, we reduced the errors | `grammar` |
| 时态 | In this paper, we proposed → propose | `grammar` |
| 介词搭配 | depend of → depend on; capable of → capable of（不是 capable to） | `word_choice` |
| 比较对象不对等 | higher than the baseline method's accuracy → higher than that of the baseline | `grammar` |
| 句首缩写 | Fig. 3 shows → Figure 3 shows（期刊要求时） | `format` |
