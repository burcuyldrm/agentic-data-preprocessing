# Final Raporu (Taslak)

**Başlık:** Deneyim Belleği ve Özdenetim Mekanizmalarına Sahip Çok Ajanlı Otonom Veri Analizi ve Ön İşleme Sistemi
**Ders:** Yapay Zeka ve Veri Mühendisliği Tasarımı
**Geliştirici:** Burcu Yıldırım
**Taslak tarihi:** 24 Aralık 2026

## Özet

Ön işleme yöntemlerinin başarısı veri setine göre değişir. Bu projede, veri setini bulan, profilleyen ve ön işleme stratejisini çapraz doğrulama geri bildirimiyle seçen çok ajanlı bir sistem geliştirildi. İki mekanizma sınandı: performans geri bildirimi ve deneyim belleği. On açık veri seti, beş tohum ve dört yöntemle 200 koşu yapıldı; hepsi tamamlandı. Birincil deneyde strateji önerileri kural tabanlı bir politikadan geldi; deney ayrıca gerçek bir LLM ile yinelendi.

Geri bildirimli seçim, sabit ön işlemeye göre ortalama %0,65, tek aşamalı seçime göre %0,57 iyileşme sağladı. Bu fark önceden yazılan karar kuralını karşılamadı (iki karşılaştırmada da Holm düzeltmeli p = 0,074), **H1 desteklenmedi**. Bellek başarıyı düşürmedi, ancak deneme sayısını da azaltmadı, **H2 desteklenmedi**. Sonuçlar görüldükten sonra bulunan bir uygulama hatası düzeltilip 200 koşu yinelendiğinde kararlar değişmedi. Gerçek LLM (Gemini) ile yapılan 200 koşuda da iki hipotez desteklenmedi: sabit ön işlemeye göre ortalama kazanç yalnızca %0,05 oldu.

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
| Research | OpenML ve UCI'de arama, sıralama, güvenli indirme | İsteğe bağlı, yeniden denemeler dahil en fazla 4 çağrı |
| Analysis & Preprocessing | Bölme, eğitim profili, strateji uygulanabilirliği | Yok |
| Evaluation & Self-Correction | CV sonucunu değerlendirme, geri bildirim | Strateji önerisi isteğe bağlı |

Çalışma sınırları 5 deneme, 600 saniye ve 15 sağlayıcı çağrısıdır. Ayrıntılı diyagramlar: [mimari](mimari.md).

### 3.1 Öneri formundan sapmalar

- Strateji uzayı genişletildi: KNN doldurma, min-max ölçekleme, kırpma, satır çıkarma ve özellik seçimi eklendi.
- Nadir kategoriler birleştirilmiyor; 50'den fazla kategorili sütun çıkarılıyor.
- Referansı aşamayan strateji "başarısız" değil, "iyileştirmeyen" sayılıyor.
- Arayüz prototipi Figma yerine Google Stitch ile hazırlandı.

### 3.2 Lisans bilgisi

Veri setinin lisansı kaynaktan (OpenML üst verisi veya UCI sayfası) alınır, saklanır ve raporda gösterilir. Bildirilmemişse "bilinmiyor / doğrulanmadı" yazılır. Gösterilen lisans kaynağın beyanıdır, hukuki doğrulama değildir.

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

**Sonuçların statüsü:**

| Çalışma | Statü |
|---|---|
| v1 ızgarası (kod `e7c6e24`) | **Birincil sonuç.** H1 ve H2 kararı buradan verilir |
| v2 ızgarası (kod `68e7443`) | Sonuçlar görüldükten sonra yapılan hata düzeltmesinin yeniden koşusu ([ek](deneyler/protokol_v2_ek.md)) |
| Tanı analizi | Keşifsel; hipotez kanıtı değildir ([belge](deneyler/tani_h1_h2.md)) |
| Gemini kolu | Ayrı raporlanacak, kural tabanlı kolla birleştirilmeyecek ([ek](deneyler/protokol_gemini.md)) |

## 5. Bulgular

5.1–5.3 bölümlerindeki sayılar birincil (v1) [deney sonuçlarındandır](deneyler/sonuclar.md).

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

**H2 desteklenmedi.** Bellek 50 koşunun 30'unda benzer kayıt buldu. İstemciye başvuru koşu başına 3,92'den 2,38'e indi. Bu ölçüt karar kuralında yoktu; verimlilik kanıtı sayılmaz.

