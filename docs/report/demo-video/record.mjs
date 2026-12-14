// Backup demo video for R3 (NBD-61). Drives https://recomart.azteac.com and records it.
// Run it with run.sh (see README.md). Parts: part1 (guest to admin), part1b (the new item
// before a retrain), part2 (after a retrain: the new item, /api/health, the R1 chart).
// Env: USER_EMAIL, USER_PASSWORD, ADMIN_EMAIL, ADMIN_PASSWORD, NEW_ITEM_TITLE; SKIP_ADMIN=1 for a trial run.
import { chromium } from 'playwright'
import fs from 'node:fs'

const SITE = 'https://recomart.azteac.com'
const part = process.argv[2]
const W = 1440, H = 900
const env = name => {
  if (!process.env[name]) throw new Error(`missing ${name}`)
  return process.env[name]
}

const OVERLAY = `
(() => {
  const add = () => {
    if (document.getElementById('__cap')) return
    const st = document.createElement('style')
    st.textContent = \`
      #__cap{position:fixed;left:0;right:0;bottom:0;z-index:2147483646;background:rgba(15,111,111,.94);color:#fff;
        font:600 22px/1.35 system-ui,Segoe UI,Arial,sans-serif;padding:14px 28px;text-align:center;letter-spacing:.2px;
        transition:opacity .3s;pointer-events:none}
      #__cap small{display:block;font-weight:400;font-size:16px;opacity:.9;margin-top:2px}
      #__cur{position:fixed;z-index:2147483647;width:22px;height:22px;pointer-events:none;left:-40px;top:-40px;
        background:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='22' height='22'><path d='M2 1 L2 18 L6.5 13.8 L9.6 20.5 L12.6 19.2 L9.6 12.6 L15.5 12.6 Z' fill='black' stroke='white' stroke-width='1.5'/></svg>") no-repeat}
      #__cur.down{transform:scale(.85)}\`
    document.head.appendChild(st)
    const cap = document.createElement('div'); cap.id = '__cap'; cap.style.opacity = 0
    const cur = document.createElement('div'); cur.id = '__cur'
    document.body.append(cap, cur)
    const p = window.__lastPointer
    if (p) { cur.style.left = p[0] + 'px'; cur.style.top = p[1] + 'px' }
  }
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', add) : add()
  window.addEventListener('mousemove', e => {
    window.__lastPointer = [e.clientX, e.clientY]
    const c = document.getElementById('__cur'); if (c) { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px' }
  }, true)
  window.addEventListener('mousedown', () => document.getElementById('__cur')?.classList.add('down'), true)
  window.addEventListener('mouseup', () => document.getElementById('__cur')?.classList.remove('down'), true)
  window.__caption = (t, s) => { add(); const c = document.getElementById('__cap')
    if (!t) { c.style.opacity = 0; return } c.innerHTML = t + (s ? '<small>' + s + '</small>' : ''); c.style.opacity = 1 }
})()`

const browser = await chromium.launch()
const context = await browser.newContext({
  viewport: { width: W, height: H },
  recordVideo: { dir: `videos/${part}`, size: { width: W, height: H } },
})
await context.addInitScript(OVERLAY)
const page = await context.newPage()
const pause = ms => page.waitForTimeout(ms)
let mouse = [W / 2, H / 2]

async function caption(text, sub = '') {
  await page.evaluate(([t, s]) => window.__caption(t, s), [text, sub])
}
async function moveTo(locator) {
  await locator.scrollIntoViewIfNeeded()
  const box = await locator.boundingBox()
  const x = box.x + box.width / 2, y = box.y + box.height / 2
  await page.mouse.move(x, y, { steps: 22 })
  mouse = [x, y]
  await pause(250)
}
async function click(locator) {
  await moveTo(locator)
  await page.mouse.down(); await pause(90); await page.mouse.up()
  await pause(500)
}
async function type(locator, text) {
  await click(locator)
  await locator.pressSequentially(text, { delay: 45 })
  await pause(250)
}
async function choose(locator, value) {
  await moveTo(locator)
  await locator.selectOption(value)
  await pause(500)
}
async function smoothScrollTo(locator, offset = 90) {
  await locator.evaluate((el, off) => {
    const y = el.getBoundingClientRect().top + window.scrollY - off
    window.scrollTo({ top: y, behavior: 'smooth' })
  }, offset)
  await pause(1300)
}
async function scrollBy(dy) {
  await page.evaluate(d => window.scrollBy({ top: d, behavior: 'smooth' }), dy)
  await pause(1100)
}
async function titleCard(html, ms) {
  await page.setContent(`<!doctype html><html><body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
    background:#F6F1E7;font-family:system-ui,Segoe UI,Arial,sans-serif;color:#0F2F2F">${html}</body></html>`)
  await pause(ms)
}
const img = file => `data:image/png;base64,${fs.readFileSync(file).toString('base64')}`
const dialog = name => page.getByRole('dialog', { name })
const row = title => page.locator('.rec-row').filter({ has: page.locator('.rec-row-title', { hasText: title }) })

