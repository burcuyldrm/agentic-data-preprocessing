@extends('layouts.app')

@section('title', 'Çalışma Alanı — ADI')
@section('page-title', 'Çalışma Alanı')
@section('page-subtitle', $jobId)

@section('header-actions')
<a href="{{ route('analysis.history') }}" class="btn-secondary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 19l-7-7m0 0l7-7m-7 7h18"/>
    </svg>
    Geçmişe Dön
</a>
@endsection

@section('content')
<div x-data="workspace('{{ $jobId }}', '{{ route('analysis.job-status', '__JOB__') }}')"
     x-init="startPolling()">

    {{-- TOP STATUS BAR --}}
    <div class="card p-5 mb-6">
        <div class="flex items-center justify-between">
            <div class="flex items-center gap-4">
                <div>
                    <div class="flex items-center gap-2 mb-1">
                        <span class="text-xs font-bold text-slate-500 uppercase tracking-widest">ÇALIŞMA ALANI:</span>
                        <span class="font-bold text-slate-900 text-sm" x-text="statusLabel"></span>
                        <span x-show="status === 'running' || status === 'pending'" x-cloak
                              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-bold bg-violet-600 text-white">
                            <span class="w-1.5 h-1.5 rounded-full bg-white animate-pulse inline-block"></span>
                            AKTİF ÇALIŞIYOR
                        </span>
                        <span x-show="status === 'completed'" x-cloak
                              class="badge-completed text-xs font-bold">
                            TAMAMLANDI
                        </span>
                        <span x-show="status === 'failed'" x-cloak
                              class="badge-failed text-xs font-bold">
                            BAŞARISIZ
                        </span>
                    </div>
                    <div class="text-xs text-slate-500 font-mono">İş ID: {{ $jobId }}</div>
                </div>
            </div>

            <div class="flex items-center gap-6">
                <div class="text-center">
                    <div class="text-sm font-bold text-slate-900" x-text="elapsedTime">00:00</div>
                    <div class="text-[10px] text-slate-500 uppercase tracking-wider">Geçen Süre</div>
                </div>
                <div class="text-center">
                    <div class="text-sm font-bold text-slate-900" x-text="attemptCount">0</div>
                    <div class="text-[10px] text-slate-500 uppercase tracking-wider">Deneme</div>
                </div>
                <div class="text-center">
                    <div class="text-sm font-bold text-violet-700 font-mono" x-text="cvScore">—</div>
                    <div class="text-[10px] text-slate-500 uppercase tracking-wider">CV Skor</div>
                </div>
                <div>
                    <span x-show="status === 'running' || status === 'pending'" x-cloak
                          class="badge-running">Çalışıyor</span>
                    <span x-show="status === 'completed'" x-cloak class="badge-completed">Tamamlandı</span>
                    <span x-show="status === 'failed'" x-cloak class="badge-failed">Başarısız</span>
                    <span x-show="status === null" x-cloak class="badge-pending">Bağlanıyor...</span>
                </div>
            </div>
        </div>
    </div>

    {{-- Completion CTA --}}
    <div x-show="status === 'completed'" x-cloak class="mb-6">
        <div class="card p-5 bg-green-50 border-green-200">
            <div class="flex items-center justify-between">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-green-100 rounded-full flex items-center justify-center">
                        <svg class="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                        </svg>
                    </div>
                    <div>
                        <div class="font-semibold text-green-900">Analiz Başarıyla Tamamlandı!</div>
                        <div class="text-sm text-green-700">Sonuç raporu hazır.</div>
                    </div>
                </div>
                <a :href="reportUrl" class="btn-primary">
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                    </svg>
                    Raporu Görüntüle
                </a>
            </div>
        </div>
    </div>

    {{-- Failed state --}}
    <div x-show="status === 'failed'" x-cloak class="mb-6">
        <div class="card p-5 bg-red-50 border-red-200">
            <div class="flex items-center gap-3">
                <div class="w-10 h-10 bg-red-100 rounded-full flex items-center justify-center flex-shrink-0">
                    <svg class="w-6 h-6 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                    </svg>
                </div>
                <div class="flex-1">
                    <div class="font-semibold text-red-900">Analiz Başarısız</div>
                    <div class="text-sm text-red-700" x-text="errorMessage || 'Pipeline çalıştırılırken bir hata oluştu.'"></div>
                </div>
                <a href="{{ route('analysis.create') }}" class="btn-secondary">Tekrar Dene</a>
            </div>
        </div>
    </div>

    {{-- 3-AGENT VISUALIZATION --}}
    <div class="card p-6 mb-6">
        <div class="flex items-center justify-between mb-6">
            <h2 class="font-semibold text-slate-900">3-Ajan Deterministik Mimari & Orkestratör Akışı</h2>
            <button onclick="window.location.reload()" class="btn-secondary-sm">
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
                </svg>
                Yenile
            </button>
        </div>

        {{-- Orchestrator --}}
        <div class="border-2 border-violet-200 bg-violet-50 rounded-xl p-4 mb-4">
            <div class="flex items-center justify-between">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-violet-600 rounded-xl flex items-center justify-center">
                        <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2v-4M9 21H5a2 2 0 01-2-2v-4m0 0h18"/>
                        </svg>
                    </div>
                    <div>
                        <div class="font-bold text-violet-900">Deterministic Orchestrator</div>
                        <div class="text-xs text-violet-600 mt-0.5">Bayrak: Mevcut | Durum: Koordinasyon</div>
                    </div>
                </div>
                <span class="badge bg-violet-600 text-white font-semibold">Aktif</span>
            </div>
        </div>

        {{-- Arrows down --}}
        <div class="flex justify-around mb-2 px-16">
            <svg class="w-5 h-8 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 14l-7 7m0 0l-7-7m7 7V3"/>
            </svg>
            <svg class="w-5 h-8 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 14l-7 7m0 0l-7-7m7 7V3"/>
            </svg>
            <svg class="w-5 h-8 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 14l-7 7m0 0l-7-7m7 7V3"/>
            </svg>
        </div>

        {{-- Three agents --}}
        <div class="grid grid-cols-3 gap-4 relative">

            {{-- Arrow between agents (Research -> Preprocessing) --}}
            <div class="absolute top-1/2 left-1/3 transform -translate-y-1/2 -translate-x-2 z-10 hidden lg:block">
                <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14 5l7 7m0 0l-7 7m7-7H3"/>
                </svg>
            </div>
            {{-- Arrow (Preprocessing -> Evaluation) --}}
            <div class="absolute top-1/2 left-2/3 transform -translate-y-1/2 -translate-x-2 z-10 hidden lg:block">
                <svg class="w-5 h-5 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14 5l7 7m0 0l-7 7m7-7H3"/>
                </svg>
            </div>

            {{-- Research Agent --}}
            <div class="border-2 rounded-xl p-4 transition-all duration-500"
                 :class="{
                     'border-green-300 bg-green-50': agentStatuses.research === 'completed',
                     'border-violet-300 bg-violet-50': agentStatuses.research === 'running',
                     'border-red-300 bg-red-50': agentStatuses.research === 'failed',
                     'border-slate-200 bg-white': !agentStatuses.research || agentStatuses.research === 'pending'
                 }">
                <div class="flex items-center gap-2 mb-3">
                    <div class="w-7 h-7 bg-violet-600/15 rounded-lg flex items-center justify-center">
                        <div class="w-2.5 h-2.5 rounded-full bg-violet-500"></div>
                    </div>
                    <span class="text-sm font-bold text-slate-900">Research Agent</span>
                </div>
                <div class="mb-3">
                    <span x-show="agentStatuses.research === 'completed'" x-cloak class="badge-completed">Başarılı</span>
                    <span x-show="agentStatuses.research === 'running'" x-cloak class="badge-running">Çalışıyor</span>
                    <span x-show="agentStatuses.research === 'failed'" x-cloak class="badge-failed">Başarısız</span>
                    <span x-show="!agentStatuses.research || agentStatuses.research === 'pending'" x-cloak class="badge-pending">Bekliyor</span>
                </div>
                <p class="text-xs text-slate-500 leading-relaxed">Kaynak analiz, veri keşfi ve metadata toplama</p>
                <div class="mt-3 text-[11px] text-slate-400">
                    <span x-text="agentStatuses.research === 'completed' ? 'Kaynak analiz tamamlandı' : (agentStatuses.research === 'running' ? 'Veri keşfi yapılıyor...' : 'Başlamayı bekliyor')"></span>
                </div>
            </div>

            {{-- Preprocessing Agent --}}
            <div class="border-2 rounded-xl p-4 transition-all duration-500"
                 :class="{
                     'border-green-300 bg-green-50': agentStatuses.preprocessing === 'completed',
                     'border-purple-300 bg-purple-50': agentStatuses.preprocessing === 'running',
                     'border-red-300 bg-red-50': agentStatuses.preprocessing === 'failed',
                     'border-slate-200 bg-white': !agentStatuses.preprocessing || agentStatuses.preprocessing === 'pending'
                 }">
                <div class="flex items-center gap-2 mb-3">
                    <div class="w-7 h-7 bg-purple-600/15 rounded-lg flex items-center justify-center">
                        <div class="w-2.5 h-2.5 rounded-full bg-purple-500"></div>
                    </div>
                    <span class="text-sm font-bold text-slate-900">Preprocessing Agent</span>
                </div>
                <div class="mb-3">
                    <span x-show="agentStatuses.preprocessing === 'completed'" x-cloak class="badge-completed">Başarılı</span>
                    <span x-show="agentStatuses.preprocessing === 'running'" x-cloak class="badge bg-purple-100 text-purple-800">Çalışıyor</span>
                    <span x-show="agentStatuses.preprocessing === 'failed'" x-cloak class="badge-failed">Başarısız</span>
                    <span x-show="!agentStatuses.preprocessing || agentStatuses.preprocessing === 'pending'" x-cloak class="badge-pending">Bekliyor</span>
                </div>
                <p class="text-xs text-slate-500 leading-relaxed">Veri kalitesini iyileştirme ve özellik mühendisliği</p>
                <div class="mt-3 text-[11px] text-slate-400">
                    <span x-text="agentStatuses.preprocessing === 'running' ? 'Veri kalitesi iyileştiriliyor...' : (agentStatuses.preprocessing === 'completed' ? 'Ön işleme tamamlandı' : 'Research Agent bekleniyor')"></span>
                </div>
            </div>

            {{-- Evaluation Agent --}}
            <div class="border-2 rounded-xl p-4 transition-all duration-500"
                 :class="{
                     'border-green-300 bg-green-50': agentStatuses.evaluation === 'completed',
                     'border-green-200 bg-green-50/50': agentStatuses.evaluation === 'running',
                     'border-red-300 bg-red-50': agentStatuses.evaluation === 'failed',
                     'border-slate-200 bg-white': !agentStatuses.evaluation || agentStatuses.evaluation === 'pending'
                 }">
                <div class="flex items-center gap-2 mb-3">
                    <div class="w-7 h-7 bg-green-600/15 rounded-lg flex items-center justify-center">
                        <div class="w-2.5 h-2.5 rounded-full bg-green-500"></div>
                    </div>
                    <span class="text-sm font-bold text-slate-900">Evaluation Agent</span>
                </div>
                <div class="mb-3">
                    <span x-show="agentStatuses.evaluation === 'completed'" x-cloak class="badge-completed">Başarılı</span>
                    <span x-show="agentStatuses.evaluation === 'running'" x-cloak class="badge-running">Çalışıyor</span>
                    <span x-show="agentStatuses.evaluation === 'failed'" x-cloak class="badge-failed">Başarısız</span>
                    <span x-show="!agentStatuses.evaluation || agentStatuses.evaluation === 'pending'" x-cloak class="badge-pending">Bekliyor</span>
                </div>
                <p class="text-xs text-slate-500 leading-relaxed">Erken denetim ile özdenetim ve optimizasyon</p>
                <div class="mt-3 text-[11px] text-slate-400">
                    <span x-text="agentStatuses.evaluation === 'running' ? 'Öz-düzeltme çalışıyor...' : (agentStatuses.evaluation === 'completed' ? 'Değerlendirme tamamlandı' : 'Preprocessing bekleniyor')"></span>
                </div>
                {{-- Self-correction arrow back to preprocessing --}}
                <div class="mt-2 flex items-center gap-1">
                    <span class="text-[10px] text-green-600 font-medium">(self-correct)</span>
                </div>
            </div>
        </div>
    </div>

    {{-- MAIN CONTENT below visualization --}}
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">

        {{-- LEFT: Chart + strategy table --}}
        <div class="lg:col-span-2 space-y-5">

            {{-- Attempt scores chart --}}
            <div class="card p-5">
                <h3 class="font-semibold text-slate-900 mb-4">Deneme İşleme Çıkış Grafiği</h3>
                <canvas id="attemptChart" height="100"></canvas>
                <div x-show="attemptScores.length === 0" class="text-center text-slate-400 text-sm py-6">
                    Henüz deneme verisi yok — analiz çalışmaya devam ediyor...
                </div>
            </div>

            {{-- Strategy comparison table --}}
            <div class="card overflow-hidden">
                <div class="p-5 border-b border-slate-100 flex items-center justify-between">
                    <h3 class="font-semibold text-slate-900">Strateji Karşılaştırma Kataloğu</h3>
                    <span class="text-xs text-slate-400" x-text="attempts.length + ' deneme'"></span>
                </div>
                <div x-show="attempts.length === 0" class="p-8 text-center text-slate-400 text-sm">
                    Strateji verileri bekleniyor...
                </div>
                <div x-show="attempts.length > 0" x-cloak>
                    <table class="w-full text-sm data-table">
                        <thead>
                            <tr>
                                <th>Deneme</th>
                                <th>Strateji</th>
                                <th>CV Skoru</th>
                                <th>Durum</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-100">
                            <template x-for="(attempt, i) in attempts" :key="i">
                                <tr class="hover:bg-slate-50">
                                    <td class="font-medium text-slate-900" x-text="'#' + (attempt.attempt_number || (i+1))"></td>
                                    <td class="text-slate-600 text-xs" x-text="attempt.strategy_name || '—'"></td>
                                    <td>
                                        <span class="font-mono font-bold text-violet-700"
                                              x-text="attempt.cv_score ? parseFloat(attempt.cv_score).toFixed(4) : '—'"></span>
                                    </td>
                                    <td>
                                        <span class="badge-completed" x-show="!attempt.error_message">Başarılı</span>
                                        <span class="badge-failed" x-show="attempt.error_message">Hata</span>
                                    </td>
                                </tr>
                            </template>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

        {{-- RIGHT: Status log + timeline --}}
        <div class="space-y-5">

            {{-- Status updates log --}}
            <div class="card p-5">
                <h3 class="font-semibold text-slate-900 mb-4">Özderim & Git Bildirimi</h3>
                <div class="space-y-2.5 max-h-64 overflow-y-auto" id="statusLog">
                    <div class="flex gap-2.5 text-xs" x-show="status === null">
                        <div class="w-1.5 h-1.5 rounded-full bg-slate-300 mt-1 flex-shrink-0"></div>
                        <span class="text-slate-500">Sisteme bağlanılıyor...</span>
                    </div>
                    <template x-for="(log, i) in statusLogs" :key="i">
                        <div class="flex gap-2.5 text-xs">
                            <div class="w-1.5 h-1.5 rounded-full mt-1 flex-shrink-0"
                                 :class="{
                                     'bg-green-500': log.type === 'success',
                                     'bg-violet-500': log.type === 'info',
                                     'bg-amber-500': log.type === 'warning',
                                     'bg-red-500': log.type === 'error'
                                 }"></div>
                            <div>
                                <span class="text-slate-400 mr-1" x-text="log.time"></span>
                                <span class="text-slate-700" x-text="log.message"></span>
                            </div>
                        </div>
                    </template>
                </div>
            </div>

            {{-- Timeline --}}
            <div class="card p-5">
                <h3 class="font-semibold text-slate-900 mb-4">Okay Zaman Çizgisi</h3>
                <div class="space-y-3">
                    @foreach([
                        [1, 'Veri Yükleme', 'CSV okunuyor'],
                        [2, 'Profilleme', 'İstatistiksel analiz'],
                        [3, 'Görev Tespiti', 'Problem türü belirleniyor'],
                        [4, 'Ön İşlem Stratejisi', 'LLM ajan kararı'],
                        [5, 'Pipeline Uygulaması', 'Strateji uygulanıyor'],
                        [6, 'Model Değerlendirme', 'Cross-validation'],
                    ] as [$step, $label, $desc])
                    <div class="flex gap-3 items-start">
                        <div class="flex-shrink-0 mt-0.5">
                            <div class="w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-bold transition-colors"
                                 :class="currentStep >= {{ $step }} ? (currentStep > {{ $step }} ? 'bg-green-100 text-green-700' : 'bg-violet-100 text-violet-700') : 'bg-slate-100 text-slate-400'">
                                {{ $step }}
                            </div>
                        </div>
                        <div>
                            <div class="text-xs font-semibold text-slate-900">{{ $label }}</div>
                            <div class="text-[11px] text-slate-400">{{ $desc }}</div>
                        </div>
                    </div>
                    @endforeach
                </div>
            </div>
        </div>
    </div>

    {{-- BOTTOM: Deterministic guarantee info box --}}
    <div class="card p-5 bg-gradient-to-r from-slate-50 to-violet-50 border-violet-100">
        <div class="flex items-start gap-4">
            <div class="w-10 h-10 bg-violet-600 rounded-xl flex items-center justify-center flex-shrink-0">
                <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z"/>
                </svg>
            </div>
            <div>
                <h3 class="font-semibold text-slate-900 mb-1">Deterministic & Akademik Yeniden Üretilebilirlik Garantisi</h3>
                <p class="text-sm text-slate-600 leading-relaxed">
                    Bu sistem Fırat Üniversitesi Yapay Zekâ ve Veri Mühendisliği Tasarımı dersi kapsamında geliştirilmiştir.
                    Tüm analizler deterministik tohumla (seed=42) çalıştırılır, her adım kaydedilir ve sonuçlar tam olarak
                    yeniden üretilebilir. A/B/C/D deney modları, ön işleme yöntemlerini karşılaştırmalı değerlendirmeye olanak tanır.
                </p>
            </div>
        </div>
    </div>

