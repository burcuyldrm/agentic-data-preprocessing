@extends('layouts.app')

@section('title', 'Yeni Analiz — ADI')
@section('page-title', 'Yeni Analiz')
@section('page-subtitle', 'Çok ajanlı ön işleme analizi başlat')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800" role="alert">{{ $error }}</div>
@endif

<div x-data="newAnalysis(@js($datasets), @js($datasetId))" x-cloak class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    <div class="lg:col-span-2 space-y-5">

        {{-- Path selector --}}
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
            <button type="button" @click="path = 'research'" :aria-pressed="path === 'research'"
                    class="card p-4 text-left transition border-2"
                    :class="path === 'research' ? 'border-violet-500 bg-violet-50/40' : 'border-transparent hover:border-violet-200'">
                <div class="text-sm font-semibold text-gray-900">Doğal dil ile veri seti keşfi</div>
                <p class="text-xs text-gray-500 mt-1">Research Agent, OpenML ve UCI üzerinde uygun veri setini bulur, doğrular ve kaydeder.</p>
            </button>
            <button type="button" @click="path = 'dataset'" :aria-pressed="path === 'dataset'"
                    class="card p-4 text-left transition border-2"
                    :class="path === 'dataset' ? 'border-violet-500 bg-violet-50/40' : 'border-transparent hover:border-violet-200'">
                <div class="text-sm font-semibold text-gray-900">Kayıtlı veri seti veya CSV yükleme</div>
                <p class="text-xs text-gray-500 mt-1">İnternet araması yapılmaz; mevcut veri seti ile doğrudan analiz.</p>
            </button>
        </div>

        {{-- PATH A --}}
        <div class="card p-4 sm:p-6 space-y-5" x-show="path === 'research'">
            <div>
                <label for="na-1" class="block text-sm font-medium text-gray-800 mb-1">Analiz isteği</label>
                <textarea id="na-1" x-model="query" rows="3" maxlength="500"
                          class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-violet-200 focus:border-violet-400"
                          placeholder="Örn: Kalp hastalığı riskini tahmin etmek için sınıflandırma veri seti bul ve analiz et"></textarea>
                <p class="text-[11px] text-gray-400 mt-1">Türkçe veya İngilizce yazabilirsiniz; ajan sorguyu İngilizce arama terimlerine dönüştürür.</p>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                    <label for="na-2" class="block text-xs font-medium text-gray-700 mb-1">Görev türü</label>
                    <select id="na-2" x-model="taskType" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                        <option value="">Otomatik (istekten çıkarılır)</option>
                        <option value="classification">Sınıflandırma</option>
                        <option value="regression">Regresyon</option>
                    </select>
                </div>
                <div>
                    <label class="block text-xs font-medium text-gray-700 mb-1">Kaynaklar</label>
                    <div class="flex items-center gap-4 pt-2 text-sm">
                        <label class="flex items-center gap-1.5"><input type="checkbox" value="openml" x-model="sources" class="rounded text-violet-600"> OpenML</label>
                        <label class="flex items-center gap-1.5"><input type="checkbox" value="uci" x-model="sources" class="rounded text-violet-600"> UCI</label>
                    </div>
                </div>
            </div>

            <details class="text-sm">
                <summary class="cursor-pointer text-xs font-medium text-violet-700">Zorunlu kısıtlar (isteğe bağlı)</summary>
                <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mt-3">
                    <template x-for="field in constraintFields" :key="field.key">
                        <div>
                            <label :for="'na-' + field.key" class="block text-[11px] text-gray-500 mb-1" x-text="field.label"></label>
                            <input :id="'na-' + field.key" type="number" min="1" x-model="constraints[field.key]" class="w-full border border-gray-200 rounded-lg px-2 py-1.5 text-sm">
                        </div>
                    </template>
                </div>
            </details>

            <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
                <label class="flex items-center gap-1.5"><input type="radio" value="auto" x-model="selectionMode" class="text-violet-600"> Tam otonom seçim</label>
                <label class="flex items-center gap-1.5"><input type="radio" value="manual" x-model="selectionMode" class="text-violet-600"> Ara ve adayı ben seçeyim</label>
            </div>

            {{-- Manual candidate list --}}
            <template x-if="selectionMode === 'manual'">
                <div class="space-y-3">
                    <button type="button" class="btn-secondary" @click="search()" :disabled="busy || query.trim().length < 5">
                        <span x-text="busy && busyLabel === 'search' ? 'Aranıyor…' : 'Adayları ara'"></span>
                    </button>
                    <template x-if="searchResult">
                        <div class="border border-gray-100 rounded-lg">
                            <div class="px-4 py-2 bg-gray-50 text-xs text-gray-600 flex flex-wrap gap-x-4 gap-y-1">
                                <span x-text="'Durum: ' + adi.label('research', searchResult.status)"></span>
                                <span x-text="'İngilizce terimler: ' + ((searchResult.intent?.keywords || []).join(', ') || '—')"></span>
                                <span x-text="'LLM çağrısı: ' + searchResult.llm_calls_used"></span>
                                <template x-if="searchResult.llm_intent_degraded"><span class="text-amber-700">LLM kullanılamadı — deterministik niyet</span></template>
                            </div>
                            <template x-if="searchResult.error && !searchResult.candidates.length">
                                <p class="p-4 text-sm text-amber-800" x-text="searchResult.error"></p>
                            </template>
                            <ul class="divide-y divide-gray-50 max-h-80 overflow-y-auto">
                                <template x-for="c in searchResult.candidates" :key="c.source + c.source_id">
                                    <li class="px-4 py-2.5 flex items-start gap-3">
                                        <input type="radio" name="candidate" class="mt-1 text-violet-600" :value="c.source + ':' + c.source_id" x-model="chosenCandidate">
                                        <div class="min-w-0 flex-1">
                                            <div class="text-sm font-medium text-gray-900" x-text="c.name"></div>
                                            <div class="text-[11px] text-gray-500" x-text="c.source + ':' + c.source_id + ' · ' + adi.candidateSize(c) + ' · hedef: ' + (c.default_target || 'bilinmiyor')"></div>
                                            <div class="text-[11px] text-gray-500" x-text="adi.license(c)"></div>
                                            <a x-show="adi.sourceUrl(c)" :href="adi.sourceUrl(c)" target="_blank" rel="noopener noreferrer" class="text-[11px] text-violet-600 hover:underline">Kaynak sayfası ↗</a>
                                            <div class="text-[11px] text-violet-700" x-show="assessment(c)" x-text="assessment(c)"></div>
                                        </div>
                                    </li>
                                </template>
                            </ul>
                            <template x-if="(searchResult.rejected_candidates || []).length">
                                <details class="px-4 py-2 border-t border-gray-100">
                                    <summary class="text-[11px] text-gray-500 cursor-pointer" x-text="'Reddedilen adaylar (' + searchResult.rejected_candidates.length + ')'"></summary>
                                    <ul class="text-[11px] text-gray-500 mt-1 max-h-32 overflow-y-auto">
                                        <template x-for="(r, i) in searchResult.rejected_candidates" :key="i"><li x-text="r.name + ' [' + r.stage + ']: ' + r.reason"></li></template>
                                    </ul>
                                </details>
                            </template>
                        </div>
                    </template>
                </div>
            </template>
        </div>

        {{-- PATH B --}}
        <div class="card p-4 sm:p-6 space-y-5" x-show="path === 'dataset'">
            <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
                <label class="flex items-center gap-1.5"><input type="radio" value="registered" x-model="datasetSource" @change="error = null" class="text-violet-600"> Kayıtlı veri seti</label>
                <label class="flex items-center gap-1.5"><input type="radio" value="upload" x-model="datasetSource" @change="error = null; datasetId = ''; preview = null; target = ''" class="text-violet-600"> CSV yükle</label>
            </div>

            <template x-if="datasetSource === 'registered'">
                <div>
                    <label for="na-4" class="block text-xs font-medium text-gray-700 mb-1">Veri seti</label>
                    <select id="na-4" x-model="datasetId" @change="loadPreview()" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                        <option value="">Seçiniz…</option>
                        <template x-for="d in datasets" :key="d.id">
                            <option :value="d.id" :disabled="!d.file_available"
                                    x-text="'#' + d.id + ' — ' + d.name + ' (' + (d.row_count ?? '?') + '×' + (d.column_count ?? '?') + ', ' + d.source + ')' + (d.file_available ? '' : ' — dosya yok')"></option>
                        </template>
                    </select>
                </div>
            </template>

            <template x-if="datasetSource === 'upload'">
                <div>
                    <label for="na-5" class="block text-xs font-medium text-gray-700 mb-1">CSV dosyası (en fazla 50 MB)</label>
                    <input id="na-5" type="file" accept=".csv,text/csv" x-ref="file" @change="uploadFile()" class="block w-full text-sm text-gray-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-violet-50 file:text-violet-700">
                    <p class="text-[11px] text-gray-400 mt-1" x-show="busy && busyLabel === 'upload'">Yükleniyor ve doğrulanıyor…</p>
                </div>
            </template>

            <p class="text-sm text-gray-500" role="status" x-show="previewLoading">Veri seti okunuyor…</p>

            <template x-if="preview">
                <div class="space-y-4">
                    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label for="na-6" class="block text-xs font-medium text-gray-700 mb-1">Hedef değişken</label>
                            <select id="na-6" x-model="target" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                                <option value="">Seçiniz…</option>
                                <template x-for="c in preview.columns" :key="c.name">
                                    <option :value="c.name" x-text="c.name + ' (' + c.dtype + ', ' + c.unique_count + ' benzersiz)' + (c.name === preview.default_target ? ' — önerilen' : '')"></option>
                                </template>
                            </select>
                        </div>
                        <div>
                            <label for="na-7" class="block text-xs font-medium text-gray-700 mb-1">Görev türü</label>
                            <select id="na-7" x-model="taskType" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                                <option value="">Otomatik tespit</option>
                                <option value="classification">Sınıflandırma</option>
                                <option value="regression">Regresyon</option>
                            </select>
                            <p class="text-[11px] text-gray-400 mt-1" x-show="targetColumn()" x-text="'Hedef için önerilen: ' + (targetColumn()?.suggested_task_type === 'regression' ? 'regresyon' : 'sınıflandırma')"></p>
                        </div>
                    </div>
                    <div class="text-[11px] text-gray-500">
                        <span x-text="preview.rows + ' satır, ' + preview.columns.length + ' sütun.'"></span>
                        <a class="text-violet-600 hover:underline ml-2" :href="@js(url('/datasets')) + '/' + datasetId + '/profile'" x-show="datasetId">Veri profilini aç →</a>
                    </div>
                    <div class="overflow-x-auto border border-gray-100 rounded-lg">
                        <table class="text-[11px] w-full">
                            <thead class="bg-gray-50"><tr>
                                <template x-for="col in preview.preview.columns" :key="col"><th class="px-2 py-1 text-left font-medium text-gray-600 whitespace-nowrap" :class="col === target ? 'text-violet-700' : ''" x-text="col"></th></template>
                            </tr></thead>
                            <tbody>
                                <template x-for="(row, i) in preview.preview.rows.slice(0, 5)" :key="i">
                                    <tr class="border-t border-gray-50"><template x-for="(cell, j) in row" :key="j"><td class="px-2 py-1 whitespace-nowrap text-gray-700" x-text="cell ?? '∅'"></td></template></tr>
                                </template>
                            </tbody>
                        </table>
                    </div>
                </div>
            </template>
        </div>

        {{-- Shared run settings --}}
        <div class="card p-4 sm:p-6 space-y-4">
            <h2 class="text-sm font-semibold text-gray-900">Deney ayarları</h2>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                <template x-for="m in modes" :key="m.value">
                    <label class="border rounded-lg p-3 cursor-pointer transition"
                           :class="mode === m.value ? 'border-violet-500 bg-violet-50/40' : 'border-gray-200 hover:border-violet-200'">
                        <div class="flex items-center gap-2">
                            <input type="radio" :value="m.value" x-model="mode" class="text-violet-600">
                            <span class="text-sm font-medium text-gray-900" x-text="m.title"></span>
                        </div>
                        <p class="text-[11px] text-gray-500 mt-1" x-text="m.desc"></p>
                    </label>
                </template>
            </div>
            <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                    <label for="na-8" class="block text-xs font-medium text-gray-700 mb-1">Maksimum deneme (C/D)</label>
                    <input id="na-8" type="number" min="1" max="5" x-model.number="maxAttempts" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                </div>
                <div>
                    <label for="na-9" class="block text-xs font-medium text-gray-700 mb-1">Rastgele tohum</label>
                    <input id="na-9" type="number" min="0" x-model.number="seed" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                </div>
                <div>
                    <label for="na-10" class="block text-xs font-medium text-gray-700 mb-1">LLM modu</label>
                    <select id="na-10" x-model="llmMode" class="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                        <option value="auto">LLM (yapılandırılmış sağlayıcı)</option>
                        <option value="deterministic">Deterministik (LLM yok — açıkça etiketlenir)</option>
                    </select>
                </div>
            </div>

            <template x-if="error">
                <div class="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700" role="alert" x-text="error"></div>
            </template>

            <div class="flex items-center justify-end gap-3 pt-2">
                <span class="text-[11px] text-gray-400" x-text="submitHint()"></span>
                <button type="button" class="btn-primary" @click="submit()" :disabled="busy || !canSubmit()"
                        :class="(busy || !canSubmit()) ? 'opacity-50 cursor-not-allowed' : ''">
                    <span x-text="busy && busyLabel === 'start' ? 'Başlatılıyor…' : (busy && busyLabel === 'register' ? 'Aday doğrulanıyor…' : 'Analizi başlat')"></span>
                </button>
            </div>
        </div>
    </div>

    {{-- Right info column --}}
    <div class="space-y-5">
        <div class="card p-5">
            <h3 class="text-sm font-semibold text-gray-900 mb-3">İş akışı</h3>
            <ol class="text-xs text-gray-600 space-y-2 list-decimal list-inside">
                <li x-show="path === 'research'">Research Agent: niyet çıkarma, OpenML/UCI arama, filtreleme, sıralama, güvenli indirme ve doğrulama</li>
                <li>Analysis Agent: eğitim/test bölme (%80/%20), eğitim profilinden analiz, sütun filtreleme</li>
                <li>Deneyim belleği (yalnızca Mod D): benzer geçmiş deneyimlerin geri çağrılması</li>
                <li>Strateji → ön işleme → model (LogisticRegression / Ridge) → K-katlı CV</li>
                <li>Evaluation Agent: geri bildirim ve öz-düzeltme (en fazla 5 deneme, 2 iyileşmeyen denemede durma)</li>
                <li>En iyi strateji ile held-out test (yalnızca nihai rapor için)</li>
            </ol>
        </div>
        <div class="card p-5 text-xs text-gray-600 space-y-2">
            <h3 class="text-sm font-semibold text-gray-900">Bütçeler</h3>
            <p>İş akışı başına en fazla <strong>15</strong> LLM sağlayıcı çağrısı; araştırma en fazla 2 çağrı kullanır ve bu bütçeden düşülür. SDK otomatik tekrar denemeleri kapalıdır.</p>
            <p>A/B/C/D toplu karşılaştırmada veri seti bir kez keşfedilir; her mod aynı veri, hedef, tohum ve bölme ile çalışır.</p>
        </div>
    </div>
