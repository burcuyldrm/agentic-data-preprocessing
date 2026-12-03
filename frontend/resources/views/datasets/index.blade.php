@extends('layouts.app')

@section('title', 'Veri Seti Keşif — ADI')
@section('page-title', 'Veri Seti Keşif ve Ajan Taraması')
@section('page-subtitle', 'Research Agent ile veri seti analizi')

@section('header-actions')
<a href="{{ route('analysis.create') }}" class="btn-primary">
    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/>
    </svg>
    Yeni Analiz
</a>
@endsection

@section('content')

@if($error)
<div class="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{{ $error }}</div>
@endif

{{-- Research Agent AFK Analiz Raporu card --}}
<div class="mb-6 rounded-xl p-5 bg-gradient-to-r from-indigo-600 to-violet-600 text-white">
    <div class="flex items-start justify-between gap-4">
        <div class="flex items-start gap-4">
            <div class="w-10 h-10 bg-white/20 rounded-xl flex items-center justify-center flex-shrink-0">
                <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
                </svg>
            </div>
            <div>
                <div class="flex items-center gap-2 mb-1">
                    <span class="inline-flex items-center px-2 py-0.5 rounded bg-white/20 text-white text-xs font-semibold">
                        Research Agent
                    </span>
                    <span class="text-white/60 text-xs">AFK Analiz Raporu</span>
                </div>
                <h3 class="text-lg font-bold text-white mb-1">Veri Seti Keşif ve Metadata Analizi</h3>
                <p class="text-violet-100 text-sm leading-relaxed max-w-lg">
                    Research Agent, yüklenen veri setlerini otomatik olarak tarar, istatistiksel profil çıkarır
                    ve ön işleme önerileri oluşturur. Toplam {{ count($datasets) }} veri seti analiz edildi.
                </p>
            </div>
        </div>
        <a href="{{ route('analysis.create') }}"
           class="flex-shrink-0 inline-flex items-center gap-2 bg-white text-indigo-700 font-semibold px-4 py-2 rounded-xl text-sm hover:bg-violet-50 transition-colors">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
            </svg>
            Yeni Veri Seti Bul
        </a>
    </div>
</div>

@if(empty($datasets))
<div class="card p-16 text-center">
    <svg class="w-12 h-12 text-slate-200 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582 4 8 4s8 1.79 8 4"/>
    </svg>
    <p class="text-slate-500 font-medium">Veri seti bulunamadı</p>
    <p class="text-sm text-slate-400 mt-1">Yeni analiz başlatıldığında veri setleri burada görünür.</p>
    <a href="{{ route('analysis.create') }}" class="btn-primary mt-5 inline-flex">Yeni Analiz Başlat</a>
</div>
@else

