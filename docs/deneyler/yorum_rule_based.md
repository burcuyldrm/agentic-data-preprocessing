## Sonuçların yorumu

**H1 desteklenmedi.** Geri bildirimli seçim (C), sabit ön işlemeden (A) ortalama %0,65, tek aşamalı seçimden (B) %0,57 daha iyi skor verdi. Yön olumludur, 10 veri setinin 7'sinde C öndedir. Ancak önceden yazılan iki koşul da sağlanmadı: Holm düzeltmeli p 0,074'tür ve güven aralığı sıfırı içerir. Düzeltmesiz p değerinin (0,037) 0,05'in altında olması kararı değiştirmez.

- Kazanç üç veri setinde toplanır: `sick` (A'ya göre +%3,1), `california_housing` (+%2,1) ve `eucalyptus` (+%1,4). `sick` setinin tamamında, `california_housing` setinin bütün tohumlarında ve `eucalyptus` setinin 4 tohumunda seçilen strateji aykırı değer kırpma içerir. Bu gözlem sonradan yapıldı, ayrıca sınanmadı.
- `vehicle`, `adult` ve `bike_sharing` setlerinde fark yok denecek kadar küçüktür.
- `student_performance` setinde C, A'dan %1,2 daha kötüdür. CV'de seçilen strateji teste taşınmamıştır.

**H2 desteklenmedi.** Bellekli seçim (D), C'den %1'den fazla kötü değildir; başarı koşulu sağlandı. Fakat bellek deneme tasarrufu getirmedi. En iyi skora ikisi de ortalama 2,24. denemede ulaştı, toplam deneme C'de 3,78, D'de 3,86'dır.

- Etki veri setine göre yön değiştirir. `abalone` (2,4'ten 1,0'a) ve `california_housing` setlerinde bellek en iyi skora daha erken ulaştırdı. `auto_mpg`, `bike_sharing`, `eucalyptus` ve `vehicle` setlerinde geciktirdi.
- 20 koşuda bellek eşiğin üstünde benzer kayıt bulamadı ve D, C ile birebir aynı sonucu verdi.
- D, C'nin en iyi CV skoruna 50 koşunun 12'sinde ulaşamadı.
- D'nin yararı strateji üretiminde görülür: istemciye başvuru koşu başına 3,92'den 2,38'e indi. Bu ölçüt karar kuralında yoktu. LLM kolunda çağrı tasarrufu anlamına gelebilir, ancak o kol koşulmadı.

**%2 iyileşme hedefi tutmadı.** Hedef en az 5 veri setiydi, 2 veri setinde (`sick`, `california_housing`) sağlandı.

**Süreler karşılaştırılmamalı.** `adult` setinde C ve D aynı strateji dizisini çalıştırdığı halde ortalama süreleri 97 ve 132 saniyedir. Fark, paylaşılan makinedeki yükten gelir, yöntemden değil. Yakınsama uyarısı veren 10 koşunun tümü `adult` setindedir.

**Tekrarlanabilirlik.** Tohum 42 için `adult` dışındaki 9 veri setinde dört yöntem (36 koşu) ayrı bir klasörde yeniden çalıştırıldı. Skorlar, deneme sayıları ve bölme özetleri birebir aynı çıktı.
