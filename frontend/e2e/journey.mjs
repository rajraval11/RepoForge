// Browser end-to-end journey against a REAL backend (offline provider, real Docker sandbox).
//   1. start the backend on :8000 and the frontend on :5173 (see README "Browser end-to-end test")
//   2. npm run e2e
// Uses the Microsoft Edge / Google Chrome already installed on the PC (playwright-core downloads no browser).
// Env: E2E_URL (default http://localhost:5173), E2E_PAPER (PDF), E2E_OUT (screenshots), E2E_BROWSER (msedge | chrome)
import {chromium} from 'playwright-core'
import {execFileSync} from 'node:child_process'
import {mkdirSync, existsSync, copyFileSync} from 'node:fs'
import {join, resolve} from 'node:path'
import {tmpdir} from 'node:os'

const URL_ = process.env.E2E_URL || 'http://localhost:5173'
const API = (process.env.E2E_API || 'http://localhost:8000') + '/api/v1'
const PAPER = resolve(process.env.E2E_PAPER || '../windows-native/backend/benchmarks/papers/adam.pdf')
const OUT = resolve(process.env.E2E_OUT || join(tmpdir(), 'rf-e2e-shots'))
const RUN_TIMEOUT = Number(process.env.E2E_RUN_TIMEOUT || 240000)
mkdirSync(OUT, {recursive: true})
if (!existsSync(PAPER)) throw Error('Paper not found: ' + PAPER)

const results = []
const problems = []   // console errors, page errors, failed requests
let page
const ONLY = process.env.E2E_ONLY ? new RegExp(process.env.E2E_ONLY, 'i') : null   // run a subset; 'open app' always runs
async function step(name, fn) {
  if (ONLY && !ONLY.test(name) && !name.startsWith('open app')) return
  const t0 = Date.now()
  try {
    await fn()
    results.push({name, ok: true, ms: Date.now() - t0})
    console.log(`PASS  ${name} (${((Date.now() - t0) / 1000).toFixed(1)}s)`)
  } catch (e) {
    results.push({name, ok: false, ms: Date.now() - t0, error: String(e.message || e).split('\n')[0]})
    console.log(`FAIL  ${name}: ${String(e.message || e).split('\n')[0]}`)
    await page.screenshot({path: join(OUT, 'FAIL-' + name.replace(/\W+/g, '_') + '.png'), fullPage: true}).catch(() => {})
  }
}
const shot = n => page.screenshot({path: join(OUT, n + '.png'), fullPage: true})
const must = (cond, msg) => { if (!cond) throw Error(msg) }
// Click the sidebar entry (scoped so the in-page tab buttons with the same labels are never used by accident).
const nav = label => page.getByRole('navigation', {name: 'Primary navigation'}).getByRole('button', {name: new RegExp('^' + label)}).first().click()
const status = () => page.locator('h1 .pill').first()
async function waitTerminal(timeout = RUN_TIMEOUT) {
  await page.waitForFunction(() => /^(completed|partial|failed|cancelled)$/.test(document.querySelector('h1 .pill')?.textContent?.trim() || ''),
    null, {timeout, polling: 500})
  return (await status().textContent()).trim()
}

