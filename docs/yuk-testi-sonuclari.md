# Performans ve Yük Testi (NFR-03)

> **Durum: iki hedef de karşılandı** (24 Aralık 2026, kod `1df9b36`).

## Hedefler

| Hedef | Ölçüm aracı | Nihai sonuç |
|---|---|---|
| 50.000 satırda tam döngü en fazla 10 dakika | `tests/load/full_cycle.py` | **Karşılandı:** 18,5 sn (Docker) |
| 20 eşzamanlı kullanıcıda çökme veya hatalı yanıt olmaması | `tests/load/locustfile.py` | **Karşılandı:** 5.611 istek, 0 hata |

## Nihai sonuçlar

**Ortam:** Apple M3, 8 çekirdek, 16 GB bellek. Docker sanal makinesi 8 çekirdek ve 7,75 GiB. Python 3.12. LLM çağrısı yok (`LLM_PROVIDER=stub`). Ölçüm sırasında deney veya derleme çalışmıyordu; makine sahibinin diğer uygulamaları ve kapsayıcıları açıktı.

### 50.000 satırda tam döngü

| Ortam | Süre | Deneme | Deneme başına en uzun | Tepe bellek |
|---|---|---|---|---|
| macOS | 11,8 sn | 3 (`early_stopping`) | 3,4 sn | 389 MB |
| Docker | 18,5 sn | 3 (`early_stopping`) | 5,8 sn | 359 MB |

Beş denemenin tamamı kullanılsa bile bu hızda süre yaklaşık yarım dakikadır (tahmin). Gerçek LLM ile süreye sağlayıcı gecikmesi eklenir: Gemini deney kolunda en uzun koşu 66,0 sn sürdü (en büyük set 48.842 satır).

### 20 eşzamanlı kullanıcı, 5 dakika (Docker)

| Ölçüt | Sonuç |
|---|---|
| İstek | 5.611 (18,8 istek/sn) |
| Hata oranı | %0 (429 da görülmedi) |
| Yanıt süresi | ortalama 148 ms, ortanca 100 ms, p95 370 ms, en uzun 2.010 ms |
| En yavaş uçlar | kayıt ve giriş, ortalama yaklaşık 1,4 sn (20 bcrypt işlemi aynı anda) |
| Analiz işleri | 153 başladı, 134 tamamlandı, 0 başarısız; 19'u süre dolduğunda sürüyordu |
| İş süresi (kuyruk dahil) | ortanca 38,5 sn, en uzun 47,9 sn |
| Backend kaynakları | CPU ortalama %704, en yüksek %853 (8 çekirdek = %800); bellek en çok 230 MiB |
| Kararlılık | Yeniden başlama 0, bellek yetersizliği yok, günlükte hata yok |

İşler 1.000 satırlık CSV ile Mod C'de çalıştı. Darboğaz CPU'dur: aynı anda en fazla 2 iş çalışır, diğerleri kuyrukta bekler. Kaynak örnekleri testin ilk bölümünden alınan 60 ölçümdür. Test makinesi ile sunucu aynıdır; 20'den fazla kullanıcı ve büyük dosyalarla eşzamanlı yük ölçülmedi.

## Çalıştırma

Tam döngü, backend ortamında çalışır:

```bash
python tests/load/full_cycle.py --rows 50000 --json sonuc.json
```

20 sütunlu (12 sayısal ve 7 kategorik özellik, hedef) ve 6 sütununda eksik değer bulunan sentetik bir veri seti üretir. Mod C'yi en fazla 5 denemeyle çalıştırır; süreyi, deneme sayısını, sonlanma nedenini ve tepe belleği yazar. Tepe bellek, veri üretimini de kapsayan süreç düzeyinde bir değerdir.

Locust ayrı bir sanal ortama kurulur:

```bash
python3 -m venv .locustenv
.locustenv/bin/pip install -r tests/load/requirements.txt
.locustenv/bin/locust -f tests/load/locustfile.py --headless -u 20 -r 20 -t 5m \
  --host http://localhost:8000 --csv sonuc
```

Her sanal kullanıcı kendi hesabını ve token'ını kullanır. HTTP 429 hata sayılmaz; `http_429` alanında ayrı sayılır ve `Retry-After` süresi beklenerek yeniden denenir. Herhangi bir istek hatasında, başarısız işte veya hiç iş tamamlanmadığında çıkış kodu 1'dir. Test süresi dolduğunda süren işler `biterken_suren_is` alanında gösterilir.

İki betik de ücretli LLM çağrısı yapmaz; bu nedenle süreler gerçek bir sağlayıcının gecikmesini içermez.

## Ön denemeler (23 Aralık 2026)

Ölçümler sırasında makinede başka ağır işler de çalışıyordu (8 çekirdek; Locust denemesinin sonunda 1 dakikalık yük ortalaması 67).

| Deneme | Sonuç |
|---|---|
| Tam döngü, 5.000 satır, Mod C, macOS | 2,8 sn; 5 deneme; `early_stopping`; tepe bellek 368,5 MB |
| Locust, 20 kullanıcı, 60 sn, 1.000 satırlık CSV, Docker | 594 istek, 0 hata, 0 adet 429; p50 1.000 ms, p95 3.300 ms; 28 iş başladı, 17'si tamamlandı, 11'i süre dolduğunda sürüyordu |

Bu denemeler eşzamanlı iş sınırı ve hız sınırlayıcı eklenmeden önceki backend ile yapıldı.
