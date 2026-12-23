@extends('layouts.app')

@section('title', 'Analiz Raporu — ADI')
@section('page-title', 'Analiz Raporu')
@section('page-subtitle', ($run['dataset_name'] ?? 'Analiz').' · #'.$runId)

@section('header-actions')
@if(!empty($run))
<a href="{{ route('api.runs.export', ['runId' => $runId]) }}" class="btn-secondary">JSON indir</a>
<a href="{{ route('api.runs.export', ['runId' => $runId, 'format' => 'csv']) }}" class="btn-secondary">CSV (denemeler)</a>
@if(!empty($run['job_id']))
<a href="{{ route('analysis.workspace', $run['job_id']) }}" class="btn-secondary">Ajan akışı</a>
@endif
@endif
<a href="{{ route('analysis.history') }}" class="btn-secondary">Geçmiş</a>
@endsection

@use('App\Support\Labels')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700" role="alert">{{ $error }}</div>
@endif

@if(!empty($run))
@php
    $task = $run['task_type'] ?? null;
    $isClf = $task === 'classification';
    $primaryName = $isClf ? 'Macro F1' : 'RMSE';
    $secondaryName = $isClf ? 'Balanced accuracy' : 'MAE';
    $report = $run['report'] ?? null;
    $testDetail = $report['final_test_metrics_detail'] ?? [];
    $best = $report['best_strategy'] ?? null;
    $attemptsList = $run['attempts'] ?? [];
    $bestAttempt = collect($attemptsList)->firstWhere('strategy_id', $report['best_strategy_id'] ?? -1);
    $memory = $run['memory_retrieval'] ?? null;
    $research = $run['research'] ?? null;
    $profile = $run['extended_profile'] ?? null;
    $protocol = $run['protocol'] ?? null;
    $cm = $testDetail['confusion_matrix'] ?? null;
    $cmMatrix = is_array($cm) && isset($cm['matrix']) ? $cm['matrix'] : (is_array($cm) ? $cm : null);
    $cmLabels = is_array($cm) && isset($cm['labels']) ? $cm['labels'] : [];
    $prep = $profile['preparation'] ?? [];
    $nSplits = $bestAttempt['cv_scores_detail']['n_splits'] ?? $protocol['requested_cv_splits'] ?? 'K';
    $fmt = fn ($v, $d = 4) => Labels::number($v, $d);
@endphp

@if(($run['status'] ?? '') === 'failed')
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700 break-words" role="alert">
    <strong>Bu analiz başarısız oldu.</strong> {{ $run['error_message'] ?? '' }} Nihai sonuç üretilmedi; aşağıda yalnızca kaydedilen bilgiler gösterilir.
</div>
@elseif(($run['status'] ?? '') !== 'completed')
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800" role="status">
    Analizin durumu: <strong>{{ Labels::get(Labels::JOB_STATUS, $run['status'] ?? null) }}</strong>. {{ $run['error_message'] ?? '' }} Sonuçlar analiz tamamlanınca görünür.
</div>
@elseif(!$report)
<div class="mb-4 p-4 bg-amber-50 border border-amber-200 rounded-xl text-sm text-amber-800" role="status">
    Analiz tamamlanmış ancak nihai rapor kaydı bulunamadı; eksik değerler “—” ile gösterilir.
</div>
@endif

{{-- Summary --}}
<div class="card p-5 mb-6">
    <div class="flex flex-wrap gap-x-8 gap-y-2 text-sm">
        <div><span class="text-gray-500">Veri seti:</span> <span class="font-medium">{{ $run['dataset_name'] ?? '—' }}</span>
            @if(!empty($run['dataset_source']))<span class="text-xs text-gray-400">({{ $run['dataset_source'] }}{{ !empty($run['source_dataset_id']) ? ':'.$run['source_dataset_id'] : '' }})</span>@endif
        </div>
        <div><span class="text-gray-500">Hedef:</span> <span class="font-medium">{{ $run['target_column'] ?? '—' }}</span></div>
        <div><span class="text-gray-500">Görev:</span> <span class="font-medium">{{ $isClf ? 'Sınıflandırma' : ($task === 'regression' ? 'Regresyon' : '—') }}</span></div>
        <div><span class="text-gray-500">Mod:</span> <span class="font-medium">{{ Labels::get(Labels::MODE, $run['experiment_mode']) }}</span></div>
        <div><span class="text-gray-500">Model:</span> <span class="font-medium">{{ $isClf ? 'LogisticRegression' : ($task === 'regression' ? 'Ridge' : '—') }}</span></div>
        <div><span class="text-gray-500">Tohum:</span> <span class="font-medium">{{ $run['random_seed'] ?? '—' }}</span></div>
        <div><span class="text-gray-500">LLM:</span> <span class="font-medium">{{ ($run['llm_mode'] ?? '') === 'deterministic' ? 'Deterministik (LLM yok)' : (in_array($run['experiment_mode'], ['A', 'B']) ? 'Kullanılmaz' : 'Yapılandırılmış sağlayıcı') }}</span></div>
    </div>
    @if(!empty($run['user_request']))
    <p class="text-xs text-gray-500 mt-3">İstek: “{{ $run['user_request'] }}”</p>
    @endif
