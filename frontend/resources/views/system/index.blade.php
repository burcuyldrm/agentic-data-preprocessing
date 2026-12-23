@extends('layouts.app')

@section('title', 'Python Stack Core — ADI')
@section('page-title', 'Python Stack Core')
@section('page-subtitle', 'Gerçek servis durumu ve sürümler')

@section('content')

@if($error)
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700" role="alert">{{ $error }}</div>
@endif

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Backend</h2>
        <dl class="text-xs space-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">FastAPI</dt><dd>{{ $status ? 'çalışıyor' : 'ulaşılamıyor' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Python</dt><dd>{{ $status['backend']['python'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Çalışma süresi</dt><dd>{{ isset($status['backend']['uptime_seconds']) ? gmdate('H:i:s', (int) $status['backend']['uptime_seconds']) : '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Çalışan iş</dt><dd>{{ $status['jobs']['running'] ?? '—' }}</dd></div>
        </dl>
        <h3 class="text-xs font-semibold text-gray-700 mt-4 mb-2">Frontend</h3>
        <dl class="text-xs space-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">Laravel</dt><dd>{{ $frontend['laravel'] }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">PHP</dt><dd>{{ $frontend['php'] }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Ortam</dt><dd>{{ $frontend['environment'] }}</dd></div>
        </dl>
    </div>

    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">Veritabanı</h2>
        <dl class="text-xs space-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">Motor</dt><dd>{{ $status['database']['engine'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Durum</dt><dd>{{ $status['database']['status'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Journal</dt><dd>{{ $status['database']['journal_mode'] ?? '—' }}</dd></div>
            @foreach(($status['database']['row_counts'] ?? []) as $table => $count)
            <div class="flex justify-between"><dt class="text-gray-500 font-mono">{{ $table }}</dt><dd>{{ $count }}</dd></div>
            @endforeach
        </dl>
    </div>

    <div class="card p-5">
        <h2 class="text-sm font-semibold text-gray-900 mb-3">LLM yapılandırması</h2>
        <dl class="text-xs space-y-1.5">
            <div class="flex justify-between"><dt class="text-gray-500">Sağlayıcı</dt><dd>{{ $status['llm']['provider'] ?? '—' }}</dd></div>
            <div class="flex justify-between gap-2"><dt class="text-gray-500">Model</dt><dd class="text-right font-mono text-[10px]">{{ $status['llm']['model'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">API anahtarı</dt><dd>{{ ($status['llm']['api_key_configured'] ?? false) ? 'yapılandırılmış (gizli)' : 'yok' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Yedek (fallback)</dt><dd>{{ ($status['llm']['fallback_enabled'] ?? false) ? 'açık' : 'kapalı' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Zaman aşımı</dt><dd>{{ $status['llm']['timeout_seconds'] ?? '—' }} sn</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">Uygulama tekrar denemesi</dt><dd>{{ $status['llm']['max_retries'] ?? '—' }}</dd></div>
            <div class="flex justify-between gap-2"><dt class="text-gray-500">SDK tekrar denemesi</dt><dd class="text-right">{{ $status['llm']['sdk_automatic_retries'] ?? '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-gray-500">İş akışı bütçesi</dt><dd>{{ $status['llm']['workflow_call_budget'] ?? '—' }} çağrı (araştırma ≤ {{ $status['llm']['research_call_budget'] ?? '—' }})</dd></div>
        </dl>
        <p class="text-[10px] text-gray-400 mt-3">{{ $status['llm']['note'] ?? '' }}</p>
    </div>
</div>

@if($status)
<div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
    <div class="card overflow-hidden">
        <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Ajanlar</h2></div>
        <div class="overflow-x-auto"><table class="w-full text-xs">
            <thead class="bg-gray-50 text-gray-500"><tr><th class="px-4 py-2 text-left">Ajan</th><th class="px-4 py-2 text-left">LLM kullanımı</th><th class="px-4 py-2 text-left">Deterministik araçlar</th></tr></thead>
            <tbody class="divide-y divide-gray-50">
                @foreach($status['agents'] as $agent)
                <tr><td class="px-4 py-2 font-medium">{{ $agent['name'] }}</td><td class="px-4 py-2 text-gray-600">{{ $agent['llm'] }}</td><td class="px-4 py-2 text-gray-600">{{ $agent['tools'] }}</td></tr>
                @endforeach
            </tbody>
        </table></div>
        <div class="px-5 py-3 border-t border-gray-100 text-[11px] text-gray-500">
            İş akışı: en fazla {{ $status['workflow']['max_attempts'] }} deneme, {{ $status['workflow']['early_stopping_non_improving'] }} iyileşmeyen denemede erken durdurma, süre sınırı {{ (int) $status['workflow']['deadline_seconds'] }} sn, protokol <span class="font-mono">{{ $status['workflow']['protocol_version'] }}</span>.
        </div>
    </div>

    <div class="space-y-6">
        <div class="card overflow-hidden">
            <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Python bağımlılıkları (kurulu sürümler)</h2></div>
            <div class="overflow-x-auto"><table class="w-full text-xs">
                <tbody class="divide-y divide-gray-50">
                    @foreach($status['dependencies'] as $pkg => $version)
                    <tr><td class="px-4 py-1.5 font-mono">{{ $pkg }}</td><td class="px-4 py-1.5 text-right {{ $version ? '' : 'text-gray-400' }}">{{ $version ?? 'kurulu değil' }}</td></tr>
                    @endforeach
                </tbody>
            </table></div>
        </div>
        <div class="card overflow-hidden">
            <div class="px-5 py-3 border-b border-gray-100"><h2 class="text-sm font-semibold text-gray-900">Veri kaynakları</h2></div>
            <div class="overflow-x-auto"><table class="w-full text-xs">
                <tbody class="divide-y divide-gray-50">
                    @foreach($status['data_sources'] as $src)
                    <tr><td class="px-4 py-1.5">{{ $src['name'] }}</td><td class="px-4 py-1.5 font-mono text-gray-500">{{ $src['package'] ?? '—' }}</td><td class="px-4 py-1.5 text-right">{{ $src['version'] ?? '' }}</td></tr>
                    @endforeach
                </tbody>
            </table></div>
            <p class="px-5 py-2 text-[10px] text-gray-400 border-t border-gray-100">Kaynak erişilebilirliği yalnızca gerçek bir arama sırasında doğrulanır.</p>
        </div>
    </div>
</div>
@endif
@endsection
