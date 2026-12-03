@extends('layouts.app')

@section('title', 'Deney Karşılaştırması — ADI')
@section('page-title', 'Ön İşleme Yöntemlerini Karşılaştırmalı Analizi')
@section('page-subtitle', 'A/B/C/D deney modları performans kıyaslaması')

@section('header-actions')
<a href="{{ route('analysis.create') }}" class="btn-primary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/>
    </svg>
    Yeni Deney
</a>
@endsection

@section('content')

@if($error ?? false)
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{{ $error }}</div>
@endif

{{-- 4 Summary metric cards --}}
<div class="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
    @foreach([
        ['A', 'Referans Modu', 'Ön işlem yok', 'bg-slate-100', 'text-slate-700', 'bg-slate-50 border-slate-200'],
        ['B', 'Kural Tabanlı', 'Sabit ön işlem', 'bg-violet-100', 'text-violet-700', 'bg-violet-50/50 border-violet-100'],
        ['C', 'LLM Ajanlı', 'Tam ajanlar', 'bg-purple-100', 'text-purple-700', 'bg-purple-50/50 border-purple-100'],
        ['D', 'LLM + Bellek', 'Deneyim belleği aktif', 'bg-green-100', 'text-green-700', 'bg-green-50/50 border-green-100'],
    ] as [$mode, $name, $desc, $badgeBg, $badgeText, $cardBg])
    <div class="card p-5 {{ $cardBg }}">
        <div class="flex items-center justify-between mb-3">
            <span class="inline-flex items-center px-2 py-0.5 rounded text-xs font-bold {{ $badgeBg }} {{ $badgeText }}">
                Mod {{ $mode }}
            </span>
            <span class="text-xs text-slate-400">{{ count($byMode[$mode] ?? []) }} çalışma</span>
        </div>
        <div class="font-bold text-slate-900 text-sm">{{ $name }}</div>
        <div class="text-xs text-slate-500 mt-0.5">{{ $desc }}</div>
        @php
            $modeRuns = $byMode[$mode] ?? [];
            $modeScores = array_filter(array_column($modeRuns, 'best_cv_score'));
            $modeAvg = count($modeScores) ? array_sum($modeScores) / count($modeScores) : null;
        @endphp
        @if($modeAvg)
        <div class="mt-3 text-lg font-bold text-slate-900 font-mono">{{ number_format($modeAvg, 4) }}</div>
        <div class="text-[10px] text-slate-500">Ort. CV Skoru</div>
        @endif
    </div>
    @endforeach
</div>

@if(array_sum(array_map('count', $byMode)) === 0)
<div class="card p-16 text-center">
    <svg class="w-12 h-12 text-slate-200 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
    </svg>
    <p class="text-slate-500 font-medium">Karşılaştırılacak analiz bulunamadı</p>
    <p class="text-sm text-slate-400 mt-1">En az bir analiz tamamlandığında karşılaştırma grafiği görünür.</p>
    <a href="{{ route('analysis.create') }}" class="btn-primary mt-5 inline-flex">Analiz Başlat</a>
</div>
@else

