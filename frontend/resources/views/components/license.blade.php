@props(['data' => []])
{{-- Dataset licence exactly as the source declares it; never guessed when the source is silent. --}}
@php
    $license = is_string($data['license'] ?? null) ? trim($data['license']) : '';
    $source = $data['license_source'] ?? null;
    $source = is_string($source) && str_starts_with($source, 'https://') ? $source : null;
@endphp
@if($license !== '')
<span class="break-words">{{ $license }}</span>@if($source) <a href="{{ $source }}" target="_blank" rel="noopener noreferrer" class="text-violet-600 hover:underline whitespace-nowrap">(kaynağın beyanı ↗)</a>@endif
@else
<span>Bilinmiyor / doğrulanmadı</span>
@endif
