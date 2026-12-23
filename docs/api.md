# API Dokümantasyonu

Etkileşimli belge: `http://localhost:8000/docs`. Şema: `http://localhost:8000/openapi.json`. Bu sayfadaki uç nokta listesi, uygulamanın ürettiği OpenAPI 3.1 şemasıyla (34 işlem) karşılaştırıldı.

## 1. Kimlik doğrulama

`/auth/register`, `/auth/login` ve `/system/health` dışındaki bütün uçlar `Authorization: Bearer <token>` ister. Token 30 dakika geçerlidir (`ACCESS_TOKEN_EXPIRE_MINUTES`); yenileme ucu yoktur.

```bash
curl -X POST http://localhost:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"ornek@example.com","password":"OrnekParola1"}'

TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"ornek@example.com","password":"OrnekParola1"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
```

Parola en az 8 karakter, en fazla 72 bayttır.

## 2. Uç noktalar

### Kimlik ve sistem

| Yöntem | Yol | Açıklama |
|---|---|---|
| POST | `/auth/register` | Hesap oluşturur (201) |
| POST | `/auth/login` | Token verir |
| GET | `/auth/me` | Oturumdaki kullanıcı |
| GET | `/system/health` | Sağlık denetimi; istek sınırına girmez |
| GET | `/system/status` | Veritabanı, LLM yapılandırması (anahtar gösterilmez) ve sürümler |

### Analiz

| Yöntem | Yol | Açıklama |
|---|---|---|
| POST | `/analysis/jobs` | Arama veya kayıtlı veri setiyle arka plan işi başlatır (202) |
| POST | `/analysis/run-async` | CSV yükleyip arka plan işi başlatır (202) |
| POST | `/analysis/run` | CSV'yi istek içinde, bitene kadar bekleyerek analiz eder |
| GET | `/analysis/jobs` | Kullanıcının işleri: `limit`, `offset` |
| GET | `/analysis/status/{job_id}` | İş durumu: `include_events`, `after` |
| GET | `/analysis/jobs/{job_id}/events` | Olaylar; `after` ile yalnızca yeniler |
| GET | `/results/{job_id}` | İşin nihai raporu |
| GET | `/analysis/runs` | Çalıştırmalar: `limit`, `offset`, `status`, `dataset_id`, `experiment_mode`, `q` |
| GET | `/analysis/runs/stats` | Aynı süzgeçlerle özet sayılar |
| GET | `/analysis/runs/compare` | Mod karşılaştırması: `dataset_id`, `random_seed` |
| GET | `/analysis/runs/{run_id}` | Çalıştırma ayrıntısı |
| GET | `/analysis/runs/{run_id}/attempts` | Denemeler |
| GET | `/analysis/runs/{run_id}/report` | Nihai rapor |
| GET | `/analysis/runs/{run_id}/export` | JSON dosyası olarak indirme |

### Veri setleri ve araştırma

