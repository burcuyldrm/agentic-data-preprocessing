# Gemini kolu: yorum

Bu belge elle yazıldı. Sayıların kaynağı: [`sonuclar_gemini.md`](sonuclar_gemini.md) (otomatik üretilir). Kurallar koşudan önce [protokol ekinde](protokol_gemini.md) kilitlendi.

**Sonuç:** Gerçek LLM ile de H1 ve H2 **desteklenmedi**.

## Koşu kaydı

- 200/200 koşu tamamlandı. C ve D'nin 100 koşusu da geçerli LLM koşusudur; hiçbirinde yedek istemci kullanılmadı.
- Izgarada 346 sağlayıcı çağrısı yapıldı. 30'u geçici hatayla sonuçsuz kaldı ve yinelendi. Izgaranın hesaplanan maliyeti 0,154 USD'dir.
- Geliştirme, pilot ve ızgara birlikte 373 çağrı ve yaklaşık 0,17 USD. Sınırlar 500 çağrı ve 1 USD idi. Geliştirme çağrılarının maliyeti tahmindir (0,01 USD).
- Kod: `68e7443` sürümündeki `src/`, yalnızca `src/llm_client.py` `eacd2b2` sürümünden (bağlantı hatalarının yinelenmesi).

## Kural tabanlı politikayla karşılaştırma (betimsel)

Bu karşılaştırma için hipotez testi yapılmadı. A ve B sonuçları iki kolda aynıdır.

| Ölçüt | Kural tabanlı v2 | Gemini |
|---|---|---|
| C − A | +%0,65 | +%0,05 |
| C − B | +%0,57 | −%0,02 |
| D − C | +%0,03 | −%0,17 |
| Toplam deneme, C / D | 3,78 / 3,80 | 3,72 / 3,56 |
| En iyiye ulaşma, C / D | 2,26 / 2,42 | 2,08 / 1,92 |
| ≥%2 iyileşen veri seti | 2/10 | 2/10 |

LLM bu düzende basit kurallardan daha iyi strateji seçmedi.

D, C'den az sağlayıcı çağrısı yaptı (136'ya karşı 210). Bellekten gelen 69 deneme LLM'ye sorulmadan yapıldığı için bu beklenen bir sonuçtur. Ölçüt karar kuralında yoktu ve D'nin test başarısı ortalamada biraz daha düşüktü (−%0,17; %95 GA −%0,30 … −%0,05). Verimlilik kanıtı sayılmaz.

## Neden kazanç olmadı? (keşifsel)

Aşağıdakiler sonuçlar görüldükten sonra çıkarıldı ve kararı değiştirmez.

- LLM, A'nın sade stratejisini (ortanca, standart ölçekleme, one-hot, aykırı değer işlemi yok) **50 C koşusunun hiçbirinde önermedi**. En sık öneriler aykırı değer kırpma içeriyordu.
- Bu yüzden 18/50 koşuda C'nin bulduğu en iyi CV skoru bile A'nınkinden düşük kaldı. C, A'yı başlangıç noktası olarak denemediği için kötüleşmeye karşı korumasızdır.
- İlk öneri, B'ye göre CV'de `adult` setinde %3,3, `student_performance` setinde %4,2 daha kötüydü ve sonraki denemeler bunu kapatmadı. `california_housing` (+%2,6) ve `sick` (+%2,3) setlerinde ise daha iyiydi.
- Akla yatkın açıklama, kırpmanın bazı setlerde bilgi taşıyan uç değerleri silmesidir. Ayrıca sınanmadı.

Doğal bir sonraki adım, döngüye önce A stratejisini denetmektir. Bu değişiklik **uygulanmadı**: sonuçları gördükten sonra protokolü değiştirmek olurdu ve yeni veri setleriyle ayrı bir deney gerektirir.

## Sınırlar

- Tek model (`gemini-3.5-flash-lite`), tek istem ve 0 sıcaklık kullanıldı. Diğer LLM'lere genellenemez.
- Sağlayıcı model sürümünü değiştirebilir; aynı sonuçların yeniden üretileceği garanti değildir.
- Diğer sınırlar kural tabanlı koldakiyle aynıdır ([protokol](protokol.md), bölüm 11).