</div>

{{-- CV vs Test --}}
<div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
    <div class="card p-5 border-t-4 border-t-violet-500">
        <div class="text-xs font-semibold uppercase tracking-wider text-violet-700">Çapraz doğrulama (strateji seçimi)</div>
        <p class="text-[11px] text-gray-500 mt-1">Yalnızca eğitim bölümünde {{ $nSplits }}-katlı CV. Strateji seçimi ve öz-düzeltme bu skorlarla yapılır.</p>
        <div class="grid grid-cols-1 min-[420px]:grid-cols-2 gap-4 mt-4">
            <div>
                <div class="text-2xl font-bold break-words text-gray-900">{{ $fmt($report['cv_primary_score'] ?? $run['cv_primary_score'] ?? null) }}</div>
                <div class="text-xs text-gray-500">{{ $primaryName }} {{ $isClf ? '(yüksek iyi)' : '(düşük iyi)' }}</div>
                @if(isset($bestAttempt['cv_scores_detail']['std']))
                <div class="text-[11px] text-gray-400">± {{ $fmt($bestAttempt['cv_scores_detail']['std'], 3) }} (katlar arası std)</div>
                @endif
            </div>
            <div>
                <div class="text-2xl font-bold break-words text-gray-700">{{ $fmt($run['cv_secondary_score'] ?? $bestAttempt['cv_secondary_score'] ?? null) }}</div>
                <div class="text-xs text-gray-500">{{ $secondaryName }}</div>
            </div>
        </div>
    </div>
    <div class="card p-5 border-t-4 border-t-emerald-500">
        <div class="text-xs font-semibold uppercase tracking-wider text-emerald-700">Held-out test (%20, yalnızca nihai değerlendirme)</div>
        <p class="text-[11px] text-gray-500 mt-1">Seçilen en iyi strateji bir kez test bölümünde değerlendirildi. Test sonuçları seçimde veya bellekte kullanılmaz.</p>
        <div class="grid grid-cols-1 min-[420px]:grid-cols-2 gap-4 mt-4">
            <div>
                <div class="text-2xl font-bold break-words text-gray-900">{{ $fmt($report['final_test_primary_score'] ?? null) }}</div>
                <div class="text-xs text-gray-500">{{ $primaryName }}</div>
            </div>
            <div>
                <div class="text-2xl font-bold break-words text-gray-700">{{ $fmt($report['final_test_secondary_score'] ?? null) }}</div>
                <div class="text-xs text-gray-500">{{ $secondaryName }}</div>
            </div>
        </div>
        <div class="flex flex-wrap gap-x-5 gap-y-1 mt-3 text-[11px] text-gray-600">
            @foreach(['accuracy' => 'Accuracy', 'precision_macro' => 'Precision (macro)', 'recall_macro' => 'Recall (macro)', 'r2' => 'R²', 'test_rows' => 'Test satırı'] as $k => $label)
                @if(isset($testDetail[$k]))
                <span>{{ $label }}: <strong>{{ is_numeric($testDetail[$k]) && $k !== 'test_rows' ? $fmt($testDetail[$k]) : $testDetail[$k] }}</strong></span>
                @endif
            @endforeach
        </div>
    </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
    {{-- Best strategy --}}
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Seçilen strateji</h2>
        @if($best)
        <dl class="text-xs space-y-1.5">
            @foreach(['imputation_numeric' => 'Sayısal eksik değer', 'imputation_categorical' => 'Kategorik eksik değer', 'scaling_method' => 'Ölçekleme', 'encoding_method' => 'Kodlama', 'outlier_handling' => 'Aykırı değer', 'feature_selection' => 'Özellik seçimi'] as $k => $label)
            <div class="flex justify-between"><dt class="text-gray-500">{{ $label }}</dt><dd class="font-mono">{{ $best[$k] ?? '—' }}</dd></div>
            @endforeach
        </dl>
        @else
        <p class="text-xs text-gray-400">Strateji kaydı yok.</p>
        @endif
        @if(!empty($report['selection_rationale']))
        <p class="text-[11px] text-gray-600 mt-3 border-t border-gray-100 pt-3">{{ $report['selection_rationale'] }}</p>
        @endif
    </div>

    {{-- Run facts --}}
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Çalıştırma</h2>
        <dl class="text-xs space-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">Deneme</dt><dd>{{ $run['attempt_count'] ?? 0 }} / {{ in_array($run['experiment_mode'], ['A', 'B']) ? 1 : ($run['max_attempts'] ?? '—') }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Sonlanma</dt><dd class="text-right">{{ $run['termination_label'] ?? Labels::get(Labels::TERMINATION, $run['termination_reason'] ?? null) }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">LLM sağlayıcı çağrısı</dt><dd>{{ $report['total_provider_calls'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Toplam süre</dt><dd>{{ isset($report['total_duration_seconds']) ? number_format($report['total_duration_seconds'], 1).' sn' : '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Başlangıç</dt><dd><x-local-time :value="$run['started_at'] ?? null" /></dd></div>
            @if($protocol)
            <div class="flex justify-between"><dt class="text-gray-500">Protokol</dt><dd class="font-mono text-[10px]">{{ $protocol['protocol_version'] ?? '' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Bölme</dt><dd>{{ $protocol['split'] ?? '—' }}, test %{{ isset($protocol['test_size']) ? (int) ($protocol['test_size'] * 100) : '—' }}</dd></div>
            @endif
            @if($prep)
            <div class="flex justify-between"><dt class="text-gray-500">Eğitim / test satırı</dt><dd>{{ $prep['train_rows'] ?? '—' }} / {{ $prep['test_rows'] ?? '—' }}</dd></div>
            @endif
        </dl>
    </div>

    {{-- Memory --}}
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Deneyim belleği</h2>
        @if(!in_array($run['experiment_mode'], ['D']))
            <p class="text-xs text-gray-500">{{ $run['experiment_mode'] === 'C' ? 'Mod C belleği okumaz; denemeler deneyim olarak kaydedildi.' : 'Bu modda bellek kullanılmaz.' }}</p>
        @elseif(!$memory)
            <p class="text-xs text-gray-500">Geri çağırma kaydı yok.</p>
        @elseif(!$memory['hit'])
            <span class="px-2 py-0.5 rounded bg-amber-100 text-amber-700 text-[10px] font-semibold">BULUNAMADI</span>
            <p class="text-xs text-gray-600 mt-2">Eşik ({{ $memory['threshold'] }}) üstünde uyumlu deneyim bulunamadı. Değerlendirilen çalıştırma: {{ $memory['considered_runs'] ?? 0 }}.</p>
            @if(!empty($memory['nearest_below_threshold']))
            <p class="text-[11px] text-gray-500 mt-1">En yakın: {{ $memory['nearest_below_threshold']['source_dataset_name'] ?? '?' }} (benzerlik {{ $fmt($memory['nearest_below_threshold']['similarity'] ?? null, 3) }})</p>
            @endif
        @else
            <span class="px-2 py-0.5 rounded bg-green-100 text-green-700 text-[10px] font-semibold">BULUNDU</span>
            <ul class="text-[11px] mt-2 space-y-1.5">
                @foreach($memory['experiences'] ?? [] as $e)
                <li class="bg-green-50/60 rounded p-1.5">
                    <div><strong>{{ $e['source_dataset_name'] ?? '?' }}</strong> · benzerlik {{ $fmt($e['similarity'], 3) }}</div>
                    <div class="text-gray-500">CV {{ $e['primary_metric'] }}={{ $fmt($e['cv_primary_score']) }} — {{ $e['reason'] }}</div>
                </li>
                @endforeach
            </ul>
            @if(!empty($memory['usage']))
            <details class="text-[11px] text-gray-600 mt-2"><summary class="cursor-pointer">Kullanım kaydı</summary><pre class="mt-1 text-[10px] bg-gray-50 rounded p-2 overflow-x-auto max-h-48">{{ json_encode($memory['usage'], JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) }}</pre></details>
            @endif
        @endif
    </div>
</div>

{{-- Charts --}}
<div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6"
     x-data="reportCharts(@js($attemptsList), @js($isClf))" x-init="draw()">
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Denemelere göre CV {{ $primaryName }}</h2>
        @if(collect($attemptsList)->contains(fn ($a) => isset($a['cv_primary_score'])))
        <div class="h-56"><canvas x-ref="attempts" role="img" aria-label="Denemelere göre çapraz doğrulama skoru; değerler deneme geçmişi tablosundadır"></canvas></div>
        @else
        <p class="text-xs text-gray-500">Skor üreten deneme yok.</p>
        @endif
    </div>
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">{{ $isClf ? 'Karışıklık matrisi (held-out test)' : 'Hata özeti (held-out test)' }}</h2>
        @if($isClf && !empty($cmMatrix))
        <div class="overflow-x-auto">
            <table class="text-xs mx-auto">
                <tr><td></td>@foreach($cmMatrix as $j => $_)<th class="px-3 py-1 text-gray-500 font-medium">Tahmin: {{ $cmLabels[$j] ?? $j }}</th>@endforeach</tr>
                @php $cmMax = max(1, max(array_map('max', $cmMatrix))); @endphp
                @foreach($cmMatrix as $i => $row)
                <tr>
                    <th class="px-3 py-1 text-gray-500 font-medium text-right">Gerçek: {{ $cmLabels[$i] ?? $i }}</th>
                    @foreach($row as $j => $v)
                    <td class="px-4 py-2 text-center font-semibold {{ $i === $j && $v / $cmMax > 0.5 ? 'text-white' : 'text-gray-800' }}"
                        style="background-color: rgba({{ $i === $j ? '124,58,237' : '239,68,68' }}, {{ 0.12 + 0.75 * ($v / $cmMax) }})">{{ $v }}</td>
                    @endforeach
                </tr>
                @endforeach
            </table>
        </div>
        @elseif(!$isClf)
        <dl class="text-xs space-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">RMSE</dt><dd>{{ $fmt($report['final_test_primary_score'] ?? null) }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">MAE</dt><dd>{{ $fmt($report['final_test_secondary_score'] ?? null) }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">R²</dt><dd>{{ $fmt($testDetail['r2'] ?? null) }}</dd></div>
        </dl>
        @else
        <p class="text-xs text-gray-400">Karışıklık matrisi bu çalıştırma için kaydedilmemiş.</p>
        @endif
    </div>
</div>

{{-- Attempts --}}
<div class="card overflow-hidden mb-6">
    <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Deneme geçmişi</h2></div>
    <div class="overflow-x-auto">
        <table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-500">
                <tr>
                    <th class="px-3 py-2 text-left">#</th><th class="px-3 py-2 text-left">Durum</th><th class="px-3 py-2 text-left">Karar kaynağı</th>
                    <th class="px-3 py-2 text-left">Strateji</th><th class="px-3 py-2 text-right">CV {{ $primaryName }}</th>
                    <th class="px-3 py-2 text-right">± std</th><th class="px-3 py-2 text-right">CV {{ $secondaryName }}</th><th class="px-3 py-2 text-right">Süre</th><th class="px-3 py-2 text-left">Gerekçe / geri bildirim</th>
                </tr>
            </thead>
            <tbody class="divide-y divide-gray-50">
                @forelse($attemptsList as $a)
                @php $isBest = isset($a['cv_primary_score']) && ($a['strategy_id'] ?? null) === ($report['best_strategy_id'] ?? -1); @endphp
                <tr class="{{ $isBest ? 'bg-violet-50/50' : (in_array($a['status'], ['invalid', 'rejected']) ? 'bg-gray-50 text-gray-500' : '') }}">
                    <td class="px-3 py-2">{{ $a['attempt_number'] }}</td>
                    <td class="px-3 py-2 whitespace-nowrap">{{ Labels::get(Labels::ATTEMPT_STATUS, $a['status']) }}@if($isBest)<span class="ml-1 text-[10px] text-violet-700 font-semibold">seçilen</span>@endif</td>
                    <td class="px-3 py-2"><span class="px-1.5 py-0.5 rounded bg-violet-50 text-violet-700 text-[10px] whitespace-nowrap">{{ Labels::get(Labels::DECISION_SOURCE, $a['decision_source'] ?? null) }}</span></td>
                    <td class="px-3 py-2 font-mono text-[10px]">{{ implode(' · ', array_filter([$a['imputation_numeric'] ?? null, $a['imputation_categorical'] ?? null, $a['scaling_method'] ?? null, $a['encoding_method'] ?? null, $a['outlier_handling'] ?? null, $a['feature_selection'] ?? null])) }}</td>
                    <td class="px-3 py-2 text-right font-semibold">{{ $fmt($a['cv_primary_score'] ?? null) }}</td>
                    <td class="px-3 py-2 text-right">{{ $fmt($a['cv_scores_detail']['std'] ?? $a['cv_primary_std'] ?? null, 3) }}</td>
                    <td class="px-3 py-2 text-right">{{ $fmt($a['cv_secondary_score'] ?? null) }}</td>
                    <td class="px-3 py-2 text-right whitespace-nowrap">{{ !empty($a['duration_seconds']) ? $fmt($a['duration_seconds'], 2).' sn' : '—' }}</td>
                    <td class="px-3 py-2 text-[11px] text-gray-600 min-w-56 max-w-md">
                        {{ $a['rationale'] ?? '' }}
                        @if(!empty($a['feedback']['recommendation']))<div class="text-gray-400 mt-0.5">→ {{ $a['feedback']['recommendation'] }}</div>@endif
                        @if(!empty($a['error_message']))<div class="text-red-600">{{ $a['error_message'] }}</div>@endif
                    </td>
                </tr>
                @empty
                <tr><td colspan="9" class="px-3 py-6 text-center text-gray-400">Deneme kaydı yok.</td></tr>
                @endforelse
            </tbody>
        </table>
    </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
    {{-- Profile summary --}}
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Veri profili (eğitim bölümü)</h2>
        @if($profile)
        <dl class="text-xs grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">Satır</dt><dd>{{ $profile['rows'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Özellik</dt><dd>{{ $profile['feature_count'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Sayısal / kategorik</dt><dd>{{ count($profile['feature_types']['numeric'] ?? []) }} / {{ count($profile['feature_types']['categorical'] ?? []) }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Eksik oranı</dt><dd>{{ $fmt($profile['missing']['total_missing_ratio'] ?? null, 3) }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Tekrarlı satır</dt><dd>{{ $profile['duplicate_rows'] ?? 0 }}</dd></div>
            @if($isClf)
            <div class="flex justify-between"><dt class="text-gray-500">Dengesizlik (az/çok)</dt><dd>{{ $fmt($profile['target']['imbalance_ratio'] ?? null, 3) }}</dd></div>
            @endif
        </dl>
        @if(!empty($profile['warnings']))
        <ul class="mt-3 text-[11px] text-amber-700 list-disc list-inside">@foreach($profile['warnings'] as $w)<li>{{ $w }}</li>@endforeach</ul>
        @endif
        @if(!empty($run['dataset_id']))
        <a href="{{ route('datasets.profile', $run['dataset_id']) }}" class="text-xs text-violet-600 hover:underline mt-3 inline-block">Tam veri profili →</a>
        @endif
        @else
        <p class="text-xs text-gray-400">Profil kaydı yok.</p>
        @endif
    </div>

    {{-- Research provenance --}}
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Veri kaynağı</h2>
        @php
            $sourceId = (string) ($run['source_dataset_id'] ?? '');
            $origin = $sourceId === '' ? null : match ($run['dataset_source'] ?? null) {
                'openml' => ['OpenML', 'https://www.openml.org/d/'.rawurlencode($sourceId)],
                'uci' => ['UCI', 'https://archive.ics.uci.edu/dataset/'.rawurlencode($sourceId)],
                default => null,
            };
            $licenseInfo = $run;
            if (empty($run['license']) && $research) {
                // Reports created before licences were stored: the candidate as the source described it then.
                $licenseInfo = !empty($research['license']) ? $research : (collect($research['top_candidates'] ?? [])->first(
                    fn ($c) => ($c['source'] ?? null) === ($research['source'] ?? null) && (string) ($c['source_id'] ?? '') === (string) ($research['source_dataset_id'] ?? '')
                ) ?? []);
            }
        @endphp
        <dl class="text-xs space-y-1.5">
            @if($research)
            <div class="flex justify-between gap-3"><dt class="text-gray-500">Orijinal sorgu</dt><dd class="text-right">{{ $research['original_query'] ?? '—' }}</dd></div>
            <div class="flex justify-between gap-3"><dt class="text-gray-500">İngilizce terimler</dt><dd class="text-right">{{ implode(', ', $research['intent']['keywords'] ?? []) }}</dd></div>
            <div class="flex justify-between gap-3"><dt class="text-gray-500">Bulunan / reddedilen</dt><dd>{{ $research['total_candidates_found'] ?? 0 }} / {{ count($research['rejected_candidates'] ?? []) }}</dd></div>
            <div class="flex justify-between gap-3"><dt class="text-gray-500">Araştırma LLM çağrısı</dt><dd>{{ $research['llm_calls_used'] ?? 0 }}</dd></div>
            @endif
            @if($origin)
            <div class="flex justify-between gap-3"><dt class="text-gray-500">Kaynak</dt><dd class="text-right">{{ $origin[0] }}:{{ $sourceId }}</dd></div>
            @endif
            <div class="flex justify-between gap-3"><dt class="text-gray-500">Lisans</dt><dd class="text-right"><x-license :data="$licenseInfo" /></dd></div>
        </dl>
        @if($origin)
        <a href="{{ $origin[1] }}" target="_blank" rel="noopener noreferrer" class="text-xs text-violet-600 hover:underline mt-3 inline-block">Kaynak sayfası ↗</a>
        @endif
        @if($research)
        @if(!empty($research['selection_rationale']))<p class="text-[11px] text-gray-600 mt-3">{{ $research['selection_rationale'] }}</p>@endif
        @elseif($origin)
        <p class="text-[11px] text-gray-500 mt-3">Analiz, kayıtlı bir veri setiyle başlatıldı; bu iş içinde otomatik araştırma adımı çalışmadı.</p>
        @elseif(($run['dataset_source'] ?? null) === 'upload')
        <p class="text-[11px] text-gray-500 mt-3">Kullanıcının yüklediği CSV dosyası.</p>
        @else
        <p class="text-[11px] text-gray-500 mt-3">Analiz, kayıtlı bir veri setiyle başlatıldı. Kaynak bilgisi yok.</p>
        @endif
    </div>
</div>

@if(!empty($run['events']))
<details class="card p-5">
    <summary class="text-sm font-semibold text-gray-900 cursor-pointer">Ajan olay günlüğü ({{ count($run['events']) }})</summary>
    <ul class="mt-3 text-[11px] space-y-1 max-h-96 overflow-y-auto">
        @foreach($run['events'] as $ev)
        <li class="break-words"><span class="text-gray-500 font-mono"><x-local-time :value="$ev['timestamp'] ?? null" /></span> <span class="font-semibold">{{ $ev['agent'] }}</span> <span class="text-gray-400">{{ $ev['event_type'] }}</span> — {{ $ev['message'] }}</li>
        @endforeach
    </ul>
</details>
@endif

@endif
@endsection

@push('scripts')
<script>
function reportCharts(attempts, isClf) {
    return {
        draw() {
            const ok = attempts.filter(a => a.cv_primary_score !== null && a.cv_primary_score !== undefined);
            if (!ok.length || !this.$refs.attempts) { return; }
            new Chart(this.$refs.attempts, {
                type: 'line',
                data: {
                    labels: ok.map(a => '#' + a.attempt_number),
                    datasets: [{
                        label: isClf ? 'CV Macro F1' : 'CV RMSE',
                        data: ok.map(a => a.cv_primary_score),
                        borderColor: '#7c3aed', backgroundColor: 'rgba(124,58,237,0.15)', fill: true,
                    }],
                },
                options: { maintainAspectRatio: false, plugins: { legend: { display: false } } },
            });
        },
    };
}
</script>
@endpush
