# Demo Senaryosu (5 dakika)

> Bu bir gösterim planıdır. **Demo videosu çekilmedi, internette yayımlanmış canlı ortam yoktur.** Demo yerel makinede yapılır.

Akış, girişten rapora kadar gerçek sistemi ve gerçek UCI/OpenML verisini kullanır. LLM modu **Deterministik** seçilir: ücretli çağrı yapılmaz ve gösterilen kararlar LLM'e ait değildir. Bunu izleyiciye açıkça söyleyin.

## Hazırlık

1. Sistemi [kurulum kılavuzuna](kurulum.md) göre başlatın ve arayüzü açın.
2. Demo verilerini indirin (kaynak ve lisanslar `experiments/datasets.json` içindedir):

   ```bash
   pip install -r requirements-experiments.txt
   python -m experiments.download_datasets
   ```

   CSV dosyaları depoda bulunmaz, bu adım zorunludur.

3. `experiments/data/` içindeki `auto_mpg.csv` ve `abalone.csv` dosyalarını hazır tutun. İkisi de UCI kaynaklı, CC BY 4.0 lisanslıdır.
4. Bir hesapla `auto_mpg.csv` dosyasını yükleyip hedef `mpg`, **Mod C**, **Deterministik** ile bir kez analiz edin. Bu, bellekte bir deneyim bırakır.

## Akış

| Süre | Ekran | Yapılacak | Anlatılacak |
|---|---|---|---|
| 0:00–0:30 | Kayıt Ol / giriş | Yeni hesap açın | Problem: her veriye aynı ön işleme uymaz |
| 0:30–1:15 | Veri Seti Keşif | LLM modunu **Deterministik** yapın, "Şarap kalitesi (wine quality) sınıflandırma veri seti bul" yazıp arayın | Adaylarda boyut, hedef, kaynak ve kaynağın bildirdiği lisans var. İndirme yalnızca izin verilen kaynaklardan yapılır |
| 1:15–1:45 | Yeni Analiz | `abalone.csv` yükleyin, hedef `Rings` | Dosya önce doğrulanır, sonra saklanır |
| 1:45–2:00 | Yeni Analiz | **A/B/C/D** seçeneği, tohum 42, **Deterministik** | Dört yöntem aynı bölmeyi kullanır |
| 2:00–3:00 | Ajan Çalışma Alanı | Olayları ve denemeleri gösterin | %20 test ayrılır. Mod D, `auto_mpg` deneyimini bulur |
| 3:00–4:00 | Rapor | Strateji, gerekçe, deneme geçmişi, test skoru; veri kaynağı; CSV dışa aktarma | Test skoru seçimden sonra bir kez ölçülür. Sağlayıcı çağrısı 0'dır |
| 4:00–4:30 | Deney Karşılaştırması ve Deneyim Belleği | Dört modu yan yana gösterin | Tek veri seti kanıt değildir |
| 4:30–5:00 | [Deney sonuçları](deneyler/sonuclar.md) | Özet tabloyu açın | 200 koşuda H1 ve H2 desteklenmedi, hata düzeltmesinden sonra da değişmedi; bu kolda LLM yoktu |

## Yedek planlar

| Sorun | Çözüm |
|---|---|
| OpenML/UCI yanıt vermiyor | Arama adımını atlayın, CSV yüklemeyle devam edin |
| Analiz beklenenden uzun sürüyor | Hazırlıkta biten analizin raporunu açın |
| Mod D bellekte kayıt bulamıyor | Hazırlık 4. adımın yapıldığını denetleyin; bulunamaması da geçerli bir sonuçtur |

`frontend/public/demo/` içindeki CSV dosyaları **sentetiktir**. Gerçek veriyle demo için kullanmayın.

## Prova kaydı

Girişten rapora kadar olan yolculuk, Docker'da çalışan son kodla otomatik Chromium testinde geçti: 375 ve 1280 piksel genişlikte 90/90 denetim. Gerçek OpenML aramasından rapora kadar olan yol ayrıca 20/20 geçti ([ayrıntı](gereksinim-izlenebilirlik.md#uçtan-uca-testler-qa-02)).

**Bu senaryonun kendisi bir kişi tarafından ekran başında prova edilmedi, 5 dakikalık süre ölçülmedi.**

Aşağıdaki tablo, 23 Aralık 2026'da önceki kodla, arayüze HTTP istekleri gönderen bir betikle yapılan denemedir:

| Adım | Sonuç |
|---|---|
| Kayıt ve giriş | Başarılı |
| `auto_mpg.csv`, Mod C | Tamamlandı; 4 deneme, erken durdurma |
| `abalone.csv`, A/B/C/D | Yaklaşık 3 sn'de tamamlandı; A 1, B 1, C 3, D 4 deneme; sağlayıcı çağrısı 0 |
| Mod D bellek sorgusu | `auto_mpg` deneyimini buldu |
| Canlı OpenML/UCI araması | 5,2 sn; OpenML'den 30, UCI'den 3 aday |
| Rapor, karşılaştırma, bellek, geçmiş ekranları; CSV ve JSON | Hepsi 200 |

Bu sayılar akışın çalıştığını gösterir, deney sonucu değildir.
