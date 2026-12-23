# Güvenlik Test Sonuçları

**Tarih:** 2026-12-23
**Kapsam:** NFR-04 (#15), FR-01'in 401 kriteri (#3), NFR-01'in API hata biçimi (#12)
**Ortam:** Python 3.12, `requirements.txt` sürümleri, macOS

## 1. Statik analiz — Bandit 1.9.4

Komut: `bandit -r src scripts`. Birleştirilmiş güncel kod, 10.864 satır:

| Önem | Bulgu |
|---|---|
| Yüksek | 0 |
| Orta | 10 |
| Düşük | 5 |

Hiçbir bulgu `#nosec` ile gizlenmemiştir.

| Kural | Konum | Önem | Değerlendirme |
|---|---|---|---|
| B608 | `src/api/routers/datasets.py:88` | Orta | Yanlış pozitif. Araya eklenen parçalar `src/datasets/access.py` içindeki sabitlerdir; değerler `?` ile bağlanır. |
| B608 | `src/api/routers/memory_router.py:179, 396` | Orta | Yanlış pozitif. `WHERE` parçaları kodda sabittir, sıralama `_SAFE_SORT` sözlüğünden seçilir. |
| B608 | `src/api/routers/runs.py:186, 512, 527` | Orta | Yanlış pozitif. Sorgu parçaları ve `_filters()` koşulları kodda sabittir, değerler `?` ile bağlanır. |
| B608 | `src/datasets/access.py:78` | Orta | Yanlış pozitif. Yalnızca modül sabitleri eklenir. |
| B608 | `src/experience_memory/retrieval.py:281` | Orta | Yanlış pozitif. Yalnızca `src/datasets/access.py` sabitleri eklenir; değerler `?` ile bağlanır. |
| B608 | `src/workflow/events.py:81, 102` | Orta | Yanlış pozitif. Sütun adları kodda yazılı anahtar sözcüklerdir; istekten gelmez. |
| B105 | `src/core/config.py:16` | Düşük | Gerçek sır değil, "ayarlanmadı" işaretidir. Üretimde bu değerle uygulama başlamaz (bölüm 3). |
| B110 | `src/orchestration/runner.py:1282, 1286`; `src/workflow/events.py:37, 109` | Düşük | Kabul edildi. Bağlantı kapatma, hata durumunu kaydetme ve olay verisini dönüştürme yollarıdır; ikincil hata asıl işlemi kesmesin diye yutulur. |

## 2. Bağımlılık taraması — pip-audit 2.10.1

Komut: `pip-audit -r requirements.txt`. Yükseltmelerden sonra: **bilinen açık yok**.

| Paket | Önce | Şimdi |
|---|---|---|
| fastapi | 0.115.6 | 0.168.4 |
| starlette | 0.41.3 | 1.11.2 |
| python-multipart | 0.0.20 | 0.0.37 |
| PyJWT | 2.8.0 | 2.15.1 |
| python-dotenv | 1.0.1 | 1.2.4 |

Bu sürümlerle 957 uygulama testi, 43 deney altyapısı testi ve 73 frontend testi geçti (ağ gerektiren 5 test hariç). Frontend bağımlılıkları (`composer audit`, `npm audit`) bu belge kapsamında taranmadı.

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
| Eşzamanlı ilk açılış | `duplicate column name` hatası | Migration yazma kilidi altında | `test_concurrent_first_open_does_not_race_migrations` |

Ayrıca izlenen dosyalarda `sk-…`, `AIza…`, `ghp_…` ve özel anahtar kalıpları arandı; eşleşme bulunmadı. `.env`, `frontend/.env`, `*.db`, `data/uploads/` ve `data/research/` git tarafından yok sayılır.

## 4. Bilinen sınırlılıklar

- İstek sayaçları süreç içidir: birden çok uvicorn işçisinde sınır işçi başına uygulanır, yeniden başlatmada sıfırlanır.
- Frontend tüm girişleri tek IP'den ilettiği için `RATE_LIMIT_AUTH_IP_PER_MINUTE` bütün web kullanıcılarının ortak kotasıdır. Aynı nedenle bir hesaba yapılan başarısız denemeler o hesabın girişini en fazla bir dakika engelleyebilir.
- Aynı içeriği yükleyen kullanıcılar ortak `dataset_profiles` satırını paylaşır; ikinci kullanıcı ilk analizde seçilen hedef sütunu görebilir.
- Geçiş öncesinde başkasının yüklemesi üzerinde analiz çalıştırmış kullanıcı, erişimini korur.
- Kayıt ucu, kayıtlı e-posta için 409 döndürür (FR-01 gereği); hesap varlığı buradan anlaşılabilir.

## 5. Tarihçe

Aşağıdaki sonuçlar birleştirme ve yükseltme **öncesine** aittir; satır numaraları o günkü koda göredir.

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
