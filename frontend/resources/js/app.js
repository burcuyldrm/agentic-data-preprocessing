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
            if (res.status === 429 && !data?.error) {
                // Laravel's own throttle; backend limits already carry a message.
                const seconds = Number(res.headers.get('Retry-After')) || null;
                data = {
                    error: 'Çok fazla istek gönderildi. Lütfen ' + (seconds ? seconds + ' saniye sonra' : 'biraz bekleyip') + ' tekrar deneyin.',
                    retry_after: seconds,
                };
            }
            if (res.status === 413 && !data?.error) {
                data = { error: 'Dosya sunucunun yükleme sınırını aşıyor.' };
            }
            if (res.status === 419) {
                data = { error: 'Sayfanın oturum anahtarı eskidi. Sayfayı yenileyip tekrar deneyin.' };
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
        // Same rule as Labels::number(): no four decimals for values in the thousands.
        return Number(value).toFixed(Math.abs(value) >= 1000 ? Math.min(digits, 2) : digits);
    },

    time(ts) {
        if (!ts) {
            return '—';
        }
        const d = new Date(ts.replace(' ', 'T') + (/(Z|[+-]\d{2}:?\d{2})$/.test(ts) ? '' : 'Z'));
        return Number.isNaN(d.getTime()) ? ts : d.toLocaleTimeString('tr-TR');
    },

    datetime(ts) {
        if (!ts) {
            return '—';
        }
        const d = new Date(ts.replace(' ', 'T') + (/(Z|[+-]\d{2}:?\d{2})$/.test(ts) ? '' : 'Z'));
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

    /** Turkish label for a backend code; unknown codes are shown as they are. Maps: App\Support\Labels. */
    label(map, code) {
        return code ? (window.adiLabels?.[map]?.[code] ?? code) : '—';
    },

    /** A job waiting for a worker is "queued" even while its status is still "running". */
    jobStatus(job) {
        return job.phase === 'queued' && ['running', 'pending', 'queued'].includes(job.status) ? 'queued' : job.status;
    },

    license(candidate) {
        return candidate?.license ? 'Lisans: ' + candidate.license : 'Lisans bilgisi yok';
    },

    candidateSize(c) {
        if (c.row_count == null && c.feature_count == null) {
            return 'boyut bilinmiyor';
        }
        return (c.row_count ?? '?') + ' satır × ' + (c.feature_count ?? '?') + ' özellik';
    },

    /** Official source page; anything but an https address is ignored. */
    sourceUrl(c) {
        return /^https:\/\//i.test(c?.source_url ?? '') ? c.source_url : null;
    },

    sourceCounts(counts) {
        const names = { openml: 'OpenML', uci: 'UCI' };
        return Object.entries(counts || {}).map(([k, n]) => (names[k] || k) + ' ' + n).join(', ') || '—';
    },
};

/**
 * Page shell: off-canvas menu below the `lg` breakpoint. While it is open the main
 * content is inert, so keyboard focus stays in the menu; closing returns focus to the button.
 */
Alpine.data('appShell', () => ({
    open: false,

    init() {
        window.matchMedia('(min-width: 64rem)').addEventListener('change', (e) => {
            if (e.matches) {
                this.open = false;
            }
        });
    },

    show() {
        this.open = true;
        this.$nextTick(() => this.$refs.closeButton.focus());
    },

    close() {
        if (!this.open) {
            return;
        }
        this.open = false;
        this.$nextTick(() => this.$refs.openButton.focus());
    },
}));

Alpine.start();
