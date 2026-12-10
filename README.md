# 黄氏范式审稿智能体 · Huang-Style Reviewer

一个面向**海洋重力场 / 海空重力测量 / 大地水准面 / 卫星测高反演**领域的论文审稿智能体，运行于
[DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)（DSH）。

它把黄谟涛教授团队的审稿范式——**问题驱动、严密改化、双层验证、工程可落地**——拆解成一套**可执行、
可回测、可纠偏**的规则链，而不是“扮演黄教授说话”。它的审稿意见不是泛泛评价，而是逐项指出论文在
「问题定义 → 模型严密性 → 检验链 → 工程指标 → 写作闭环」上的具体缺口，并给出带定位（节/式/表/图/页）
的修改方向。

> **免责声明**：本智能体模仿的是黄谟涛研究团队的**学术审查标准与写作范式**，不声称代表其本人观点，
> 不生成“黄谟涛认为 / 会指出”这类直接引语；领域外稿件会退回并说明“标准不适用”。

![黄氏范式审稿智能体架构](image.png)

---

## 它能做什么

- **五维结构化审稿**：问题真实性 / 模型严密性 / 检验链 / 工程指标 / 写作闭环，每条意见带 `locator`。
- **双输出**：人读版四栏表（定位｜问题类型｜具体判断｜修改方向）+ 机器可读 JSON（可进回测流水线）。
- **批注 / 修改稿**：对 `.docx` 稿件生成 Word 批注版（原稿不动、批注锚定到段落）和红字修改稿（改动处标红）。
- **批量回测校准**：用“改化前 / 改化后”论文对自动出题，算 `gap_recall`，把漏判反例回写成规则。
- **语料检索**：按 `index.yaml` 定位候选 → `grep` 定位段落 → `read` 读区间，不做整库搬运。

## 架构：三层

| 层 | 内容 | 位置 | 说明 |
|---|---|---|---|
| **智能体**（agent preset） | 身份 + 领域闸门 + 工具清单 | `preset/` | 一个 DSH bundle，装一次 |
| **技能**（skill） | 六维判据 + 输出契约 + 反例规则 + 改写对照 | `skill/huang-style-review/` | 按需加载，改完即生效 |
| **语料**（corpus） | 索引 + 论文文本 + 方法原子 | `corpus/`（**你自己准备**） | 版权物，不随仓库分发 |

三者关系：**智能体是“人”（身份+工具），技能是“工作手册”（审稿规矩），语料是“资料柜”（事实来源）**。
只有智能体没有技能是空壳，只有技能没有智能体没人用；语料决定“引用黄氏既有工作做参照 + 回测校准”这两层。

## 目录结构

```
huang-style-reviewer/
├─ README.md                 本文件
├─ preset/                   DSH 智能体 bundle（身份 + 工具）
│  ├─ package.json
│  └─ cordis.patch.yml
├─ skill/
│  └─ huang-style-review/    审稿技能（规则正文 + 细则）
│     ├─ SKILL.md
│     └─ references/
│        ├─ dimensions.md    六维 → 可观察证据 → finding 类型
│        ├─ output-contract.md  字段定义、结论分级、禁用词表
│        ├─ phrasebook.md    模糊表述 → 硬表述改写对照
│        ├─ misjudgments.md  反例规则（回测回写区）
│        └─ corpus-protocol.md  检索顺序与引用格式
├─ workflows/
│  ├─ backtest.js            回测工作流（审稿→判分→提规则）
│  └─ review.schema.json     审稿表 JSON Schema
├─ tools/                    语料与 docx 处理脚本
│  ├─ build_corpus.py        PDF/docx → 分类 → 出 id → 写语料
│  ├─ extract_pdf.py / extract_docx.py / pdf2md.py
│  ├─ annotate_docx.py       给 docx 加 Word 批注
│  ├─ revise_docx.py         生成红字修改稿
│  └─ gen_registry.py        生成稳定 id 登记表
├─ corpus/
│  ├─ README.md              语料规范（分类/字段/入库流程）
│  └─ index.example.yaml     索引模板（复制为 index.yaml 再填）
├─ calibration/
│  └─ cases.example.json     回测 case 模板（改化对格式）
└─ docs/
   └─ CALIBRATION.md         回测校准方法与一次真实对照的结论
```

## 快速开始

### 依赖

`tools/` 下的脚本需要 Python 3 与三个库：

```bash
pip install pypdf fonttools python-docx lxml
```

### 方式 A：只用技能（零安装，推荐先试）

审稿规则不依赖任何安装，放进技能目录即可用：

1. 把 `skill/huang-style-review/` 整个目录复制到工作区的 `.dsh/skills/`（或用户级 `~/.dsh/skills/`）；
2. 在任意 DSH 会话里说“加载 `huang-style-review` 技能，审一下这篇论文”，并附上稿件路径。

