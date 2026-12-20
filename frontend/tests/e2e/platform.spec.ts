import { test, expect } from '@playwright/test';
// Real local API integration: no request mocking or precomputed success fixture.
test('dataset → graph → algorithm → benchmark → results and exports',async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('/');await expect(page.getByRole('heading',{name:'Start with the evidence.'})).toBeVisible();
  await page.getByLabel('Dataset',{exact:true}).selectOption('synthetic-demo');
  await page.getByLabel('Period',{exact:true}).selectOption('2025-Q4');
  const validation=await page.request.get('/api/v1/datasets/synthetic-demo/periods/2025-Q4/validation');
  expect((await validation.json()).valid).toBe(true);
  await page.getByRole('button',{name:'Open Graph Explorer'}).click();
  await expect(page.getByTestId('network-graph')).toBeVisible();
  await page.getByLabel('Search nodes').fill('US');await page.getByRole('button',{name:/US ·/}).click();
  await expect(page.locator('.node-title')).toHaveText('US');
  await expect(page.locator('.canvas-legend')).not.toContainText('Receivables');
  await page.getByLabel('Overlay algorithm').selectOption('pagerank');
  await page.getByRole('button',{name:'Calculate selected method'}).click();
  await expect(page.locator('.job-status')).toContainText('Job completed',{timeout:30000});
  await expect(page.getByText('3 calculated nodes')).toBeVisible();
  await page.getByRole('button',{name:'Benchmarks',exact:true}).click();
  await page.getByRole('checkbox',{name:/Unweighted betweenness/}).uncheck();
  await page.getByRole('checkbox',{name:/Weighted PageRank/}).uncheck();
  await page.getByRole('button',{name:'Run benchmark'}).click();
  await expect(page.locator('.job-status')).toContainText('Job completed',{timeout:90000});
  await page.getByRole('button',{name:'View results'}).click();
  await expect(page.getByRole('heading',{name:'Critical node rankings'})).toBeVisible();
  await expect(page.getByText('5 / 5',{exact:false}).first()).toBeVisible();
  const downloadEvent=page.waitForEvent('download');await page.getByRole('link',{name:'JSON',exact:true}).click();const download=await downloadEvent;expect(download.suggestedFilename()).toMatch(/\.json$/);
  const exported=await page.request.get(await page.getByRole('link',{name:'JSON',exact:true}).getAttribute('href')??'');const payload=await exported.json();expect(payload.rankings.strength.scores).toHaveLength(3);expect(payload.summary.raw_trial_count).toBe(10);expect(payload.raw_measurements).toBeTruthy();
  const svgEvent=page.waitForEvent('download');await page.getByRole('button',{name:'Export Median algorithm runtime as SVG'}).click();expect((await svgEvent).suggestedFilename()).toMatch(/\.svg$/);
  await page.getByRole('button',{name:'Open node',exact:true}).first().click();await expect(page.locator('.node-title')).not.toBeEmpty();
  expect(errors).toEqual([]);
});
test('observed data, period selection, responsive navigation and themes',async({page})=>{
  test.skip(process.env.FNB_REAL_DATA!=='1','Optional local BIS CSVs and historical experiments; never required in CI.');
  await page.setViewportSize({width:1440,height:1000});await page.goto('/');await expect(page.getByRole('heading',{name:'Start with the evidence.'})).toBeVisible();
  await page.screenshot({path:'test-results/datasets-desktop.png',fullPage:true,animations: "disabled"});
  await page.getByLabel('Period',{exact:true}).selectOption('2025-Q3');await page.getByRole('button',{name:'Open Graph Explorer'}).click();await expect(page.getByText('60 / 219 nodes',{exact:false})).toBeVisible();
  await page.screenshot({path:'test-results/graph-desktop.png',fullPage:true,animations: "disabled"});
  await page.getByRole('button',{name:'Results & Analysis',exact:true}).click();await expect(page.getByRole('heading',{name:'Critical node rankings'})).toBeVisible();await page.screenshot({path:'test-results/results-desktop.png',fullPage:true,animations: "disabled"});
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'Toggle navigation'}).click();await page.getByRole('button',{name:'Datasets',exact:true}).click();await expect(page.getByRole('heading',{name:'Start with the evidence.'})).toBeVisible();
  await page.getByRole('button',{name:'Use dark theme'}).click();await page.screenshot({path:'test-results/datasets-mobile-dark.png',fullPage:true,animations: "disabled"});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.getByRole('button',{name:'Open Graph Explorer'}).click();await expect(page.getByLabel('Visible nodes')).toHaveValue('30');await expect(page.getByTestId('network-graph')).toBeVisible();await page.screenshot({path:'test-results/graph-mobile-dark.png',fullPage:true,animations: "disabled"});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
});

