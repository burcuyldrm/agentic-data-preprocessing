# Final Raporu (Taslak)

**Başlık:** Deneyim Belleği ve Özdenetim Mekanizmalarına Sahip Çok Ajanlı Otonom Veri Analizi ve Ön İşleme Sistemi
**Ders:** Yapay Zeka ve Veri Mühendisliği Tasarımı
**Geliştirici:** Burcu Yıldırım
**Taslak tarihi:** 23 Aralık 2026

> `[SONUÇ BEKLENİYOR: …]` işaretli yerler henüz ölçülmemiştir ve tahminle doldurulmamalıdır.

## Özet

Ön işleme yöntemlerinin başarısı veri setine göre değişir. Bu projede, veri setini bulan, profilleyen ve ön işleme stratejisini çapraz doğrulama geri bildirimiyle seçen çok ajanlı bir sistem geliştirildi. İki mekanizma sınandı: performans geri bildirimi ve deneyim belleği. On açık veri seti, beş tohum ve dört yöntemle 200 koşu yapıldı; hepsi tamamlandı. Deneyde strateji önerileri LLM'den değil, kural tabanlı bir politikadan geldi.

Geri bildirimli seçim, sabit ön işlemeye göre ortalama %0,65, tek aşamalı seçime göre %0,57 iyileşme sağladı. Bu fark önceden yazılan karar kuralını karşılamadı (iki karşılaştırmada da Holm düzeltmeli p = 0,074), **H1 desteklenmedi**. Bellek başarıyı düşürmedi, ancak deneme sayısını da azaltmadı, **H2 desteklenmedi**. Gerçek LLM ile deney yapılmadı.

## 1. Giriş

Eksik değer doldurma, kodlama ve ölçekleme kararları model başarısını etkiler; uygun seçim çoğunlukla deneme yanılmayla bulunur. Proje şu soruyu sorar: performans geri bildirimi ve deneyim belleği, sabit bir deneme bütçesi altında başarıyı artırır mı, deneme sayısını azaltır mı?

- **H1:** Geri bildirimli seçim (C), sabit ön işlemeden (A) ve tek aşamalı seçimden (B) daha başarılıdır.
- **H2:** Bellek destekli seçim (D), aynı bütçeyle C'ye benzer veya daha yüksek başarıya daha az denemeyle ulaşır.

## 2. İlgili çalışmalar

AutoML sistemleri ön işleme, model ve hiperparametre seçimini birlikte ele alır [5]. Auto-sklearn, aramaya geçmiş veri setlerinin özelliklerinden yararlanarak başlar [2]. PRESISTANT, ön işleme adımlarının etkisini meta öğrenmeyle tahmin eder [1]. LLM tabanlı çalışmalardan DS-Agent vaka tabanlı akıl yürütmeyi [3], MLCopilot geçmiş deneyimleri [8], Data Interpreter ise dinamik planlamayı [4] kullanır. Reflexion, sözlü geri bildirimle öz düzeltmeyi inceler [7]. Veri sızıntısı, bu tür döngülerde sonuçları olduğundan iyi gösterebilen bir risktir [6].

Bu proje geri bildirimin ve belleğin katkısını, model ve bütçe sabitken ayrı ayrı ölçmeyi amaçlar.

## 3. Sistem

Laravel arayüzü FastAPI ile konuşur. Akışı LLM değil, deterministik bir orkestratör yönetir.

| Ajan | Görev | LLM kullanımı |
|---|---|---|
| Research | OpenML ve UCI'de arama, sıralama, güvenli indirme | İsteğe bağlı, en fazla 2 çağrı |
| Analysis & Preprocessing | Bölme, eğitim profili, strateji uygulanabilirliği | Yok |
| Evaluation & Self-Correction | CV sonucunu değerlendirme, geri bildirim | Strateji önerisi isteğe bağlı |

Çalışma sınırları 5 deneme, 600 saniye ve 15 sağlayıcı çağrısıdır. Ayrıntılı diyagramlar: [mimari](mimari.md).

### 3.1 Öneri formundan sapmalar

- Strateji uzayı genişletildi: KNN doldurma, min-max ölçekleme, kırpma, satır çıkarma ve özellik seçimi eklendi.
- Nadir kategoriler birleştirilmiyor; 50'den fazla kategorili sütun çıkarılıyor.
- Referansı aşamayan strateji "başarısız" değil, "iyileştirmeyen" sayılıyor.
- Arayüz prototipi Figma yerine Google Stitch ile hazırlandı.

## 4. Yöntem

Protokol koşulardan önce yazıldı ve yerel olarak kilitlendi. Bu kilit **önkayıt değildir**. Tam metin: [deney protokolü](deneyler/protokol.md).

