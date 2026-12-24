# QBTranslator

**Sürüm 2.2.0. PySide6 ile yazılmış hızlı ve yerel öncelikli Windows çeviri uygulaması.**

[English README](README.md)

QBTranslator, herhangi bir uygulamada seçtiğiniz metni global kısayolla çevirir ve
sonucu imlecin yanında gösterir. Ekran bölgesi seçerek OCR ile metin okuyabilir ve
aynı balonda çevirebilir. Geçmiş ve kayıtlı kelimeler bilgisayarınızda kalır.

![QBTranslator ana pencere](docs/images/main-window-tr.png)

## Özellikler

- Herhangi bir uygulamada metin seçip `Ctrl+Alt+T` tuşlarına basın. Çeviri imlecin
  yanındaki balonda açılır.
- Metin zaten hedef dildeyse ikinci dilinize çevrilir.
- `Ctrl+Alt+O` ile ekranda bir alan seçin, içindeki yazı çevrilsin. Bu özellik
  Ayarlar'dan açılır. Yazıyı Windows OCR kendi bilgisayarınızda okur.
- Motorlar: Google Translate, MyMemory, LibreTranslate, Lingva ve OpenAI uyumlu LLM'ler
  (Ollama, LM Studio gibi).
- Ayarlar, her motorun metni hangi sunucuya gönderdiğini gösterir. "Yalnızca yerel"
  açıkken bilgisayarınızda çalışmayan motorlar kullanılmaz.
- Pano izleme varsayılan olarak kapalıdır. Açıksa parola, kart numarası, IBAN, kimlik
  numarası veya anahtara benzeyen metin siz onaylamadan gönderilmez.
- Aranabilir geçmiş ve kelime listesi, CSV olarak kaydetme ve kartlarla çalışma.
- Açık ve koyu tema, Türkçe ve İngilizce arayüz.
- Ayarlar değiştirildiği anda kaydedilir, son değişiklik geri alınabilir.

## İndirme

En son sürümü
[Releases](../../releases) sayfasından indirin.

| Paket | Öneri |
|---|---|
| `QBTranslator-Setup-<sürüm>.exe` | Yönetici hakkı gerektirmeyen kullanıcı kurulumu |
| `QBTranslator-<sürüm>-windows-x64.zip` | En hızlı açılış ve en düşük bellek kullanımı |
| `QBTranslator-Portable-<sürüm>.exe` | Tek dosya taşınabilir sürüm |

Kurulum sürümünde Python gerekmez. OCR için ilgili Windows OCR dil paketi
kurulmalıdır. Windows OCR kullanılamıyorsa Tesseract isteğe bağlı yedek olarak
kullanılabilir.

İlk açılışta diller ve çeviri motoru sorulur. Siz açmadıkça uygulama Windows ile
başlamaz ve güncelleme denetlemez.

## Kaynaktan çalıştırma

```powershell
cd C:\path\to\QBTranslator
python -m pip install -e ".[dev]"
python -m qbtranslator
```

Paket kurmadan:

```powershell
python run.py
```

## Komut satırı

```text
--background, --minimized   Sistem tepsisinde gizli başlat
--quit                      Arka plandaki uygulamayı kapat
--selftest                  Qt, varlık, içe aktarma ve çeviri testleri
```

## Derleme

```powershell
python -m pip install pyinstaller==6.20.0
powershell -ExecutionPolicy Bypass -File build_tools\build.ps1
```

Çıktılar `release/` klasörüne yazılır. Onedir paket hızlı açılış için önerilir.
Tek dosya sürüm ilk açılışta geçici dizine çıkarma yaptığı için biraz daha yavaştır.

## Gizlilik

- Telemetri veya arka plan yüklemesi yoktur.
- Çevrilen metin yalnızca Ayarlar'da seçilen motora gönderilir. Yedek motorlar
  açıksa hata durumunda sırayla MyMemory, Lingva, LibreTranslate ve Google'a da
  gider. "Yalnızca yerel" ayarı bunu tamamen engeller.
- Pano izleme, parola yöneticilerinin gizli işaretlediği içeriği atlar ve gizli veriye
  benzeyen metinde önce sorar. Denetim bilgisayarınızda yapılır, yaygın biçimleri tanır
  ve bazılarını kaçırabilir.
- Güncelleme denetimi isteğe bağlıdır. Günde bir kez GitHub'dan son sürüm numarası
  okunur; GitHub, her web isteğinde olduğu gibi IP adresinizi görür. Kendiliğinden bir
  şey indirilmez ve kurulmaz.
- Geçmiş, kelimeler ve ayarlar `%LOCALAPPDATA%\QBTranslator\data` altında tutulur.
- API anahtarları yerel `config.json` dosyasında Windows DPAPI ile şifrelenir;
  yalnızca aynı bilgisayardaki aynı Windows hesabı okuyabilir.
- API anahtarları internetteki sunuculara şifresiz (http) bağlantıyla gönderilmez ve
  yönlendirmeyle başka bir sunucuya aktarılmaz.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE) ve
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyalarına bakın.