</div>
@endsection

@push('scripts')
<script>
function newAnalysis(datasets, preselected) {
    return {
        datasets,
        path: preselected ? 'dataset' : 'research',
        query: '',
        taskType: '',
        sources: ['openml', 'uci'],
        constraints: { row_count_min: '', row_count_max: '', feature_count_min: '', feature_count_max: '' },
        constraintFields: [
            { key: 'row_count_min', label: 'Min satır' }, { key: 'row_count_max', label: 'Maks satır' },
            { key: 'feature_count_min', label: 'Min özellik' }, { key: 'feature_count_max', label: 'Maks özellik' },
        ],
        selectionMode: 'auto',
        searchResult: null,
        chosenCandidate: '',
        datasetSource: 'registered',
        datasetId: preselected ? String(preselected) : '',
        preview: null,
        previewLoading: false,
        target: '',
        mode: 'D',
        maxAttempts: 5,
        seed: 42,
        llmMode: 'auto',
        busy: false,
        busyLabel: '',
        error: null,
        modes: [
            { value: 'A', title: 'Mod A — Sabit temel', desc: 'Sabit ön işleme (medyan/en sık, standart ölçekleme, one-hot). LLM ve bellek yok, 1 deneme.' },
            { value: 'B', title: 'Mod B — Kural tabanlı', desc: 'Eğitim profilinden deterministik kural seçimi. LLM ve bellek yok, 1 deneme.' },
            { value: 'C', title: 'Mod C — Geri bildirim döngüsü', desc: 'Seçilen strateji kaynağı (LLM veya kural tabanlı) önerir, CV geri bildirimiyle düzeltir. Belleği okumaz; deneyim kaydeder.' },
            { value: 'D', title: 'Mod D — Geri bildirim + bellek', desc: 'Benzer geçmiş deneyimleri geri çağırır, geri bildirim döngüsüyle birleştirir. Belleği okur ve yazar.' },
            { value: 'ALL', title: 'A/B/C/D karşılaştırma', desc: 'Aynı veri seti ve tohum ile dört modu sırayla çalıştırır (C ve D LLM bütçesi kullanır).' },
        ],

        init() {
            const known = this.datasets.find(d => String(d.id) === this.datasetId);
            if (this.datasetId && known && !known.file_available) {
                this.error = 'Bu veri setinin dosyası artık mevcut değil; başka bir veri seti seçin.';
                this.datasetId = '';
            }
            if (this.datasetId) { this.loadPreview(); }
        },

        targetColumn() {
            return this.preview?.columns.find(c => c.name === this.target);
        },

        assessment(c) {
            const a = (this.searchResult?.candidate_assessments || []).find(x => x.candidate_id === c.source + '_' + c.source_id);
            return a ? ('LLM ilgililik ' + adi.fmt(a.relevance_score, 2) + (a.reasoning ? ' — ' + a.reasoning : '')) : '';
        },

        async loadPreview() {
            this.preview = null;
            this.target = '';
            this.error = null;
            if (!this.datasetId) { return; }
            this.previewLoading = true;
            const res = await adi.request(@js(url('/api/datasets')) + '/' + encodeURIComponent(this.datasetId) + '/preview');
            this.previewLoading = false;
            if (!res.ok) {
                this.error = res.data?.error || 'Önizleme alınamadı.';
                return;
            }
            this.preview = res.data;
            this.target = res.data.default_target || '';
        },

        async uploadFile() {
            const file = this.$refs.file?.files?.[0];
            this.datasetId = ''; this.preview = null; this.target = ''; this.error = null;
            if (!file) { return; }
            if (!/\.csv$/i.test(file.name)) {
                this.error = 'Yalnızca CSV dosyaları desteklenir.';
                return;
            }
            if (file.size === 0) {
                this.error = 'Dosya boş.';
                return;
            }
            if (file.size > 50 * 1024 * 1024) {
                this.error = 'Dosya 50 MB sınırını aşıyor.';
                return;
            }
            this.busy = true; this.busyLabel = 'upload'; this.error = null;
            const fd = new FormData();
            fd.append('file', file);
            const res = await adi.request(@js(route('api.datasets.upload')), { method: 'POST', body: fd, form: true, timeoutMs: 120000 });
            this.busy = false;
            if (!res.ok) {
                this.error = res.data?.error || 'Yükleme başarısız.';
                return;
            }
            this.datasets = [res.data, ...this.datasets.filter(d => d.id !== res.data.id)]; // same content keeps its id
            this.datasetId = String(res.data.id);
            await this.loadPreview();
        },

        async search() {
            this.busy = true; this.busyLabel = 'search'; this.error = null; this.searchResult = null; this.chosenCandidate = '';
            const res = await adi.request(@js(route('api.research.search')), {
                method: 'POST', timeoutMs: 150000,
                body: { query: this.query.trim(), llm_mode: this.llmMode, sources: this.sources, constraints: this.cleanConstraints() },
            });
            this.busy = false;
            if (!res.ok) {
                this.error = res.data?.error || 'Arama başarısız.';
                return;
            }
            this.searchResult = { candidates: [], ...res.data };
        },

        cleanConstraints() {
            const out = {};
            for (const [k, v] of Object.entries(this.constraints)) {
                if (v !== '' && v !== null && Number(v) > 0) { out[k] = Number(v); }
            }
            if (this.taskType) { out.task_type = this.taskType; }
            return out;
        },

        canSubmit() {
            if (this.path === 'research') {
                if (this.query.trim().length < 5 || !this.sources.length) { return false; }
                return this.selectionMode === 'auto' || !!this.chosenCandidate;
            }
            return !!this.datasetId && !!this.preview && !!this.target;
        },

        submitHint() {
            if (this.path === 'research' && this.selectionMode === 'manual' && !this.chosenCandidate) { return 'Önce aday arayıp seçin.'; }
            if (this.path === 'dataset' && !this.target) { return 'Veri seti ve hedef sütun seçin.'; }
            return '';
        },

        async submit() {
            if (this.busy || !this.canSubmit()) { return; }
            this.error = null;
            const base = { experiment_mode: this.mode, max_attempts: this.maxAttempts, random_seed: this.seed, llm_mode: this.llmMode };
            let body;

            if (this.path === 'research' && this.selectionMode === 'auto') {
                const constraints = this.cleanConstraints();
                delete constraints.task_type;
                body = { ...base, query: this.query.trim(), sources: this.sources, constraints };
                if (this.taskType) { body.task_type = this.taskType; }
            } else if (this.path === 'research') {
                const [source, sourceId] = this.chosenCandidate.split(':');
                const cand = this.searchResult.candidates.find(c => c.source === source && String(c.source_id) === sourceId);
                this.busy = true; this.busyLabel = 'register';
                const reg = await adi.request(@js(route('api.research.register')), {
                    method: 'POST', timeoutMs: 150000,
                    body: { source, source_id: sourceId, name: cand?.name, intent: this.searchResult.intent || null },
                });
                if (!reg.ok || reg.data?.status !== 'success') {
                    this.busy = false;
                    this.error = reg.data?.error || 'Seçilen aday doğrulamadan geçemedi.';
                    return;
                }
                body = { ...base, dataset_id: reg.data.dataset_id, target: reg.data.suggested_target || undefined, task_type: this.taskType || this.searchResult.intent?.task_type || undefined };
                if (!body.target) {
                    this.busy = false;
                    this.path = 'dataset';
                    this.datasetSource = 'registered';
                    this.datasets = this.datasets.filter(d => d.id !== reg.data.dataset_id);
                    this.datasets.unshift({ id: reg.data.dataset_id, name: reg.data.dataset_name, row_count: reg.data.row_count, column_count: reg.data.column_count, source: reg.data.source, file_available: true });
                    this.datasetId = String(reg.data.dataset_id);
                    await this.loadPreview();
                    this.error = 'Veri seti kaydedildi ancak hedef sütun belirlenemedi; lütfen hedefi seçin.';
                    return;
                }
            } else {
                body = { ...base, dataset_id: Number(this.datasetId), target: this.target };
                if (this.taskType) { body.task_type = this.taskType; }
            }

            this.busy = true; this.busyLabel = 'start';
            const res = await adi.request(@js(route('api.jobs.start')), { method: 'POST', body, timeoutMs: 30000 });
            if (!res.ok) {
                this.busy = false;
                this.error = res.data?.error || 'Analiz başlatılamadı.';
                return;
            }
            window.location.href = @js(url('/analysis')) + '/' + res.data.job_id + '/workspace';
        },
    };
}
</script>
@endpush
