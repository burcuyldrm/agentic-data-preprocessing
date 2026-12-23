@extends('layouts.app')

@section('title', 'Deney Karşılaştırması — ADI')
@section('page-title', 'Deney Karşılaştırması')
@section('page-subtitle', 'Mod A / B / C / D')

@section('header-actions')
<a href="{{ route('analysis.create') }}" class="btn-primary">Yeni karşılaştırma</a>
@endsection

@use('App\Support\Labels')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800" role="alert">{{ $error }}</div>
@endif

<div class="card p-4 mb-5 text-xs text-gray-600 grid grid-cols-1 md:grid-cols-4 gap-3">
    <div><strong class="text-gray-900">A</strong> — Sabit temel ön işleme, LLM ve bellek yok, 1 deneme.</div>
    <div><strong class="text-gray-900">B</strong> — Profil tabanlı kural seçimi, LLM ve bellek yok, 1 deneme.</div>
    <div><strong class="text-gray-900">C</strong> — CV geri bildirimi (öz-düzeltme); belleği okumaz, yazar.</div>
    <div><strong class="text-gray-900">D</strong> — Bellek geri çağırma + LLM; belleği okur ve yazar.</div>
</div>

<form method="GET" class="flex items-end gap-3 mb-5">
    <div class="min-w-0">
        <label for="x-dataset" class="block text-[11px] text-gray-500 mb-1">Veri seti</label>
        <select id="x-dataset" name="dataset_id" class="max-w-full border border-gray-200 rounded-lg px-3 py-1.5 text-sm" onchange="this.form.submit()">
            <option value="">Tümü</option>
            @foreach($datasets as $d)
            <option value="{{ $d['id'] }}" @selected($datasetId === $d['id'])>#{{ $d['id'] }} — {{ $d['name'] }}</option>
            @endforeach
        </select>
    </div>
</form>

@forelse($groups as $gi => $g)
@php
    $isClf = ($g['task_type'] ?? '') === 'classification';
    $done = array_filter($g['modes']);
    $scores = array_map(fn ($m) => $m['cv_primary_score'], array_filter($done, fn ($m) => $m['cv_primary_score'] !== null));
    $bestCv = $scores ? ($isClf ? max($scores) : min($scores)) : null;
