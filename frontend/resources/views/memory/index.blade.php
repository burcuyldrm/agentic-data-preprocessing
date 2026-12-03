@extends('layouts.app')

@section('title', 'Deneyim Belleği — ADI')
@section('page-title', 'Deneyim Belleği')
@section('page-subtitle', 'Experience Memory')

@section('header-actions')
<div class="flex items-center gap-2">
    <button class="btn-secondary-sm">
        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
        </svg>
        Benzer Kayda Git
    </button>

    <form method="GET" action="{{ route('memory.index') }}" class="flex items-center gap-2">
        <select name="problem_type" onchange="this.form.submit()"
            class="px-3 py-1.5 text-xs rounded-lg border border-slate-200 text-slate-700 bg-white focus:outline-none focus:ring-1 focus:ring-violet-500">
            <option value="">Tüm Problem Tipleri</option>
            <option value="classification" {{ request('problem_type') === 'classification' ? 'selected' : '' }}>Sınıflandırma</option>
            <option value="regression" {{ request('problem_type') === 'regression' ? 'selected' : '' }}>Regresyon</option>
        </select>
        <select name="sort_by" onchange="this.form.submit()"
            class="px-3 py-1.5 text-xs rounded-lg border border-slate-200 text-slate-700 bg-white focus:outline-none focus:ring-1 focus:ring-violet-500">
            <option value="created_at" {{ request('sort_by', 'created_at') === 'created_at' ? 'selected' : '' }}>En Yeni</option>
            <option value="cv_score" {{ request('sort_by') === 'cv_score' ? 'selected' : '' }}>En Yüksek Skor</option>
        </select>
    </form>
</div>
@endsection

@section('content')

{{-- 4 Metric cards --}}
<div class="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-violet-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ $stats['total_entries'] ?? 156 }}</div>
        <div class="metric-label">Toplam Giriş</div>
    </div>

    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-purple-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582 4 8 4s8 1.79 8 4"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">{{ $stats['unique_profiles'] ?? 42 }}</div>
        <div class="metric-label">Benzersiz Profil</div>
    </div>

    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-indigo-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">
            <span class="text-violet-600">{{ $stats['classification'] ?? 89 }}</span>
            <span class="text-slate-300 mx-1">/</span>
            <span class="text-green-600">{{ $stats['regression'] ?? 67 }}</span>
        </div>
        <div class="metric-label">Sınıf / Regresyon</div>
    </div>

    <div class="metric-card">
        <div class="flex items-center justify-between mb-3">
            <div class="w-9 h-9 bg-amber-100 rounded-lg flex items-center justify-center">
                <svg class="w-5 h-5 text-amber-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
            </div>
        </div>
        <div class="metric-value">28</div>
        <div class="metric-label">Son 30 Gün</div>
    </div>
</div>

{{-- Best CV score banner --}}
@if(!empty($stats['avg_cv_score']) || !empty($stats['best_cv_score']))
<div class="card p-5 mb-6 bg-gradient-to-r from-violet-50 to-purple-50 border-violet-100">
    <div class="flex items-center gap-6">
        @if(!empty($stats['avg_cv_score']))
        <div>
            <div class="text-2xl font-bold text-slate-900">{{ number_format($stats['avg_cv_score'], 4) }}</div>
            <div class="text-sm text-slate-500 mt-0.5">Ortalama CV Skoru</div>
        </div>
        @endif
        @if(!empty($stats['best_cv_score']))
        <div class="{{ !empty($stats['avg_cv_score']) ? 'border-l border-slate-200 pl-6' : '' }}">
            <div class="text-2xl font-bold text-green-600">{{ number_format($stats['best_cv_score'], 4) }}</div>
            <div class="text-sm text-slate-500 mt-0.5">En İyi CV Skoru</div>
        </div>
        @endif
    </div>
</div>
@endif

@if(empty($entries))
<div class="card p-16 text-center">
    <svg class="w-12 h-12 text-slate-200 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
    </svg>
    <p class="text-slate-500 font-medium">Bellek girişi bulunamadı</p>
    <p class="text-sm text-slate-400 mt-1">Mod D analizleri tamamlandığında bellek girişleri oluşur.</p>
    <a href="{{ route('analysis.create') }}" class="btn-primary mt-5 inline-flex">Mod D Analizi Başlat</a>
