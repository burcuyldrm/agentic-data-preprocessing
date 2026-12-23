@extends('layouts.app')

@section('title', 'Veri Profili — ADI')
@section('page-title', 'Veri Profili')
@section('page-subtitle', $dataset['name'] ?? 'Veri seti #'.$id)

@section('header-actions')
@if(!empty($dataset) && ($dataset['file_available'] ?? true))
<a href="{{ route('analysis.create', ['dataset_id' => $id]) }}" class="btn-primary">Bu veri setini analiz et</a>
@endif
<a href="{{ route('datasets.index') }}" class="btn-secondary">Veri setleri</a>
@endsection

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800">{{ $error }}</div>
@endif

@if(!empty($dataset))
<div x-data="profilePage(@js($id), @js($dataset['default_target'] ?? null))" x-cloak class="space-y-6">

    <p class="text-xs text-gray-600"><span class="text-gray-500">Kaynak:</span> {{ $dataset['source'] ?? '—' }}{{ !empty($dataset['source_dataset_id']) ? ':'.$dataset['source_dataset_id'] : '' }} · <span class="text-gray-500">Lisans:</span> <x-license :data="$dataset" /></p>

    <div class="card p-4 flex flex-wrap items-end gap-3">
        <div>
            <label for="profile-target" class="block text-[11px] text-gray-500 mb-1">Hedef değişken</label>
            <select id="profile-target" x-model="target" @change="loadProfile()" class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm w-full min-w-48">
                <option value="">Seçiniz…</option>
                <template x-for="c in (preview?.columns || [])" :key="c.name"><option :value="c.name" x-text="c.name"></option></template>
            </select>
        </div>
        <div>
            <label for="profile-task" class="block text-[11px] text-gray-500 mb-1">Görev türü</label>
            <select id="profile-task" x-model="taskType" @change="loadProfile()" class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
                <option value="">Otomatik</option><option value="classification">Sınıflandırma</option><option value="regression">Regresyon</option>
            </select>
        </div>
        <p class="text-[11px] text-gray-500 flex-1 basis-64">Bu ekrandaki profil tüm veri üzerinde, yalnızca görüntüleme amacıyla hesaplanır. Analiz sırasında model kararları yalnızca eğitim bölümünden çıkarılan profile dayanır.</p>
    </div>

    <template x-if="loading"><div class="card p-8 text-center text-sm text-gray-500" role="status">Profil hesaplanıyor…</div></template>
    <template x-if="error"><div class="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700" role="alert" x-text="error"></div></template>

    <template x-if="profile">
        <div class="space-y-6">
            <div class="grid grid-cols-2 lg:grid-cols-6 gap-4">
                <div class="metric-card"><div class="metric-value" x-text="profile.rows"></div><div class="metric-label">Satır</div></div>
                <div class="metric-card"><div class="metric-value" x-text="profile.feature_count"></div><div class="metric-label">Özellik</div></div>
                <div class="metric-card"><div class="metric-value" x-text="profile.feature_types.numeric.length + ' / ' + profile.feature_types.categorical.length"></div><div class="metric-label">Sayısal / kategorik</div></div>
                <div class="metric-card"><div class="metric-value" x-text="(profile.missing.total_missing_ratio * 100).toFixed(1) + '%'"></div><div class="metric-label">Eksik hücre</div></div>
                <div class="metric-card"><div class="metric-value" x-text="profile.duplicate_rows"></div><div class="metric-label">Tekrarlı satır</div></div>
                <div class="metric-card"><div class="metric-value" x-text="profile.task_type === 'classification' ? adi.fmt(profile.target.imbalance_ratio, 2) : adi.fmt(profile.target.skewness, 2)"></div>
                    <div class="metric-label" x-text="profile.task_type === 'classification' ? 'Dengesizlik (az/çok)' : 'Hedef çarpıklığı'"></div></div>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div class="card p-5">
                    <h2 class="text-sm font-semibold text-gray-900 mb-3" x-text="'Hedef: ' + profile.target.name + ' (' + (profile.task_type === 'classification' ? 'sınıf dağılımı' : 'histogram') + ')'"></h2>
                    <div class="h-56"><canvas x-ref="target" role="img" aria-label="Hedef değişkenin dağılımı"></canvas></div>
                </div>
                <div class="card p-5">
                    <h2 class="text-sm font-semibold text-gray-900 mb-3">Sütunlara göre eksik değer oranı</h2>
                    <div class="h-56"><canvas x-ref="missing" role="img" aria-label="Sütunlara göre eksik değer oranı"></canvas></div>
                </div>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div class="card p-5">
                    <h2 class="text-sm font-semibold text-gray-900 mb-3">Uyarılar</h2>
                    <p class="text-xs text-gray-400" x-show="!profile.warnings.length">Uyarı yok.</p>
                    <ul class="text-xs text-amber-800 list-disc list-inside space-y-1"><template x-for="(w, i) in profile.warnings" :key="i"><li x-text="w"></li></template></ul>
                    <div class="mt-3 text-[11px] text-gray-600 space-y-1">
                        <div x-show="profile.constant_columns.length" x-text="'Sabit: ' + profile.constant_columns.join(', ')"></div>
                        <div x-show="profile.identifier_columns.length" x-text="'Kimlik: ' + profile.identifier_columns.join(', ')"></div>
                        <div x-show="profile.high_cardinality_columns.length" x-text="'Yüksek kardinalite: ' + profile.high_cardinality_columns.join(', ')"></div>
                        <div x-show="profile.skewed_columns.length" x-text="'Çarpık: ' + profile.skewed_columns.join(', ')"></div>
                        <div x-show="profile.outlier_columns.length" x-text="'Aykırı değer ≥%5: ' + profile.outlier_columns.join(', ')"></div>
                    </div>
                </div>
                <div class="card p-5">
                    <h2 class="text-sm font-semibold text-gray-900 mb-3">Ön işleme gereksinimleri</h2>
                    <ul class="text-xs space-y-2">
                        <template x-for="r in profile.requirements" :key="r.code">
                            <li><span class="font-mono text-[10px] px-1.5 py-0.5 rounded bg-violet-50 text-violet-700" x-text="r.code"></span> <span class="text-gray-700" x-text="r.detail"></span></li>
                        </template>
                    </ul>
                </div>
            </div>

            <div class="card p-5" x-show="Object.keys(profile.distributions || {}).length">
                <h2 class="text-sm font-semibold text-gray-900 mb-3">Sayısal dağılımlar</h2>
                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                    <template x-for="col in Object.keys(profile.distributions || {})" :key="col">
                        <div><div class="text-[11px] text-gray-600 mb-1" x-text="col"></div><div class="h-28"><canvas :data-col="col" role="img" :aria-label="col + ' dağılımı'"></canvas></div></div>
                    </template>
                </div>
            </div>

            <div class="card overflow-hidden">
                <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Sütun ayrıntıları</h2></div>
                <div class="overflow-x-auto">
                    <table class="w-full text-xs">
                        <thead class="bg-gray-50 text-gray-500"><tr>
                            <th class="px-3 py-2 text-left">Sütun</th><th class="px-3 py-2 text-left">Tür</th><th class="px-3 py-2 text-right">Eksik</th><th class="px-3 py-2 text-right">Benzersiz</th>
                            <th class="px-3 py-2 text-right">Ortalama</th><th class="px-3 py-2 text-right">Std</th><th class="px-3 py-2 text-right">Min</th><th class="px-3 py-2 text-right">Maks</th><th class="px-3 py-2 text-right">Çarpıklık</th><th class="px-3 py-2 text-right">Aykırı oranı</th>
                        </tr></thead>
                        <tbody class="divide-y divide-gray-50">
                            <template x-for="[name, c] in Object.entries(profile.column_details)" :key="name">
                                <tr>
                                    <td class="px-3 py-1.5 font-medium" x-text="name"></td>
                                    <td class="px-3 py-1.5" x-text="{ numeric: 'sayısal', categorical: 'kategorik', boolean: 'ikili' }[c.kind] || c.kind"></td>
                                    <td class="px-3 py-1.5 text-right" x-text="(c.missing_ratio * 100).toFixed(1) + '%'"></td>
                                    <td class="px-3 py-1.5 text-right" x-text="c.unique_count"></td>
                                    <td class="px-3 py-1.5 text-right font-mono" x-text="adi.fmt(c.mean, 3)"></td>
                                    <td class="px-3 py-1.5 text-right font-mono" x-text="adi.fmt(c.std, 3)"></td>
                                    <td class="px-3 py-1.5 text-right font-mono" x-text="adi.fmt(c.min, 3)"></td>
                                    <td class="px-3 py-1.5 text-right font-mono" x-text="adi.fmt(c.max, 3)"></td>
                                    <td class="px-3 py-1.5 text-right font-mono" x-text="adi.fmt(c.skewness, 2)"></td>
                                    <td class="px-3 py-1.5 text-right font-mono" x-text="c.outlier_ratio !== undefined ? (c.outlier_ratio * 100).toFixed(1) + '%' : '—'"></td>
                                </tr>
                            </template>
                        </tbody>
                    </table>
                </div>
            </div>

            <div class="card overflow-hidden" x-show="profile.preview">
                <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Önizleme (ilk 10 satır, uzun değerler kısaltılır)</h2></div>
                <div class="overflow-x-auto">
                    <table class="text-[11px] w-full">
                        <thead class="bg-gray-50"><tr><template x-for="col in profile.preview.columns" :key="col"><th class="px-2 py-1 text-left font-medium text-gray-600 whitespace-nowrap" x-text="col"></th></template></tr></thead>
                        <tbody><template x-for="(row, i) in profile.preview.rows" :key="i"><tr class="border-t border-gray-50"><template x-for="(cell, j) in row" :key="j"><td class="px-2 py-1 whitespace-nowrap" x-text="cell ?? '∅'"></td></template></tr></template></tbody>
                    </table>
                </div>
            </div>
        </div>
    </template>
