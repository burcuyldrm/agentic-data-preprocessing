# Deney Sonuçları: `gemini` kolu

- **H1:** desteklenmedi
- **H2:** desteklenmedi

## LLM koşuları

- Model: `gemini-3.5-flash-lite`. Çözümlenen tam bloklar (tohum): 42, 123, 456, 789, 2024.
- Çözümlemeye alınmayan yarım bloklar: yok.
- C ve D koşularının sonucu: gecerli 100.
- Sağlayıcı hatasıyla biten koşular LLM başarısı değildir ve karşılaştırmaya girmez: yok.
- Son kayıtlardaki çağrı: 346 (başarısız 30). Yinelenen koşu: 0. Yedek istemci kullanılan koşu: 0.
- Token: girdi 259757, çıktı 30486; hesaplanan maliyet 0,1541 USD. Yinelenen koşuların ilk girişimleri ve ızgara dışı çağrılar bu satırlara dahil değildir.

## Öneri formu hedefleri

| Hedef | Ölçülen | Karşılandı mı? |
|---|---|---|
| Koşuların en az %95'i başarılı | 200/200 (%100,00) | evet |
| C, A'ya göre veri setlerinin en az yarısında ≥%2 iyileşme | 2/10 veri seti | hayır |
| C ve D: ≤5 deneme, ≤600 sn, ≤15 sağlayıcı çağrısı | en yüksek 5 deneme, 66,0 sn, 7 çağrı | evet |

## H1: geri bildirimin başarıya etkisi

| Karşılaştırma | n | Ortalama | %95 GA | Ortanca | Kazanma/berabere/kayıp | p | p (Holm) | Sıra-biserial | Koşul |
|---|---|---|---|---|---|---|---|---|---|
| C − A | 10 | +%0,05 | −%0,99 … +%1,02 | +%0,27 | 7/0/3 | 0,3125 | 0,6250 | 0,20 | hayır |
| C − B | 10 | −%0,02 | −%1,01 … +%0,88 | +%0,27 | 7/0/3 | 0,3125 | 0,6250 | 0,20 | hayır |

C − B farkının CV üzerindeki betimsel ayrımı: başlangıç politikası −%0,25, yineleme +%0,47. Yineleme payı en iyi denemeyi seçtiği için iyimser yanlıdır.

![Göreli iyileşme](figurler/gemini_goreli_iyilesme.png)

## H2: belleğin etkisi

| Ölçüt | Değer | Koşul |
|---|---|---|
| D − C ortalama göreli iyileşme (%95 GA) | −%0,17 (−%0,30 … −%0,05) | – |
| Aşağı olmama, δ = %1 | p = 0,0010, alt sınır −%0,28 | evet |
| En iyi skora ulaşılan deneme | C 2,08, D 1,92; azalma 0,16 (p = 0,3750, sıfırdan farklı 5 veri seti) | hayır |
| Toplam deneme | C 3,72, D 3,56; azalma 0,16 (p = 0,3125, sıfırdan farklı 4 veri seti) | hayır |

- Bellek isabeti: 30/50 koşu (abalone, auto_mpg, bike_sharing, california_housing, eucalyptus, vehicle).
- Yalnızca isabetli 6 veri setinde (betimsel): göreli iyileşme −%0,28, en iyi skora ulaşmada 0,27, toplamda 0,27 deneme azalması.
- D, C'nin en iyi CV skoruna 37/50 koşuda ulaştı (ortalama 1,65. deneme).

![Deneme sayısı](figurler/gemini_deneme_sayisi.png)

## Birincil test ölçütü (makro-F1 / RMSE)

Ortalama ± standart sapma (başarılı tohum sayısı).

| Veri seti | Görev | A | B | C | D |
|---|---|---|---|---|---|
| adult | sınıflandırma ↑ | 0,7788 ± 0,0046 (5) | 0,7788 ± 0,0046 (5) | 0,7576 ± 0,0048 (5) | 0,7576 ± 0,0048 (5) |
| colic | sınıflandırma ↑ | 0,7881 ± 0,0580 (5) | 0,7882 ± 0,0588 (5) | 0,7937 ± 0,0592 (5) | 0,7937 ± 0,0592 (5) |
| eucalyptus | sınıflandırma ↑ | 0,6232 ± 0,0629 (5) | 0,6232 ± 0,0629 (5) | 0,6260 ± 0,0624 (5) | 0,6241 ± 0,0588 (5) |
| sick | sınıflandırma ↑ | 0,8514 ± 0,0193 (5) | 0,8571 ± 0,0187 (5) | 0,8734 ± 0,0170 (5) | 0,8734 ± 0,0170 (5) |
| vehicle | sınıflandırma ↑ | 0,7963 ± 0,0150 (5) | 0,7963 ± 0,0150 (5) | 0,7927 ± 0,0137 (5) | 0,7900 ± 0,0196 (5) |
| abalone | regresyon ↓ | 2,1343 ± 0,0861 (5) | 2,1343 ± 0,0861 (5) | 2,1331 ± 0,0913 (5) | 2,1338 ± 0,0889 (5) |
| auto_mpg | regresyon ↓ | 3,3252 ± 0,3163 (5) | 3,3250 ± 0,3165 (5) | 3,3103 ± 0,3319 (5) | 3,3259 ± 0,3275 (5) |
| bike_sharing | regresyon ↓ | 141,5839 ± 2,3849 (5) | 141,5839 ± 2,3849 (5) | 141,5838 ± 2,3846 (5) | 141,6138 ± 2,4018 (5) |
| california_housing | regresyon ↓ | 68889,3493 ± 896,7955 (5) | 68889,3852 ± 896,2572 (5) | 67502,3224 ± 1611,4729 (5) | 67847,3274 ± 1400,5783 (5) |
| student_performance | regresyon ↓ | 2,7157 ± 0,1625 (5) | 2,7157 ± 0,1625 (5) | 2,7929 ± 0,2193 (5) | 2,7929 ± 0,2193 (5) |