![Deneme sayıları](deneyler/figurler/rule_based_deneme_sayisi.png)

### 5.3 Öneri formu hedefleri

| Hedef | Ölçülen | Durum |
|---|---|---|
| Koşuların en az %95'i başarılı | 200/200 | Karşılandı |
| Veri setlerinin en az yarısında A'ya göre ≥%2 iyileşme | 2/10 | **Karşılanmadı** |
| ≤5 deneme, ≤10 dakika, ≤15 çağrı | En çok 5 deneme, 173,6 sn (v2: 294,7 sn), 0 çağrı | Bu kolda karşılandı; LLM çağrısı yapılmadı |

**Tekrarlanabilirlik:** Deney, dondurulmuş bir kaynak kopyasıyla koştu. Tohum 123'ün 40 koşusu o günkü birleştirilmiş kodla (v2 düzeltmesinden önce) yinelendi; skor, deneme sayısı ve bölme özetlerinde fark çıkmadı.

### 5.4 Hata düzeltmesi sonrası yeniden koşu (v2)

v1'de, veri setinde hiçbir etkisi olmayan bazı değişiklikler yeni deneme sayılıyordu (D'de 22, C'de 5 deneme). Hata sonuçlar görüldükten sonra bulundu. Düzeltmenin D lehine sonuç vermesi bekleniyordu ve bu beklenti koşudan önce yazıldı. **Beklenti tutmadı.**

| Ölçüt | v1 (birincil) | v2 |
|---|---|---|
| C − A | +%0,65 (Holm p = 0,074) | +%0,65 (Holm p = 0,074) |
| C − B | +%0,57 (Holm p = 0,074) | +%0,57 (Holm p = 0,074) |
| D − C | −%0,02 | +%0,03 |
| Toplam deneme, C / D | 3,78 / 3,86 | 3,78 / 3,80 |
| En iyiye ulaşma, C / D | 2,24 / 2,24 | 2,26 / 2,42 |
| ≥%2 iyileşen veri seti | 2/10 | 2/10 |
| H1 ve H2 | Desteklenmedi | Desteklenmedi |

Etkilenmemesi gereken 100 A ve B koşusu iki sürümde birebir aynı çıktı. Ayrıntı: [v2 sonuçları](deneyler/sonuclar_rule_based_v2.md).

### 5.5 Hipotezler neden desteklenmedi? (keşifsel)

Bu analiz sonuçlar görüldükten sonra v1 kayıtları üzerinde yapıldı ve kararları değiştirmez.

**H1:**

- Kazanç payı dardı: katalogdaki en iyi strateji önceden bilinseydi bile CV kazancı ortalama %1,87 olurdu. C bunun yaklaşık yarısını (%0,92) buldu.
- Rastgele deneme politikaya yakın sonuç verdi: ilk denemeye göre CV kazancı politikada %0,88, rastgele seçimde %0,78. Kazancın büyük bölümü geri bildirimden değil, birden fazla deneme yapmaktan gelmiş olabilir.
- Seçimi değişen 30 C koşusunun yalnızca 17'si testte de iyileşti.

**H2:**

- 50 koşunun 20'sinde benzer deneyim bulunmadı.
- Profil benzerliği, stratejilerin yeni veride de işe yarayacağını güvenilir biçimde göstermedi (korelasyon 0,26; 20 çift).
- Tasarım H2'yi sınamaya elverişli değildi: toplam deneme ölçütünde bellek kusursuz olsa bile ulaşılabilecek en küçük p 0,0625'ti. Bu, H2'nin doğru olduğu anlamına gelmez; D gerçekte de daha az denemedi.

### 5.6 Gerçek LLM doğrulaması

| Çalışma | Sonuç |
|---|---|
| Duman testi 1 | İlk çağrı 503 aldı, iş akışı araştırma aşamasında durdu |
| Duman testi 2 | Niyet çıkarma ve aday sıralama gerçek LLM ile çalıştı. `heart-c` (OpenML 49) indirildi, doğrulandı, kaydedildi. Strateji çağrısı sunucu hatası aldı ve analiz `failed` bitti |
| Strateji hatasının kök nedeni | Gemini'nin geçici 503 (`UNAVAILABLE`) hatası ve yeniden denemenin kapalı (`LLM_MAX_RETRIES=0`) olması |
| Düzeltme sonrası, `breast-w` | Üç strateji önerisi de LLM'den geldi, yedek istemci kullanılmadı |
| Pilot (`auto_mpg`, `abalone`; tohum 7) | 8 koşunun 8'i tamamlandı, 16 sağlayıcı çağrısı. Bir geçici 503 yeniden denemeyle aşıldı, yedek kullanılmadı |