test('Graph Explorer shows the selected bank’s interbank positions', async ({page}, testInfo) => {
  await page.goto('/');
  await page.getByLabel('Dataset', {exact:true}).selectOption('synthetic-bank-stress');
  await page.getByLabel('Period', {exact:true}).selectOption('synthetic-T0');
  await page.getByRole('button', {name:'Open Graph Explorer'}).click();
  await page.locator('.node-chips').getByRole('button', {name:'SYN-BANK-A', exact:true}).click();
  const panel = page.getByRole('region', {name:'Interbank positions'});
  await expect(panel.locator('dd')).toHaveText(['35', '10', '+25']);
  const calculation = panel.getByText('Show Calculation', {exact:true});
  await calculation.click();
  await expect(panel.getByText('Out-strength = 20 + 15 = 35')).toBeVisible();
  await expect(panel.getByText('Total Strength = 10 + 35 = 45')).toBeVisible();
  await calculation.click();
  const graph = page.getByTestId('network-graph');
  const legend = page.locator('.canvas-legend');
  await expect(legend).toContainText('Receivables (outgoing)');
  await expect(legend).toContainText('Liabilities (incoming)');
  await graph.screenshot({path:testInfo.outputPath('bank-a.png')});
  await expect(panel.getByRole('list', {name:'Debtors'}).locator('li')).toHaveText(['SYN-BANK-B20', 'SYN-BANK-D15']);
  await expect(panel.getByRole('list', {name:'Creditors'}).locator('li')).toHaveText(['SYN-BANK-C10']);
  await page.locator('.node-chips').getByRole('button', {name:'SYN-BANK-C', exact:true}).click();
  await expect(panel.locator('dd')).toHaveText(['10', '70', '-60']);
  await calculation.click();
  await expect(panel.getByText('In-strength = 40 + 30 = 70')).toBeVisible();
  await expect(panel.getByText('Total Strength = 70 + 10 = 80')).toBeVisible();
  await calculation.click();
  await graph.screenshot({path:testInfo.outputPath('bank-c.png')});
  await graph.click({position:{x:35,y:90}});
  await expect(panel).toHaveCount(0);
  await expect(legend).toContainText('Exposure network');
  await graph.screenshot({path:testInfo.outputPath('cleared.png')});
  // Bank A is the bottom node in the full T0 concentric layout.
  const box = await graph.boundingBox();
  await graph.click({position:{x:box!.width / 2, y:box!.height * 0.73}});
  await expect(page.locator('.node-title')).toHaveText('SYN-BANK-A');
  await expect(legend).toContainText('Receivables (outgoing)');
  await graph.screenshot({path:testInfo.outputPath('direct-selection.png')});
  await page.getByRole('button', {name:'Reset view'}).click();
  await expect(panel).toHaveCount(0);
  await expect(legend).toContainText('Exposure network');
});

