import test from 'node:test'
import assert from 'node:assert/strict'
import {diffLines,tokenize} from './code.ts'
import {phaseStates,outcomes} from './runSummary.ts'
import type {Evidence} from '../services/backendClient.ts'
import {toneOf} from './status.ts'
import {parseRoute,routeOf} from './route.ts'

test('status colours keep every outcome distinct and never turn skips or errors into success', () => {
  for (const v of ['passed', 'supported', 'completed']) assert.equal(toneOf(v), 'good')
  for (const v of ['failed', 'error', 'contradicted_under_tested_conditions']) assert.equal(toneOf(v), 'bad')
  for (const v of ['partial', 'partially_supported', 'inconclusive']) assert.equal(toneOf(v), 'warn')
  for (const v of ['skipped', 'cancelled', 'not_tested']) assert.equal(toneOf(v), 'off')
  assert.equal(toneOf('running'), 'info')
  assert.equal(toneOf('something_new'), 'plain')
})

test('routes survive a refresh and reject unknown screens', () => {
  assert.deepEqual(parseRoute(routeOf('workbench', 'run-abc')), {tab: 'workbench', id: 'run-abc'})
  assert.deepEqual(parseRoute('#/launchpad'), {tab: 'launchpad', id: ''})
  assert.equal(parseRoute('#/admin/run-1'), null)
  assert.equal(parseRoute(''), null)
  assert.equal(parseRoute('#/workbench/%E0%A4%A'), null) // malformed escape must not throw
  assert.equal(parseRoute(routeOf('lab-bench', 'a b/c'))?.id, 'a b/c')
})

test('tokenizer round-trips source exactly and classifies Python syntax', () => {
  const src = 'def f(x, y=1e-8):\n    """doc\n    string"""\n    return x  # note\n'
  const lines = tokenize(src)
  assert.equal(lines.map(l => l.map(t => t.text).join('')).join('\n'), src)
  const flat = lines.flat()
  assert.equal(flat.find(t => t.text === 'def')?.kind, 'keyword')
  assert.equal(flat.find(t => t.text === 'f')?.kind, 'def')
  assert.equal(flat.find(t => t.text === '1e-8')?.kind, 'number')
  assert.equal(flat.find(t => t.text.startsWith('# note'))?.kind, 'comment')
  assert.ok(flat.some(t => t.kind === 'string' && t.text.includes('doc')))
})

test('tokenizer treats markup in source as plain text (it only ever returns text)', () => {
  const evil = 'x = "<img src=x onerror=alert(1)>"  # <script>alert(1)</script>'
  const text = tokenize(evil).flat().map(t => t.text).join('')
  assert.equal(text, evil)
})

test('line diff reports exactly the changed lines', () => {
  const before = 'a\nb\nc\nd'
  const after = 'a\nB\nc\nd\ne'
  const rows = diffLines(before, after)
  assert.deepEqual(rows.filter(r => r.kind === 'del').map(r => r.text), ['b'])
  assert.deepEqual(rows.filter(r => r.kind === 'add').map(r => r.text), ['B', 'e'])
  assert.equal(rows.filter(r => r.kind === 'same').length, 3)
  assert.ok(diffLines('same', 'same').every(r => r.kind === 'same'))
})

test('oversized diffs degrade safely instead of freezing the page', () => {
  const big = Array.from({length: 3000}, (_, i) => 'line ' + i).join('\n')
  const rows = diffLines(big, big + '\nextra', 1500)
  assert.equal(rows.filter(r => r.kind === 'del').length, 3000)
  assert.equal(rows.filter(r => r.kind === 'add').length, 3001)
})

test('run tracker respects repair loops, optional phases and stopped runs',()=>{
  const events=['extracting','testing','debugging','verifying'].map(stage=>({stage}))
  const states=phaseStates({stage:'debugging',status:'running'},events)
  assert.deepEqual(states.filter(p=>p.state==='current').map(p=>p.label),['Test & repair'])
  assert.equal(states.find(p=>p.label==='Experiment')?.state,'pending')
  assert.equal(states[0].state,'visited')
  assert.ok(phaseStates({stage:'testing',status:'failed'},events).every(p=>p.state!=='current'))
})

test('run totals distinguish no tests executed, partial claims and skipped experiments',()=>{
  const data={claims:[{verdict:'supported'},{verdict:'partially_supported'}],
    tests:[{status:'skipped'},{status:'error'}],experiments:[{status:'skipped'}]} as Evidence
  assert.deepEqual(outcomes(data),{supported:1,passed:0,executed:0,skipped:1,errors:1,completed:0})
  assert.equal(outcomes({...data,tests:[{status:'failed'},{status:'passed'}] as Evidence['tests']}).executed,2)
})
