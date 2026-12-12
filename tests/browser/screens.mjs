// Visual check of every VitalMart page in one theme (used by tests/test_ui_theme.py).
//   node tests/browser/screens.mjs <baseUrl> <outDir> <colorScheme light|dark> <expect light|dark>
// For each page: full-page screenshot, background luminance of the app and of every large
// element (incl. the report iframe), and every network request (must stay on 127.0.0.1).
// v1.3: WCAG 2.1 AA contrast of every visible text (HTML text and SVG chart text: axes,
// legends, titles) against its effective background, in the page and in every iframe
// (the report): 4.5:1 for normal text, 3:1 for large text (≥ 24 px, or ≥ 18.66 px bold).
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

// Runs inside the page (and inside each iframe): self-contained, no closures.
const contrastScan = () => {
  const parse = (c) => {
    const m = (c || '').match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const [r, g, b, a = 1] = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
    return { r, g, b, a };
  };
  const blend = (fg, bg) => ({ r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a),
                               b: fg.b * fg.a + bg.b * (1 - fg.a), a: 1 });
  const L = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
                     return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const ratio = (a, b) => { const x = L(a), y = L(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const root = parse(getComputedStyle(document.querySelector('.stApp') || document.body).backgroundColor)
            || parse(getComputedStyle(document.documentElement).backgroundColor);
  // effective background: composite the ancestors' backgrounds from the root downwards
  const background = (el) => {
    const chain = [];
    const box = el.getBoundingClientRect();
    const cx = box.left + box.width / 2, cy = box.top + box.height / 2;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      const r = n.getBoundingClientRect();     // a background only counts where the text is drawn
      if (n !== el && !(cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom)) continue;
      if (cs.backgroundImage && cs.backgroundImage !== 'none' && !n.closest('svg')) return null;  // gradient/image: not measurable
      let c = parse(cs.backgroundColor);
      if (n.namespaceURI === 'http://www.w3.org/2000/svg' && n.tagName === 'svg') c = parse(n.style.background) || c;
      if (c && c.a > 0) chain.push(c);
      if (c && c.a >= 1) break;
    }
    let bg = (root && root.a > 0) ? { ...root, a: 1 } : { r: 255, g: 255, b: 255, a: 1 };
    for (const c of chain.reverse()) bg = blend(c, bg);
    return bg;
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return false;
    }
    return true;
  };
  const fails = []; let checked = 0;
  const check = (el, fg, text) => {
    const bg = background(el); if (!bg || !fg || fg.a === 0) return;
    const cs = getComputedStyle(el);
    const px = parseFloat(cs.fontSize), bold = Number(cs.fontWeight) >= 700;
    const need = (px >= 24 || (px >= 18.66 && bold)) ? 3 : 4.5;
    const cr = ratio(fg.a < 1 ? blend(fg, bg) : fg, bg); checked++;
    if (cr < need) fails.push({ text: text.slice(0, 50), tag: el.tagName, ratio: Math.round(cr * 100) / 100,
                               need, fg: cs.color, fill: cs.fill, bg: `rgb(${[bg.r, bg.g, bg.b].map(Math.round)})` });
  };
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('svg')) {
      if (el.tagName !== 'text' && el.tagName !== 'tspan') continue;
      if (el.tagName === 'text' && el.querySelector('tspan')) continue;
      const text = el.textContent.trim(); if (!text || !visible(el)) continue;
      const cs = getComputedStyle(el); const fg = parse(cs.fill);
      if (fg) fg.a *= Number(cs.fillOpacity || 1);
      check(el, fg, text);
      continue;
    }
    if (el.closest('button:disabled, [disabled], [aria-disabled="true"]')) continue;  // WCAG 1.4.3: inactive controls are exempt
    const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
    if (!own || !visible(el)) continue;
    if (el.closest('[aria-hidden="true"]') || getComputedStyle(el).fontFamily.includes('Material Symbols')) continue;  // icon ligatures
    check(el, parse(getComputedStyle(el).color), own);
  }
  return { checked, fails };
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
  const contrast = await page.evaluate(contrastScan);
  for (const f of page.frames()) {
    if (f === page.mainFrame()) continue;
    try { const r = await f.evaluate(contrastScan); contrast.checked += r.checked;
          contrast.fails.push(...r.fails.map((x) => ({ ...x, frame: true }))); } catch {}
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
                 frames: frames.length, errors, shot,
                 checked: contrast.checked, nlow: contrast.fails.length, low: contrast.fails.slice(0, 400) });
}
await browser.close();
console.log(JSON.stringify({ scheme, expect, external: [...external], results }));
