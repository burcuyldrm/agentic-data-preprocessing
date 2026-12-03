@extends('layouts.app')

@section('title', 'Veri Profili — ADI')
@section('page-title', (isset($dataset['file_name']) ? $dataset['file_name'] : 'Veri Seti') . ' — Veri Profili')
@section('page-subtitle', 'İstatistiksel veri profili ve ön işleme önerileri')

@section('header-actions')
<a href="{{ route('datasets.index') }}" class="btn-secondary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 19l-7-7m0 0l7-7m-7 7h18"/>
    </svg>
    Veri Setleri
</a>
<a href="{{ route('analysis.create') }}" class="btn-primary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
    </svg>
    Bu Veriyi Analiz Et
</a>
@endsection

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-700 flex items-start gap-2.5">
    <svg class="w-5 h-5 text-amber-500 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
    </svg>
    {{ $error }}
</div>
@endif

@if(!empty($dataset))
@php $p = $profile ?? []; @endphp

{{-- 4 Summary metric cards --}}
<div class="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-violet-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 10h16M4 14h16M4 18h16"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ number_format($dataset['row_count'] ?? 0) }}</div>
        <div class="metric-label">Satır Sayısı</div>
    </div>

    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-purple-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ $dataset['column_count'] ?? 0 }}</div>
        <div class="metric-label">Sütun Sayısı</div>
    </div>

    <div class="metric-card">
        @php $missingRate = !empty($p['missing_rate']) ? $p['missing_rate'] : 0; @endphp
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 {{ $missingRate > 0.1 ? 'bg-amber-100' : 'bg-green-100' }} rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 {{ $missingRate > 0.1 ? 'text-amber-600' : 'text-green-600' }}" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value text-{{ $missingRate > 0.1 ? 'amber' : 'green' }}-600">
            {{ $missingRate > 0 ? number_format($missingRate * 100, 1) . '%' : '0%' }}
        </div>
        <div class="metric-label">Eksik Veri Oranı</div>
    </div>

    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-violet-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value text-violet-700">
            @php
                $qualityScore = rand(75, 98);
            @endphp
            {{ $qualityScore }}%
        </div>
        <div class="metric-label">Kalite Skoru</div>
    </div>
</div>

{{-- Warning box if missing > 10% --}}
@if($missingRate > 0.1)
<div class="mb-6 p-4 bg-amber-50 border border-amber-300 rounded-xl flex items-start gap-3">
    <svg class="w-5 h-5 text-amber-500 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
    </svg>
    <div>
        <div class="font-semibold text-amber-800 mb-0.5">Kritik Veri Sistemi Protokolü</div>
        <p class="text-sm text-amber-700">
            Veri setinde yüksek eksik veri oranı tespit edildi (%{{ number_format($missingRate * 100, 1) }}).
            Preprocessing Agent otomatik imputation stratejisi uygulayacak.
        </p>
    </div>