Araştırma ve strateji üretiminin gerçek LLM ile **çalıştığı** doğrulandı. Bu, LLM'in daha iyi strateji seçtiğini göstermez; pilot sonuç sayılmaz.

**Gerçek LLM deney kolu:** Aynı veri setleri, tohumlar, bölmeler ve ölçütlerle 200 koşu `gemini-3.5-flash-lite` ile yapıldı. Hepsi tamamlandı, yedek istemci hiç kullanılmadı.

| Ölçüt | Sonuç |
|---|---|
| C − A | +%0,05 (%95 GA −%0,99 … +%1,02; Holm p = 0,63) |
| C − B | −%0,02 (%95 GA −%1,01 … +%0,88; Holm p = 0,63) |
| D − C | −%0,17 (%95 GA −%0,30 … −%0,05); %1'lik aşağı olmama sınırı sağlandı |
| Toplam deneme, C / D | 3,72 / 3,56 (p = 0,31) |
| En iyiye ulaşma, C / D | 2,08 / 1,92 (p = 0,38) |
| ≥%2 iyileşen veri seti | 2/10 |
| Koşu başına en çok | 5 deneme, 66,0 sn, 7 çağrı |
| Çağrı ve maliyet | Izgara 346 çağrı, 0,154 USD; geliştirme ve pilot dahil 373 çağrı, yaklaşık 0,17 USD |
| H1 ve H2 | **Desteklenmedi** |

Keşifsel gözlem: LLM, sabit ön işleme stratejisini (A) 50 C koşusunun hiçbirinde önermedi; çoğunlukla aykırı değer kırpma önerdi. 18 koşuda C'nin en iyi CV skoru A'nın altında kaldı. Ayrıntı: [yorum](deneyler/yorum_gemini.md), [tablolar](deneyler/sonuclar_gemini.md).

### 5.7 Yazılım testleri

