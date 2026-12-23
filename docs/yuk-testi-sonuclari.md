# Performans ve Yük Testi (NFR-03)

> **Durum: nihai ölçüm yapılmadı.** Aşağıdaki değerler yalnızca betiklerin çalıştığını gösteren kısa denemelerdir ve kabul kriterlerinin kanıtı değildir.

## Hedefler

| Hedef | Ölçüm aracı | Nihai sonuç |
|---|---|---|
| 50.000 satırda tam döngü en fazla 10 dakika | `tests/load/full_cycle.py` | Bekliyor |
| 20 eşzamanlı kullanıcıda çökme veya hatalı yanıt olmaması | `tests/load/locustfile.py` | Bekliyor |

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
