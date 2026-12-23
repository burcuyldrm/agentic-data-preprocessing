import Alpine from 'alpinejs';
import Chart from 'chart.js/auto';

window.Alpine = Alpine;
window.Chart = Chart;

/**
 * Shared helpers for Blade/Alpine pages.
 * All calls go to same-origin Laravel routes; the API token never reaches the browser.
 */
window.adi = {
    csrf() {
        return document.querySelector('meta[name="csrf-token"]')?.content ?? '';
    },

    /**
     * fetch() wrapper returning { ok, status, data }. Never throws for HTTP errors.
     */
    async request(url, { method = 'GET', body = null, timeoutMs = 30000, form = false } = {}) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeoutMs);
        const headers = { Accept: 'application/json', 'X-CSRF-TOKEN': this.csrf(), 'X-Requested-With': 'XMLHttpRequest' };
        if (body && !form) {
            headers['Content-Type'] = 'application/json';
        }
        try {
            const res = await fetch(url, {
                method,
                headers,
                body: body ? (form ? body : JSON.stringify(body)) : null,
                signal: controller.signal,
                credentials: 'same-origin',
            });
            let data = null;
            try {
                data = await res.json();
            } catch (e) {
                data = null;
            }
            if (res.status === 401 && data?.login_url) {
                window.location.href = data.login_url;
            }
            if (res.status === 422 && data?.errors) {
                data.error = Object.values(data.errors).flat().join(' ');
            }
            return { ok: res.ok, status: res.status, data };
        } catch (e) {
            return {
                ok: false,
                status: 0,
                data: { error: e.name === 'AbortError' ? 'İstek zaman aşımına uğradı.' : 'Sunucuya bağlanılamadı.' },
            };
        } finally {
            clearTimeout(timer);
        }
    },

    fmt(value, digits = 4) {
        if (value === null || value === undefined || Number.isNaN(Number(value))) {
            return '—';
        }
        return Number(value).toFixed(digits);
    },

    time(ts) {
        if (!ts) {
            return '—';
        }
        const d = new Date(ts.replace(' ', 'T') + (ts.endsWith('Z') ? '' : 'Z'));
        return Number.isNaN(d.getTime()) ? ts : d.toLocaleTimeString('tr-TR');
    },

    datetime(ts) {
        if (!ts) {
            return '—';
        }
        const d = new Date(ts.replace(' ', 'T') + (ts.endsWith('Z') ? '' : 'Z'));
        return Number.isNaN(d.getTime()) ? ts : d.toLocaleString('tr-TR');
    },

    agentLabels: {
        orchestrator: 'Orkestratör',
        research: 'Araştırma Ajanı',
        analysis: 'Analiz & Ön İşleme Ajanı',
        evaluation: 'Değerlendirme & Öz-Düzeltme Ajanı',
        memory: 'Deneyim Belleği',
    },

    stateLabels: {
        waiting: 'Bekliyor',
        running: 'Çalışıyor',
        completed: 'Tamamlandı',
        failed: 'Başarısız',
        skipped: 'Atlandı',
    },

    terminationLabels: {
        completed: 'Tamamlandı (tek deneme)',
        max_attempts_reached: 'Maksimum deneme sayısına ulaşıldı',
        time_limit_reached: 'Süre sınırına ulaşıldı',
        llm_call_limit_reached: 'LLM çağrı bütçesi tükendi',
        strategies_exhausted: 'Yeni strateji kalmadı',
        early_stopping: 'Erken durdurma (2 iyileşmeyen deneme)',
        consecutive_failures: 'Ardışık başarısız denemeler',
        evaluation_failed: 'Değerlendirme başarısız',
        no_suitable_dataset: 'Uygun veri seti bulunamadı',
        research_failed: 'Araştırma başarısız',
        dataset_missing: 'Veri seti dosyası bulunamadı',
        target_missing: 'Hedef değişken belirlenemedi',
        llm_configuration_error: 'LLM yapılandırma hatası',
        workflow_error: 'Beklenmeyen iş akışı hatası',
        interrupted: 'Backend yeniden başlatıldı (yarıda kaldı)',
    },

    modeLabels: {
        A: 'Mod A — Sabit temel ön işleme',
        B: 'Mod B — Kural tabanlı strateji',
        C: 'Mod C — LLM + geri bildirim döngüsü',
        D: 'Mod D — LLM + deneyim belleği',
        ALL: 'A/B/C/D toplu karşılaştırma',
    },
};

Alpine.start();