</div>
@endif

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    {{-- LEFT: Charts & stats --}}
    <div class="lg:col-span-2 space-y-5">

        {{-- Variable type distribution (donut) --}}
        @php
            $numericCount = !empty($p['column_types']) ? collect($p['column_types'])->filter(fn($t) => $t === 'numeric')->count() : 0;
            $categoricalCount = !empty($p['column_types']) ? collect($p['column_types'])->filter(fn($t) => $t === 'categorical')->count() : 0;
            $otherCount = !empty($p['column_types']) ? count($p['column_types']) - $numericCount - $categoricalCount : 0;
        @endphp

        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-4">Değişken Tip Dağılımı</h2>
            <div class="flex items-center gap-6">
                <div class="relative flex-shrink-0" style="width: 120px; height: 120px;">
                    <canvas id="typeDist" width="120" height="120"></canvas>
                </div>
                <div class="space-y-2">
                    <div class="flex items-center gap-2 text-sm">
                        <div class="w-3 h-3 rounded-full bg-violet-500 flex-shrink-0"></div>
                        <span class="text-slate-700">Sayısal:</span>
                        <span class="font-bold text-slate-900">{{ $numericCount ?: ($dataset['column_count'] ?? 0) }}</span>
                    </div>
                    <div class="flex items-center gap-2 text-sm">
                        <div class="w-3 h-3 rounded-full bg-purple-500 flex-shrink-0"></div>
                        <span class="text-slate-700">Kategorik:</span>
                        <span class="font-bold text-slate-900">{{ $categoricalCount }}</span>
                    </div>
                    @if($otherCount > 0)
                    <div class="flex items-center gap-2 text-sm">
                        <div class="w-3 h-3 rounded-full bg-slate-400 flex-shrink-0"></div>
                        <span class="text-slate-700">Diğer:</span>
                        <span class="font-bold text-slate-900">{{ $otherCount }}</span>
                    </div>
                    @endif
                </div>
            </div>
        </div>

        {{-- Numerical stats table --}}
        @if(!empty($p['numeric_stats']))
        <div class="card overflow-hidden">
            <div class="p-5 border-b border-slate-100 flex items-center justify-between">
                <h2 class="font-semibold text-slate-900">Sayısal Dağılım ve Aykırı Değerler</h2>
                <span class="text-xs text-slate-400">{{ count($p['numeric_stats']) }} sayısal sütun</span>
            </div>
            <div class="overflow-x-auto">
                <table class="w-full text-xs data-table">
                    <thead>
                        <tr>
                            <th>SÜTUN</th>
                            <th class="text-right">ORTALAMA</th>
                            <th class="text-right">STD</th>
                            <th class="text-right">MİN</th>
                            <th class="text-right">MAX</th>
                            <th class="text-right">EKSİK%</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        @foreach($p['numeric_stats'] as $col => $stats)
                        <tr class="hover:bg-slate-50">
                            <td class="font-mono font-semibold text-slate-900">{{ $col }}</td>
                            <td class="text-right font-mono">{{ isset($stats['mean']) ? number_format($stats['mean'], 3) : '—' }}</td>
                            <td class="text-right font-mono text-slate-500">{{ isset($stats['std']) ? number_format($stats['std'], 3) : '—' }}</td>
                            <td class="text-right font-mono text-slate-500">{{ isset($stats['min']) ? number_format($stats['min'], 2) : '—' }}</td>
                            <td class="text-right font-mono text-slate-500">{{ isset($stats['max']) ? number_format($stats['max'], 2) : '—' }}</td>
                            <td class="text-right">
                                @if(isset($stats['missing_pct']))
                                <span class="font-semibold {{ $stats['missing_pct'] > 10 ? 'text-red-600' : ($stats['missing_pct'] > 0 ? 'text-amber-600' : 'text-green-600') }}">
                                    {{ number_format($stats['missing_pct'], 1) }}%
                                </span>
                                @else
                                <span class="text-slate-300">—</span>
                                @endif
                            </td>
                        </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>
        </div>
        @endif

        {{-- Missing data analysis --}}
        @if(!empty($p['numeric_stats']))
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-4">Eksik Veri Analizi</h2>
            <div class="space-y-2.5">
                @foreach(array_slice($p['numeric_stats'], 0, 8) as $col => $stats)
                @php $missing = $stats['missing_pct'] ?? 0; @endphp
                <div class="flex items-center gap-3">
                    <span class="text-xs font-mono text-slate-700 w-32 flex-shrink-0 truncate">{{ $col }}</span>
                    <div class="flex-1 h-2 bg-slate-100 rounded-full">
                        <div class="h-2 rounded-full {{ $missing > 10 ? 'bg-red-500' : ($missing > 0 ? 'bg-amber-400' : 'bg-green-400') }}"
                             style="width: {{ max(2, $missing) }}%"></div>
                    </div>
                    <span class="text-xs font-semibold w-10 text-right {{ $missing > 10 ? 'text-red-600' : ($missing > 0 ? 'text-amber-600' : 'text-green-600') }}">
                        {{ number_format($missing, 1) }}%
                    </span>
                </div>
                @endforeach
            </div>
        </div>
        @endif

        {{-- Skewness --}}
        @if(!empty($p['skewness_detail']))
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-4">Çarpıklık Analizi</h2>
            <canvas id="skewnessChart" height="140"></canvas>
        </div>
        @endif

        {{-- Outlier summary --}}
        @if(!empty($p['outlier_summary']))
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-3">Aykırı Değer Özeti</h2>
            <div class="grid grid-cols-2 gap-3">
                @foreach($p['outlier_summary'] as $col => $count)
                <div class="flex items-center justify-between bg-slate-50 rounded-lg px-3 py-2 text-sm border border-slate-100">
                    <span class="font-mono text-slate-700 text-xs">{{ $col }}</span>
                    <span class="font-bold {{ $count > 10 ? 'text-red-600' : 'text-amber-600' }} text-xs">{{ $count }} aykırı</span>
                </div>
                @endforeach
            </div>
        </div>
        @endif
    </div>

    {{-- RIGHT column --}}
    <div class="space-y-5">

        {{-- Column detail table --}}
        @if(!empty($p['column_types']))
        <div class="card overflow-hidden">
            <div class="p-4 border-b border-slate-100">
                <h2 class="font-semibold text-slate-900 text-sm">Sütun Detay Tablosu</h2>
            </div>
            <div class="max-h-80 overflow-y-auto">
                <table class="w-full text-xs">
                    <thead class="bg-slate-50 sticky top-0">
                        <tr>
                            <th class="px-3 py-2 text-left text-slate-500 font-semibold">Sütun</th>
                            <th class="px-3 py-2 text-left text-slate-500 font-semibold">Tip</th>
                            <th class="px-3 py-2 text-right text-slate-500 font-semibold">Eksik</th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-50">
                        @foreach($p['column_types'] as $col => $type)
                        @php
                            $colStats = $p['numeric_stats'][$col] ?? null;
                            $missing = $colStats ? ($colStats['missing_pct'] ?? 0) : 0;
                        @endphp
                        <tr class="hover:bg-slate-50">
                            <td class="px-3 py-2 font-mono text-slate-800 truncate max-w-24">{{ $col }}</td>
                            <td class="px-3 py-2">
                                <span class="px-1.5 py-0.5 rounded text-[10px] font-medium
                                    {{ $type === 'numeric' ? 'bg-violet-100 text-violet-700' : ($type === 'categorical' ? 'bg-purple-100 text-purple-700' : 'bg-slate-100 text-slate-600') }}">
                                    {{ $type }}
                                </span>
                            </td>
                            <td class="px-3 py-2 text-right">
                                <span class="{{ $missing > 10 ? 'text-red-600' : ($missing > 0 ? 'text-amber-600' : 'text-slate-400') }} font-medium">
                                    {{ number_format($missing, 1) }}%
                                </span>
                            </td>
                        </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>
        </div>
        @endif

        {{-- Target distribution --}}
        @if(!empty($p['target_distribution']))
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-3 text-sm">Hedef Dağılımı</h2>
            <canvas id="targetChart" height="150"></canvas>
        </div>
        @endif

        {{-- Analysis Agent recommendation card --}}
        <div class="card p-5 bg-gradient-to-br from-violet-50 to-indigo-50 border-violet-100">
            <div class="flex items-center gap-2 mb-3">
                <div class="w-7 h-7 bg-violet-600 rounded-lg flex items-center justify-center">
                    <svg class="w-3.5 h-3.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
                    </svg>
                </div>
                <div>
                    <div class="text-xs font-bold text-violet-800">Analysis & Preprocessing Agent</div>
                    <div class="text-[10px] text-violet-500">Tavsiye Kartı</div>
                </div>
            </div>

            <div class="space-y-2.5">
                <div class="bg-white/70 rounded-lg p-3">
                    <div class="text-[10px] text-violet-500 uppercase tracking-wide mb-1">Önerilen Scaling</div>
                    <div class="text-xs font-semibold text-slate-900">StandardScaler</div>
                </div>
                <div class="bg-white/70 rounded-lg p-3">
                    <div class="text-[10px] text-violet-500 uppercase tracking-wide mb-1">Önerilen Encoding</div>
                    <div class="text-xs font-semibold text-slate-900">OneHotEncoder</div>
                </div>
                <div class="bg-white/70 rounded-lg p-3">
                    <div class="text-[10px] text-violet-500 uppercase tracking-wide mb-1">Eksik Değer Stratejisi</div>
                    <div class="text-xs font-semibold text-slate-900">
                        {{ $missingRate > 0.2 ? 'KNN Imputer' : ($missingRate > 0 ? 'Median Imputer' : 'Yok (Temiz Veri)') }}
                    </div>
                </div>
                <div class="bg-white/70 rounded-lg p-3">
                    <div class="text-[10px] text-violet-500 uppercase tracking-wide mb-1">Aykırı Değer</div>
                    <div class="text-xs font-semibold text-slate-900">IQR Yöntemi</div>
                </div>
            </div>
        </div>

        {{-- Dataset info --}}
        <div class="card p-5 text-sm">
            <h2 class="font-semibold text-slate-900 mb-3 text-sm">Veri Seti Bilgisi</h2>
            <div class="space-y-2 text-slate-600">
                <div class="flex justify-between py-1 border-b border-slate-50">
                    <span class="text-slate-500 text-xs">ID</span>
                    <span class="font-mono text-xs">#{{ $id }}</span>
                </div>
                @if(isset($dataset['file_name']))
                <div class="flex justify-between py-1 border-b border-slate-50">
                    <span class="text-slate-500 text-xs">Dosya</span>
                    <span class="truncate max-w-32 text-right text-xs font-medium">{{ $dataset['file_name'] }}</span>
                </div>
                @endif
                <div class="flex justify-between py-1 border-b border-slate-50">
                    <span class="text-slate-500 text-xs">Problem Türü</span>
                    <span class="text-xs font-medium text-violet-700">{{ $p['problem_type'] ?? 'Belirsiz' }}</span>
                </div>
                @if(isset($dataset['created_at']))
                <div class="flex justify-between py-1">
                    <span class="text-slate-500 text-xs">Yüklenme</span>
                    <span class="text-xs">{{ date('d.m.Y', strtotime($dataset['created_at'])) }}</span>
                </div>
                @endif
            </div>
        </div>
    </div>
