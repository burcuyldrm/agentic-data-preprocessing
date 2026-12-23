# Deney Protokolü Eki — Sürüm 2 Izgarası (hata düzeltmesi)

**Sürüm:** V2-1.0
**Tarih:** 2026-12-23
**Durum:** v2 kodu ile protokol tohumlarında hiçbir koşu yapılmadan yazıldı ve kilitlendi. **v1 sonuçları ise görülmüştü.**

Bu ek `protokol.md` (sürüm 1.3) belgesini değiştirmez. Özeti `experiments/protocol_lock_v2.json` dosyasındadır. Kilit yalnızca yerel bir kayıttır, önkayıt değildir.

## 1. Neden yeni ızgara

Bu, **v1 sonuçları görüldükten sonra yapılan bir hata düzeltmesidir.** v1 kodunda iki uygulama hatası bulundu. İkisi de protokol 4. bölümdeki "aynı etkiyi yapan öneri değerlendirme sayılmaz" kuralına aykırıydı:

1. `AnalysisAgent.effective_signature`, o veri setinde kesin olarak etkisiz bazı farkları (eksik değer yokken doldurma yöntemi, özellik sayısı k'yi aşmazken `selectkbest`, yalnızca sayısal ve standart ölçekli veride `variance_threshold`) yeni strateji sayıyordu.
2. `RuleBasedStrategyClient`, eksik değeri bulunmayan sütun türü için doldurma değişikliği önerebiliyordu.

v1 kayıtlarında bellek isabetli 30 D koşusunun 21'inde toplam 22, C'de 5 koşuda toplam 5 etkisiz deneme olduğu, v2 koşulmadan önce biliniyordu. Hata D'yi daha çok etkilediği için düzeltmenin **D lehine sonuç vermesi beklenir**. Bu beklenti önceden yazılmıştır.

## 2. Değişen ve değişmeyen

- **Değişen:** yalnızca `src/` kodu. v2 özeti: `f11c63816e3749e7b670a72cbfc2c9d9e914c17f466325606547de3c91ce7afb`. v1 özeti: `412614e3892916a1afd0459667b0a23c1d69cb41225ef2d8dceb14f29203c7f3`. Aradaki diğer farklar (API, erişim denetimi, hata iletileri, sonsuz değer denetimi) ön işleme ve model hesabını değiştirmemelidir; 4. bölümdeki denetim bunu sınar.
- **Değişmeyen:** veri setleri, tohumlar, bölmeler, ölçütler, deneme bütçesi, bellek eşiği ve ağırlıkları, istatistik testleri, %1 marj ve bütün karar kuralları.
- Sonuçlar `experiments/results/rule_based_v2/` klasöründedir. v1 kayıtları ve kilidi değiştirilmez.

## 3. Sonuçların konumu

- **v1 birincil sonuçtur.** H1 ve H2 hakkındaki resmî karar v1'dedir.
- v2 bir **düzeltme ve duyarlılık sürümüdür**. Aynı karar kuralları uygulanır, ama sonuç "v2 (düzeltme sonrası)" diye ayrı verilir.
- v2, v1'den farklı bir karar üretirse bu, hipotezin doğrulandığı anlamına gelmez; "karar bu hataya duyarlıdır" diye yazılır. İki sürüm her zaman birlikte raporlanır.
- v2 sonucu olumsuz çıkarsa üçüncü bir sürüm koşulmaz.

## 4. Bütünlük denetimi

A ve B tek deneme yapar, düzeltmelerden etkilenmemelidir. 100 A/B koşusunun strateji, bölme özeti, CV ve test skorları v1 ile birebir aynı olmalıdır. Değilse C/D karşılaştırması yorumlanmadan önce neden bulunur ve raporlanır.

## 5. Mekanik düşüşün belleğin katkısından ayrılması

Etkisiz denemeler artık değerlendirme sayılmadığı için D'nin deneme sayısı bellek hiçbir işe yaramasa da düşebilir. **D'nin v1'den v2'ye düşüşü tek başına belleğin katkısı sayılmaz.** Belleğin katkısı yalnızca aynı kodla koşulan C ile D arasındaki farktan okunur. Şu üç C–D farkı yan yana verilir:

1. v1, kaydedildiği gibi.
2. v1, etkisiz denemeler v2 kuralıyla sayımdan çıkarılarak (yalnızca yeniden sayım, betimsel).
3. v2.

1'den 2'ye fark sayım etkisidir. 2'den 3'e fark, boşalan hakların ve değişen erken durdurmanın etkisidir. Her adımda C de aynı biçimde yeniden sayılır.

Reddedilen öneriler değerlendirme sayılmasa da 5 haklık döngüden hak tüketir. Bu yüzden **tüketilen döngü hakkı** da C ve D için verilir. Değerlendirilen deneme azalır ama döngü hakkı azalmazsa verimlilik kazancı iddia edilmez.
