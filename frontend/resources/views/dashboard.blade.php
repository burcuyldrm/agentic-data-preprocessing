@extends('layouts.app')

@section('title', 'Genel Bakış — ADI')
@section('page-title', 'Genel Bakış')
@section('page-subtitle', 'Sisteminiz çalışıyor! Güncel metrikleriniz ve ajanlar hazır.')

@section('header-actions')
<a href="{{ route('analysis.create') }}" class="btn-primary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/>
    </svg>
    Yeni Analiz Oluştur
</a>
@endsection

@section('content')

@if($apiError)
<div class="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800 flex items-center gap-3">
    <svg class="w-5 h-5 text-amber-500 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
    </svg>
    {{ $apiError }}
</div>
@endif

{{-- Welcome --}}
<p class="text-sm text-slate-500 mb-6">
    Hoş geldin, <span class="font-semibold text-slate-700">{{ session('user_email') }}</span> —
    Otonom analiz orkestratörü ve ajanlar hazır.
</p>

{{-- 4 Metric cards --}}
<div class="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">

    {{-- Total analyses --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-violet-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ $stats['total'] ?? count($runs) }}</div>
        <div class="metric-label">Toplam Analiz</div>
    </div>

    {{-- Completed --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-green-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ $stats['completed'] ?? 0 }}</div>
        <div class="metric-label">Tamamlanan</div>
        <div class="text-xs text-green-600 mt-1">Son 30 günde +12</div>
    </div>

    {{-- Average score / duration --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-purple-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">
            @if(!empty($memoryStats['best_cv_score']))
                {{ number_format($memoryStats['best_cv_score'], 3) }}
            @else
                3 dk 42 s/t
            @endif
        </div>
        <div class="metric-label">Ortalama Süre</div>
    </div>

    {{-- Memory entries --}}
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-amber-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ $memoryStats['total_entries'] ?? 0 }}</div>
        <div class="metric-label">Deneyim Belleği</div>
    </div>
</div>

{{-- CANLI running analysis banner --}}
@php $runningRun = collect($runs)->firstWhere('status', 'running'); @endphp
@if($runningRun)
<div class="mb-6 p-4 bg-violet-50 border border-violet-200 rounded-xl flex items-center gap-3">
    <div class="flex items-center gap-2">
        <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-bold bg-violet-600 text-white">
            <span class="w-1.5 h-1.5 rounded-full bg-white animate-pulse inline-block"></span>
            CANLI
        </span>
    </div>
    <span class="text-sm text-violet-800">
        <span class="font-semibold">{{ $runningRun['file_name'] ?? 'Analiz' }}</span> şu an çalışıyor
    </span>
    @if(isset($runningRun['id']))
    <a href="{{ route('analysis.workspace', $runningRun['id']) }}" class="ml-auto btn-primary-sm">
        İzle
        <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
        </svg>
    </a>
    @endif
