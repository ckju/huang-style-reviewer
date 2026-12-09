# 输出契约

## 1. `01-initial.json` 字段

| 字段 | 类型 | 约束 |
|---|---|---|
| `paper_id` | string | 与 `reviews/<paper-id>/` 一致，建议 `<第一作者拼音首字母>-<年>-<短题>` |
| `domain_gate.in_domain` | boolean | false 时其余 finding 必须为空数组，verdict 固定 `out-of-domain` |
| `domain_gate.evidence` | string | 命中的主题词 + 稿件中的实际研究对象，一句话 |
| `problem_restatement` | string | 一句话复述"消除哪个误差源/突破哪个作业限制/服务哪个场景"；复述不出就写 `无法复述` |
| `findings[]` | array | 可为空（仅当各项均通过且列出通过证据时） |
| `verdict` | enum | `accept` / `minor` / `major` / `reject` / `out-of-domain` |
| `verdict_basis` | string | 必须引用 findings 的定位，如"式(7)无改化项量级、§4 仅仿真无实测，两条 blocking" |

### findings 元素

| 字段 | 约束 |
|---|---|
| `locator` | 必填。`§x.y` / `式(n)` / `表n` / `图n` / `p.n` / `摘要` / `结论` 之一，可组合（`§4.2 表5`） |
| `type` | 必填，取 `dimensions.md` 的枚举值，不得自造 |
| `judgment` | 具体判断，一句话，陈述"缺什么"，不写"建议" |
| `evidence` | 稿件中的实际内容（可短引原文 ≤30 字）或"全文未见" + 检索过的位置 |
| `required_fix` | 写清补什么数值/哪一层检验/哪一环，带改写骨架 |
| `severity` | `blocking` / `major` / `minor` |

## 2. locator 语法

- 节：`§3.2`（正文用"3.2"就用"3.2"，与稿件编号一致，不要自行重排）
- 式：`式(7)`；式中某符号：`式(7) 右端第二项`
- 图表：`表4`、`图5(b)`
- 页/段：`p.12 第2段`（仅在稿本有页码时用；PDF 页码与刊物页码不同时注明 `PDF p.12`）
- 摘要/结论：`摘要`、`结论第1段`

**合法性检查**：`locator` 为空、为"全文"、为"多处"，均视为无效输出。

## 3. verdict 分级定义

| 值 | 含义 | 强制条件 |
|---|---|---|
| `out-of-domain` | 领域外 | `domain_gate.in_domain=false` |
| `reject` | 缺口无法通过修改弥补（问题不成立/模型路线错误） | ≥1 条 D1 或 ≥2 条 D2 blocking |
| `major` | 需大修补数据/补推导/补检验 | ≥1 条 blocking，且存在可执行的补齐路径 |
| `minor` | 只需补统计量、补边界表述、改措辞 | 无 blocking，仅 major/minor |
| `accept` | 全部通过 | findings 全为 minor 或空，且每条"通过"有 locator 证据 |

**一致性规则**：存在 blocking 而 verdict 为 accept/minor，是硬错误。
`verdict_basis` 与 findings 不一致，同样无效。

## 4. 禁用词表（脚本会自动统计出现次数）

```
进一步完善   创新性尚可   有所提高   效果较好   显著提升   大幅改善
具有一定的理论意义   具有一定的工程价值   值得进一步研究   建议补充相关文献
总体较好   工作量饱满   思路清晰   有一定新意
```

允许的替代方向见 `phrasebook.md`。禁用词计数 `banned_hits` 是回测的量化指标之一，
不是文风偏好——这些词的功能是**替代判断**，一出现就意味着该处没有判断。

## 5. `03-final.json` 字段

| 字段 | 约束 |
|---|---|
| `verdict` | 同上，可相对初审调整（调整必须说明是哪些 finding 被闭合） |
| `closed[]` | `{finding_index, evidence_in_response}`：作者回复中的具体位置 + 补了哪个数 |
| `still_open[]` | `{finding_index, why}`：为何未闭合（"仅承诺补充""换了数据集""答非所问"） |
| `summary_judgment` | 一句范式总结，形如"改化思路成立，检验链仅单层，不满足工程可用性判据" |

第二轮（作者回复）必须是**新文件** `02-response.md`，开头标注来源：`人工输入` 或 `模型模拟`。
模型模拟的回复不得与真实回复混用——回测里两者要分开统计。