const browser = await chromium.launch({channel: process.env.E2E_BROWSER || 'msedge', headless: true,
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']})
const ctx = await browser.newContext({viewport: {width: 1440, height: 900}, acceptDownloads: true})
page = await ctx.newPage()
page.on('dialog', d => d.accept())
page.on('console', m => { if (m.type() === 'error' && !expectFailures && !/status of 409/.test(m.text())) problems.push('console: ' + m.text().slice(0, 200)) })
page.on('pageerror', e => !expectFailures && problems.push('pageerror: ' + String(e).slice(0, 200)))
page.on('requestfailed', r => {
  const f = r.failure()?.errorText || ''
  if (!expectFailures && !/ERR_ABORTED|NS_BINDING_ABORTED/.test(f)) problems.push(`requestfailed: ${r.method()} ${r.url().slice(0, 100)} ${f}`)
})
// 409 on /report is the handled REPORT_NOT_READY answer when a Resume lands while the page is polling; everything else is a problem.
page.on('response', r => {
  if (!expectFailures && r.status() >= 400 && r.url().startsWith(API) && !(r.status() === 409 && /\/report/.test(r.url())))
    problems.push(`http ${r.status()}: ${r.request().method()} ${r.url().replace(API, '')}`)
})

let runId = '', projectName = ''
let expectFailures = false   // set while a step deliberately breaks the network

await step('open app and show backend connectivity', async () => {
  await page.goto(URL_)
  await page.getByText('Turn Research Papers into Working Code').waitFor()
  await page.getByText(/Offline reference/).waitFor({timeout: 20000})
  await page.getByText(/Docker ready/).waitFor({timeout: 20000})
  must(await page.getByRole('button', {name: /Start Run/}).isDisabled(), 'Start Run must be disabled before a PDF is chosen')
  must(await page.getByRole('link').count() === 0, 'unexpected project page links')
  for (const id of ['adam','focal_loss','attention']) {
    await page.getByRole('combobox', {name:'Try a sample'}).selectOption(id)
    await page.getByText(id + '.pdf', {exact:true}).first().waitFor()
    await page.getByRole('button', {name:'Remove File'}).click()
  }
  await shot('01-projects')
})

await step('automatic connection without server settings', async () => {
  must(await page.getByRole('button', {name:/Connection settings|Change server/i}).count() === 0, 'server settings visible')
  must(!/localhost|127[.]0[.]0[.]1|local server address/i.test(await page.locator('body').innerText()), 'developer address visible')
  must(await page.getByRole('button', {name:/Advanced Settings/}).isVisible(), 'run settings missing')
})

await step('upload PDF, set objective and budget, start run', async () => {
  await page.locator('input[type=file]').first().setInputFiles(PAPER)
  await page.getByRole('button', {name: /Advanced Settings/}).click()
  await page.locator('#rf-paper-notes').fill('Verify the update rule and bias correction.')
  await page.locator('#rf-budget-select').selectOption('300')
  await page.getByLabel('Run limits').getByText('5 min', {exact:true}).waitFor()
  await page.getByRole('button', {name:'Replace PDF'}).waitFor()
  await shot('02-ready-to-start')
  await page.getByRole('button', {name: /Start Run/}).click()
  await page.getByText(/^Paper & Code$/).first().waitFor({timeout: 30000})
  await status().waitFor({timeout: 30000})
  runId = (await page.locator('small.muted').first().textContent()).split(' · ')[0].trim()
  must(/^run-[0-9a-f]+$/.test(runId), 'run id not shown: ' + runId)
})

await step('observe live agent activity and progress', async () => {
  await page.locator('details summary', {hasText: /Activity · [1-9]/}).waitFor({timeout: 30000})
  const p = await page.locator('progress').first().getAttribute('value')
  must(p !== null, 'progress bar missing')
  await shot('03-running')
})

let final = ''
await step('run reaches a terminal status', async () => {
  final = await waitTerminal()
  console.log('      final status:', final)
  must(['completed', 'partial'].includes(final), 'unexpected final status ' + final)
  await shot('04-finished')
})

await step('paper & code: extraction, claims, generated source, versions', async () => {
  await nav('Paper & Code')
  await page.getByText(/Scientific claims · [1-9]/).waitFor({timeout: 30000})
  must((await page.locator('blockquote').count()) > 0, 'claims must show their source excerpt')
  await page.locator('div.code').first().waitFor()
  const code = await page.locator('div.code').first().textContent()
  must(/def |import /.test(code), 'generated source not displayed')
  must(await page.locator('select[aria-label="Version"]').isVisible(), 'version selector missing')
  await page.getByRole('button', {name:'Copy file'}).waitFor()
  const evidence = page.getByRole('group', {name:'Paper evidence'})
  await evidence.getByRole('button', {name:/Equations/}).click()
  await page.getByRole('heading', {name:/Equations ·/}).waitFor()
  await evidence.getByRole('button', {name:/Claims/}).click()
  await page.locator('article.claim').first().getByRole('button', {name:/Page /}).click()
  await page.getByRole('combobox', {name:'Extracted text'}).waitFor()
  await evidence.getByRole('button', {name:/Claims/}).click()
  await shot('05-paper-code')
})

await step('visual explorer: claim graph from real data', async () => {
  await nav('Visual Explorer')
  await page.getByRole('heading', {name: 'Scientific claim graph'}).waitFor()
  await page.getByText(/[1-9]\d* nodes/).waitFor()
  const nodes = await page.locator('svg g[role=button]').count()
  must(nodes >= 10, 'graph should draw the run nodes, drew ' + nodes)
  await page.locator('svg g[role=button][aria-label^="claim:"]').nth(1).click()
  await page.getByText(/^Verdict:/).waitFor()
  must((await page.getByText(/Linked evidence \(/).count()) > 0, 'selected claim shows no linked evidence')
  await shot('06-explorer')
})

await step('validation lab: tests, experiments, assumptions', async () => {
  await nav('Validation Lab')
  await page.getByRole('heading', {name: 'Independent tests'}).waitFor()
  await page.getByText(/% of executed passed|— of executed passed/).waitFor()
  must((await page.locator('details.record summary').count()) > 0, 'no test rows')
  await page.getByText(/Assumption registry · \d+/).waitFor()
  await shot('07-validation')
})

await step('results: report, HTML report opens, ZIP downloads and is safe', async () => {
  await nav('Results & Reports')
  await page.getByText(/Reproduction report/).waitFor()
  await page.getByText(/Scope and limitations/).waitFor()
  await page.getByRole('heading', {name: 'Debugging and repair history'}).waitFor()
  await page.getByText(/Component-level reproduction/).first().waitFor()
  const href = await page.getByRole('link', {name: /HTML report/}).getAttribute('href')
  const html = await ctx.request.get(href)
  must(html.status() === 200 && /html/.test(html.headers()['content-type'] || ''), 'HTML report not served: ' + html.status())
  const [dl] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', {name: /Download ZIP/}).click()])
  const zip = join(OUT, 'package.zip')
  await dl.saveAs(zip)
  const out = execFileSync('py', ['-3.13', '-I', '-S', '-B', '-c', `
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
bad = z.testzip()
names = z.namelist()
unsafe = [n for n in names if n.startswith(('/', '\\\\')) or '..' in n.split('/') or ':' in n]
print(len(names), bad, len(unsafe), sorted({n.rsplit('.', 1)[-1] for n in names if '.' in n}))
`, zip]).toString().trim()
  console.log('      zip:', out)
  const [count, bad, unsafe] = out.split(' ')
  must(Number(count) > 3 && bad === 'None' && unsafe === '0', 'ZIP failed integrity/path safety: ' + out)
  await shot('08-results')
})

await step('refresh browser keeps the selected run and its evidence', async () => {
  await page.reload()
  await page.getByText(/Scientific claims · [1-9]|Reproduction report/).first().waitFor({timeout: 30000})
  must((await status().textContent()).trim() === final, 'status changed after refresh')
  must(new URL(page.url()).hash.includes(runId), 'URL hash does not identify the run: ' + page.url())
})

await step('reopen the previous project from Projects', async () => {
  await nav('Projects')
  await page.getByText('Saved projects').waitFor()
  await page.getByRole('button', {name: 'Open latest'}).first().click()
  await page.getByText(/Scientific claims · [1-9]/).waitFor({timeout: 30000})
  await nav('Projects')
  await page.getByRole('button', {name: 'All runs'}).first().click()
  await page.getByRole('button', {name: new RegExp(runId)}).waitFor()
})

await step('switching screens during a run keeps it mounted: no SSE reconnect, no reset', async () => {
  // Regression (25 Dec): the error boundary was keyed by run AND screen, so every screen switch remounted RunView,
  // re-fetched all evidence and reconnected the event stream.
  await nav('Projects')
  await page.locator('input[type=file]').first().setInputFiles(resolve(join(PAPER, '..', 'focal_loss.pdf')))
  await page.getByRole('button', {name: /Start Run/}).click()
  await page.locator('details summary', {hasText: /Activity · [1-9]/}).waitFor({timeout: 30000})
  let streams = 0, healthChecks = 0
  const count = r => { if (/\/events(\?|$)/.test(r.url())) streams++; if (/\/health$/.test(r.url())) healthChecks++ }
  page.on('request', count)
  const events = async () => Number((await page.locator('details summary', {hasText: /Activity ·/}).textContent()).match(/Activity · (\d+)/)[1])
  let last = await events()
  for (const label of ['Visual Explorer', 'Validation Lab', 'Results & Reports', 'Paper & Code', 'Visual Explorer']) {
    await nav(label)
    await page.waitForTimeout(700)
    const now = await events()
    must(now >= last, `activity log was reset by switching to ${label} (${last} -> ${now})`)
    last = now
  }
  page.off('request', count)
  must(streams === 0, `${streams} new event-stream connection(s) opened by switching screens`)
  await waitTerminal()
})

await step('cancel a running workflow, then resume it', async () => {
  await nav('Projects')
  await page.locator('input[type=file]').first().setInputFiles(resolve(join(PAPER, '..', 'attention.pdf')))
  await page.getByRole('button', {name: /Start Run/}).click()
  await page.getByRole('button', {name: /Cancel/}).waitFor({timeout: 30000})
  await page.getByRole('button', {name: /Cancel/}).click()
  await page.waitForFunction(() => /^(cancelled|completed|partial)$/.test(document.querySelector('h1 .pill')?.textContent?.trim() || ''),
    null, {timeout: 120000, polling: 300})
  const s = (await status().textContent()).trim()
  if (s === 'cancelled') {
    await shot('09-cancelled')
    await page.getByRole('button', {name: /Resume/}).click()
    await page.waitForFunction(() => !/^cancelled$/.test(document.querySelector('h1 .pill')?.textContent?.trim() || ''), null, {timeout: 30000})
    const end = await waitTerminal()
    must(['completed', 'partial'].includes(end), 'resume ended as ' + end)
    console.log('      resumed to:', end)
  } else {
    console.log('      run finished before cancel took effect (' + s + '); cancel path covered by backend tests')
  }
})

await step('interactive examples are clearly illustrative', async () => {
  await nav('Projects')
  await page.getByText('Illustrative demo data only').waitFor()
  await page.getByRole('button', {name: /^Explore/}).first().click()
  await page.getByText(/Illustrative demo/).waitFor()
  await page.locator('canvas').first().waitFor({timeout: 30000})
  await shot('10-example')
  const body = await page.locator('body').innerText()
  must(!/single-prompt baseline|VERIFIED \[PASSED\]|Match:\s*\d/i.test(body), 'illustrative view still shows fabricated baseline/match/verified figures')
})

await step('layouts stay inside the viewport on phone and tablet widths', async () => {
  const wide = []
  for (const [w, h] of [[390, 844], [820, 1180]]) {
    await page.setViewportSize({width: w, height: h})
    for (const tab of ['launchpad', 'workbench', 'digital-twin', 'lab-bench', 'passport-arena']) {
      await page.goto(`${URL_}#/${tab}${tab === 'launchpad' ? '' : '/' + runId}`)
      await page.reload()
      await page.waitForTimeout(tab === 'launchpad' ? 600 : 1500)
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
      if (over > 2) wide.push(`${tab}@${w}px overflows by ${over}px`)
    }
    await shot(`11-layout-${w}`)
  }
  await page.setViewportSize({width: 1440, height: 900})
  must(wide.length === 0, wide.join('; '))
})

await step('a very long file name does not break the page', async () => {
  const long = join(OUT, 'A_very_long_research_paper_file_name_'.repeat(4) + '.pdf')
  copyFileSync(PAPER, long)
  await page.goto(`${URL_}#/launchpad`)
  await page.reload()
  await page.locator('input[type=file]').first().setInputFiles(long)
  await page.getByRole('button', {name: /Remove File/}).waitFor()
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  must(over <= 2, 'page overflows by ' + over + 'px')
  await shot('12-long-filename')
  await page.getByRole('button', {name: /Remove File/}).click()
})

await step('network loss and an unreachable backend are reported, then recover', async () => {
  expectFailures = true
  try {
    await page.route('**/api/v1/health', route => route.abort(), {times:1})
    await page.reload()
    await page.getByText('Disconnected', {exact:true}).waitFor()
    must(await page.getByRole('button', {name:/Start Run/}).isDisabled(), 'unavailable backend enabled launch')
    await page.getByRole('button', {name:'Retry',exact:true}).click()
    await page.getByText('Docker ready', {exact:true}).waitFor()
    await page.goto(`${URL_}#/workbench/${runId}`)
    await page.reload()
    await page.getByText(/Scientific claims · [1-9]/).waitFor({timeout: 30000})
    await ctx.setOffline(true)
    await page.getByRole('button', {name: 'Refresh run'}).click()
    await page.getByRole('alert').first().waitFor({timeout: 15000})
    await ctx.setOffline(false)
    await page.getByRole('button', {name: 'Refresh run'}).click()
    await page.getByText(/Scientific claims · [1-9]/).waitFor({timeout: 30000})
    await page.waitForFunction(() => !document.querySelector('[role=alert]'), null, {timeout: 20000})
  } finally {
    await ctx.setOffline(false)
    expectFailures = false
  }
})
await step('no console errors, page errors or failed API calls', async () => {
  const unique = [...new Set(problems)]
  if (unique.length) console.log('      ' + unique.slice(0, 12).join('\n      '))
  must(unique.length === 0, `${unique.length} problem(s) observed`)
})

await browser.close()
const failed = results.filter(r => !r.ok)
console.log(`\n${results.length - failed.length}/${results.length} browser steps passed. Screenshots: ${OUT}`)
process.exit(failed.length ? 1 : 0)
