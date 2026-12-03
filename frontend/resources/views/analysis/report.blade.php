@extends('layouts.app')

@section('title', 'Analiz Raporu — ADI')
@section('page-title', 'Otonom Veri Analizi ve Ön İşleme Sonuç Raporu')
@section('page-subtitle', isset($run['file_name']) ? $run['file_name'] : 'Run #' . $runId)

@section('header-actions')
<a href="{{ route('analysis.history') }}" class="btn-secondary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 19l-7-7m0 0l7-7m-7 7h18"/>
    </svg>
    Geçmişe Dön
</a>
@endsection

@section('content')

@if($error)
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{{ $error }}</div>
@endif

@if(!empty($run))

{{-- TOP: Big score card + summary --}}
<div class="grid grid-cols-1 lg:grid-cols-4 gap-4 mb-6">

    {{-- BIG SCORE --}}
    <div class="card p-5 bg-gradient-to-br from-violet-600 to-violet-700 text-white">
        @php $bestScore = $run['best_cv_score'] ?? null; @endphp
        <div class="text-xs font-semibold uppercase tracking-widest text-violet-200 mb-2">En İyi CV Skoru</div>
        <div class="text-4xl font-bold text-white mb-1">
            {{ $bestScore ? number_format($bestScore, 3) : '—' }}
        </div>
        <div class="text-violet-200 text-xs">F1/AUC</div>
        @if($bestScore && $bestScore >= 0.8)
        <div class="mt-3 inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-green-500/20 text-green-200 text-xs font-semibold">
            Mükemmel Performans
        </div>
        @elseif($bestScore && $bestScore >= 0.7)
        <div class="mt-3 inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-violet-500/20 text-violet-200 text-xs font-semibold">
            İyi Performans
        </div>
        @endif
    </div>

    {{-- Experiment mode --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 rounded-lg flex items-center justify-center
                {{ ($run['experiment_mode']??'') === 'A' ? 'bg-slate-100' :
                   (($run['experiment_mode']??'') === 'B' ? 'bg-violet-100' :
                   (($run['experiment_mode']??'') === 'C' ? 'bg-purple-100' : 'bg-green-100')) }}">
                <span class="font-bold text-sm
                    {{ ($run['experiment_mode']??'') === 'A' ? 'text-slate-700' :
                       (($run['experiment_mode']??'') === 'B' ? 'text-violet-700' :
                       (($run['experiment_mode']??'') === 'C' ? 'text-purple-700' : 'text-green-700')) }}">
                    {{ $run['experiment_mode'] ?? '—' }}
                </span>
            </div>
        </div>
        <div class="metric-value text-violet-600">Mod {{ $run['experiment_mode'] ?? '—' }}</div>
        <div class="metric-label">Deney Modu</div>
    </div>

    {{-- Target column --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-purple-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value text-xs font-mono">{{ $run['target_column'] ?? '—' }}</div>
        <div class="metric-label">Hedef Sütun</div>
    </div>

    {{-- Total attempts --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            @php $status = $run['status'] ?? 'unknown'; @endphp
            <div class="w-9 h-9 {{ $status === 'completed' ? 'bg-green-100' : ($status === 'failed' ? 'bg-red-100' : 'bg-amber-100') }} rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 {{ $status === 'completed' ? 'text-green-600' : ($status === 'failed' ? 'text-red-500' : 'text-amber-600') }}" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    @if($status === 'completed')
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                    @else
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"/>
                    @endif
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ count($attempts) }}</div>
        <div class="metric-label">Toplam Deneme</div>
    </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    {{-- MAIN CONTENT --}}
    <div class="lg:col-span-2 space-y-5">

        {{-- Değerleme Özet Raporlaması --}}
        <div class="card p-5">
            <div class="flex items-center gap-2 mb-4">
                <div class="w-6 h-6 bg-violet-100 rounded-md flex items-center justify-center">
                    <svg class="w-3.5 h-3.5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                    </svg>
                </div>
                <h2 class="font-semibold text-slate-900">Değerleme Özet Raporlaması</h2>
            </div>
            <div class="grid grid-cols-2 gap-4 text-sm">
                <div class="space-y-3">
                    <div class="flex justify-between py-2 border-b border-slate-50">
                        <span class="text-slate-500 text-xs">Veri Seti</span>
                        <span class="font-medium text-slate-900 text-xs truncate max-w-32">{{ $run['file_name'] ?? '—' }}</span>
                    </div>
                    <div class="flex justify-between py-2 border-b border-slate-50">
                        <span class="text-slate-500 text-xs">Hedef Değişken</span>
                        <span class="font-mono text-slate-900 text-xs">{{ $run['target_column'] ?? '—' }}</span>
                    </div>
                    <div class="flex justify-between py-2 border-b border-slate-50">
                        <span class="text-slate-500 text-xs">Deney Modu</span>
                        <span class="font-semibold text-slate-900 text-xs">Mod {{ $run['experiment_mode'] ?? '—' }}</span>
                    </div>
                    <div class="flex justify-between py-2">
                        <span class="text-slate-500 text-xs">Durum</span>
                        <span class="{{ $status === 'completed' ? 'badge-completed' : ($status === 'failed' ? 'badge-failed' : 'badge-running') }}">
                            {{ $status === 'completed' ? 'Tamamlandı' : ($status === 'failed' ? 'Başarısız' : ucfirst($status)) }}
                        </span>
                    </div>
                </div>
                <div class="space-y-3">
                    <div class="flex justify-between py-2 border-b border-slate-50">
                        <span class="text-slate-500 text-xs">Max Deneme</span>
                        <span class="font-semibold text-slate-900 text-xs">{{ $run['max_attempts'] ?? '3' }}</span>
                    </div>
                    <div class="flex justify-between py-2 border-b border-slate-50">
                        <span class="text-slate-500 text-xs">Rastgele Tohum</span>
                        <span class="font-mono text-slate-900 text-xs">{{ $run['random_seed'] ?? '42' }}</span>
                    </div>
                    <div class="flex justify-between py-2 border-b border-slate-50">
                        <span class="text-slate-500 text-xs">Run ID</span>
                        <span class="font-mono text-slate-900 text-xs">{{ $runId }}</span>
                    </div>
                    <div class="flex justify-between py-2">
                        <span class="text-slate-500 text-xs">Başlangıç</span>
                        <span class="text-slate-900 text-xs">{{ isset($run['created_at']) ? date('d.m.Y H:i', strtotime($run['created_at'])) : '—' }}</span>
                    </div>
                </div>
            </div>
        </div>

        {{-- Akademik doğruluk analizi chart --}}
        @if(!empty($attempts))
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-1">Akademik Not-Alıntı Bazı Tahmin Doğruluğu Analizi</h2>
            <p class="text-xs text-slate-500 mb-4">Cross-validation deneme skorları</p>
            <canvas id="cvChart" height="120"></canvas>
        </div>
        @endif

        {{-- Best strategy --}}
        @if($report && !empty($report['best_strategy']))
        @php $bs = $report['best_strategy']; @endphp
        <div class="card p-5">
            <div class="flex items-center gap-2 mb-4">
                <div class="w-6 h-6 bg-green-100 rounded-md flex items-center justify-center">
                    <svg class="w-3.5 h-3.5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
                    </svg>
                </div>
                <h2 class="font-semibold text-slate-900">Başarılı El Sıkışması & LightGBM/Boost Teknoloji</h2>
            </div>
            <div class="grid grid-cols-2 gap-3">
                @if(isset($bs['missing_value_strategy']))
                <div class="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <div class="text-xs text-slate-500 mb-1 uppercase tracking-wide text-[10px]">Eksik Değer</div>
                    <div class="font-semibold text-slate-900 text-sm">{{ $bs['missing_value_strategy'] }}</div>
                </div>
                @endif
                @if(isset($bs['scaling_strategy']))
                <div class="bg-violet-50 rounded-xl p-3 border border-violet-100">
                    <div class="text-xs text-violet-500 mb-1 uppercase tracking-wide text-[10px]">Ölçeklendirme</div>
                    <div class="font-semibold text-slate-900 text-sm">{{ $bs['scaling_strategy'] }}</div>
                </div>
                @endif
                @if(isset($bs['encoding_strategy']))
                <div class="bg-purple-50 rounded-xl p-3 border border-purple-100">
                    <div class="text-xs text-purple-500 mb-1 uppercase tracking-wide text-[10px]">Kodlama</div>
                    <div class="font-semibold text-slate-900 text-sm">{{ $bs['encoding_strategy'] }}</div>
                </div>
                @endif
                @if(isset($bs['outlier_strategy']))
                <div class="bg-amber-50 rounded-xl p-3 border border-amber-100">
                    <div class="text-xs text-amber-500 mb-1 uppercase tracking-wide text-[10px]">Aykırı Değer</div>
                    <div class="font-semibold text-slate-900 text-sm">{{ $bs['outlier_strategy'] }}</div>
                </div>
                @endif
            </div>
        </div>
        @endif

        {{-- Strategy comparison table --}}
        @if(!empty($attempts))
        <div class="card overflow-hidden">
            <div class="p-5 border-b border-slate-100 flex items-center justify-between">
                <h2 class="font-semibold text-slate-900">Strateji ve Dönüşüm Karşılaştırması</h2>
                <span class="text-xs text-slate-400">{{ count($attempts) }} deneme</span>
            </div>
            <div class="overflow-x-auto">
                <table class="w-full text-sm data-table">
                    <thead>
                        <tr>
                            <th>DENEME</th>
                            <th>STRATEJİ ADI</th>
                            <th class="text-right">CV SKORU</th>
                            <th>DURUM</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        @foreach($attempts as $attempt)
                        @php
                            $isMax = isset($attempt['cv_score']) && $attempt['cv_score'] == collect($attempts)->max('cv_score');
                        @endphp
                        <tr class="hover:bg-slate-50 transition-colors {{ $isMax ? 'bg-violet-50/50' : '' }}">
                            <td>
                                <div class="flex items-center gap-2">
                                    @if($isMax)
                                    <svg class="w-3.5 h-3.5 text-violet-600" fill="currentColor" viewBox="0 0 24 24">
                                        <path d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z"/>
                                    </svg>
                                    @endif
                                    <span class="font-semibold text-slate-900 text-xs">
                                        Deneme #{{ $attempt['attempt_number'] ?? ($loop->index + 1) }}
                                    </span>
                                </div>
                            </td>
                            <td class="text-xs text-slate-600">{{ $attempt['strategy_name'] ?? '—' }}</td>
                            <td class="text-right">
                                @if(isset($attempt['cv_score']))
                                <span class="font-mono font-bold text-sm {{ $isMax ? 'text-violet-700' : 'text-slate-700' }}">
                                    {{ number_format($attempt['cv_score'], 4) }}
                                </span>
                                @else
                                <span class="text-slate-400 text-xs">—</span>
                                @endif
                            </td>
                            <td>
                                @if(isset($attempt['error_message']))
                                <span class="badge-failed">Hata</span>
                                @else
                                <span class="badge-completed">Başarılı</span>
                                @endif
                            </td>
                        </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>
        </div>
        @endif

        {{-- LLM reasoning --}}
        @if($report && !empty($report['llm_reasoning']))
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-3">LLM Muhakemesi</h2>
            <div class="bg-slate-50 rounded-xl p-4 text-sm text-slate-700 leading-relaxed whitespace-pre-line border border-slate-100 font-mono text-xs">{{ $report['llm_reasoning'] }}</div>
        </div>
        @endif

        {{-- Memory used --}}
        @if($report && !empty($report['memory_used']))
        <div class="card p-5">
            <div class="flex items-center gap-2 mb-3">
                <svg class="w-4 h-4 text-purple-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
                </svg>
                <h2 class="font-semibold text-slate-900">Kullanılan Deneyim Belleği</h2>
            </div>
            <div class="bg-purple-50 rounded-xl p-4 border border-purple-100">
                <pre class="whitespace-pre-wrap font-mono text-xs text-slate-600">{{ json_encode($report['memory_used'], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE) }}</pre>
            </div>
        </div>
        @endif

        {{-- Bottom: Recommended preprocessing strategy comparison --}}
        <div class="card p-5 bg-gradient-to-r from-slate-50 to-violet-50 border-violet-100">
            <h2 class="font-semibold text-slate-900 mb-4">Önerilen Ön İşleme Stratejisi Karşılaştırma Raporu</h2>
            <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
                @foreach([
                    ['Scaling', 'StandardScaler', 'bg-violet-50 border-violet-100', 'text-violet-600'],
                    ['Encoding', 'OneHotEncoder', 'bg-purple-50 border-purple-100', 'text-purple-600'],
                    ['Missing', 'Median Imputer', 'bg-amber-50 border-amber-100', 'text-amber-600'],
                    ['Outlier', 'IQR Method', 'bg-green-50 border-green-100', 'text-green-600'],
                ] as [$name, $default, $bg, $textColor])
                @php
                    $strategyKey = strtolower($name) . '_strategy';
                    $strategyValue = $report && isset($report['best_strategy'][$strategyKey])
                        ? $report['best_strategy'][$strategyKey]
                        : $default;
                @endphp
                <div class="bg-white rounded-xl p-3 border border-slate-200">
                    <div class="text-[10px] text-slate-400 uppercase tracking-wide mb-1.5">{{ $name }}</div>
                    <div class="text-sm font-bold text-slate-900">{{ $strategyValue }}</div>
                    <div class="mt-1.5">
                        <span class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium {{ $bg }} {{ $textColor }} border">
                            Önerilen
                        </span>
                    </div>
                </div>
                @endforeach
            </div>
        </div>
    </div>

    {{-- RIGHT: Attempts + meta --}}
    <div class="space-y-5">

        {{-- Score summary --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Skor Özeti</h3>

            @if(!empty($attempts))
            @php
                $scores = array_filter(array_column($attempts, 'cv_score'));
                $bestAttemptScore = !empty($scores) ? max($scores) : null;
                $avgScore = !empty($scores) ? array_sum($scores) / count($scores) : null;
            @endphp
            <div class="space-y-3">
                @if($bestAttemptScore)
                <div class="bg-violet-50 rounded-xl p-3 text-center">
                    <div class="text-2xl font-bold text-violet-700 font-mono">{{ number_format($bestAttemptScore, 4) }}</div>
                    <div class="text-xs text-violet-500 mt-0.5">En İyi CV Skoru</div>
                </div>
                @endif
                @if($avgScore)
                <div class="bg-slate-50 rounded-xl p-3 text-center">
                    <div class="text-lg font-bold text-slate-700 font-mono">{{ number_format($avgScore, 4) }}</div>
                    <div class="text-xs text-slate-500 mt-0.5">Ortalama CV Skoru</div>
                </div>
                @endif
            </div>
            @else
            <p class="text-xs text-slate-400 text-center py-4">Skor verisi yok</p>
            @endif
        </div>

        {{-- Attempts list --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Deneme Detayları</h3>
            @if(empty($attempts))
            <p class="text-xs text-slate-400 text-center py-4">Deneme verisi yok</p>
            @else
            <div class="space-y-2.5">
                @foreach($attempts as $attempt)
                @php
                    $isMax = isset($attempt['cv_score']) && $attempt['cv_score'] == collect($attempts)->max('cv_score');
                @endphp
                <div class="rounded-xl p-3 border {{ $isMax ? 'border-violet-200 bg-violet-50' : 'border-slate-100 bg-slate-50' }}">
                    <div class="flex items-center justify-between mb-1.5">
                        <div class="flex items-center gap-1.5">
                            @if($isMax)
                            <span class="text-[10px] font-bold bg-violet-600 text-white px-1.5 py-0.5 rounded">BEST</span>
                            @endif
                            <span class="text-xs font-bold text-slate-800">
                                Deneme {{ $attempt['attempt_number'] ?? ($loop->index + 1) }}
                            </span>
                        </div>
                        @if(isset($attempt['cv_score']))
                        <span class="font-mono text-sm font-bold {{ $isMax ? 'text-violet-700' : 'text-slate-700' }}">
                            {{ number_format($attempt['cv_score'], 4) }}
                        </span>
                        @endif
                    </div>
                    @if(isset($attempt['strategy_name']))
                    <p class="text-[11px] text-slate-500">{{ $attempt['strategy_name'] }}</p>
                    @endif
                    @if(isset($attempt['error_message']))
                    <p class="text-[11px] text-red-600 mt-1">{{ Str::limit($attempt['error_message'], 80) }}</p>
                    @endif
                </div>
                @endforeach
            </div>
            @endif
        </div>

        {{-- Run meta --}}
        <div class="card p-5 text-sm">
            <h3 class="font-semibold text-slate-900 mb-3 text-sm">Çalışma Detayları</h3>
            <div class="space-y-2.5">
                <div class="flex justify-between py-1 border-b border-slate-50">
                    <span class="text-xs text-slate-500">Run ID</span>
                    <span class="font-mono text-xs text-slate-900">{{ $runId }}</span>
                </div>
                @if(isset($run['max_attempts']))
                <div class="flex justify-between py-1 border-b border-slate-50">
                    <span class="text-xs text-slate-500">Maks. Deneme</span>
                    <span class="text-xs font-semibold">{{ $run['max_attempts'] }}</span>
                </div>
                @endif
                @if(isset($run['random_seed']))
                <div class="flex justify-between py-1 border-b border-slate-50">
                    <span class="text-xs text-slate-500">Tohum</span>
                    <span class="font-mono text-xs">{{ $run['random_seed'] }}</span>
                </div>
                @endif
                @if(isset($run['created_at']))
                <div class="flex justify-between py-1">
                    <span class="text-xs text-slate-500">Başlangıç</span>
                    <span class="text-xs">{{ date('d.m.Y H:i', strtotime($run['created_at'])) }}</span>
                </div>
                @endif
            </div>
        </div>

        {{-- Download report --}}
        <div class="card p-4">
            <h3 class="font-semibold text-slate-900 mb-3 text-sm">Rapor İşlemleri</h3>
            <div class="space-y-2">
                <button class="btn-secondary w-full justify-center text-xs">
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                    </svg>
                    PDF Rapor İndir
                </button>
                <a href="{{ route('memory.index') }}" class="btn-secondary w-full justify-center text-xs">
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
                    </svg>
                    Bellek Aktarımı Görüntüle
                </a>
            </div>
        </div>
    </div>
</div>
@else
<div class="card p-16 text-center">
    <svg class="w-12 h-12 text-slate-200 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
    </svg>
    <p class="text-slate-500 font-medium">Rapor bulunamadı</p>
    <a href="{{ route('analysis.history') }}" class="btn-primary mt-5 inline-flex">Geçmişe Dön</a>
</div>
@endif

@push('scripts')
@if(!empty($attempts))
<script>
document.addEventListener('DOMContentLoaded', () => {
    const ctx = document.getElementById('cvChart');
    if (!ctx) { return; }
    const attempts = @json($attempts);
    const labels = attempts.map((a, i) => 'Deneme ' + (a.attempt_number ?? (i + 1)));
    const scores = attempts.map(a => a.cv_score ?? null);
    const validScores = scores.filter(Boolean);
    const maxScore = validScores.length ? Math.max(...validScores) : 0;

    new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'CV Skoru',
                data: scores,
                backgroundColor: scores.map(s =>
                    s === maxScore ? 'rgba(59,130,246,0.9)' : 'rgba(148,163,184,0.5)'
                ),
                borderRadius: 8,
                borderSkipped: false,
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => ctx.raw ? 'CV: ' + ctx.raw.toFixed(4) : 'Veri yok'
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: false,
                    grid: { color: 'rgba(0,0,0,0.05)' },
                    ticks: { font: { size: 11 } }
                },
                x: {
                    grid: { display: false },
                    ticks: { font: { size: 11 } }
                }
            }
        }
    });
});
</script>
@endif
@endpush

@endsection