| Öğe | Değer |
|---|---|
| Veri | 5 sınıflandırma, 5 regresyon seti; 368–48.842 satır |
| Tohumlar | 42, 123, 456, 789, 2024 |
| Bölme | %80 eğitim, %20 test; eğitimde 5 katlı CV |
| Modeller | Lojistik regresyon, Ridge |
| Birincil ölçüt | Makro-F1 / RMSE |
| Test | Veri seti düzeyinde tek yönlü eşleştirilmiş Wilcoxon, H1 için Holm düzeltmesi |
| Bellek | Hedef veri setinin kayıtları dışarıda |

**Strateji istemcisi:** Koşulan kol `rule_based_feedback` politikasıdır. En iyi stratejide her adımda bir ayarı değiştirir; iyileştiren değişikliği korur, diğerini geri alır. Bir LLM değildir.

## 5. Bulgular

Bu bölümdeki 5.1–5.3 sayıları [deney sonuçlarından](deneyler/sonuclar.md) alınmıştır.

### 5.1 H1: geri bildirimin etkisi

| Karşılaştırma | Ortalama iyileşme | %95 GA | Kazanma/berabere/kayıp | p (Holm) |
|---|---|---|---|---|
| C − A | +%0,65 | −%0,03 … +%1,39 | 7/1/2 | 0,074 |
| C − B | +%0,57 | −%0,04 … +%1,21 | 7/1/2 | 0,074 |

**H1 desteklenmedi.** Yön olumludur, fakat düzeltilmiş p değeri 0,05'in üstündedir ve güven aralığı sıfırı içerir. İyileşme birkaç veri setinde toplanmıştır: `sick` (+%3,1), `california_housing` (+%2,1), `eucalyptus` (+%1,4). `student_performance` setinde C, A'dan %1,2 kötüdür.

![C ve D yöntemlerinin göreli iyileşmesi](deneyler/figurler/rule_based_goreli_iyilesme.png)

### 5.2 H2: belleğin etkisi

| Ölçüt | C | D | Sonuç |
|---|---|---|---|
| Göreli başarı (D − C) | — | −%0,02 | %1'lik sınırdan kötü değil (p = 0,001) |
| En iyi skora ulaşılan deneme | 2,24 | 2,24 | Azalma yok |
| Toplam deneme | 3,78 | 3,86 | Azalma yok |

**H2 desteklenmedi.** Bellek 50 koşunun 30'unda benzer kayıt buldu. İstemciye başvuru koşu başına 3,92'den 2,38'e indi. Bu ölçüt karar kuralında yoktu; LLM kullanılsaydı çağrı tasarrufu sağlayıp sağlamayacağı sınanmadı.

![Deneme sayıları](deneyler/figurler/rule_based_deneme_sayisi.png)

### 5.3 Öneri formu hedefleri

| Hedef | Ölçülen | Durum |
|---|---|---|
| Koşuların en az %95'i başarılı | 200/200 | Karşılandı |
| Veri setlerinin en az yarısında A'ya göre ≥%2 iyileşme | 2/10 | **Karşılanmadı** |
| ≤5 deneme, ≤10 dakika, ≤15 çağrı | En çok 5 deneme, 173,6 sn, 0 çağrı | Bu kolda karşılandı; LLM çağrısı yapılmadı |

**Tekrarlanabilirlik:** Deney, dondurulmuş bir kaynak kopyasıyla koştu. Tohum 123'ün 40 koşusu birleştirilmiş güncel kodla yinelendi; skor, deneme sayısı ve bölme özetlerinde fark çıkmadı.

### 5.4 Gerçek LLM duman testi

Gemini ile iki deneme yapıldı, toplam 4 sağlayıcı çağrısı kullanıldı. Yeniden deneme ve yedek istemci bilerek kapatıldı.

| Deneme | Sonuç |
|---|---|
| 1 | İlk çağrı 503 aldı, iş akışı araştırma aşamasında durdu |
| 2 | Niyet çıkarma ve aday sıralama gerçek LLM ile çalıştı. `heart-c` (OpenML 49) indirildi, doğrulandı, kaydedildi. Strateji çağrısı sunucu hatası aldı ve analiz `failed` bitti |

Research Agent'ın gerçek LLM ile çalıştığı doğrulandı. **Gerçek LLM ile strateji üretimi doğrulanamadı.** İki deneme de sağlayıcı hatasının uydurma sonuç üretmeden raporlandığını gösterdi.

`[SONUÇ BEKLENİYOR: Gemini deney kolu — A/B/C/D karşılaştırması ve maliyet; maliyet onayı gerekiyor]`

### 5.5 Yazılım testleri