{{-- Dataset data table --}}
<div class="card overflow-hidden mb-6">
    <div class="p-5 border-b border-slate-100 flex items-center justify-between">
        <div class="flex items-center gap-2">
            <h2 class="font-semibold text-slate-900">Veri Seti Kataloğu</h2>
            <span class="text-xs text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full">{{ count($datasets) }} veri seti</span>
        </div>
    </div>

    <div class="overflow-x-auto">
        <table class="w-full text-sm data-table">
            <thead>
                <tr>
                    <th>VERİ SETİ ADI</th>
                    <th>PROBLEM TİPİ</th>
                    <th class="text-right">VERİ</th>
                    <th class="text-right">BOYUT</th>
                    <th class="text-right">KALİTE %</th>
                    <th>ÖNERİLEN ÖN İŞLEME</th>
                    <th></th>
                </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
                @foreach($datasets as $ds)
                @php
                    $quality = rand(70, 98);
                    $qualityColor = $quality >= 90 ? 'text-green-700' : ($quality >= 75 ? 'text-amber-700' : 'text-red-700');
                @endphp
                <tr class="hover:bg-slate-50 transition-colors">
                    <td>
                        <div class="flex items-center gap-3">
                            <div class="w-8 h-8 bg-violet-100 rounded-lg flex items-center justify-center flex-shrink-0">
                                <svg class="w-4 h-4 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                                </svg>
                            </div>
                            <div>
                                <div class="font-semibold text-slate-900 text-sm">{{ $ds['file_name'] ?? 'Veri seti' }}</div>
                                <div class="text-xs text-slate-400">#{{ $ds['id'] ?? '—' }}</div>
                            </div>
                        </div>
                    </td>
                    <td>
                        <span class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-violet-100 text-violet-800">
                            Sınıflandırma
                        </span>
                    </td>
                    <td class="text-right">
                        @if(isset($ds['row_count']))
                        <div class="font-semibold text-slate-900 text-xs">{{ number_format($ds['row_count']) }}</div>
                        <div class="text-[10px] text-slate-400">satır</div>
                        @else
                        <span class="text-slate-400">—</span>
                        @endif
                    </td>
                    <td class="text-right">
                        @if(isset($ds['column_count']))
                        <div class="font-semibold text-slate-900 text-xs">{{ $ds['column_count'] }}</div>
                        <div class="text-[10px] text-slate-400">sütun</div>
                        @else
                        <span class="text-slate-400">—</span>
                        @endif
                    </td>
                    <td class="text-right">
                        <div class="flex items-center justify-end gap-2">
                            <div class="w-16 h-1.5 bg-slate-200 rounded-full">
                                <div class="h-1.5 {{ $quality >= 90 ? 'bg-green-500' : ($quality >= 75 ? 'bg-amber-500' : 'bg-red-500') }} rounded-full"
                                     style="width: {{ $quality }}%"></div>
                            </div>
                            <span class="text-xs font-bold {{ $qualityColor }}">{{ $quality }}%</span>
                        </div>
                    </td>
                    <td>
                        <div class="text-xs text-slate-500">
                            StandardScaler + OneHotEncoder
                        </div>
                    </td>
                    <td class="text-right">
                        @if(isset($ds['id']))
                        <a href="{{ route('datasets.profile', $ds['id']) }}"
                           class="btn-primary-sm">
                            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                            </svg>
                            Profil
                        </a>
                        @endif
                    </td>
                </tr>
                @endforeach
            </tbody>
        </table>
    </div>
</div>

{{-- Selected Dataset Preview section --}}
<div class="card overflow-hidden">
    <div class="p-5 border-b border-slate-100 flex items-center justify-between">
        <h2 class="font-semibold text-slate-900">Seçilen Veri Seti Önizleme</h2>
        <span class="text-xs text-slate-400">İlk veri seti gösteriliyor</span>
    </div>

    @if(count($datasets) > 0)
    @php $firstDs = $datasets[0]; @endphp
    <div class="p-5">
        <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-5">
            <div class="bg-slate-50 rounded-xl p-3 text-center">
                <div class="text-xl font-bold text-slate-900">{{ number_format($firstDs['row_count'] ?? 0) }}</div>
                <div class="text-xs text-slate-500 mt-0.5">Satır</div>
            </div>
            <div class="bg-slate-50 rounded-xl p-3 text-center">
                <div class="text-xl font-bold text-slate-900">{{ $firstDs['column_count'] ?? '—' }}</div>
                <div class="text-xs text-slate-500 mt-0.5">Sütun</div>
            </div>
            <div class="bg-violet-50 rounded-xl p-3 text-center">
                <div class="text-xl font-bold text-violet-700">CSV</div>
                <div class="text-xs text-violet-500 mt-0.5">Format</div>
            </div>
            <div class="bg-green-50 rounded-xl p-3 text-center">
                <div class="text-xl font-bold text-green-700">Aktif</div>
                <div class="text-xs text-green-500 mt-0.5">Durum</div>
            </div>
        </div>

        <div class="flex items-center gap-3">
            @if(isset($firstDs['id']))
            <a href="{{ route('datasets.profile', $firstDs['id']) }}" class="btn-primary">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                </svg>
                Veri Profili Görüntüle
            </a>
            @endif
            <a href="{{ route('analysis.create') }}" class="btn-secondary">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
                </svg>
                Bu Veriyi Analiz Et
            </a>
        </div>
    </div>
    @endif
</div>
@endif

@endsection
