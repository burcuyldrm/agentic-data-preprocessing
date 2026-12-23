// Kuyruk, hız sınırı, kullanıcı izolasyonu, XSS ve gerçek OpenML araması (ağ gerekir).
import { WEB, PASSWORD, check, finish, jobDone, launch, makeCsv, newEmail, openPage, openUpload, register, screen, startAnalysis, upload } from './common.mjs';

const only = process.argv[2];
const browser = await launch();
const text = (p) => p.innerText('main');
const api = async (page, url) => { const r = await page.request.get(WEB + url, { headers: { Accept: 'application/json' } }); return { status: r.status(), body: await r.text() }; };

if (!only || only === 'kuyruk') {
    const page = await openPage(browser, 1280, 'kuyruk');
    await register(page, newEmail('kuyruk'));
    await openUpload(page);
    await upload(page, 'buyuk.csv', makeCsv(20000, { extra: 25 }));
    await page.waitForSelector('#na-6', { timeout: 90000 });
    const id = Number(await page.evaluate(() => Alpine.$data(document.querySelector('[x-data^="newAnalysis"]')).datasetId));
    // Dört iş aynı anda: MAX_CONCURRENT_JOBS=2 iken son ikisi sırada kalmalı.
    const ids = await page.evaluate(async (dataset_id) => {
        const out = [];
        for (const random_seed of [1, 2, 3, 4]) out.push((await adi.request('/api/jobs', { method: 'POST', body: { dataset_id, target: 'hedef', experiment_mode: 'ALL', max_attempts: 5, random_seed, llm_mode: 'deterministic' } })).data.job_id);
        return out;
    }, id);
    const states = await Promise.all(ids.map(async (j) => JSON.parse((await api(page, `/api/jobs/${j}`)).body)));
    check('4 işten 2 çalışıyor, 2 sırada', states.map((s) => s.phase).join() === 'running,running,queued,queued', states.map((s) => `${s.status}/${s.phase}`).join());
    check('sıradaki işte tüm ajanlar bekliyor', Object.values(states[3].agents).every((a) => a === 'waiting'), JSON.stringify(states[3].agents));
    for (const w of [375, 1280]) {
        await page.setViewportSize({ width: w, height: 860 }); page.tag = `kuyruk-${w}`;
        await page.goto(`${WEB}/analysis/${ids[3]}/workspace`); await page.waitForSelector('main [role=status]');
        await page.waitForTimeout(1200);
        const badge = (await page.locator('main [role=status]').first().textContent()).trim();
        check(`[${w}] çalışma alanı rozeti "Sırada"`, badge === 'Sırada', badge);
        await screen(page, 'calisma-alani-sirada');
        await page.goto(`${WEB}/analysis/history`);
        check(`[${w}] geçmişte sıradaki iş görünür`, (await text(page)).includes('Sırada'));
        await screen(page, 'gecmis-sirada');
        await page.goto(`${WEB}/dashboard`);
        check(`[${w}] panoda sıradaki iş görünür`, (await text(page)).includes('Sırada'));
        await screen(page, 'pano-sirada');
    }
    await page.goto(`${WEB}/analysis/${ids[3]}/workspace`);
    const final = await jobDone(page, 580000);
    check('sıradaki iş sayfa yenilenmeden tamamlanır', final === 'Tamamlandı', final);
    const end = await Promise.all(ids.map(async (j) => JSON.parse((await api(page, `/api/jobs/${j}`)).body)));
    check('dört iş de tamamlandı', end.every((s) => s.status === 'completed'), end.map((s) => s.status).join());
    console.log('  süreler:', end.map((s) => s.elapsed_seconds).join(', '));
    check('kuyruk: konsol temiz', page.problems.length === 0, page.problems.join(' | '));
}

