# Pusula – Yol haritası (19.12.2026 itibarıyla)

Kural: Her yeni alan aynı karar formatını kullanır: **olasılık (%) · risk (%, kötü senaryo) · sinyal**
(Güçlü Al / Al / Tut / Azalt / Uzak dur-Sat), 1g/1h/1a/3a/6a/12a ufukları, haberli/habersiz karşılaştırma,
güvenilirlik karnesi. Geçmiş testi geçemeyen sinyal yalnızca "izleme" olarak gösterilir.

## Sıradaki adımlar (gece işinin ilk sonuçları değerlendirildikten sonra)
00. **İşlem döngüsü (öncelik 1):** üçlü bariyer modeli – endekse GÖRELİ getiri, bariyerler ±2×aylık oynaklık (sabit,
    optimize edilmez), tutma süreleri 1/3/6 ay. Çıktılar: P(yükseliş önce), P(düşüş önce), P(süre doldu), beklenen getiri.
    Fırsat listesi (profile göre en güçlü 3-4 hisse; giriş aralığı, hedef, stop, beklenen süre),
    çıkış radarı (yeşil/sarı/kırmızı; iz süren stop zirve−2σ, sarıda zirve−1σ), strateji testi
    (aylık giriş + radar/stop çıkışları + komisyon; zirveye göre satış verimi). 12 aylık ufuk kaldırılır.
0a. **Canlı karne / gerçekleşen sonuçlar:** arşivlenen her sinyalin ufku dolunca gerçek sonuçla karşılaştırılması;
    "geçmiş testte %X → canlıda %Y" tablosu; canlı isabet belirgin düşerse o ufuk otomatik "izleme" moduna geçer.
    Hisse sinyallerine bootstrap fark testi, karneye işlem maliyeti, hayatta kalma yanılgısı uyarısı.
0b. **Bildirim (e-posta, Gmail uygulama şifresiyle; secrets: MAIL_USER, MAIL_APP_PASSWORD, MAIL_TO):** gece işi sonunda
    giriş tetikleyicileri (fırsat listesi) ve çıkış tetikleyicileri (radar sarı/kırmızı, stop) varsa tek bir özet e-posta.
0c. **Dolar ve altın için de giriş/çıkış radarı:** TCMB/Fed açıklamaları, CDS, kur baskısı, küresel risk iştahı.
1. Model ekleri – 1. grup: sektör momentumu, hisseye özgü oynaklık, VIX / ABD faiz eğrisi / kredi primi / dolar endeksi / Brent, TCMB faiz değişimi
2. Eurobond alanı: başa baş kur hesaplayıcısı, Eurobond vs dolar mevduatı vs TL faiz, Eurobond'u dağılım modeline 6. varlık olarak ekleme (banka üzerinden alım)
3. Gelecek temaları menüsü (Midas ile doğrudan ABD hissesi):
   - Enerji: GEV, VST, CEG, BE, CAT, NEE, FE, ETN
   - Veri merkezi: EQIX, DLR, VRT, DELL, STRL, PWR, JCI, ANET, CIEN, FN
   - Siber güvenlik: PANW, CRWD, ZS, NET, FTNT, CHKP
   - Hesaplama: NVDA, AVGO, AMD, MRVL, COHR, MU, SNPS, TSM, SNDK, LRCX
   - Türkiye: ASTOR, EUPWR, ODINE, GESAN, KONTR, ASELS
   - Tema rotasyonu, tema fonuna göre kıyas (CIBR, SMH, DTCR), aşırı ısınma uyarısı, hyperscaler capex öncü göstergesi
4. Gelişmekte olan piyasalar menüsü: ülke ETF'leri, ülke rotasyonu, kur filtresi, TEFAS karşılıkları
5. Model ekleri – 2. grup: bilanço sürprizi (ABD), yönetici alımları, yabancı payı (TR), pay geri alımları, CDS
6. Finansal tablolar (önce ABD/SEC, sonra TR – TMS 29 ve açıklanma tarihi kuralına dikkat)
7. Aday dağılım varlıkları: gümüş, TL tahvil fonu, gelişmekte olan piyasalar, emtia
8. Dağılım önerilerini de gece dosyaya yaz (sohbetten okunabilsin)
