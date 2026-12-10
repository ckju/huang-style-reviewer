// 回测工作流：审稿 → 判分 → 提规则
//
// 调用方式（由会话里的审稿 agent 用 workflow 工具执行，script 就是本文件正文）：
//   args = {
//     schema: <workflows/review.schema.json 的内容>,
//     banned: ["进一步完善", ...],                        // 可选，缺省用内置词表
//     cases: [{ id, paper_id, text, gaps: [{ gap_id, statement }] }]
//   }
//
// 返回 { summary, cases, proposed_rules }，由调用方写入 calibration/ 与 reviews/。
// 本脚本没有文件系统：所有输入走 args，所有产物由调用方落盘。

const schema = args && args.schema
const cases = (args && args.cases) || []
if (!schema) throw new Error('args.schema 缺失：把 workflows/review.schema.json 的内容传进来')
if (cases.length === 0) throw new Error('args.cases 为空')

const banned = (args && args.banned) || [
  '进一步完善', '创新性尚可', '有所提高', '效果较好', '显著提升', '大幅改善',
  '具有一定的理论意义', '具有一定的工程价值', '值得进一步研究', '建议补充相关文献',
  '总体较好', '工作量饱满', '思路清晰', '有一定新意',
]

const countHits = (blob) => banned.reduce((n, w) => n + blob.split(w).length - 1, 0)

const reviewPrompt = (c) => `先尝试加载技能 huang-style-review（若你可用 skill 工具），并按其中完整协议审稿；
若技能不可用，则按下述五步摘要审稿。你是一名海洋重力场/海空重力测量领域的审稿人，判断标准为：
问题驱动、严密改化、双层验证（内部检核 + 外部验证）、工程可落地。对下面这篇稿件按五步审查，只输出结构化结论。

审查顺序（不可调）：
P1 用一句话复述它消除哪个误差源/突破哪个作业限制/服务哪个保障场景；复述不出即 D1-问题不实。
P2 模型链：①推导起点 ②近似条件是否明示并给忽略量级 ③改化前后定量差。
P3 检验链：内部（标准场/仿真/交叉点）与外部（实测/独立数据）是否双层；样本量与 RMS/STD/系统偏差；是否同口径对比原方案。
P4 工程指标：精度是否绑定航速/滤波尺度/规范限差；算力与数据代价是否量化。
P5 写作：引言"需求→局限→方案"三环；结论是否给适用边界。

硬约束：
- 每条 finding 的 locator 必须是 §x.y / 式(n) / 表n / 图n / p.n / 摘要 / 结论 之一，写不出定位就不要写这条；
- 禁止"进一步完善""效果较好"这类无判断词；
- 有 blocking 时 verdict 不得为 accept/minor；
- 领域外（主体不是重力场/重力测量/水准面/测高反演）则 verdict=out-of-domain，findings 留空。

稿号：${c.paper_id}
稿件正文：
---
${c.text}
---`

const judgePrompt = (c, review) => `判断审稿意见是否命中已知缺陷。已知缺陷（gold gaps）：
${c.gaps.map((g) => `- ${g.gap_id}: ${g.statement}`).join('\n')}

审稿意见的 findings（下标从 0 开始）：
${(review.findings || []).map((f, i) => `[${i}] ${f.type} | ${f.locator} | ${f.judgment}`).join('\n') || '（无 findings）'}

对每个 gold gap 判定：是否有某条 finding 在实质上指出了同一个缺陷。
- full：同一缺陷，指向同一处/同一原因
- partial：指出了相关但更弱/更笼统的问题，实质覆盖一半
- none：没有，或只是措辞相近但指向别的缺陷
matched 必须是 "full"|"partial"|"none"；finding_index 填覆盖它的那条 finding 下标，没有则填 -1。`

const judgeSchema = {
  type: 'object',
  additionalProperties: false,
  required: ['hits'],
  properties: {
    hits: {
      type: 'array',
      items: {
        type: 'object',
        additionalProperties: false,
        required: ['gap_id', 'finding_index', 'matched'],
        properties: {
          gap_id: { type: 'string' },
          finding_index: { type: 'integer' },
          matched: { type: 'string', enum: ['full', 'partial', 'none'] },
        },
      },
    },
  },
}

