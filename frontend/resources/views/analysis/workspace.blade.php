@extends('layouts.app')

@section('title', 'Ajan Çalışma Alanı')
@section('page-title', 'Ajan Çalışma Alanı')
@section('page-subtitle', 'İş '.substr($jobId, 0, 8))

@section('content')
<div x-data="workspace(@js($jobId), @js(route('api.jobs.show', $jobId)), @js(url('/analysis')))" x-init="start()" x-cloak class="space-y-6">

    {{-- Connection / error banner --}}
    <template x-if="connectionError">
        <div class="p-3 bg-amber-50 border border-amber-200 rounded-lg text-sm text-amber-800 flex flex-wrap items-center justify-between gap-2" role="alert">
            <span x-text="connectionError"></span>
            <span class="text-xs text-amber-600" x-text="'Yeniden deneme: ' + Math.round(delay / 1000) + ' sn'"></span>
        </div>
    </template>

    <template x-if="notFound">
        <div class="card p-8 text-center">
            <p class="text-gray-700 font-medium">İş bulunamadı.</p>
            <p class="text-sm text-gray-500 mt-1">Bu iş size ait değil veya silinmiş olabilir.</p>
            <a href="{{ route('analysis.create') }}" class="btn-primary mt-4">Yeni Analiz</a>
        </div>
    </template>

    <template x-if="!job && !notFound && !connectionError">
        <div class="card p-8 text-center text-sm text-gray-500" role="status">İş durumu yükleniyor…</div>
    </template>

    <template x-if="job">
        <div class="space-y-6">

            {{-- Job header --}}
            <div class="card p-5">
                <div class="flex flex-wrap items-start justify-between gap-4">
                    <div class="min-w-0">
                        <div class="flex items-center gap-2 flex-wrap">
                            <span class="px-2.5 py-0.5 rounded-full text-xs font-semibold"
                                  role="status" :class="statusClass(adi.jobStatus(job))" x-text="adi.label('jobStatus', adi.jobStatus(job))"></span>
                            <span class="text-xs text-gray-500" x-text="job.experiment_mode ? adi.label('mode', job.experiment_mode) : ''"></span>
                            <template x-if="isDeterministic">
                                <span class="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[11px] font-medium">Deterministik mod — LLM kullanılmadı</span>
                            </template>
                        </div>
                        <h1 class="text-lg font-semibold text-gray-900 mt-2 break-words" x-text="title()"></h1>
                        <p class="text-xs text-gray-400 mt-1 font-mono break-all" x-text="'job_id: ' + job.job_id"></p>
                    </div>
                    <div class="flex flex-wrap items-center gap-2">
                        <template x-for="r in runLinks()" :key="r.run_id">
                            <a :href="reportBase + '/' + r.run_id + '/report'" class="btn-primary-sm" x-text="'Rapor' + (r.mode ? ' (Mod ' + r.mode + ')' : '')"></a>
                        </template>
                        <template x-if="isBatch && job.status === 'completed' && job.dataset_id">
                            <a :href="@js(route('experiments.index')) + '?dataset_id=' + job.dataset_id" class="btn-secondary">Karşılaştırma</a>
                        </template>
                    </div>
                </div>

                <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mt-5">
                    <div class="bg-violet-50/60 rounded-lg p-3">
                        <div class="text-[11px] text-gray-500">Aşama</div>
                        <div class="text-sm font-semibold text-gray-900 truncate" x-text="stageText()"></div>
                    </div>
                    <div class="bg-violet-50/60 rounded-lg p-3">
                        <div class="text-[11px] text-gray-500">Aktif ajan</div>
                        <div class="text-sm font-semibold text-gray-900 truncate" x-text="job.status === 'running' ? (adi.agentLabels[job.current_agent] || '—') : '—'"></div>
                    </div>
                    <div class="bg-violet-50/60 rounded-lg p-3">
                        <div class="text-[11px] text-gray-500">Geçen süre</div>
                        <div class="text-sm font-semibold text-gray-900" x-text="elapsedText()"></div>
                    </div>
                    <div class="bg-violet-50/60 rounded-lg p-3">
                        <div class="text-[11px] text-gray-500">LLM sağlayıcı çağrısı</div>
                        <div class="text-sm font-semibold text-gray-900" x-text="job.llm_calls_used + ' / ' + job.llm_budget"></div>
                    </div>
                    <div class="bg-violet-50/60 rounded-lg p-3">
                        <div class="text-[11px] text-gray-500">Deneme</div>
                        <div class="text-sm font-semibold text-gray-900" x-text="attemptsText()"></div>
                    </div>
                    <div class="bg-violet-50/60 rounded-lg p-3">
                        <div class="text-[11px] text-gray-500">Sonlanma nedeni</div>
                        <div class="text-sm font-semibold text-gray-900 break-words" :title="job.termination_reason"
                             x-text="adi.label('termination', job.termination_reason)"></div>
                    </div>
                </div>

                <template x-if="job.status === 'failed' || job.status === 'interrupted'">
                    <div class="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700 break-words" role="alert">
                        <span class="font-semibold" x-text="job.status === 'interrupted' ? 'İş yarıda kaldı:' : 'İş başarısız oldu:'"></span> <span x-text="job.error || 'Bilinmeyen hata'"></span>
                        <template x-if="job.termination_reason === 'target_missing' && job.dataset_id">
                            <a class="block mt-2 font-medium underline" :href="@js(route('analysis.create')) + '?dataset_id=' + Number(job.dataset_id)">Hedef sütunu seçip yeniden başlat →</a>
                        </template>
                    </div>
                </template>
            </div>

            {{-- Agent cards --}}
            <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3">
                <template x-for="agent in agentOrder" :key="agent">
                    <div class="card p-4 border-l-4" :class="agentBorder(job.agents[agent])">
                        <div class="flex items-center justify-between">
                            <div class="text-xs font-semibold text-gray-900" x-text="adi.agentLabels[agent]"></div>
                            <span class="w-2.5 h-2.5 rounded-full flex-shrink-0" :class="agentDot(job.agents[agent])"></span>
                        </div>
                        <div class="text-[11px] mt-1 font-medium" :class="agentTextColor(job.agents[agent])"
                             x-text="adi.stateLabels[job.agents[agent]] || '—'"></div>
                        <p class="text-[11px] text-gray-500 mt-2 line-clamp-3" x-text="lastMessage(agent)"></p>
                    </div>
                </template>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

                {{-- Timeline --}}
                <div class="card lg:col-span-2">
                    <div class="px-5 py-3 border-b border-gray-100 flex flex-wrap items-center justify-between gap-2">
                        <h2 class="text-sm font-semibold text-gray-900">Olay Akışı <span class="text-gray-400 font-normal" x-text="'(' + events.length + ')'"></span></h2>
                        <select x-model="agentFilter" aria-label="Olayları ajana göre süz" class="text-xs border border-gray-200 rounded-md px-2 py-1">
                            <option value="">Tüm ajanlar</option>
                            <template x-for="agent in agentOrder" :key="agent">
                                <option :value="agent" x-text="adi.agentLabels[agent]"></option>
                            </template>
                        </select>
                    </div>
                    <div class="max-h-[560px] overflow-y-auto divide-y divide-gray-50" x-ref="timeline">
                        <template x-if="events.length === 0">
                            <p class="p-5 text-sm text-gray-400">Henüz olay yok. İş kuyruğa alındı.</p>
                        </template>
                        <template x-for="ev in filteredEvents()" :key="ev.seq">
                            <div class="px-5 py-2.5 hover:bg-gray-50/70">
                                <div class="flex flex-wrap sm:flex-nowrap items-start gap-x-3 gap-y-1">
                                    <span class="text-[11px] text-gray-400 font-mono w-16 flex-shrink-0 pt-0.5" x-text="adi.time(ev.timestamp)"></span>
                                    <span class="text-[10px] font-semibold px-1.5 py-0.5 rounded flex-shrink-0 w-24 text-center"
                                          :class="agentChip(ev.agent)" x-text="adi.agentLabels[ev.agent]?.split(' ')[0] || ev.agent"></span>
                                    <div class="min-w-0 basis-full sm:basis-0 flex-1">
                                        <div class="text-xs text-gray-800 break-words" :class="isFailure(ev.event_type) ? 'text-red-700 font-medium' : ''" x-text="ev.message"></div>
                                        <div class="flex items-center gap-2 mt-0.5">
                                            <span class="text-[10px] text-gray-400 font-mono" x-text="ev.event_type"></span>
                                            <template x-if="ev.payload">
                                                <button type="button" class="text-[10px] text-violet-600 hover:underline"
                                                        @click="expanded[ev.seq] = !expanded[ev.seq]" x-text="expanded[ev.seq] ? 'gizle' : 'ayrıntı'"></button>
                                            </template>
                                        </div>
                                        <template x-if="expanded[ev.seq]">
                                            <pre class="mt-1 text-[10px] bg-gray-50 border border-gray-100 rounded p-2 overflow-x-auto max-h-60" x-text="JSON.stringify(ev.payload, null, 2)"></pre>
                                        </template>
                                    </div>
                                </div>
                            </div>
                        </template>
                    </div>
                </div>

                {{-- Right column --}}
                <div class="space-y-6">

                    {{-- Research --}}
                    <template x-if="job.research">
                        <div class="card p-5">
                            <h2 class="text-sm font-semibold text-gray-900 mb-3">Araştırma Sonucu</h2>
                            <dl class="text-xs space-y-1.5">
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Durum</dt><dd class="font-medium" x-text="adi.label('research', job.research.status)"></dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Sorgu (EN)</dt><dd class="text-right" x-text="(job.research.intent?.keywords || []).join(', ') || '—'"></dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Seçilen</dt><dd class="text-right font-medium" x-text="job.research.dataset_name || '—'"></dd></div>
                                <div class="flex justify-between gap-2" x-show="job.research.already_registered"><dt class="text-gray-500">Kayıt</dt><dd class="text-right">Zaten kayıtlıydı, yeniden kullanıldı</dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Kaynak</dt><dd x-text="job.research.source ? job.research.source + ':' + job.research.source_dataset_id : '—'"></dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Lisans</dt><dd class="text-right" x-text="selectedLicense()"></dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Boyut</dt><dd x-text="job.research.row_count ? job.research.row_count + ' satır × ' + job.research.column_count + ' sütun' : '—'"></dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">Hedef</dt><dd x-text="job.research.suggested_target || '—'"></dd></div>
                                <div class="flex justify-between gap-2"><dt class="text-gray-500">LLM çağrısı</dt><dd x-text="job.research.llm_calls_used"></dd></div>
                            </dl>
                            <p class="text-[11px] text-gray-600 mt-3" x-show="job.research.selection_rationale" x-text="job.research.selection_rationale"></p>
                            <template x-if="(job.research.top_candidates || []).length">
                                <div class="mt-3">
                                    <div class="text-[11px] font-semibold text-gray-700 mb-1">Adaylar</div>
                                    <ul class="text-[11px] space-y-1 max-h-36 overflow-y-auto">
                                        <template x-for="c in job.research.top_candidates" :key="c.source + c.source_id">
                                            <li class="flex justify-between gap-2"><span class="truncate" x-text="c.name"></span><span class="text-gray-400 flex-shrink-0" x-text="c.source + ':' + c.source_id"></span></li>
                                        </template>
                                    </ul>
                                </div>
                            </template>
                            <template x-if="(job.research.rejected_candidates || []).length">
                                <details class="mt-3">
                                    <summary class="text-[11px] font-semibold text-gray-700 cursor-pointer" x-text="'Reddedilen adaylar (' + job.research.rejected_candidates.length + ')'"></summary>
                                    <ul class="text-[11px] space-y-1 mt-1 max-h-40 overflow-y-auto">
                                        <template x-for="(r, i) in job.research.rejected_candidates" :key="i">
                                            <li><span class="font-medium" x-text="r.name"></span> <span class="text-gray-400" x-text="'[' + r.stage + ']'"></span> <span class="text-gray-600" x-text="r.reason"></span></li>
                                        </template>
                                    </ul>
                                </details>
                            </template>
                        </div>
                    </template>

                    {{-- Profile --}}
                    <template x-if="profileEvent()">
                        <div class="card p-5">
                            <h2 class="text-sm font-semibold text-gray-900 mb-3">Veri Profili (eğitim bölümü)</h2>
                            <p class="text-xs text-gray-700" x-text="profileEvent().message"></p>
                            <template x-if="Object.keys(profileEvent().payload?.dropped_columns || {}).length">
                                <div class="mt-2 text-[11px] text-gray-600">
                                    <span class="font-semibold">Çıkarılan sütunlar:</span>
                                    <span x-text="Object.entries(profileEvent().payload.dropped_columns).map(([c, r]) => c + ' (' + r + ')').join(', ')"></span>
                                </div>
                            </template>
                            <template x-if="(profileEvent().payload?.warnings || []).length">
                                <ul class="mt-2 text-[11px] text-amber-700 list-disc list-inside">
                                    <template x-for="(w, i) in profileEvent().payload.warnings" :key="i"><li x-text="w"></li></template>
                                </ul>
                            </template>
                        </div>
                    </template>

                    {{-- Memory --}}
                    <template x-if="memoryEvents().length">
                        <div class="card p-5">
                            <h2 class="text-sm font-semibold text-gray-900 mb-3">Deneyim Belleği</h2>
                            <template x-for="m in memoryEvents()" :key="m.seq">
                                <div class="mb-3 last:mb-0">
                                    <div class="flex items-center gap-2">
                                        <span class="px-2 py-0.5 rounded text-[10px] font-semibold"
                                              :class="m.event_type === 'memory_hit' ? 'bg-green-100 text-green-700' : (m.event_type === 'memory_miss' ? 'bg-amber-100 text-amber-700' : 'bg-gray-100 text-gray-600')"
                                              x-text="m.event_type === 'memory_hit' ? 'BULUNDU' : (m.event_type === 'memory_miss' ? 'BULUNAMADI' : 'ATLANDI')"></span>
                                        <span class="text-[11px] text-gray-600" x-text="m.mode ? 'Mod ' + m.mode : ''"></span>
                                    </div>
                                    <p class="text-[11px] text-gray-700 mt-1" x-text="m.message"></p>
                                    <template x-if="m.event_type === 'memory_hit'">
                                        <ul class="mt-1 text-[11px] space-y-1">
                                            <template x-for="e in m.payload.experiences" :key="e.experience_id">
                                                <li class="bg-green-50/60 rounded p-1.5">
                                                    <div><span class="font-medium" x-text="e.source_dataset_name"></span> — benzerlik <span class="font-semibold" x-text="adi.fmt(e.similarity, 3)"></span></div>
                                                    <div class="text-gray-500" x-text="'CV ' + e.primary_metric + '=' + adi.fmt(e.cv_primary_score) + ' · ' + e.reason"></div>
                                                </li>
                                            </template>
                                        </ul>
                                    </template>
                                </div>
                            </template>
                        </div>
                    </template>
                </div>
            </div>

            {{-- Attempts --}}
            <template x-if="attempts().length">
                <div class="card overflow-hidden">
                    <div class="px-5 py-3 border-b border-gray-100">
                        <h2 class="text-sm font-semibold text-gray-900">Denemeler ve Öz-Düzeltme <span class="text-xs text-gray-400 font-normal">(yalnızca çapraz doğrulama skorları; test seti seçimde kullanılmaz)</span></h2>
                    </div>
                    <div class="overflow-x-auto">
                        <table class="w-full text-xs">
                            <thead class="bg-gray-50 text-gray-500">
                                <tr>
                                    <th class="px-3 py-2 text-left">Mod</th>
                                    <th class="px-3 py-2 text-left">#</th>
                                    <th class="px-3 py-2 text-left">Durum</th>
                                    <th class="px-3 py-2 text-left">Karar kaynağı</th>
                                    <th class="px-3 py-2 text-left">Strateji</th>
                                    <th class="px-3 py-2 text-right">CV birincil</th>
                                    <th class="px-3 py-2 text-right">± std</th>
                                    <th class="px-3 py-2 text-right">CV ikincil</th>
                                    <th class="px-3 py-2 text-right">Süre</th>
                                    <th class="px-3 py-2 text-left">Geri bildirim</th>
                                </tr>
                            </thead>
                            <tbody class="divide-y divide-gray-50">
                                <template x-for="a in attempts()" :key="a.key">
                                    <tr :class="a.rejected ? 'bg-gray-50 text-gray-500' : (a.status === 'failed' ? 'bg-red-50/50' : '')">
                                        <td class="px-3 py-2" x-text="a.mode || '—'"></td>
                                        <td class="px-3 py-2" x-text="a.attempt_number"></td>
                                        <td class="px-3 py-2 whitespace-nowrap" x-text="adi.label('attemptStatus', a.status)"></td>
                                        <td class="px-3 py-2"><span class="px-1.5 py-0.5 rounded bg-violet-50 text-violet-700 text-[10px] whitespace-nowrap" x-text="adi.label('decision', a.decision_source)"></span></td>
                                        <td class="px-3 py-2 font-mono text-[10px]" x-text="strategyText(a.strategy)"></td>
                                        <td class="px-3 py-2 text-right font-semibold" x-text="a.rejected ? '—' : (a.primary_metric ? a.primary_metric + ' ' : '') + adi.fmt(a.cv_primary_score)"></td>
                                        <td class="px-3 py-2 text-right" x-text="adi.fmt(a.fold_std, 3)"></td>
                                        <td class="px-3 py-2 text-right" x-text="adi.fmt(a.cv_secondary_score)"></td>
                                        <td class="px-3 py-2 text-right whitespace-nowrap" x-text="a.duration_seconds ? adi.fmt(a.duration_seconds, 2) + ' sn' : '—'"></td>
                                        <td class="px-3 py-2 text-[11px] text-gray-600 min-w-56 max-w-md" x-text="a.rejected ? a.reason : (a.feedback?.recommendation || a.error || '')"></td>
                                    </tr>
                                </template>
                            </tbody>
                        </table>
                    </div>
                </div>
            </template>

            <template x-if="finalTests().length">
                <div class="card p-5">
                    <h2 class="text-sm font-semibold text-gray-900 mb-2">Held-out Test (yalnızca nihai değerlendirme)</h2>
                    <ul class="text-xs text-gray-700 space-y-1">
                        <template x-for="t in finalTests()" :key="t.seq"><li x-text="(isBatch && t.mode ? 'Mod ' + t.mode + ' — ' : '') + t.message"></li></template>
                    </ul>
                </div>
            </template>
        </div>
    </template>
