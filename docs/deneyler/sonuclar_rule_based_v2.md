# Deney Sonuçları: `rule_based_v2` kolu

> Bu kolda LLM kullanılmadı. Sonuçlar geri bildirim ve bellek mekanizmalarına aittir, LLM ajanının başarısı olarak yorumlanamaz.

- **H1:** desteklenmedi
- **H2:** desteklenmedi

> **Bu birincil sonuç değildir.** v1 sonuçları görüldükten sonra yapılan hata düzeltmesinin yeniden koşusudur (`protokol_v2_ek.md`). H1 ve H2 hakkındaki resmî karar v1'dedir (`sonuclar.md`). Yukarıdaki kararlar v2 içindir ve v1 ile aynıdır.

## v1 ile karşılaştırma

- **Bütünlük:** 100 A/B koşusunun strateji, bölme, CV ve test skorları v1 ile birebir aynıdır. Seçilen strateji ve skorlar C'de 49/50, D'de 41/50 koşuda aynı kaldı.
- **Karar değişmedi.** Düzeltme iki hipotezin de sonucunu değiştirmedi.
- **Önceden yazılan beklenti tutmadı.** Düzeltmenin D lehine sonuç vermesi bekleniyordu. D'nin deneme sayısında C'ye göre bir kazanç oluşmadı.

| Koşu başına ortalama | C | D | C − D |
|---|---|---|---|
| Toplam deneme, v1 (kaydedildiği gibi) | 3,78 | 3,86 | −0,08 |
| Toplam deneme, v1 etkisizler sayılmadan | 3,68 | 3,42 | +0,26 |
| Toplam deneme, **v2** | 3,78 | 3,80 | **−0,02** |
| En iyiye ulaşma, v1 | 2,24 | 2,24 | 0,00 |
| En iyiye ulaşma, v1 etkisizler sayılmadan | 2,24 | 2,08 | +0,16 |
| En iyiye ulaşma, **v2** | 2,26 | 2,42 | **−0,16** |
| Tüketilen döngü hakkı, v1 | 3,78 | 3,88 | −0,10 |
| Tüketilen döngü hakkı, **v2** | 3,78 | 4,10 | **−0,32** |

v1 kayıtlarında D'de 21 koşuda 22, C'de 5 koşuda 5 etkisiz deneme vardı. Bunları yalnızca sayımdan çıkarmak D'yi 0,26 deneme daha verimli gösterir. Bu bir sayım etkisidir: v2'de boşalan haklar yeni stratejilere harcandı ve fark kayboldu. D artık daha çok döngü hakkı tüketiyor.

**Etkilenen v1 koşuları** (en az bir etkisiz deneme):

- **D:** auto_mpg ve bike_sharing (5 tohumun hepsi), abalone (123, 456, 789, 2024), eucalyptus (42, 456, 2024), vehicle (42, 789, 2024), california_housing (789).
- **C:** california_housing (123, 456, 789, 2024), eucalyptus (456).

D'nin C'nin en iyi CV skoruna ulaştığı koşu 38'den 42'ye çıktı. Test başarısındaki D − C farkı ise pratikte sıfırda kaldı (v1 −%0,02, v2 +%0,03).

Koşu başına tablo: `sonuclar/rule_based_v2/v1_v2_karsilastirma.csv` (`python -m experiments.compare_versions`).

## Öneri formu hedefleri

| Hedef | Ölçülen | Karşılandı mı? |
|---|---|---|
| Koşuların en az %95'i başarılı | 200/200 (%100,00) | evet |
| C, A'ya göre veri setlerinin en az yarısında ≥%2 iyileşme | 2/10 veri seti | hayır |
| C ve D: ≤5 deneme, ≤600 sn, ≤15 sağlayıcı çağrısı | en yüksek 5 deneme, 294,7 sn, 0 çağrı | evet |

## H1: geri bildirimin başarıya etkisi

| Karşılaştırma | n | Ortalama | %95 GA | Ortanca | Kazanma/berabere/kayıp | p | p (Holm) | Sıra-biserial | Koşul |
|---|---|---|---|---|---|---|---|---|---|
| C − A | 10 | +%0,65 | −%0,03 … +%1,39 | +%0,19 | 7/1/2 | 0,0371 | 0,0742 | 0,67 | hayır |
| C − B | 10 | +%0,57 | −%0,04 … +%1,21 | +%0,19 | 7/1/2 | 0,0371 | 0,0742 | 0,67 | hayır |

