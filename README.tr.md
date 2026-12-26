# Junior AI Restaurant

**Claude, GPT, Gemini ve ücretsiz yerel modeller, Windows bilgisayarındaki tek bir sohbet penceresinde ekip olarak
çalışır.**

[![Son sürüm](https://img.shields.io/github/v/release/demirfurkii/Junior-AI-Restaurant?label=s%C3%BCr%C3%BCm&color=1f43a8)](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest)
![Windows 10 ve 11](https://img.shields.io/badge/Windows-10%20%7C%2011-1f43a8)
![18 dil](https://img.shields.io/badge/dil-18-1f43a8)
[![MIT lisansı](https://img.shields.io/badge/lisans-MIT-1f43a8)](LICENSE)

[English](README.md) · **Türkçe**

Ne istediğini yazarsın; baş şef işi görevlere böler, testleri yazar, hangisini kimin yapacağını önerir. Sen planı
onaylamadan hiçbir şey çalışmaz. Sonra ekip dosyaları yazar, testler senin bilgisayarında koşar. Sonucu beğenmezsen
bütün turu tek tıkla geri alırsın.

Elindeki aboneliklerle çalışır, API anahtarı kullanmaz.

![Onay bekleyen üç görevli bir plan; her görevin yanında kimin yapacağını seçtiğin liste var](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/plan.png)

<sub>Ekran görüntülerindeki sohbetler ve kota sayıları örnektir.</sub>

## Neler yapar

- **Tek sohbette birkaç model.** Normal yazınca baş şef cevaplar. `@opus`, `@gemma` veya `@herkes` yazınca ötekilere
  sorarsın.
- **İş yap kipi.** Şef proje klasörünü okur, plan hazırlar. Her görevi başka üyeye verebilir, ne kadar düşüneceğini
  seçebilirsin.
- **Şefin kendi işini de paylaştır.** Araştırma, planlama, promptlar ve son kontrol ayrı modellere gidebilir.
- **Geri alınabilen değişiklikler.** Dosyalar değişmeden önce kopyalanır. Test geçmezse dosya eski haline döner.
- **Kalan hak gözünün önünde.** Ekip panelinde her aboneliğin kalanı yazar. Baş şefin hakkı bitince yedek şef
  devralabilir.
- **Yerel modeller.** Qwen ve Gemma ekran kartında ücretsiz çalışır, onlara yazdıkların bilgisayarında kalır.
- **Telefon.** Karekodu okutup aynı sohbetleri her yerden kullanırsın. Telefona bir şey kurulmaz.
- **Web araştırması, fotoğraf, bildirim, sohbetlerde arama, kendi renklerin** ve istersen sohbetlerinin kendi Google
  Drive'ında bir kopyası.

Hepsi [kılavuzda](restoran/OKUBENI.md) ayrıntılı anlatılır.

![Dört üye aynı soruyu tek sohbette cevaplıyor](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/chat.png)

## Gerekenler

- Windows 10 (1809 veya sonrası, 64 bit) ya da Windows 11. Mac'te ve Linux'ta çalışmaz.
- Ücretli bir Claude aboneliği: Pro, Max, Ultra veya Team.
- İsteğe bağlı: GPT üyeleri için ChatGPT Plus, Pro veya Team; Google üyeleri için Google AI Pro veya Ultra.
- İsteğe bağlı: yerel modeller için en az 4 GB belleği olan NVIDIA veya AMD ekran kartı.

Gerisini kurucu getirir.

## Kur

1. [Son sürümü
   indir](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/Junior-AI-Restaurant.zip), bir
   klasöre çıkar (sağ tık → **Tümünü ayıkla**).
2. Çıkan klasördeki **Install.cmd** dosyasına çift tıkla. Ekibini ve [sohbetlerinin nerede
   saklanacağını](#sohbetler-nerede-saklanır) seç, **Kur**'a bas.
3. Açılan sayfada Claude hesabına gir. GPT, Gemini, Google Drive veya telefonu seçtiysen onların giriş sayfaları da
   sırayla açılır.

![Kurulum penceresi: solda seçimler, sağda adımlar ve inen boyut](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/setup.png)

Restoran kullanılabilir olunca kendisi açılır ve ona isim vermeni ister. Yerel modeller o sırada hâlâ iniyor olabilir;
kurulum penceresini "Restoranın hazır" yazana kadar kapatma. Yarıda kalırsa Install.cmd'yi yeniden aç, kaldığı yerden
sürer.

Kurucu, kod imza sertifikası olmayan bir betiktir; bu yüzden Windows uyarabilir. **Çalıştır**'a, "bilgisayarınızı
korudu" yazıyorsa **Ek bilgi → Yine de çalıştır**'a bas. İstersen önce [install.ps1](restoran/install.ps1) dosyasını
oku.

### Yapay zekâna da kurdurabilirsin

Çıkardığın klasörü, bilgisayarında komut çalıştırabilen yapay zekânla aç (Claude Code, Codex, Cursor, Antigravity gibi)
ve şunu yaz:

> README.md'yi oku ve restoranı kur.

### Ne iner

| Program | Ne için | İndirme |
|---|---|---|
| Python, Claude Code, graphify | restoranın kendisi, baş şef, kod haritası | 0,4 GB |
| Ollama ve yerel modeller | ücretsiz üyeler. Ekran kartının belleğine göre 1–3 model seçilir, 4 GB'tan küçükse atlanır | 5–14 GB |
| Google Drive, istersen | sohbetleri Drive'da saklamak | 0,3 GB |
| Tailscale, istersen | telefondan girmek | 0,2 GB |
| ChatGPT uygulaması, istersen | GPT üyeleri | 1,9 GB |
| Antigravity, istersen | Google üyeleri | 0,3 GB |

Hepsi yayımcısının kendi kaynağından iner. Kurulu olan atlanır.

## Diller

English, Türkçe, Deutsch, Français, Español, Português (Brasil), Italiano, Nederlands, Polski, Русский, Українська,
العربية, हिन्दी, Bahasa Indonesia, Tiếng Việt, 日本語, 한국어 ve 简体中文.

![Almanca başlangıç sayfası, Japonca bir plan ve Arapça başlangıç sayfası](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/languages.png)

Kurulum, Windows'unun dilinde açılır; o dil listede yoksa İngilizce açılır. Dili oradan veya sonra **Ayarlar → Dil**'den
değiştirirsin. Ekip, hangi dilde yazarsan o dilde cevap verir.

Türkçe dışındaki çevirileri makine yaptı, anadili o olan kimse kontrol etmedi. Kendi dilinde yanlış bir şey görürsen
bildir veya düzelt: her dil [`restoran/diller`](restoran/diller) içinde bir dosyadır. Yeni dil eklemek için o
dosyalardan birini yeni dil koduyla çoğalt, her satırın sağ tarafını çevir ve kodu [`restoran/dil.py`](restoran/dil.py)
içindeki `DILLER` listesine ekle. Eksik satır İngilizce görünür.

## Sohbetler nerede saklanır

- **Kendi diskimde:** yalnızca bu bilgisayarda. Drive'a hiçbir şey yazılmaz; bilgisayar bozulursa sohbetler de gider.
- **Google Drive'da:** restoran bu bilgisayardaki sohbetlerle çalışır, her değişikliği yarım dakika içinde Drive'ındaki
  `Junior AI Restaurant` klasörüne yazar, fotoğrafları da. Ayrıca her gün tarihli bir yedek alır. Yeni bilgisayara kurup
  aynı Google hesabıyla Drive'ı seçince sohbetlerin geri gelir. Yazdığın her şey, şifre yazdıysan o da Google hesabına
  gider. Aynı sohbeti iki bilgisayarda birden sürdürme, Drive'da son yazılan kalır.

Ekibin yazdığı proje dosyaları her iki seçimde de yalnızca bu bilgisayarda durur. Seçimi değiştirmek için Install.cmd'yi
yeniden aç; daha önce Drive'a yazılanlar silinmez.

## Üyeleri aç, kapat

GPT veya Google aboneliğin yoksa bir şey yapman gerekmez: hesabı uygun olmayan üyeyi kurucu kapatır, şef ona iş vermez.
İstediğin üyeyi **Ayarlar**'dan açıp kapatırsın. Açarken restoran hesabını kontrol eder, uygun değilse nedenini yazar.
Kurulumda atladığın programları **Eksikleri kur** getirir.

## Telefon

![Telefonda başlangıç sayfası, bir plan ve bitmiş bir iş](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/phone.png)

Restoran internette bir adrese açılır, telefona program veya VPN kurulmaz. Yeni telefon, bilgisayar ekranındaki karekodu
okutarak girer. Karekod bir kez işe yarar ve 10 dakika geçerlidir. Giren kişi bilgisayarında iş çalıştırabilir; karekodu
kimseyle paylaşma.

**Bilgisayarda**

1. Kurarken telefonu seçmediysen **Ayarlar → Eksikleri kur** ile Tailscale'i kur. Ücretsiz hesap yeter.
2. Sol altta **Telefonu bağla → İnternete aç**. İlk seferde bir izin bağlantısı çıkar: aç, onayla, düğmeye yeniden bas.
   Karekod o pencerede çıkar. Windows Güvenlik Duvarı sorarsa **İptal** yeterli.

**Telefonda**

3. Kamerayı ekrandaki karekoda tut, çıkan bağlantıya dokun. İlk seferde adresin açılması 10 dakikayı bulabilir; bu arada
   karekodun süresi dolarsa **Yeni karekod**'a bas.
4. **Paylaş → Ana Ekrana Ekle → Ekle**, sonra gelen simgeye dokun. Restoran artık oradan uygulama gibi açılır.
5. Bildirim istersen simgeden aç, sol üstteki düğme → **Ayarlar → Bildirimler**. Bildirimde yalnızca sohbetin adı ve
   durumu yazar.

<details>
<summary>Telefonunda bir adım farklı görünüyorsa</summary>

- iPhone'da **Paylaş** görünmüyorsa önce Safari'nin menü düğmesine dokun. **Ana Ekrana Ekle** listenin aşağısındadır,
  yoksa en alttaki **Eylemleri Düzenle**'den eklenir. **Web Uygulaması Olarak Aç** açık kalsın.
- Android'de Chrome'da sağ üstteki **⋮** → **Yükle ve kısayol oluştur** (bazı sürümlerde **Ana ekrana ekle**).
- Karekod okutamıyorsan veya simge giriş isterse şifreyle gir: **Telefonu bağla → Şifre, adres ve erişim ayarları**.
  Başka yerde kullanmadığın, en az 12 karakterlik bir şifre kaydet, **Yeni cihaza izin ver**'e bas, telefonda 10 dakika
  içinde şifreni yaz.

</details>

Telefon, bilgisayar uyanık ve restoran penceresi açıkken çalışır. Windows açılınca restoran da kendiliğinden gelsin
istersen **Ayarlar → Bilgisayarla birlikte başlasın**. İnternetten kaldırmak için **Telefonu bağla → Şifre, adres ve
erişim ayarları → İnternet erişimini kapat**.

## Gizlilik ve güvenlik

- Yazdığın, kullandığın modelin şirketine gider: Claude için Anthropic, GPT için OpenAI, Antigravity için Google. Yerel
  modeller bilgisayarında çalışır. Başka şirketin modeli şef olunca metnin nereye gittiği ekranda yazar.
- Restoranın kendi sunucusu yoktur, kullanım verisi toplamaz. Girişlerin, sohbetlerin ve ayarların kurulum klasöründe
  durur.
- `.env`, anahtar ve kimlik dosyaları okunmaz ve değiştirilmez. Görev GPT veya Google modeline gitmeden önce şifre gibi
  görünen değerin yerine işaret konur. Bu süzgeç her şeyi yakalayamaz; sohbete ve görevlere gizli bilgi yazma.
- Testler senin Windows hesabınla çalışan koddur. Onaylamadan önce plandaki teste bak, projelerini git'te tut.
- Restorana internetten yalnızca sen açarsan girilir; yeni cihaz karekod veya şifre ister.

## Yeni sürüm, kaldırma

Restoran her açılışta GitHub'da yeni sürüm var mı bakar, varsa kendisi kurar. Sohbetler, işler, ayarlar ve bağlı
telefonlar kalır. Yeni sürüm bilgisayarında açılmazsa eskisine döner. Yalnızca yayınlayanın imzaladığı sürüm kurulur.
Sürüm numarası **Ayarlar**'ın altında yazar.

Elle kurmak için restoranı kapat, yeni zip'i çıkar, içindeki Install.cmd'yi aç.

Kaldırmak için **Ayarlar → Bilgisayarla birlikte başlasın**'ı kapat, sonra masaüstü simgesini,
`%USERPROFILE%\Junior-AI-Restaurant` klasörünü (sohbetlerin de oradadır) ve `%LOCALAPPDATA%\Junior-AI-Restaurant`
klasörünü sil. Programları Windows'un Uygulamalar ayarından kaldırırsın.

## Sorun çıkarsa

| Belirti | Yapılacak |
|---|---|
| "Kurulum durdu" | Altında yazan nedeni gider, **Yeniden dene**'ye bas. |
| "winget yok" | Microsoft Store'dan **Uygulama Yükleyicisi**'ni kur veya güncelle, yeniden dene. |
| "Claude oturumu kapalı" veya "abonelikle değil" | Install.cmd'yi yeniden aç, abonelik hesabınla gir. Console (API) hesabı ücret çıkmasın diye kabul edilmez. |
| Sol altta "Drive sorunu" | Google Drive uygulamasını aç, hesabına gir. Restoran bu arada çalışır, Drive gelince eksikleri yazar. |
| Bir üye görünmüyor | **Ayarlar**'dan aç. Orada "Kurulu değil" yazıyorsa **Eksikleri kur**. |
| "Hakkı bitti" | İş kaybolmaz. Hak yenilenince **Devam et**'e bas ya da mesaj kutusunun altından başka şef seç. |
| Yerel model çok yavaş | Ekran kartına sığmıyordur. **Ayarlar**'dan önce Qwen 3 8B'yi kapat. |
| Simgeye tıklanınca pencere açılmıyor | `restoran` klasöründe `python sunucu.py` çalıştır, hatayı oku. 8765 numaralı kapıdan söz ediyorsa o kapıyı başka program tutuyordur. |
| "imzası doğrulanamadı" | Program resmî kaynaktan gelmemiş veya bozuk. Resmî kaynaktan yeniden kur. |
| "Codex hesabı değişti" | ChatGPT hesabını bilerek değiştirdiysen kurulum klasöründeki `.junior\astra-account.sha256` dosyasını sil. |
| "Antigravity ayarında incelenmesi gereken seçenek var" | Yazan ayar izinleri veya ücreti etkileyebilir. `agy` içinde `/config` ile varsayılana döndür. |
| Telefonda "karekod kullanılmış veya süresi dolmuş" | Bilgisayarda **Telefonu bağla**, çıkan yeni karekodu okut. |
| Telefonda "Yeni cihaz girişi kapalı" | Karekodla gir ya da bilgisayarda **Yeni cihaza izin ver**'e basıp 10 dakika içinde şifreni yaz. |
| Telefonda adres açılmıyor | Bilgisayar uyanık, restoran açık mı? Adres yeniyse 10 dakika bekle. |
| Bildirim gelmiyor | iPhone'da iOS 16.4 veya üstü gerekir ve restoran ana ekrandaki simgeden açılmalı. Telefonun Ayarlar → Bildirimler bölümüne de bak. O an ekranında duran sohbet için bildirim gelmez. |
| Şifre unutuldu | Karekodla girmek için şifre gerekmez. Yeni şifre kaydedersen bütün telefonlar yeniden girer. |

Başka bir şeyse [sorun bildir](https://github.com/demirfurkii/Junior-AI-Restaurant/issues); `install.log` dosyasının son
satırlarını veya ekrandaki mesajı ekle. Şifre, adres ve karekod ekleme.

## Geliştirenler için

Restoran yalnızca Python'un standart kütüphanesiyle yazıldı, ekranı derleme istemeyen tek bir HTML sayfasıdır. Testler:

```powershell
cd restoran
python -m unittest
cd ..
python -m unittest test_chefs
```

Dosya adları ve kod açıklamaları Türkçe, ekrandaki metinler kodda İngilizcedir; çeviriler `restoran/diller` içindedir.
Hangi dosyanın ne yaptığı [kılavuzda](restoran/OKUBENI.md#dosyalar) yazar.

## Lisans ve kullanılanlar

Junior AI Restaurant [MIT lisansıyla](LICENSE) yayınlanır.

Restoranla üç eklenti gelir, lisansları `.claude/skills` içindedir: ponytail (MIT), antialgorithm (MIT) ve caveman
(Apache-2.0). Claude Code, Codex, Antigravity, Ollama, graphify, Tailscale ve Google Drive ayrı kurulur ve kendi
koşullarıyla kullanılır.

Bu bağımsız bir projedir; Anthropic, OpenAI, Google veya burada adı geçen öteki programların yapımcılarıyla bir bağı
yoktur. Ürün adları sahiplerinindir. Kendi hesaplarını kullanırsın, o hizmetlerin koşullarına uymak sana aittir.

Kurulumu yapan yapay zekâ için adımlar İngilizce sayfada: [Installing with an AI
assistant](README.md#installing-with-an-ai-assistant).
