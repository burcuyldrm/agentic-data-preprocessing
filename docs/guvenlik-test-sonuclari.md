# Güvenlik Test Sonuçları

**Tarih:** 2026-12-24 (ilk sürüm: 2026-12-23)
**Kapsam:** NFR-04 (#15), FR-01'in 401 kriteri (#3), NFR-01'in API hata biçimi (#12)
**Ortam:** Python 3.12, `requirements.txt` sürümleri, macOS

## 1. Statik analiz — Bandit 1.9.4

Komut: `bandit -r src scripts`. Son kod, 11.200 satır:

| Önem | Bulgu |
|---|---|
| Yüksek | 0 |
| Orta | 11 |
| Düşük | 6 |

Hiçbir bulgu `#nosec` ile gizlenmemiştir.

| Kural | Konum | Önem | Değerlendirme |
|---|---|---|---|
| B608 | `src/api/routers/datasets.py:90` | Orta | Yanlış pozitif. Araya eklenen parçalar kodda sabittir; değerler `?` ile bağlanır. |
| B608 | `src/api/routers/memory_router.py:180, 397` | Orta | Yanlış pozitif. `WHERE` parçaları kodda sabittir, sıralama `_SAFE_SORT` sözlüğünden seçilir. |
| B608 | `src/api/routers/runs.py:188, 339, 523, 538` | Orta | Yanlış pozitif. Sorgu parçaları, lisans sütunları ve `_filters()` koşulları kodda sabittir; değerler `?` ile bağlanır. |
| B608 | `src/datasets/access.py:78`; `src/experience_memory/retrieval.py:281` | Orta | Yanlış pozitif. Yalnızca modül sabitleri eklenir. |
| B608 | `src/workflow/events.py:81, 102` | Orta | Yanlış pozitif. Sütun adları kodda yazılı anahtar sözcüklerdir; istekten gelmez. |
| B105 | `src/core/config.py:16` | Düşük | Gerçek sır değil, "ayarlanmadı" işaretidir. Üretimde bu değerle uygulama başlamaz (bölüm 3). |
| B311 | `src/llm_client.py:806` | Düşük | Kabul edildi. Rastgelelik yalnızca yeniden deneme beklemesini yaymak içindir, güvenlik amacı yoktur. |
| B110 | `src/orchestration/runner.py:1287, 1291`; `src/workflow/events.py:37, 109` | Düşük | Kabul edildi. Bağlantı kapatma, hata durumunu kaydetme ve olay verisini dönüştürme yollarıdır; ikincil hata asıl işlemi kesmesin diye yutulur. |

## 2. Bağımlılık taraması

| Araç | Önce | Şimdi |
|---|---|---|
| `pip-audit -r requirements.txt` (2.10.1) | 4 pakette bulgu | **Bilinen açık yok** |
| `pip-audit -r requirements-experiments.txt` | — | **1 bulgu:** pillow 13.0.0, CVE-2026-137940 (aşağıda) |
| `composer audit` | 9 pakette 36 uyarı | **0** |
| `npm audit` | — | **0** |

**Kalan bulgu:** pillow yalnızca deney ortamında (matplotlib ile) kurulur, backend imajında yoktur. Açık, hazırlanmış bir TIFF üzerinde `ImageMath` bölmesi yapan uygulamayı çökertir; projede `ImageMath` kullanılmaz. 24 Aralık 2026'da düzeltilmiş sürüm yoktu; çıktığında yükseltilmelidir.

Yükseltilen Python paketleri:

| Paket | Önce | Şimdi |
|---|---|---|
| fastapi | 0.115.6 | 0.168.4 |
| starlette | 0.41.3 | 1.11.2 |
| python-multipart | 0.0.20 | 0.0.37 |
| PyJWT | 2.8.0 | 2.15.1 |
| python-dotenv | 1.0.1 | 1.2.4 |

PHP tarafında Laravel, Guzzle, Symfony ve CommonMark dahil paketler yükseltildi (`frontend/composer.lock`). `composer.json` PHP kısıtı `^8.4.1` oldu.

Yükseltilmiş sürümlerle son test koşusu: backend 1189, frontend 85 test geçti, başarısız yok (24 Aralık 2026).

## 3. Uygulanan denetimler

| Denetim | Önce | Sonra | Test |
|---|---|---|---|
| Kullanıcı izolasyonu | Yüklenen CSV'ler tüm kullanıcılara açıktı | Yalnızca erişim kaydı olan kullanıcı; diğerlerine 404 | `test_dataset_isolation.py` |
| Tokensız istek | 403, `WWW-Authenticate` yok | 401 + `WWW-Authenticate: Bearer` (süresi dolan token 403) | `test_auth.py` |
| İstek sınırlama | Yoktu | Kullanıcı, IP ve e-posta+IP kovaları; 429 + `Retry-After` | `test_security_hardening.py` |
| Üretim anahtarı | Varsayılan anahtarla başlıyordu | `APP_ENV=production` iken zayıf anahtarla başlamaz | `test_production_refuses_weak_secret` |
| Hata biçimi | Yalnızca `detail` | `status_code` + `message` + `detail`; yakalanmayan hatada ayrıntısız 500 ve log | `test_error_format_is_consistent`, `test_unhandled_exception_returns_safe_500_and_logs` |
| 422 yanıtında parola | Girilen parola yanıta yansıyordu | `input` alanı çıkarıldı | `test_validation_error_does_not_echo_password` |
| 72 baytı aşan parola | 500 | Kayıtta 422, girişte 401 | `test_password_over_72_bytes_is_rejected_cleanly` |
| Profil sızıntısı | Aynı içeriği yükleyen kullanıcı, ilk kullanıcının profilini ve hedef sütununu görebiliyordu | Profil yalnızca kullanıcının kendi son analizinden üretilir; yoksa 404 | `test_profile_is_scoped_to_own_analysis` |
| Hata metinleri | Ham istisna metni ve sunucu yolu istemciye gidebiliyordu | Genel ileti; ayrıntı yalnızca günlükte | `test_attempt_errors_are_not_leaked`, `test_server_path_is_not_exposed` |
| Sınır dışı parametreler | Çok büyük tam sayılar sunucu hatası verebiliyordu | 422 | `test_oversized_integers_are_client_errors` |
| Arayüzdeki istek sınırı anahtarı | Alan adı + IP; bütün kullanıcılar ve uçlar aynı sayacı paylaşıyordu | Kullanıcı ve uç başına ayrı sayaç; giriş ve kayıtta IP başına 60, e-posta + IP başına 10/dk | `RateLimitTest.php` |
| Veri seti adında XSS | Kötü niyetli ad arayüzde çalıştırılabiliyordu | Çıktı kaçışlanır | `test_malicious_dataset_name_is_escaped`; tarayıcıda 11/11 |
| Eşzamanlı ilk açılış | `duplicate column name` hatası | Migration yazma kilidi altında | `test_concurrent_first_open_does_not_race_migrations` |

Ayrıca izlenen dosyalarda `sk-…`, `AIza…`, `ghp_…` ve özel anahtar kalıpları arandı; eşleşme bulunmadı. `.env`, `frontend/.env`, `*.db`, `data/uploads/` ve `data/research/` git tarafından yok sayılır.

### LLM sağlayıcı hataları

Önceden bütün Gemini sunucu hataları 503 diye etiketleniyor, 400 ve 404 gereksiz yere yineleniyor, SDK'nın zaman aşımı ve bağlantı hataları ise hiç yinelenmiyordu. Şimdi:

| Hata | Davranış |
|---|---|
| 400, 404 ve diğer istek hataları | Yinelenmez |
| 401, 403 | Yapılandırma hatası; yedek istemciye geçilmez |
| 408, 429, 5xx, zaman aşımı, bağlantı | Artan beklemeyle yinelenir (`LLM_MAX_RETRIES`), `Retry-After` okunur |

Günlüğe ve kayda gerçek hata kodu yazılır. Her girişim çağrı bütçesinden düşülür.

### Çalışan sistemde denetim

Docker'daki son kodla (`eacd2b2`) tarayıcı üzerinden kullanıcı izolasyonu 28/28, XSS 11/11, istek sınırı 5/5 ve ortak sınır 2/2 denetim geçti. Kapsayıcılar root olmayan kullanıcıyla (uid 10001) çalışır; imajlarda `.env` veya anahtar bulunmadı.

## 4. Bilinen sınırlılıklar

- İstek sayaçları süreç içidir: birden çok uvicorn işçisinde sınır işçi başına uygulanır, yeniden başlatmada sıfırlanır.
- Frontend tüm girişleri tek IP'den ilettiği için `RATE_LIMIT_AUTH_IP_PER_MINUTE` bütün web kullanıcılarının ortak kotasıdır. Aynı nedenle bir hesaba yapılan başarısız denemeler o hesabın girişini en fazla bir dakika engelleyebilir.
- Geçiş öncesinde başkasının yüklemesi üzerinde analiz çalıştırmış kullanıcı, erişimini korur.
- Sızma testi yapılmadı. Denetimler otomatik testlerle ve kod incelemesiyle sınırlıdır.
- Kayıt ucu, kayıtlı e-posta için 409 döndürür (FR-01 gereği); hesap varlığı buradan anlaşılabilir.

## 5. Tarihçe

Aşağıdaki sonuçlar birleştirme ve yükseltme **öncesine** aittir; satır numaraları o günkü koda göredir.

### Bandit, son düzeltmelerden önce

10.864 satırda yüksek 0, orta 10, düşük 5. Sonradan eklenen iki bulgu: lisans sorgusu (B608) ve yeniden deneme beklemesi (B311).

### Bandit, birleştirme öncesi

Komut: `bandit -r src scripts`

```
Code scanned:
	Total lines of code: 9856
	Total lines skipped (#nosec): 0
Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 6
		Medium: 9
		High: 0
Files skipped (0):
```

Yüksek önem dereceli bulgu yoktur. Hiçbir bulgu `#nosec` ile gizlenmemiştir.

| Kural | Konum | Önem | Değerlendirme |
|---|---|---|---|
| B310 | `src/agents/uci_provider.py:61` | Orta | Yanlış pozitif. URL sabit `https://archive.ics.uci.edu` adresidir; kullanıcı girdisi yalnızca `urlencode` ile sorgu parametresine girer. |
| B608 | `src/api/routers/datasets.py:88` | Orta | Yanlış pozitif. Araya eklenen parçalar `src/datasets/access.py` içindeki sabitlerdir; değerler `?` ile bağlanır. |
| B608 | `src/api/routers/memory_router.py:179, 396` | Orta | Yanlış pozitif. `WHERE` parçaları kodda sabittir, sıralama `_SAFE_SORT` sözlüğünden seçilir. |
| B608 | `src/datasets/access.py:78` | Orta | Yanlış pozitif. Yalnızca modül sabitleri eklenir. |
| B608 | `src/api/routers/runs.py:459, 473` | Orta | Yanlış pozitif. `_filters()` sabit koşullar üretir, değerler `?` ile bağlanır. |
| B608 | `src/workflow/events.py:81, 102` | Orta | Yanlış pozitif. Sütun adları kodda yazılı anahtar sözcüklerdir; istekten gelmez. |
| B105 | `src/core/config.py:16` | Düşük | Gerçek sır değil, "ayarlanmadı" işaretidir. Üretimde bu değerle uygulama başlamaz (bölüm 3). |
| B110 | `src/orchestration/runner.py:1187, 1191`; `src/workflow/events.py:37, 109`; `src/workflow/runner.py:259` | Düşük | Kabul edildi. Temizlik ve hata bildirimi yollarıdır; asıl hata öncesinde loglanır. |

### pip-audit, yükseltme öncesi

Komut: `pip-audit -r requirements.txt`. O sırada bulgu vardı; bölüm 2'deki yükseltmelerle giderildi.

| Paket | Sürüm | Benzersiz bulgu | Düzelten sürüm | Bu projeye etkisi |
|---|---|---|---|---|
| python-multipart | 0.0.20 | 6 | ≥ 0.0.31 | **Etkili.** Form ayrıştırıcıda hizmet dışı bırakma (CVE-2026-40347, CVE-2026-42561). Yükleme uçları bu ayrıştırıcıyı kullanır. |
| starlette | 0.41.3 (FastAPI 0.115.6 ile gelir) | 7 | ≥ 1.3.1 | **Kısmen etkili.** Büyük dosya yüklemede olay döngüsünün bloke olması (CVE-2025-54121) ve form sınırlarının yok sayılması (CVE-2026-54283). Host başlığı sorununa (CVE-2026-48710) karşı istek sınırlama `scope["path"]` kullanır. `StaticFiles`, `FileResponse` ve `HTTPEndpoint` kullanılmaz. |
| PyJWT | 2.8.0 | 15 | ≥ 2.15.0 | **Düşük.** Bulguların çoğu JWKS, asimetrik anahtar veya ayrık imza kullanımına bağlıdır; proje yalnızca sabit HS256 ve metin anahtar kullanır. |
| python-dotenv | 1.0.1 | 1 | ≥ 1.2.2 | **Yok.** `set_key`/`unset_key` kullanılmaz. |

Yükseltme denemesi: ortak ortam değiştirilmeden, ayrı bir dizinde FastAPI 0.168.4, Starlette 1.11.2, python-multipart 0.0.37, PyJWT 2.15.1 ve python-dotenv 1.2.4 ile `tests/integration/api` ve `tests/integration/llm` çalıştırıldı: **128 passed**. Bu beş sürümün taraması: `No known vulnerabilities found`. Testlerin geri kalanı bu sürümlerle çalıştırılmadı.
