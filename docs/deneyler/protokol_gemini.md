# Deney Protokolü Eki — Gemini Kolu

**Sürüm:** G-1.0
**Tarih:** 2026-12-23
**Durum:** Protokol tohumlarıyla hiçbir Gemini koşusu yapılmadan yazıldı. Yalnızca `experiments/protocol_lock_gemini.json` dosyasında özeti varsa geçerlidir; koşucu kilit yoksa veya belge değiştiyse başlamaz.

Bu belge `protokol.md` (sürüm 1.3) belgesine ektir ve onu değiştirmez. Burada yazmayan her konuda sürüm 1.3 geçerlidir. Kilit yerel bir kayıttır, önkayıt değildir. Mevcut `protocol_lock.json` değiştirilmez.

## 1. Bu ek yazılırken bilinenler

- Deterministik kolun (`rule_based`) 200 koşusunun sonuçları **görülmüştü**. O kolda H1 ve H2 desteklenmedi.
- Aynı kayıtlar üzerinde keşifsel tanı (`tani_h1_h2.md`) yapılıyordu. Veri setlerinin iyileşme payı da görülmüştü.
- Gemini koluna ait hiçbir C/D karşılaştırma sonucu görülmedi. Uygulama geliştirilirken 11 Gemini çağrısı yapılmıştı; 3'ü sağlayıcının geçici 503 hatasıyla sonuçsuz kaldı. Yeniden deneme sayısı bu yüzden 4 seçildi.
- v2 hata düzeltmesi ızgarası (`protokol_v2_ek.md`) bu ek yazılırken koşuyordu.

Bu nedenle ek, veri setlerini hiç görmemiş bir araştırmacının yazacağı kadar bağımsız değildir. Yanlılığı sınırlamak için veri seti, tohum, ölçüt, marj, bellek eşiği, istatistik testi ve karar kuralları **aynen korunur**. Hiçbiri deterministik kolun sonucuna göre değiştirilmez.

## 2. Sabit ayarlar

| Ayar | Değer |
|---|---|
| Model | `gemini-3.5-flash-lite` (`LLM_MODEL`) |
| Sıcaklık | 0 (`LLM_TEMPERATURE=0`) |
| Fiyat (1M token) | girdi 0,30 USD; çıktı 2,50 USD (düşünme dahil) |
| Kaynak kod özeti (`src/`) | `0a2e91a1528dbd4abc551ba291601ef63fe6bff928aee115fd41c954b4cfa1fc` (v2 ızgarasından tek farkı: SDK zaman aşımı ve bağlantı hatalarının yeniden denenmesi) |
| Sağlayıcıya gönderilen tohum | Koşunun tohumu |
| Yedek istemci | Kapalı |
| Yanıt önbelleği | Kapalı (`LLM_CACHE_PATH` boş) |
| Yeniden deneme | Geçici hatada en çok 4 (`LLM_MAX_RETRIES=4`). Her girişim bütçeden sayılır. |
| Koşu başına çağrı | En çok 15 |
| **Toplam çağrı** | **En çok 500**; önceki 11 çağrı, pilot, başarısız ve yinelenen girişimler dahil |
| **Toplam maliyet** | **En çok 1 USD**; önceki çağrılar dahil. Hangi sınıra önce ulaşılırsa koşu orada durur. |
| Eşzamanlılık | 1 işçi |
| Sonuç klasörü | `experiments/results/gemini/` |

**Düzeltme.** `protokol.md` 6. bölümde Gemini sıcaklığı 0,7 yazıyor. Dondurulmuş kodda varsayılan 0'dır ve bu kolda 0 kullanılır. Kilit bozulmasın diye eski belge değiştirilmedi. Sıcaklık 0 birebir tekrarlanabilirliği garanti etmez.

Koşucu bu ayarları kendisi yazar ve her koşuda istemcinin gerçek ayarlarını denetler. Farklıysa çağrı yapmaz. İlk çağrıdan sonra kod, istem veya model değiştirilmez. Model adına sağlayıcıda erişilemiyorsa koşu başlamaz; başka modele sessizce geçilmez.

## 3. A ve B koşuları

**Karar: eski A/B kayıtları yeniden kullanılmaz; A ve B yeni dondurulmuş kodla yeniden koşulur.**