| Yöntem | Yol | Açıklama |
|---|---|---|
| GET | `/datasets` | Erişilebilen veri setleri: `limit`, `offset` |
| POST | `/datasets/upload` | CSV yükler (201); aynı içerikte `duplicate: true` |
| GET | `/datasets/{dataset_id}` | Üst veri ve [lisans](#lisans-alanları) |
| GET | `/datasets/{dataset_id}/preview` | İlk satırlar (en fazla 10) ve sütunlar |
| GET | `/datasets/{dataset_id}/profile` | Kullanıcının kendi son analizinin profili (yoksa 404) |
| GET | `/datasets/{dataset_id}/profile/full` | Genişletilmiş profil: `target`, `task_type` |
| POST | `/research/search` | Yalnızca aday listeler |
| POST | `/research/register` | Seçilen adayı indirir, doğrular, kaydeder |
| POST | `/research/find` | Arama, seçim, indirme ve kayıt birlikte |

### Deneyim belleği

| Yöntem | Yol | Açıklama |
|---|---|---|
| GET | `/memory` | Toplulaştırılmış strateji başarımı: `limit`, `offset`, `problem_type`, `sort_by` |
| GET | `/memory/stats` | Toplulaştırılmış özet |
| GET | `/memory/experiences` | Deneyimler: `limit`, `offset`, `task_type`, `status`, `q`, `best_only` |
| GET | `/memory/experiences/stats` | Deneyim sayıları |
| GET | `/memory/experiences/{experience_id}` | Deneyim ayrıntısı |
| GET | `/memory/retrievals` | Kullanıcının geri çağırmaları: `run_id`, `limit` |

## 3. Tipik akış

### Kayıtlı veri setiyle analiz

```bash
curl -X POST http://localhost:8000/datasets/upload \
  -H "Authorization: Bearer $TOKEN" -F file=@veri.csv

curl -X POST http://localhost:8000/analysis/jobs \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"dataset_id":1,"target":"mpg","experiment_mode":"D","llm_mode":"deterministic"}'

curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/analysis/status/<job_id>
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/results/<job_id>
```

### `POST /analysis/jobs` gövdesi

| Alan | Varsayılan | Açıklama |
|---|---|---|
| `query` veya `dataset_id` | — | Tam olarak biri verilir; `query` 5–500 karakter |
| `target` | — | Kayıtlı sette varsayılan hedef yoksa zorunlu |
| `task_type` | Otomatik | `classification` veya `regression` |
| `experiment_mode` | `D` | `A`, `B`, `C`, `D`, `ALL` |
| `max_attempts` | `5` | 1–5 |
| `random_seed` | `42` | 0 – 4294967295 |
| `llm_mode` | `auto` | `auto`: `.env` sağlayıcısı. `deterministic`: `rule_based` politikası, LLM yok |
| `constraints` | — | Araştırma kısıtları: `row_count_min/max`, `feature_count_min/max`, `task_type`, `expected_target_variable`, `license`, `require_license`; bilinmeyen alan veya tip 422 |
| `sources` | İkisi | `openml`, `uci` |

Aynı kullanıcı aynı isteği 15 saniye içinde yinelerse yeni iş açılmaz, `duplicate: true` ile çalışan işin kimliği döner.

`/analysis/run` ve `/analysis/run-async` form alanları `file`, `target`, `experiment_mode` (varsayılan `C`, `ALL` yok), `max_attempts` (1–5) ve `random_seed`'dir. `run-async` ayrıca `task_type` ve `llm_mode` alır.

### İş durumu

`status`: `running`, `completed`, `failed`, `interrupted`. `phase`: `queued`, `running`, `done`. Sırada bekleyen işin `status` değeri de `running`'dir; ayrım için `phase` alanına bakın.

### `GET /results/{job_id}`

`ready` alanı `false` ise rapor henüz kısmidir. `results` listesinde her mod için bir bölüm vardır (`ALL` işinde dört):

- `selected_strategy`, `selection_rationale`
- `best_cv_score`, `final_test_primary_score`, `final_test_secondary_score`
- `attempts` (başarısız ve reddedilenler dahil), `attempt_status_counts`
- `llm_call_count`: strateji istemcisine başvuru; **LLM kullanılmasa da artar**
- `provider_call_count`: gerçek sağlayıcı isteği
- `duration_seconds`, `termination_reason`
- veri setinin lisans alanları (aşağıda)

### Lisans alanları

`/research/register`, `/research/find`, `/datasets`, `/datasets/{dataset_id}`, `/results/{job_id}` (`results` öğelerinde), `/analysis/runs/{run_id}`, `/report` ve `/export` yanıtlarında bulunur:

- `license`: kaynağın bildirdiği lisans metni; bilinmiyorsa `null`
- `license_status`: `known` (kaynak bildirdi) veya `unknown` (bilinmiyor / doğrulanmadı)
- `license_source`: lisansın okunduğu adres
- `source_url`: veri setinin kaynak sayfası; yüklemelerde `null`

Lisans yalnızca OpenML/UCI'dan alınır. İstemcinin gönderdiği lisans yok sayılır, kullanıcı yüklemeleri `unknown` kalır.

## 4. Hatalar

Bütün hata yanıtları aynı biçimdedir:

```json
{"status_code": 404, "message": "Veri seti bulunamadı: id=999", "detail": "Veri seti bulunamadı: id=999"}
```

422 yanıtında `detail` alan bazlı bir liste olabilir; gönderilen değer yanıta konmaz.

| Kod | Durum |
|---|---|
| 401 | Token yok veya geçersiz; hatalı giriş |
| 403 | Token süresi dolmuş |
| 404 | Kayıt yok **veya** başka kullanıcıya ait |
| 409 | E-posta zaten kayıtlı |
| 410 | Veri seti kaydı var, dosyası yok |
| 413 | Dosya çok büyük |
| 422 | Geçersiz alan veya CSV |
| 429 | İstek sınırı; `Retry-After` başlığına bakın |
| 500 | Beklenmeyen hata; ayrıntı yalnızca sunucu günlüğünde |
| 503 | Araştırma için LLM yapılandırması kullanılamıyor |

> OpenAPI şeması yalnızca başarı kodlarını ve 422'yi bildirir. Diğer kodlar bu tabloda belgelenmiştir ama `/docs` ekranında görünmez.

## 5. İstek sınırları

60 saniyelik kayan pencere:

| Kapsam | Sınır | Değişken |
|---|---|---|
| Oturum açmış kullanıcı | 1200 | `RATE_LIMIT_USER_PER_MINUTE` |
| Tokensız istek, IP başına | 300 | `RATE_LIMIT_ANON_PER_MINUTE` |
| Giriş ve kayıt, IP başına | 120 | `RATE_LIMIT_AUTH_IP_PER_MINUTE` |
| Başarısız giriş, e-posta + IP | 10 | `RATE_LIMIT_LOGIN_PER_MINUTE` |

Sayaçlar süreç içidir: yeniden başlatmada sıfırlanır, birden çok işçide işçi başına uygulanır. `X-Forwarded-For` okunmaz.

## 6. Bilinen davranışlar

- `/analysis/run` ile gönderilen dosya da içerik özetiyle kalıcı saklanır ve kayıt sonraki işlerde kullanılabilir. Dosyası kaybolmuş eski bir kayıt, aynı dosya yeniden yüklendiğinde onarılır.
- Deneme sınırı bütün analiz uçlarında 5'tir.
