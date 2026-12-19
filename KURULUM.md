# 🧭 Pusula – Kurulum Rehberi

Bu rehberi **bilgisayardan** uygulaman daha kolay olur. Toplam süre yaklaşık 15 dakika.

## A) İnternete kurulum (önerilen – telefondan da açılır)

### 1. Kodu GitHub'a yükle
1. github.com'a giriş yap.
2. Sağ üstteki **+** işaretine bas ve **New repository** seç.
3. İsim olarak `pusula` yaz. **Private** seçebilirsin. **Create repository** düğmesine bas.
4. Açılan sayfada **uploading an existing file** bağlantısına tıkla.
5. Zip'ten çıkan `pusula` klasörünün **içindeki her şeyi** (app.py, core, views, .streamlit, requirements.txt …) sürükleyip bırak.
   - `.streamlit` klasörü görünmüyorsa Windows Gezgini'nde **Görünüm > Gizli öğeler** seçeneğini aç.
6. En alttaki **Commit changes** düğmesine bas.

### 2. Streamlit Cloud'da yayınla
1. **share.streamlit.io** adresine git ve **Continue with GitHub** ile giriş yap.
2. **Create app** düğmesine bas, sonra **Deploy a public app from GitHub** seç.
3. Repository olarak `pusula`, branch olarak `main`, main file path olarak `app.py` seç.
4. **Advanced settings > Secrets** kutusuna aşağıdakini yapıştır ve tırnakların içine kendi anahtarlarını yaz:
   ```
   EVDS_API_KEY = "buraya-evds-anahtarın"
   FINNHUB_API_KEY = "buraya-finnhub-anahtarın"
   MARKETAUX_API_KEY = ""
   ```
5. **Deploy** düğmesine bas. İlk açılış birkaç dakika sürer.
6. Sana `https://....streamlit.app` gibi bir link verilecek. Bu linki iPhone'da Safari'den aç, **Paylaş > Ana Ekrana Ekle** ile uygulama gibi kullanabilirsin.

> Repo **private** ise uygulama da yalnızca senin açabileceğin şekilde ayarlanabilir: Streamlit'te uygulamanın **Settings > Sharing** bölümünden yapılıyor.

## B) Sadece kendi bilgisayarında (yedek yöntem)
1. python.org'dan Python'u indirip kur. Kurulumda **"Add Python to PATH"** kutusunu işaretle.
2. `.streamlit` klasöründeki `secrets.toml.example` dosyasının adını `secrets.toml` yap ve anahtarlarını içine yaz.
3. `Pusula_Baslat.bat` dosyasına çift tıkla. İlk açılışta kurulum birkaç dakika sürer, sonra tarayıcıda uygulama açılır.

## Kontrol
Uygulamada **Ayarlar & Kurulum** sayfasında "Yahoo Finance ✅" ve "TCMB EVDS ✅" görüyorsan her şey tamam demektir. Sarı **DEMO VERİ** uyarısı da kaybolur.

## Sorun çıkarsa
Ayarlar sayfasındaki hata mesajının ekran görüntüsünü bana gönder, birlikte çözeriz.