C − B farkının CV üzerindeki betimsel ayrımı: başlangıç politikası %0,00, yineleme +%0,89. Yineleme payı en iyi denemeyi seçtiği için iyimser yanlıdır.

![Göreli iyileşme](figurler/rule_based_v2_goreli_iyilesme.png)

## H2: belleğin etkisi

| Ölçüt | Değer | Koşul |
|---|---|---|
| D − C ortalama göreli iyileşme (%95 GA) | +%0,03 (−%0,16 … +%0,29) | – |
| Aşağı olmama, δ = %1 | p = 0,0010, alt sınır −%0,14 | evet |
| En iyi skora ulaşılan deneme | C 2,26, D 2,42; azalma −0,16 (p = 0,7500, sıfırdan farklı 5 veri seti) | hayır |
| Toplam deneme | C 3,78, D 3,80; azalma −0,02 (p = 0,5938, sıfırdan farklı 6 veri seti) | hayır |

- Bellek isabeti: 30/50 koşu (abalone, auto_mpg, bike_sharing, california_housing, eucalyptus, vehicle).
- Yalnızca isabetli 6 veri setinde (betimsel): göreli iyileşme +%0,06, en iyi skora ulaşmada −0,27, toplamda −0,03 deneme azalması.
- D, C'nin en iyi CV skoruna 42/50 koşuda ulaştı (ortalama 2,02. deneme).

![Deneme sayısı](figurler/rule_based_v2_deneme_sayisi.png)

## Birincil test ölçütü (makro-F1 / RMSE)

Ortalama ± standart sapma (başarılı tohum sayısı).

| Veri seti | Görev | A | B | C | D |
|---|---|---|---|---|---|
| adult | sınıflandırma ↑ | 0,7788 ± 0,0046 (5) | 0,7788 ± 0,0046 (5) | 0,7789 ± 0,0046 (5) | 0,7789 ± 0,0046 (5) |
| colic | sınıflandırma ↑ | 0,7881 ± 0,0580 (5) | 0,7882 ± 0,0588 (5) | 0,7937 ± 0,0649 (5) | 0,7937 ± 0,0649 (5) |
| eucalyptus | sınıflandırma ↑ | 0,6232 ± 0,0629 (5) | 0,6232 ± 0,0629 (5) | 0,6320 ± 0,0653 (5) | 0,6375 ± 0,0560 (5) |
| sick | sınıflandırma ↑ | 0,8514 ± 0,0193 (5) | 0,8571 ± 0,0187 (5) | 0,8771 ± 0,0117 (5) | 0,8771 ± 0,0117 (5) |
| vehicle | sınıflandırma ↑ | 0,7963 ± 0,0150 (5) | 0,7963 ± 0,0150 (5) | 0,7963 ± 0,0150 (5) | 0,7963 ± 0,0150 (5) |
| abalone | regresyon ↓ | 2,1343 ± 0,0861 (5) | 2,1343 ± 0,0861 (5) | 2,1287 ± 0,0829 (5) | 2,1337 ± 0,0890 (5) |
| auto_mpg | regresyon ↓ | 3,3252 ± 0,3163 (5) | 3,3250 ± 0,3165 (5) | 3,3219 ± 0,3319 (5) | 3,3207 ± 0,3313 (5) |
| bike_sharing | regresyon ↓ | 141,5839 ± 2,3849 (5) | 141,5839 ± 2,3849 (5) | 141,5842 ± 2,3783 (5) | 141,6181 ± 2,3950 (5) |
| california_housing | regresyon ↓ | 68889,3493 ± 896,7955 (5) | 68889,3852 ± 896,2572 (5) | 67432,2925 ± 1714,0685 (5) | 67743,4692 ± 1549,4594 (5) |
| student_performance | regresyon ↓ | 2,7157 ± 0,1625 (5) | 2,7157 ± 0,1625 (5) | 2,7464 ± 0,1245 (5) | 2,7464 ± 0,1245 (5) |

## İkincil test ölçütü (balanced accuracy / MAE)

Ortalama ± standart sapma (başarılı tohum sayısı).

