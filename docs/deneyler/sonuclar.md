# Deney Sonuçları: `rule_based` kolu

> Bu kolda LLM kullanılmadı. Sonuçlar geri bildirim ve bellek mekanizmalarına aittir, LLM ajanının başarısı olarak yorumlanamaz.

- **H1:** desteklenmedi
- **H2:** desteklenmedi

## Sonuçların yorumu

**H1 desteklenmedi.** Geri bildirimli seçim (C), sabit ön işlemeden (A) ortalama %0,65, tek aşamalı seçimden (B) %0,57 daha iyi skor verdi. Yön olumludur, 10 veri setinin 7'sinde C öndedir. Ancak önceden yazılan iki koşul da sağlanmadı: Holm düzeltmeli p 0,074'tür ve güven aralığı sıfırı içerir. Düzeltmesiz p değerinin (0,037) 0,05'in altında olması kararı değiştirmez.

- Kazanç üç veri setinde toplanır: `sick` (A'ya göre +%3,1), `california_housing` (+%2,1) ve `eucalyptus` (+%1,4). `sick` setinin tamamında, `california_housing` setinin bütün tohumlarında ve `eucalyptus` setinin 4 tohumunda seçilen strateji aykırı değer kırpma içerir. Bu gözlem sonradan yapıldı, ayrıca sınanmadı.
- `vehicle`, `adult` ve `bike_sharing` setlerinde fark yok denecek kadar küçüktür.
- `student_performance` setinde C, A'dan %1,2 daha kötüdür. CV'de seçilen strateji teste taşınmamıştır.

**H2 desteklenmedi.** Bellekli seçim (D), C'den %1'den fazla kötü değildir; başarı koşulu sağlandı. Fakat bellek deneme tasarrufu getirmedi. En iyi skora ikisi de ortalama 2,24. denemede ulaştı, toplam deneme C'de 3,78, D'de 3,86'dır.

- Etki veri setine göre yön değiştirir. `abalone` (2,4'ten 1,0'a) ve `california_housing` setlerinde bellek en iyi skora daha erken ulaştırdı. `auto_mpg`, `bike_sharing`, `eucalyptus` ve `vehicle` setlerinde geciktirdi.
- 20 koşuda bellek eşiğin üstünde benzer kayıt bulamadı ve D, C ile birebir aynı sonucu verdi.
- D, C'nin en iyi CV skoruna 50 koşunun 12'sinde ulaşamadı.
- D'nin yararı strateji üretiminde görülür: istemciye başvuru koşu başına 3,92'den 2,38'e indi. Bu ölçüt karar kuralında yoktu. LLM kolunda çağrı tasarrufu anlamına gelebilir, ancak o kol koşulmadı.

**%2 iyileşme hedefi tutmadı.** Hedef en az 5 veri setiydi, 2 veri setinde (`sick`, `california_housing`) sağlandı.

**Süreler karşılaştırılmamalı.** `adult` setinde C ve D aynı strateji dizisini çalıştırdığı halde ortalama süreleri 97 ve 132 saniyedir. Fark, paylaşılan makinedeki yükten gelir, yöntemden değil. Yakınsama uyarısı veren 10 koşunun tümü `adult` setindedir.

**Tekrarlanabilirlik.** Tohum 42 için `adult` dışındaki 9 veri setinde dört yöntem (36 koşu) ayrı bir klasörde yeniden çalıştırıldı. Skorlar, deneme sayıları ve bölme özetleri birebir aynı çıktı.

## Öneri formu hedefleri

| Hedef | Ölçülen | Karşılandı mı? |
|---|---|---|
| Koşuların en az %95'i başarılı | 200/200 (%100,00) | evet |
| C, A'ya göre veri setlerinin en az yarısında ≥%2 iyileşme | 2/10 veri seti | hayır |
| C ve D: ≤5 deneme, ≤600 sn, ≤15 sağlayıcı çağrısı | en yüksek 5 deneme, 173,6 sn, 0 çağrı | evet |

## H1: geri bildirimin başarıya etkisi

| Karşılaştırma | n | Ortalama | %95 GA | Ortanca | Kazanma/berabere/kayıp | p | p (Holm) | Sıra-biserial | Koşul |
|---|---|---|---|---|---|---|---|---|---|
| C − A | 10 | +%0,65 | −%0,03 … +%1,39 | +%0,19 | 7/1/2 | 0,0371 | 0,0742 | 0,67 | hayır |
| C − B | 10 | +%0,57 | −%0,04 … +%1,21 | +%0,19 | 7/1/2 | 0,0371 | 0,0742 | 0,67 | hayır |

C − B farkının CV üzerindeki betimsel ayrımı: başlangıç politikası %0,00, yineleme +%0,89. Yineleme payı en iyi denemeyi seçtiği için iyimser yanlıdır.

![Göreli iyileşme](figurler/rule_based_goreli_iyilesme.png)

## H2: belleğin etkisi

| Ölçüt | Değer | Koşul |
|---|---|---|
| D − C ortalama göreli iyileşme (%95 GA) | −%0,02 (−%0,18 … +%0,17) | – |
| Aşağı olmama, δ = %1 | p = 0,0010, alt sınır −%0,16 | evet |
| En iyi skora ulaşılan deneme | C 2,24, D 2,24; azalma 0,00 (p = 0,7031, sıfırdan farklı 6 veri seti) | hayır |
| Toplam deneme | C 3,78, D 3,86; azalma −0,08 (p = 0,7188, sıfırdan farklı 6 veri seti) | hayır |

- Bellek isabeti: 30/50 koşu (abalone, auto_mpg, bike_sharing, california_housing, eucalyptus, vehicle).
- Yalnızca isabetli 6 veri setinde (betimsel): göreli iyileşme −%0,04, en iyi skora ulaşmada 0,00, toplamda −0,13 deneme azalması.
- D, C'nin en iyi CV skoruna 38/50 koşuda ulaştı (ortalama 2,08. deneme).

![Deneme sayısı](figurler/rule_based_deneme_sayisi.png)

## Birincil test ölçütü (makro-F1 / RMSE)

Ortalama ± standart sapma (başarılı tohum sayısı).

| Veri seti | Görev | A | B | C | D |
|---|---|---|---|---|---|
| adult | sınıflandırma ↑ | 0,7788 ± 0,0046 (5) | 0,7788 ± 0,0046 (5) | 0,7789 ± 0,0046 (5) | 0,7789 ± 0,0046 (5) |
| colic | sınıflandırma ↑ | 0,7881 ± 0,0580 (5) | 0,7882 ± 0,0588 (5) | 0,7937 ± 0,0649 (5) | 0,7937 ± 0,0649 (5) |
| eucalyptus | sınıflandırma ↑ | 0,6232 ± 0,0629 (5) | 0,6232 ± 0,0629 (5) | 0,6320 ± 0,0653 (5) | 0,6359 ± 0,0605 (5) |
| sick | sınıflandırma ↑ | 0,8514 ± 0,0193 (5) | 0,8571 ± 0,0187 (5) | 0,8771 ± 0,0117 (5) | 0,8771 ± 0,0117 (5) |
| vehicle | sınıflandırma ↑ | 0,7963 ± 0,0150 (5) | 0,7963 ± 0,0150 (5) | 0,7963 ± 0,0150 (5) | 0,7947 ± 0,0225 (5) |
| abalone | regresyon ↓ | 2,1343 ± 0,0861 (5) | 2,1343 ± 0,0861 (5) | 2,1287 ± 0,0829 (5) | 2,1337 ± 0,0890 (5) |
| auto_mpg | regresyon ↓ | 3,3252 ± 0,3163 (5) | 3,3250 ± 0,3165 (5) | 3,3219 ± 0,3319 (5) | 3,3207 ± 0,3313 (5) |
| bike_sharing | regresyon ↓ | 141,5839 ± 2,3849 (5) | 141,5839 ± 2,3849 (5) | 141,5842 ± 2,3783 (5) | 141,6166 ± 2,3969 (5) |
| california_housing | regresyon ↓ | 68889,3493 ± 896,7955 (5) | 68889,3852 ± 896,2572 (5) | 67429,0569 ± 1717,3204 (5) | 67743,4692 ± 1549,4594 (5) |
| student_performance | regresyon ↓ | 2,7157 ± 0,1625 (5) | 2,7157 ± 0,1625 (5) | 2,7464 ± 0,1245 (5) | 2,7464 ± 0,1245 (5) |

## İkincil test ölçütü (balanced accuracy / MAE)

Ortalama ± standart sapma (başarılı tohum sayısı).

| Veri seti | Görev | A | B | C | D |
|---|---|---|---|---|---|
| adult | sınıflandırma ↑ | 0,7600 ± 0,0048 (5) | 0,7600 ± 0,0048 (5) | 0,7598 ± 0,0047 (5) | 0,7598 ± 0,0047 (5) |
| colic | sınıflandırma ↑ | 0,7838 ± 0,0508 (5) | 0,7838 ± 0,0513 (5) | 0,7880 ± 0,0558 (5) | 0,7880 ± 0,0558 (5) |
| eucalyptus | sınıflandırma ↑ | 0,6208 ± 0,0643 (5) | 0,6208 ± 0,0643 (5) | 0,6282 ± 0,0671 (5) | 0,6322 ± 0,0624 (5) |
| sick | sınıflandırma ↑ | 0,8152 ± 0,0374 (5) | 0,8237 ± 0,0365 (5) | 0,8519 ± 0,0173 (5) | 0,8519 ± 0,0173 (5) |
| vehicle | sınıflandırma ↑ | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0133 (5) | 0,8000 ± 0,0200 (5) |
| abalone | regresyon ↓ | 1,5453 ± 0,0472 (5) | 1,5453 ± 0,0472 (5) | 1,5430 ± 0,0459 (5) | 1,5498 ± 0,0505 (5) |
| auto_mpg | regresyon ↓ | 2,5044 ± 0,1966 (5) | 2,5032 ± 0,1974 (5) | 2,5089 ± 0,1984 (5) | 2,5079 ± 0,1982 (5) |
| bike_sharing | regresyon ↓ | 106,2972 ± 1,9178 (5) | 106,2972 ± 1,9178 (5) | 106,2926 ± 1,9133 (5) | 106,3402 ± 1,9360 (5) |
| california_housing | regresyon ↓ | 49963,4017 ± 584,5002 (5) | 49960,5091 ± 584,0377 (5) | 49863,7735 ± 1112,8220 (5) | 49803,0727 ± 873,5747 (5) |
| student_performance | regresyon ↓ | 2,0157 ± 0,1438 (5) | 2,0157 ± 0,1438 (5) | 2,0369 ± 0,1121 (5) | 2,0369 ± 0,1121 (5) |

## Süre, deneme ve maliyet

| Yöntem | Koşu | Başarısız | Ort. süre (sn) | Ort. deneme | Ort. strateji çağrısı | Toplam sağlayıcı çağrısı | Ort. maliyet (USD) |
|---|---|---|---|---|---|---|---|
| A | 50 | 0 | 1,7 | 1,00 | 0,00 | 0 | – |
| B | 50 | 0 | 1,7 | 1,00 | 0,00 | 0 | – |
| C | 50 | 0 | 11,4 | 3,78 | 3,92 | 0 | – |
| D | 50 | 0 | 15,5 | 3,86 | 2,38 | 0 | – |

## Başarısız, eksik ve yinelenen koşular

Başarısız koşu yok.

Süre sınırına takılan koşu: 0. Yakınsama uyarısı veren koşu: 10.

## Duyarlılık ve sınırlılıklar

| Karşılaştırma | Bir veri seti çıkarıldığında ortalama | california_housing/42 hariç ortalama | Dışlanan veri setleri |
|---|---|---|---|
| C − A | +%0,38 … +%0,85 | +%0,70 | yok |
| C − B | +%0,37 … +%0,77 | +%0,63 | yok |
| D − C | −%0,10 … +%0,03 | −%0,03 | yok |

- Analiz birimi veri setidir; örneklem küçüktür. Anlamsız sonuç, etkinin olmadığını göstermez.
- C, A ve B'den fazla deneme yapar; H1 eşit bütçeli bir karşılaştırma değildir.
- Süreler paylaşılan makinede paralel koşularla ölçüldü.
- Tüm sınırlılıklar `docs/deneyler/protokol.md` 11. bölümdedir.

## Kayıt

- Protokol özeti: `202f0ea628daf7646352ed930a12dce441e58583f7d33e5a93545780194a3750` (yerel kayıt, önkayıt değildir)
- Kaynak kod özeti (`src/`): `412614e3892916a1afd0459667b0a23c1d69cb41225ef2d8dceb14f29203c7f3`
- Git SHA: `293f2e1db0edaab0cb9f265403c35feaf631a067` (kaydedilmemiş değişiklikler vardı)
- Python 3.12.2; numpy 2.5.4, pandas 3.1.1, scikit-learn 1.9.1, scipy 1.18.1, google-genai 3.9.0