## İkincil test ölçütü (balanced accuracy / MAE)

Ortalama ± standart sapma (başarılı tohum sayısı).

| Veri seti | Görev | A | B | C | D |
|---|---|---|---|---|---|
| adult | sınıflandırma ↑ | 0,7600 ± 0,0048 (5) | 0,7600 ± 0,0048 (5) | 0,7399 ± 0,0045 (5) | 0,7399 ± 0,0045 (5) |
| colic | sınıflandırma ↑ | 0,7838 ± 0,0508 (5) | 0,7838 ± 0,0513 (5) | 0,7880 ± 0,0458 (5) | 0,7880 ± 0,0458 (5) |
| eucalyptus | sınıflandırma ↑ | 0,6208 ± 0,0643 (5) | 0,6208 ± 0,0643 (5) | 0,6213 ± 0,0635 (5) | 0,6198 ± 0,0596 (5) |
| sick | sınıflandırma ↑ | 0,8152 ± 0,0374 (5) | 0,8237 ± 0,0365 (5) | 0,8494 ± 0,0257 (5) | 0,8494 ± 0,0257 (5) |
| vehicle | sınıflandırma ↑ | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0133 (5) | 0,7976 ± 0,0136 (5) | 0,7953 ± 0,0173 (5) |
| abalone | regresyon ↓ | 1,5453 ± 0,0472 (5) | 1,5453 ± 0,0472 (5) | 1,5468 ± 0,0555 (5) | 1,5497 ± 0,0505 (5) |
| auto_mpg | regresyon ↓ | 2,5044 ± 0,1966 (5) | 2,5032 ± 0,1974 (5) | 2,5087 ± 0,2094 (5) | 2,5085 ± 0,2135 (5) |
| bike_sharing | regresyon ↓ | 106,2972 ± 1,9178 (5) | 106,2972 ± 1,9178 (5) | 106,2962 ± 1,9177 (5) | 106,3244 ± 1,9531 (5) |
| california_housing | regresyon ↓ | 49963,4017 ± 584,5002 (5) | 49960,5091 ± 584,0377 (5) | 49951,9161 ± 1075,2237 (5) | 50064,4470 ± 1041,0025 (5) |
| student_performance | regresyon ↓ | 2,0157 ± 0,1438 (5) | 2,0157 ± 0,1438 (5) | 2,0712 ± 0,1777 (5) | 2,0712 ± 0,1777 (5) |

## Süre, deneme ve maliyet

| Yöntem | Koşu | Başarısız | Ort. süre (sn) | Ort. deneme | Ort. strateji çağrısı | Toplam sağlayıcı çağrısı | Ort. maliyet (USD) |
|---|---|---|---|---|---|---|---|
| A | 50 | 0 | 2,5 | 1,00 | 0,00 | 0 | 0,0000 |
| B | 50 | 0 | 2,5 | 1,00 | 0,00 | 0 | 0,0000 |
| C | 50 | 0 | 12,5 | 3,72 | 3,88 | 210 | 0,0019 |
| D | 50 | 0 | 8,5 | 3,56 | 2,44 | 136 | 0,0012 |

## Başarısız, eksik ve yinelenen koşular

Başarısız koşu yok.

Süre sınırına takılan koşu: 0. Yakınsama uyarısı veren koşu: 0.

## Duyarlılık ve sınırlılıklar

| Karşılaştırma | Bir veri seti çıkarıldığında ortalama | california_housing/42 hariç ortalama | Dışlanan veri setleri |
|---|---|---|---|
| C − A | −%0,24 … +%0,36 | +%0,09 | yok |
| C − B | −%0,25 … +%0,28 | +%0,02 | yok |
| D − C | −%0,19 … −%0,13 | −%0,18 | yok |

- Analiz birimi veri setidir; örneklem küçüktür. Anlamsız sonuç, etkinin olmadığını göstermez.
- C, A ve B'den fazla deneme yapar; H1 eşit bütçeli bir karşılaştırma değildir.
- Süreler paylaşılan makinede paralel koşularla ölçüldü.
- Tüm sınırlılıklar `docs/deneyler/protokol.md` 11. bölümdedir.

## Kayıt

- Protokol özeti: `202f0ea628daf7646352ed930a12dce441e58583f7d33e5a93545780194a3750` (yerel kayıt, önkayıt değildir)
- Kaynak kod özeti (`src/`): `0a2e91a1528dbd4abc551ba291601ef63fe6bff928aee115fd41c954b4cfa1fc`
- Git SHA: `None`
- Python 3.12.2; numpy 2.5.4, pandas 3.1.1, scikit-learn 1.9.1, scipy 1.18.1, google-genai 3.9.0