{{-- "5 Adil Tahmin" Performance benchmark section --}}
<div class="card p-6 mb-6">
    <div class="flex items-center justify-between mb-5">
        <h2 class="font-semibold text-slate-900">5 Adil Tahmin Önekleri İçin Performans Kıyaslaması</h2>
        <span class="text-xs text-slate-400 bg-slate-100 px-2.5 py-1 rounded-full">Mod A/B/C/D</span>
    </div>
    <canvas id="modeCompareChart" height="120"></canvas>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">

    {{-- Comprehensive comparison table --}}
    <div class="lg:col-span-2">
        <div class="card overflow-hidden">
            <div class="p-5 border-b border-slate-100 flex items-center justify-between">
                <h2 class="font-semibold text-slate-900">Kapsamlı Karşılaştırma Tablosu</h2>
                <div class="flex items-center gap-1.5">
                    @foreach(['A','B','C','D'] as $m)
                    <span class="text-xs px-2 py-0.5 rounded font-medium
                        {{ $m === 'A' ? 'bg-slate-200 text-slate-700' :
                           ($m === 'B' ? 'bg-violet-100 text-violet-700' :
                           ($m === 'C' ? 'bg-purple-100 text-purple-700' :
                           'bg-green-100 text-green-700')) }}">
                        {{ $m }}
                    </span>
                    @endforeach
                </div>
            </div>

            {{-- Collect all unique datasets --}}
            @php
                $allRuns = collect($runs ?? []);
                $datasets = $allRuns->pluck('file_name')->unique()->values();
            @endphp

            @if($datasets->isEmpty())
            <div class="p-8 text-center text-slate-400 text-sm">Karşılaştırma verisi yok</div>
            @else
            <div class="overflow-x-auto">
                <table class="w-full text-sm data-table">
                    <thead>
                        <tr>
                            <th>VERİ SETİ</th>
                            <th class="text-center bg-slate-50">MOD A</th>
                            <th class="text-center bg-violet-50">MOD B</th>
                            <th class="text-center bg-purple-50">MOD C</th>
                            <th class="text-center bg-green-50">MOD D</th>
                            <th>EYLEM</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        @foreach($datasets as $dsName)
                        <tr class="hover:bg-slate-50 transition-colors">
                            <td>
                                <span class="font-medium text-slate-900 text-xs">{{ $dsName }}</span>
                            </td>
                            @foreach(['A','B','C','D'] as $mode)
                            @php
                                $modeRun = collect($byMode[$mode] ?? [])->firstWhere('file_name', $dsName);
                                $score = $modeRun ? ($modeRun['best_cv_score'] ?? null) : null;
                            @endphp
                            <td class="text-center">
                                @if($score !== null)
                                <span class="font-mono text-xs font-bold
                                    {{ $mode === 'D' ? 'text-green-700' : ($mode === 'C' ? 'text-purple-700' : 'text-slate-700') }}">
                                    {{ number_format($score, 4) }}
                                </span>
                                @else
                                <span class="text-slate-300 text-xs">—</span>
                                @endif
                            </td>
                            @endforeach
                            <td>
                                @php
                                    $bestRun = collect(array_merge(
                                        $byMode['D'] ?? [], $byMode['C'] ?? []
                                    ))->firstWhere('file_name', $dsName);
                                @endphp
                                @if($bestRun && isset($bestRun['id']) && ($bestRun['status'] ?? '') === 'completed')
                                <a href="{{ route('analysis.report', $bestRun['id']) }}"
                                   class="btn-secondary-sm">
                                    Rapor
                                </a>
                                @endif
                            </td>
                        </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>
            @endif
        </div>
    </div>

    {{-- RIGHT: Preprocessing methods matrix + count chart --}}
    <div class="space-y-5">

        {{-- Doughnut chart --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Mod Dağılımı</h3>
            <canvas id="modeCountChart" height="160"></canvas>
        </div>

        {{-- Preprocessing methods matrix --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Ön İşleme Yöntemleri Matrisi</h3>
            <div class="space-y-3">
                @foreach([
                    ['Scaling', 'StandardScaler / MinMaxScaler / RobustScaler'],
                    ['Encoding', 'OneHotEncoder / LabelEncoder / OrdinalEncoder'],
                    ['Missing', 'mean / median / mode / KNN'],
                    ['Outlier', 'IQR / Z-score / Isolation Forest'],
                ] as [$name, $options])
                <div class="border border-slate-100 rounded-xl p-3">
                    <div class="text-xs font-semibold text-slate-700 mb-1.5">{{ $name }}</div>
                    <div class="text-[11px] text-slate-400 leading-relaxed">{{ $options }}</div>
                </div>
                @endforeach
            </div>
        </div>
    </div>
</div>

{{-- Detailed tables per mode --}}
@foreach(['A','B','C','D'] as $mode)
@if(!empty($byMode[$mode]))
<div class="card overflow-hidden mb-5">
    <div class="px-5 py-3 bg-slate-50 border-b border-slate-200 flex items-center gap-3">
        <span class="inline-flex items-center px-2.5 py-1 rounded-lg text-xs font-bold
            {{ $mode === 'A' ? 'bg-slate-200 text-slate-700' :
               ($mode === 'B' ? 'bg-violet-100 text-violet-700' :
               ($mode === 'C' ? 'bg-purple-100 text-purple-700' :
               'bg-green-100 text-green-700')) }}">
            Mod {{ $mode }}
        </span>
        <span class="text-sm font-semibold text-slate-900">
            {{ ['A'=>'Referans Modu','B'=>'Kural Tabanlı','C'=>'LLM Ajanlı','D'=>'LLM + Bellek Destekli'][$mode] }}
        </span>
        <span class="text-xs text-slate-400 ml-auto">{{ count($byMode[$mode]) }} çalışma</span>
    </div>
    <div class="overflow-x-auto">
        <table class="w-full text-sm data-table">
            <thead>
                <tr>
                    <th>VERİ SETİ</th>
                    <th>HEDEF</th>
                    <th class="text-right">CV SKORU</th>
                    <th>DURUM</th>
                    <th></th>
                </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
                @foreach($byMode[$mode] as $run)
                <tr class="hover:bg-slate-50 transition-colors">
                    <td class="font-medium text-slate-900 text-xs">{{ $run['file_name'] ?? '—' }}</td>
                    <td class="text-xs text-slate-600">{{ $run['target_column'] ?? '—' }}</td>
                    <td class="text-right">
                        @if(isset($run['best_cv_score']))
                        <span class="font-mono text-sm font-bold text-slate-900">{{ number_format($run['best_cv_score'], 4) }}</span>
                        @else
                        <span class="text-slate-400 text-xs">—</span>
                        @endif
                    </td>
                    <td>
                        @php $st = $run['status'] ?? 'unknown'; @endphp
                        <span class="{{ $st === 'completed' ? 'badge-completed' : ($st === 'failed' ? 'badge-failed' : ($st === 'running' ? 'badge-running' : 'badge-pending')) }}">
                            {{ $st === 'completed' ? 'Tamamlandı' : ($st === 'failed' ? 'Başarısız' : ($st === 'running' ? 'Çalışıyor' : 'Bekliyor')) }}
                        </span>
                    </td>
                    <td class="text-right">
                        @if(($run['status'] ?? '') === 'completed' && isset($run['id']))
                        <a href="{{ route('analysis.report', $run['id']) }}" class="btn-secondary-sm">
                            Rapor
                        </a>
                        @endif
                    </td>
                </tr>
                @endforeach
            </tbody>
        </table>
    </div>
</div>
@endif
@endforeach
@endif

@push('scripts')
<script>
document.addEventListener('DOMContentLoaded', () => {
    const byMode = @json($byMode);
    const modes = ['A', 'B', 'C', 'D'];
    const modeLabels = ['Mod A (Referans)', 'Mod B (Kural)', 'Mod C (LLM)', 'Mod D (LLM+Bellek)'];
    const colors = [
        'rgba(100,116,139,0.85)',
        'rgba(59,130,246,0.85)',
        'rgba(139,92,246,0.85)',
        'rgba(16,185,129,0.85)'
    ];

    const avgScores = modes.map(m => {
        const runs = (byMode[m] || []).filter(r => r.best_cv_score != null);
        if (!runs.length) { return null; }
        return runs.reduce((s, r) => s + r.best_cv_score, 0) / runs.length;
    });
    const counts = modes.map(m => (byMode[m] || []).length);

    const compareCtx = document.getElementById('modeCompareChart');
    if (compareCtx) {
        new Chart(compareCtx, {
            type: 'bar',
            data: {
                labels: modeLabels,
                datasets: [{
                    label: 'Ortalama CV Skoru',
                    data: avgScores,
                    backgroundColor: colors,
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
                            label: (ctx) => ctx.raw ? ctx.raw.toFixed(4) : 'Veri yok'
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: false,
                        grid: { color: 'rgba(0,0,0,0.04)' },
                        ticks: { font: { size: 11 } }
                    },
                    x: {
                        grid: { display: false },
                        ticks: { font: { size: 11 } }
                    }
                }
            }
        });
    }

    const countCtx = document.getElementById('modeCountChart');
    if (countCtx) {
        new Chart(countCtx, {
            type: 'doughnut',
            data: {
                labels: modeLabels,
                datasets: [{
                    data: counts.some(c => c > 0) ? counts : [1, 1, 1, 1],
                    backgroundColor: colors,
                    borderWidth: 2,
                    borderColor: '#fff'
                }]
            },
            options: {
                responsive: true,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { font: { size: 10 }, boxWidth: 12, padding: 10 }
                    }
                }
            }
        });
    }
});
</script>
@endpush

@endsection
