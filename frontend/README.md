# ADI Platform — Web Arayüzü

**Deneyim Belleği ve Özdenetim Mekanizmalarına Sahip Çok Ajanlı Otonom Veri Analizi ve Ön İşleme Sistemi** projesinin Laravel + Blade arayüzü. Veri seti arama/yükleme, analiz başlatma, ajan akışını izleme, raporlar, deney karşılaştırması (A/B/C/D) ve deneyim belleği ekranlarını içerir.

Arayüz veri üretmez: ekrandaki her değer FastAPI backend'inden gelir. Tarayıcı yalnızca Laravel ile konuşur. FastAPI'nin verdiği JWT sunucu tarafındaki oturumda kalır, LLM API anahtarı yalnızca Python tarafında bulunur.

## Gereksinimler

| Araç | Sürüm |
|---|---|
| PHP | ≥ 8.4.1 (`composer.lock` içindeki Symfony paketleri bunu ister); `pdo_sqlite`, `mbstring`, `dom`, `curl`, `fileinfo` eklentileri |
| Composer | 2.x |
| Node.js | 20.19+ veya 22.12+ |
| FastAPI backend | Çalışır durumda (kurulumu için depo kökündeki `README.md`) |

`php -v` daha eski bir sürüm gösteriyorsa aşağıdaki komutları doğru PHP'yi `PATH`'in başına alarak çalıştırın. Örnek (Homebrew): `export PATH="$(brew --prefix php)/bin:$PATH"`

## Kurulum

Komutlar `frontend/` klasöründe çalıştırılır.

```bash
composer install
cp .env.example .env
php artisan key:generate
touch database/database.sqlite
php artisan migrate
npm ci
npm run build
```

`.env` içinde en az şunu kontrol edin:

| Değişken | Açıklama |
|---|---|
| `API_BASE_URL` | FastAPI adresi (varsayılan `http://localhost:8000`) |
| `APP_URL` | Arayüzün adresi (varsayılan `http://localhost:8080`) |
| `DEV_AUTO_LOGIN` | Yalnızca yerel geliştirme için otomatik giriş; varsayılan `false`, üretimde açmayın |

## Çalıştırma

Önce depo kökünde FastAPI'yi başlatın:

```bash
uvicorn src.api.main:app --port 8000
```

Sonra `frontend/` klasöründe arayüzü başlatın:

```bash
PHP_INI_SCAN_DIR=":$PWD/php" php artisan serve --port=8080 --no-reload
```

Tarayıcıda <http://localhost:8080> adresini açıp **Kayıt Ol** ile hesap oluşturun. 8080 doluysa başka bir port verin ve `APP_URL` değerini buna göre değiştirin.

`PHP_INI_SCAN_DIR`, `php/uploads.ini` dosyasını yükler. Bu olmadan PHP'nin varsayılan sınırı geçerlidir ve 2 MB'tan büyük CSV dosyaları yüklenemez.

Arayüz dosyalarını geliştirirken `npm run dev` ayrı bir terminalde açık kalırsa değişiklikler anında yansır.

## Test ve kod stili

```bash
php artisan test
vendor/bin/pint --test
```

Testler FastAPI'yi taklit eder (`Http::fake`); çalışan bir backend, ağ veya API anahtarı gerekmez.

## Klasörler

| Yol | İçerik |
|---|---|
| `app/Services/ApiClient.php` | FastAPI HTTP istemcisi |
| `app/Support/` | API hata iletileri ve Türkçe etiketler |
| `app/Http/Controllers/ApiProxyController.php` | Tarayıcının çağırdığı, izin listeli JSON uçları |
| `app/Http/Middleware/RequireAuth.php` | Oturum denetimi ve süresi dolan oturumda girişe yönlendirme |
| `resources/views/` | Blade ekranları |
| `resources/js/app.js` | Alpine.js ve Chart.js ortak yardımcıları |

## Sorun giderme

- **"Backend servisine ulaşılamadı"**: FastAPI çalışmıyor veya `API_BASE_URL` yanlış.
- **"Vite manifest not found"**: `npm run build` çalıştırılmamış.
- **`Your Composer dependencies require a PHP version`**: terminaldeki PHP eski; "Gereksinimler" bölümüne bakın.
- **`.env` değişikliği etkisiz**: `php artisan config:clear` çalıştırıp sunucuyu yeniden başlatın.
