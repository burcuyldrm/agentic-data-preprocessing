@extends('layouts.app')

@section('title', 'Analiz Geçmişi — ADI')
@section('page-title', 'Analiz Geçmişi')
@section('page-subtitle', 'Makinae İçin')

@section('header-actions')
<div class="flex items-center gap-3">
    {{-- Summary stats --}}
    <div class="hidden lg:flex items-center gap-3 mr-2">
        <div class="text-center px-3 py-1.5 bg-slate-100 rounded-lg">
            <div class="text-sm font-bold text-slate-900">{{ count($runs) }}</div>
            <div class="text-[10px] text-slate-500">Analiz</div>
        </div>
        <div class="text-center px-3 py-1.5 bg-green-50 rounded-lg">
            @php $completedCount = collect($runs)->where('status', 'completed')->count(); @endphp
            <div class="text-sm font-bold text-green-700">{{ $completedCount }}</div>
            <div class="text-[10px] text-green-600">Tamamlanan</div>
        </div>
        <div class="text-center px-3 py-1.5 bg-violet-50 rounded-lg">
            @php $runningCount = collect($runs)->where('status', 'running')->count(); @endphp
            <div class="text-sm font-bold text-violet-700">{{ $runningCount }}</div>
            <div class="text-[10px] text-violet-600">Çalışıyor</div>
        </div>
        @php
            $validScores = collect($runs)->whereNotNull('best_cv_score')->pluck('best_cv_score');
            $avgScore = $validScores->count() ? $validScores->avg() : null;
        @endphp
        @if($avgScore)
        <div class="text-center px-3 py-1.5 bg-purple-50 rounded-lg">
            <div class="text-sm font-bold text-purple-700">{{ number_format($avgScore, 2) }}</div>
            <div class="text-[10px] text-purple-600">Ort. Skor</div>
        </div>
        @endif
    </div>

    {{-- Download button --}}
    <button class="btn-secondary-sm">
        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
        </svg>
        İndir
    </button>

    <a href="{{ route('analysis.create') }}" class="btn-primary">
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/>
        </svg>
        Yeni Analiz
    </a>
</div>
@endsection

@section('content')

@if($error)
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{{ $error }}</div>
@endif

{{-- Filter bar --}}
<div class="card p-4 mb-6">
    <div class="flex flex-wrap items-center gap-2">
        <span class="text-xs font-semibold text-slate-500 uppercase tracking-wider mr-1">Filtrele:</span>

        @foreach(['' => 'Tüm Türler', 'completed' => 'Tamamlanan', 'running' => 'Çalışıyor', 'failed' => 'Başarısız', 'pending' => 'Bekliyor'] as $val => $label)
        <a href="{{ route('analysis.history', array_filter(['status' => $val])) }}"
           class="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium transition-colors {{ $statusFilter === $val ? 'bg-violet-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200' }}">
            {{ $label }}
            @if($val === 'completed')
            <span class="ml-1.5 inline-flex items-center justify-center w-4 h-4 rounded-full text-[10px]
                {{ $statusFilter === 'completed' ? 'bg-violet-500 text-white' : 'bg-slate-200 text-slate-500' }}">
                {{ collect($runs)->where('status','completed')->count() }}
            </span>
            @endif
        </a>
        @endforeach

        {{-- Mode filter chips --}}
        @foreach(['A','B','C','D'] as $mode)
        <span class="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium bg-slate-50 text-slate-500 border border-slate-200">
            Mod {{ $mode }}
        </span>
        @endforeach

        @if($statusFilter)
        <a href="{{ route('analysis.history') }}"
           class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-xs text-red-600 hover:bg-red-50 font-medium ml-auto">
            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
            </svg>
            Filtreleri Temizle
        </a>
        @endif
    </div>
</div>