test('switching from focused B to A on the canvas restores the A to D connection', async ({page}, testInfo) => {
  await page.goto('/');
  await page.getByLabel('Dataset', {exact:true}).selectOption('synthetic-bank-stress');
  await page.getByLabel('Period', {exact:true}).selectOption('synthetic-T0');
  await page.getByRole('button', {name:'Open Graph Explorer'}).click();
  const chips = page.locator('.node-chips');
  await chips.getByRole('button', {name:'SYN-BANK-B'}).click();
  await expect(page.locator('.graph-caption')).toContainText('3 / 5 nodes');
  await expect(page.locator('.node-title')).toHaveText('SYN-BANK-B');
  const graph = page.getByTestId('network-graph');
  await graph.screenshot({path:testInfo.outputPath('focus-b.png')});
  // A is the lower-left vertex of B's T0 neighborhood.
  const box = await graph.boundingBox();
  const response = page.waitForResponse(r => r.url().includes('/graph?') &&
    new URL(r.url()).searchParams.get('focus') === 'SYN-BANK-A', {timeout:10000});
  await graph.click({position:{x:box!.width / 2 - box!.height * 0.27, y:box!.height * 0.72}});
  const {edges} = await (await response).json();
  expect(edges).toEqual(expect.arrayContaining([
    expect.objectContaining({source:'SYN-BANK-A', target:'SYN-BANK-D', exposure:15}),
    expect.objectContaining({source:'SYN-BANK-A', target:'SYN-BANK-B', exposure:20}),
    expect.objectContaining({source:'SYN-BANK-C', target:'SYN-BANK-A', exposure:10}),
  ]));
  await expect(page.locator('.node-title')).toHaveText('SYN-BANK-A');
  await expect(page.locator('.graph-caption')).toContainText('4 / 5 nodes');
  await expect(page.getByRole('list', {name:'Debtors'})).toContainText('SYN-BANK-D15');
  await expect(page.getByText(/Graph shows/)).toHaveCount(0);
  await graph.screenshot({path:testInfo.outputPath('focus-a.png')});
  await page.getByLabel('Minimum exposure').fill('16');
  await expect(page.getByText(/Graph shows 1 of 3 direct connections/)).toBeVisible();
  await page.getByRole('button', {name:'Reset view'}).click();
  await expect(page.locator('.graph-caption')).toContainText('5 / 5 nodes');
  await expect(page.getByText(/Graph shows/)).toHaveCount(0);
});

test('UK 2023 reconstructed exposures, full totals and bounded view', async ({page}, testInfo) => {
  test.skip(process.env.FNB_UK_2023 !== '1', 'Requires the locally verified UK pair in an isolated workspace.');
  const errors:string[]=[];
  page.on('pageerror', e=>errors.push(e.message));
  await page.goto('/');
  await page.getByLabel('Dataset', {exact:true}).selectOption('uk-interbank-reconstructed');
  await expect(page.getByLabel('Period',{exact:true})).toHaveValue('2023');
  await expect(page.getByText('UK banks. Estimated bilateral exposures.')).toBeVisible();
  await page.getByRole('button',{name:'Open Graph Explorer'}).click();
  await expect(page.locator('.graph-caption')).toContainText('60 / 80 nodes · 400 / 2209 edges');
  await page.getByLabel('Search nodes').fill('abc international');
  await page.getByRole('button',{name:/b1 · ABC INTERNATIONAL/i}).click();
  const panel=page.getByRole('region',{name:'Interbank positions'});
  await expect(panel.locator('dd')).toHaveText(['604,546,000','203,459,772.76','+401,086,227.24']);
  await expect(panel.getByRole('list',{name:'Debtors'})).toContainText('436,217,117.34');
  await panel.getByText('Show Calculation').click();
  await expect(panel.getByText(/Total Strength = .*808,005,772.76/)).toBeVisible();
  await expect(page.locator('.canvas-legend')).toContainText('Receivables');
  await page.locator('.explorer-grid').screenshot({path:testInfo.outputPath('uk-bank.png')});
  await page.getByLabel('Search nodes').fill('barclays bank plc');
  await page.getByRole('button',{name:/b19 · BARCLAYS BANK PLC/i}).click();
  await expect(panel.getByText(/Showing 100 of 158/)).toBeVisible();
  await expect(page.getByText(/Graph shows 118 of 158/)).toBeVisible();
  await page.getByLabel('Visible nodes',{exact:true}).selectOption('100');
  await expect(page.locator('.graph-caption')).toContainText('80 / 80 nodes · 400 / 2209 edges');
  await expect(page.getByText(/Graph shows/)).toHaveCount(0);
  await expect(page.getByText(/DebtRank unavailable/)).toBeVisible();
  await page.getByRole('button',{name:'Benchmarks',exact:true}).click();
  await expect(page.getByRole('checkbox',{name:/DebtRank/})).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('synthetic financial scenarios, propagation, periods, risk benchmark and export',async({page})=>{
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('/');await page.getByLabel('Dataset',{exact:true}).selectOption('synthetic-bank-stress');
  await page.getByRole('button',{name:'Open Graph Explorer'}).click();
  await expect(page.getByRole('heading',{name:'Synthetic financial stress lab'})).toBeVisible();
  await page.getByRole('checkbox',{name:'SYN-BANK-B',exact:true}).check();
  await page.getByLabel('Shock magnitudes').fill('0.1, 0.5');
  await page.getByRole('button',{name:'Run stress scenarios'}).click();
  await expect(page.locator('.job-status')).toContainText('Job completed',{timeout:30000});
  await expect(page.getByRole('heading',{name:'Seed systemic impact ranking · separate single-bank shock experiments'})).toBeVisible();
  const slider=page.getByRole('slider',{name:'Propagation step',exact:true});await slider.focus();await slider.press('End');
  await expect(page.getByText('Red arrows: debtor → creditor loss',{exact:true})).toBeVisible();
  await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:'test-results/synthetic-stress-desktop.png',fullPage:true,animations:'disabled'});
  const link=page.getByRole('link',{name:'Stress JSON',exact:true});const response=await page.request.get(await link.getAttribute('href')??'');const suite=await response.json();
  expect(suite.scenarios).toHaveLength(4);expect(suite.impact_rankings).toHaveLength(4);expect(new Set(suite.scenarios.map((r:{period:string})=>r.period)).size).toBe(2);
  const download=page.waitForEvent('download');await link.click();expect((await download).suggestedFilename()).toMatch(/^stress-.*\.json$/);
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.locator('.graph-panel').screenshot({path:'test-results/synthetic-stress-mobile.png',animations:'disabled'});
  await page.setViewportSize({width:1440,height:1000});
  await page.getByRole('button',{name:'Benchmarks',exact:true}).click();
  await page.getByRole('checkbox',{name:/Weighted degree/}).uncheck();await page.getByRole('checkbox',{name:/Unweighted betweenness/}).uncheck();await page.getByRole('checkbox',{name:/Weighted PageRank/}).uncheck();
  await page.getByRole('checkbox',{name:/DebtRank seed systemic impact/}).check();
  await page.getByRole('button',{name:'Run benchmark'}).click();await expect(page.locator('.job-status')).toContainText('Job completed',{timeout:90000});
  await page.getByRole('button',{name:'View results'}).click();await expect(page.getByRole('heading',{name:'Synthetic financial stress lab'})).toBeVisible();
  await expect(page.getByText('5 / 5',{exact:false}).first()).toBeVisible();
  await page.getByLabel('Dataset',{exact:true}).selectOption(process.env.FNB_REAL_DATA==='1'?'bis-lbs':'synthetic-demo');await page.getByRole('button',{name:'Graph Explorer',exact:true}).click();
  await expect(page.getByText(/DebtRank unavailable:/)).toBeVisible();expect(errors).toEqual([]);
});