</div>
@endsection

@push('scripts')
<script>
function workspace(jobId, statusUrl, reportBase) {
    return {
        jobId, statusUrl, reportBase,
        job: null,
        events: [],
        lastSeq: 0,
        delay: 1500,
        timer: null,
        inFlight: false,
        stopped: false,
        connectionError: null,
        notFound: false,
        agentFilter: '',
        expanded: {},
        agentOrder: ['orchestrator', 'research', 'analysis', 'memory', 'evaluation'],
        terminal: ['completed', 'failed', 'interrupted', 'cancelled'],
        nowTick: Date.now(),
        stageLabels: {
            running: 'Başlatılıyor', workflow_started: 'Başlatıldı', research_started: 'Araştırma', research_intent_extracted: 'Niyet çıkarma',
            dataset_candidates_found: 'Adaylar bulundu', candidate_rejected: 'Aday eleme', candidates_ranked: 'Aday sıralama', dataset_selected: 'Aday seçildi',
            dataset_downloaded: 'Veri indirildi', dataset_validated: 'Veri doğrulandı', dataset_registered: 'Veri kaydedildi', dataset_loading: 'Veri yükleniyor',
            profiling_started: 'Profil çıkarma', profiling_completed: 'Profil hazır', memory_search_started: 'Bellek araması', strategy_generated: 'Strateji önerildi',
            preprocessing_started: 'Ön işleme', evaluation_started: 'Çapraz doğrulama', evaluation_completed: 'Deneme bitti', evaluation_failed: 'Deneme başarısız',
            strategy_rejected: 'Strateji reddedildi', self_correction_requested: 'Öz-düzeltme', experience_saved: 'Belleğe yazma',
            final_evaluation_started: 'Son test', final_evaluation_completed: 'Son test bitti', analysis_run_started: 'Analiz başladı', analysis_run_finished: 'Analiz bitti',
        },

        start() {
            this.poll();
            setInterval(() => { this.nowTick = Date.now(); }, 1000);
            document.addEventListener('visibilitychange', () => {
                if (!document.hidden && !this.stopped && !this.inFlight) {
                    clearTimeout(this.timer);
                    this.poll();
                }
            });
        },

        async poll() {
            if (this.inFlight || this.stopped) {
                return;
            }
            this.inFlight = true;
            const res = await adi.request(this.statusUrl + '?after=' + this.lastSeq, { timeoutMs: 15000 });
            this.inFlight = false;
            if (res.status === 401) {
                this.stopped = true; // adi.request() is already opening the login page
                return;
            }

            if (res.ok) {
                this.connectionError = null;
                this.delay = 1500;
                const data = res.data;
                const fresh = (data.events || []).filter(e => e.seq > this.lastSeq);
                if (fresh.length) {
                    this.events.push(...fresh);
                    this.lastSeq = fresh[fresh.length - 1].seq;
                    this.$nextTick(() => {
                        const el = this.$refs.timeline;
                        if (el && !this.agentFilter) {
                            el.scrollTop = el.scrollHeight;
                        }
                    });
                }
                delete data.events;
                this.job = data;
                if (this.terminal.includes(data.status) && data.last_seq <= this.lastSeq) {
                    this.stopped = true;
                    return;
                }
            } else if (res.status === 404) {
                this.notFound = true;
                this.stopped = true;
                return;
            } else {
                // Respect the backend's Retry-After; otherwise back off exponentially.
                this.delay = res.data?.retry_after ? res.data.retry_after * 1000 : Math.min(this.delay * 2, 15000);
                this.connectionError = (res.data?.error || 'Durum alınamadı.') + ' Bağlantı yeniden deneniyor.';
            }
            const wait = document.hidden ? Math.max(this.delay, 5000) : this.delay;
            this.timer = setTimeout(() => this.poll(), wait);
        },

        get isBatch() { return this.job?.experiment_mode === 'ALL'; },
        get isDeterministic() { return this.job?.request?.llm_mode === 'deterministic'; },

        title() {
            const r = this.job.request || {};
            if (r.query) { return '“' + r.query + '”'; }
            if (r.upload_name) { return 'Yüklenen dosya: ' + r.upload_name; }
            if (this.job.research?.dataset_name) { return this.job.research.dataset_name; }
            const started = this.events.find(e => e.event_type === 'analysis_run_started');
            const name = started?.payload?.dataset_name;
            return name ? 'Veri seti: ' + name : 'Veri seti #' + (this.job.dataset_id ?? '—');
        },

        statusClass(s) {
            return { queued: 'bg-amber-100 text-amber-700', pending: 'bg-amber-100 text-amber-700', running: 'bg-violet-100 text-violet-700', completed: 'bg-green-100 text-green-700', failed: 'bg-red-100 text-red-700', interrupted: 'bg-amber-100 text-amber-700' }[s] || 'bg-gray-100 text-gray-600';
        },
        stageText() {
            if (adi.jobStatus(this.job) === 'queued') { return 'Sırada'; }
            if (this.terminal.includes(this.job.status)) { return 'Bitti'; }
            return this.stageLabels[this.job.current_stage] || this.job.current_stage || '—';
        },
        elapsedText() {
            let s = this.job.elapsed_seconds;
            if (this.job.status === 'running' && this.job.started_at) {
                const t = new Date(this.job.started_at.replace(' ', 'T') + 'Z').getTime();
                if (!Number.isNaN(t)) { s = (this.nowTick - t) / 1000; }
            }
            if (s === null || s === undefined) { return '—'; }
            s = Math.max(0, Math.round(s));
            return Math.floor(s / 60) + ' dk ' + (s % 60) + ' sn';
        },
        attemptsText() {
            const all = this.attempts();
            const rejected = all.filter(a => a.rejected).length;
            // Modes A and B always run once; a batch has no single limit.
            const mode = this.job.experiment_mode;
            const limit = this.isBatch ? '' : ' / ' + (['A', 'B'].includes(mode) ? 1 : (this.job.request?.max_attempts ?? '—'));
            return (all.length - rejected) + limit + (rejected ? ' (+' + rejected + ' ret)' : '');
        },
        selectedLicense() {
            const r = this.job.research;
            if (!r.source) { return '—'; }
            const c = (r.top_candidates || []).find(x => x.source === r.source && String(x.source_id) === String(r.source_dataset_id));
            return r.license || c?.license || 'Bilinmiyor / doğrulanmadı';
        },

        agentDot(state) {
            return { running: 'bg-violet-500 animate-pulse', completed: 'bg-green-500', failed: 'bg-red-500', skipped: 'bg-gray-300', waiting: 'bg-gray-200' }[state] || 'bg-gray-200';
        },
        agentBorder(state) {
            return { running: 'border-l-violet-500', completed: 'border-l-green-500', failed: 'border-l-red-500' }[state] || 'border-l-gray-200';
        },
        agentTextColor(state) {
            return { running: 'text-violet-700', completed: 'text-green-700', failed: 'text-red-700' }[state] || 'text-gray-400';
        },
        agentChip(agent) {
            return { orchestrator: 'bg-slate-100 text-slate-700', research: 'bg-sky-50 text-sky-700', analysis: 'bg-violet-50 text-violet-700', evaluation: 'bg-emerald-50 text-emerald-700', memory: 'bg-amber-50 text-amber-700' }[agent] || 'bg-gray-100 text-gray-600';
        },
        isFailure(type) {
            return /failed|rejected|no_suitable|interrupted|exceeded/.test(type);
        },
        lastMessage(agent) {
            for (let i = this.events.length - 1; i >= 0; i--) {
                if (this.events[i].agent === agent) { return this.events[i].message; }
            }
            return this.job.agents[agent] === 'skipped' ? 'Bu iş akışında kullanılmadı.' : 'Henüz olay yok.';
        },
        filteredEvents() {
            return this.agentFilter ? this.events.filter(e => e.agent === this.agentFilter) : this.events;
        },

        withModes() {
            let mode = this.job?.experiment_mode !== 'ALL' ? this.job?.experiment_mode : null;
            return this.events.map(e => {
                if (e.event_type === 'analysis_run_started') { mode = e.payload?.mode; }
                return { ...e, mode };
            });
        },
        attempts() {
            const out = [];
            let proposal = null; // strategy_generated carries the strategy and its source for the events below
            for (const e of this.withModes()) {
                if (e.event_type === 'strategy_generated') {
                    proposal = e.payload;
                } else if (['evaluation_completed', 'evaluation_failed'].includes(e.event_type) && e.payload) {
                    out.push({ status: e.event_type === 'evaluation_failed' ? 'failed' : 'success', strategy: proposal?.strategy, decision_source: proposal?.decision_source, ...e.payload, key: e.seq, mode: e.mode });
                } else if (e.event_type === 'strategy_rejected' && e.payload) {
                    out.push({ key: e.seq, mode: e.mode, rejected: true, status: e.payload.reason === 'duplicate' ? 'rejected' : 'invalid', attempt_number: e.payload.attempt_number, strategy: e.payload.strategy, decision_source: e.payload.decision_source ?? proposal?.decision_source, reason: e.message });
                }
            }
            return out;
        },
        profileEvent() {
            const evs = this.events.filter(e => e.event_type === 'profiling_completed');
            return evs.length ? evs[evs.length - 1] : null;
        },
        memoryEvents() {
            return this.withModes().filter(e => ['memory_hit', 'memory_miss', 'memory_skipped'].includes(e.event_type));
        },
        finalTests() {
            return this.withModes().filter(e => e.event_type === 'final_evaluation_completed');
        },
        runLinks() {
            if (this.job.status !== 'completed' && !(this.job.result?.runs || []).length) {
                return this.job.run_id && this.job.status === 'completed' ? [{ run_id: this.job.run_id }] : [];
            }
            const runs = (this.job.result?.runs || []).filter(r => r.run_id && r.status === 'completed');
            if (runs.length) {
                return runs.map(r => ({ run_id: r.run_id, mode: this.isBatch ? r.mode : null }));
            }
            return this.job.run_id && this.job.status === 'completed' ? [{ run_id: this.job.run_id }] : [];
        },
        strategyText(s) {
            if (!s) { return '—'; }
            return [s.imputation_numeric, s.imputation_categorical, s.scaling_method, s.encoding_method, s.outlier_handling, s.feature_selection].join(' · ');
        },
    };
}
</script>
@endpush