if (!only || only === 'izolasyon') {
    const a = await openPage(browser, 1280, 'izolasyon-A');
    const b = await openPage(browser, 1280, 'izolasyon-B');
    const mailA = newEmail('sahip');
    await register(a, mailA); await register(b, newEmail('yabanci'));
    const secret = 'COKGIZLI_bordro.csv';
    const buffer = makeCsv(200, { cols: ['gizli_yas', 'gizli_maas', 'gizli_sehir', 'gizli_hedef'] });
    const job = await startAnalysis(a, { name: secret, buffer, target: 'gizli_hedef', mode: 'D' });
    await jobDone(a);
    const st = JSON.parse((await api(a, `/api/jobs/${job}`)).body);
    const leak = (s) => ['COKGIZLI', 'gizli_', mailA].filter((k) => s.includes(k));
    for (const u of [`/api/jobs/${job}`, `/api/datasets/${st.dataset_id}/preview`, `/api/datasets/${st.dataset_id}/profile?target=gizli_yas`, `/api/runs/${st.run_id}/export`, `/api/runs/${st.run_id}/export?format=csv`]) {
        const r = await api(b, u);
        check(`B → ${u.replace(job, '{iş}')} 404 ve sızıntısız`, r.status === 404 && !leak(r.body).length, `${r.status} ${leak(r.body)}`);
    }
    for (const u of [`/analysis/${job}/workspace`, `/analysis/${st.run_id}/report`, `/datasets/${st.dataset_id}/profile`, `/analysis/new?dataset_id=${st.dataset_id}`, '/analysis/history', `/analysis/history?dataset_id=${st.dataset_id}`, '/analysis/history?q=COKGIZLI', '/experiments', `/experiments?dataset_id=${st.dataset_id}`, '/memory', '/datasets', '/dashboard', '/analysis/workspace']) {
        await b.goto(WEB + u); await b.waitForTimeout(900);
        const found = leak(await b.content()).filter((k) => !(k === 'COKGIZLI' && u.includes('q=COKGIZLI')));
        check(`B ekranı ${u.replace(job, '{iş}')} sızıntısız`, !found.length, found.join());
    }
    await b.goto(`${WEB}/analysis/${job}/workspace`); await b.waitForTimeout(900); await screen(b, 'baskasinin-isi');
    await b.goto(`${WEB}/analysis/${st.run_id}/report`); await screen(b, 'baskasinin-raporu');
    // Aynı içerik, farklı ad
    const jobB = await startAnalysis(b, { name: 'benim_dosyam.csv', buffer, target: 'gizli_yas', mode: 'D' });
    await jobDone(b);
    const stB = JSON.parse((await api(b, `/api/jobs/${jobB}`)).body);
    for (const u of [`/api/jobs/${jobB}`, `/api/runs/${stB.run_id}/export`]) {
        const r = await api(b, u); check(`aynı içerik: ${u.replace(jobB, '{iş}')} A'nın adını/kimliğini göstermez`, !['COKGIZLI', mailA].some((k) => r.body.includes(k)));
    }
    for (const u of ['/datasets', '/memory', '/analysis/history', `/analysis/${stB.run_id}/report`]) {
        await b.goto(WEB + u); await b.waitForTimeout(900);
        const h = await b.content(); check(`aynı içerik: B ekranı ${u} A'nın adını göstermez`, !h.includes('COKGIZLI') && !h.includes(mailA));
    }
    await a.goto(`${WEB}/datasets`); check('A hâlâ kendi adını görür, B\'ninkini görmez', (await a.content()).includes(secret) && !(await a.content()).includes('benim_dosyam'));
    check('izolasyon: konsol temiz', !a.problems.length && !b.problems.length, [...a.problems, ...b.problems].join(' | '));
}

