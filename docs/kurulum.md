# Kurulum Kılavuzu

İki yol vardır. Sistemi yalnızca kullanacaksanız Docker'ı seçin; kodu değiştirecekseniz yerel kurulum yapın.

## 1. Docker

```bash
docker compose up --build
```

Arayüz <http://localhost:8090> adresinde açılır. Gereksinimler, ayarlar, yedekleme ve sorun giderme: [Docker ile kurulum](docker-kurulum.md).

## 2. Yerel kurulum

### Gereksinimler

| Araç | Sürüm | Not |
|---|---|---|
| Python | 3.12 | Testlerin ve Docker imajının kullandığı sürüm |
| PHP | ≥ 8.4.1 | `composer.json` ve `composer.lock` bu sürümü zorunlu tutar |
| Composer | 2.x | |
| Node.js | 20.19+ veya 22.12+ | |

PHP eklentileri: `pdo_sqlite`, `mbstring`, `dom`, `curl`, `fileinfo`.

### Backend

Depo kökünde:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Son komutun çıktısını `.env` içindeki `SECRET_KEY=` satırına yazın, ardından:

```bash
uvicorn src.api.main:app --port 8000
```

Veritabanı ilk açılışta oluşur, ayrı bir migration komutu yoktur. Denetim:

```bash
curl http://localhost:8000/system/health
```

`--workers` ile işçi sayısını artırmayın. İş kuyruğu ve istek sayaçları süreç içindedir.

### Arayüz

Yeni bir terminalde:

```bash
cd frontend
composer install
cp .env.example .env
php artisan key:generate
touch database/database.sqlite
php artisan migrate
npm ci
npm run build
PHP_INI_SCAN_DIR=":$PWD/php" php artisan serve --port=8080 --no-reload
```

<http://localhost:8080> adresini açıp **Kayıt Ol** ile hesap oluşturun. `PHP_INI_SCAN_DIR` verilmezse 2 MB'tan büyük CSV dosyaları yüklenemez. Backend başka bir porttaysa `frontend/.env` içindeki `API_BASE_URL` değerini değiştirin.

## 3. Gerçek LLM kullanımı (isteğe bağlı)

Bu ayar **ücretli çağrı** yapabilir. Kök dizindeki `.env` dosyasına ekleyin ve backend'i yeniden başlatın:

```dotenv
LLM_PROVIDER=gemini
LLM_API_KEY=<anahtarınız>
LLM_MAX_RETRIES=4
```

- Doğal dille aramada LLM yalnızca `gemini` ile kullanılır. `openai` seçiliyse arama, yedek açıkken anahtar kelime yöntemine düşer; yedek kapalıysa hata verir.
- Sağlayıcı yanıt vermezse sistem kural tabanlı istemciye geçer. Bunu istemiyorsanız `LLM_FALLBACK_ENABLED=false` yapın.
- Docker Compose da kök dizindeki `.env` dosyasını okur.
- **`LLM_MAX_RETRIES=4` önerilir.** Gemini zaman zaman geçici 503 (`UNAVAILABLE`) döndürür. `.env` dosyanızda bu değer `0` ise ve yedek kapalıysa tek bir 503, analizi başarısız kılar. Her yeniden deneme 15 çağrılık bütçeden düşülür. Ayar hem strateji önerilerini hem veri seti aramasını kapsar; arama en fazla 4 çağrı kullanır.
- Zaman aşımı, bağlantı hatası, 429 ve 5xx yinelenir; 400 ve 404 yinelenmez. Geçersiz anahtar yapılandırma hatasıdır.

## 4. Güncelleme

Depoyu güncelledikten sonra bağımlılıklar değişmiş olabilir:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
cd frontend
composer install
npm ci
npm run build
php artisan migrate
```

Backend ve arayüzü yeniden başlatın. Veritabanındaki yeni sütunlar açılışta eklenir. Docker kullanıyorsanız `docker compose up --build` yeterlidir.

Deney veri setleri depoda tutulmaz. Deney veya demo için indirin (kaynak, lisans ve SHA-256: `experiments/datasets.json`):

```bash
pip install -r requirements-experiments.txt
python -m experiments.download_datasets
```

## 5. Kurulumu doğrulama

```bash
pip install -r requirements-experiments.txt
python -m pytest -q -m "not network"
cd frontend && php artisan test
```

Ardından [demo senaryosunu](demo-senaryosu.md) izleyin.

## 6. Sorun giderme

| Belirti | Çözüm |
|---|---|
| `composer install` PHP sürümü hatası veriyor | `php -v` çıktısı en az 8.4.1 olmalı; doğru PHP'yi `PATH` başına alın |
| Arayüz "sunucuya ulaşılamıyor" diyor | Backend'in çalıştığını `/system/health` ile, adresi `API_BASE_URL` ile denetleyin |
| Backend açılışta `SECRET_KEY` hatası veriyor | `APP_ENV=production` iken en az 32 karakterlik anahtar gerekir |
| `No module named 'matplotlib'` test hatası | `pip install -r requirements-experiments.txt` |
| İşler `interrupted` görünüyor | Backend iş sürerken yeniden başlatılmıştır; analizi yeniden başlatın |
| Gemini ile analiz `strategies_exhausted` ile, hiç deneme yapmadan bitiyor | `LLM_MAX_RETRIES=4` yapın ve backend'i yeniden başlatın |
| Gemini ile arama `research_failed` ile bitiyor | Sağlayıcı yeniden denemelere rağmen yanıt vermedi. `LLM_MAX_RETRIES` değerinin `0` olmadığını denetleyin, işi yeniden başlatın veya `LLM_FALLBACK_ENABLED=true` yapın |
| 429 yanıtı | İstek sınırı aşılmıştır; `Retry-After` süresi kadar bekleyin |

## Bu kılavuzun doğrulanma durumu

- **Docker ile sıfırdan kurulum:** boş volume ve tek komutla başarılı ([kayıt](docker-kurulum.md#doğrulama-kaydı)).
- **CI:** Temiz bir Ubuntu makinesinde `pip install`, `composer install`, `npm ci`, `npm run build` ve testler geçti.
- **Yerel (macOS, 23 Aralık 2026), çalıştırıldı:** backend başlatma, sağlık denetimi, arayüzün `.env`, anahtar, migration ve `serve` adımları, kayıttan rapora kadar akış.
- **Yerel macOS'ta denenmedi:** bağımlılıkların sıfırdan kurulumu; hazır kurulu paketler kullanıldı.
