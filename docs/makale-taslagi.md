# Makale Taslağı

> Taslak, 24 Aralık 2026. Hedef dergi veya konferans seçilmedi, hakem değerlendirmesinden geçmedi.

## Ön İşleme Stratejisi Seçiminde Performans Geri Bildirimi ve Deneyim Belleği: Kural Tabanlı Bir Politika ve Bir LLM ile Ablasyon Çalışması

**Burcu Yıldırım**

### Öz

LLM tabanlı veri bilimi ajanlarında geri bildirim ve bellek sıkça birlikte kullanılır, bu yüzden her birinin katkısını ayırmak zordur. Bu çalışma iki mekanizmayı, model ve deneme bütçesi sabitken tablosal veri ön işlemesinde inceler. Dil modelinin değişkenliğini dışarıda bırakmak için birincil deneyde öneriler kural tabanlı bir politikayla üretildi; aynı düzen ardından gerçek bir LLM ile yinelendi. Dört yöntem (sabit ön işleme, tek aşamalı seçim, geri bildirimli seçim, bellek destekli seçim) on açık veri setinde beş tohumla karşılaştırıldı (kol başına 200 koşu).

Geri bildirimli seçim, sabit ön işlemeye göre ortalama %0,65 (%95 GA: −%0,03 … +%1,39) iyileşme verdi; fark düzeltme sonrasında anlamlı değildi (Holm p = 0,074). Bellek, başarıda %1'lik aşağı olmama sınırını sağladı, fakat deneme sayısını azaltmadı. İki hipotez de desteklenmedi; sonradan bulunan bir uygulama hatası düzeltilip deney yinelendiğinde de karar değişmedi. Keşifsel analiz, kazanç payının dar olduğunu ve rastgele aramanın politikaya yakın sonuç verdiğini gösterdi. LLM kolunda da hipotezler desteklenmedi (sabit ön işlemeye göre +%0,05). Bulgular tek bir LLM ve tek bir istemle sınırlıdır.

**Anahtar kelimeler:** AutoML, veri ön işleme, özdenetim, deneyim belleği, çok ajanlı sistemler

### 1. Giriş

Ön işleme seçimi veri setine bağlıdır ve çoğunlukla deneme yanılmayla yapılır. AutoML sistemleri bu seçimi model ve hiperparametre aramasıyla birlikte çözer [5]; meta öğrenme, aramayı geçmiş veri setlerinden yararlanarak başlatır [2]. Son dönemde LLM ajanları geri bildirim [7] ve geçmiş deneyim [3], [8] kullanarak benzer görevleri üstlendi.

Bu çalışma şunu sorar: sabit bir deneme bütçesinde (i) çapraz doğrulama geri bildirimi başarıyı artırır mı, (ii) başka veri setlerinden gelen deneyim aynı başarıya daha az denemeyle ulaştırır mı?

Katkılar:

1. Geri bildirim ve belleği ayrı ayrı açıp kapatan, aynı bölmeleri kullanan bir deney düzeni.
2. Test skorunu bellekten ve strateji seçiminden ayıran, testlerle denetlenen bir uygulama.
3. Karar kuralları koşulardan önce yazılmış, olumsuz sonuçları da içeren bir değerlendirme.

### 2. İlgili çalışmalar

- **Ön işleme önerisi:** PRESISTANT, dönüşümlerin sınıflandırıcıya etkisini meta öğrenmeyle tahmin eder [1].
- **Meta öğrenmeyle AutoML:** Auto-sklearn, veri seti özelliklerine göre başlangıç yapılandırmaları seçer [2].
- **LLM ajanları:** DS-Agent vaka tabanlı akıl yürütme [3], Data Interpreter dinamik planlama [4], MLCopilot geçmiş deneyim [8] kullanır.
- **Özdenetim:** Reflexion, sözlü geri bildirimi sonraki denemelere taşır [7].
- **Sızıntı:** Değerlendirme verisinin seçime karışması sonuçları iyimser kılar [6].

### 3. Yöntem

#### 3.1 Karşılaştırılan yöntemler

| Yöntem | Strateji kaynağı | Deneme | Bellek |
|---|---|---|---|
| A | Sabit: ortanca, en sık değer, one-hot, standart ölçekleme | 1 | Yok |
| B | Eğitim profilinden tek kural seçimi | 1 | Yok |
| C | Politika ve CV geri bildirimi | ≤5 | Yalnızca yazar |
| D | Önce bellekten en çok 3 strateji, sonra C'nin politikası | ≤5 | Okur ve yazar |

C − B geri bildirimin, D − C belleğin katkısını verir. Bu veri setlerinde politikanın ilk önerisi B ile aynıdır; dolayısıyla C − B yinelemenin etkisidir. Yineleme, hem geri bildirimi hem ek deneme hakkını içerir.

#### 3.2 Politika

Politika açgözlü koordinat aramasıdır. En iyi CV skorlu stratejiden başlar, her adımda bir boyutu değiştirir, iyileştirmeyen değişikliği geri alır. Boyutların sırasını eğitim profili belirler. Politika bir dil modeli **değildir**.

