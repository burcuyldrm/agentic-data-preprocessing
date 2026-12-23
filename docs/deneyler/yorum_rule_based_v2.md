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
