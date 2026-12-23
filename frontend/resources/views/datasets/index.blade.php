@extends('layouts.app')

@section('title', 'Veri Seti Keşif — ADI')
@section('page-title', 'Veri Seti Keşif')
@section('page-subtitle', 'Research Agent ve kayıtlı veri setleri')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800">{{ $error }}</div>
@endif

<div x-data="discovery()" x-cloak class="space-y-6">

    {{-- Research search --}}
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-1">Research Agent ile ara</h2>
        <p class="text-[11px] text-gray-500 mb-3">Yalnızca arama: niyet çıkarma, OpenML/UCI araması, filtreleme ve sıralama. İndirme ve kayıt, aday seçildiğinde doğrulama ile yapılır.</p>
        <div class="flex flex-wrap gap-3 items-end">
            <input type="text" x-model="query" @keydown.enter="search()" maxlength="500" placeholder="Örn: ev fiyatı tahmini için regresyon veri seti"
                   aria-label="Veri seti arama sorgusu" class="flex-1 min-w-0 basis-64 border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <select x-model="llmMode" aria-label="LLM modu" class="max-w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                <option value="auto">LLM (yapılandırılmış sağlayıcı)</option>
                <option value="deterministic">Deterministik (LLM yok)</option>
            </select>
            <button class="btn-primary" @click="search()" :disabled="busy || query.trim().length < 3" x-text="busy ? 'Aranıyor…' : 'Ara'"></button>
        </div>

        <template x-if="error"><div class="mt-3 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700" role="alert" x-text="error"></div></template>
        <template x-if="registered">
            <div class="mt-3 p-3 bg-green-50 border border-green-200 rounded-lg text-sm text-green-700" role="status">
                <span x-text="(registered.existing ? 'Bu veri seti zaten kayıtlı: #' : 'Kaydedildi: #') + registered.id + ' ' + registered.name + ' (' + registered.rows + ' satır).'"></span>
                <a class="underline" :href="@js(route('analysis.create')) + '?dataset_id=' + Number(registered.id)">Analiz et →</a>
            </div>
        </template>

        <template x-if="result">
            <div class="mt-4">
                <div class="flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-gray-600 mb-2">
                    <span x-text="'Durum: ' + adi.label('research', result.status)"></span>
                    <span x-text="'Görev: ' + adi.label('taskType', result.intent?.task_type)"></span>
                    <span x-text="'İngilizce terimler: ' + ((result.intent?.keywords || []).join(', ') || '—')"></span>
                    <span x-text="'Zorunlu terimler: ' + ((result.intent?.mandatory_domain_terms || result.intent?.mandatory_terms || []).join(', ') || '—')"></span>
                    <span x-text="'Bulunan: ' + adi.sourceCounts(result.source_counts)"></span>
                    <span x-text="'LLM çağrısı: ' + result.llm_calls_used"></span>
                    <span x-text="'Süre: ' + adi.fmt(result.duration_seconds, 1) + ' sn'"></span>
                </div>
                <template x-if="(result.source_errors || []).length"><p class="text-[11px] text-amber-700 mb-2" x-text="'Kaynak hataları: ' + result.source_errors.join(' | ')"></p></template>
                <template x-if="!result.candidates.length"><p class="text-sm text-gray-600 py-4" x-text="result.error || 'Uygun aday bulunamadı.'"></p></template>
                <div class="overflow-x-auto" x-show="result.candidates.length">
                    <table class="w-full text-xs">
                        <thead class="bg-gray-50 text-gray-500"><tr>
                            <th class="px-3 py-2 text-left">Aday</th><th class="px-3 py-2 text-left">Kaynak</th><th class="px-3 py-2 text-right">Satır</th>
                            <th class="px-3 py-2 text-right">Özellik</th><th class="px-3 py-2 text-left">Hedef</th><th class="px-3 py-2 text-right">Skor</th><th class="px-3 py-2 text-left">LLM değerlendirmesi</th><th></th>
                        </tr></thead>
                        <tbody class="divide-y divide-gray-50">
                            <template x-for="c in result.candidates" :key="c.source + c.source_id">
                                <tr>
                                    <td class="px-3 py-2"><div class="font-medium" x-text="c.name"></div><div class="text-[11px] text-gray-500" x-text="adi.license(c)"></div><a x-show="adi.sourceUrl(c)" :href="adi.sourceUrl(c)" target="_blank" rel="noopener noreferrer" class="text-[11px] text-violet-600 hover:underline">Kaynak sayfası ↗</a></td>
                                    <td class="px-3 py-2" x-text="c.source + ':' + c.source_id"></td>
                                    <td class="px-3 py-2 text-right" x-text="c.row_count ?? 'Bilinmiyor'"></td>
                                    <td class="px-3 py-2 text-right" x-text="c.feature_count ?? 'Bilinmiyor'"></td>
                                    <td class="px-3 py-2" x-text="c.default_target || 'Bilinmiyor'"></td>
                                    <td class="px-3 py-2 text-right font-mono" x-text="adi.fmt(c.score, 2)"></td>
                                    <td class="px-3 py-2 text-[11px] text-gray-600 max-w-xs" x-text="assessment(c)"></td>
                                    <td class="px-3 py-2 text-right"><button class="btn-primary-sm" :disabled="registering" @click="register(c)" x-text="registering === c.source + c.source_id ? 'Doğrulanıyor…' : 'Seç ve kaydet'"></button></td>
                                </tr>
                            </template>
                        </tbody>
                    </table>
                </div>
                <template x-if="(result.rejected_candidates || []).length">
                    <details class="mt-3">
                        <summary class="text-[11px] text-gray-500 cursor-pointer" x-text="'Reddedilen adaylar ve nedenleri (' + result.rejected_candidates.length + ')'"></summary>
                        <ul class="text-[11px] text-gray-500 mt-1 max-h-48 overflow-y-auto space-y-0.5">
                            <template x-for="(r, i) in result.rejected_candidates" :key="i"><li><span class="font-medium" x-text="r.name"></span> <span x-text="'[' + r.stage + ']'"></span> — <span x-text="r.reason"></span></li></template>
                        </ul>
                    </details>
                </template>
            </div>
        </template>
    </div>

    {{-- Registered datasets --}}
    <div class="card overflow-hidden">
        <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Kayıtlı veri setleri ({{ $error ? '—' : count($datasets) }})</h2></div>
        <div class="overflow-x-auto">
            <table class="w-full text-sm">
                <thead class="bg-gray-50 text-xs text-gray-500"><tr>
                    <th class="px-4 py-2 text-left">#</th><th class="px-4 py-2 text-left">Ad</th><th class="px-4 py-2 text-left">Kaynak</th><th class="px-4 py-2 text-left">Lisans</th>
                    <th class="px-4 py-2 text-right">Satır</th><th class="px-4 py-2 text-right">Sütun</th><th class="px-4 py-2 text-left">Varsayılan hedef</th>
                    <th class="px-4 py-2 text-right">Analizleriniz</th><th class="px-4 py-2"></th>
                </tr></thead>
                <tbody class="divide-y divide-gray-50">
                    @forelse($datasets as $d)
                    <tr class="{{ ($d['file_available'] ?? true) ? '' : 'opacity-50' }}">
                        <td class="px-4 py-2 text-gray-400 text-xs">{{ $d['id'] }}</td>
                        <td class="px-4 py-2 font-medium">{{ $d['name'] }}</td>
                        <td class="px-4 py-2 text-xs">{{ $d['source'] }}{{ !empty($d['source_dataset_id']) ? ':'.$d['source_dataset_id'] : '' }}</td>
                        <td class="px-4 py-2 text-xs"><x-license :data="$d" /></td>
                        <td class="px-4 py-2 text-right text-xs">{{ $d['row_count'] ?? '—' }}</td>
                        <td class="px-4 py-2 text-right text-xs">{{ $d['column_count'] ?? '—' }}</td>
                        <td class="px-4 py-2 text-xs">{{ $d['default_target'] ?? '—' }}</td>
                        <td class="px-4 py-2 text-right text-xs">{{ $d['analysis_count'] ?? 0 }}</td>
                        <td class="px-4 py-2 text-right whitespace-nowrap text-xs">
                            @if($d['file_available'] ?? true)
                            <a href="{{ route('datasets.profile', $d['id']) }}" class="text-gray-600 hover:underline mr-3">Profil</a>
                            <a href="{{ route('analysis.create', ['dataset_id' => $d['id']]) }}" class="text-violet-600 hover:underline">Analiz et →</a>
                            @else
                            <span class="text-gray-400">Dosya yok</span>
                            @endif
                        </td>
                    </tr>
                    @empty
                    <tr><td colspan="9" class="px-4 py-8 text-center text-gray-400 text-sm">{{ $error ? 'Liste alınamadı.' : 'Kayıtlı veri seti yok.' }}</td></tr>
                    @endforelse
                </tbody>
            </table>
        </div>
    </div>