</div>
@endif
@endsection

@push('scripts')
<script>
function profilePage(id, defaultTarget) {
    return {
        id, target: defaultTarget || '', taskType: '', preview: null, profile: null, loading: false, error: null, charts: [],
        async init() {
            const res = await adi.request(@js(url('/api/datasets')) + '/' + id + '/preview');
            if (!res.ok) { this.error = res.data?.error || 'Veri seti okunamadı.'; return; }
            this.preview = res.data;
            if (!this.target && res.data.columns.length) { this.target = res.data.columns[res.data.columns.length - 1].name; }
            this.loadProfile();
        },
        async loadProfile() {
            if (!this.target) { return; }
            this.loading = true; this.error = null; this.profile = null;
            this.charts.forEach(c => c.destroy()); this.charts = [];
            const params = new URLSearchParams({ target: this.target });
            if (this.taskType) { params.set('task_type', this.taskType); }
            const res = await adi.request(@js(url('/api/datasets')) + '/' + id + '/profile?' + params.toString(), { timeoutMs: 90000 });
            this.loading = false;
            if (!res.ok) { this.error = res.data?.error || 'Profil hesaplanamadı.'; return; }
            this.profile = res.data;
            this.$nextTick(() => this.draw());
        },
        histLabels(h) { return h.counts.map((_, i) => new Intl.NumberFormat('tr-TR', { notation: 'compact', maximumSignificantDigits: 3 }).format(h.edges[i])); },
        draw() {
            const p = this.profile;
            const t = p.target;
            if (this.$refs.target) {
                if (p.task_type === 'classification' && t.class_counts) {
                    this.charts.push(new Chart(this.$refs.target, { type: 'bar', data: { labels: Object.keys(t.class_counts), datasets: [{ data: Object.values(t.class_counts), backgroundColor: '#7c3aed' }] }, options: { maintainAspectRatio: false, plugins: { legend: { display: false } } } }));
                } else if (t.histogram) {
                    this.charts.push(new Chart(this.$refs.target, { type: 'bar', data: { labels: this.histLabels(t.histogram), datasets: [{ data: t.histogram.counts, backgroundColor: '#7c3aed' }] }, options: { maintainAspectRatio: false, plugins: { legend: { display: false } } } }));
                }
            }
            const miss = Object.entries(p.column_details).filter(([, c]) => c.missing_ratio > 0).sort((a, b) => b[1].missing_ratio - a[1].missing_ratio).slice(0, 15);
            if (this.$refs.missing) {
                this.charts.push(new Chart(this.$refs.missing, { type: 'bar', data: { labels: miss.length ? miss.map(([n]) => n) : ['Eksik değer yok'], datasets: [{ data: miss.length ? miss.map(([, c]) => +(c.missing_ratio * 100).toFixed(2)) : [0], backgroundColor: '#f59e0b' }] }, options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: '%' } } } } }));
            }
            document.querySelectorAll('canvas[data-col]').forEach(el => {
                const h = p.distributions[el.dataset.col];
                if (h) { this.charts.push(new Chart(el, { type: 'bar', data: { labels: this.histLabels(h), datasets: [{ data: h.counts, backgroundColor: '#a78bfa' }] }, options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { display: false } } } })); }
            });
        },
    };
}
</script>
@endpush
