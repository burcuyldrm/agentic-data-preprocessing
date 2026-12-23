// Kritik yolculuk: kayıt → giriş → yükleme → A/B/C/D → rapor → geçmiş → karşılaştırma → çıkış.
import { WEB, PASSWORD, check, finish, jobDone, launch, makeCsv, newEmail, openPage, openUpload, register, screen, startAnalysis, upload } from './common.mjs';

const browser = await launch();
for (const width of [375, 1280]) {
    const page = await openPage(browser, width, 'yolculuk');
    const t = (n) => `[${page.tag}] ${n}`;
    const email = newEmail('qa');

    await page.goto(`${WEB}/dashboard`);
    check(t('girişsiz sayfa girişe yönlenir'), page.url().endsWith('/login'), page.url());
    await screen(page, '01-giris');
    await register(page, email);
    await screen(page, '02-bos-pano');
    for (const [n, u] of [['03-bos-gecmis', '/analysis/history'], ['04-bos-karsilastirma', '/experiments'], ['05-bos-veri', '/datasets']]) {
        await page.goto(WEB + u); await screen(page, n);
    }

    // Çıkış, hatalı giriş, doğru giriş
    const logout = async () => {
        await page.goto(`${WEB}/dashboard`);
        if (width < 1024) { await page.getByRole('button', { name: 'Menüyü aç' }).click(); await page.waitForTimeout(400); }
        await page.locator('form[action$="/logout"] button').first().click();
        await page.waitForURL('**/login');
    };
    await logout();
    await page.fill('#email', email); await page.fill('#password', 'yanlisParola1'); await page.click('button[type=submit]');
    await page.waitForTimeout(800);
    check(t('hatalı girişte Türkçe hata, oturum yok'), page.url().endsWith('/login') && /hatalı|geçersiz|yanlış/i.test(await page.innerText('body')), (await page.innerText('body')).slice(0, 300));
    await screen(page, '06-hatali-giris');
    await page.fill('#email', email); await page.fill('#password', PASSWORD); await page.click('button[type=submit]');
    await page.waitForURL('**/dashboard');

    // Hatalı dosyalar
    await openUpload(page);
    const alert = async () => (await page.locator('[role=alert]:visible').allInnerTexts()).join(' ');
    await upload(page, 'veri.xlsx', Buffer.from('PK')); await page.waitForTimeout(300);
    check(t('yanlış uzantı reddedilir'), /Yalnızca CSV/.test(await alert()), await alert());
    await upload(page, 'bos.csv', Buffer.alloc(0)); await page.waitForTimeout(300);
    check(t('boş dosya reddedilir'), /boş/.test(await alert()), await alert());
    await upload(page, 'bozuk.csv', Buffer.from('a,b\n"1,2\n' + '3,4\n'.repeat(30))); await page.waitForTimeout(1500);
    check(t('bozuk CSV reddedilir'), /CSV/.test(await alert()), await alert());
    await screen(page, '07-bozuk-csv');

    // A/B/C/D
    const name = `müşteri verisi ${width}.csv`;
    const job = await startAnalysis(page, { name, buffer: makeCsv(300, { cols: ['yaş', 'gelir düzeyi', 'şehir', 'İLÇE hedefi'] }), target: 'İLÇE hedefi', mode: 'ALL' });
    await screen(page, '08-akis-basladi');
    const state = await jobDone(page);
    check(t('A/B/C/D işi tamamlanır'), state === 'Tamamlandı', state);
    await screen(page, '09-akis-bitti');
    const events = await page.locator('[x-ref=timeline] > div').count();
    check(t('olay akışı dolu'), events > 20, `${events} olay`);
    const status = await (await page.request.get(`${WEB}/api/jobs/${job}`)).json();
    const runs = status.result.runs;
    check(t('dört mod da tamamlandı'), runs.map((r) => r.mode + r.status).join() === 'Acompleted,Bcompleted,Ccompleted,Dcompleted', JSON.stringify(runs.map((r) => [r.mode, r.status])));

    for (const run of runs) {
        await page.goto(`${WEB}/analysis/${run.run_id}/report`);
        const text = await page.innerText('main');
        check(t(`rapor ${run.mode}: hedef, CV ve test skoru görünür`), text.includes('İLÇE hedefi') && text.includes(run.best_cv_score.toFixed(4)) && /Held-out test/i.test(text));
        await screen(page, `10-rapor-${run.mode}`);
    }
    const last = runs[3];
    const json = await page.request.get(`${WEB}/api/runs/${last.run_id}/export`);
    const body = await json.json();
    check(t('JSON indirme'), json.headers()['content-disposition']?.includes('attachment') && body.attempts.length === last.attempts, JSON.stringify(json.headers()));
    const csv = await page.request.get(`${WEB}/api/runs/${last.run_id}/export?format=csv`);
    const csvText = await csv.text();
    check(t('CSV indirme'), csv.headers()['content-type'].includes('text/csv') && csvText.split('\n').filter((l) => /^\d+,/.test(l)).length === last.attempts, csvText.slice(0, 200));
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'JSON indir' }).click()]);
    check(t('JSON düğmesi dosya indirir'), download.suggestedFilename() === `adi-analysis-${last.run_id}.json`, download.suggestedFilename());

    await page.goto(`${WEB}/analysis/history`);
    check(t('geçmişte veri seti adı ve 4 çalıştırma'), (await page.innerText('main')).includes(name) && (await page.locator(`main a[href$="/report"]`).evaluateAll((a) => new Set(a.map((x) => x.href)).size)) === 4);
    await screen(page, '11-gecmis');
    await page.goto(`${WEB}/analysis/history?mode=D`);
    check(t('mod süzgeci'), (await page.locator(`main a[href$="/report"]`).evaluateAll((a) => new Set(a.map((x) => x.href)).size)) === 1);
    await page.goto(`${WEB}/experiments`);
    check(t('karşılaştırmada dört mod'), (await page.innerText('main')).includes('Dört mod tamamlandı'));
    await screen(page, '12-karsilastirma');
    await page.goto(`${WEB}/memory`); await page.waitForSelector('tbody button');
    await screen(page, '13-bellek');
    await page.locator('tbody button').first().click(); await page.waitForTimeout(700);
    await screen(page, '14-bellek-ayrinti');
    await page.goto(`${WEB}/system`); await page.waitForTimeout(700);
    const sys = await page.innerText('main');
    check(t('sistem ekranı sağlayıcıyı gösterir, sır göstermez'), /rule_based|stub|openai/i.test(sys) && !/qa-test-secret|eyJ[A-Za-z0-9]/.test(sys));
    await screen(page, '15-sistem');
    await page.goto(`${WEB}/datasets`); await screen(page, '16-veri-setleri');
    await page.goto(`${WEB}/datasets/${status.dataset_id}/profile`); await page.waitForTimeout(2000); await screen(page, '17-profil');
    await page.goto(`${WEB}/dashboard`); await screen(page, '18-pano');

    // JWT tarayıcıya hiç gitmemeli
    // (Laravel'in şifreli çerezi de "eyJ" ile başlar; bu yüzden üç parçalı JWT biçimi aranır.)
    const jwt = /eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+/;
    const cookies = (await page.context().cookies()).map((c) => decodeURIComponent(c.value) + Buffer.from(decodeURIComponent(c.value), 'base64').toString()).join(' ');
    const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]) + document.documentElement.innerHTML);
    const leaked = jwt.test(cookies) || jwt.test(stored);
    check(t('API jetonu tarayıcıda yok'), !leaked);

    await logout();
    await page.goto(`${WEB}/analysis/${last.run_id}/report`);
    check(t('çıkıştan sonra rapor kapalı'), page.url().includes('/login'), page.url());
    const after = await page.request.get(`${WEB}/api/jobs/${job}`, { headers: { Accept: 'application/json' } });
    check(t('çıkıştan sonra JSON uçları 401'), after.status() === 401, String(after.status()));
    check(t('beklenmeyen konsol hatası yok'), page.problems.length === 0, page.problems.join(' | '));
    check(t('XSS/iletişim kutusu yok'), page.dialogs.length === 0);
    console.log('  beklenen HTTP hata kayıtları:', page.httpErrors.length, [...new Set(page.httpErrors)].join(' | '));
    await page.context().close();
}
await browser.close();
finish();
