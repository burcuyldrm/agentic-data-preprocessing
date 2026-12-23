@extends('layouts.app')

@section('title', 'Genel Bakış — ADI')
@section('page-title', 'Genel Bakış')

@section('header-actions')
<a href="{{ route('analysis.create') }}" class="btn-primary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/></svg>
    Yeni Analiz
</a>
@endsection

@use('App\Support\Labels')

@section('content')

@if($apiError)
<div class="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800" role="alert">{{ $apiError }}</div>
@endif

<p class="text-sm text-slate-500 mb-6">
    Hoş geldin, <span class="font-semibold text-slate-700">{{ session('user_email') }}</span>.
    Deneyim belleği ve öz-denetim mekanizmalarına sahip çok ajanlı veri analizi ve ön işleme sistemi.
</p>

{{-- Metric cards --}}
<div class="grid grid-cols-2 lg:grid-cols-6 gap-4 mb-6">
    @foreach([
        [$stats['total'] ?? null, 'Toplam analiz'],
        [$stats['completed'] ?? null, 'Tamamlanan'],
        [$stats['failed'] ?? null, 'Başarısız'],
        [$stats['jobs']['running'] ?? null, 'Çalışan iş'],
        [$datasets === null ? null : count($datasets), 'Kayıtlı veri seti'],
        [$memoryStats['total'] ?? null, 'Bellek deneyimi'],
    ] as [$value, $label])
    <div class="metric-card"><div class="metric-value">{{ $value ?? '—' }}</div><div class="metric-label">{{ $label }}</div></div>
    @endforeach
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
    {{-- Recent runs --}}
    <div class="card lg:col-span-2 overflow-hidden">
        <div class="px-5 py-3 border-b border-gray-100 flex justify-between items-center">
            <h2 class="text-sm font-semibold text-gray-900">Son analizler</h2>
            <a href="{{ route('analysis.history') }}" class="text-xs text-violet-600 hover:underline">Tümü →</a>
        </div>
        <div class="overflow-x-auto">
        <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-500"><tr>
                <th class="px-3 py-2 text-left">Veri seti</th><th class="px-3 py-2 text-left">Mod</th><th class="px-3 py-2 text-left">Durum</th>
                <th class="px-3 py-2 text-right">CV birincil</th><th class="px-3 py-2 text-right">Test birincil</th><th class="px-3 py-2"></th>
            </tr></thead>
            <tbody class="divide-y divide-gray-50">
                @forelse($runs as $run)
                <tr>
                    <td class="px-3 py-2 font-medium">{{ $run['dataset_name'] ?? '—' }} <span class="text-gray-400 font-normal">{{ $run['target_column'] ?? '' }}</span></td>
                    <td class="px-3 py-2"><span class="px-1.5 py-0.5 rounded bg-violet-50 text-violet-700 font-semibold">{{ $run['experiment_mode'] }}</span></td>
                    <td class="px-3 py-2">{{ Labels::get(Labels::JOB_STATUS, $run['status']) }}</td>
                    <td class="px-3 py-2 text-right font-mono whitespace-nowrap">{{ isset($run['cv_primary_score']) ? (($run['task_type'] ?? '') === 'classification' ? 'F1 ' : 'RMSE ').Labels::number($run['cv_primary_score']) : '—' }}</td>
                    <td class="px-3 py-2 text-right font-mono whitespace-nowrap">{{ isset($run['final_test_primary_score']) ? Labels::number($run['final_test_primary_score']) : '—' }}</td>
                    <td class="px-3 py-2 text-right"><a href="{{ route('analysis.report', $run['id']) }}" class="text-violet-600 hover:underline">Rapor</a></td>
                </tr>
                @empty
                <tr><td colspan="6" class="px-4 py-8 text-center text-gray-500">@if($apiError) Liste alınamadı. @else Henüz analiz yok. <a href="{{ route('analysis.create') }}" class="text-violet-600 hover:underline">İlk analizi başlat</a>@endif</td></tr>
                @endforelse
            </tbody>
        </table>
        </div>
    </div>

    {{-- Service status --}}
    <div class="card p-5">
        <div class="flex justify-between items-center mb-3">
            <h2 class="text-sm font-semibold text-gray-900">Servis durumu</h2>
            <a href="{{ route('system.index') }}" class="text-xs text-violet-600 hover:underline">Ayrıntı →</a>
        </div>
        @php
            $dot = fn ($ok) => $ok ? 'bg-green-500' : 'bg-red-500';
        @endphp
        <ul class="text-xs space-y-2">
            <li class="flex items-center gap-2"><span class="w-2 h-2 rounded-full {{ $dot((bool) $system) }}"></span> FastAPI backend <span class="ml-auto text-gray-500">{{ $system ? 'çalışıyor' : ($apiError ? 'ulaşılamıyor' : 'durum alınamadı') }}</span></li>
            <li class="flex items-center gap-2"><span class="w-2 h-2 rounded-full {{ $dot(($system['database']['status'] ?? '') === 'ok') }}"></span> SQLite <span class="ml-auto text-gray-500">{{ $system['database']['journal_mode'] ?? '—' }}</span></li>
            <li class="flex items-center gap-2"><span class="w-2 h-2 rounded-full {{ ($system['llm']['api_key_configured'] ?? false) ? 'bg-green-500' : 'bg-gray-300' }}"></span> LLM <span class="ml-auto text-gray-500">{{ $system['llm']['provider'] ?? '—' }} {{ ($system['llm']['api_key_configured'] ?? false) ? '(anahtar yapılandırılmış)' : '(anahtar yok)' }}</span></li>
            <li class="flex items-center gap-2"><span class="w-2 h-2 rounded-full bg-gray-300"></span> LLM bütçesi <span class="ml-auto text-gray-500">{{ isset($system['llm']['workflow_call_budget']) ? $system['llm']['workflow_call_budget'].' çağrı / iş akışı' : '—' }}</span></li>
        </ul>
        <p class="text-[10px] text-gray-400 mt-3">Sağlayıcı erişilebilirliği yalnızca gerçek bir çağrıda doğrulanır; bu panel çağrı yapmaz.</p>

        @if($memoryStats)
        <h3 class="text-xs font-semibold text-gray-700 mt-5 mb-2">Deneyim belleği</h3>
        <ul class="text-xs space-y-1 text-gray-600">
            <li class="flex justify-between"><span>Başarılı / başarısız deneyim</span><span>{{ $memoryStats['successful'] }} / {{ $memoryStats['failed'] }}</span></li>
            <li class="flex justify-between"><span>Geri çağırma (bulundu / bulunamadı)</span><span>{{ $memoryStats['hits'] }} / {{ $memoryStats['misses'] }}</span></li>
        </ul>
        @endif
    </div>
