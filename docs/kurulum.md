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
| PHP | ≥ 8.4.1 | `composer.json` 8.3'e izin verir, fakat `composer.lock` içindeki paketler 8.4.1 ister |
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
```

- Doğal dille aramada LLM yalnızca `gemini` ile kullanılır. `openai` seçiliyse arama, yedek açıkken anahtar kelime yöntemine düşer; yedek kapalıysa hata verir.
- Sağlayıcı yanıt vermezse sistem kural tabanlı istemciye geçer. Bunu istemiyorsanız `LLM_FALLBACK_ENABLED=false` yapın.
- Docker Compose da kök dizindeki `.env` dosyasını okur.
- Gerçek Gemini ile strateji üretimi henüz başarıyla doğrulanmadı ([ayrıntı](final-rapor-taslagi.md#54-gerçek-llm-duman-testi)).

## 4. Kurulumu doğrulama

```bash
pip install -r requirements-experiments.txt
python -m pytest -q -m "not network"
cd frontend && php artisan test
```

Ardından [demo senaryosunu](demo-senaryosu.md) izleyin.

## 5. Sorun giderme

| Belirti | Çözüm |
|---|---|
| `composer install` PHP sürümü hatası veriyor | `php -v` çıktısı en az 8.4.1 olmalı; doğru PHP'yi `PATH` başına alın |
| Arayüz "sunucuya ulaşılamıyor" diyor | Backend'in çalıştığını `/system/health` ile, adresi `API_BASE_URL` ile denetleyin |
| Backend açılışta `SECRET_KEY` hatası veriyor | `APP_ENV=production` iken en az 32 karakterlik anahtar gerekir |
| `No module named 'matplotlib'` test hatası | `pip install -r requirements-experiments.txt` |
| İşler `interrupted` görünüyor | Backend iş sürerken yeniden başlatılmıştır; analizi yeniden başlatın |
| 429 yanıtı | İstek sınırı aşılmıştır; `Retry-After` süresi kadar bekleyin |

## Bu kılavuzun doğrulanma durumu

23 Aralık 2026'da macOS üzerinde, kodun ayrı bir kopyasında denendi.

- **Çalıştırıldı:** backend başlatma, sağlık denetimi, arayüzün `.env`, anahtar, migration ve `serve` adımları, kayıttan rapora kadar akış.
- **Yeniden çalıştırılmadı:** sıfırdan `pip install`, `composer install`, `npm ci` ve `npm run build`; hazır kurulu bağımlılıklar kullanıldı.
- Docker kurulumunun kaydı [ayrı belgededir](docker-kurulum.md#doğrulama-kaydı).
