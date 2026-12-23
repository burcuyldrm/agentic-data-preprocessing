@extends('layouts.app')

@section('title', 'Analiz Geçmişi — ADI')
@section('page-title', 'Analiz Geçmişi')
@section('page-subtitle', $error ? 'Liste alınamadı' : $total.' analiz')

@section('header-actions')
<a href="{{ route('analysis.create') }}" class="btn-primary">Yeni Analiz</a>
@endsection

@use('App\Support\Labels')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800" role="alert">{{ $error }}</div>
@endif

@if(!empty($jobs))
<div class="card mb-6">
    <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Çalışan veya analiz üretmeden sonlanan işler</h2></div>
    <ul class="divide-y divide-gray-50">
        @foreach($jobs as $job)
        @php $jobStatus = Labels::jobStatus($job); @endphp
        <li class="px-5 py-2.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs">
            <div class="min-w-0 flex-1 basis-60 break-words">
                <span class="px-2 py-0.5 rounded-full font-semibold {{ ['running' => 'bg-violet-100 text-violet-700', 'queued' => 'bg-amber-100 text-amber-700', 'pending' => 'bg-amber-100 text-amber-700'][$jobStatus] ?? 'bg-red-100 text-red-700' }}">{{ Labels::get(Labels::JOB_STATUS, $jobStatus) }}</span>
                <span class="ml-2 text-gray-800">{{ $job['request']['query'] ?? ($job['request']['upload_name'] ?? 'Veri seti #'.($job['dataset_id'] ?? '?')) }}</span>
                @if(!empty($job['error_message']))<span class="ml-2 text-gray-500">— {{ \Illuminate\Support\Str::limit($job['error_message'], 120) }}</span>@endif
            </div>
            <a href="{{ route('analysis.workspace', $job['job_id']) }}" class="text-violet-600 hover:underline flex-shrink-0">Ajan akışı →</a>
        </li>
        @endforeach
    </ul>
</div>
@endif

<form method="GET" action="{{ route('analysis.history') }}" class="card p-4 mb-4 flex flex-wrap items-end gap-3">
    <div class="flex-1 min-w-48 basis-full sm:basis-0">
        <label for="h-q" class="block text-[11px] text-gray-500 mb-1">Ara (veri seti / istek)</label>
        <input id="h-q" type="text" name="q" value="{{ $filters['q'] }}" maxlength="100" class="w-full border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
    </div>
    <div>
        <label for="h-status" class="block text-[11px] text-gray-500 mb-1">Durum</label>
        <select id="h-status" name="status" class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
            <option value="">Tümü</option>
            @foreach(['completed' => 'Tamamlandı', 'running' => 'Çalışıyor', 'failed' => 'Başarısız'] as $v => $l)
            <option value="{{ $v }}" @selected($filters['status'] === $v)>{{ $l }}</option>
            @endforeach
        </select>
    </div>
    <div>
        <label for="h-mode" class="block text-[11px] text-gray-500 mb-1">Mod</label>
        <select id="h-mode" name="mode" class="border border-gray-200 rounded-lg px-3 py-1.5 text-sm">
            <option value="">Tümü</option>
            @foreach(['A', 'B', 'C', 'D'] as $m)<option value="{{ $m }}" @selected($filters['experiment_mode'] === $m)>Mod {{ $m }}</option>@endforeach
        </select>
    </div>
    @if($filters['dataset_id'])<input type="hidden" name="dataset_id" value="{{ $filters['dataset_id'] }}">@endif
    <button class="btn-primary-sm" type="submit">Filtrele</button>
    @if(array_filter($filters))<a href="{{ route('analysis.history') }}" class="text-xs text-gray-500 hover:underline">Temizle</a>@endif
</form>