| Test | Sonuç |
|---|---|
| Backend | 1000 test geçti (957 uygulama, 43 deney altyapısı); ağ gerektiren 5 test hariç |
| Frontend | 73 test geçti |
| Bandit | Yüksek 0, orta 10, düşük 5 ([değerlendirme](guvenlik-test-sonuclari.md)) |
| pip-audit | Bilinen açık yok |
| Docker temiz kurulum | Başarılı ([kayıt](docker-kurulum.md#doğrulama-kaydı)) |
| 50.000 satırda tam döngü | `[SONUÇ BEKLENİYOR: NFR-03 süre ölçümü]` |
| 20 eşzamanlı kullanıcı | `[SONUÇ BEKLENİYOR: NFR-03 Locust ölçümü]` |
| Arayüz–API uçtan uca | `[SONUÇ BEKLENİYOR: QA-02 sonuçları]` |

## 6. Tartışma

Kural tabanlı politika, basit doğrusal modellerde sabit ön işlemeye göre sınırlı ve tutarsız bir kazanç sağladı. Üç veri setindeki kazançların seçilen stratejilerinde çoğunlukla aykırı değer kırpma vardır. Bu gözlem sonradan yapıldı, ayrıca sınanmadı.

Belleğin deneme tasarrufu getirmemesinin olası nedenleri, havuzun küçüklüğü (hedef başına en fazla dört kaynak) ve C'nin zaten ortalama ikinci denemede en iyi skora ulaşmasıdır. Bu açıklamalar sınanmadı. Anlamsız sonuç, etkinin olmadığını da göstermez: on veri setiyle yalnızca büyük etkiler güvenle yakalanabilir.

## 7. Sınırlılıklar

- Bulgular LLM ajanına genellenemez; politika kural tabanlıdır.
- Rastgele strateji seçen bir kontrol yoktur. Geri bildirimin katkısı, fazladan deneme yapmanın katkısından ayrılamaz.
- C, A ve B'den fazla deneme yapar; H1 eşit bütçeli bir karşılaştırma değildir.
- On veri seti azdır ve rastgele seçilmemiştir.
- Süreler paylaşılan makinede ölçüldü; yöntemler süreyle karşılaştırılamaz.
- Protokol kilidi yereldir, önkayıt değildir.
- Protokol v1.3 Gemini kolu için 0,7 sıcaklık yazar, kodun varsayılanı 0'dır. Gemini kolu koşulmadan protokol yeni sürümle düzeltilmelidir.
- Sistem tek backend işçisiyle çalışır; iş kuyruğu yeniden başlatmada kaybolur.

## 8. Sonuç ve gelecek çalışma

Çalışan, izlenebilir bir sistem ve tekrarlanabilir bir deney altyapısı ortaya çıktı. İki hipotez de bu koşullarda desteklenmedi. Sonraki adımlar: aynı bütçeli rastgele seçim kontrolü, Gemini kolu, daha büyük bellek havuzu ve doğrusal olmayan modeller.

## Kaynaklar

[1] Bilalli, B., Abelló, A., Aluja-Banet, T., & Wrembel, R. (2019). PRESISTANT: Learning based assistant for data pre-processing. Data & Knowledge Engineering, 123, 101727. https://arxiv.org/abs/1803.01024

[2] Feurer, M., Klein, A., Eggensperger, K., Springenberg, J., Blum, M., & Hutter, F. (2015). Efficient and robust automated machine learning. Advances in Neural Information Processing Systems, 28, 2962–2970.

[3] Guo, S., Deng, C., Wen, Y., Chen, H., Chang, Y., & Wang, J. (2024). DS-Agent: Automated data science by empowering large language models with case-based reasoning. Proceedings of the 41st International Conference on Machine Learning, PMLR 235, 16813–16848.

[4] Hong, S., Lin, Y., Liu, B., vd. (2024). Data Interpreter: An LLM agent for data science [Ön baskı]. arXiv. https://arxiv.org/abs/2402.18679

[5] Hutter, F., Kotthoff, L., & Vanschoren, J. (Eds.). (2019). Automated machine learning: Methods, systems, challenges. Springer. https://doi.org/10.1007/978-3-030-05318-5

[6] Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. ACM Transactions on Knowledge Discovery from Data, 6(4), 1–21. https://doi.org/10.1145/2382577.2382579

[7] Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., & Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. Advances in Neural Information Processing Systems, 36.

[8] Zhang, L., Zhang, Y., Ren, K., Li, D., & Yang, Y. (2024). MLCopilot: Unleashing the power of large language models in solving machine learning tasks. Proceedings of EACL 2024 (Vol. 1), 2931–2959. https://doi.org/10.18653/v1/2024.eacl-long.179
