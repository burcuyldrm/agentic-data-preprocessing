@extends('layouts.app')

@section('title', 'Deneyim Belleği — ADI')
@section('page-title', 'Deneyim Belleği')
@section('page-subtitle', 'Yapılandırılmış deneyimler ve geri çağırmalar')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800">{{ $error }}</div>
@endif

@if($stats)
<div class="grid grid-cols-2 lg:grid-cols-6 gap-4 mb-6">
    @foreach([
        ['total', 'Toplam deneyim'], ['successful', 'Başarılı'], ['failed', 'Başarısız / reddedilen'],
        ['best_strategies', 'Çalıştırma en iyisi'], ['hits', 'Geri çağırma: hit'], ['misses', 'Geri çağırma: miss'],
    ] as [$key, $label])
    <div class="metric-card"><div class="metric-value">{{ $stats[$key] ?? 0 }}</div><div class="metric-label">{{ $label }}</div></div>
    @endforeach
</div>
<p class="text-[11px] text-gray-500 mb-5">
    Bellek, kullanıcılar arasında paylaşılan bir bilgi tabanıdır; yalnızca toplu profil tanımlayıcıları, strateji parametreleri ve çapraz doğrulama metrikleri saklanır (ham veri ve test sonuçları saklanmaz).
    Benzerlik: satır/özellik sayısı (log), sayısal oran, eksik oranı, dengesizlik, aykırı değer oranı, çarpıklık ve yüksek kardinalite oranı üzerinden ağırlıklı skor; eşik 0.80, ilk 3 deneyim. Aynı veri seti ve aynı içerik hash'i hariç tutulur.
</p>
@endif