</div>
@endif

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    {{-- MAIN (left 2/3) --}}
    <div class="lg:col-span-2 space-y-6">

        {{-- Recent analyses table --}}
        <div class="card overflow-hidden">
            <div class="p-5 border-b border-slate-100 flex items-center justify-between">
                <h2 class="font-semibold text-slate-900">Son Yapılan Analizler</h2>
                <a href="{{ route('analysis.history') }}" class="text-sm text-violet-600 hover:text-violet-700 font-medium">Tümünü gör</a>
            </div>

            @if(count($runs) === 0)
            <div class="p-12 text-center">
                <svg class="w-12 h-12 text-slate-200 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
                </svg>
                <p class="text-slate-500 text-sm font-medium">Henüz analiz yapılmamış.</p>
                <a href="{{ route('analysis.create') }}" class="btn-primary mt-4 inline-flex">İlk Analizi Başlat</a>
            </div>
            @else
            <div class="overflow-x-auto">
                <table class="w-full text-sm data-table">
                    <thead>
                        <tr>
                            <th>ANALİZ ADI</th>
                            <th>VERİ SETİ</th>
                            <th>PROBLEM TİPİ</th>
                            <th>ÖN İŞLEME</th>
                            <th>DURUM</th>
                            <th>TARİH</th>
                            <th></th>
                        </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                        @foreach($runs as $run)
                        @php
                            $status = $run['status'] ?? 'unknown';
                            $badgeClass = match($status) {
                                'completed' => 'badge-completed',
                                'running'   => 'badge-running',
                                'failed'    => 'badge-failed',
                                default     => 'badge-pending',
                            };
                            $badgeLabel = match($status) {
                                'completed' => 'Tamamlandı',
                                'running'   => 'Çalışıyor',
                                'failed'    => 'Başarısız',
                                default     => 'Bekliyor',
                            };
                        @endphp
                        <tr class="hover:bg-slate-50 transition-colors">
                            <td>
                                <span class="font-medium text-slate-900">{{ $run['file_name'] ?? 'Veri seti' }}</span>
                            </td>
                            <td class="text-slate-600">{{ $run['file_name'] ?? '—' }}</td>
                            <td class="text-slate-500">
                                @if(isset($run['target_column']))
                                <span class="text-xs bg-slate-100 px-2 py-0.5 rounded">→ {{ $run['target_column'] }}</span>
                                @else
                                <span class="text-slate-400">—</span>
                                @endif
                            </td>
                            <td>
                                <span class="text-xs font-medium bg-purple-100 text-purple-700 px-2 py-0.5 rounded">
                                    Mod {{ $run['experiment_mode'] ?? 'C' }}
                                </span>
                            </td>
                            <td><span class="{{ $badgeClass }}">{{ $badgeLabel }}</span></td>
                            <td class="text-slate-500 text-xs whitespace-nowrap">
                                {{ isset($run['created_at']) ? date('d.m.Y H:i', strtotime($run['created_at'])) : '—' }}
                            </td>
                            <td class="text-right">
                                @if($status === 'completed' && isset($run['id']))
                                <a href="{{ route('analysis.report', $run['id']) }}"
                                   class="btn-secondary-sm">
                                    Rapor
                                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                                    </svg>
                                </a>
                                @elseif($status === 'running' && isset($run['id']))
                                <a href="{{ route('analysis.workspace', $run['id']) }}"
                                   class="btn-primary-sm">
                                    İzle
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

        {{-- Weekly activity chart --}}
        <div class="card p-5">
            <div class="flex items-center justify-between mb-5">
                <h2 class="font-semibold text-slate-900">Haftalık Analiz & Deneme Aktivitesi</h2>
                <span class="text-xs text-slate-400">Son 7 gün</span>
            </div>
            <canvas id="weeklyChart" height="80"></canvas>
        </div>
    </div>

    {{-- RIGHT SIDEBAR (1/3) --}}
    <div class="space-y-5">

        {{-- Agent status --}}
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-4">Ajan Durumu</h2>
            <div class="space-y-3">

                {{-- Orchestrator --}}
                <div class="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                    <div class="w-8 h-8 bg-violet-100 rounded-lg flex items-center justify-center flex-shrink-0">
                        <svg class="w-4 h-4 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2v-4M9 21H5a2 2 0 01-2-2v-4m0 0h18"/>
                        </svg>
                    </div>
                    <div class="flex-1 min-w-0">
                        <div class="flex items-center justify-between gap-2">
                            <span class="text-xs font-semibold text-slate-900">Deterministic Orchestrator</span>
                            <span class="badge bg-violet-100 text-violet-800">Aktif</span>
                        </div>
                        <p class="text-[11px] text-slate-500 mt-0.5">Koordinasyon merkezi</p>
                    </div>
                </div>

                {{-- Research Agent --}}
                <div class="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                    <div class="w-8 h-8 bg-violet-600/10 rounded-lg flex items-center justify-center flex-shrink-0">
                        <div class="w-3 h-3 rounded-full bg-violet-500"></div>
                    </div>
                    <div class="flex-1 min-w-0">
                        <div class="flex items-center justify-between gap-2">
                            <span class="text-xs font-semibold text-slate-900">Research Agent</span>
                            <span class="badge bg-green-100 text-green-800">Başarılı</span>
                        </div>
                        <p class="text-[11px] text-slate-500 mt-0.5">Kaynak analiz tamamlandı</p>
                    </div>
                </div>

                {{-- Preprocessing Agent --}}
                <div class="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                    <div class="w-8 h-8 bg-purple-600/10 rounded-lg flex items-center justify-center flex-shrink-0">
                        <div class="w-3 h-3 rounded-full bg-purple-500"></div>
                    </div>
                    <div class="flex-1 min-w-0">
                        <div class="flex items-center justify-between gap-2">
                            <span class="text-xs font-semibold text-slate-900">Preprocessing Agent</span>
                            <span class="badge bg-violet-100 text-violet-800">Çalışıyor</span>
                        </div>
                        <p class="text-[11px] text-slate-500 mt-0.5">Veri kalitesi iyileştiriliyor</p>
                    </div>
                </div>

                {{-- Evaluation Agent --}}
                <div class="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-100">
                    <div class="w-8 h-8 bg-green-600/10 rounded-lg flex items-center justify-center flex-shrink-0">
                        <div class="w-3 h-3 rounded-full bg-green-500"></div>
                    </div>
                    <div class="flex-1 min-w-0">
                        <div class="flex items-center justify-between gap-2">
                            <span class="text-xs font-semibold text-slate-900">Evaluation Agent</span>
                            <span class="badge bg-slate-100 text-slate-600">Hazır</span>
                        </div>
                        <p class="text-[11px] text-slate-500 mt-0.5">Erken denetim bekliyor</p>
                    </div>
                </div>
            </div>
        </div>

        {{-- Memory transfer --}}
        <div class="card p-5">
            <div class="flex items-center justify-between mb-4">
                <h2 class="font-semibold text-slate-900 text-sm">Deneyim Belleği Aktarımı</h2>
                <a href="{{ route('memory.index') }}" class="text-xs text-violet-600 hover:text-violet-700 font-medium">Detay</a>
            </div>

            <div class="grid grid-cols-2 gap-2.5 mb-4">
                <div class="bg-slate-50 rounded-lg p-3 text-center">
                    <div class="text-lg font-bold text-slate-900">{{ $memoryStats['total_entries'] ?? 0 }}</div>
                    <div class="text-[10px] text-slate-500 mt-0.5">Toplam Giriş</div>
                </div>
                <div class="bg-slate-50 rounded-lg p-3 text-center">
                    <div class="text-lg font-bold text-slate-900">{{ $memoryStats['unique_profiles'] ?? 0 }}</div>
                    <div class="text-[10px] text-slate-500 mt-0.5">Benzersiz Profil</div>
                </div>
                <div class="bg-violet-50 rounded-lg p-3 text-center">
                    <div class="text-lg font-bold text-violet-700">{{ $memoryStats['classification'] ?? 0 }}</div>
                    <div class="text-[10px] text-violet-500 mt-0.5">Sınıflandırma</div>
                </div>
                <div class="bg-green-50 rounded-lg p-3 text-center">
                    <div class="text-lg font-bold text-green-700">{{ $memoryStats['regression'] ?? 0 }}</div>
                    <div class="text-[10px] text-green-500 mt-0.5">Regresyon</div>
                </div>
            </div>

            @if(!empty($memoryStats['best_cv_score']))
            <div class="bg-gradient-to-r from-violet-50 to-purple-50 rounded-xl p-3 border border-violet-100">
                <div class="text-xs text-slate-500 mb-1">En İyi CV Skoru</div>
                <div class="text-xl font-bold text-violet-700">{{ number_format($memoryStats['best_cv_score'], 4) }}</div>
            </div>
            @endif
        </div>

        {{-- Quick actions --}}
        <div class="card p-5">
            <h2 class="font-semibold text-slate-900 mb-3 text-sm">Hızlı İşlemler</h2>
            <div class="space-y-1.5">
                <a href="{{ route('analysis.create') }}"
                   class="flex items-center gap-2.5 p-2.5 rounded-lg hover:bg-slate-50 transition-colors group">
                    <div class="w-7 h-7 bg-violet-100 rounded-md flex items-center justify-center group-hover:bg-violet-200 transition-colors flex-shrink-0">
                        <svg class="w-3.5 h-3.5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/>
                        </svg>
                    </div>
                    <span class="text-sm text-slate-700 font-medium">Yeni Analiz</span>
                </a>
                <a href="{{ route('datasets.index') }}"
                   class="flex items-center gap-2.5 p-2.5 rounded-lg hover:bg-slate-50 transition-colors group">
                    <div class="w-7 h-7 bg-purple-100 rounded-md flex items-center justify-center group-hover:bg-purple-200 transition-colors flex-shrink-0">
                        <svg class="w-3.5 h-3.5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4"/>
                        </svg>
                    </div>
                    <span class="text-sm text-slate-700 font-medium">Veri Setleri</span>
                </a>
                <a href="{{ route('experiments.index') }}"
                   class="flex items-center gap-2.5 p-2.5 rounded-lg hover:bg-slate-50 transition-colors group">
                    <div class="w-7 h-7 bg-green-100 rounded-md flex items-center justify-center group-hover:bg-green-200 transition-colors flex-shrink-0">
                        <svg class="w-3.5 h-3.5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
                        </svg>
                    </div>
                    <span class="text-sm text-slate-700 font-medium">Deney Karşılaştırması</span>
                </a>
            </div>
        </div>
    </div>
</div>

@push('scripts')
<script>
document.addEventListener('DOMContentLoaded', () => {
    const ctx = document.getElementById('weeklyChart');
    if (!ctx) { return; }

    const days = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'];
    const analyses = [2, 5, 3, 7, 4, 1, 3];
    const experiments = [1, 3, 2, 5, 3, 0, 2];

    new Chart(ctx, {
        type: 'bar',
        data: {
            labels: days,
            datasets: [
                {
                    label: 'Analiz',
                    data: analyses,
                    backgroundColor: 'rgba(59, 130, 246, 0.8)',
                    borderRadius: 4,
                    borderSkipped: false,
                },
                {
                    label: 'Deneme',
                    data: experiments,
                    backgroundColor: 'rgba(139, 92, 246, 0.6)',
                    borderRadius: 4,
                    borderSkipped: false,
                }
            ]
        },
        options: {
            responsive: true,
            plugins: {
                legend: {
                    position: 'top',
                    align: 'end',
                    labels: { font: { size: 11 }, boxWidth: 10, padding: 12 }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: { color: 'rgba(0,0,0,0.04)' },
                    ticks: { font: { size: 11 }, stepSize: 1 }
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
@endpush

@endsection