@if(empty($runs))
<div class="card p-16 text-center">
    <svg class="w-12 h-12 text-slate-200 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
    </svg>
    <p class="text-slate-500 font-medium">Analiz bulunamadı</p>
    <p class="text-sm text-slate-400 mt-1">Henüz hiç analiz yapılmamış veya filtre sonuç üretmedi.</p>
    <a href="{{ route('analysis.create') }}" class="btn-primary mt-5 inline-flex">Yeni Analiz Başlat</a>
</div>
@else

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    {{-- MAIN TABLE --}}
    <div class="lg:col-span-2">
        <div class="card overflow-hidden">
            <div class="p-5 border-b border-slate-100 flex items-center justify-between">
                <div class="flex items-center gap-2">
                    <h2 class="font-semibold text-slate-900">Kayıtlı Analiz Matrisi</h2>
                    <span class="text-xs text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full">{{ count($runs) }} kayıt</span>
                </div>
                <button class="btn-secondary-sm">
                    <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                    </svg>
                    İndir
                </button>
            </div>

            <div class="overflow-x-auto">
                <table class="w-full text-sm data-table">
                    <thead>
                        <tr>
                            <th>ANALİZ</th>
                            <th>VERİ SETİ</th>
                            <th>PROBLEM TİPİ</th>
                            <th>ÖN İŞLEME</th>
                            <th>DURUM</th>
                            <th>TARİH</th>
                            <th>PUANLAR</th>
                            <th>EYLEMLER</th>
                        </tr>
                    </thead>
                    <tbody x-data="{ expanded: null }">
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
                        <tr class="hover:bg-slate-50 transition-colors cursor-pointer"
                            @click="expanded = expanded === {{ $loop->index }} ? null : {{ $loop->index }}">
                            <td>
                                <div class="flex items-center gap-2">
                                    <svg class="w-3.5 h-3.5 text-slate-400 transition-transform flex-shrink-0"
                                         :class="expanded === {{ $loop->index }} ? 'rotate-90' : ''"
                                         fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                                    </svg>
                                    <span class="font-medium text-slate-900 text-xs">
                                        #{{ $run['id'] ?? ($loop->index + 1) }}
                                    </span>
                                </div>
                            </td>
                            <td class="text-xs">
                                <div class="font-medium text-slate-900 truncate max-w-24">{{ $run['file_name'] ?? '—' }}</div>
                            </td>
                            <td class="text-xs">
                                @if(isset($run['target_column']))
                                <span class="bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded text-[11px]">{{ $run['target_column'] }}</span>
                                @else
                                <span class="text-slate-400">—</span>
                                @endif
                            </td>
                            <td>
                                <span class="text-xs font-medium px-2 py-0.5 rounded
                                    {{ ($run['experiment_mode']??'') === 'A' ? 'bg-slate-100 text-slate-700' :
                                       (($run['experiment_mode']??'') === 'B' ? 'bg-violet-100 text-violet-700' :
                                       (($run['experiment_mode']??'') === 'C' ? 'bg-purple-100 text-purple-700' :
                                       'bg-green-100 text-green-700')) }}">
                                    Mod {{ $run['experiment_mode'] ?? '?' }}
                                </span>
                            </td>
                            <td><span class="{{ $badgeClass }} text-xs">{{ $badgeLabel }}</span></td>
                            <td class="text-slate-500 text-[11px] whitespace-nowrap">
                                {{ isset($run['created_at']) ? date('d.m.Y H:i', strtotime($run['created_at'])) : '—' }}
                            </td>
                            <td>
                                @if(isset($run['best_cv_score']))
                                <span class="font-mono text-xs font-bold text-violet-700">{{ number_format($run['best_cv_score'], 4) }}</span>
                                @else
                                <span class="text-slate-400 text-xs">—</span>
                                @endif
                            </td>
                            <td class="text-right" @click.stop>
                                @if($status === 'completed' && isset($run['id']))
                                <a href="{{ route('analysis.report', $run['id']) }}"
                                   class="btn-secondary-sm">
                                    Raporu Gör
                                </a>
                                @elseif($status === 'running' && isset($run['id']))
                                <a href="{{ route('analysis.workspace', $run['id']) }}"
                                   class="btn-primary-sm">
                                    İzle
                                </a>
                                @endif
                            </td>
                        </tr>
                        {{-- Expanded row --}}
                        <tr x-show="expanded === {{ $loop->index }}" x-cloak class="bg-slate-50/50">
                            <td colspan="8" class="px-4 py-3">
                                <div class="grid grid-cols-3 gap-4 text-xs">
                                    <div>
                                        <div class="text-slate-500 mb-1 font-medium uppercase tracking-wide text-[10px]">Çalışma Detayları</div>
                                        <div class="space-y-1">
                                            <div class="flex justify-between">
                                                <span class="text-slate-400">ID</span>
                                                <span class="font-mono">{{ $run['id'] ?? '—' }}</span>
                                            </div>
                                            <div class="flex justify-between">
                                                <span class="text-slate-400">Max Deneme</span>
                                                <span>{{ $run['max_attempts'] ?? '—' }}</span>
                                            </div>
                                            <div class="flex justify-between">
                                                <span class="text-slate-400">Tohum</span>
                                                <span class="font-mono">{{ $run['random_seed'] ?? '42' }}</span>
                                            </div>
                                        </div>
                                    </div>
                                    <div>
                                        <div class="text-slate-500 mb-1 font-medium uppercase tracking-wide text-[10px]">Stratejiler</div>
                                        <div class="space-y-1 text-slate-600">
                                            <div>Mod {{ $run['experiment_mode'] ?? '?' }} — LLM Ajanlı</div>
                                            @if(isset($run['target_column']))
                                            <div>Hedef: {{ $run['target_column'] }}</div>
                                            @endif
                                        </div>
                                    </div>
                                    <div>
                                        <div class="text-slate-500 mb-1 font-medium uppercase tracking-wide text-[10px]">Sonuç</div>
                                        @if(isset($run['best_cv_score']))
                                        <div class="text-lg font-bold text-violet-700 font-mono">{{ number_format($run['best_cv_score'], 4) }}</div>
                                        <div class="text-slate-400">CV Skoru</div>
                                        @else
                                        <div class="text-slate-400">Henüz sonuç yok</div>
                                        @endif
                                    </div>
                                </div>
                            </td>
                        </tr>
                        @endforeach
                    </tbody>
                </table>
            </div>

            {{-- Pagination --}}
            <div class="p-4 flex items-center justify-between text-sm text-slate-500 border-t border-slate-100">
                <span class="text-xs">{{ count($runs) }} kayıt gösteriliyor</span>
                <div class="flex gap-2">
                    @php $offset = (int) request('offset', 0); @endphp
                    @if($offset > 0)
                    <a href="{{ route('analysis.history', array_merge(request()->query(), ['offset' => max(0, $offset - 20)])) }}"
                       class="btn-secondary-sm">
                        <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/>
                        </svg>
                        Önceki
                    </a>
                    @endif
                    @if(count($runs) === 20)
                    <a href="{{ route('analysis.history', array_merge(request()->query(), ['offset' => $offset + 20])) }}"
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
    </div>

    {{-- RIGHT PANEL: Active analysis detail --}}
    <div class="space-y-5">
        @php
            $activeRun = collect($runs)->first(function($r) {
                return in_array($r['status'] ?? '', ['running', 'completed']);
            }) ?? ($runs[0] ?? null);
        @endphp

        @if($activeRun)
        <div class="card p-5">
            <div class="flex items-center justify-between mb-4">
                <h3 class="font-semibold text-slate-900 text-sm">
                    @if(($activeRun['status'] ?? '') === 'running')
                    Aktif Analiz
                    @else
                    Son Analiz
                    @endif
                </h3>
                <span class="{{ ($activeRun['status']??'') === 'running' ? 'badge-running' : 'badge-completed' }}">
                    {{ ($activeRun['status']??'') === 'running' ? 'Canlı' : 'Tamamlandı' }}
                </span>
            </div>

            <div class="bg-slate-50 rounded-xl p-3 mb-4">
                <div class="font-semibold text-slate-900 text-sm mb-1 truncate">{{ $activeRun['file_name'] ?? 'Veri seti' }}</div>
                <div class="flex items-center gap-2">
                    <span class="text-xs text-slate-500">Mod {{ $activeRun['experiment_mode'] ?? '?' }}</span>
                    @if(isset($activeRun['target_column']))
                    <span class="text-xs text-slate-400">→ {{ $activeRun['target_column'] }}</span>
                    @endif
                </div>
            </div>

            @if(isset($activeRun['best_cv_score']))
            <div class="text-center py-3 bg-violet-50 rounded-xl mb-4">
                <div class="text-2xl font-bold text-violet-700 font-mono">{{ number_format($activeRun['best_cv_score'], 4) }}</div>
                <div class="text-xs text-violet-500 mt-1">En İyi CV Skoru</div>
            </div>
            @endif

            <div class="space-y-2 text-xs">
                <div class="flex justify-between py-1.5 border-b border-slate-100">
                    <span class="text-slate-500">Deney Modu</span>
                    <span class="font-medium text-slate-900">Mod {{ $activeRun['experiment_mode'] ?? '?' }}</span>
                </div>
                <div class="flex justify-between py-1.5 border-b border-slate-100">
                    <span class="text-slate-500">Hedef Değişken</span>
                    <span class="font-medium text-slate-900">{{ $activeRun['target_column'] ?? '—' }}</span>
                </div>
                <div class="flex justify-between py-1.5 border-b border-slate-100">
                    <span class="text-slate-500">Max Deneme</span>
                    <span class="font-medium text-slate-900">{{ $activeRun['max_attempts'] ?? '3' }}</span>
                </div>
                <div class="flex justify-between py-1.5">
                    <span class="text-slate-500">Başlangıç</span>
                    <span class="font-medium text-slate-900">
                        {{ isset($activeRun['created_at']) ? date('d.m.Y H:i', strtotime($activeRun['created_at'])) : '—' }}
                    </span>
                </div>
            </div>

            <div class="mt-4">
                @if(($activeRun['status']??'') === 'running' && isset($activeRun['id']))
                <a href="{{ route('analysis.workspace', $activeRun['id']) }}" class="btn-primary w-full justify-center">
                    Çalışma Alanına Git
                </a>
                @elseif(($activeRun['status']??'') === 'completed' && isset($activeRun['id']))
                <a href="{{ route('analysis.report', $activeRun['id']) }}" class="btn-primary w-full justify-center">
                    Raporu Görüntüle
                </a>
                @endif
            </div>
        </div>

        {{-- Agent activity log --}}
        <div class="card p-5">
            <h3 class="font-semibold text-slate-900 text-sm mb-4">Ajan Aktivite Logu</h3>
            <div class="space-y-2.5">
                @foreach([
                    ['success', 'Research Agent', 'Veri keşfi tamamlandı'],
                    ['blue', 'Preprocessing Agent', 'Strateji belirleniyor...'],
                    ['pending', 'Evaluation Agent', 'Değerlendirme bekliyor'],
                ] as [$type, $agent, $desc])
                <div class="flex gap-2.5 text-xs">
                    <div class="w-1.5 h-1.5 rounded-full mt-1.5 flex-shrink-0
                        {{ $type === 'success' ? 'bg-green-500' : ($type === 'blue' ? 'bg-violet-500' : 'bg-amber-400') }}">
                    </div>
                    <div>
                        <span class="font-semibold text-slate-700">{{ $agent }}:</span>
                        <span class="text-slate-500 ml-1">{{ $desc }}</span>
                    </div>
                </div>
                @endforeach
            </div>
        </div>
        @else
        <div class="card p-8 text-center">
            <p class="text-slate-400 text-sm">Aktif analiz yok</p>
        </div>
        @endif
    </div>
</div>
@endif

@endsection
