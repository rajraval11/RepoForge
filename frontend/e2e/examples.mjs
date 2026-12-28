// Run after npm run build. Serve the built assets in Playwright, with no API dependency.
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {PRESET_RUNS} from '../src/data/presets.ts'

const browser=await chromium.launch({
  ...(process.env.E2E_EXECUTABLE?{executablePath:process.env.E2E_EXECUTABLE}:{channel:process.env.E2E_BROWSER||'msedge'}),
  args:['--enable-unsafe-swiftshader']
})
const errors=[]
try{
  const page=await browser.newPage()
  page.setDefaultTimeout(12000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.method()!=='GET')errors.push(r.method()+' '+r.url())})
  await page.route('**/*',r=>{
    const {origin,pathname}=new URL(r.request().url())
    if(origin==='http://localhost:5173'&&(/^\/assets\/[\w.-]+$/.test(pathname)||pathname==='/favicon.svg'||pathname==='/')){
      return r.fulfill({path:'dist'+(pathname==='/'?'/index.html':pathname)})
    }
    if(pathname.startsWith('/api/v1/'))return r.fulfill({json:pathname.endsWith('/health')?
      {llm_provider:'offline',orchestration_available:true,sandbox:{available:true}}:[]})
    return r.abort()
  })
  const button=name=>page.locator('main').getByRole('button',{name,exact:true})
  const fit=async()=>{
    const overflow=await page.locator('.demo,.demo-grid,.demo-stack,.demo-plot,.demo .panel,.demo-stage,.demo-tools,.demo-legend,.demo-play,.demo .run-header,.example-card').evaluateAll(nodes=>
      nodes.filter(n=>n.scrollWidth>n.clientWidth+2).map(n=>[n.className,n.scrollWidth,n.clientWidth]))
    assert.deepEqual(overflow,[])
  }
  await page.goto('http://localhost:5173/')
  for(const width of [1440,390]){
    await page.setViewportSize({width,height:900})
    await fit()
    await page.locator('.example-card').first().click()
    for(const run of PRESET_RUNS){
      const cfg=run.twinConfig
      await page.getByLabel('Switch example').selectOption(run.id)
      await page.locator('[data-twin-type="'+cfg.twinType+'"] canvas').waitFor()
      await page.getByText(/Illustrative demo/).waitFor()
      await fit()
      const stage=page.getByTestId('digital-twin-viewport')
      assert.equal(await stage.getAttribute('data-step'),String(cfg.defaultStep))
      await button('Isoline').click()
      await button('Top').click()
      await button('Phase space').click()
      await button('Reset view').click()
      await page.getByLabel('Draft v1').uncheck()
      await page.locator('.fault-marker').waitFor({state:'hidden'})
      const param=page.getByLabel('Parameter '+cfg.parameters[0].label,{exact:true})
      await param.press('End')
      assert.equal(Number(await param.inputValue()),cfg.parameters[0].max)
      await button('Play trajectory playback').click()
      await page.waitForFunction(n=>document.querySelector('[data-step]')?.dataset.step!==String(n),cfg.defaultStep)
      await button('Pause trajectory playback').click()
      await page.getByLabel('Time-travel step t').press('End')
      assert.equal(await stage.getAttribute('data-step'),'100')
      await button('Reset').click()
      assert.equal(Number(await param.inputValue()),cfg.parameters[0].defaultValue)
      await button('2D').click()
      await page.locator('.demo-chart svg').click()
      await fit()
      await button('Compare code versions').click()
      await page.getByRole('region',{name:'Code differences'}).waitFor()
      await button('Paper & Code').click()
      await page.locator('.demo-map').waitFor()
      await fit()
      if(width<600) await page.locator('.compact-claims article>button').first().click()
      else await button('Zoom in graph').click()
      await page.getByLabel('Example file').selectOption(run.files.at(-1).path)
      await button('v1 Draft').click()
      await button('Validation Lab').click()
      await page.locator('.demo-fold summary').first().click()
      await page.locator('.demo-fold pre').first().waitFor()
      await fit()
      await button('Results & Reports').click()
      await page.locator('.demo-result').first().waitFor()
      await page.locator('.demo-fold summary').first().click()
      await fit()
      console.log('PASS',width,run.id)
    }
    await button('Go to projects').click()
  }
  assert.deepEqual(errors,[])
}finally{await browser.close()}
