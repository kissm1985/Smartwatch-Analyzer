// Visual check of every VitalMart page in one theme (used by tests/test_ui_theme.py).
//   node tests/browser/screens.mjs <baseUrl> <outDir> <colorScheme light|dark> <expect light|dark>
// For each page: full-page screenshot, background luminance of the app and of every large
// element (incl. the report iframe), and every network request (must stay on 127.0.0.1).
// Prints one JSON line with the results.
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require('playwright')); } catch {
  ({ chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright'));
}

const [base, outDir, scheme, expect] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const PAGES = ['', 'Import', 'Adatminoseg', 'Esemenyek', 'Riport', 'Elemzo', 'Halado',
               'Nezetek', 'Export', 'SQL', 'Beallitasok', 'Nevjegy'];

function lum(rgb) {
  const m = rgb.match(/rgba?\(([^)]+)\)/); if (!m) return null;
  const [r, g, b, a = 1] = m[1].split(',').map(Number);
  if (a < 0.5) return null;                      // transparent: inherits the parent
  const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}

const scan = () => {
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width * r.height < 4000 || r.width < 40 || r.height < 20) continue;
    if (el.tagName === 'BUTTON' || el.closest('button')) continue;     // buttons: accent fill by design
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    out.push({ tag: el.tagName, tid: el.getAttribute('data-testid') || el.className?.toString?.().slice(0, 40),
               bg: cs.backgroundColor, color: cs.color });
  }
  return { app: getComputedStyle(document.querySelector('.stApp') || document.body).backgroundColor,
           elems: out };
};

const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
const page = await browser.newPage({ colorScheme: scheme, viewport: { width: 1366, height: 900 } });
const external = new Set();
page.on('request', (req) => {
  const u = req.url();
  if (!/^(https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?\/|data:|blob:|about:)/.test(u)) external.add(u);
});
const results = [];
for (const p of PAGES) {
  await page.goto(`${base}/${p}`, { waitUntil: 'networkidle' });
  await page.waitForSelector('[data-testid="stAppViewContainer"]');
  await page.waitForTimeout(2500);
  if (p === 'Riport') {
    const btn = page.getByRole('button', { name: /Riport készítése|Generate report/ });
    if (await btn.count()) { await btn.first().click(); await page.waitForTimeout(9000); }
  }
  const main = await page.evaluate(scan);
  const frames = [];
  for (const f of page.frames()) {
    if (f === page.mainFrame()) continue;
    try { frames.push(await f.evaluate(() => ({
      body: getComputedStyle(document.body).backgroundColor,
      text: getComputedStyle(document.body).color, len: document.body.innerText.length }))); } catch {}
  }
  const appLum = lum(main.app);
  const bad = [];
  for (const e of main.elems) {
    const l = lum(e.bg);
    if (l === null) continue;
    if (expect === 'dark' && l > 0.6) bad.push(e);            // white / very light blocks
    if (expect === 'light' && l < 0.05) bad.push(e);          // black blocks in light mode
  }
  for (const fr of frames) {
    const l = lum(fr.body); if (l === null || fr.len < 50) continue;
    if ((expect === 'dark' && l > 0.6) || (expect === 'light' && l < 0.05)) bad.push({ tag: 'IFRAME', bg: fr.body });
  }
  const shot = `${outDir}/${p || 'Attekintes'}-${expect}.png`;
  await page.screenshot({ path: shot, fullPage: true });
  const errors = await page.locator('[data-testid="stException"]').count();
  results.push({ page: p || 'Attekintes', app: main.app, appLum, bad: bad.slice(0, 5), nbad: bad.length,
                 frames: frames.length, errors, shot });
}
await browser.close();
console.log(JSON.stringify({ scheme, expect, external: [...external], results }));