@endphp
<div class="card mb-6">
    <div class="px-5 py-3 border-b border-gray-100 flex flex-wrap items-center justify-between gap-3">
        <div>
            <h2 class="text-sm font-semibold text-gray-900">{{ $g['dataset_name'] ?? 'Veri seti #'.$g['dataset_id'] }} <span class="text-gray-400 font-normal">· hedef {{ $g['target_column'] ?? '—' }} · tohum {{ $g['random_seed'] }}</span></h2>
            <p class="text-[11px] text-gray-500">{{ $isClf ? 'Sınıflandırma — birincil: Macro F1 (yüksek iyi), ikincil: Balanced accuracy' : 'Regresyon — birincil: RMSE (düşük iyi), ikincil: MAE' }}</p>
        </div>
        @if(!$g['complete'])
        <span class="text-[11px] px-2 py-0.5 rounded bg-amber-50 text-amber-700">Eksik modlar: {{ implode(', ', array_keys(array_filter($g['modes'], fn ($m) => $m === null))) }} </span>
        @else
        <span class="text-[11px] px-2 py-0.5 rounded bg-green-50 text-green-700">Dört mod tamamlandı</span>
        @endif
    </div>
    <div class="overflow-x-auto">
        <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-500">
                <tr>
                    <th class="px-3 py-2 text-left">Mod</th>
                    <th class="px-3 py-2 text-right">CV {{ $isClf ? 'F1' : 'RMSE' }}</th>
                    <th class="px-3 py-2 text-right">CV {{ $isClf ? 'BalAcc' : 'MAE' }}</th>
                    <th class="px-3 py-2 text-right">Test {{ $isClf ? 'F1' : 'RMSE' }}</th>
                    <th class="px-3 py-2 text-right">Test {{ $isClf ? 'BalAcc' : 'MAE' }}</th>
                    <th class="px-3 py-2 text-right">Deneme</th>
                    <th class="px-3 py-2 text-right">LLM çağrısı</th>
                    <th class="px-3 py-2 text-right">Süre</th>
                    <th class="px-3 py-2 text-left">Bellek</th>
                    <th class="px-3 py-2 text-left">Sonlanma</th>
                    <th class="px-3 py-2 text-left">En iyi strateji</th>
                    <th class="px-3 py-2"></th>
                </tr>
            </thead>
            <tbody class="divide-y divide-gray-50">
                @foreach(['A', 'B', 'C', 'D'] as $mode)
                @php $m = $g['modes'][$mode] ?? null; @endphp
                <tr class="{{ $m && $bestCv !== null && $m['cv_primary_score'] === $bestCv ? 'bg-violet-50/60' : '' }}">
                    <td class="px-3 py-2 font-semibold">{{ $mode }}</td>
                    @if($m)
                    <td class="px-3 py-2 text-right font-mono font-semibold">{{ Labels::number($m['cv_primary_score']) }}</td>
                    <td class="px-3 py-2 text-right font-mono">{{ Labels::number($m['cv_secondary_score']) }}</td>
                    <td class="px-3 py-2 text-right font-mono">{{ Labels::number($m['final_test_primary_score']) }}</td>
                    <td class="px-3 py-2 text-right font-mono">{{ Labels::number($m['final_test_secondary_score']) }}</td>
                    <td class="px-3 py-2 text-right">{{ $m['attempts'] }}</td>
                    <td class="px-3 py-2 text-right">{{ $m['provider_calls'] }}{{ ($m['llm_mode'] ?? '') === 'deterministic' ? ' (det.)' : '' }}</td>
                    <td class="px-3 py-2 text-right whitespace-nowrap">{{ $m['duration_seconds'] !== null ? number_format($m['duration_seconds'], 1).' sn' : '—' }}</td>
                    <td class="px-3 py-2">{{ $m['memory_hit'] === null ? '—' : ($m['memory_hit'] ? 'Bulundu' : 'Bulunamadı') }}</td>
                    <td class="px-3 py-2">{{ Labels::get(Labels::TERMINATION, $m['termination_reason'] ?? null) }}</td>
                    <td class="px-3 py-2 font-mono text-[10px]">{{ $m['best_strategy'] ? implode(' · ', $m['best_strategy']) : '—' }}</td>
                    <td class="px-3 py-2 text-right"><a href="{{ route('analysis.report', $m['run_id']) }}" class="text-violet-600 hover:underline">Rapor</a></td>
                    @else
                    <td colspan="11" class="px-3 py-2 text-gray-500 italic">Bu mod için tamamlanmış çalıştırma yok.</td>
                    @endif
                </tr>
                @endforeach
            </tbody>
        </table>
    </div>
    @if(count($done) >= 2)
    <div class="p-5 border-t border-gray-100" x-data="compareChart(@js($g), @js($isClf))" x-init="draw()">
        <div class="h-56"><canvas x-ref="chart" role="img" aria-label="Modlara göre çapraz doğrulama ve test skoru; değerler yukarıdaki tablodadır"></canvas></div>
    </div>
    @endif
</div>
@empty
@if(!$error)
<div class="card p-6 sm:p-10 text-center">
    <p class="text-sm text-gray-600">Henüz tamamlanmış analiz yok.</p>
    <p class="text-xs text-gray-400 mt-1">Yeni Analiz ekranında “A/B/C/D karşılaştırma” seçeneğiyle aynı veri setinde dört modu çalıştırabilirsiniz.</p>
</div>
@endif
@endforelse
@endsection

@push('scripts')
<script>
function compareChart(group, isClf) {
    return {
        draw() {
            const modes = ['A', 'B', 'C', 'D'].filter(m => group.modes[m]);
            new Chart(this.$refs.chart, {
                type: 'bar',
                data: {
                    labels: modes.map(m => 'Mod ' + m),
                    datasets: [
                        { label: 'Çapraz doğrulama ' + (isClf ? 'Macro F1' : 'RMSE'), data: modes.map(m => group.modes[m].cv_primary_score), backgroundColor: '#7c3aed' },
                        { label: 'Test ' + (isClf ? 'Macro F1' : 'RMSE'), data: modes.map(m => group.modes[m].final_test_primary_score), backgroundColor: '#10b981' },
                    ],
                },
                options: {
                    maintainAspectRatio: false,
                    scales: { y: { beginAtZero: true, title: { display: true, text: isClf ? 'Macro F1 (yüksek iyi)' : 'RMSE (düşük iyi)' } } },
                },
            });
        },
    };
}
</script>
@endpush
