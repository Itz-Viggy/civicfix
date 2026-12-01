import {test,expect} from '@playwright/test'
import {readFileSync,readdirSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
const images=fileURLToPath(new URL('../../../data/images/',import.meta.url))
const photo=images+readdirSync(images).find(p=>p.endsWith('.jpg'))
async function locate(page:import('@playwright/test').Page){await page.getByLabel('Upload issue photo').setInputFiles(photo);await expect(page.getByRole('heading',{name:'Put it on the map'})).toBeVisible();await page.getByLabel('Latitude',{exact:true}).fill('29.645781879176276');await page.getByLabel('Longitude',{exact:true}).fill('-82.30619912751014');await page.getByLabel('Describe the location').fill('SE 7th Avenue near the intersection');await page.getByRole('button',{name:'Confirm location'}).click();await expect(page.getByRole('heading',{name:'A useful starting point'})).toBeVisible()}
test.beforeEach(async({page})=>{await page.route('https://tile.openstreetmap.org/**',r=>r.abort());await page.goto('/');await expect(page.getByRole('heading',{name:'Start with a photo'})).toBeVisible()})
test('reviewed report, corrections, downloads and user-operated handoff',async({page})=>{
 const offOriginPosts:string[]=[];page.on('request',r=>{if(r.method()==='POST'&&!r.url().startsWith((process.env.CIVICFIX_E2E_BASE_URL||'http://127.0.0.1:5173')))offOriginPosts.push(r.url())})
 await locate(page);await page.getByLabel('I understand the models may be wrong').check();await page.getByRole('button',{name:'Analyze photo',exact:true}).click();await expect(page.getByText('Original AI suggestions')).toBeVisible();await expect(page.getByRole('button',{name:'Analyze again'})).toBeEnabled({timeout:30000});await page.getByLabel('Issue category').selectOption('pothole');await page.getByLabel('Issue description').fill('A depression is visible in the road surface.');await page.getByLabel('Your observations').fill('I noticed the condition this morning.');await page.getByRole('button',{name:'Save details',exact:true}).click();await expect(page.getByText('Your report details are saved.')).toBeVisible();await page.getByRole('button',{name:'Continue to review'}).click();await expect(page.getByRole('heading',{name:'Review every detail'})).toBeVisible();await page.getByLabel('I reviewed the photo').check();await page.getByRole('button',{name:'Prepare Report',exact:true}).click();await expect(page.getByRole('heading',{name:'Report Prepared',exact:true})).toBeVisible();await expect(page.getByText('Your report is ready for manual submission. It has not been sent to an authority.',{exact:true})).toBeVisible();const download=page.waitForEvent('download');await page.getByRole('link',{name:'Download text',exact:true}).click();expect((await download).suggestedFilename()).toMatch(/\.txt$/);const external=page.getByRole('link',{name:'Open official reporting form'});await expect(external).toHaveAttribute('target','_blank');await expect(external).toHaveAttribute('href',/^https:\/\//);expect(offOriginPosts).toEqual([]);await page.reload();await expect(page.getByRole('heading',{name:'Report Prepared',exact:true})).toBeVisible();await expect(page.getByRole('button',{name:'Copy report text',exact:true})).toBeEnabled();await page.getByRole('button',{name:/Edit this report/}).click();await page.getByLabel('Issue description').fill('An edited factual description of the road surface.');await page.getByRole('button',{name:'Save details',exact:true}).click();await page.getByRole('button',{name:'Continue to review'}).click();await expect(page.getByRole('heading',{name:'Report Prepared',exact:true})).toHaveCount(0);await expect(page.getByRole('button',{name:'Prepare Report',exact:true})).toBeDisabled()
})
test('invalid upload and outside city location preserve a recoverable draft',async({page})=>{await page.getByLabel('Upload issue photo').setInputFiles({name:'not-an-image.svg',mimeType:'image/svg+xml',buffer:Buffer.from('<svg/>')});await expect(page.getByRole('alert')).toContainText('Choose a JPEG');await page.getByLabel('Upload issue photo').setInputFiles(photo);await page.getByLabel('Latitude',{exact:true}).fill('30.33');await page.getByLabel('Longitude',{exact:true}).fill('-81.65');await page.getByLabel('Describe the location').fill('Outside Gainesville');await page.getByRole('button',{name:'Confirm location'}).click();await expect(page.getByRole('alert')).toBeVisible();await expect(page.getByRole('heading',{name:'Put it on the map'})).toBeVisible();await expect(page.getByLabel('Describe the location')).toHaveValue('Outside Gainesville');await expect(page.locator('body')).toHaveJSProperty('scrollWidth',await page.evaluate(()=>document.documentElement.clientWidth))})
test('explicit manual correction keeps original evidence and unresolved routes block preparation',async({page})=>{await locate(page);await page.getByLabel('I understand the models may be wrong').check();await page.getByRole('button',{name:'Analyze photo',exact:true}).click();await expect(page.getByRole('button',{name:'Analyze again'})).toBeEnabled({timeout:30000});await page.getByLabel('Issue category').selectOption('leaking_hydrant');await page.getByLabel('Issue description').fill('Water is visible beside a hydrant.');await page.getByText('Resolve uncertainty or complete manually',{exact:true}).click();await page.getByLabel('Reason for manual confirmation').fill('I corrected the category and checked the visible facts.');await page.getByRole('button',{name:'Confirm my category and description'}).click();await expect(page.getByText('Manual correction recorded.',{exact:false})).toBeVisible();await page.getByRole('button',{name:'Continue to review'}).click();await expect(page.getByText('Destination needs clarification',{exact:true})).toBeVisible();await expect(page.getByRole('button',{name:'Prepare Report',exact:true})).toBeDisabled();await expect(page.getByRole('link',{name:'Open official reporting form'})).toHaveCount(0);await page.getByText('Rate CivicFix',{exact:true}).click();await page.getByLabel('How was your experience?').selectOption('3');await page.getByRole('button',{name:'Send app rating'}).click();await expect(page.getByText('App rating saved.')).toBeVisible();await page.getByRole('button',{name:'Edit details',exact:true}).click();await page.getByLabel('Issue category').selectOption('illegal_dumping');await page.getByLabel('Issue description').fill('Debris is visible beside the road.');await page.getByText('Resolve uncertainty or complete manually',{exact:true}).click();await page.getByLabel('Reason for manual confirmation').fill('I corrected the report to describe the visible debris.');await page.getByRole('button',{name:'Confirm my category and description'}).click();await expect(page.getByText('Manual correction recorded.',{exact:false})).toBeVisible();await page.getByRole('button',{name:'Continue to review'}).click();await page.getByLabel('I reviewed the photo').check();await page.getByRole('button',{name:'Prepare Report',exact:true}).click();await expect(page.getByRole('heading',{name:'Report Prepared',exact:true})).toBeVisible();await expect(page.getByText('Manually confirmed',{exact:true})).toBeVisible();const external=page.getByRole('link',{name:'Open official reporting form'});const target=await external.getAttribute('href');await page.context().route(url=>url.href===target,r=>r.fulfill({status:200,contentType:'text/html',body:'<title>External handoff test</title><p>Manual form handoff intercepted by test.</p>'}));const opened=page.waitForEvent('popup');await external.click();const popup=await opened;await expect(popup).toHaveURL(target!);await popup.close()})

test('optional feedback retries and restores all three saved responses', async ({page}) => {
  const feedback = '**/api/v1/drafts/*/feedback'
  let failOnce = true
  await page.route(feedback, async route => {
    if (failOnce && route.request().method() === 'POST') {
      failOnce = false
      await route.abort()
    } else {
      await route.continue()
    }
  })
  await locate(page)
  await page.getByLabel('I understand the models may be wrong').check()
  await page.getByRole('button', {name: 'Analyze photo', exact: true}).click()
  await expect(page.getByRole('button', {name: 'Analyze again'})).toBeEnabled({timeout: 30000})
  await page.getByText('Rate AI suggestions', {exact: true}).click()
  await page.getByRole('button', {name: 'Incorrect', exact: true}).click()
  const category = page.getByLabel('Suggest a category')
  await expect(category.locator('option[value=pothole]')).toHaveCount(0)
  await category.selectOption('damaged_sign')
  await page.getByRole('button', {name: 'Send category feedback'}).click()
  await expect(page.getByRole('alert')).toHaveText('Could not save feedback. Please try again.')
  await expect(category).toHaveValue('damaged_sign')
  await page.getByRole('button', {name: 'Send category feedback'}).click()
  await expect(page.getByText('Category feedback saved.')).toBeVisible()
  await expect(page.getByLabel('Issue category')).toHaveValue('pothole')
  await page.getByRole('button', {name: 'Helpful', exact: true}).click()
  await expect(page.getByText('Description feedback saved.')).toBeVisible()

  await page.reload()
  await page.getByText('Rate AI suggestions', {exact: true}).click()
  await expect(page.getByText('Category feedback saved.')).toBeVisible()
  await expect(page.getByText('Description feedback saved.')).toBeVisible()
  await page.getByRole('button', {name: 'Continue to review'}).click()
  await page.getByLabel('I reviewed the photo').check()
  await page.getByRole('button', {name: 'Prepare Report', exact: true}).click()
  await expect(page.getByRole('heading', {name: 'Report Prepared', exact: true})).toBeVisible()

  await page.getByText('Rate CivicFix', {exact: true}).click()
  await page.getByLabel('How was your experience?').selectOption('5')
  await page.getByLabel('Comment').fill('The report was easy to prepare.')
  await page.getByRole('button', {name: 'Send app rating'}).click()
  await expect(page.getByText('App rating saved.')).toBeVisible()
  await expect(page.getByRole('button', {name: 'Copy report text'})).toBeEnabled()
  await page.reload()
  await page.getByText('Rate CivicFix', {exact: true}).click()
  await expect(page.getByText('App rating saved.')).toBeVisible()
})

test('a failed destination request offers a retry and keeps the report blocked', async ({page}) => {
  let failOnce = true
  await page.route('**/api/v1/drafts/*/destination', route => {
    if (!failOnce) return route.continue()
    failOnce = false
    return route.fulfill({
      status: 503,
      json: {error: {code: 'temporary_failure', message: 'Service unavailable'}},
    })
  })

  const input = page.getByLabel('Upload issue photo')
  await input.setInputFiles(photo)
  await expect(page.getByLabel('Latitude', {exact: true})).toHaveValue('')
  await expect(page.getByLabel('Longitude', {exact: true})).toHaveValue('')
  await page.getByLabel('Describe the location').fill('SE 7th Avenue near the intersection')
  await expect(page.getByRole('button', {name: 'Confirm location'})).toBeDisabled()
  await page.getByLabel('Latitude', {exact: true}).fill('29.645781879176276')
  await page.getByLabel('Longitude', {exact: true}).fill('-82.30619912751014')
  await page.getByRole('button', {name: 'Confirm location'}).click()
  await page.getByLabel('I understand the models may be wrong').check()
  await page.getByRole('button', {name: 'Analyze photo', exact: true}).click()
  await expect(page.getByRole('button', {name: 'Analyze again'})).toBeEnabled()
  await page.getByRole('button', {name: 'Continue to review'}).click()
  await expect(page.getByRole('heading', {name: 'Destination lookup failed'})).toBeVisible()
  await page.getByLabel('I reviewed the photo').check()
  await expect(page.getByRole('button', {name: 'Prepare Report', exact: true})).toBeDisabled()
  await page.getByRole('button', {name: 'Retry destination lookup'}).click()
  await expect(page.getByText('City of Gainesville', {exact: true})).toBeVisible()
  await page.getByLabel('I reviewed the photo').check()
  await expect(page.getByRole('button', {name: 'Prepare Report', exact: true})).toBeEnabled()
})

test('confirmed location and live observations compose without another model run',async({page})=>{
 let analyses=0
 page.on('request',r=>{if(r.method()==='POST'&&/\/analysis$/.test(new URL(r.url()).pathname))analyses++})
 await locate(page)
 await page.getByLabel('I understand the models may be wrong').check()
 await page.getByRole('button',{name:'Analyze photo',exact:true}).click()
 await expect(page.getByRole('button',{name:'Analyze again'})).toBeEnabled()
 const original=await page.getByLabel('Issue description').inputValue()
 const description='A circular depression is visible in the asphalt beside a square metal cover. The depression has irregular edges and contains loose fragments. Cracks extend across the surrounding pavement. The cover sits within a lighter rectangular patch immediately to the left of the depression.'
 await page.getByLabel('Issue description').fill(description)
 const preview=page.getByLabel('Combined report preview')
 await expect(preview).toHaveText(`At SE 7th Avenue near the intersection: ${description}`)
 const notes='It is next to the library entrance. I noticed it this morning.'
 await page.getByLabel('Your observations').fill(notes)
 await expect(preview).toHaveText(`At SE 7th Avenue near the intersection: ${description}\n\nThe reporter states: "${notes}"`)
 await expect(page.getByLabel('Issue category')).toHaveValue('pothole')
 expect(analyses).toBe(1)
 await page.getByLabel('Your observations').fill('')
 await expect(preview).toHaveText(`At SE 7th Avenue near the intersection: ${description}`)
 await page.getByLabel('Your observations').fill(notes)
 await page.getByRole('button',{name:'Location',exact:false}).click()
 await page.getByLabel('Describe the location').fill('SE 7th Avenue beside the library')
 await page.getByRole('button',{name:'Confirm location'}).click()
 await expect(preview).toHaveText(`At SE 7th Avenue beside the library: ${description}\n\nThe reporter states: "${notes}"`)
 expect(analyses).toBe(1)
 await page.getByRole('button',{name:'Analyze again'}).click()
 await expect(page.getByRole('button',{name:'Analyze again'})).toBeEnabled()
 await expect(page.getByLabel('Issue description')).toHaveValue(description)
 await expect(page.getByLabel('Your observations')).toHaveValue(notes)
 await expect(page.getByText(original,{exact:false,selector:'.suggestions p'})).toBeVisible()
 expect(analyses).toBe(2)
 await page.getByRole('button',{name:'Continue to review'}).click()
 await expect(page.locator('#report-text')).toContainText(`The reporter states: "${notes}"`)
 await page.getByLabel('I reviewed the photo').check()
 await page.getByRole('button',{name:'Prepare Report',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Report Prepared',exact:true})).toBeVisible()
 const downloading=page.waitForEvent('download')
 await page.getByRole('link',{name:'Download text',exact:true}).click()
 const path=await (await downloading).path()
 const report=readFileSync(path!,'utf8')
 expect(report.split(notes)).toHaveLength(2)
 expect(report.split('The reporter states:')).toHaveLength(2)
 expect(report).toContain(`At SE 7th Avenue beside the library: ${description}`)
 expect(analyses).toBe(2)
})