- A ve B hiç LLM çağrısı yapmaz. Yeniden koşmanın bütçeye etkisi sıfırdır.
- Gemini kolunun kodu eski dondurulmuş koddan farklı olacaktır (sağlayıcı hata düzeltmeleri vb.). Eski A/B ile yeni C/D karşılaştırılırsa yöntem farkına kod farkı karışır.
- Koşucu, tek klasörde tek kod özeti ister.

Yeni A/B skorları eskileriyle karşılaştırılır. Fark çıkarsa kod değişikliği ön işlemeyi etkilemiş demektir. Fark, C/D sonuçlarına bakılmadan önce açıklanır ve raporlanır.

Deterministik kolun C kayıtları Gemini D koşularının havuzuna **girmez**. Havuz yalnızca aynı tohumun Gemini C koşularından kurulur.

## 4. Koşu sırası ve bütçe

Sıra, hiçbir Gemini sonucu görülmeden sabitlendi. Tohum tohum **tam bloklar** koşulur:

1. Tohum sırası protokoldeki sıradır: **42 → 123 → 456 → 789 → 2024**.
2. Blok = bir tohumdaki 10 veri seti × (A, B, C, D). Önce A, B ve C, sonra D koşulur.
3. Blok içinde veri seti sırası `datasets.json` sırasıdır: colic, eucalyptus, vehicle, sick, adult, auto_mpg, student_performance, abalone, bike_sharing, california_housing.

Veri seti veya tohum, beklenen etkiye göre öne alınmaz. Tam blok seçilmesinin nedeni, bütçe bittiğinde bütün veri setlerinin ve C–D çiftlerinin eşit sayıda tohumla temsil edilmesidir.

**Durma kuralları**

- Yeni blok yalnızca kalan bütçe ≥ 100 çağrı ise başlar. Hatasız bir blokta en çok 20 koşu × 5 deneme = 100 çağrı yapılır. Başlamış blok bu koşula bakılmadan sürdürülür.
- Yeni koşu yalnızca harcanan + 15 ≤ 500 ise başlar. Çağrı sınırı bu yüzden aşılmaz, ama 485 çağrı aşıldıktan sonra yeni koşu başlamaz. Hatasız en kötü durumda (blok başına 100 çağrı) veya önceki çağrılar yüksekse beşinci blok bu nedenle tamamlanamayabilir.
- Token sayısından hesaplanan toplam maliyete, o ana kadarki en pahalı koşunun maliyeti (en az 0,02 USD) eklendiğinde 1 USD aşılıyorsa yeni koşu başlamaz.
- Ana ızgaranın bütçesi 500 − 11 − (pilotta harcanan) çağrıdır.
- Bütçe bitince koşu durur. Ek bütçe, sonuçlara bakıldıktan sonra istenmez.
- Ara analiz yapılmaz. Skorlar, durma gerçekleşmeden incelenmez; yalnızca çağrı sayısı ve hata durumu izlenir.

**Beklenti.** Deterministik koldaki öneri sayıları (C 3,92; D 2,38) geçerli olsaydı blok başına yaklaşık 63, toplam yaklaşık 315 çağrı gerekirdi. LLM daha çok öneri isteyebilir. Hatasız en kötü durum 500'dür.

**Bütçe yetmezse**

| Tamamlanan blok | Yapılacak analiz |
|---|---|
| 5 | Planlanan analiz |
| 3 veya 4 | Aynı testler, yalnızca tamamlanan bloklarla. Eksik tohum sayısı sonucun yanında verilir. |
| 0–2 | Hipotez kararı **verilmez** (protokolün en az 3 ortak tohum koşulu). Yalnızca betimsel sonuç. |

Yarım kalan blok doğrulayıcı analize alınmaz. Kayıtları saklanır ve raporlanır.

## 5. Sağlayıcı hataları

