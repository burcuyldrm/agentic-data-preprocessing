// Backend kesintisi: analiz sürerken kapsayıcı öldürülür, yeniden başlatılır ve arayüzün toparlanması denetlenir.
// Kullanım: E2E_WEB_URL=... E2E_BACKEND_CONTAINER=<kapsayıcı> node outage.mjs
import { execFileSync } from 'node:child_process';
import { WEB, check, finish, launch, makeCsv, newEmail, openPage, register, screen, startAnalysis } from './common.mjs';

const container = process.env.E2E_BACKEND_CONTAINER;
if (!container) throw new Error('E2E_BACKEND_CONTAINER gerekli.');

const browser = await launch();
const page = await openPage(browser, 375, 'kesinti');
await register(page, newEmail('kesinti'));
await startAnalysis(page, { name: 'uzun.csv', buffer: makeCsv(20000, { extra: 25 }), target: 'hedef', mode: 'ALL' });
await page.waitForTimeout(3000);

execFileSync('docker', ['kill', container]);
await page.waitForTimeout(6000);
const alert = (await page.locator('[role=alert]:visible').allInnerTexts()).join(' ');
check('backend kapalıyken Türkçe bağlantı uyarısı', /ulaşılamadı/.test(alert), alert);
await screen(page, 'backend-kapali');

const login = await (await browser.newContext()).newPage();
await login.goto(`${WEB}/login`);
await login.fill('#email', 'x@example.com');
await login.fill('#password', 'Parola123!');
await login.click('button[type=submit]');
await login.waitForLoadState('networkidle');
check('girişte backend kapalı iletisi', /ulaşılamadı/.test(await login.innerText('body')));

execFileSync('docker', ['start', container]);
const recovered = await page.waitForFunction(
    () => /Yarıda kaldı/.test(document.querySelector('main [role=status]')?.textContent ?? ''), null, { timeout: 60000 },
).then(() => true, () => false);
check('yeniden başlatma sonrası iş "Yarıda kaldı" görünür', recovered);
await screen(page, 'yarida-kaldi');
check('konsol temiz', !page.problems.length, page.problems.join(' | '));

await browser.close();
finish();
