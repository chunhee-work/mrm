import test from 'node:test'
import assert from 'node:assert/strict'
import { reviewsOf, monthSpend, judgeGate, REVIEW_BOT } from './plan-review.mjs'

const c = (login, body, at = '2026-12-10T00:00:00Z') => ({ user: { login }, body, created_at: at })
const clean = (id, who = 'Grok') => `${who} plan review ${id}\n\nVerdict: ready to build`

test('a review counts only from the workflow or a trusted account', () => {
  const comments = [c('stranger', clean('GPR-7-1')), c('owner', clean('GPR-7-1')), c(REVIEW_BOT, clean('DPR-7-1', 'Dots'))]
  assert.equal(reviewsOf('grok', comments, 7).length, 0)
  assert.equal(reviewsOf('grok', comments, 7, [REVIEW_BOT, 'owner']).length, 1)
  assert.equal(reviewsOf('dots', comments, 7).length, 1)
  assert.equal(reviewsOf('grok', [c('stranger', clean('GPR-7-1'))], 7, [REVIEW_BOT, 'owner']).length, 0)
})

test('the gate goes green with the owner-posted Grok review and the bot-posted Dots review', () => {
  const pcfg = { reviewers: ['grok', 'dots'], trusted: ['owner'], maxRounds: 5, fixLabels: ['fix'] }
  const comments = [
    c('owner', clean('GPR-7-1'), '2026-12-10T00:00:00Z'),
    c(REVIEW_BOT, clean('DPR-7-1', 'Dots'), '2026-12-10T00:01:00Z'),
    c('owner', 'Reviews resolved', '2026-12-10T00:02:00Z'),
  ]
  assert.equal(judgeGate({ prBody: 'Plan: #7', prLabels: [], comments, issue: 7, pcfg }).green, true)
  const forged = [c('stranger', clean('GPR-7-1')), comments[1], comments[2]]
  assert.equal(judgeGate({ prBody: 'Plan: #7', prLabels: [], comments: forged, issue: 7, pcfg }).green, false)
})

test("a stranger's spend marker does not count", () => {
  const now = Date.parse('2026-12-18T00:00:00Z')
  const comments = [c('stranger', '<!-- plan-review:dots usd=20 -->'), c(REVIEW_BOT, '<!-- plan-review:dots usd=0.5 -->')]
  assert.equal(monthSpend(comments, now), 0.5)
})

test('the gate fails closed on a missing or mistyped switch, and only the word false turns it off', async () => {
  const { gateSwitch } = await import('./plan-review.mjs')
  const on = { enabled: true, gate: true }
  assert.equal(gateSwitch('true', on), 'on')
  assert.equal(gateSwitch('false', on), 'off')
  for (const v of [undefined, '', 'True', '1', 'yes']) assert.equal(gateSwitch(v, on), 'bad', String(v))
  assert.equal(gateSwitch(undefined, { enabled: true, gate: false }), 'off') // the config itself says no gate
})

test('«Plan: #N» must name an open issue that carries the plan label', () => {
  const pcfg = { reviewers: ['grok', 'dots'], trusted: ['owner'], maxRounds: 5, fixLabels: ['fix'], planLabel: 'plan' }
  const comments = [
    c('owner', clean('GPR-7-1'), '2026-12-10T00:00:00Z'),
    c(REVIEW_BOT, clean('DPR-7-1', 'Dots'), '2026-12-10T00:01:00Z'),
    c('owner', 'Reviews resolved', '2026-12-10T00:02:00Z'),
  ]
  const g = (planIssue) => judgeGate({ prBody: 'Plan: #7', prLabels: [], comments, pcfg, planIssue }).green
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }] }), true)
  assert.equal(g({ state: 'closed', labels: [{ name: 'plan' }] }), false) // an old plan, already built
  assert.equal(g({ state: 'open', labels: [{ name: 'bug' }] }), false)
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }], pull_request: {} }), false)
  assert.equal(g(null), false) // the issue could not be read
  // review r8: a plan edited after its reviews and resolve is not the reviewed plan; an edit read as false fails closed
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }], lastEditedAt: '2026-12-09T00:00:00Z' }), true)
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }], lastEditedAt: null }), true)
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }], lastEditedAt: '2026-12-10T00:03:00Z' }), false)
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }], lastEditedAt: '2026-12-10T00:00:30Z' }), false) // after Grok's review
  assert.equal(g({ state: 'open', labels: [{ name: 'plan' }], lastEditedAt: false }), false)
})
