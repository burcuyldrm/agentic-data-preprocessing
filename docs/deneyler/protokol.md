# Deney Protokolü (EXP-01, EXP-02, EXP-03)

**Sürüm:** 1.3
**Tarih:** 2026-12-23
**Durum:** Bu belge, protokol tohumlarıyla hiçbir A/B/C/D koşusu yapılmadan yazıldı.

Belgenin SHA-256 özeti ve UTC kilitlenme zamanı `experiments/protocol_lock.json` dosyasındadır. Koşucu özeti her sonuç kaydına ekler. Belge kilitli sürümden farklıysa uyarır ve koşuyu başlatmaz. Sonradan yapılan her değişiklik 12. bölüme gerekçesiyle yazılır ve kilide yeni kayıt olarak eklenir.

Bu kilit **yalnızca yerel bir kayıttır, önkayıt (preregistration) değildir**. Bağımsız bir kurum veya zaman damgası hizmeti tarafından doğrulanmadı. Dosyayı düzenleyebilen biri kilidi de değiştirebilir.

## 1. Araştırma soruları ve yöntemler

| Yöntem | Orkestratör modu | Strateji kaynağı | Deneme | Bellek |
|---|---|---|---|---|
| A – Sabit ön işleme | `A` | Ortanca + en sık değer + one-hot + standart ölçekleme | 1 | Yok |
| B – Tek aşamalı seçim | `B` | Eğitim profilinden kuralla tek seçim | 1 | Yok |
| C – Geri bildirimli seçim | `C` | Strateji istemcisi + CV geri bildirimi | ≤5 | Okunmaz, yazılır |
| D – Bellek destekli seçim | `D` | Bellekten en çok 3 aday, ardından C ile aynı istemci | ≤5 | Okunur, yazılır |

- **H1:** C, birincil ölçütte A'dan ve B'den daha başarılıdır.
- **H2:** D, aynı deneme bütçesiyle C'ye benzer veya daha yüksek başarıya daha az denemeyle ulaşır.

Ablasyon eşlemesi: **C − B** geri bildirimin, **D − C** belleğin katkısıdır.

C − B farkının anlamı, C'nin ilk önerisine bağlıdır. İlk öneri B'nin seçiminden farklıysa fark, geri bildirimin yanında başlangıç politikasını da içerir.

Deterministik koldaki politika ilk önerisinde B'nin çoğunluk kuralını izler. Tek fark, 0/1 kodlu sütunları çarpıklık çoğunluğuna katmamasıdır. Bu nedenle ilke olarak B'den farklı başlayabilir. Bu deneydeki 10 veri seti × 5 tohumun tamamında ilk öneri B'nin seçimiyle aynıdır (yalnızca eğitim profilinden hesaplandı, skor kullanılmadı). Dolayısıyla bu kolda C − B, ilk denemeden sonraki yinelemenin katkısıdır. Bu katkı iki şeyi birlikte içerir: ek deneme hakkı ve geri bildirimin yönlendirmesi. Aynı sayıda rastgele deneme yapan bir kontrol kolu olmadığından ikisi ayrılamaz. Gemini kolunda ilk öneri B'ye eşit olmayabilir.

