// Live theme switch from the Settings page (used by tests/test_ui_theme.py).
//   node tests/browser/switch.mjs <baseUrl> <targetMode light|dark>
// Opens Beállítások → Megjelenés, picks the mode, saves; the page reloads itself; prints the
// app background before and after, and after a fresh page load (persistence).
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const [base, target] = process.argv.slice(2);
const label = { light: 'Világos', dark: 'Sötét', system: 'Rendszer szerint' }[target];
const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
const page = await browser.newPage({ colorScheme: target === 'dark' ? 'light' : 'dark' });
const bg = () => page.evaluate(() => getComputedStyle(document.querySelector('.stApp')).backgroundColor);
await page.goto(`${base}/Beallitasok`, { waitUntil: 'networkidle' });
await page.waitForTimeout(2500);
const before = await bg();
await page.getByRole('tab', { name: 'Megjelenés' }).click();
await page.getByText(label, { exact: true }).click();
await page.getByRole('button', { name: 'Téma mentése' }).click();
await page.waitForTimeout(6000);                       // save → rerun → automatic reload
const after = await bg();
const fresh = await browser.newPage({ colorScheme: target === 'dark' ? 'light' : 'dark' });
await fresh.goto(`${base}/`, { waitUntil: 'networkidle' }); await fresh.waitForTimeout(2500);
const persisted = await fresh.evaluate(() => getComputedStyle(document.querySelector('.stApp')).backgroundColor);
await browser.close();
console.log(JSON.stringify({ before, after, persisted }));
