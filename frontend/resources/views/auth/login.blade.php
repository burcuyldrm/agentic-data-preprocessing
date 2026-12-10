<!DOCTYPE html>
<html lang="tr" class="h-full">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="csrf-token" content="{{ csrf_token() }}">
    <title>Giriş Yap — ADI Platform</title>
    @vite(['resources/css/app.css', 'resources/js/app.js'])
</head>
<body class="h-full bg-[#faf9ff] font-sans">

<div class="flex h-full min-h-screen">

    {{-- LEFT PANEL — light lavender info panel --}}
    <div class="hidden lg:flex lg:w-[55%] flex-col bg-gradient-to-br from-violet-50 via-white to-indigo-50 border-r border-violet-100 px-12 py-10 relative overflow-hidden">

        {{-- Decorative background circles --}}
        <div class="absolute top-0 right-0 w-96 h-96 bg-violet-100/50 rounded-full -translate-y-1/2 translate-x-1/3 blur-3xl pointer-events-none"></div>
        <div class="absolute bottom-0 left-0 w-72 h-72 bg-indigo-100/40 rounded-full translate-y-1/3 -translate-x-1/4 blur-3xl pointer-events-none"></div>

        <div class="relative z-10 flex flex-col h-full">

            {{-- Top bar --}}
            <div class="flex items-center justify-between mb-12">
                <div class="flex items-center gap-3">
                    <div class="w-9 h-9 bg-violet-600 rounded-xl flex items-center justify-center shadow-sm">
                        <svg class="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
                        </svg>
                    </div>
                    <div>
                        <div class="text-gray-900 font-bold text-sm">ADI</div>
                        <div class="text-gray-400 text-[10px] tracking-widest uppercase">Autonomous Data Intelligence</div>
                    </div>
                </div>
                <span class="text-gray-400 text-xs font-mono">Fırat Üniversitesi</span>
            </div>

            {{-- Hero --}}
            <div class="mb-10">
                <div class="flex items-center gap-3 mb-4">
                    <h1 class="text-4xl font-bold text-gray-900 leading-tight">Veri Analizi,<br>Yapay Zekâ ile</h1>
                </div>
                <p class="text-gray-500 text-base leading-relaxed max-w-lg">
                    Çok Ajanlı Demokratik Veri Analizi ve Ön İşleme Sistemi — Yapay Zekâ ve Veri Mühendisliği Tasarımı
                </p>
            </div>

            {{-- Research section --}}
            <div class="mb-8">
                <div class="flex items-center gap-2 mb-4">
                    <div class="w-1 h-4 bg-violet-500 rounded-full"></div>
                    <span class="text-violet-600 text-xs font-semibold uppercase tracking-widest">Çok Ajanlı Mimari</span>
                </div>

                {{-- Agent cards --}}
                <div class="space-y-3">
                    <div class="flex items-start gap-3 bg-white/80 rounded-xl p-3.5 border border-violet-100 shadow-sm">
                        <div class="w-8 h-8 bg-violet-100 rounded-lg flex items-center justify-center flex-shrink-0 mt-0.5">
                            <div class="w-3 h-3 rounded-full bg-violet-500"></div>
                        </div>
                        <div>
                            <div class="text-gray-800 text-sm font-semibold mb-0.5">Research Agent</div>
                            <div class="text-gray-500 text-xs leading-relaxed">Kaynak analiz, veri keşfi ve metadata toplama</div>
                        </div>
                    </div>

                    <div class="flex items-start gap-3 bg-white/80 rounded-xl p-3.5 border border-violet-100 shadow-sm">
                        <div class="w-8 h-8 bg-indigo-100 rounded-lg flex items-center justify-center flex-shrink-0 mt-0.5">
                            <div class="w-3 h-3 rounded-full bg-indigo-500"></div>
                        </div>
                        <div>
                            <div class="text-gray-800 text-sm font-semibold mb-0.5">Analysis & Preprocessing Agent</div>
                            <div class="text-gray-500 text-xs leading-relaxed">Veri kalitesini iyileştirme ve özellik mühendisliği</div>
                        </div>
                    </div>

                    <div class="flex items-start gap-3 bg-white/80 rounded-xl p-3.5 border border-violet-100 shadow-sm">
                        <div class="w-8 h-8 bg-green-100 rounded-lg flex items-center justify-center flex-shrink-0 mt-0.5">
                            <div class="w-3 h-3 rounded-full bg-green-500"></div>
                        </div>
                        <div>
                            <div class="text-gray-800 text-sm font-semibold mb-0.5">Evaluation & Self-Correction Agent</div>
                            <div class="text-gray-500 text-xs leading-relaxed">Erken durdurma ile özdenetim ve optimizasyon</div>
                        </div>
                    </div>
                </div>
            </div>

            {{-- Reproducibility badge --}}
            <div class="mb-6">
                <div class="flex items-center gap-2 mb-3">
                    <div class="w-1 h-4 bg-green-500 rounded-full"></div>
                    <span class="text-green-700 text-xs font-semibold uppercase tracking-widest">Yeniden Üretilebilir Hesaplama</span>
                </div>
                <p class="text-gray-500 text-sm leading-relaxed">
                    Deterministik orkestratör mimarisi ile A/B/C/D deney tasarımı ve tekrarlanabilir sonuçlar.
                </p>
            </div>

            {{-- Code snippet --}}
            <div class="mt-auto">
                <div class="bg-gray-900 rounded-xl p-4 border border-gray-800 font-mono text-xs leading-relaxed">
                    <div class="flex items-center gap-1.5 mb-3">
                        <div class="w-2.5 h-2.5 rounded-full bg-red-500/70"></div>
                        <div class="w-2.5 h-2.5 rounded-full bg-amber-500/70"></div>
                        <div class="w-2.5 h-2.5 rounded-full bg-green-500/70"></div>
                        <span class="text-gray-600 ml-2 text-[10px]">pipeline.py</span>
                    </div>
                    <div class="text-gray-500 mb-1"><span style="color:#546e7a"># ADI Deterministic Pipeline</span></div>
                    <div>
                        <span style="color:#82aaff">AutoPreprocessingPipeline</span>
                        <span class="text-gray-400">.</span>
                        <span style="color:#82aaff">fit_transform</span>
                        <span class="text-gray-400">(</span>
                    </div>
                    <div class="ml-4">
                        <span style="color:#f78c6c">dataset</span><span class="text-gray-400">=</span><span style="color:#c3e88d">X_train</span><span class="text-gray-400">,</span>
                    </div>
                    <div class="ml-4">
                        <span style="color:#f78c6c">target</span><span class="text-gray-400">=</span><span style="color:#c3e88d">"survived"</span><span class="text-gray-400">,</span>
                    </div>
                    <div class="ml-4">
                        <span style="color:#f78c6c">mode</span><span class="text-gray-400">=</span><span style="color:#c3e88d">"D"</span><span class="text-gray-400">,</span>
                    </div>
                    <div class="ml-4">
                        <span style="color:#f78c6c">seed</span><span class="text-gray-400">=</span><span style="color:#c3e88d">42</span>
                    </div>
                    <div><span class="text-gray-400">)</span></div>
                </div>
            </div>
        </div>
    </div>

    {{-- RIGHT PANEL — form --}}
    <div class="flex-1 bg-white flex items-center justify-center px-8 py-12">
        <div class="w-full max-w-sm">

            {{-- Tab switcher --}}
            <div class="flex border border-gray-200 rounded-xl p-1 mb-8 bg-gray-50">
                <a href="{{ route('login') }}"
                   class="flex-1 text-center py-2 px-4 rounded-lg text-sm font-semibold bg-white text-gray-900 shadow-sm transition-all">
                    Giriş Yap
                </a>
                <a href="{{ route('register') }}"
                   class="flex-1 text-center py-2 px-4 rounded-lg text-sm font-medium text-gray-500 hover:text-gray-700 transition-all">
                    Kayıt Ol
                </a>
            </div>

            <h2 class="text-2xl font-bold text-gray-900 mb-1.5">Araştırmacı Girişi</h2>
            <p class="text-sm text-gray-500 mb-8">Yapay Zekâ ve Veri Mühendisliği Tasarımı — kurumsal erişim.</p>

            @if(session('error'))
            <div class="mb-5 p-3.5 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2.5">
                <svg class="w-4 h-4 text-red-500 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                </svg>
                <p class="text-sm text-red-700">{{ session('error') }}</p>
            </div>
            @endif

            @if(!empty($devAutoLoginAvailable))
            <div class="mb-5 p-3.5 bg-amber-50 border border-amber-200 rounded-xl flex items-start gap-2.5">
                <svg class="w-4 h-4 text-amber-500 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"/><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
                </svg>
                <div class="flex-1">
                    <p class="text-xs font-semibold text-amber-700 mb-0.5">Geliştirici Modu Aktif</p>
                    <p class="text-xs text-amber-600">DEV_AUTO_LOGIN=true — bu sayfa yenileniyor, lütfen bekleyin...</p>
                </div>
            </div>
            <meta http-equiv="refresh" content="1">
            @endif

            <form method="POST" action="{{ route('login.post') }}" class="space-y-5">
                @csrf

                <div>
                    <label for="email" class="block text-sm font-semibold text-gray-800 mb-1.5">
                        Kurumsal / Akademik E-posta
                    </label>
                    <input type="email" id="email" name="email" value="{{ old('email') }}" required autofocus
                        class="w-full px-4 py-2.5 rounded-xl border border-gray-200 text-sm text-gray-900 placeholder-gray-400 bg-gray-50 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-violet-500 focus:bg-white transition-colors @error('email') border-red-400 @enderror"
                        placeholder="isim@firat.edu.tr">
                    @error('email')
                    <p class="mt-1.5 text-xs text-red-600">{{ $message }}</p>
                    @enderror
                </div>

                <div>
                    <label for="password" class="block text-sm font-semibold text-gray-800 mb-1.5">Parola</label>
                    <input type="password" id="password" name="password" required
                        class="w-full px-4 py-2.5 rounded-xl border border-gray-200 text-sm text-gray-900 placeholder-gray-400 bg-gray-50 focus:outline-none focus:ring-2 focus:ring-violet-500 focus:border-violet-500 focus:bg-white transition-colors @error('password') border-red-400 @enderror"
                        placeholder="••••••••">
                    @error('password')
                    <p class="mt-1.5 text-xs text-red-600">{{ $message }}</p>
                    @enderror
                </div>

                <div>
                    <label class="block text-sm font-semibold text-gray-800 mb-1.5">Lab / Kurum</label>
                    <div class="w-full px-4 py-2.5 rounded-xl border border-gray-200 text-sm text-gray-400 bg-gray-50">
                        Fırat Üniversitesi Araştırma Laboratuvarı
                    </div>
                </div>

                <button type="submit"
                    class="w-full bg-violet-600 hover:bg-violet-700 text-white font-semibold py-3 rounded-xl transition-colors text-sm shadow-sm">
                    Sisteme Giriş Yap
                </button>
            </form>

            <p class="text-center text-sm text-gray-500 mt-6">
                Hesabınız yok mu?
                <a href="{{ route('register') }}" class="text-violet-600 hover:text-violet-700 font-semibold">Kayıt Ol</a>
            </p>
        </div>
    </div>
</div>

</body>
</html>