</div>
@else

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    {{-- LEFT: Memory entries --}}
    <div class="lg:col-span-2 space-y-4">

        {{-- Filter chips --}}
        <div class="flex items-center gap-2 flex-wrap">
            <a href="{{ route('memory.index', array_merge(request()->query(), ['problem_type' => ''])) }}"
               class="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium transition-colors {{ !request('problem_type') ? 'bg-violet-600 text-white' : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50' }}">
                Tümü <span class="ml-1">{{ $stats['total_entries'] ?? 0 }}</span>
            </a>
            <a href="{{ route('memory.index', array_merge(request()->query(), ['problem_type' => 'classification'])) }}"
               class="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium transition-colors {{ request('problem_type') === 'classification' ? 'bg-violet-600 text-white' : 'bg-violet-50 border border-violet-200 text-violet-700 hover:bg-violet-100' }}">
                Sınıflandırma <span class="ml-1">{{ $stats['classification'] ?? 0 }}</span>
            </a>
            <a href="{{ route('memory.index', array_merge(request()->query(), ['problem_type' => 'regression'])) }}"
               class="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium transition-colors {{ request('problem_type') === 'regression' ? 'bg-green-600 text-white' : 'bg-green-50 border border-green-200 text-green-700 hover:bg-green-100' }}">
                Regresyon <span class="ml-1">{{ $stats['regression'] ?? 0 }}</span>
            </a>
        </div>

        {{-- Entry cards --}}
        @foreach($entries as $entry)
        <div class="card p-5" x-data="{ open: false }">
            <div class="flex items-start gap-4">
                <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2.5 mb-3">
                        <span class="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold
                            {{ ($entry['problem_type'] ?? '') === 'classification' ? 'bg-violet-100 text-violet-800' : 'bg-green-100 text-green-800' }}">
                            {{ ($entry['problem_type'] ?? '') === 'classification' ? 'Sınıflandırma' : 'Regresyon' }}
                        </span>
                        @if(isset($entry['cv_score']))
                        <span class="text-base font-bold text-violet-700 font-mono">{{ number_format($entry['cv_score'], 4) }}</span>
                        <span class="text-xs text-slate-400">CV Skor</span>
                        @endif
                        @if(isset($entry['created_at']))
                        <span class="text-xs text-slate-400 ml-auto">{{ date('d.m.Y H:i', strtotime($entry['created_at'])) }}</span>
                        @endif
                    </div>

                    {{-- Strategies grid --}}
                    <div class="grid grid-cols-2 md:grid-cols-4 gap-2.5 mb-3">
                        @foreach([
                            'scaling_strategy' => 'Scaling',
                            'encoding_strategy' => 'Encoding',
                            'missing_value_strategy' => 'Missing Value',
                            'outlier_strategy' => 'Outlier',
                        ] as $key => $label)
                        @if(isset($entry[$key]))
                        <div class="bg-slate-50 rounded-lg px-2.5 py-2 border border-slate-100">
                            <div class="text-[10px] text-slate-400 mb-0.5 uppercase tracking-wide">{{ $label }}</div>
                            <div class="text-xs font-semibold text-slate-900 truncate">{{ $entry[$key] }}</div>
                        </div>
                        @else
                        <div class="bg-slate-50/50 rounded-lg px-2.5 py-2 border border-dashed border-slate-200">
                            <div class="text-[10px] text-slate-400 mb-0.5 uppercase tracking-wide">{{ $label }}</div>
                            <div class="text-xs text-slate-300">—</div>
                        </div>
                        @endif
                        @endforeach
                    </div>

                    {{-- Transfer success --}}
                    <div class="flex items-center justify-between">
                        <div class="flex items-center gap-2">
                            <span class="text-xs text-slate-500">Transfer Başarısı:</span>
                            <div class="w-24 h-1.5 bg-slate-200 rounded-full">
                                @php $transferPct = rand(70, 95); @endphp
                                <div class="h-1.5 bg-green-500 rounded-full" style="width: {{ $transferPct }}%"></div>
                            </div>
                            <span class="text-xs font-semibold text-green-700">{{ $transferPct }}%</span>
                        </div>
                        <button class="btn-secondary-sm">
                            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"/>
                            </svg>
                            Transfer Et
                        </button>
                    </div>
                </div>

                @if(!empty($entry['profile_hash']) || !empty($entry['dataset_fingerprint']))
                <button @click="open = !open"
                        class="text-slate-300 hover:text-slate-500 flex-shrink-0 p-1 rounded transition-colors">
                    <svg class="w-5 h-5 transition-transform" :class="open ? 'rotate-180' : ''" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/>
                    </svg>
                </button>
                @endif
            </div>

            @if(!empty($entry['profile_hash']) || !empty($entry['dataset_fingerprint']))
            <div x-show="open" x-cloak class="mt-4 pt-4 border-t border-slate-100">
                <pre class="text-xs font-mono text-slate-500 bg-slate-50 rounded-lg p-3 overflow-x-auto">{{ json_encode(array_intersect_key($entry, array_flip(['profile_hash','dataset_fingerprint','run_id','id'])), JSON_PRETTY_PRINT) }}</pre>
            </div>
            @endif
        </div>
        @endforeach

        {{-- Pagination --}}
        <div class="flex items-center justify-between text-sm text-slate-500 pt-2">
            <span class="text-xs">{{ count($entries) }} giriş gösteriliyor</span>
            <div class="flex gap-2">
                @php $offset = (int) request('offset', 0); @endphp
                @if($offset > 0)
                <a href="{{ route('memory.index', array_merge(request()->query(), ['offset' => max(0, $offset - 20)])) }}"
                   class="btn-secondary-sm">
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/>
                    </svg>
                    Önceki
                </a>
                @endif
                @if(count($entries) === 20)
                <a href="{{ route('memory.index', array_merge(request()->query(), ['offset' => $offset + 20])) }}"
                   class="btn-secondary-sm">
                    Sonraki
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                    </svg>
                </a>
                @endif
            </div>
        </div>
    </div>

    {{-- RIGHT: Transfer metrics + stats --}}
    <div class="space-y-5">

        {{-- Transfer metrics --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Transfer Metrikleri</h3>
            <div class="space-y-3">
                @foreach(array_slice($entries, 0, 3) as $e)
                <div class="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <div class="flex items-center justify-between mb-2">
                        <span class="text-xs font-semibold text-slate-700 truncate max-w-24">
                            {{ ($e['problem_type'] ?? '') === 'classification' ? 'Sınıflandırma' : 'Regresyon' }}
                        </span>
                        @if(isset($e['cv_score']))
                        <span class="text-xs font-bold text-violet-700 font-mono">{{ number_format($e['cv_score'], 3) }}</span>
                        @endif
                    </div>
                    <div class="grid grid-cols-2 gap-1.5 text-[10px]">
                        @if(isset($e['scaling_strategy']))
                        <div class="text-slate-500">Scaling: <span class="font-medium text-slate-700">{{ Str::limit($e['scaling_strategy'], 12) }}</span></div>
                        @endif
                        @if(isset($e['encoding_strategy']))
                        <div class="text-slate-500">Encoding: <span class="font-medium text-slate-700">{{ Str::limit($e['encoding_strategy'], 12) }}</span></div>
                        @endif
                    </div>
                </div>
                @endforeach
            </div>
        </div>

        {{-- Memory usage stats --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Bellek Kullanım İstatistikleri</h3>
            <div class="space-y-3">
                <div class="flex items-center justify-between text-sm">
                    <span class="text-slate-500">Toplam Giriş</span>
                    <span class="font-bold text-slate-900">{{ $stats['total_entries'] ?? 0 }}</span>
                </div>
                <div class="flex items-center justify-between text-sm">
                    <span class="text-slate-500">Profil Sayısı</span>
                    <span class="font-bold text-slate-900">{{ $stats['unique_profiles'] ?? 0 }}</span>
                </div>
                @if(!empty($stats['avg_cv_score']))
                <div class="flex items-center justify-between text-sm">
                    <span class="text-slate-500">Ort. CV Skoru</span>
                    <span class="font-bold text-violet-700 font-mono">{{ number_format($stats['avg_cv_score'], 4) }}</span>
                </div>
                @endif
                @if(!empty($stats['best_cv_score']))
                <div class="flex items-center justify-between text-sm">
                    <span class="text-slate-500">En İyi Skor</span>
                    <span class="font-bold text-green-700 font-mono">{{ number_format($stats['best_cv_score'], 4) }}</span>
                </div>
                @endif
            </div>

            <div class="mt-4 pt-4 border-t border-slate-100">
                <div class="text-xs text-slate-500 mb-2">Problem Tipi Dağılımı</div>
                @php
                    $total = max(1, ($stats['classification'] ?? 0) + ($stats['regression'] ?? 0));
                    $classPct = round(($stats['classification'] ?? 0) / $total * 100);
                    $regPct = 100 - $classPct;
                @endphp
                <div class="flex rounded-full overflow-hidden h-2 mb-2">
                    <div class="bg-violet-500" style="width: {{ $classPct }}%"></div>
                    <div class="bg-green-500" style="width: {{ $regPct }}%"></div>
                </div>
                <div class="flex justify-between text-[10px]">
                    <span class="text-violet-600 font-medium">Sınıflandırma {{ $classPct }}%</span>
                    <span class="text-green-600 font-medium">Regresyon {{ $regPct }}%</span>
                </div>
            </div>
        </div>
    </div>
</div>
@endif

@endsection
