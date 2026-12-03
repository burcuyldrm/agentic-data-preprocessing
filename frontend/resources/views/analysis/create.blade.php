@extends('layouts.app')

@section('title', 'Yeni Analiz — ADI')
@section('page-title', 'Yeni Analiz')
@section('page-subtitle', 'Çok ajanlı ön işleme analizi başlat')

@section('content')

@if(session('error'))
<div class="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">{{ session('error') }}</div>
@endif

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6"
     x-data="{
         currentStep: 1,
         totalSteps: 5,
         taskDesc: '',
         problemType: 'classification',
         sourceType: 'upload',
         targetColumn: '{{ old('target') }}',
         maxAttempts: '{{ old('max_attempts', 3) }}',
         randomSeed: '{{ old('random_seed', 42) }}',
         experimentMode: '{{ old('experiment_mode', 'C') }}',
         monitorSplit: false,
         deterministicSplit: true,
         fileName: null,
         dragging: false,
         isValid() {
             if (this.currentStep === 4 && !this.targetColumn.trim()) { return false; }
             return true;
         },
         nextStep() {
             if (this.currentStep < this.totalSteps) { this.currentStep++; }
         },
         prevStep() {
             if (this.currentStep > 1) { this.currentStep--; }
         }
     }">

    {{-- LEFT: Multi-step form --}}
    <div class="lg:col-span-2">

        {{-- Step progress indicator --}}
        <div class="card p-5 mb-5">
            <div class="flex items-center gap-0">
                @foreach([
                    [1, 'Görev Tanımı'],
                    [2, 'Problem Tipi'],
                    [3, 'Veri Kaynağı'],
                    [4, 'Hedef Değişken'],
                    [5, 'Yürütme'],
                ] as [$step, $label])
                <div class="flex items-center {{ !$loop->last ? 'flex-1' : '' }}">
                    <div class="flex flex-col items-center">
                        <div class="w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition-all"
                             :class="{
                                 'bg-violet-600 text-white': currentStep === {{ $step }},
                                 'bg-green-500 text-white': currentStep > {{ $step }},
                                 'bg-slate-100 text-slate-500': currentStep < {{ $step }}
                             }">
                            <template x-if="{{ $step }} < currentStep">
                                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M5 13l4 4L19 7"/>
                                </svg>
                            </template>
                            <template x-if="{{ $step }} >= currentStep">
                                <span>{{ $step }}</span>
                            </template>
                        </div>
                        <span class="text-[10px] mt-1 font-medium text-center w-16 leading-tight"
                              :class="currentStep === {{ $step }} ? 'text-violet-600' : 'text-slate-400'">
                            {{ $label }}
                        </span>
                    </div>
                    @if(!$loop->last)
                    <div class="flex-1 h-0.5 mx-2 mt-[-12px]"
                         :class="{{ $step }} < currentStep ? 'bg-green-400' : 'bg-slate-200'"></div>
                    @endif
                </div>
                @endforeach
            </div>
        </div>

        <form method="POST" action="{{ route('analysis.store') }}" enctype="multipart/form-data"
              id="analysisForm">
            @csrf
            {{-- Hidden fields that sync with Alpine --}}
            <input type="hidden" name="problem_type" :value="problemType">
            <input type="hidden" name="experiment_mode" :value="experimentMode">
            <input type="hidden" name="max_attempts" :value="maxAttempts">
            <input type="hidden" name="random_seed" :value="randomSeed">

            {{-- STEP 1: Task description --}}
            <div x-show="currentStep === 1" class="card p-6">
                <div class="flex items-center gap-3 mb-5">
                    <div class="w-9 h-9 bg-violet-100 rounded-xl flex items-center justify-center">
                        <span class="text-violet-700 font-bold text-sm">1</span>
                    </div>
                    <div>
                        <h2 class="font-semibold text-slate-900">Dijital Dil Görevi Tanımı</h2>
                        <p class="text-xs text-slate-500 mt-0.5">Analiz etmek istediğiniz görevi açıklayın</p>
                    </div>
                </div>

                <div>
                    <label class="block text-sm font-semibold text-slate-700 mb-2">Görev Açıklaması</label>
                    <textarea
                        x-model="taskDesc"
                        name="task_description"
                        rows="4"
                        class="w-full px-4 py-3 rounded-xl border border-slate-200 text-sm text-slate-900 placeholder-slate-400 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-violet-500 focus:bg-white resize-none transition-colors"
                        placeholder="Örn: Titanic yolcu veri setinde hayatta kalma tahmini yapmak istiyorum. Hedef değişken 'Survived' kolonudur..."></textarea>
                    <p class="text-xs text-slate-400 mt-2">Research Agent bu tanıma göre veri keşfi yapacak.</p>
                </div>

                <div class="flex justify-end mt-5">
                    <button type="button" @click="nextStep()"
                            class="btn-primary">
                        Devam Et
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                        </svg>
                    </button>
                </div>
            </div>

            {{-- STEP 2: Problem type --}}
            <div x-show="currentStep === 2" class="card p-6">
                <div class="flex items-center gap-3 mb-5">
                    <div class="w-9 h-9 bg-violet-100 rounded-xl flex items-center justify-center">
                        <span class="text-violet-700 font-bold text-sm">2</span>
                    </div>
                    <div>
                        <h2 class="font-semibold text-slate-900">Problem Tipi</h2>
                        <p class="text-xs text-slate-500 mt-0.5">Makine öğrenmesi görev tipini seçin</p>
                    </div>
                </div>

                <div class="grid grid-cols-2 gap-4">
                    <label class="relative cursor-pointer">
                        <input type="radio" name="problem_type_radio" value="classification" x-model="problemType" class="sr-only">
                        <div class="p-5 rounded-xl border-2 transition-all text-center"
                             :class="problemType === 'classification' ? 'border-violet-500 bg-violet-50' : 'border-slate-200 bg-white hover:border-slate-300'">
                            <div class="w-12 h-12 bg-violet-100 rounded-xl flex items-center justify-center mx-auto mb-3">
                                <svg class="w-6 h-6 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                                </svg>
                            </div>
                            <div class="font-bold text-slate-900 mb-1">Sınıflandırma</div>
                            <div class="text-xs text-slate-500">Kategorik hedef değişken (evet/hayır, sınıf 0/1/2)</div>
                        </div>
                    </label>

                    <label class="relative cursor-pointer">
                        <input type="radio" name="problem_type_radio" value="regression" x-model="problemType" class="sr-only">
                        <div class="p-5 rounded-xl border-2 transition-all text-center"
                             :class="problemType === 'regression' ? 'border-green-500 bg-green-50' : 'border-slate-200 bg-white hover:border-slate-300'">
                            <div class="w-12 h-12 bg-green-100 rounded-xl flex items-center justify-center mx-auto mb-3">
                                <svg class="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"/>
                                </svg>
                            </div>
                            <div class="font-bold text-slate-900 mb-1">Regresyon</div>
                            <div class="text-xs text-slate-500">Sayısal hedef değişken (fiyat, sıcaklık, süre)</div>
                        </div>
                    </label>
                </div>

                <div class="flex items-center justify-between mt-5">
                    <button type="button" @click="prevStep()" class="btn-secondary">
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/>
                        </svg>
                        Geri
                    </button>
                    <button type="button" @click="nextStep()" class="btn-primary">
                        Devam Et
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                        </svg>
                    </button>
                </div>
            </div>

            {{-- STEP 3: Data source --}}
            <div x-show="currentStep === 3" class="card p-6">
                <div class="flex items-center gap-3 mb-5">
                    <div class="w-9 h-9 bg-violet-100 rounded-xl flex items-center justify-center">
                        <span class="text-violet-700 font-bold text-sm">3</span>
                    </div>
                    <div>
                        <h2 class="font-semibold text-slate-900">Veri Seti Kaynağı Seçimi</h2>
                        <p class="text-xs text-slate-500 mt-0.5">Veri kaynağını belirleyin</p>
                    </div>
                </div>

                {{-- Source options --}}
                <div class="grid grid-cols-2 gap-4 mb-5">
                    <label class="cursor-pointer">
                        <input type="radio" name="source_type" value="agent" x-model="sourceType" class="sr-only">
                        <div class="p-4 rounded-xl border-2 transition-all"
                             :class="sourceType === 'agent' ? 'border-purple-500 bg-purple-50' : 'border-slate-200 bg-white hover:border-slate-300'">
                            <div class="flex items-center gap-2 mb-2">
                                <div class="w-7 h-7 bg-purple-100 rounded-lg flex items-center justify-center">
                                    <div class="w-2.5 h-2.5 rounded-full bg-purple-500"></div>
                                </div>
                                <span class="text-sm font-semibold text-slate-900">Ajan Araştırması</span>
                            </div>
                            <p class="text-xs text-slate-500">Research Agent otomatik veri seti bulur</p>
                        </div>
                    </label>

                    <label class="cursor-pointer">
                        <input type="radio" name="source_type" value="upload" x-model="sourceType" class="sr-only">
                        <div class="p-4 rounded-xl border-2 transition-all"
                             :class="sourceType === 'upload' ? 'border-violet-500 bg-violet-50' : 'border-slate-200 bg-white hover:border-slate-300'">
                            <div class="flex items-center gap-2 mb-2">
                                <div class="w-7 h-7 bg-violet-100 rounded-lg flex items-center justify-center">
                                    <svg class="w-3.5 h-3.5 text-violet-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>
                                    </svg>
                                </div>
                                <span class="text-sm font-semibold text-slate-900">Yeni Dosya Yükleme</span>
                            </div>
                            <p class="text-xs text-slate-500">CSV dosyası sürükle & bırak veya seç</p>
                        </div>
                    </label>
                </div>

                {{-- File upload drop zone --}}
                <div x-show="sourceType === 'upload'">
                    <div
                        class="border-2 border-dashed rounded-xl p-8 text-center transition-colors cursor-pointer"
                        :class="dragging ? 'border-violet-400 bg-violet-50' : 'border-slate-200 hover:border-slate-300 bg-slate-50'"
                        @dragover.prevent="dragging = true"
                        @dragleave.prevent="dragging = false"
                        @drop.prevent="dragging = false; const f = $event.dataTransfer.files[0]; if(f){ fileName = f.name; $refs.fileInput.files = $event.dataTransfer.files; }"
                        @click="$refs.fileInput.click()">
                        <input type="file" name="file" accept=".csv,.txt" x-ref="fileInput" class="hidden"
                               @change="fileName = $event.target.files[0]?.name">
                        <div x-show="!fileName">
                            <svg class="w-10 h-10 text-slate-300 mx-auto mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>
                            </svg>
                            <p class="text-sm text-slate-500 mb-1">CSV dosyasını buraya sürükleyin veya <span class="text-violet-600 font-semibold">dosya seçin</span></p>
                            <p class="text-xs text-slate-400">Maksimum 50 MB, .csv veya .txt formatı</p>
                        </div>
                        <div x-show="fileName" class="flex items-center justify-center gap-2">
                            <svg class="w-5 h-5 text-green-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                            </svg>
                            <span class="text-sm font-semibold text-slate-900" x-text="fileName"></span>
                            <button type="button" @click.stop="fileName = null; $refs.fileInput.value = ''" class="text-slate-400 hover:text-slate-600 ml-1">
                                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
                                </svg>
                            </button>
                        </div>
                    </div>
                    @error('file')
                    <p class="mt-1.5 text-xs text-red-600">{{ $message }}</p>
                    @enderror
                </div>

                {{-- Previous datasets --}}
                @if(count($datasets) > 0)
                <div class="mt-5">
                    <div class="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">Önceki Veri Setleri</div>
                    <div class="space-y-2">
                        @foreach(array_slice($datasets, 0, 5) as $ds)
                        <div class="flex items-center justify-between p-3 bg-slate-50 rounded-xl border border-slate-100 hover:bg-slate-100 transition-colors">
                            <div>
                                <span class="text-sm font-medium text-slate-900">{{ $ds['file_name'] ?? 'Veri seti' }}</span>
                                @if(isset($ds['row_count']))
                                <span class="text-xs text-slate-400 ml-2">{{ number_format($ds['row_count']) }} satır</span>
                                @endif
                            </div>
                            <div class="flex items-center gap-2">
                                @if(isset($ds['id']))
                                <a href="{{ route('datasets.profile', $ds['id']) }}" class="text-xs text-violet-600 hover:text-violet-700 font-medium">Profil</a>
                                @endif
                            </div>
                        </div>
                        @endforeach
                    </div>
                </div>
                @endif

                <div class="flex items-center justify-between mt-5">
                    <button type="button" @click="prevStep()" class="btn-secondary">
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/>
                        </svg>
                        Geri
                    </button>
                    <button type="button" @click="nextStep()" class="btn-primary">
                        Devam Et
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                        </svg>
                    </button>
                </div>
            </div>

            {{-- STEP 4: Target column --}}
            <div x-show="currentStep === 4" class="card p-6">
                <div class="flex items-center gap-3 mb-5">
                    <div class="w-9 h-9 bg-violet-100 rounded-xl flex items-center justify-center">
                        <span class="text-violet-700 font-bold text-sm">4</span>
                    </div>
                    <div>
                        <h2 class="font-semibold text-slate-900">Hedef Değişken (Target Column)</h2>
                        <p class="text-xs text-slate-500 mt-0.5">Tahmin edilecek sütun adını girin</p>
                    </div>
                </div>

                <div>
                    <label for="target" class="block text-sm font-semibold text-slate-700 mb-1.5">Hedef Sütun Adı <span class="text-red-500">*</span></label>
                    <input type="text" id="target" name="target" required
                        x-model="targetColumn"
                        class="w-full px-4 py-3 rounded-xl border border-slate-200 text-sm text-slate-900 placeholder-slate-400 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-violet-500 focus:bg-white transition-colors @error('target') border-red-400 @enderror"
                        placeholder="Örn: target, label, price, survived, churn">
                    <p class="mt-1.5 text-xs text-slate-500">Büyük/küçük harf duyarlı — CSV'deki sütun adıyla tam eşleşmeli</p>
                    @error('target')
                    <p class="mt-1.5 text-xs text-red-600">{{ $message }}</p>
                    @enderror
                </div>

                <div class="flex items-center justify-between mt-5">
                    <button type="button" @click="prevStep()" class="btn-secondary">
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/>
                        </svg>
                        Geri
                    </button>
                    <button type="button" @click="isValid() && nextStep()" class="btn-primary"
                            :class="!targetColumn.trim() ? 'opacity-50 cursor-not-allowed' : ''">
                        Devam Et
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
                        </svg>
                    </button>
                </div>
            </div>

            {{-- STEP 5: Execution settings --}}
            <div x-show="currentStep === 5" class="card p-6">
                <div class="flex items-center gap-3 mb-5">
                    <div class="w-9 h-9 bg-violet-100 rounded-xl flex items-center justify-center">
                        <span class="text-violet-700 font-bold text-sm">5</span>
                    </div>
                    <div>
                        <h2 class="font-semibold text-slate-900">Yürütme & Bütçe Ayarları</h2>
                        <p class="text-xs text-slate-500 mt-0.5">Pipeline parametrelerini yapılandırın</p>
                    </div>
                </div>

                {{-- Experiment mode --}}
                <div class="mb-5">
                    <label class="block text-sm font-semibold text-slate-700 mb-3">Deney Modu</label>
                    <div class="grid grid-cols-2 gap-3">
                        @foreach([
                            ['A', 'Mod A', 'Referans — ön işlem yok, ham veri ile model', 'border-slate-200 hover:border-slate-300'],
                            ['B', 'Mod B', 'Kural tabanlı — sabit ön işlem adımları', 'border-slate-200 hover:border-slate-300'],
                            ['C', 'Mod C', 'LLM Ajanlı — tam ajanlar, bellek olmadan', 'border-slate-200 hover:border-slate-300'],
                            ['D', 'Mod D', 'LLM Ajanlı + Bellek — deneyim belleği aktif', 'border-slate-200 hover:border-slate-300'],
                        ] as [$val, $label, $desc, $baseClass])
                        <label class="relative cursor-pointer">
                            <input type="radio" name="experiment_mode_radio" value="{{ $val }}" x-model="experimentMode" class="sr-only">
                            <div class="p-3.5 rounded-xl border-2 transition-all"
                                 :class="experimentMode === '{{ $val }}' ?
                                     '{{ $val === 'A' ? 'border-slate-500 bg-slate-50' : ($val === 'B' ? 'border-violet-500 bg-violet-50' : ($val === 'C' ? 'border-purple-500 bg-purple-50' : 'border-green-500 bg-green-50')) }}' :
                                     '{{ $baseClass }} bg-white'">
                                <div class="flex items-center gap-2 mb-1.5">
                                    <div class="w-4 h-4 rounded-full border-2 flex items-center justify-center transition-colors"
                                         :class="experimentMode === '{{ $val }}' ? 'border-violet-500' : 'border-slate-300'">
                                        <div class="w-2 h-2 rounded-full bg-violet-500 transition-opacity"
                                             :class="experimentMode === '{{ $val }}' ? 'opacity-100' : 'opacity-0'"></div>
                                    </div>
                                    <span class="text-sm font-bold text-slate-900">{{ $label }}</span>
                                </div>
                                <p class="text-xs text-slate-500 leading-relaxed">{{ $desc }}</p>
                            </div>
                        </label>
                        @endforeach
                    </div>
                </div>

                {{-- Max attempts & random seed --}}
                <div class="grid grid-cols-2 gap-4 mb-5">
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1.5">Maksimum Deneme</label>
                        <select x-model="maxAttempts" name="max_attempts_select"
                            class="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-sm text-slate-900 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-violet-500 focus:bg-white">
                            @foreach([1,2,3,5,10] as $n)
                            <option value="{{ $n }}">{{ $n }} deneme</option>
                            @endforeach
                        </select>
                    </div>
                    <div>
                        <label class="block text-sm font-semibold text-slate-700 mb-1.5">Rastgele Tohum</label>
                        <input type="number" x-model="randomSeed" name="random_seed_input"
                            min="0" max="99999"
                            class="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-sm text-slate-900 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-violet-500 focus:bg-white">
                    </div>
                </div>

                {{-- Checkboxes --}}
                <div class="space-y-3 mb-5">
                    <label class="flex items-center gap-3 cursor-pointer p-3 rounded-xl hover:bg-slate-50 transition-colors">
                        <input type="checkbox" name="monitor_split" x-model="monitorSplit"
                               class="w-4 h-4 rounded border-slate-300 text-violet-600 focus:ring-violet-500">
                        <div>
                            <div class="text-sm font-medium text-slate-900">Ayırma Doğruluğu İzle</div>
                            <div class="text-xs text-slate-500">Train/validation ayrımı doğruluğunu takip et</div>
                        </div>
                    </label>
                    <label class="flex items-center gap-3 cursor-pointer p-3 rounded-xl hover:bg-slate-50 transition-colors">
                        <input type="checkbox" name="deterministic_split" x-model="deterministicSplit"
                               class="w-4 h-4 rounded border-slate-300 text-violet-600 focus:ring-violet-500">
                        <div>
                            <div class="text-sm font-medium text-slate-900">Deterministic Ayırma Ekle</div>
                            <div class="text-xs text-slate-500">Yeniden üretilebilirlik için sabit tohum kullan</div>
                        </div>
                    </label>
                </div>

                <div class="flex items-center justify-between">
                    <button type="button" @click="prevStep()" class="btn-secondary">
                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7"/>
                        </svg>
                        Geri
                    </button>
                    {{-- Submit is in right sidebar --}}
                    <span class="text-xs text-slate-400">Sağ panelden analizi başlatın</span>
                </div>
            </div>
        </form>
    </div>

    {{-- RIGHT: Config panel --}}
    <div class="lg:col-span-1">
        <div class="card p-5 sticky top-24">
            <h3 class="font-semibold text-slate-900 mb-4 text-sm">Analiz Yapılandırma</h3>

            <div class="space-y-3 mb-5">
                <div class="flex items-center justify-between py-2 border-b border-slate-100">
                    <span class="text-xs text-slate-500">Deney Modu</span>
                    <span class="text-xs font-bold px-2 py-0.5 rounded"
                          :class="{
                              'bg-slate-100 text-slate-700': experimentMode === 'A',
                              'bg-violet-100 text-violet-700': experimentMode === 'B',
                              'bg-purple-100 text-purple-700': experimentMode === 'C',
                              'bg-green-100 text-green-700': experimentMode === 'D'
                          }"
                          x-text="'Mod ' + experimentMode"></span>
                </div>
                <div class="flex items-center justify-between py-2 border-b border-slate-100">
                    <span class="text-xs text-slate-500">Problem Tipi</span>
                    <span class="text-xs font-semibold text-slate-900 capitalize" x-text="problemType === 'classification' ? 'Sınıflandırma' : 'Regresyon'"></span>
                </div>
                <div class="flex items-center justify-between py-2 border-b border-slate-100">
                    <span class="text-xs text-slate-500">Hedef Değişken</span>
                    <span class="text-xs font-mono font-semibold text-slate-900" x-text="targetColumn || '—'"></span>
                </div>
                <div class="flex items-center justify-between py-2 border-b border-slate-100">
                    <span class="text-xs text-slate-500">Veri Kaynağı</span>
                    <span class="text-xs font-semibold text-slate-900" x-text="fileName ? fileName : (sourceType === 'agent' ? 'Ajan Araştırması' : 'Yükleme Bekleniyor')"></span>
                </div>
                <div class="flex items-center justify-between py-2 border-b border-slate-100">
                    <span class="text-xs text-slate-500">Max Deneme</span>
                    <span class="text-xs font-semibold text-slate-900" x-text="maxAttempts"></span>
                </div>
                <div class="flex items-center justify-between py-2">
                    <span class="text-xs text-slate-500">Rastgele Tohum</span>
                    <span class="text-xs font-mono font-semibold text-slate-900" x-text="randomSeed"></span>
                </div>
            </div>

            {{-- Agent pipeline visualization --}}
            <div class="bg-slate-50 rounded-xl p-3 mb-5">
                <div class="text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-2.5">Ajan Pipeline</div>
                <div class="space-y-1.5">
                    @foreach([
                        ['bg-violet-500', 'Research Agent'],
                        ['bg-purple-500', 'Preprocessing Agent'],
                        ['bg-green-500', 'Evaluation Agent'],
                    ] as [$color, $name])
                    <div class="flex items-center gap-2">
                        <div class="w-2 h-2 rounded-full {{ $color }} flex-shrink-0"></div>
                        <span class="text-xs text-slate-600">{{ $name }}</span>
                    </div>
                    @if(!$loop->last)
                    <div class="ml-1 w-px h-2 bg-slate-300 ml-[3px]"></div>
                    @endif
                    @endforeach
                </div>
            </div>

            {{-- Start button --}}
            <button type="submit" form="analysisForm"
                    :disabled="!targetColumn.trim()"
                    :class="!targetColumn.trim() ? 'opacity-50 cursor-not-allowed' : ''"
                    class="w-full btn-primary justify-center py-3">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
                </svg>
                Analizi Başlat
            </button>

            <a href="{{ route('dashboard') }}" class="btn-secondary w-full justify-center mt-2">
                İptal
            </a>

            <p class="text-[10px] text-slate-400 text-center mt-3 leading-relaxed">
                Deterministik seed=42 ile çalışır. Fırat Üniversitesi ADI projesi akademik standartları.
            </p>
        </div>
    </div>
</div>

@endsection