<div x-data="memoryBrowser()" x-init="load()" x-cloak>
    <div class="card p-4 mb-4 flex flex-wrap items-end gap-3">
        <div class="flex-1 min-w-48">
            <label class="block text-[11px] text-gray-500 mb-1">Ara (veri seti / strateji)</label>
            <input type="text" x-model.debounce.400ms="q" @input="page = 0; load()" class="w-full border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
        </div>
        <div>
            <label class="block text-[11px] text-gray-500 mb-1">Görev</label>
            <select x-model="taskType" @change="page = 0; load()" class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
                <option value="">Tümü</option><option value="classification">Sınıflandırma</option><option value="regression">Regresyon</option>
            </select>
        </div>
        <div>
            <label class="block text-[11px] text-gray-500 mb-1">Durum</label>
            <select x-model="status" @change="page = 0; load()" class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
                <option value="">Tümü</option><option value="success">Başarılı</option><option value="failure">Başarısız / reddedilen</option>
            </select>
        </div>
        <label class="flex items-center gap-1.5 text-xs pb-2"><input type="checkbox" x-model="bestOnly" @change="page = 0; load()" class="rounded text-violet-600"> Yalnızca en iyi stratejiler</label>
    </div>

    <template x-if="error"><div class="p-3 mb-4 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700" x-text="error"></div></template>

    <div class="card overflow-hidden">
        <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-500">
                <tr>
                    <th class="px-3 py-2 text-left">#</th><th class="px-3 py-2 text-left">Veri seti</th><th class="px-3 py-2 text-left">Görev</th>
                    <th class="px-3 py-2 text-left">Mod / deneme</th><th class="px-3 py-2 text-left">Strateji</th><th class="px-3 py-2 text-left">Kaynak</th>
                    <th class="px-3 py-2 text-right">CV birincil</th><th class="px-3 py-2 text-right">Temel (ilk)</th><th class="px-3 py-2 text-left">Durum</th><th class="px-3 py-2 text-left">Tarih</th>
                </tr>
            </thead>
            <tbody class="divide-y divide-gray-50">
                <template x-if="!loading && items.length === 0">
                    <tr><td colspan="10" class="px-3 py-10 text-center text-gray-400">Bellekte kayıt yok. Mod C veya D ile tamamlanan analizler deneyim olarak kaydedilir.</td></tr>
                </template>
                <template x-for="e in items" :key="e.id">
                    <tr class="hover:bg-gray-50/60 cursor-pointer" @click="open(e.id)">
                        <td class="px-3 py-2 text-gray-400" x-text="e.id"></td>
                        <td class="px-3 py-2 font-medium" x-text="e.dataset_name || ('#' + e.dataset_id)"></td>
                        <td class="px-3 py-2" x-text="e.task_type === 'classification' ? 'Sınıflandırma' : 'Regresyon'"></td>
                        <td class="px-3 py-2" x-text="e.experiment_mode + ' / #' + e.attempt_number"></td>
                        <td class="px-3 py-2 font-mono text-[10px]" x-text="e.strategy ? Object.values(e.strategy).join(' · ') : '—'"></td>
                        <td class="px-3 py-2"><span class="px-1.5 py-0.5 rounded bg-violet-50 text-violet-700 text-[10px]" x-text="e.decision_source || '—'"></span></td>
                        <td class="px-3 py-2 text-right font-mono" x-text="e.primary_metric + ' ' + adi.fmt(e.cv_primary_score)"></td>
                        <td class="px-3 py-2 text-right font-mono text-gray-500" x-text="adi.fmt(e.baseline_cv_score)"></td>
                        <td class="px-3 py-2">
                            <span class="px-1.5 py-0.5 rounded text-[10px] font-semibold" :class="e.status === 'success' ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'" x-text="e.status"></span>
                            <span x-show="e.is_best_in_run" class="ml-1 text-[10px] text-violet-700 font-semibold">en iyi</span>
                        </td>
                        <td class="px-3 py-2 text-gray-500 whitespace-nowrap" x-text="adi.datetime(e.created_at)"></td>
                    </tr>
                </template>
            </tbody>
        </table>
        <div class="px-4 py-3 border-t border-gray-100 flex items-center justify-between text-xs text-gray-500">
            <span x-text="total + ' kayıt'"></span>
            <div class="flex gap-2">
                <button class="btn-secondary !py-1 !px-3 !text-xs" :disabled="page === 0" @click="page--; load()">← Önceki</button>
                <button class="btn-secondary !py-1 !px-3 !text-xs" :disabled="(page + 1) * limit >= total" @click="page++; load()">Sonraki →</button>
            </div>
        </div>
    </div>

    {{-- Detail drawer --}}
    <template x-if="detail">
        <div class="fixed inset-0 z-30 flex justify-end bg-black/20" @click.self="detail = null" @keydown.escape.window="detail = null">
            <div class="w-full max-w-lg bg-white h-full overflow-y-auto p-6 shadow-xl">
                <div class="flex justify-between items-start mb-4">
                    <h3 class="text-sm font-semibold text-gray-900" x-text="'Deneyim #' + detail.id + ' — ' + (detail.dataset_name || '')"></h3>
                    <button @click="detail = null" class="text-gray-400 hover:text-gray-600">✕</button>
                </div>
                <dl class="text-xs space-y-1.5">
                    <div class="flex justify-between"><dt class="text-gray-500">Analiz</dt><dd><a class="text-violet-600 hover:underline" :href="@js(url('/analysis')) + '/' + detail.analysis_run_id + '/report'" x-text="'#' + detail.analysis_run_id"></a></dd></div>
                    <div class="flex justify-between"><dt class="text-gray-500">Protokol</dt><dd class="font-mono text-[10px]" x-text="detail.protocol_version"></dd></div>
                    <div class="flex justify-between"><dt class="text-gray-500">CV katı / tohum</dt><dd x-text="detail.n_cv_splits + ' / ' + detail.random_seed"></dd></div>
                    <div class="flex justify-between"><dt class="text-gray-500">CV birincil / ikincil</dt><dd x-text="adi.fmt(detail.cv_primary_score) + ' / ' + adi.fmt(detail.cv_secondary_score)"></dd></div>
                    <div class="flex justify-between"><dt class="text-gray-500">Hata nedeni</dt><dd class="text-right" x-text="detail.failure_reason || '—'"></dd></div>
                </dl>
                <h4 class="text-xs font-semibold text-gray-700 mt-4 mb-1">Strateji</h4>
                <pre class="text-[10px] bg-gray-50 rounded p-2" x-text="JSON.stringify(detail.strategy, null, 2)"></pre>
                <h4 class="text-xs font-semibold text-gray-700 mt-4 mb-1">Profil tanımlayıcıları (benzerlik için)</h4>
                <pre class="text-[10px] bg-gray-50 rounded p-2" x-text="JSON.stringify(detail.profile_fingerprint, null, 2)"></pre>
                <h4 class="text-xs font-semibold text-gray-700 mt-4 mb-1">Geri çağıran analizleriniz</h4>
                <p class="text-[11px] text-gray-400" x-show="!(detail.retrieved_by || []).length">Henüz geri çağrılmadı.</p>
                <ul class="text-[11px] space-y-1">
                    <template x-for="r in (detail.retrieved_by || [])" :key="r.run_id">
                        <li><a class="text-violet-600 hover:underline" :href="@js(url('/analysis')) + '/' + r.run_id + '/report'" x-text="'#' + r.run_id"></a> — benzerlik <span x-text="adi.fmt(r.similarity, 3)"></span> · <span x-text="r.reason"></span></li>
                    </template>
                </ul>
            </div>
        </div>
    </template>
</div>
@endsection

@push('scripts')
<script>
function memoryBrowser() {
    return {
        items: [], total: 0, page: 0, limit: 25, q: '', taskType: '', status: '', bestOnly: false,
        loading: false, error: null, detail: null,
        async load() {
            this.loading = true;
            const params = new URLSearchParams({ limit: this.limit, offset: this.page * this.limit });
            if (this.q) { params.set('q', this.q); }
            if (this.taskType) { params.set('task_type', this.taskType); }
            if (this.status) { params.set('status', this.status); }
            if (this.bestOnly) { params.set('best_only', 'true'); }
            const res = await adi.request(@js(route('api.memory.experiences')) + '?' + params.toString());
            this.loading = false;
            if (!res.ok) { this.error = res.data?.error || 'Bellek kayıtları alınamadı.'; return; }
            this.error = null;
            this.items = res.data.items;
            this.total = res.data.total;
        },
        async open(id) {
            const res = await adi.request(@js(url('/api/memory/experiences')) + '/' + id);
            if (res.ok) { this.detail = res.data; } else { this.error = res.data?.error || 'Kayıt alınamadı.'; }
        },
    };
}
</script>
@endpush