</div>

@if(!empty($jobs))
<div class="card overflow-hidden">
    <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Son iş akışları</h2></div>
    <ul class="divide-y divide-gray-50">
        @foreach($jobs as $job)
        @php $jobStatus = Labels::jobStatus($job); @endphp
        <li class="px-5 py-2.5 flex flex-wrap sm:flex-nowrap items-center gap-x-3 gap-y-1 text-xs">
            <span class="px-2 py-0.5 rounded-full font-semibold whitespace-nowrap {{ ['queued' => 'bg-amber-100 text-amber-700', 'pending' => 'bg-amber-100 text-amber-700', 'running' => 'bg-violet-100 text-violet-700', 'completed' => 'bg-green-100 text-green-700'][$jobStatus] ?? 'bg-red-100 text-red-700' }}">{{ Labels::get(Labels::JOB_STATUS, $jobStatus) }}</span>
            <span class="text-gray-800 min-w-0 truncate">{{ $job['request']['query'] ?? ($job['request']['upload_name'] ?? 'Veri seti #'.($job['dataset_id'] ?? '?')) }}</span>
            <span class="text-gray-400">{{ $job['experiment_mode'] ?? '' }}</span>
            <span class="text-gray-400 ml-auto whitespace-nowrap"><x-local-time :value="$job['created_at'] ?? $job['started_at'] ?? null" /></span>
            <a href="{{ route('analysis.workspace', $job['job_id']) }}" class="text-violet-600 hover:underline whitespace-nowrap">Ajan akışı →</a>
        </li>
        @endforeach
    </ul>
</div>
@endif
@endsection