#### 3.3 Bellek

Veri setleri sekiz tanımlayıcıyla (boyut, sayısal oran, eksik oranı, dengesizlik, aykırı değer, çarpıklık, kardinalite) temsil edilir. Ağırlıklı benzerliği 0,80'i aşan kayıtlardan strateji alınır. Hedef veri setinin kendi kayıtları havuza girmez. Eşik ve ağırlıklar bu deney için ayarlanmadı.

#### 3.4 Deney düzeni

Beş sınıflandırma ve beş regresyon seti kullanıldı (368–48.842 satır). Her tohumda verinin %20'si test için ayrıldı; stratejiler kalan bölümde 5 katlı CV ile seçildi. Modeller lojistik regresyon ve Ridge'dir. Birincil ölçütler makro-F1 ve RMSE'dir. Test bölümü seçimden sonra bir kez kullanıldı.

Analiz birimi veri setidir (n = 10). Göreli iyileşmeler kesin tek yönlü Wilcoxon testiyle, güven aralıkları bootstrap ile hesaplandı. H1 için hem Holm düzeltmeli p < 0,05 hem de alt sınırı sıfırın üstünde bir güven aralığı arandı. H2 için önce %1'lik aşağı olmama sınırı, ardından deneme sayısında azalma arandı. Protokol yerel olarak kilitlendi, bağımsız önkayıt yapılmadı ([tam metin](deneyler/protokol.md)).

### 4. Bulgular

#### 4.1 Birincil sonuçlar (v1)

| Karşılaştırma | Ortalama | %95 GA | Kazanma/berabere/kayıp | Holm p | Sıra-biserial |
|---|---|---|---|---|---|
| C − A | +%0,65 | −%0,03 … +%1,39 | 7/1/2 | 0,074 | 0,67 |
| C − B | +%0,57 | −%0,04 … +%1,21 | 7/1/2 | 0,074 | 0,67 |

**H1 desteklenmedi.** Önceden hedeflenen %2'lik iyileşme 10 veri setinin 2'sinde görüldü (`sick`, `california_housing`).

**H2 desteklenmedi.** D'nin C'ye göre ortalama farkı −%0,02'dir (%95 GA: −%0,18 … +%0,17) ve aşağı olmama koşulunu sağlar (p = 0,001). En iyi skora iki yöntem de ortalama 2,24. denemede ulaştı. Toplam deneme C'de 3,78, D'de 3,86'dır. Bellek 30/50 koşuda benzer kayıt buldu; diğer 20 koşuda D, C ile aynı sonucu verdi.

Karar kuralında yer almayan bir gözlem olarak, politikaya başvuru koşu başına 3,92'den 2,38'e indi; bu bir verimlilik kanıtı sayılmaz.

Veri seti bazında skorlar [sonuç belgesindedir](deneyler/sonuclar.md).

#### 4.2 Hata düzeltmesi sonrası duyarlılık (v2)

v1 sonuçları görüldükten sonra, etkisiz bazı değişikliklerin yeni deneme sayıldığı bulundu. Hata D'yi daha çok etkilediği için düzeltmenin D lehine olması bekleniyordu; bu, yeniden koşudan önce yazıldı. Beklenti gerçekleşmedi: C − A +%0,65 ve C − B +%0,57 (Holm p = 0,074), D − C +%0,03; toplam deneme C'de 3,78, D'de 3,80, en iyiye ulaşma C'de 2,26, D'de 2,42. Birincil sonuç v1 olarak kalır ([v2 ayrıntısı](deneyler/sonuclar_rule_based_v2.md)).

#### 4.3 Keşifsel tanı

Aşağıdakiler v1 kayıtları üzerinde sonradan yapıldı, çoklu karşılaştırma düzeltmesi içermez ve hipotez kanıtı değildir ([tam analiz](deneyler/tani_h1_h2.md)).

| Soru | Gözlem |
|---|---|
| Ne kadar iyileşme mümkündü? | Katalogdaki en iyi strateji CV'de ortalama %1,87 kazandırıyordu; C %0,92 buldu |
| Geri bildirim ne kattı? | 45 veri seti–tohum çiftinde ilk denemeye göre ortalama CV kazancı: politika %0,88, geri bildirimsiz %0,81, rastgele %0,78 |
| CV kazancı teste taşındı mı? | Seçimi değişen 30 koşunun 17'sinde |
| Benzerlik aktarılabilirliği gösterdi mi? | Zayıf: strateji sıralaması uyumuyla korelasyon 0,26 (20 çift) |
| H2 sınanabilir miydi? | Toplam denemede ulaşılabilecek en küçük p 0,0625; birincil verimlilik ölçütünde 0,031 |

#### 4.4 Gerçek LLM kolu

Aynı düzen `gemini-3.5-flash-lite` ile yinelendi (200/200 koşu, 346 çağrı, 0,154 USD, yedek istemci kullanımı yok). C − A +%0,05 (%95 GA: −%0,99 … +%1,02), C − B −%0,02 (−%1,01 … +%0,88); ikisinde de Holm p = 0,63. D − C −%0,17 (−%0,30 … −%0,05) ile aşağı olmama sınırını sağladı. Toplam deneme C'de 3,72, D'de 3,56 (p = 0,31), en iyiye ulaşma 2,08 ve 1,92 (p = 0,38). **H1 ve H2 bu kolda da desteklenmedi.**