test('synthetic-only responsive navigation, period selection and bounded large graph',async({page})=>{
  await page.goto('/');await page.getByLabel('Dataset',{exact:true}).selectOption('synthetic-bank-stress');
  await page.getByLabel('Period',{exact:true}).selectOption('synthetic-T1');
  await page.getByRole('button',{name:'Open Graph Explorer'}).click();await expect(page.getByTestId('network-graph')).toBeVisible();
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'Toggle navigation'}).click();
  await page.getByRole('button',{name:'Datasets',exact:true}).click();await page.getByRole('button',{name:'Use dark theme'}).click();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:'test-results/synthetic-responsive.png',fullPage:true,animations:'disabled'});
  await page.setViewportSize({width:1440,height:1000});
  // Both the isolated CI workspace and the main workspace register this generated source.
  const options=await page.getByLabel('Dataset',{exact:true}).locator('option').evaluateAll(nodes=>nodes.map(n=>(n as HTMLOptionElement).value));
  const generated=options.includes('ci-synthetic-1000')?'ci-synthetic-1000':'synthetic-er-1000-v1';
  await page.getByLabel('Dataset',{exact:true}).selectOption(generated);await page.getByRole('button',{name:'Open Graph Explorer'}).click();
  await page.getByLabel('Visible nodes').selectOption('250');
  await expect(page.getByText('250 / 1000 nodes',{exact:false})).toBeVisible();
  const timings=await page.evaluate(()=>performance.getEntriesByName('fnb.network.initialize').map(e=>e.duration));
  console.log('Measured Cytoscape initialization/layout durations (ms):',JSON.stringify(timings));
  expect(timings.length).toBeGreaterThan(0);
  const count=timings.length;
  await page.getByLabel('Search nodes').fill('syn-');await page.getByRole('button',{name:'Zoom in',exact:true}).click();
  expect(await page.evaluate(()=>performance.getEntriesByName('fnb.network.initialize').length)).toBe(count);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
});
