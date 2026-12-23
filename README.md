# Agentic Data Preprocessing

**Deneyim Belleği ve Özdenetim Mekanizmalarına Sahip Çok Ajanlı Otonom Veri Analizi ve Ön İşleme Sistemi**

Sistem, bir analiz problemine uygun açık veri setini bulur (veya yüklenen CSV'yi alır), veriyi profiller, önceden tanımlı ön işleme stratejilerini çapraz doğrulamayla dener ve sonucu raporlar. Web arayüzü Laravel, API FastAPI, deney ve bellek kayıtları SQLite üzerindedir.

## Proje durumu (24 Aralık 2026)

| Konu | Durum |
|---|---|
| Uçtan uca akış (arama veya yükleme → analiz → rapor) | Çalışıyor; Docker üzerinde gerçek Laravel + FastAPI ile sınandı ([QA-02](docs/gereksinim-izlenebilirlik.md#uçtan-uca-testler-qa-02)) |
| A/B/C/D deneyi, `rule_based` kolu (**LLM değildir**) | 200/200 koşu tamamlandı; **H1 ve H2 desteklenmedi** ([sonuçlar](docs/deneyler/sonuclar.md)). Hata düzeltmesinden sonraki [v2 koşusu](docs/deneyler/sonuclar_rule_based_v2.md) kararı değiştirmedi |
| Gerçek LLM (Gemini) | 200/200 koşu, 373 çağrı, yaklaşık 0,17 USD; **H1 ve H2 bu kolda da desteklenmedi** ([sonuçlar](docs/deneyler/sonuclar_gemini.md), [yorum](docs/deneyler/yorum_gemini.md)) |
| Yük testi (NFR-03) | 50.000 satır 18,5 sn; 20 kullanıcıda 5.611 istek, 0 hata, p95 370 ms ([ölçüm](docs/yuk-testi-sonuclari.md)) |
| CI (GitHub Actions) | Backend, frontend ve Docker işleri geçti |
| Demo videosu, final sunumu, internette canlı ortam | Yok |

Gereksinim bazında kanıtlar: [gereksinim izlenebilirliği](docs/gereksinim-izlenebilirlik.md).

## Araştırma sorusu

Performans geri bildirimi ve deneyim belleği, sabit bir deneme bütçesi altında model başarısını artırır mı, gereken deneme sayısını azaltır mı?

| Yöntem | Açıklama |
|---|---|
| A – Sabit ön işleme | Ortanca / en sık değer, one-hot, standart ölçekleme; tek deneme |
| B – Tek aşamalı seçim | Veri profiline göre kuralla tek strateji; yeniden deneme yok |
| C – Geri bildirimli seçim | Çapraz doğrulama geri bildirimiyle en fazla 5 strateji |
| D – Bellek destekli seçim | C ile aynı bütçe; benzer veri setlerindeki deneyimler önce denenir |

- **H1:** C, birincil ölçütte A'dan ve B'den daha başarılıdır.
- **H2:** D, aynı bütçeyle C'ye benzer veya daha yüksek başarıya daha az denemeyle ulaşır.

Veri setleri, tohumlar, ölçütler ve karar kuralları [deney protokolündedir](docs/deneyler/protokol.md). Hipotezlerin neden desteklenmediği [keşifsel tanı analizinde](docs/deneyler/tani_h1_h2.md) incelenir.

## Mimari

```mermaid
flowchart TD
    U[Kullanıcı] --> L[Laravel arayüzü]
    L -->|HTTP + JWT| F[FastAPI]
    F --> O[Deterministik orkestratör]
    O --> R[Research Agent<br/>OpenML / UCI]
    O --> A[Analysis & Preprocessing Agent<br/>profil ve uygulanabilirlik]
    O --> E[Evaluation & Self-Correction Agent<br/>CV geri bildirimi]
    E -->|yeni strateji, en fazla 5 deneme| O
    O <--> M[(SQLite<br/>deney kayıtları ve bellek)]
```

LLM yalnızca karar desteği verir: ürettiği kod çalıştırılmaz, ham veri ona gönderilmez. Dönüşümler, model eğitimi ve metrikler sabit Python araçlarıyla hesaplanır. Ayrıntılar: [mimari](docs/mimari.md).

## Kurulum

### Docker (önerilen)

Docker Compose 2.24 veya üzeri gerekir.

```bash
git clone https://github.com/burcuyldrm/agentic-data-preprocessing.git
cd agentic-data-preprocessing
docker compose up --build
```

Arayüz <http://localhost:8090>, API belgeleri <http://localhost:8000/docs> adresindedir. Portlar, kalıcı veriler ve sorun giderme: [Docker ile kurulum](docs/docker-kurulum.md).

### Yerel

Gerekenler: Python 3.12, **PHP ≥ 8.4.1**, Composer 2, Node.js 20.19+ veya 22.12+. Docker ve CI PHP 8.4 kullanır, bu yüzden Docker kurulumunda ayrıca PHP gerekmez.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn src.api.main:app --port 8000
```

Arayüz ayrı bir terminalde kurulur. Adımların tamamı: [kurulum kılavuzu](docs/kurulum.md). Depoyu güncelledikten sonra bağımlılıkları da [yenileyin](docs/kurulum.md#4-güncelleme).

## Ortam değişkenleri

Uygulama hiçbir değişken ayarlanmadan, ücretli çağrı yapmadan çalışır. Tam liste ve açıklamalar [`.env.example`](.env.example) dosyasındadır. En sık gerekenler:

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `APP_ENV` | `development` | `production` iken zayıf `SECRET_KEY` ile uygulama başlamaz |
| `SECRET_KEY` | — | JWT imzalama anahtarı; üretimde en az 32 karakter |
| `DB_PATH` | `agentic_preprocessing.db` | SQLite dosyası |
| `MAX_CONCURRENT_JOBS` | `2` | Aynı anda çalışan arka plan analizi |
| `WORKFLOW_DEADLINE_SECONDS` | `900` | Bir iş akışının süre sınırı |
| `LLM_PROVIDER` | `stub` | `stub`, `rule_based`, `openai` veya `gemini` |
| `LLM_API_KEY` | — | `openai` ve `gemini` için zorunlu |
| `LLM_MODEL` | Sağlayıcıya göre | OpenAI için `gpt-4o-mini`, Gemini için `models/gemini-3.5-flash` |
| `LLM_MAX_RETRIES` | `2` | Geçici sağlayıcı hatalarında yeniden deneme. Gemini için `4` önerilir; `0` iken tek bir 503 analizi başarısız kılabilir |
| `LLM_FALLBACK_ENABLED` | `true` | Yeniden denemeler tükenince kural tabanlı istemciye geçer |

### Strateji kaynakları

| Sağlayıcı | Ne yapar? | LLM mi? |
|---|---|---|
| `stub` | Altı sabit adayı sırayla önerir; geri bildirimi kullanmaz, özdenetim değildir | Hayır |
| `rule_based` | Profil ve CV geri bildirimiyle her adımda bir ayarı değiştirir (`rule_based_feedback`) | Hayır |
| `openai`, `gemini` | Gerçek sağlayıcıyı çağırır, **ücretli olabilir** | Evet |

Arayüzdeki "Deterministik" seçeneği, `.env` ne olursa olsun `rule_based` politikasını kullanır. Mod A ve B strateji için hiçbir zaman LLM çağırmaz. LLM ile veri seti araması yalnızca `gemini` sağlayıcısında vardır.

### Çağrı bütçesi

Bir çalıştırma en fazla 15 gerçek sağlayıcı isteği yapar. Araştırma aşamasının istekleri (yeniden denemeler dahil en fazla 4) bu bütçeden düşülür. Bütçe biterse döngü `llm_call_limit_reached` ile sonlanır. "Tümü" (`ALL`) seçeneğinde sınır iş için değil, her mod için ayrı uygulanır.

## Test

```bash
# Backend (ağ gerektiren testler hariç)
pip install -r requirements-dev.txt -r requirements-experiments.txt
python -m pytest -q -m "not network"

# Arayüz
cd frontend
php artisan test
vendor/bin/pint --test
```

Son durum: backend 1189, frontend 85 test geçti, başarısız yok (24 Aralık 2026). Deney testleri `requirements-experiments.txt` olmadan başarısız olur; yalnızca uygulama testleri için `--ignore=tests/unit/experiments` ekleyin.

| Konum | İçerik |
|---|---|
| `tests/unit/` | Birim testleri |
| `tests/integration/` | API, orkestrasyon, bellek ve LLM entegrasyonu; dış servisler taklit edilir |
| `-m network` | OpenML/UCI'ye gerçekten bağlanan 5 test; elle çalıştırılır |
| `tests/e2e/` | Çalışan backend ve arayüzle [tarayıcı ve canlı API testleri](tests/e2e/README.md); normal koşuya dahil değildir |
| `tests/load/` | [Yük ve süre ölçümü](docs/yuk-testi-sonuclari.md) |
| `frontend/tests/` | Arayüz testleri; FastAPI taklit edilir |

`scripts/explore_*.py` dosyaları test değil, elle inceleme betikleridir. `scripts/live_smoke_gemini.py` gerçek Gemini kotası kullanır ve `--confirm` olmadan çalışmaz.

## Deneyler

```bash
pip install -r requirements-experiments.txt
python -m experiments.download_datasets      # veri setleri depoda yoktur; indirir ve SHA-256 doğrular
python -m experiments.run_grid --client rule_based
python -m experiments.analyze experiments/results/rule_based
```

Ayrıntılar: [deney koşucusu](experiments/README.md), [EDA ve ilk baseline defteri](notebooks/01_eda_ve_baseline.ipynb).

## Bilinen sınırlılıklar

- Backend **tek Uvicorn işçisiyle** çalışmalıdır. İş kuyruğu ve istek sayaçları süreç içindedir; yeniden başlatmada süren ve sıradaki işler `interrupted` olur, sayaçlar sıfırlanır.
- Yalnızca CSV: en fazla 50.000 satır ve 50 MB. XLSX, metin, görüntü ve derin öğrenme kapsam dışıdır.
- Modeller lojistik regresyon ve Ridge'dir; hiperparametre ayarı yapılmaz.
- Kullanıcı izolasyonunun kalan açıkları [güvenlik belgesindedir](docs/guvenlik-test-sonuclari.md#4-bilinen-sınırlılıklar).

## Belgeler

| Belge | İçerik |
|---|---|
| [Kurulum](docs/kurulum.md) · [Docker](docs/docker-kurulum.md) | Sistemi çalıştırma |
| [Kullanıcı kılavuzu](docs/kullanici-kilavuzu.md) | Ekranlar ve sonuçların okunması |
| [Demo senaryosu](docs/demo-senaryosu.md) | 5 dakikalık gösterim akışı |
| [Mimari](docs/mimari.md) | Bileşenler, ajan iş akışı, veri akışı, ER diyagramı |
| [API](docs/api.md) | Uç noktalar, hata biçimi, örnekler |
| [Veritabanı](docs/database/README.md) · [Veri sözlüğü](docs/database/data-dictionary.md) | Şema ve alanlar |
| [Teknoloji yığını](docs/technology-stack.md) | Sürümler ve kararlar |
| [Deney protokolü](docs/deneyler/protokol.md) · [Sonuçlar (v1, birincil)](docs/deneyler/sonuclar.md) · [v2](docs/deneyler/sonuclar_rule_based_v2.md) · [Tanı](docs/deneyler/tani_h1_h2.md) | A/B/C/D karşılaştırması |
| [Güvenlik](docs/guvenlik-test-sonuclari.md) · [Yük testi](docs/yuk-testi-sonuclari.md) | Test kayıtları |
| [Gereksinim izlenebilirliği](docs/gereksinim-izlenebilirlik.md) | İP, FR ve NFR durumu |
| [Final rapor taslağı](docs/final-rapor-taslagi.md) · [Makale taslağı](docs/makale-taslagi.md) | Akademik teslim |
| [Tasarım diyagramları](docs/diagrams/README.md) · [Arayüz prototipi](docs/ui-ux/README.md) | Tasarım aşaması belgeleri |
| [Arayüz geliştirme](frontend/README.md) | Laravel uygulaması |

## Akademik bağlam

Bu proje, Yapay Zeka ve Veri Mühendisliği Tasarımı dersi kapsamında geliştirilmektedir.

Geliştirici: Burcu Yıldırım

## Lisans

Henüz bir açık kaynak lisansı seçilmemiştir. Lisans eklenene kadar bu repository için açık kaynak kullanım izni verilmiş sayılmaz. Herkese açık yayımlamadan önce uygun lisans belirlenecektir.
