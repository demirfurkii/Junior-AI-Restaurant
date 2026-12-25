# Junior AI Restaurant

Birkaç yapay zekâ aynı pencerede çalışır. Claude baş şeftir: işi böler, sen onaylarsın, ekip dosyaları yazar, testler
senin bilgisayarında koşar. Şef bilmediğini internette arar, kaynağını yazar. İstersen telefondan da girersin.

**Gereken:** Windows 10 (1809 veya sonrası) ya da Windows 11 ve ücretli bir Claude aboneliği (Pro, Max, Ultra veya Team). Gerisini
kurucu getirir. Mac'te ve Linux'ta çalışmaz.

## Kur

1. [Son sürümü indir](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/Junior-AI-Restaurant.zip), bir klasöre çıkar (sağ tık → **Tümünü ayıkla**).
2. Çıkan klasördeki **Kur.cmd** dosyasına çift tıkla. Önce sohbetlerinin nerede saklanacağını sorar: `1` kendi diskin, `2` Google
   Drive ([farkı](#sohbetler-nerede-saklanır)). Sonra ne ineceğini gösterir. İstediğin seçmelilerin numarasını yaz,
   **Enter**'a bas.
3. Açılan sayfada Claude hesabına gir. Google Drive, GPT, Antigravity veya telefonu seçtiysen onların giriş sayfaları da sırayla açılır.

Sonra restoran kendisi açılır ve ona isim vermeni ister. Yerel modeller bu sırada inmeye devam eder; kurulum penceresini
`BİTTİ` yazana kadar kapatma. Yarıda kalırsa Kur.cmd'yi yeniden aç, kaldığı yerden sürer.

Windows dosyayı açarken uyarırsa **Çalıştır**'a, "bilgisayarınızı korudu" yazıyorsa **Ek bilgi → Yine de çalıştır**'a bas.

### Yapay zekâna da kurdurabilirsin

Klasörü, bilgisayarında komut çalıştırabilen yapay zekânla aç (Claude Code, Codex, Cursor, Antigravity gibi) ve şunu yaz:

> README.md'yi oku ve restoranı kur.

### Ne iner

| Program | Ne için | İndirme |
|---|---|---|
| Python, Claude Code, graphify | restoranın kendisi, baş şef, kod haritası | 0,4 GB |
| Ollama ve yerel modeller | ücretsiz üyeler. Ekran kartının belleğine göre 1–3 model seçilir, 4 GB'tan küçükse atlanır | 5–14 GB |
| Google Drive, istersen | sohbetleri Drive'da saklamak | 0,3 GB |
| Tailscale, istersen | telefondan girmek | 0,2 GB |
| ChatGPT uygulaması, istersen | GPT üyesi, ChatGPT Plus, Pro veya Team aboneliği ister | 1,9 GB |
| Antigravity, istersen | Antigravity üyesi, Google AI Pro veya Ultra aboneliği ister | 0,3 GB |

Hepsi yayımcısının kendi kaynağından iner. Kurulu olan atlanır.

## Sohbetler nerede saklanır

- **Kendi diskimde:** yalnızca bu bilgisayarda. Drive'a hiçbir şey yazılmaz; bilgisayar bozulursa sohbetler de gider.
- **Google Drive'da:** restoran bu bilgisayardaki sohbetlerle çalışır, her değişikliği yarım dakika içinde Drive'ındaki
  `Junior AI Restaurant` klasörüne yazar, fotoğrafları da. Ayrıca her gün tarihli bir yedek alır. Yeni bilgisayara kurup aynı Google
  hesabıyla Drive'ı seçince sohbetlerin geri gelir. Yazdığın her şey, şifre yazdıysan o da Google hesabına gider. Aynı sohbeti iki
  bilgisayarda birden sürdürme, Drive'da son yazılan kalır.

Ekibin yazdığı proje dosyaları her iki seçimde de yalnızca bu bilgisayarda durur. Seçimi değiştirmek için Kur.cmd'yi yeniden aç;
daha önce Drive'a yazılanlar silinmez.

## Üyeleri aç, kapat

GPT veya Antigravity aboneliğin yoksa bir şey yapman gerekmez: hesabı uygun olmayan üyeyi kurucu kapatır, şef ona iş vermez.

Sonradan değiştirmek için restoranın sol altındaki **Ayarlar**. Kullanmadığın üyeyi oradan kapatırsın. Abonelik alınca aynı
yerden açarsın; restoran hesabını kontrol eder, uygun değilse nedenini yazar. Kurulu olmayanları **Eksikleri kur** getirir.

## Telefon

Restoran internette bir adrese açılır, telefona program veya VPN kurulmaz. Yeni telefon, bilgisayar ekranındaki karekodu
okutarak girer. Karekod bir kez işe yarar ve 10 dakika geçerlidir. Giren kişi bilgisayarında iş çalıştırabilir; karekodu
kimseyle paylaşma.

**Bilgisayarda**

1. Kurarken telefonu seçmediysen **Ayarlar** → **Eksikleri kur** ile Tailscale'i kur. Ücretsiz hesap yeter.
2. Sol altta **Telefonu bağla** → **İnternete aç**. İlk seferde bir izin bağlantısı çıkar: aç, onayla, düğmeye yeniden bas.
   Karekod o pencerede çıkar. Windows Güvenlik Duvarı sorarsa **İptal** yeterli.

**Telefonda**

3. Kamerayı aç, ekrandaki karekoda tut, çıkan bağlantıya dokun. Adres veya şifre yazmazsın. İlk seferde adresin açılması 10
   dakikayı bulabilir; bu arada karekodun süresi dolarsa **Yeni karekod**'a bas.
4. **Paylaş** → **Ana Ekrana Ekle** → **Ekle**, sonra gelen simgeye dokun. Restoran artık oradan uygulama gibi açılır.
5. Bildirim istersen simgeden aç, sol üstteki düğme → **Ayarlar** → **Bildirimler** → izin ver. İş bitince veya şef soru sorunca
   haber gelir; yalnızca sohbetin adı ve durumu yazar.

- iPhone'da **Paylaş** görünmüyorsa önce Safari'nin menü düğmesine dokun. **Ana Ekrana Ekle** listenin aşağısındadır, yoksa en
  alttaki **Eylemleri Düzenle**'den eklenir. **Web Uygulaması Olarak Aç** açık kalsın.
- Android'de Chrome'da sağ üstteki **⋮** → **Yükle ve kısayol oluştur** (bazı sürümlerde **Ana ekrana ekle**).
- Karekod okutamıyorsan veya simge giriş isterse şifreyle gir: **Telefonu bağla** → **Şifre, adres ve erişim ayarları**. Şifren
  yoksa başka yerde kullanmadığın, en az 12 karakterlik bir şifre kaydet. **Yeni cihaza izin ver**'e bas, telefonda (simge
  istediyse simgede) 10 dakika içinde şifreni yaz.

Telefon, bilgisayar uyanık ve restoran penceresi açıkken çalışır. Bilgisayar yeniden başlayınca restoran da kendiliğinden gelsin
istersen bilgisayarda **Ayarlar** → **Bilgisayarla birlikte başlasın**. İnternetten kaldırmak için **Telefonu bağla** →
**Şifre, adres ve erişim ayarları** → **İnternet erişimini kapat**.

## Yeni sürüm, kaldırma

Restoran her açılışta GitHub'da yeni sürüm var mı bakar, varsa kendisi kurar; senin bir şey yapman gerekmez. Sohbetler, işler, ayarlar ve
bağlı telefonlar kalır. Yeni sürüm bilgisayarında açılmazsa eskisine döner. Sürüm numarası **Ayarlar**'ın altında yazar. Yalnızca
yayınlayanın imzaladığı sürüm kurulur, kontrol sırasında hiçbir bilgin gönderilmez.

Elle kurman gerekirse: restoran penceresini kapat, yeni zip'i çıkar, içindeki Kur.cmd'ye çift tıkla. Aynı şeyler yine kalır.

Kaldırma: **Ayarlar**'dan **Bilgisayarla birlikte başlasın**'ı kapat, sonra masaüstü simgesini, `%USERPROFILE%\Junior-AI-Restaurant` klasörünü (sohbetlerin de oradadır) ve
`%LOCALAPPDATA%\Junior-AI-Restaurant` klasörünü sil. Programları Windows'un Uygulamalar ayarından kaldırırsın.

## Sorun çıkarsa

| Belirti | Yapılacak |
|---|---|
| Kurulum `DURDU` yazdı | Yanındaki nedeni gider, Kur.cmd'yi yeniden aç. |
| "winget yok" | Microsoft Store'dan **Uygulama Yükleyicisi**'ni kur veya güncelle, yeniden dene. |
| "Claude oturumu kapalı" veya "abonelikle değil" | Kur.cmd'yi yeniden aç, abonelik hesabınla gir. Console (API) hesabı ücret çıkmasın diye kabul edilmez. |
| Sol altta "Drive sorunu" | Google Drive uygulamasını aç, hesabına gir. Restoran bu arada çalışır, Drive gelince eksikleri yazar. |
| Bir üye görünmüyor | **Ayarlar**'dan aç. Orada "Kurulu değil" yazıyorsa **Eksikleri kur**. |
| "limit dolmuş olabilir", "kotan dolu" | Kota yenilenince sürer, iş kaybolmaz: **Devam et**. |
| Yerel model çok yavaş | Ekran kartına sığmıyordur. **Ayarlar**'dan önce Qwen 3 8B'yi kapat. |
| Simgeye tıklanınca pencere açılmıyor | `restoran` klasöründe `python sunucu.py` çalıştır, hatayı oku. 8765 numaralı kapıdan söz ediyorsa o kapıyı başka program tutuyordur. |
| "imzası doğrulanamadı" | Program resmî kaynaktan gelmemiş veya bozuk. Resmî kaynaktan yeniden kur. |
| "Codex hesabı değişti" | ChatGPT hesabını bilerek değiştirdiysen `.junior\astra-account.sha256` dosyasını sil. |
| "Antigravity ayarında incelenmesi gereken seçenek var" | Yazan ayar izinleri veya ücreti etkileyebilir. `agy` içinde `/config` ile varsayılana döndür. |
| Telefonda "karekod kullanılmış veya süresi dolmuş" | Bilgisayarda **Telefonu bağla**, çıkan yeni karekodu okut. |
| Telefonda "Yeni cihaz girişi kapalı" | Karekodla gir ya da bilgisayarda **Yeni cihaza izin ver**, 10 dakika içinde şifre. |
| Telefonda adres açılmıyor | Bilgisayar uyanık, pencere açık mı? Adres yeniyse 10 dakika bekle. |
| Bildirim gelmiyor | iPhone'da iOS 16.4 veya üstü gerekir ve restoran ana ekrandaki simgeden açılmalı. Telefonun Ayarlar → Bildirimler bölümünde uygulamaya izin ver. Sohbet o an ekrandaysa gelmez. |
| Şifre unutuldu | Karekodla girmek için şifre gerekmez. Yeni şifre kaydedersen bütün telefonlar yeniden girer. |

---

# Yapay zekâ için

Kurulumu `kur.ps1` yapar. Programları tek tek elle kurma, kodu değiştirme. Komutlar bu klasörde, Windows PowerShell'de çalışır.

**1. Listele.** Hiçbir şeye dokunmaz:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\kur.ps1 -Liste
```

**2. Bir kez sor.** Listeyi kullanıcıya göster ve hepsini tek mesajda sor: bu indirmeleri ve programların lisans
sözleşmelerini onaylıyor mu? Sohbetler yalnızca bu bilgisayarda mı dursun, Google
Drive'a da mı yazılsın (yazdığı her şey, şifre dahil, Google hesabına gider)? Telefondan da kullanacak mı? ChatGPT (Plus, Pro, Team) veya Google AI (Pro, Ultra) aboneliği var
mı? Onay gelmeden kurma.

**3. Başlat.** Saklama yerini her zaman ekle: `-Sohbet Disk` veya `-Sohbet Drive`. Ötekilerden yalnızca istediklerini ekle:
`-Telefon`, `-GPT`, `-Antigravity`, `-YerelYok`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\kur.ps1 -Evet -Sohbet Disk
```

Kurulum kendi penceresinde sürer, bu komut hemen döner. Kullanıcıya söyle: açılan giriş sayfalarında hesaplarına kendisi
girecek, kurucu her birini 15 dakika bekler.

**4. İzle.** 3. adımın yazdığı `kurulum.log` dosyasını, son satır `BİTTİ` veya `DURDU` ile başlayana kadar ara ara oku:

```powershell
Get-Content "$env:USERPROFILE\Junior-AI-Restaurant\kurulum.log" -Encoding UTF8 -Tail 15
```

`DURDU` ise yanındaki nedeni gider ve 3. adımı yinele; kurulu olanı atlar. `ATLANDI` satırları isteğe bağlıdır, restoran
onlarsız çalışır.

**5. Anlat.** Hangi üyeler hazır, hangileri kapalı ve neden, testler geçti mi. Kullanıcı restoran penceresinde isim verip
`Merhaba` yazsın. Telefon istediyse [Telefon](#telefon) adımlarını onunla yürü. Kullanım kılavuzu `restoran\OKUBENI.md`.
Denemediğin bir şeyi çalışıyor diye yazma.

Kurallar:

- Şifre, API anahtarı veya kart bilgisi isteme, yazma. Hesaplara ve telefon şifresine kullanıcı girer. `restoran\salon.json`
  giriş anahtarlarıdır, açma. **Telefonu bağla** karekodu da giriş anahtarıdır: ekran görüntüsünü alma, bir yere gönderme.
- Ücretli API kullanma. Restoran yalnızca abonelik oturumuyla çalışır.
- Restoranı internete yalnızca kullanıcı isterse açtır. Adreste bilgisayarın Tailscale'deki adı herkese görünür; kurucu
  yeni kurduğu Tailscale'de `restoran` yazar. Tailscale önceden kuruluysa ve ad kişiselse önce kullanıcıya sor:
  `& "$env:ProgramFiles\Tailscale\tailscale.exe" set --hostname=restoran`
- Virüs korumasını, güvenlik duvarını, koddaki imza ve ücret kontrollerini kapatma.
- Komut çalıştırma iznin yoksa kullanıcı Kur.cmd'ye çift tıklasın.
- Kurulumdan sonra ekibin durumu: kurulu `restoran` klasöründe `python restoran.py kontrol`.

`.claude\skills` içindeki ponytail (MIT), antialgorithm (MIT) ve caveman (Apache-2.0) becerileri kendi lisans dosyalarıyla gelir.