| Veri seti | Görev | A | B | C | D |
|---|---|---|---|---|---|
| adult | sınıflandırma ↑ | 0,7600 ± 0,0048 (5) | 0,7600 ± 0,0048 (5) | 0,7598 ± 0,0047 (5) | 0,7598 ± 0,0047 (5) |
| colic | sınıflandırma ↑ | 0,7838 ± 0,0508 (5) | 0,7838 ± 0,0513 (5) | 0,7880 ± 0,0558 (5) | 0,7880 ± 0,0558 (5) |
| eucalyptus | sınıflandırma ↑ | 0,6208 ± 0,0643 (5) | 0,6208 ± 0,0643 (5) | 0,6282 ± 0,0671 (5) | 0,6340 ± 0,0586 (5) |
| sick | sınıflandırma ↑ | 0,8152 ± 0,0374 (5) | 0,8237 ± 0,0365 (5) | 0,8519 ± 0,0173 (5) | 0,8519 ± 0,0173 (5) |
| vehicle | sınıflandırma ↑ | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0133 (5) |
| abalone | regresyon ↓ | 1,5453 ± 0,0472 (5) | 1,5453 ± 0,0472 (5) | 1,5430 ± 0,0459 (5) | 1,5498 ± 0,0505 (5) |
| auto_mpg | regresyon ↓ | 2,5044 ± 0,1966 (5) | 2,5032 ± 0,1974 (5) | 2,5089 ± 0,1984 (5) | 2,5079 ± 0,1982 (5) |
| bike_sharing | regresyon ↓ | 106,2972 ± 1,9178 (5) | 106,2972 ± 1,9178 (5) | 106,2926 ± 1,9133 (5) | 106,3402 ± 1,9360 (5) |
| california_housing | regresyon ↓ | 49963,4017 ± 584,5002 (5) | 49960,5091 ± 584,0377 (5) | 49864,3283 ± 1112,4322 (5) | 49803,0727 ± 873,5747 (5) |
| student_performance | regresyon ↓ | 2,0157 ± 0,1438 (5) | 2,0157 ± 0,1438 (5) | 2,0369 ± 0,1121 (5) | 2,0369 ± 0,1121 (5) |

## Süre, deneme ve maliyet

| Yöntem | Koşu | Başarısız | Ort. süre (sn) | Ort. deneme | Ort. strateji çağrısı | Toplam sağlayıcı çağrısı | Ort. maliyet (USD) |
|---|---|---|---|---|---|---|---|
| A | 50 | 0 | 2,0 | 1,00 | 0,00 | 0 | – |
| B | 50 | 0 | 1,9 | 1,00 | 0,00 | 0 | – |
| C | 50 | 0 | 12,5 | 3,78 | 3,92 | 0 | – |
| D | 50 | 0 | 17,9 | 3,80 | 2,60 | 0 | – |

## Başarısız, eksik ve yinelenen koşular

Başarısız koşu yok.

Süre sınırına takılan koşu: 0. Yakınsama uyarısı veren koşu: 10.

## Duyarlılık ve sınırlılıklar

| Karşılaştırma | Bir veri seti çıkarıldığında ortalama | california_housing/42 hariç ortalama | Dışlanan veri setleri |
|---|---|---|---|
| C − A | +%0,38 … +%0,85 | +%0,70 | yok |
| C − B | +%0,37 … +%0,77 | +%0,62 | yok |
| D − C | −%0,08 … +%0,09 | +%0,02 | yok |

- Analiz birimi veri setidir; örneklem küçüktür. Anlamsız sonuç, etkinin olmadığını göstermez.
- C, A ve B'den fazla deneme yapar; H1 eşit bütçeli bir karşılaştırma değildir.
- Süreler paylaşılan makinede paralel koşularla ölçüldü.
- Tüm sınırlılıklar `docs/deneyler/protokol.md` 11. bölümdedir.

## Kayıt

- Protokol özeti: `202f0ea628daf7646352ed930a12dce441e58583f7d33e5a93545780194a3750` (yerel kayıt, önkayıt değildir)
- Kaynak kod özeti (`src/`): `f11c63816e3749e7b670a72cbfc2c9d9e914c17f466325606547de3c91ce7afb`
- Git SHA: `None`
- Python 3.12.2; numpy 2.5.4, pandas 3.1.1, scikit-learn 1.9.1, scipy 1.18.1, google-genai 3.9.0
