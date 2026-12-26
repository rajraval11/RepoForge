// Opens EVERY saved run on all four evidence screens in a real browser and fails on any crash, error banner or console error.
// Read-only: it never starts, cancels or resumes a run. Point it at a backend that serves the runs to inspect:
//   E2E_API=http://localhost:8001 npm run e2e:saved       (E2E_URL defaults to http://localhost:5173)
import {chromium} from 'playwright-core'
import {mkdirSync} from 'node:fs'
import {join, resolve} from 'node:path'
import {tmpdir} from 'node:os'

const URL_ = process.env.E2E_URL || 'http://localhost:5173'
const API_ORIGIN = process.env.E2E_API || 'http://localhost:8000'
const API = API_ORIGIN + '/api/v1'
const OUT = resolve(process.env.E2E_OUT || join(tmpdir(), 'rf-saved-shots'))
const LIMIT = Number(process.env.E2E_LIMIT || 40)
mkdirSync(OUT, {recursive: true})

const projects = await (await fetch(API + '/projects')).json()
const runs = []
for (const p of projects) for (const r of await (await fetch(`${API}/projects/${p.id}/runs`)).json()) runs.push(r)
runs.sort((a, b) => a.created_at.localeCompare(b.created_at))
console.log(`${runs.length} saved runs found; checking up to ${LIMIT}`)

const browser = await chromium.launch({channel: process.env.E2E_BROWSER || 'msedge', headless: true})
const ctx = await browser.newContext({viewport: {width: 1440, height: 900}})
await ctx.addInitScript(api => localStorage.setItem('rf.api', api), API)
const page = await ctx.newPage()
let problems = []
let claimFetches = 0   // a finished run must be fetched once, not polled or re-synced in a loop
page.on('console', m => { if (m.type() === 'error') problems.push('console: ' + m.text().slice(0, 160)) })
page.on('request', r => { if (/\/runs\/run-[0-9a-f]+\/claims/.test(r.url())) claimFetches++ })
page.on('pageerror', e => problems.push('pageerror: ' + String(e).slice(0, 160)))

const TABS = ['workbench', 'digital-twin', 'lab-bench', 'passport-arena']
const rows = []
let bad = 0
for (const run of runs.slice(-LIMIT)) {
  const issues = []
  for (const tab of TABS) {
    problems = []; claimFetches = 0
    await page.goto(`${URL_}#/${tab}/${run.id}`)
    await page.reload()
    try {
      await page.locator('h1 .pill').first().waitFor({timeout: 15000})
      await page.waitForFunction(() => !/Loading evidence/.test(document.body.innerText), null, {timeout: 20000})
    } catch { issues.push(`${tab}: did not finish loading`) }
    if (await page.getByText('This view could not be displayed').count()) issues.push(`${tab}: render error boundary`)
    const alert = await page.getByRole('alert').first().textContent({timeout: 500}).catch(() => '')
    if (alert) issues.push(`${tab}: alert "${alert.trim().slice(0, 80)}"`)
    await page.waitForTimeout(3000)   // let any polling or reconnect loop show itself
    if (claimFetches > 2) issues.push(`: evidence refetched ${claimFetches}x (expected 1-2)`)
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    if (over > 2) issues.push(`${tab}: horizontal overflow ${over}px`)
    for (const p of problems) if (!/status of 409/.test(p)) issues.push(`${tab}: ${p}`)
  }
  const status = (await page.locator('h1 .pill').first().textContent().catch(() => '?'))?.trim()
  if (issues.length) bad++
  rows.push({id: run.id, provider: run.provider, status, ok: !issues.length, issues})
  console.log(`${issues.length ? 'FAIL' : 'ok  '} ${run.id}  ${String(run.provider).padEnd(18)} ${status}${issues.length ? '\n       ' + [...new Set(issues)].join('\n       ') : ''}`)
}
await browser.close()
console.log(`\n${rows.length - bad}/${rows.length} saved runs rendered all four screens without errors.`)
process.exit(bad ? 1 : 0)