<div class="card overflow-hidden">
    <div class="overflow-x-auto">
        <table class="w-full text-sm">
            <thead class="bg-gray-50 text-xs text-gray-500">
                <tr>
                    <th class="px-4 py-2.5 text-left">#</th>
                    <th class="px-4 py-2.5 text-left">Veri seti / hedef</th>
                    <th class="px-4 py-2.5 text-left">Görev</th>
                    <th class="px-4 py-2.5 text-left">Mod</th>
                    <th class="px-4 py-2.5 text-left">Durum</th>
                    <th class="px-4 py-2.5 text-right">CV birincil</th>
                    <th class="px-4 py-2.5 text-right">Test birincil</th>
                    <th class="px-4 py-2.5 text-right">Deneme</th>
                    <th class="px-4 py-2.5 text-left">Bellek</th>
                    <th class="px-4 py-2.5 text-left">Başlangıç</th>
                    <th class="px-4 py-2.5"></th>
                </tr>
            </thead>
            <tbody class="divide-y divide-gray-50">
                @forelse($runs as $run)
                @php $metric = ($run['task_type'] ?? '') === 'classification' ? 'F1' : 'RMSE'; @endphp
                <tr class="hover:bg-gray-50/60">
                    <td class="px-4 py-2.5 text-gray-400">{{ $run['id'] }}</td>
                    <td class="px-4 py-2.5">
                        <div class="font-medium text-gray-900">{{ $run['dataset_name'] ?? '—' }}</div>
                        <div class="text-[11px] text-gray-400">{{ $run['target_column'] ?? '' }}</div>
                    </td>
                    <td class="px-4 py-2.5 text-xs">{{ ($run['task_type'] ?? '') === 'classification' ? 'Sınıflandırma' : (($run['task_type'] ?? '') === 'regression' ? 'Regresyon' : '—') }}</td>
                    <td class="px-4 py-2.5"><span class="px-2 py-0.5 rounded bg-violet-50 text-violet-700 text-xs font-semibold">{{ $run['experiment_mode'] }}</span>@if(($run['llm_mode'] ?? '') === 'deterministic')<span class="ml-1 text-[10px] text-slate-500">det.</span>@endif</td>
                    <td class="px-4 py-2.5">
                        <span class="px-2 py-0.5 rounded-full text-xs font-semibold {{ ['completed' => 'bg-green-100 text-green-700', 'running' => 'bg-violet-100 text-violet-700', 'failed' => 'bg-red-100 text-red-700'][$run['status']] ?? 'bg-gray-100 text-gray-600' }}">{{ Labels::get(Labels::JOB_STATUS, $run['status']) }}</span>
                    </td>
                    <td class="px-4 py-2.5 text-right font-mono text-xs">{{ isset($run['cv_primary_score']) ? $metric.' '.Labels::number($run['cv_primary_score']) : '—' }}</td>
                    <td class="px-4 py-2.5 text-right font-mono text-xs">{{ isset($run['final_test_primary_score']) ? Labels::number($run['final_test_primary_score']) : '—' }}</td>
                    <td class="px-4 py-2.5 text-right text-xs">{{ $run['attempt_count'] }}</td>
                    <td class="px-4 py-2.5 text-xs">{{ $run['memory_hit'] === null ? '—' : ($run['memory_hit'] ? 'Bulundu' : 'Bulunamadı') }}</td>
                    <td class="px-4 py-2.5 text-xs text-gray-500 whitespace-nowrap"><x-local-time :value="$run['started_at'] ?? null" /></td>
                    <td class="px-4 py-2.5 text-right whitespace-nowrap">
                        @if(!empty($run['job_id']))<a href="{{ route('analysis.workspace', $run['job_id']) }}" class="text-xs text-gray-500 hover:underline mr-2">Akış</a>@endif
                        <a href="{{ route('analysis.report', $run['id']) }}" class="text-xs text-violet-600 hover:underline">Rapor →</a>
                    </td>
                </tr>
                @empty
                <tr><td colspan="11" class="px-4 py-10 text-center text-sm text-gray-400">
                    {{ $error ? 'Liste alınamadı.' : (array_filter($filters) ? 'Filtreye uyan analiz yok.' : 'Henüz analiz yok.') }}
                    <a href="{{ route('analysis.create') }}" class="text-violet-600 hover:underline ml-1">Yeni analiz başlat</a>
                </td></tr>
                @endforelse
            </tbody>
        </table>
    </div>
    @if($lastPage > 1)
    <div class="px-4 py-3 border-t border-gray-100 flex flex-wrap gap-2 items-center justify-between text-xs text-gray-500">
        <span>Sayfa {{ $page }} / {{ $lastPage }} ({{ $total }} kayıt)</span>
        <div class="flex gap-2">
            @if($page > 1)<a class="btn-secondary !py-1 !px-3 !text-xs" href="{{ request()->fullUrlWithQuery(['page' => $page - 1]) }}">← Önceki</a>@endif
            @if($page < $lastPage)<a class="btn-secondary !py-1 !px-3 !text-xs" href="{{ request()->fullUrlWithQuery(['page' => $page + 1]) }}">Sonraki →</a>@endif
        </div>
    </div>
    @endif
</div>
@endsection