</div>
@endsection

@push('scripts')
<script>
function workspace(jobId, statusUrlTemplate) {
    return {
        status: null,
        statusLabel: 'Bağlanıyor...',
        reportUrl: null,
        errorMessage: null,
        pollInterval: null,
        elapsedTime: '00:00',
        startTime: Date.now(),
        attemptCount: 0,
        cvScore: '—',
        attempts: [],
        attemptScores: [],
        statusLogs: [],
        currentStep: 1,
        agentStatuses: {
            research: 'pending',
            preprocessing: 'pending',
            evaluation: 'pending'
        },
        chart: null,

        startPolling() {
            this.addLog('info', 'Analiz durumu sorgulanıyor...');
            this.poll();
            this.pollInterval = setInterval(() => this.poll(), 3000);

            // Elapsed time counter
            setInterval(() => {
                const elapsed = Math.floor((Date.now() - this.startTime) / 1000);
                const mins = Math.floor(elapsed / 60).toString().padStart(2, '0');
                const secs = (elapsed % 60).toString().padStart(2, '0');
                this.elapsedTime = mins + ':' + secs;
            }, 1000);
        },

        addLog(type, message) {
            const now = new Date();
            const time = now.getHours().toString().padStart(2,'0') + ':' +
                         now.getMinutes().toString().padStart(2,'0') + ':' +
                         now.getSeconds().toString().padStart(2,'0');
            this.statusLogs.unshift({ type, message, time });
            if (this.statusLogs.length > 20) { this.statusLogs.pop(); }
        },

        async poll() {
            const url = statusUrlTemplate.replace('__JOB__', jobId);
            try {
                const res = await fetch(url, {
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                if (!res.ok) { return; }
                const data = await res.json();

                const prevStatus = this.status;
                this.status = data.status;

                // Status label
                if (data.status === 'running') {
                    this.statusLabel = 'AKTİF ÇALIŞIYOR';
                } else if (data.status === 'completed') {
                    this.statusLabel = 'TAMAMLANDI';
                } else if (data.status === 'failed') {
                    this.statusLabel = 'BAŞARISIZ';
                } else {
                    this.statusLabel = 'BEKLİYOR';
                }

                // Update attempt data
                if (data.attempts) {
                    this.attempts = data.attempts;
                    this.attemptCount = data.attempts.length;
                    const scores = data.attempts
                        .map(a => a.cv_score)
                        .filter(s => s != null);
                    if (scores.length > 0) {
                        const best = Math.max(...scores);
                        this.cvScore = best.toFixed(4);
                        this.attemptScores = scores;
                        this.updateChart(data.attempts);
                    }
                }

                if (data.attempt_count) {
                    this.attemptCount = data.attempt_count;
                }
                if (data.best_cv_score) {
                    this.cvScore = parseFloat(data.best_cv_score).toFixed(4);
                }

                // Update agent statuses based on job status and attempt data
                this.updateAgentStatuses(data);

                // Update step counter
                if (data.status === 'running') {
                    this.currentStep = Math.min(5, Math.max(2, 2 + (data.attempts?.length || 0)));
                } else if (data.status === 'completed') {
                    this.currentStep = 7;
                }

                // Log status changes
                if (prevStatus !== data.status) {
                    if (data.status === 'completed') {
                        this.addLog('success', 'Analiz başarıyla tamamlandı!');
                    } else if (data.status === 'running' && prevStatus !== 'running') {
                        this.addLog('info', 'Analiz çalışmaya başladı.');
                    } else if (data.status === 'failed') {
                        this.addLog('error', 'Analiz başarısız oldu.');
                    }
                }

                if (data.status === 'completed' && data.run_id) {
                    this.reportUrl = '/analysis/' + data.run_id + '/report';
                    this.addLog('success', 'Rapor hazır. Yönlendiriliyor...');
                    clearInterval(this.pollInterval);
                    setTimeout(() => { window.location.href = this.reportUrl; }, 3000);
                } else if (data.status === 'failed') {
                    this.errorMessage = data.error || 'Pipeline başarısız oldu.';
                    clearInterval(this.pollInterval);
                }
            } catch (e) {
                console.error('Polling error:', e);
                this.addLog('warning', 'Bağlantı hatası, yeniden deneniyor...');
            }
        },

        updateAgentStatuses(data) {
            if (data.status === 'completed') {
                this.agentStatuses = {
                    research: 'completed',
                    preprocessing: 'completed',
                    evaluation: 'completed'
                };
            } else if (data.status === 'running') {
                const count = data.attempts?.length || 0;
                if (count === 0) {
                    this.agentStatuses = { research: 'running', preprocessing: 'pending', evaluation: 'pending' };
                } else if (count === 1) {
                    this.agentStatuses = { research: 'completed', preprocessing: 'running', evaluation: 'pending' };
                } else {
                    this.agentStatuses = { research: 'completed', preprocessing: 'completed', evaluation: 'running' };
                }
            } else if (data.status === 'failed') {
                this.agentStatuses = { research: 'failed', preprocessing: 'failed', evaluation: 'failed' };
            }
        },

        updateChart(attempts) {
            const ctx = document.getElementById('attemptChart');
            if (!ctx) { return; }

            const labels = attempts.map((a, i) => 'Deneme ' + (a.attempt_number || (i + 1)));
            const scores = attempts.map(a => a.cv_score ?? null);
            const maxScore = Math.max(...scores.filter(Boolean));

            if (this.chart) {
                this.chart.data.labels = labels;
                this.chart.data.datasets[0].data = scores;
                this.chart.data.datasets[0].backgroundColor = scores.map(s =>
                    s === maxScore ? 'rgba(59,130,246,0.9)' : 'rgba(148,163,184,0.5)'
                );
                this.chart.update();
                return;
            }

            this.chart = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels,
                    datasets: [{
                        label: 'CV Skoru',
                        data: scores,
                        backgroundColor: scores.map(s => s === maxScore ? 'rgba(59,130,246,0.9)' : 'rgba(148,163,184,0.5)'),
                        borderRadius: 6,
                    }]
                },
                options: {
                    responsive: true,
                    plugins: { legend: { display: false } },
                    scales: {
                        y: {
                            beginAtZero: false,
                            grid: { color: 'rgba(0,0,0,0.05)' },
                            ticks: { font: { size: 11 } }
                        },
                        x: { grid: { display: false }, ticks: { font: { size: 11 } } }
                    }
                }
            });
        }
    };
}
</script>
@endpush