| Test | Sonuç |
|---|---|
| Backend | 1189 test geçti; gerçek ağa bağlanan 5 test ayrıca geçti |
| Frontend | 85 test ve Pint geçti |
| CI (GitHub Actions) | Backend, frontend ve Docker işleri geçti |
| Bandit | Yüksek 0, orta 11, düşük 6 ([değerlendirme](guvenlik-test-sonuclari.md)) |
| pip-audit, composer audit, npm audit | Uygulama bağımlılıklarında bilinen açık yok; deney ortamında 1 bulgu (pillow, düzeltilmiş sürümü yok) |
| Docker temiz kurulum | Başarılı, boş volume ile 2 dakika 37 saniye ([kayıt](docker-kurulum.md#doğrulama-kaydı)) |
| 50.000 satırda tam döngü | 11,8 sn (macOS), 18,5 sn (Docker); sınır 600 sn ([ölçüm](yuk-testi-sonuclari.md)) |
| 20 eşzamanlı kullanıcı | 5 dakikada 5.611 istek, 0 hata; ortalama 148 ms, p95 370 ms |
| Arayüz–API uçtan uca (QA-02) | Yolculuk 90/90, canlı API 45/45, izolasyon 28/28, XSS 11/11, kuyruk 17/17, arama 20/20, istek sınırı 5/5, ortak sınır 2/2, reddedilen deneme 20/20, backend kesintisi 6/6 |

Kuyruk ve arama senaryoları ilk denemede, makine aşırı yüklüyken zaman aşımına uğradı; yük azalınca geçti. Yalnızca Chromium sınandı. Ayrıntı: [QA-02](gereksinim-izlenebilirlik.md#uçtan-uca-testler-qa-02).

## 6. Tartışma

Kural tabanlı politika, basit doğrusal modellerde sabit ön işlemeye göre sınırlı ve tutarsız bir kazanç sağladı. Üç veri setindeki kazançların seçilen stratejilerinde çoğunlukla aykırı değer kırpma vardır. Bu gözlem sonradan yapıldı, ayrıca sınanmadı.

Bellek etkisiz değildi, ama etkisinin yönü tutarsızdı: `abalone` setinde en iyiye daha erken ulaştırdı, `vehicle` ve `auto_mpg` setlerinde geciktirdi. Bellekten gelen kötü öneriler erken durdurma hakkını da tüketti. Uygulama hatası bu sonucun nedeni değildir; düzeltmeden sonra da tablo aynı kaldı.

Gerçek LLM basit kurallardan daha iyi strateji seçmedi. Başlangıçta sade stratejiyi denemediği için bazı setlerde (`adult`, `student_performance`) sabit ön işlemenin gerisinde kaldı. Bellek LLM çağrılarını azalttı (210'dan 136'ya), ancak test başarısı da ortalamada biraz düştü.

Anlamsız sonuç, etkinin olmadığını da göstermez: on veri setiyle yalnızca büyük etkiler güvenle yakalanabilir.

## 7. Sınırlılıklar

- 5.1–5.5 bulguları kural tabanlı politikaya aittir. LLM kolu tek model ve tek istemle koştu; diğer LLM'lere genellenemez.
- Deneyde rastgele strateji seçen bir kontrol kolu yoktur; tanıdaki rastgele arama yalnızca CV tablosu üzerinde, sonradan yapılmış bir benzetimdir. Geri bildirimin katkısı, fazladan deneme yapmanın katkısından ayrılamaz.
- C, A ve B'den fazla deneme yapar; H1 eşit bütçeli bir karşılaştırma değildir.
- On veri seti azdır ve rastgele seçilmemiştir.
- Süreler paylaşılan makinede ölçüldü; yöntemler süreyle karşılaştırılamaz.
- Protokol kilidi yereldir, önkayıt değildir.
- v2, sonuçlar görüldükten sonra yapılmış bir düzeltmedir; bağımsız doğrulama sayılmaz.
- Protokol v1.3 Gemini için 0,7 sıcaklık yazıyordu; Gemini protokol ekinde 0 olarak düzeltildi.
- Sistem tek backend işçisiyle çalışır; iş kuyruğu yeniden başlatmada kaybolur.

## 8. Sonuç ve gelecek çalışma

Çalışan, izlenebilir bir sistem ve tekrarlanabilir bir deney altyapısı ortaya çıktı. İki hipotez de ne kural tabanlı politikayla ne de gerçek LLM ile desteklendi. Sonraki adımlar, yeni veri setleri ve yeni bir protokolle: döngünün sabit ön işleme stratejisini her zaman ilk aday olarak denemesi, aynı bütçeli rastgele seçim kontrolü, stratejilerin geçmiş performansını da kullanan bir benzerlik ölçüsü, bellek denemelerinin erken durdurma sayacından ayrılması ve doğrusal olmayan modeller.

## Kaynaklar

[1] Bilalli, B., Abelló, A., Aluja-Banet, T., & Wrembel, R. (2019). PRESISTANT: Learning based assistant for data pre-processing. Data & Knowledge Engineering, 123, 101727. https://arxiv.org/abs/1803.01024

[2] Feurer, M., Klein, A., Eggensperger, K., Springenberg, J., Blum, M., & Hutter, F. (2015). Efficient and robust automated machine learning. Advances in Neural Information Processing Systems, 28, 2962–2970.

[3] Guo, S., Deng, C., Wen, Y., Chen, H., Chang, Y., & Wang, J. (2024). DS-Agent: Automated data science by empowering large language models with case-based reasoning. Proceedings of the 41st International Conference on Machine Learning, PMLR 235, 16813–16848.

[4] Hong, S., Lin, Y., Liu, B., vd. (2024). Data Interpreter: An LLM agent for data science [Ön baskı]. arXiv. https://arxiv.org/abs/2402.18679

[5] Hutter, F., Kotthoff, L., & Vanschoren, J. (Eds.). (2019). Automated machine learning: Methods, systems, challenges. Springer. https://doi.org/10.1007/978-3-030-05318-5

[6] Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. ACM Transactions on Knowledge Discovery from Data, 6(4), 1–21. https://doi.org/10.1145/2382577.2382579

[7] Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., & Yao, S. (2023). Reflexion: Language agents with verbal reinforcement learning. Advances in Neural Information Processing Systems, 36.

[8] Zhang, L., Zhang, Y., Ren, K., Li, D., & Yang, Y. (2024). MLCopilot: Unleashing the power of large language models in solving machine learning tasks. Proceedings of EACL 2024 (Vol. 1), 2931–2959. https://doi.org/10.18653/v1/2024.eacl-long.179
