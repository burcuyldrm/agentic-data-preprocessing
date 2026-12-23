# Kullanıcı Kılavuzu

Sistemi çalıştırmak için önce [kurulum kılavuzunu](kurulum.md) izleyin.

## 1. Hesap ve oturum

**Kayıt Ol** ekranında e-posta ve en az 8 karakterlik bir parola girin. Kayıttan sonra oturum kendiliğinden açılır. Oturum varsayılan olarak 30 dakika geçerlidir; süre dolunca giriş ekranına dönersiniz. Parola sıfırlama özelliği yoktur.

## 2. Menü

| Ekran | Ne için kullanılır? |
|---|---|
| Genel Bakış | Son analizler ve özet sayılar |
| Yeni Analiz | Analiz başlatma |
| Analiz Geçmişi | Biten, süren ve başarısız analizler; filtreleme |
| Veri Seti Keşif | Analiz başlatmadan veri seti arama ve kaydetme |
| Veri Profili | Sütun türleri, eksikler, aykırı değerler, hedef dağılımı |
| Ajan Çalışma Alanı | Süren analizin adımlarını izleme |
| Deney Karşılaştırması | A, B, C, D sonuçlarını yan yana görme |
| Analiz Raporları | Biten bir analizin sonucu |
| Deneyim Belleği | Geçmiş denemeler ve bellekten geri çağırmalar |
| Python Stack Core | Backend, veritabanı ve LLM yapılandırmasının durumu |

## 3. Analiz başlatma

**Yeni Analiz** ekranında iki yol vardır.

### Doğal dille arama

1. İsteğinizi Türkçe veya İngilizce yazın: *"Şarap kalitesi (wine quality) sınıflandırma veri seti bul"*.
2. Seçim biçimini belirleyin:
   - **Tam otonom seçim:** Sistem en uygun adayı kendisi indirir ve analiz eder.
   - **Ara ve adayı ben seçeyim:** Boyut, hedef, kaynak ve lisans bilgileriyle listelenen adaylardan siz seçersiniz.
3. İsterseniz satır ve özellik sayısı sınırı koyun.

Tam otonom seçim, hedef sütunu bilinmeyen adayları atlar. Böyle bir seti kullanmak isterseniz adayı kendiniz seçip hedefi belirleyin.

LLM kullanılmadığında arama terimleri küçük bir Türkçe–İngilizce sözlükle çıkarılır. Sonuç alamazsanız konunun İngilizcesini de yazın.

### Kendi veriniz

1. **Kayıtlı veri seti veya CSV yükleme** seçeneğini açın.
2. Kayıtlı bir set seçin ya da CSV yükleyin.
3. Hedef sütunu belirleyin. Görev türünü boş bırakırsanız sistem önerir.

CSV kuralları: 10–50.000 satır, en az 2 sütun, en fazla 50 MB. Yüklediğiniz dosyayı diğer kullanıcılar göremez.

### Ayarlar

| Ayar | Anlamı |
|---|---|
| Mod | A sabit ön işleme, B kuralla tek seçim, C geri bildirimli, D bellek destekli. "A/B/C/D" dördünü sırayla çalıştırır |
| Maksimum deneme | Yalnızca C ve D için, 1–5 |
| Rastgele tohum | Aynı veri ve tohum deterministik modda aynı sonucu verir |
| LLM modu | **Deterministik:** LLM kullanılmaz, ücretsizdir. **LLM (yapılandırılmış sağlayıcı):** `.env` içindeki sağlayıcı kullanılır, ücretli olabilir |

> Mod C ve D, LLM'in kullanıldığı anlamına gelmez. Her denemenin **karar kaynağına** ve sağlayıcı çağrısı sayısına bakın.

## 4. Analizi izleme

Analiz başlayınca **Ajan Çalışma Alanı** açılır ve kendiliğinden güncellenir. Aynı anda en fazla iki analiz çalışır; diğerleri **Sırada** görünür. Sayfayı kapatmak analizi durdurmaz. Arayüzde başlamış bir analizi iptal etme düğmesi yoktur.

## 5. Raporu okuma