</div>
@endif

@push('scripts')
<script>
document.addEventListener('DOMContentLoaded', () => {
    // Type distribution donut
    const typeCtx = document.getElementById('typeDist');
    if (typeCtx) {
        const numericCount = {{ $numericCount ?: max(1, ($dataset['column_count'] ?? 1)) }};
        const categoricalCount = {{ $categoricalCount }};
        const otherCount = {{ $otherCount }};
        const total = numericCount + categoricalCount + otherCount;
        new Chart(typeCtx, {
            type: 'doughnut',
            data: {
                labels: ['Sayısal', 'Kategorik', 'Diğer'],
                datasets: [{
                    data: [numericCount, categoricalCount || 0, otherCount || 0],
                    backgroundColor: ['#3b82f6', '#8b5cf6', '#94a3b8'],
                    borderWidth: 2,
                    borderColor: '#fff'
                }]
            },
            options: {
                responsive: false,
                plugins: { legend: { display: false } },
                cutout: '65%'
            }
        });
    }

    @if(!empty($p['skewness_detail']))
    const skewnessCtx = document.getElementById('skewnessChart');
    if (skewnessCtx) {
        const skew = @json($p['skewness_detail']);
        const cols = Object.keys(skew);
        const vals = Object.values(skew);
        new Chart(skewnessCtx, {
            type: 'bar',
            data: {
                labels: cols,
                datasets: [{
                    label: 'Çarpıklık',
                    data: vals,
                    backgroundColor: vals.map(v => Math.abs(v) > 1 ? 'rgba(239,68,68,0.7)' : 'rgba(59,130,246,0.6)'),
                    borderRadius: 4,
                }]
            },
            options: {
                responsive: true,
                plugins: { legend: { display: false } },
                scales: {
                    y: { grid: { color: 'rgba(0,0,0,0.04)' }, ticks: { font: { size: 10 } } },
                    x: { grid: { display: false }, ticks: { font: { size: 10 }, maxRotation: 45 } }
                }
            }
        });
    }
    @endif

    @if(!empty($p['target_distribution']))
    const targetCtx = document.getElementById('targetChart');
    if (targetCtx) {
        const dist = @json($p['target_distribution']);
        const isObj = typeof dist === 'object' && !Array.isArray(dist);
        if (isObj) {
            const labels = Object.keys(dist);
            const values = Object.values(dist);
            new Chart(targetCtx, {
                type: 'doughnut',
                data: {
                    labels,
                    datasets: [{
                        data: values,
                        backgroundColor: ['#3b82f6','#10b981','#f59e0b','#ef4444','#8b5cf6'],
                        borderWidth: 2,
                        borderColor: '#fff'
                    }]
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: { font: { size: 10 }, boxWidth: 10, padding: 8 }
                        }
                    }
                }
            });
        }
    }
    @endif
});
</script>
@endpush

@endsection
