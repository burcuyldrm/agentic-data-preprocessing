# Docker ile Kurulum (NFR-05)

## Gereksinimler

- Docker Engine ve Docker Compose 2.24 veya üzeri
- Yaklaşık 1,3 GB imaj alanı (backend 863 MB, frontend 402 MB; arm64) ve ek derleme önbelleği
- İlk derlemede internet erişimi (PyPI, Packagist, npm, Bunny Fonts)

## Kurulum

```bash
git clone https://github.com/burcuyldrm/agentic-data-preprocessing.git
cd agentic-data-preprocessing
docker compose up --build
```

Ayar dosyası gerekmez. Servisler sağlıklı olduğunda:

- Arayüz: <http://localhost:8090>
- API belgeleri: <http://localhost:8000/docs>

Durdurmak için `docker compose down`. **`docker compose down -v` veritabanını, veri setlerini ve üretilmiş anahtarları kalıcı olarak siler.**

## Yapı

| Servis | İmaj | Kullanıcı | Sağlık denetimi |
|---|---|---|---|
| `backend` | `python:3.12-slim`, Uvicorn | `app` (10001) | `GET /system/health` |
| `frontend` | FrankenPHP, PHP 8.4 | `app` (10001) | `GET /up` |

Frontend, backend sağlıklı olmadan başlamaz ve ona iç ağdan `http://backend:8000` adresiyle erişir. Backend tek Uvicorn worker ile çalışmalıdır: iş yürütücüsü ve hız sınırlayıcı durumu süreç içinde tutar. Bu nedenle `--workers` artırılmamalı ve servis `--scale` ile çoğaltılmamalıdır.

### Kalıcı veriler

| Volume | İçerik |
|---|---|
| `backend-db` | SQLite veritabanı, üretilmiş `SECRET_KEY` |
| `backend-datasets` | Yüklenen ve araştırma ajanının indirdiği veri setleri |
| `frontend-storage` | Laravel oturumları, önbelleği, üretilmiş `APP_KEY` |

## Ayarlar

Ayarlar depo kökündeki isteğe bağlı `.env` dosyasından okunur (`cp .env.example .env`).

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `BACKEND_PORT` | `8000` | API'nin host portu |
| `FRONTEND_PORT` | `8090` | Arayüzün host portu |
| `BIND_ADDRESS` | `127.0.0.1` | Portların açılacağı adres |
| `APP_URL` | `http://localhost:<FRONTEND_PORT>` | Arayüzün dış adresi |
| `CORS_ORIGINS` | Arayüzün yerel adresleri | API'ye tarayıcıdan doğrudan erişebilecek kaynaklar |
| `SECRET_KEY` | İlk açılışta üretilir | JWT imzalama anahtarı |
| `APP_KEY` | İlk açılışta üretilir | Laravel şifreleme anahtarı |
| `LLM_PROVIDER` | `stub` | `stub`, `rule_based`, `openai` veya `gemini` |
| `LLM_API_KEY` | Yok | Yalnızca gerçek sağlayıcı için |
| `LLM_MAX_RETRIES` | `2` | Geçici sağlayıcı hatasında yeniden deneme; Gemini için `4` önerilir |

`.env` içindeki diğer backend değişkenleri de backend'e aktarılır. `DB_PATH`, `UPLOAD_DIR` ve `RESEARCH_STORAGE_DIR` ise Compose tarafından her zaman volume yollarına ayarlanır.

> `.env` dosyanızda `LLM_PROVIDER=gemini` veya `openai` varsa kapsayıcı da bu sağlayıcıyı kullanır ve çağrılar ücretli olabilir.

Port değiştirme örneği: `FRONTEND_PORT=9090 BACKEND_PORT=9000 docker compose up --build`

## Gizli bilgiler

- Derleme bağlamı `.dockerignore` içindeki beyaz listeyle sınırlıdır; `.env` dosyaları imaja girmez.
- `SECRET_KEY` boşsa veya `.env.example` içindeki örnek değerdeyse rastgele üretilir. Üretilen anahtarlar volume'da yalnızca sahibinin okuyabildiği dosyalarda durur.
- LLM anahtarı yalnızca backend'e verilir, frontend'e aktarılmaz.
- Trafik HTTP'dir ve portlar varsayılan olarak yalnızca yerel makineye açıktır. İnternete açmadan önce TLS sağlayan bir ters vekil sunucu kullanın.

## Yedekleme

```bash
docker compose stop backend
docker compose cp backend:/data ./yedek
docker compose start backend
```

`yedek/` dizini `SECRET_KEY` dosyasını da içerir; depoya eklemeyin.

## Sorun giderme

- **Port kullanımda:** `BACKEND_PORT` veya `FRONTEND_PORT` değerini değiştirin.
- **Servis sağlıksız:** `docker compose ps` ve `docker compose logs backend` çıktısına bakın.
- **`env_file` biçim hatası:** Compose sürümünüz 2.24'ten eskidir.

## Doğrulama kaydı

### Son kod (`eacd2b2`)

| Denetim | Sonuç |
|---|---|
| Boş volume ile tek komutta kurulum | 2 dakika 37 saniye |
| İki servisin sağlık denetimi | Başarılı |
| Kapsayıcı kullanıcısı | uid 10001 (root değil) |
| PHP sürümü | 8.4.29 |
| İmajda `.env` veya anahtar | Bulunmadı |
| `down` + `up` sonrası veriler | Korundu |
| Gerçek arayüz ve API ile uçtan uca testler | Geçti ([QA-02](gereksinim-izlenebilirlik.md#uçtan-uca-testler-qa-02)) |

CI'daki Docker işi de (derleme, başlatma, sağlık denetimi) geçti.

### İlk kayıt

23 Aralık 2026, Docker 29.6.1, arm64. Depo dosyalarının boş bir dizine alınmış kopyasıyla ve `--no-cache` derlemeyle yapıldı. Makinede başka projeler çalıştığı için `docker system prune` çalıştırılmadı ve portlar 18000/18090 olarak ayarlandı.

| Denetim | Sonuç |
|---|---|
| Önbelleksiz derleme | Başarılı, yaklaşık 2,5 dakika |
| İki servisin sağlık denetimi | Başarılı |
| Arayüzden kayıt, giriş, CSV yükleme, analiz (Mod C, stub) | Başarılı |
| `down` + `up` sonrası rapor, iş, veri seti, oturum ve anahtarlar | Korundu |
| İşaretli sahte `.env` ile derleme sonrası imaj dosyaları ve `docker history` taraması | Sızıntı bulunmadı |