| Bölüm | Açıklama |
|---|---|
| Seçilen strateji | Eksik doldurma, ölçekleme, kodlama, aykırı değer ve özellik seçimi ayarları |
| Çapraz doğrulama | Strateji seçiminde kullanılan skor |
| Held-out test | Baştan ayrılan %20'lik bölümde, seçim bittikten sonra bir kez ölçülen skor |
| Deneme geçmişi | Başarısız ve reddedilenler dahil bütün denemeler |
| Veri kaynağı | Verinin geldiği yer, kaynak bağlantısı ve [lisansı](#veri-setinin-lisansı) |
| Deneyim belleği | Mod D'de benzer deneyim bulunup bulunmadığı |

Sınıflandırmada makro-F1 ve balanced accuracy için **yüksek**, regresyonda RMSE ve MAE için **düşük** değer iyidir. Raporu CSV veya JSON olarak indirebilirsiniz.

### Veri setinin lisansı

Lisans; aday listesinde, veri seti ekranlarında ve raporda gösterilir. OpenML veya UCI ne bildirdiyse o yazılır, yanında lisansın okunduğu adrese bağlantı bulunur.

- **"kaynağın beyanı"**, hukuki bir doğrulama **değildir**. Veriyi yayımlamadan veya ticari amaçla kullanmadan önce kaynak sayfasını okuyun.
- **"Bilinmiyor / doğrulanmadı"**, kaynağın lisans bildirmediğini veya dosyayı sizin yüklediğinizi gösterir. Sistem tahmin yürütmez.

### Karar kaynakları

| Etiket | LLM mi? | Anlamı |
|---|---|---|
| Sabit temel | Hayır | Mod A'nın değişmez ayarı |
| Kural tabanlı (profil) | Hayır | Mod B'nin tek seçimi |
| Kural tabanlı (geri bildirim) | Hayır | Önceki skorlara göre bir ayarı değiştiren politika |
| Deterministik aday listesi | Hayır | `stub`: sabit liste, geri bildirimi kullanmaz |
| Bellekten / Bellekten (uyarlanmış) | Hayır | Benzer bir veri setinde işe yaramış strateji |
| LLM | Evet | Gerçek sağlayıcının önerisi |
| LLM yedeği (kural tabanlı) | Hayır | Sağlayıcı yanıt vermediği için kural tabanlı öneri |

### Analiz neden bitti?

| Neden | Anlamı |
|---|---|
| Tamamlandı (tek deneme) | Mod A veya B |
| Maksimum deneme sayısına ulaşıldı | Deneme hakkı bitti |
| Erken durdurma | Art arda iki deneme iyileşme getirmedi |
| Yeni strateji kalmadı | Önerilecek denenmemiş strateji yok |
| Süre sınırına ulaşıldı / LLM çağrı bütçesi tükendi | Çalışma sınırı doldu |
| Ardışık başarısız denemeler | Art arda iki deneme hata verdi |
| Yarıda kaldı | Backend yeniden başlatıldı; analizi tekrar başlatın |

## 6. Sık karşılaşılan durumlar

| Durum | Ne yapmalı? |
|---|---|
| "Uygun veri seti bulunamadı" | Konuyu İngilizce yazın, kısıtları gevşetin veya CSV yükleyin |
| "Yalnızca CSV dosyaları desteklenir" | Dosyayı CSV olarak kaydedin |
| Listede "dosya yok" yazıyor | Veri dosyası sunucuda değildir; o kayıtla analiz başlatılamaz |
| "Çok fazla istek" | Belirtilen süre kadar bekleyin |
| Mod D bellekte bir şey bulamadı | Benzerlik eşiğini (0,80) aşan başka bir veri seti yoktur; D bu durumda C gibi çalışır |

## 7. Gizlilik

- Ham veri LLM sağlayıcısına gönderilmez. LLM modunda yalnızca sayısal profil özeti, deneme geçmişi ve skorlar; aramada ise isteğiniz ve adayların üst verisi gönderilir.
- Deneyim belleği kullanıcılar arasında ortaktır, fakat başkasının dosya adı, dosya özeti ve hata iletisi gösterilmez.
- Aynı içeriği yükleyen iki kullanıcı birbirinin dosya adını, profilini veya seçtiği hedef sütunu görmez.