if (!only || only === 'xss') {
    const page = await openPage(browser, 1280, 'xss');
    await register(page, newEmail('xss'));
    const cols = ['<img src=x onerror=alert(1)>', '"><script>alert(2)</script>', "a'; DROP TABLE users;--", '{{7*7}}<svg onload=alert(3)>'];
    const name = '<img src=x onerror=alert(4)>.csv';
    const job = await startAnalysis(page, { name, buffer: makeCsv(200, { cols }), target: cols[3], mode: 'ALL' });
    await jobDone(page);
    const st = JSON.parse((await api(page, `/api/jobs/${job}`)).body);
    await page.evaluate(() => [...document.querySelectorAll('main button')].filter((e) => e.textContent.trim() === 'ayrıntı').forEach((e) => e.click()));
    await page.waitForTimeout(500);
    const q = encodeURIComponent('"><script>alert(5)</script>');
    for (const u of [`/analysis/${st.run_id}/report`, `/datasets/${st.dataset_id}/profile`, '/datasets', '/analysis/history', `/analysis/history?q=${q}&status=${q}&mode=${q}`, '/experiments', '/memory', '/dashboard', `/analysis/new?dataset_id=${st.dataset_id}`]) {
        await page.goto(WEB + u); await page.waitForTimeout(1200);
        const injected = await page.evaluate(() => document.querySelectorAll('main img[src="x"], main svg[onload]').length + [...document.scripts].filter((s) => /^alert\(/.test(s.textContent)).length);
        check(`XSS çalışmaz: ${u.slice(0, 50)}`, injected === 0 && page.dialogs.length === 0, `${injected} ${page.dialogs}`);
    }
    await page.goto(`${WEB}/analysis/${st.run_id}/report`); await screen(page, 'rapor');
    check('XSS: konsol temiz', page.problems.length === 0, page.problems.join(' | '));
}

if (!only || only === 'arama') {
    for (const width of [375, 1280]) {
        const page = await openPage(browser, width, 'arama');
        await register(page, newEmail('arama'));
        await page.goto(`${WEB}/analysis/new`);
        await page.fill('#na-1', 'breast cancer diagnosis classification');
        await page.getByText('Ara ve adayı ben seçeyim').click();
        await page.selectOption('#na-10', 'deterministic');
        await page.getByRole('button', { name: 'Adayları ara' }).click();
        await page.waitForSelector('input[name=candidate]', { timeout: 120000 });
        const list = await text(page);
        check(`[${width}] adaylarda lisans satırı`, /Lisans: |Lisans bilgisi yok/.test(list));
        console.log('  lisanslar:', [...new Set(list.match(/Lisans[^\n]*/g))].join(' | '));
        await screen(page, 'adaylar');
        const pick = page.locator('input[name=candidate][value="openml:15"]');
        await ((await pick.count()) ? pick : page.locator('input[name=candidate]').first()).check();
        await page.check('input[type=radio][value="ALL"]');
        await page.getByRole('button', { name: 'Analizi başlat' }).click();
        await page.waitForURL('**/workspace', { timeout: 120000 });
        const state = await jobDone(page);
        check(`[${width}] elle seçilen gerçek veri seti analizi tamamlanır`, state === 'Tamamlandı', state);
        const job = page.url().match(/analysis\/([^/]+)\//)[1];
        const st = JSON.parse((await api(page, `/api/jobs/${job}`)).body);
        console.log('  çalıştırmalar:', JSON.stringify(st.result.runs.map((r) => [r.mode, r.run_id, r.attempts, r.best_cv_score, r.termination_reason])));
        await page.goto(`${WEB}/analysis/${st.run_id}/report`); await screen(page, 'rapor-elle');
        console.log('  elle seçimde rapor lisans içeriyor mu:', /Lisans/.test(await text(page)));

        // Tam otonom yol
        await page.goto(`${WEB}/analysis/new`);
        await page.fill('#na-1', 'diabetes classification');
        await page.selectOption('#na-10', 'deterministic');
        await page.check('input[type=radio][value="D"]');
        await page.getByRole('button', { name: 'Analizi başlat' }).click();
        await page.waitForURL('**/workspace', { timeout: 120000 });
        const auto = await jobDone(page);
        check(`[${width}] otonom araştırma + analiz tamamlanır`, auto === 'Tamamlandı', auto);
        check(`[${width}] çalışma alanında lisans satırı`, /Lisans/.test(await text(page)));
        await screen(page, 'otonom-akis');
        await page.locator('main a[href$="/report"]').first().click(); await page.waitForURL('**/report');
        const rep = await text(page);
        check(`[${width}] raporda lisans satırı`, /Lisans/.test(rep));
        console.log('  rapor lisansı:', rep.match(/Lisans\s+[^\n]*/)?.[0].replace(/\s+/g, ' '));
        await screen(page, 'otonom-rapor');
        await page.goto(`${WEB}/datasets`);
        check(`[${width}] arama: konsol temiz`, page.problems.length === 0, page.problems.join(' | '));
        await page.context().close();
    }
}

if (!only || only === 'sinir') {
    const page = await openPage(browser, 375, 'sinir');
    const mail = newEmail('sinir');
    await register(page, mail);
    // Laravel sınırı: dakikada 10 yükleme
    await openUpload(page);
    let last = '';
    for (let i = 0; i < 11; i++) {
        await upload(page, `k${i}.csv`, Buffer.from('a,b\n1,2\n')); await page.waitForTimeout(600);
        last = (await page.locator('[role=alert]:visible').allInnerTexts()).join(' ');
    }
    check('Laravel 429 iletisi saniye içerir', /Çok fazla istek gönderildi\. Lütfen \d+ saniye/.test(last), last);
    await screen(page, 'yukleme-429');
    // Backend sınırı: aynı e-posta için dakikada 10 hatalı giriş
    const guest = await openPage(browser, 375, 'sinir-giris');
    await guest.goto(`${WEB}/login`);
    for (let i = 0; i < 11; i++) { await guest.fill('#email', mail); await guest.fill('#password', 'yanlisParola1'); await guest.click('button[type=submit]'); await guest.waitForLoadState('networkidle'); }
    const body = await guest.innerText('body');
    check('backend 429 iletisi giriş ekranında saniye içerir', /Çok fazla istek gönderildi\. Lütfen \d+ saniye/.test(body), body.slice(0, 300));
    await screen(guest, 'giris-429');
    await guest.fill('#email', mail); await guest.fill('#password', PASSWORD); await guest.click('button[type=submit]'); await guest.waitForLoadState('networkidle');
    console.log('  kilit sırasında doğru parola:', guest.url().endsWith('/dashboard') ? 'giriş yapıldı' : 'engellendi');
    check('sınır: konsol temiz', !page.problems.length && !guest.problems.length, [...page.problems, ...guest.problems].join(' | '));
}
if (!only || only === 'ortak-sinir') {
    // Bir kullanıcının yüklemeleri, aynı IP'deki başka kullanıcının aramasını kilitlememeli.
    const a = await openPage(browser, 1280, 'ortak-sinir-A');
    const b = await openPage(browser, 1280, 'ortak-sinir-B');
    await register(a, newEmail('a')); await register(b, newEmail('b'));
    const post = (p, url, body) => p.evaluate(async ([u, x]) => { const r = await adi.request(u, { method: 'POST', body: x }); return [r.status, r.data?.error]; }, [url, body]);
    for (let i = 0; i < 10; i++) await post(a, '/api/datasets/upload', {}); // 422: dosya yok, yine de sayılır
    const own = await post(a, '/api/research/register', {});
    const other = await post(b, '/api/research/search', {});
    check('yükleme sınırı aynı kullanıcının kayıt ucunu kilitlemez', own[0] !== 429, own.join(' '));
    check("A'nın sınırı B kullanıcısını kilitlemez", other[0] !== 429, other.join(' '));
}

// Yalnızca açıkça istenince: backend tests/e2e/fake_llm.py'ye bağlı olmalı (LLM_PROVIDER=openai, LLM_BASE_URL=yerel).
if (only === 'reddedilen') {
    for (const width of [375, 1280]) {
        const page = await openPage(browser, width, 'reddedilen');
        await register(page, newEmail('red'));
        // 20.000'den fazla eğitim satırında KNN önerisi reddedilir ve "invalid" olarak kaydedilir.
        const job = await startAnalysis(page, { name: 'genis.csv', buffer: makeCsv(26000), target: 'hedef', mode: 'C', llm: 'auto' });
        const state = await jobDone(page);
        check(`[${width}] reddedilen denemeye rağmen iş tamamlanır`, state === 'Tamamlandı', state);
        check(`[${width}] çalışma alanında "Geçersiz (reddedildi)"`, (await text(page)).includes('Geçersiz (reddedildi)'));
        await screen(page, 'akis');
        const st = JSON.parse((await api(page, `/api/jobs/${job}`)).body);
        const run = JSON.parse((await api(page, `/api/runs/${st.run_id}/export`)).body);
        console.log('  denemeler:', JSON.stringify(run.attempts.map((x) => [x.attempt_number, x.status, x.decision_source, x.cv_primary_score, x.error_message])), run.report.termination_reason, 'sağlayıcı çağrısı', run.report.total_provider_calls);
        check(`[${width}] API'de invalid deneme skorsuz`, run.attempts.some((x) => x.status === 'invalid' && x.cv_primary_score === null && x.error_message));
        await page.goto(`${WEB}/analysis/${st.run_id}/report`);
        check(`[${width}] raporda reddedilme nedeni`, /Geçersiz \(reddedildi\)/.test(await text(page)) && /KNN/.test(await text(page)));
        await screen(page, 'rapor');
        const csv = (await api(page, `/api/runs/${st.run_id}/export?format=csv`)).body;
        check(`[${width}] CSV'de formül etkisiz`, csv.includes("'=HYPERLINK") && !/(^|,|")=HYPERLINK/m.test(csv), csv.slice(0, 500));
        await page.goto(`${WEB}/memory`); await page.waitForSelector('tbody button'); await page.selectOption('#m-3', 'failure'); await page.waitForTimeout(1200);
        check(`[${width}] bellekte reddedilen süzgeci`, /Reddedildi/.test(await text(page)));
        await screen(page, 'bellek');
        check(`[${width}] LLM gerekçesindeki XSS çalışmaz, konsol temiz`, !page.dialogs.length && !page.problems.length, page.problems.join(' | '));
        await page.context().close();
    }
}

await browser.close();
finish();