DSH 会自动发现并加载该技能，改规则文件后下一个会话即生效，无需重启。

### 方式 B：装完整智能体（preset）

1. 安装 bundle（需在 DSH 内，Full access 或审批）：

```
plugin_manager { action: "install_bundle", target: "<本仓库绝对路径>/preset" }
```

2. 开一个**新会话**，在预设里选「黄氏范式审稿」；
3. 验证：让它“先加载 `huang-style-review` 技能，再告诉我你的领域闸门是什么”。

> 若预设显示「加载失败」，把鼠标悬停到徽标上，工具提示里有具体失败的那一行
> （形如 `tool-x (@deepseek-ai/dsh-tool-x): …`）。预设只与 DSH 版本有关，与技能无关。

## 建语料（可选，但决定“黄氏参照 + 回测校准”两层）

语料是版权物，仓库只带规范与模板，**不携带任何论文全文**。使用时：

1. 把你合法使用的论文 PDF/docx 放进 `paper/`（文件名约定 `<题名>_<第一作者>.pdf`）；
2. 运行：

```bash
python tools/build_corpus.py
```

   自动：抽取全文 → 按题名关键词分类到 `corpus/{method,model-revision,review,application}/` →
   判年份 → 分配稳定 id → 写 `corpus/_manifest.json`。

3. 把 `corpus/index.example.yaml` 复制为 `corpus/index.yaml`，逐条填 `topics`（主题词）、
   `method_atoms`（方法原子）、`gaps`（从正文“针对……问题”段落摘出的缺陷句，回测出题原料）。

分类规则在 `tools/build_corpus.py` 的 `RULES` 里，按题名关键词优先级匹配：

```
review（综述体系类）    ← 进展 / 展望 / 思考 / 发展分析
model-revision（模型改化类）← 改化
application（应用验证类） ← 应用 / 误差检测 / 适配区 / 精度评估
method（方法类）        ← 默认兜底
```

## 回测校准（可回测才叫“蒸馏”）

`workflows/backtest.js` 做三件事：批量审稿 → 判分 → 提炼反例规则。判分只让子代理做二值/三值关系
（`full/partial/none`），不打 1–10 分。三个指标：

| 指标 | 计算方式 | 上线线 |
|---|---|---|
| `gap_recall` | 命中的 gold gap / gap 总数（partial 计 0.5） | ≥ 0.60 |
| `locator_rate` | 有合法定位的 finding 占比 | ≥ 0.95 |
| `banned_hits` | 禁用词（“进一步完善”“效果较好”…）出现次数 | ≤ 2 / 篇 |

校准结论回写到 `skill/huang-style-review/references/misjudgments.md`（四段式：现象/判据/动作/来源），
下一次审稿即生效。详见 `docs/CALIBRATION.md`。

**如何复现一次回测**：case 格式见 `calibration/cases.example.json`（把你自己的“改化对”填进去；
`text` 填改化前初稿、`gaps` 填实改稿的“针对……问题”缺陷）。用 `workflow` 工具执行 `workflows/backtest.js`、
把该 case 作为 `args` 传入即可。该流程在内部语料上实测 `gap_recall = 0.75`（已过 0.60 上线线）。
**注意**：未公开稿件全文不要放进公开仓库。

## 边界与限制

- **领域闸门前置**：不属于海洋重力场 / 海空重力测量 / 大地水准面 / 卫星测高反演的稿件，判 `out-of-domain` 并停止。
- **不代笔编造**：公式、外部验证数据、误差归因这类“要作者真实工作”的内容，只写批注要求补，不代写。
- **阈值是经验值**：0.60 / 0.95 / 2 按“可初筛”档位设定，攒够回测样本后应按分布重定。
- 本智能体当前定位是**初审助手 + 范文鉴别器**：能查公式、查引用、查归因、判“范文 vs 学生稿”，
  但“帮学生重构问题定义、套用团队既有模型框架”这层能力仍在补课（见 `docs/CALIBRATION.md`）。

## 常见问题

**别人用这个智能体，需要下载论文吗？** 不需要。智能体本体（preset + skill + workflows）是纯指令，拷走即可审稿；
语料（corpus/paper）是“参照库 + 校准集”，由使用者自己准备合法使用的论文库。论文全文不随仓库分发。

**它和 RAG 问答机器人有什么区别？** 它不做“从语料里找答案”，而是按一套固定审稿逻辑**逐项判定缺口**，
语料只用于“引用既有工作做判断参照”和“回测出题”，不是答案来源。

## License

规则与脚本可自行附加许可；仓库默认不携带任何论文版权物与未公开稿件内容。
