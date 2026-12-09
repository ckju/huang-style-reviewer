# 语料库规范

语料是审稿智能体的“资料柜”：审稿时引用黄氏既有工作做判断参照、回测时用作出题依据。**本目录只含规范与模板，不含任何论文全文**——论文由使用者按下面流程自行入库。

## 目录

| 目录 | 放什么 |
|---|---|
| `paper/` | 待入库的 PDF/docx（在仓库根目录，不在 corpus/ 内） |
| `method/` | 方法类（新方法/算法：误差分离、两步积分、格网插值、正则化延拓…） |
| `model-revision/` | 模型改化类（题名含“改化”：边值理论改化、延拓/垂向梯度/扰动重力改化） |
| `review/` | 综述体系类（进展/展望/体系构建） |
| `application/` | 应用验证类（实测数据处理与精度评估、误差检测、适配区划分） |

四个分类子目录由 `tools/build_corpus.py` 首次运行时自动创建，无需预建。

## 命名

`<id>.md`，`id` 格式 `HMT-<类别码><年>-<字母>`，由 `build_corpus.py` 自动分配并写入
`tools/id_registry.json`（题名 → id 登记表），**id 只增不改、永不漂移**。类别码：
`M`（method）、`MR`（model-revision）、`R`（review）、`A`（application）。

## 入库四件事

新增一篇 → 依次做四件，缺一件不算入库：

1. 把 PDF/docx 放进仓库根目录 `paper/`，文件名 `<题名>_<第一作者>.pdf|docx`；
2. `python tools/build_corpus.py`（自动抽取全文、分类、判年份、出 id）；
3. 在 `index.yaml` 追加条目（字段见下），填 `topics` / `method_atoms` / `gaps`；
4. 若它改化了库里已有某篇，在新旧两篇里互相登记 `revises` / `revised_by`——这是回测 ground truth 的来源。

## 索引字段（`index.yaml`）

| 字段 | 说明 | 必填 |
|---|---|---|
| `id` | 同文件名 | 是 |
| `title` / `year` / `class` | 元数据 | 是 |
| `text` | 相对路径 | 是 |
| `topics` | 3–6 个主题词（一级检索用） | 是 |
| `method_atoms` | 方法原子：`Stokes积分`、`移去恢复`、`交叉耦合改正`… | 是 |
| `revises` / `revised_by` | 改化关系双向登记 | 是（无则空数组） |
| `gaps` | 它自己承认的原方案缺陷，摘原文短句，每条带 `gap_id` | 回测前必填 |
| `review_value` | `high / medium / low` | 是 |
| `status` | `verified / unverified` | 是 |

`gaps` 写法（决定回测上限，务必写成可判定陈述）：

```yaml
gaps:
  - gap_id: G1
    statement: 积分核函数在球面存在奇异点引起外溢效应，超低空延拓结果不可控
    quote: 核函数奇异性的外溢效应      # 原文短句 ≤30 字
    status: candidate
```

## 检索协议（供智能体执行）

先读 `index.yaml` 定位候选 → `grep` 关键词定位到文件行 → `read` 该文件区间 40–80 行。禁止对整个语料
无差别 grep 后大段摘抄；查不到就写 `[未在库中]`，不凭印象编造文献。

## 版权

论文全文仅私域研究使用。本仓库 `.gitignore` 已忽略 `paper/` 与 `corpus/` 各分类目录、`index.yaml`、
`_manifest.json`、`id_registry.json`；只提交 `README.md` 与 `index.example.yaml` 模板。