async function signIn(email, password) {
  await click(page.getByRole('button', { name: 'Sign In', exact: true }).first())
  const d = dialog('Sign in')
  await type(d.locator('#auth-email'), email)
  await click(d.locator('#auth-password'))
  await d.locator('#auth-password').fill(password) // masked field, typed at once
  await pause(300)
  await click(d.getByRole('button', { name: 'Sign In', exact: true }))
  await d.waitFor({ state: 'detached' })
  await page.locator('.account-email').waitFor()
  await pause(1200)
}
async function signOut() {
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' })); await pause(900)
  await click(page.getByRole('button', { name: 'Sign Out' }))
  await pause(1000)
}
async function openFromSearch(query, exactTitle) {
  const products = page.locator('#products')
  await smoothScrollTo(products)
  const search = products.getByRole('searchbox', { name: 'Search' })
  await click(search)
  await search.fill('')
  await search.pressSequentially(query, { delay: 45 })
  const card = products.locator('.product-card').filter({ hasText: exactTitle }).first()
  await card.waitFor({ timeout: 20000 })
  await pause(1200)
  await click(card.getByRole('button', { name: 'View Item' }))
  await page.locator('.details-modal').waitFor()
  return page.locator('.details-modal')
}
async function showSimilar(modal, ms = 3500) {
  const sim = modal.locator('.similar-section')
  await modal.locator('.similar-grid .product-card').first().waitFor({ timeout: 20000 })
  await sim.evaluate(el => el.scrollIntoView({ behavior: 'smooth', block: 'center' }))
  await pause(1200)
  await moveTo(sim.locator('.product-card .reason').first())
  await pause(ms)
}