Keşifsel olarak, LLM sabit ön işleme stratejisini 50 C koşusunun hiçbirinde önermedi ve 18 koşuda C'nin en iyi CV skoru A'nın altında kaldı ([yorum](deneyler/yorum_gemini.md)).

### 5. Tartışma

Kazançlar az sayıda veri setinde toplandı. Bu setlerde seçilen stratejiler çoğunlukla aykırı değer kırpma içeriyordu; bu sonradan yapılmış bir gözlemdir. Keşifsel tanı, C'nin kazancının büyük bölümünün geri bildirimin yönlendirmesinden değil, birden fazla deneme yapmaktan gelmiş olabileceğine işaret eder.

Bellek C'den farklı stratejiler denedi, fakat etkisinin yönü veri setine göre değişti. Profil benzerliği veri setlerini ayırt ediyor, ama hangi stratejinin işe yarayacağını güvenilir biçimde söylemiyor. Tasarımın H2'yi doğrulama gücü baştan düşüktü. Bu, H2'nin doğru olduğu anlamına gelmez: D gözlenen ortalamalarda da daha az denemedi.

### 6. Geçerliliğe yönelik tehditler

- **Sonradan düzeltme:** v2 ve tanı, sonuçlar görüldükten sonra tasarlandı.
- **Kontrol eksikliği:** Aynı sayıda rastgele deneme yapan bir deney kolu yoktur; 4.3'teki rastgele arama yalnızca CV üzerinde bir benzetimdir. Geri bildirimin etkisi ek denemeden ayrılamaz.
- **Güç:** On veri setiyle yalnızca büyük etkiler güvenle yakalanır; anlamsız sonuç etkinin yokluğunu göstermez.
- **Kapsam:** Yalnızca iki doğrusal model ve tablosal veri kullanıldı. Bellek havuzunda hedef başına en fazla dört kaynak vardı.
- **Genellenebilirlik:** 4.1–4.3'teki politika kural tabanlıdır. LLM kolu tek model, tek istem ve 0 sıcaklıkla koştu; diğer LLM ajanlarına genellenemez.
- **Süre:** Koşular paylaşılan makinede paralel yapıldı; süreler karşılaştırılamaz.

### 7. Sonuç

Bu düzende geri bildirim küçük ve istatistiksel olarak desteklenmeyen bir iyileşme verdi, bellek ise deneme tasarrufu sağlamadı. Karar, bulunan uygulama hatası düzeltildiğinde ve öneriler gerçek bir LLM'den geldiğinde de aynı kaldı. Öncelikli adım, yeni veri setleri üzerinde eşit bütçeli rastgele seçim kontrolüdür.

### Veri ve kod

Ham veri setleri depoda dağıtılmaz; `python -m experiments.download_datasets` ile indirilip doğrulanır. Veri setlerinin kaynağı, lisansı ve SHA-256 özetleri `experiments/datasets.json` dosyasındadır. Çalıştırma adımları [deney koşucusu](../experiments/README.md) belgesindedir. Depo için henüz lisans seçilmedi.

### Kaynaklar

[1] Bilalli, B., Abelló, A., Aluja-Banet, T., & Wrembel, R. (2019). PRESISTANT: Learning based assistant for data pre-processing. Data & Knowledge Engineering, 123, 101727. https://arxiv.org/abs/1803.01024

[2] Feurer, M., Klein, A., Eggensperger, K., Springenberg, J., Blum, M., & Hutter, F. (2015). Efficient and robust automated machine learning. Advances in Neural Information Processing Systems, 28, 2962–2970.

[3] Guo, S., Deng, C., Wen, Y., Chen, H., Chang, Y., & Wang, J. (2024). DS-Agent: Automated data science by empowering large language models with case-based reasoning. Proceedings of the 41st International Conference on Machine Learning, PMLR 235, 16813–16848.

[4] Hong, S., Lin, Y., Liu, B., vd. (2024). Data Interpreter: An LLM agent for data science [Ön baskı]. arXiv. https://arxiv.org/abs/2402.18679

[5] Hutter, F., Kotthoff, L., & Vanschoren, J. (Eds.). (2019). Automated machine learning: Methods, systems, challenges. Springer. https://doi.org/10.1007/978-3-030-05318-5

[6] Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. ACM Transactions on Knowledge Discovery from Data, 6(4), 1–21. https://doi.org/10.1145/2382577.2382579

[7] Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., & Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. Advances in Neural Information Processing Systems, 36.

[8] Zhang, L., Zhang, Y., Ren, K., Li, D., & Yang, Y. (2024). MLCopilot: Unleashing the power of large language models in solving machine learning tasks. Proceedings of EACL 2024 (Vol. 1), 2931–2959. https://doi.org/10.18653/v1/2024.eacl-long.179