// Ortak yardımcılar: tarayıcı, yatay taşma ve konsol denetimi, demo CSV üretimi.
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

export const WEB = process.env.E2E_WEB_URL ?? 'http://127.0.0.1:8022';
const OUT = process.env.E2E_ARTIFACT_DIR ?? fs.mkdtempSync('/tmp/adi-e2e-');
fs.mkdirSync(OUT, { recursive: true });

export const results = [];
export function check(name, ok, detail = '') {
    results.push({ name, ok: !!ok, detail });
    console.log(`${ok ? 'GEÇTİ ' : 'KALDI '} ${name}${detail && !ok ? ' — ' + detail : ''}`);
}

export function finish() {
    const failed = results.filter((r) => !r.ok);
    console.log(`\n${results.length - failed.length}/${results.length} denetim geçti`);
    process.exitCode = failed.length ? 1 : 0;
}

// E2E_BROWSER: kurulu bir Chromium yolu (yoksa Playwright kendi indirdiğini kullanır).
export const launch = () => chromium.launch({ executablePath: process.env.E2E_BROWSER || undefined });

/** Yeni bağlam. Beklenen 4xx yanıtlarının tarayıcı kaydı dışında her konsol hatası toplanır. */
export async function openPage(browser, width, tag) {
    const ctx = await browser.newContext({ viewport: { width, height: width < 500 ? 812 : 860 }, hasTouch: width < 500 });
    const page = await ctx.newPage();
    page.tag = `${tag}-${width}`;
    page.problems = [];
    page.httpErrors = [];
    page.dialogs = [];
    page.on('console', (m) => {
        if (!['error', 'warning'].includes(m.type())) return;
        (/Failed to load resource/.test(m.text()) ? page.httpErrors : page.problems).push(`${page.url()} ${m.text()}`);
    });
    page.on('pageerror', (e) => page.problems.push(`${page.url()} PAGEERROR ${e.message}`));
    page.on('dialog', async (d) => { page.dialogs.push(d.message()); await d.dismiss(); });
    return page;
}

/** Ekran görüntüsü alır ve sayfanın yatay taşmadığını doğrular. */
export async function screen(page, name) {
    await page.waitForTimeout(500);
    const box = await page.evaluate(() => {
        const cw = document.documentElement.clientWidth;
        const off = [...document.querySelectorAll('body *')].filter((e) => {
            const r = e.getBoundingClientRect();
            if (r.width === 0 || r.right <= cw + 1 || getComputedStyle(e).position === 'fixed') return false;
            for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
                if (['auto', 'hidden', 'scroll'].includes(getComputedStyle(p).overflowX)) return false;
            }
            return true;
        }).slice(0, 4).map((e) => `${e.tagName}.${String(e.className).slice(0, 50)}`);
        return { sw: document.documentElement.scrollWidth, cw, off };
    });
    check(`[${page.tag}] ${name}: yatay taşma yok`, box.sw <= box.cw, JSON.stringify(box));
    await page.screenshot({ path: path.join(OUT, `${page.tag}-${name}.png`), fullPage: true });
}

export const newEmail = (p) => `${p}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;
export const PASSWORD = 'Parola123!';

export async function register(page, email) {
    await page.goto(`${WEB}/register`);
    await page.fill('#email', email);
    await page.fill('#password', PASSWORD);
    await page.fill('#password_confirmation', PASSWORD);
    await page.click('button[type=submit]');
    await page.waitForURL('**/dashboard');
}

/** Sınıflandırma CSV'si. `cols`: sayısal, sayısal, kategorik, hedef. */
export function makeCsv(rows, { cols = ['yas', 'gelir', 'sehir', 'hedef'], extra = 0, seed = Math.random() } = {}) {
    let s = Math.floor(seed * 2 ** 31) || 1;
    const rnd = () => (s = (s * 48271) % 2147483647) / 2147483647;
    const q = (v) => (/[",\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v);
    const names = [...cols.slice(0, 3), ...Array.from({ length: extra }, (_, i) => `ek_${i}`), cols[3]];
    const lines = [names.map(q).join(',')];
    for (let i = 0; i < rows; i++) {
        const a = 18 + Math.floor(rnd() * 60);
        const g = 1000 + Math.floor(rnd() * 9000);
        const more = Array.from({ length: extra }, () => (rnd() * 100).toFixed(4));
        lines.push([rnd() < 0.1 ? '' : a, g, ['Ankara', 'İzmir', 'Muş'][Math.floor(rnd() * 3)], ...more, a + g / 200 + rnd() * 20 > 75 ? 'evet' : 'hayir'].join(','));
    }
    return Buffer.from(lines.join('\n') + '\n', 'utf8');
}

export async function openUpload(page) {
    await page.goto(`${WEB}/analysis/new`);
    await page.getByText('Kayıtlı veri seti veya CSV yükleme').click();
    await page.getByText('CSV yükle', { exact: true }).click();
}

export async function upload(page, name, buffer) {
    await page.setInputFiles('input[type=file]', { name, mimeType: 'text/csv', buffer });
}

/** CSV yükler, hedefi ve modu seçer, analizi başlatır; iş kimliğini döndürür. */
export async function startAnalysis(page, { name, buffer, target, mode, llm = 'deterministic', attempts = 5 }) {
    await openUpload(page);
    await upload(page, name, buffer);
    await page.waitForSelector('#na-6', { timeout: 60000 });
    await page.selectOption('#na-6', target);
    await page.check(`input[type=radio][value="${mode}"]`);
    await page.selectOption('#na-10', llm);
    await page.fill('#na-8', String(attempts));
    await page.getByRole('button', { name: 'Analizi başlat' }).click();
    await page.waitForURL('**/workspace');
    return page.url().match(/analysis\/([^/]+)\/workspace/)[1];
}

export async function jobDone(page, timeout = 240000) {
    await page.waitForFunction(() => /Tamamlandı|Başarısız|Yarıda/.test(document.querySelector('main [role=status]')?.textContent ?? ''), null, { timeout });
    return (await page.locator('main [role=status]').first().textContent()).trim();
}