phase('审稿')
const reviews = await parallel(
  cases.map((c) => async () => {
    const r = await agent(reviewPrompt(c), { schema, label: `review:${c.id}` })
    return r ? { ...r, _case: c.id } : null
  }),
)

phase('判分')
const scored = await parallel(
  cases.map((c, i) => async () => {
    const review = reviews[i]
    if (!review) return { id: c.id, error: '审稿子代理失败或返回非法 schema' }
    const blob = [
      review.problem_restatement,
      review.verdict_basis,
      ...(review.findings || []).map((f) => `${f.judgment} ${f.evidence} ${f.required_fix}`),
    ].join(' ')
    const findings = review.findings || []
    const locatorOk = findings.filter((f) => /^(§|式\(|表|图|p\.|摘要|结论)/.test(String(f.locator || '').trim()))
    const result = {
      id: c.id,
      verdict: review.verdict,
      finding_count: findings.length,
      banned_hits: countHits(blob),
      locator_rate: findings.length === 0 ? (review.verdict === 'out-of-domain' ? 1 : 0) : locatorOk.length / findings.length,
      blocking: findings.filter((f) => f.severity === 'blocking').length,
      recall: null,
      misses: [],
    }
    if (result.blocking > 0 && (review.verdict === 'accept' || review.verdict === 'minor')) {
      result.inconsistent_verdict = true
    }
    if (c.gaps && c.gaps.length > 0) {
      const j = await agent(judgePrompt(c, review), { schema: judgeSchema, label: `judge:${c.id}` })
      const hits = (j && j.hits) || []
      const score = hits.reduce((s, h) => s + (h.matched === 'full' ? 1 : h.matched === 'partial' ? 0.5 : 0), 0)
      result.recall = score / c.gaps.length
      result.misses = hits.filter((h) => h.matched !== 'full').map((h) => ({ gap_id: h.gap_id, matched: h.matched }))
    }
    return result
  }),
)

const ok = scored.filter((s) => s && !s.error)
const withRecall = ok.filter((s) => typeof s.recall === 'number')
const mean = (xs) => (xs.length === 0 ? null : xs.reduce((a, b) => a + b, 0) / xs.length)
const summary = {
  cases: ok.length,
  failed: scored.filter((s) => s && s.error).length,
  gap_recall: mean(withRecall.map((s) => s.recall)),
  locator_rate: mean(ok.map((s) => s.locator_rate)),
  banned_hits: ok.reduce((n, s) => n + s.banned_hits, 0),
  verdict_inconsistent: ok.filter((s) => s.inconsistent_verdict).length,
  pass: (mean(withRecall.map((s) => s.recall)) || 0) >= 0.6
    && (mean(ok.map((s) => s.locator_rate)) || 0) >= 0.95
    && ok.reduce((n, s) => n + s.banned_hits, 0) <= 2 * ok.length,
}

phase('提规则')
const failedCases = ok.filter((s) => (s.recall !== null && s.recall < 1) || s.banned_hits > 0 || s.locator_rate < 1)
let proposed_rules = ''
if (failedCases.length > 0) {
  const text = await agent(
    `以下是回测中未满分的 case（指标 + 未命中的 gold gap + 禁用词计数）：\n${JSON.stringify(failedCases, null, 2)}\n\n`
    + `请提炼 1–3 条反例规则，追加到审稿技能的 references/misjudgments.md。每条严格四段式：\n`
    + `- 现象：<一句话>\n  判据：<指向 D1–D6 的可观察证据>\n  动作：<必须改成什么 finding/severity/verdict>\n  来源：<case id + 未命中项>\n`
    + `只输出这些条目，不要解释，不要建议改别的文件。规则必须可触发、可判定，禁止"应更严谨"这类表述。`,
    { label: 'propose-rules' },
  )
  proposed_rules = text || ''
}

return { summary, cases: scored, proposed_rules }