</div>
@endsection

@push('scripts')
<script>
function discovery() {
    return {
        query: '', llmMode: 'auto', busy: false, registering: null, result: null, error: null, registered: null,
        assessment(c) {
            const a = (this.result?.candidate_assessments || []).find(x => x.candidate_id === c.source + '_' + c.source_id);
            return a ? adi.fmt(a.relevance_score, 2) + (a.reasoning ? ' — ' + a.reasoning : '') : '';
        },
        async search() {
            if (this.busy || this.query.trim().length < 3) { return; }
            this.busy = true; this.error = null; this.registered = null; this.result = null;
            const res = await adi.request(@js(route('api.research.search')), { method: 'POST', timeoutMs: 150000, body: { query: this.query.trim(), llm_mode: this.llmMode } });
            this.busy = false;
            if (!res.ok) { this.error = res.data?.error || 'Arama başarısız.'; return; }
            this.result = { candidates: [], ...res.data };
        },
        async register(c) {
            this.registering = c.source + c.source_id; this.error = null; this.registered = null;
            const res = await adi.request(@js(route('api.research.register')), { method: 'POST', timeoutMs: 150000, body: { source: c.source, source_id: String(c.source_id), name: c.name, intent: this.result?.intent || null } });
            this.registering = null;
            if (!res.ok || res.data?.status !== 'success') { this.error = res.data?.error || 'Aday doğrulamadan geçemedi.'; return; }
            this.registered = { id: res.data.dataset_id, name: res.data.dataset_name, rows: res.data.row_count, existing: !!res.data.already_registered };
        },
    };
}
</script>
@endpush