Rapor, C − B farkını CV üzerinde ikiye ayırarak da verir: *(C'nin ilk denemesi − B)* ve *(C'nin en iyisi − C'nin ilk denemesi)*. İkinci terim en iyi denemeyi seçtiği için negatif olamaz ve iyimser yanlıdır. Betimseldir, hipotez kanıtı sayılmaz.

## 2. Veri setleri

### 2.1 Seçim ölçütleri

Seçim yalnızca kaynak üst verisine (boyut, tür, eksik oran, lisans) bakılarak yapıldı. Hiçbir model skoru kullanılmadı.

1. OpenML'de `active` durumda ve sürümü sabit, ya da UCI'de kimliği sabit olmalı. HTTPS ile kimlik doğrulamasız indirilebilmeli.
2. 300–50.000 satır, 5–100 özellik içeren tablosal veri olmalı. Metin, görüntü ve sentetik veri alınmaz.
3. Tek ve açık bir hedefi olmalı. Hedefte eksik değer bulunmamalı.
4. Kullanım koşulu kaynakta yazmalı. Ayrıntı yoksa bu açıkça belirtilir.
5. Beş sınıflandırma ve beş regresyon veri seti seçilmeli. Böylece bellek havuzunda her hedef için aynı görevden dört veri seti kalır.
6. Küme şunları kapsamalı: <1.000, 1.000–10.000 ve >10.000 satır; yalnızca sayısal ve karışık özellikler; eksiksiz, az eksik (<%10) ve çok eksik (>%20) veri; ikili, çok sınıflı ve dengesiz hedef.
7. Aynı kaynağın ikinci türevi alınmaz.
8. Etik sorunu bilinen setler alınmaz (Boston Housing).

### 2.2 Seçilen veri setleri

Tam kayıt (sürüm, adres, lisans, ham ve CSV SHA-256) `experiments/datasets.json` dosyasındadır.

| Ad | Kaynak | Görev | Hedef | Satır | Özellik (sayısal) | Eksik | Lisans |
|---|---|---|---|---|---|---|---|
| colic | OpenML 27 v2 | 2 sınıf | surgical_lesion | 368 | 21 (7) | %24,9 | CC BY 4.0 (UCI) |
| eucalyptus | OpenML 188 v1 | 5 sınıf | Utility | 736 | 19 (14) | %3,2 | OpenML "Public"; ayrıntı belirtilmemiş |
| vehicle | OpenML 54 v1 | 4 sınıf | Class | 846 | 18 (18) | yok | CC BY 4.0 (UCI) |
| sick | OpenML 38 v1 | 2 sınıf, dengesiz | Class | 3.772 | 29 (7) | %5,5 | CC BY 4.0 (UCI) |
| adult | OpenML 1590 v2 | 2 sınıf | class | 48.842 | 14 (6) | %0,9 | CC BY 4.0 (UCI) |
| auto_mpg | UCI 9 | regresyon | mpg | 398 | 7 (7) | %0,2 | CC BY 4.0 |
| student_performance | UCI 320 | regresyon | G3 | 649 | 30 (13) | yok | CC BY 4.0 |
| abalone | UCI 1 | regresyon | Rings | 4.177 | 8 (7) | yok | CC BY 4.0 |
| bike_sharing | UCI 275 | regresyon | cnt | 17.379 | 12 (12) | yok | CC BY 4.0 |
| california_housing | OpenML 43939 v1 | regresyon | median_house_value | 20.640 | 9 (8) | %0,1 | OpenML "public"; ayrıntı belirtilmemiş |

Özellik sayıları çıkarılan sütunlardan sonradır.

### 2.3 Çıkarılan sütunlar

| Veri seti | Sütun | Gerekçe |
|---|---|---|
| colic | outcome | Tedaviden sonra oluşan sonuç bilgisi |
| auto_mpg | car_name | Kaynakta kimlik olarak tanımlı |
| student_performance | G1, G2 | Kaynakta hedef olarak tanımlı önceki notlar |
| bike_sharing | casual, registered | Toplamları hedefe eşit |
| bike_sharing | instant, dteday | Sıra numarası ve tarih kimliği |

Bunların dışındaki eleme (sabit, tamamen boş, kimlik benzeri, >50 kategorili sütunlar) sistemin Analysis Agent'ı tarafından, yalnızca eğitim bölümüne bakılarak yapılır. Dört yöntemde de aynıdır.

### 2.4 Dışlanan yakın kopyalar

Şu setler, seçilen bir setle veya birbiriyle aynı kaynaktan geldiği için alınmadı: colic v1 (OpenML 25), adult v1 ve "census income", hypothyroid ve diğer thyroid türevleri, scikit-learn California Housing, bike sharing günlük tablo, student performance matematik tablosu. Heart Disease ailesi (heart-c, UCI 45, "comprehensive heart") projenin geliştirme sırasında kullandığı veri olduğu için tümüyle dışarıda bırakıldı.

## 3. Bölme ve değerlendirme

- **Bölme:** %80 eğitim, %20 test. Sınıflandırmada tabakalı.
- **Tohumlar:** `42, 123, 456, 789, 2024`. Sabittir, sonuçlara göre değiştirilmez. Tohum bölmeyi, CV katlarını ve modeli birlikte belirler.
- **CV:** Eğitim bölümünde 5 kat. En küçük sınıf 5'ten azsa kod kat sayısını düşürür; kullanılan sayı kaydedilir.
- **Model:** Lojistik regresyon (`max_iter=1000`) ve Ridge (`alpha=1`). Hiperparametre ayarı yapılmaz.
- **Birincil ölçüt:** Sınıflandırmada makro-F1, regresyonda RMSE.
- **İkincil ölçüt:** Balanced accuracy ve MAE.
- **Sızıntı önlemi:** Ön işleme her katın eğitim parçasında öğrenilir. Strateji yalnızca CV skoruyla seçilir. Test bölümü seçim bittikten sonra bir kez kullanılır.
- **Eşleştirme:** Dört yöntem aynı veri seti ve tohumda aynı bölmeyi kullanmalıdır. Koşucu, orkestratörün gerçekten kullandığı eğitim ve test satırlarının özetini kaydeder ve yöntemler arasında karşılaştırır. Uyuşmazlık analizi durdurur.

## 4. Deneme bütçesi

C ve D için aynıdır:

- En çok 5 deneme.
- Ardışık 2 iyileşmeyen denemede erken durdurma. Eşit skor iyileşme değildir.
- 600 saniye.
- 15 sağlayıcı çağrısı.

A ve B tasarım gereği tek deneme yapar. H1 bu nedenle eşit bütçeli bir karşılaştırma değildir. C'nin üstünlüğü daha fazla deneme yapmasından da gelebilir.

Kodun iki davranışı sayımı etkiler:

1. Daha önce denenmiş ya da bu veride aynı etkiyi yapan bir öneri reddedilir. Bu, 5 haklık döngüden bir hak tüketir ama değerlendirme sayılmaz.
2. Süre sınırı duvar saatiyle ölçülür. Sınıra takılan koşu makine yüküne bağlıdır ve ayrıca işaretlenir.

Bu nedenle iki sayı kaydedilir: **değerlendirilen deneme** (analizde kullanılan) ve **tüketilen döngü hakkı**.

## 5. Bellek protokolü

Veri-seti-dışarıda-bırak düzeni uygulanır:

1. Bir tohumun bütün C koşuları sonuçlanmadan (başarılı veya kayıtlı başarısız) o tohumun D koşuları başlamaz.
2. Veri seti *v* ve tohum *s* için havuz, *v* dışındaki veri setlerinin aynı tohumdaki C koşularının `memory_experiences` kayıtlarından kurulur.
3. Havuz yalnızca CV skoru, profil tanımlayıcıları ve strateji içerir. Test skorlarının tutulduğu `analysis_reports` tablosu kopyalanmaz.
4. Kayıtlar `datasets.json` sırasıyla eklenir. Benzerlik eşitliklerini kod çalıştırma kimliğiyle çözdüğü için bu sıra sonucu belirli kılar.
5. Her D koşusu havuzun taze bir kopyasıyla başlar. D koşuları birbirini beslemez, bu yüzden sıra sonucu etkilemez.
6. *v*'nin içerik özeti havuzda bulunursa koşu başlatılmaz. Ayrıca sistemin kendi dışlaması (`dataset_id` ve `dataset_hash`) çalışır.

Kodla uyum, `src/experience_memory/retrieval.py` ve `src/orchestration/runner.py` okunarak doğrulandı:

- Yalnızca aynı görev türü ve aynı protokol sürümü aday olur. Yani her hedefin havuzunda en çok 4 kaynak veri seti kullanılabilir.
- Benzerlik eşiği 0,80'dir. Her kaynaktan en iyi 2, toplam en çok 3 strateji alınır.
- Eşik üstünde kayıt yoksa D, C gibi davranır. İsabet oranı bu yüzden ayrıca raporlanır.
- Mod C belleği okumaz.
- Eşik ve ağırlıklar bu deney için ayarlanmaz.

**Beklenen isabet.** Benzerlik yalnızca veri profiline bağlıdır, bu yüzden model skoru görmeden hesaplanabilir (`python -m experiments.similarity_check`). Beş tohumun hepsinde 6 veri seti eşiği aşan bir kaynak bulur: eucalyptus, vehicle, auto_mpg, abalone, bike_sharing, california_housing. Diğer 4 veri seti (colic, sick, adult, student_performance) hiçbir tohumda bulmaz. Bu dördünde deterministik kolun D koşusu C ile aynı strateji dizisini izler ve fark sıfır olur. Eşik ve veri seti seçimi bu bulgu nedeniyle değiştirilmedi.

Aynı tohumun kullanılması bir sızıntı yaratmaz, çünkü kaynak ve hedef farklı veri setleridir.

## 6. Strateji istemcisi kolları

| Kol | İstemci | Durum |
|---|---|---|
| Deterministik (birincil) | `rule_based`: `RuleBasedStrategyClient`, karar kaynağı adı `rule_based_feedback`. **LLM değildir.** | Koşulacak |
| Gerçek LLM | `gemini` | Maliyet onayı bekliyor; koşulmadı |
| Duman testi | `stub`: sabit aday listesi | Yalnızca altyapı denetimi |

**Deterministik politika.** Açgözlü koordinat aramasıdır. En iyi CV skorlu stratejiden başlar ve her adımda tek bir boyutu değiştirir. İyileştiren değişiklik korunur, iyileştirmeyen geri alınır ve o boyut sıranın sonuna itilir. Hangi değişikliğin önce deneneceğini eğitim profili belirler (aykırı değer, eksik oran, çarpıklık, özellik sayısı). Test skorunu görmez.

- İki kol ayrı klasörlerde tutulur, ayrı raporlanır ve sonuçları birleştirilmez.
- Deterministik kolun sonuçları "LLM ajanının başarısı" olarak sunulamaz. Bu kol geri bildirim ve bellek *mekanizmalarını* sınar.
- Politika, ızgara başlamadan donduruldu. Deney, `src/` ağacının dondurulmuş bir kopyasını kullanır. Kopyanın SHA-256 özeti `412614e3892916a1afd0459667b0a23c1d69cb41225ef2d8dceb14f29203c7f3` değeridir. Koşucu bu özeti ve git SHA'sını her sonuç kaydına yazar. Özet değişirse aynı klasörde devam etmez.
- Deterministik kolda sağlayıcı ayarları ve yanıt önbelleği devre dışıdır. Sağlayıcı çağrısı sayısı 0 olmalıdır; değilse analiz durur.
- Gemini kolunda yedek istemciye düşme kapatılır. Aksi halde LLM ve sabit liste sonuçları karışır.
- Gemini çağrıları 0,7 sıcaklık kullanır. O kolda birebir tekrarlanabilirlik beklenmez.
- Duman testi tohumu `7`'dir. Çıktısı ayrı klasöre yazılır, sonuç sayılmaz ve protokol değişikliğine gerekçe olamaz.

## 7. Başarısız koşular

- Başarılı koşu: orkestratör `completed` döner ve sonlu bir test skoru üretir. Diğer her durum başarısızdır, kaydedilir ve başarı oranının paydasında kalır.
- Başarısız koşu sessizce yinelenmez. `--retry-failed` ile yinelenirse önceki hata kaydı saklanır ve raporlanır.
- İkili karşılaştırma, iki yöntemin de başarılı olduğu ortak tohumlarla yapılır. Ortak tohum 3'ten azsa o veri seti karşılaştırmadan çıkar ve adı raporda verilir.

## 8. İstatistik planı

**Analiz birimi veri setidir (n = 10).** Aynı veri setinin tohumları aynı satırları paylaştığı için bağımsız örneklem sayılmaz. Önce tohum ortalaması alınır.

**Ortak ölçek.** X'in Y'ye göre göreli iyileşmesi, pozitif değer X lehine olacak şekilde:

- Makro-F1: `(X − Y) / Y`
- RMSE: `(Y − X) / Y`

Bu değer her tohumda hesaplanır, sonra veri seti içinde ortalanır.

**Test.** Tek yönlü eşleştirilmiş Wilcoxon işaretli sıra testi. Dağılım, 2ⁿ işaret atamasının tamamı sayılarak kesin hesaplanır. Sıfır farklar Pratt yöntemiyle işlenir. |fark| < 10⁻⁹ sıfır sayılır.

**Etki büyüklüğü.** Eşleştirilmiş sıra-biserial korelasyon, ortalama ve ortanca göreli iyileşme, kazanma/beraberlik/kayıp sayısı.

**Güven aralığı.** Veri setleri yeniden örneklenerek 10.000 tekrarlı yüzdelik bootstrap (%95, tohum 20261223). n = 10'da bu aralık gerçekte olduğundan dar çıkabilir.

**Çoklu karşılaştırma.** H1'in iki testi Holm ile düzeltilir. H2 sıralı kapı düzeniyle test edilir (9. bölüm), bu yüzden ek düzeltme gerekmez. Diğer bütün karşılaştırmalar (görev türüne göre kırılım, süre, ikincil ölçütler, bellek isabetine göre kırılım) betimseldir ve p değeriyle iddia kurulmaz.

**Güç.** Normal dağılımlı farklarla yapılan benzetimde (4.000 tekrar, n = 10, tek yönlü) %80 güç için gereken standartlaştırılmış etki α = 0,05'te yaklaşık 0,9, α = 0,025'te yaklaşık 1,0'dır. Yalnızca büyük etkiler güvenle yakalanır. H2'nin verimlilik testlerinde en çok 6 veri seti sıfırdan farklı olabilir. Bu durumda ulaşılabilecek en küçük p değeri 1/64 ≈ 0,016'dır, yani testin gücü daha da düşüktür. Anlamsız sonuç "etki yok" demek değildir.

**Duyarlılık.** Her veri seti sırayla çıkarılarak ortalama göreli iyileşmenin aralığı verilir. D–C karşılaştırması ayrıca yalnızca bellek isabeti olan veri setlerinde betimsel olarak verilir; bu alt küme karar kuralına girmez.

## 9. Karar kuralları

α = 0,05.

### H1

Her karşılaştırma (C–A, C–B) için iki koşul aranır: Holm düzeltmeli p < 0,05 ve ortalama göreli iyileşmenin %95 bootstrap alt sınırı > 0.

- İkisi de sağlarsa: **desteklendi**
- Yalnızca biri sağlarsa: **kısmen desteklendi**
- Hiçbiri sağlamazsa: **desteklenmedi**

### H2

Eşdeğerlik marjı **δ = %1 göreli** kayıptır. Öneri formunun %2'lik anlamlı iyileşme hedefinin yarısı olarak seçildi.

1. **Başarı kapısı (aşağı olmama):** (D'nin C'ye göreli iyileşmesi + δ) için tek yönlü Wilcoxon p < 0,05 ve ortalamanın tek yönlü %95 bootstrap alt sınırı > −δ.
2. **Birincil verimlilik:** En iyi CV skoruna ulaşılan deneme sırası D'de daha düşük, tek yönlü Wilcoxon p < 0,05.
3. **İkincil verimlilik:** Toplam değerlendirilen deneme sayısı D'de daha düşük, tek yönlü Wilcoxon p < 0,05.

Karar:

- 1 ve 2 sağlanırsa: **desteklendi**
- 1 ve 3 sağlanır, 2 sağlanmazsa: **kısmen desteklendi**
- Diğer durumlar: **desteklenmedi**

En iyi skora erken ulaşmak, daha düşük bir skorda takılmaktan da kaynaklanabilir. 1. kapı bunu denetler. Ek olarak D'nin, C'nin en iyi CV skoruna ulaştığı deneme sırası betimsel olarak verilir; ulaşamayan koşular ayrı sayılır.

## 10. Öneri formu hedefleri

| Hedef | Ölçüm |
|---|---|
| Koşuların ≥%95'i başarılı | Başarılı koşu / planlanan koşu (10 × 5 × 4 = 200) |
| C, A'ya göre veri setlerinin en az yarısında ≥%2 göreli iyileşme | Tohum ortalamalı göreli iyileşmesi ≥%2 olan veri seti sayısı ≥ 5 |
| ≤5 deneme, ≤10 dakika, ≤15 LLM çağrısı | Her C ve D koşusunda en yüksek değer |

Hedefler hipotez testlerinden ayrıdır. Tutturulamayan hedef aynen raporlanır.

## 11. Bilinen sınırlılıklar

- 10 veri seti azdır, seçim rastgele değildir. Bulgular başka veri türlerine genellenemez.
- Wilcoxon testi farkların simetrik dağıldığını varsayar.
- Bellek havuzu küçüktür (hedef başına en çok 4 uyumlu kaynak). Sonuç, büyük bir belleğin değerini ölçmez.
- Bike sharing zaman bağımlıdır, rastgele bölme ileriye dönük tahmini temsil etmez.
- colic, sick, adult ve bike_sharing az sayıda yinelenen satır içerir; bunlar eğitim ve teste dağılabilir. Dört yöntemi eşit etkiler.
- colic verisindeki `surgery` özelliği hedefle yakından ilişkilidir.
- California Housing hedefi üstten kesilmiştir.
- **California Housing ve tohum 42 çakışması.** Kaynaktaki 207 eksik `total_bedrooms` değeri yapay olarak yerleştirilmiştir. Eksik satırlar, tohum 42 ile üretilen permütasyonun ilk 207 satırıyla birebir aynıdır. scikit-learn test bölümünü aynı permütasyondan seçtiği için tohum 42'de eksiklerin tamamı teste düşer, eğitimde hiç eksik kalmaz. Bu, EDA sırasında bulundu. Tohum ve veri seti değiştirilmedi. Bu tek hücre çıkarılarak üç karşılaştırmanın ortalaması betimsel olarak ayrıca verilir; karar kurallarına girmez.
- Öneri formundan sapmalar: strateji uzayı formdakinden geniştir (KNN, min-max, kırpma, satır çıkarma, özellik seçimi eklidir). Nadir kategoriler birleştirilmez, 50'den fazla kategorili sütun çıkarılır. Referansı aşamayan strateji "başarısız" diye etiketlenmez, yalnızca iyileşmeme sayılır.
- Süre ölçümleri, başka işlerin de çalıştığı paylaşılan bir makinede ve paralel koşuyla alınır. Yöntemler arasında yalnızca kabaca karşılaştırılabilir.
- Rastgele strateji seçimi kontrolü koşulmaz. Bu nedenle geri bildirimin katkısı, ek deneme yapmanın katkısından ayrılamaz.

## 12. Değişiklik günlüğü

| Sürüm | Tarih | Değişiklik | Sonuçlar görülmüş müydü? |
|---|---|---|---|
| 1.0 | 2026-12-23 | İlk sürüm | Hayır |
| 1.1 | 2026-12-23 | Kilidin yerel kayıt olduğu açıklandı. Beklenen bellek isabeti, H2 gücüne etkisi ve isabet alt kümesinin betimsel raporu eklendi. Veri seti, tohum, ölçüt, marj ve karar kuralları değişmedi. | Protokol tohumlarıyla koşu yoktu. Yalnızca `stub` duman testi (tohum 7) koşulmuştu; deneme sayıları görüldü, skorlar incelenmedi. |
| 1.2 | 2026-12-23 | Deterministik politika tanımlandı ve kaynak kod özeti eklendi. C − B yorumunun koşulları ve rastgele kontrol eksikliği yazıldı. Veri seti, tohum, ölçüt, marj ve karar kuralları değişmedi. | Hayır. Protokol tohumlarıyla koşu yoktu. |
| 1.3 | 2026-12-23 | California Housing ve tohum 42 çakışması sınırlılık olarak yazıldı, betimsel duyarlılık denetimi eklendi. Veri seti, tohum, ölçüt, marj ve karar kuralları değişmedi. | Yalnızca EDA defterindeki Yöntem A, tohum 42 skorları görülmüştü. B, C, D ve karşılaştırma sonucu yoktu. |

Izgara başladıktan sonra yapılacak değişiklikler bu tabloya **sapma** olarak ayrıca işaretlenir.