if (part === 'part1') {
  const userEmail = env('USER_EMAIL'), userPassword = env('USER_PASSWORD')

  // 0. Title
  await titleCard(`<div style="text-align:center;max-width:1100px">
      <div style="font-size:64px;font-weight:700;letter-spacing:-1px">Reco<span style="color:#0F6F6F">Mart</span></div>
      <div style="font-size:26px;margin:10px 0 26px">Recommendation &amp; Cloud project · live demo</div>
      <img src="${img('../figures/architecture.png')}" style="max-width:1050px;max-height:560px;border:1px solid #E4D9C4;background:#fff">
      <div style="font-size:18px;margin-top:18px;opacity:.8">Amazon Reviews 2023 · Grocery &amp; Gourmet Food · 15% user sample · time-based split ·
      5 containers on one EC2 server behind Cloudflare</div></div>`, 7000)

  // 1. Guest
  await page.goto(SITE, { waitUntil: 'networkidle' })
  await caption('Guest (signed out)', 'Only “Trending right now”: the popularity baseline, the same for everyone')
  await pause(1500)
  await smoothScrollTo(page.locator('#recommendations'))
  await moveTo(row('Trending right now').locator('.product-card').first())
  await pause(3500)

  // 2. Sign up: new user cold start
  await caption('Cold start: a new user with 0 ratings', 'Sign up with age group, gender and city')
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' })); await pause(900)
  await click(page.getByRole('button', { name: 'Sign Up', exact: true }).first())
  const su = dialog('Create account')
  await su.locator('#auth-city').waitFor()
  await type(su.locator('#auth-email'), userEmail)
  await click(su.locator('#auth-password')); await su.locator('#auth-password').fill(userPassword)
  await click(su.locator('#auth-confirm')); await su.locator('#auth-confirm').fill(userPassword)
  await choose(su.locator('#auth-age_group'), '25-34')
  await choose(su.locator('#auth-gender'), 'female')
  await choose(su.locator('#auth-city'), 'Cairo')
  await pause(600)
  await click(su.getByRole('button', { name: 'Create Account' }))
  await su.waitFor({ state: 'detached' })
  await row('Recommended for you').waitFor({ timeout: 20000 })
  await pause(800)
  await caption('New user, 0 ratings: “Recommended for you” = M1 demographic + popular',
    'The hybrid’s 0-ratings path. Reason: “Popular with people like you” (the demographics are artificial, so M1 shows the method)')
  await smoothScrollTo(page.locator('#recommendations'))
  await moveTo(row('Recommended for you').locator('.reason').first())
  await pause(3500)
  await moveTo(row('Trending right now').locator('.product-card').first())
  await pause(2000)

  // 3. Help Me Choose (M2)
  await caption('Help Me Choose: M2 knowledge-based', 'Coffee, up to $20. Ranked by a smoothed average rating, no history needed')
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' })); await pause(900)
  await click(page.locator('.nav-links').getByRole('button', { name: 'Help Me Choose' }))
  const hm = dialog('Help me choose')
  await choose(hm.locator('#help-category'), 'Coffee')
  await type(hm.locator('#help-max'), '20')
  await click(hm.getByRole('button', { name: 'Find Products' }))
  await hm.locator('.help-result-item').first().waitFor({ timeout: 20000 })
  await pause(800)
  await moveTo(hm.locator('.help-result-item').first())
  await pause(1500)
  await moveTo(hm.locator('.help-result-item').nth(3))
  await pause(2500)
  await click(hm.getByRole('button', { name: 'Close' }))

  // 4. Item page: M3 similar items
  await caption('Item page: “Similar items” from M3 content-based', 'TF-IDF on title, category, brand and description + cosine similarity. Works from item text alone')
  let modal = await openFromSearch('death wish coffee', 'Death Wish Coffee Blue and Buried')
  await pause(2500)
  await showSimilar(modal, 4000)
  await click(modal.getByRole('button', { name: 'Close' }))

  // 5. Rate 5 coffee items, recommendations change with no retraining
  await caption('Rate 5 coffee items with 5 stars', 'Each rating is saved at once (PUT /items/{id}/rating)')
  const products = page.locator('#products')
  await smoothScrollTo(products)
  await click(products.getByRole('searchbox', { name: 'Search' }))
  await products.getByRole('searchbox', { name: 'Search' }).fill('')
  await choose(products.getByRole('combobox', { name: 'Category' }), 'Coffee')
  await pause(1500)
  for (let i = 0; i < 5; i++) {
    const card = products.locator('.product-card').nth(i)
    await click(card.getByRole('button', { name: 'View Item' }))
    modal = page.locator('.details-modal')
    await modal.waitFor()
    const star5 = modal.getByRole('radio', { name: '5 stars' })
    await star5.waitFor()
    await pause(700)
    await click(star5)
    await modal.getByText('Your recommendations are updated').waitFor({ timeout: 15000 })
    await pause(1100)
    await click(modal.getByRole('button', { name: 'Close' }))
    await pause(400)
  }
  await caption('Back to Home: the lists changed, with no retraining',
    '“Picked for you based on your taste” (M5 fold-in) and “Similar to items you rated highly” (M3), plus a new “Picked for you” row')
  await smoothScrollTo(page.locator('#recommendations'))
  await page.locator('.account-email small', { hasText: '5 ratings' }).waitFor({ timeout: 15000 })
  await row('Picked for you based on your taste').waitFor({ timeout: 20000 })
  await pause(1000)
  const hyb = row('Recommended for you')
  await moveTo(hyb.locator('.reason', { hasText: 'Picked for you based on your taste' }).first())
  await pause(2500)
  await moveTo(hyb.locator('.reason', { hasText: 'Similar to items you rated highly' }).first())
  await pause(2500)
  await smoothScrollTo(row('Picked for you based on your taste'), 140)
  await moveTo(row('Picked for you based on your taste').locator('.product-card').first())
  await pause(3000)
  await signOut()
  if (process.env.SKIP_ADMIN) { await context.close(); await browser.close(); console.log('trial done'); process.exit(0) }

  // 6. Admin adds a new item: item cold start
  await caption('Item cold start: the admin adds a new product', 'Signed in with the admin account')
  await signIn(env('ADMIN_EMAIL'), env('ADMIN_PASSWORD'))
  await click(page.locator('.nav-links').getByRole('button', { name: 'Admin' }))
  const ad = dialog('Add new product')
  const newTitle = env('NEW_ITEM_TITLE')
  await type(ad.locator('#admin-title'), newTitle)
  await type(ad.locator('#admin-category'), 'Grocery & Gourmet Food > Beverages > Coffee > Ground Coffee')
  await type(ad.locator('#admin-brand'), 'RecoMart Roasters')
  await type(ad.locator('#admin-price'), '11.99')
  await type(ad.locator('#admin-description'),
    'Medium roast ground coffee from Colombian Supremo arabica beans. Smooth and balanced with notes of caramel and cocoa. 12 oz bag.')
  await click(ad.getByRole('button', { name: 'Add Product' }))
  await ad.locator('.notice.success').waitFor({ timeout: 20000 })
  const addedText = await ad.locator('.notice.success').textContent()
  fs.writeFileSync('videos/new-item.txt', addedText)
  await pause(2500)
  await click(ad.getByRole('button', { name: 'Close' }))
  await caption('The new item can be found and rated at once', 'New items get ids from 1,000,000,000 up')
  modal = await openFromSearch('RecoMart Roasters', newTitle)
  await pause(2000)
  await caption('Before a retrain: “Similar items” come from the same category',
    'M3 has not seen this item yet, so the API falls back to the most-rated items of its category')
  await showSimilar(modal, 5000)
  await click(modal.getByRole('button', { name: 'Close' }))
  await caption('')
  await pause(500)
} else if (part === 'part1b') {
  const newTitle = env('NEW_ITEM_TITLE')
  await page.goto(SITE, { waitUntil: 'networkidle' })
  await caption('The new item can be found and opened at once', 'New items get ids from 1,000,000,000 up, and can be rated straight away')
  await pause(1500)
  const modal = await openFromSearch('RecoMart Roasters', newTitle)
  await pause(2500)
  await caption('Before a retrain: “Similar items” come from the same category',
    'M3 has not seen this item yet, so the API falls back to the most-rated items of its category')
  await showSimilar(modal, 5000)
  await click(modal.getByRole('button', { name: 'Close' }))
  await pause(500)
} else if (part === 'part2') {
  const newTitle = env('NEW_ITEM_TITLE')
  await titleCard(`<div style="text-align:center"><div style="font-size:44px;font-weight:700;color:#0F6F6F">After one retrain</div>
    <div style="font-size:24px;margin-top:14px">docker compose run --rm trainer · about 5 minutes · the API switches to the new models within 30 s</div>
    <div style="font-size:18px;margin-top:10px;opacity:.75">(Never during the live demo: it uses both CPUs)</div></div>`, 5000)
  await page.goto(SITE, { waitUntil: 'networkidle' })
  await caption('After the retrain, M3 knows the new item', 'Its “Similar items” now come from M3: “Similar to this item”, with no ratings needed')
  const modal = await openFromSearch('RecoMart Roasters', newTitle)
  await pause(2000)
  await showSimilar(modal, 5000)
  await click(modal.getByRole('button', { name: 'Close' }))

  await caption('The server: GET /api/health', 'Database and models loaded, with the model version from the retrain')
  await page.goto(`${SITE}/api/health`, { waitUntil: 'load' })
  await page.evaluate(() => { document.body.style.zoom = '2.2'; document.body.style.padding = '30px'; document.body.style.whiteSpace = 'pre-wrap' })
  await caption('The server: GET /api/health', 'Database and models loaded, with the model version from the retrain')
  await pause(5000)

  await titleCard(`<div style="text-align:center">
    <div style="font-size:30px;font-weight:700;margin-bottom:14px">R1 results on the test set: NDCG@10</div>
    <img src="${img('../figures/r1-ndcg10.png')}" style="max-width:1150px;max-height:640px;background:#fff;border:1px solid #E4D9C4">
    <div style="font-size:20px;margin-top:16px">Hybrid 0.0148: about 16% above the best single model (M3, 0.0127) and 3 times popularity ·
    M5 has the best RMSE (1.2919)</div></div>`, 9000)
} else {
  throw new Error('part must be part1 or part2')
}

const video = page.video()
await context.close()
await browser.close()
console.log('video', await video.path())