- Bir önerisi sağlayıcı hatasıyla (zaman aşımı, 4xx/5xx, bağlantı) sonuçsuz kalan ve bu yüzden biten koşu `saglayici_hatasi` olarak işaretlenir. O ana kadar geçerli bir test skoru üretmiş olsa bile **"LLM başarısı" değildir**: başarı oranının paydasında kalır, payına girmez ve eşleştirilmiş karşılaştırmaya alınmaz.
- Geçersiz JSON veya izin dışı strateji sağlayıcı hatası değildir. LLM'in kendi başarısızlığıdır ve sonucuyla birlikte analizde kalır.
- Sağlayıcı hatasıyla biten C koşusu, aynı tohumun D koşuları başlamadan **bir kez** yinelenebilir; D koşusu da blok kapanmadan bir kez yinelenebilir. Eski kayıt ve çağrıları saklanır, bütçeden düşülür. Geçerli biten koşu skoru nedeniyle asla yinelenmez.
- Yineleme de hatayla biterse o C koşusu havuza girmez ve bu durum etkilenen D koşularında belirtilir.
- Koşunun 15 çağrılık bütçesi veya 600 saniyelik süresi biterken en az bir çağrı başarısız olmuşsa koşu yine `saglayici_hatasi` sayılır.
- Yedek istemci kapalıdır. Yine de kullanıldığı saptanan koşu `yedek_istemci` diye işaretlenir ve LLM başarısı sayılmaz.
- İstek, kimlik, ödeme veya kota hatasıyla (400, 401, 402, 403, 404, 429) biten koşudan sonra ızgara durur. Art arda 3 koşu sağlayıcı hatasıyla biterse de durur.
- Durma, skorlara bakılmadan aynı komutla sürdürülür. Başarısız çağrı sayısı ve hata kodları her kayıtta ayrı alandadır.
- Maliyet, yanıtların bildirdiği token sayısından hesaplanır. Yanıtsız kalan çağrılar 0 USD sayılır; sağlayıcı bunları ücretlendirirse gerçek maliyet biraz yüksek olur.

Sınırlılık: Hatalar zor veri setlerinde yoğunlaşırsa dışlama yanlılık yaratabilir. Bu yüzden veri seti başına hata sayısı ayrıca verilir.

## 6. Analiz ve karar

- `protokol.md` 8. ve 9. bölümler aynen uygulanır: veri seti düzeyinde n = 10, kesin Pratt-Wilcoxon, H1'de Holm, H2'de %1 marjlı sıralı kapı, α = 0,05.
- Gemini kolu ayrı raporlanır. Deterministik kolla birleştirilmez. İki kolun p değerlerinden "biri destekledi" diye sonuç çıkarılmaz; ikisi de yazılır.
- Gemini − deterministik karşılaştırması yalnızca betimseldir.
- C − B farkı bu kolda Gemini'nin **ilk önerisini** de içerir. Protokol 1. bölümdeki ayrıştırma bu yüzden önemlidir.
- Bellek isabeti veri profiline bağlı olduğu için yine 6 veri setinde beklenir. İsabet olmayan 4 veri setinde C ve D aynı görevi yapar. Aradaki fark belleğin etkisi değil, LLM'in tekrar değişkenliğidir ve ayrıca verilir.
- Tanıda bulunan yapısal sınırlar (dar iyileşme payı, az deneme) bu kolda da geçerlidir. Olumsuz sonuç yine olasıdır ve aynen raporlanır.

## 7. Pilot ve çalıştırma

Pilot yalnızca tohum 7 ile koşulur (protokol tohumları kullanılmaz) ve en çok 30 çağrı yapar. Çağrıları ve maliyeti ortak bütçeden düşülür. Sonuç sayılmaz; veri seti, model veya karar kuralı değişikliğine gerekçe olamaz. Pilotta bulunan bir kod hatası düzeltilirse `src/` özeti değişir, bu ek yeni sürümle yeniden kilitlenir.

```bash
# LLM_PROVIDER=gemini ve LLM_API_KEY ortamda tanımlı olmalı.
# Pilot
python -m experiments.run_grid --client gemini --smoke --datasets auto_mpg abalone \
  --confirm-cost --max-total-calls 30 --prior-calls 11 --prior-usd <önceki USD> --workers 1

# Kilit (proje sahibinin onayından sonra, ana ızgaradan önce)
python -m experiments.gemini --lock "G-1.0: ana ızgaradan önce kilitlendi"

# Ana ızgara: tohum sırası ve bloklar koşucudadır; durursa aynı komutla sürer
python -m experiments.run_grid --client gemini --confirm-cost --max-total-calls 500 \
  --prior-calls <11 + pilot> --prior-usd <önceki + pilot USD> --workers 1

python -m experiments.analyze experiments/results/gemini
```

Süreç bir koşunun ortasında zorla kapatılırsa o koşunun çağrıları kaydedilmez. Bu durumda `--prior-calls` en az 15 artırılarak sürdürülür.
