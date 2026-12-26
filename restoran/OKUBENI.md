# Junior AI Restaurant: kullanım kılavuzu

[English](GUIDE.md)

Birkaç yapay zekâ aynı sohbette çalışır. Baş şef işi böler, sen onaylarsın, ekip dosyaları yazar, testler bilgisayarında
çalışır. Masaüstündeki "Junior AI Restaurant" kısayolu pencereyi açar. İlk açılışta restoranına isim sorar; sonra
değiştirmek için bilgisayarda sol üstteki isme tıkla.

**Dil:** Ayarlar → Dil. Tek seçim bütün cihazlarda ekrana, bildirimlere ve mesajlara uygulanır. Ekip, hangi dilde
yazarsan o dilde cevap verir.

## Sohbet

- **Sohbet** kipinde yazdığını baş şef cevaplar. `@opus @gemma sen ne yapardın?` seçtiklerine, `@herkes` ana üyelerin
  hepsine sorar; öteki Google ve GPT modelleri ancak adları yazılınca cevaplar.
- **Web araştırması:** Claude, GPT ve Google modelleri sohbette, planda ve iş yaparken internete bakabilir, sohbette
  kaynağını yazar. Kendi kotalarından harcar, arama metinleri internete gider. Yerel modellerin internet aracı yoktur.
  Hiçbiri komut çalıştıramaz. Kötü niyetli bir sayfa şefi kandırmayı deneyebilir: gizli bilgi olan projede web sorusu
  sorma, klasör seçmediğin yeni bir sohbet aç. Orada şef dosyalarını göremez.
- **Fotoğraf:** mesaj kutusundaki resim düğmesi, yapıştırma (Ctrl+V) veya sürükleyip bırakma. Bir mesaja en fazla 6
  tane. Sayfa fotoğrafı göndermeden küçültür, konum bilgisi gitmez. Claude'lar, Qwen 3.5 4B ve Gemma görür; GPT, Google
  modelleri ve Qwen 3 8B göremez. Claude'a sorarsan fotoğraf Anthropic'e gider. Yalnızca `@gemma` veya `@qwen4`e
  gösterdiğin fotoğraf bilgisayardan çıkmaz, Claude onu sonradan da açamaz; ama yazışma şefe geçmiş olarak gider.
- **Başka sohbeti okut:** üstteki kitap düğmesinden sohbeti seç. Yazı kutusunun üstünde hangisinin okutulacağı ve nereye
  gideceği yazar; çarpıya basana kadar her mesajınla birlikte okunur. Claude tamamına bakabilir ve metin Anthropic'e
  gider. Yerel modeller yalnızca son kısmını okur, metin bilgisayardan çıkmaz. GPT ve Google modelleri okuyamaz. O
  sohbet değişmez, seçmediklerin okunmaz.
- Kare düğme o an çalışan modeli hemen durdurur.

Üstteki sohbet adına basınca adını değiştirir veya arşivlersin; arşivlenen silinmez, listenin altındaki **Arşiv**'de
durur. Arama hem adlara hem mesajların içine bakar. İş sürerken yazdığın mesaj sıraya girer ve iş bitince gider.
Durdurursan, hata olursa veya restoran kapanırsa sıradaki mesaj bekler; yanındaki **Gönder** ile yollarsın.

**Ayarlar > Temayı değiştir**: hazır veya kendi seçtiğin renkler, iki renkli gradyan, benekler ve açık/koyu görünüm. Her
cihazda ayrı saklanır.

## İş yap

Yazı kutusunda **Sohbet** yerine **İş yap**'ı seç. Seçim bıraktığın gibi kalır: her sohbet kendi seçimini hatırlar, yeni
sohbet en son kullandığınla açılır.

1. Üstteki klasör düğmesinden projeyi seç. Seçmezsen sohbete yeni, boş bir klasör açılır.
2. Ne istediğini yaz. Baş şef projeyi okur, işi böler, testleri yazar. Onaylamadan hiçbir şey çalışmaz. Beğenmediğin
   yeri İş yap kipinde yazarsan planı düzeltir. `@qwen4 menu.py, @sonnet hesap.py` ile işi kendin de dağıtırsın. Her
   görevin altında iş bitince neyin değişmiş olacağı kısaca yazar; göreve basınca şefin tam tarifi ve testi açılır.
   Onaylamadan önce **Yapan** listesinden işi başka üyeye, **Hepsini birine ver** ile bütün görevleri tek üyeye
   verebilirsin. Yanındaki **Efor** o üyenin ne kadar düşüneceğidir. Yerel model testi geçiremezse işi baş şef devralır.
3. Onaylayınca dosyalar sırayla yazılır, sonunda şef ne değiştiğini anlatır.

Biten turun altında **Aç** (sayfa, oyun) ve **Çalıştır** (Python) düğmeleri çıkar, telefonda da çalışır. Sayfa kapalı
çerçevede açılır: restoranın girişine, komutlarına ve kendi klasörü dışındaki dosyalara ulaşamaz; oyunun rekoru
kapanınca silinir. Python programı bilgisayarında en çok 20 saniye çalışır, sorduğu soruların cevabını önceden yazarsın.

**Aşamalar:** İş yap kipinde yazı kutusunun üstündeki satırdan şefin işini paylaştırırsın: araştırma, planlama,
promptlar (görevlerin uzun tarifi ve testleri), son kontrol. Örnek: araştırma ve planlama Gemini'de, promptlar
Claude'da. Seçmediğin aşamayı baş şef yapar, takılan görevi de yine o devralır. Araştırma ayrılırsa bulunanlar plandan
önce ayrı mesaj olarak gelir; bekleyen planı düzeltirken yeniden araştırılmaz. Ayırdığın her aşama ayrı bir sorudur:
plan daha geç gelir, o üyenin kotasından gider. Yerel modeller araştıramaz, interneti yoktur. Seçim o cihazda saklanır
ve değiştirene kadar her işte geçerlidir. Son kontrolü plan kartından da değiştirebilirsin.

Ekip var olan dosyaları da değiştirir. Claude, GPT ve Google modelleri büyük dosyada yalnızca gereken satırları
değiştirir. Google'a tek seferde en çok 800 bin, GPT'ye 600 bin karakter gider; yarım milyon karakterlik dosyada bir
görev 7-8 dakika sürer. Yerel modeller dosyanın tamamını yazdığı için görev ve dosyaları birlikte 14 bin karakteri geçen
iş baş şefe kalır.

- Her dosya önce `<proje>\.restoran\yedek\<tarih>` içine kopyalanır. Test geçmezse dosya hemen eski haline döner.
- **Geri al** turun bütün dosyalarını eski haline getirir, sonradan elle değiştirdiğine dokunmaz. Hiçbir şey silinmez.
- Bir iş olmazsa tur orada durur, kalan işler **Devam et** ile bekler. Restoran iş sürerken kapansa da böyledir.
  Yanlış olan işin kendi testiyse şef onu planda düzeltir (yerel şef düzeltmez); devam etmeden önce orada açıp bakabilirsin.
- Google veya GPT modeli yapamazsa işi baş şef devralır. Yerel model iki kez yapamazsa şef önce tarif verir, olmazsa
  kendisi yazar.
- Adı nokta ile başlayan dosyalara ve proje dışına yazılmaz. `.env`, anahtar (`*.key`, `*.pem`) ve kimlik
  (`*credentials*.json`, `client_secret*.json`) dosyaları okunmaz ve yazılmaz. Kodun içine yazılmış şifre ise görünür.
- Testler projenin `.venv` ortamıyla çalışır, uygulama verisi (`APPDATA`, `LOCALAPPDATA`) testte boş görünür. Yine de
  senin yetkinle çalışan koddur: onaylamadan önce plandaki teste bak, projeyi git'te tut.

## Eklentiler

Sağ paneldeki düğmelerle açılıp kapanır, metinleri `..\.claude\skills` içindedir.

- **graphify:** projenin kod haritası. Claude aradığı fonksiyonu dosyaları tek tek okumadan bulur. Haritalar `harita`
  klasöründe.
- **ponytail:** işi çözen en küçük değişiklik. Plana ve yerel olmayan modellerin yazdığı koda uygulanır.
- **caveman:** Claude'un sohbet yanıtlarını ve raporunu kısaltır.
- **antialgorithm:** isim, slogan, oyun fikri ve tasarımda sıradan ilk seçimden uzaklaştırır. Şefin ve Claude'un
  sohbetine, plana ve koda uygulanır; `.html`, `.css` ve `.svg` yazılırken görsel kılavuzu da eklenir. Betikleri
  kurulmadı, ekip komut çalıştıramaz.

Yerel modellere uygulanmaz; uzun yönerge onları şaşırtır.

## Ekip ve kota

- Claude yalnızca abonelik oturumuyla çalışır, API anahtarları alt programlardan gizlenir. Hesabındaki "ek kullanım"
  ayarını program göremez; Claude ayarlarından kapalı olduğunu kontrol et.
- **Claude kotası bitince** mesaj kutusunun altındaki şef listesinden Antigravity, GPT veya yerel modeli seç. Restoran
  bunu kendiliğinden yapmaz, çünkü metin başka şirkete gider; nereye gittiği kutunun üstünde yazar. Bu şef konuşmayı ve
  proje dosyalarını görür, planı yapar, raporu yazar. Fotoğraf göremez; adını yazmadıkça Claude'a iş vermez. Yarım kalan
  planı devretmek için yeni şefi seçip **Devam et**'e bas. "@antigravity şef sensin" yazmak da şefi değiştirir.
- **Öteki modeller:** GPT'nin ve Google'ın hesabına açtığı modeller ekibe kendiliğinden gelir, listeye altı saatte bir
  bakılır. Google hesabındaki Claude modelleri Claude kotanı harcamaz. Ayarlar'da sağlayıcının başlığındaki düğme
  hepsini birden açıp kapatır.
- **Efor:** modelin ne kadar düşüneceği. Ekip panelinden, planın veya mesaj kutusunun altından seçilir; o üyenin bütün
  işlerine uygulanır. "Oto" modelin kendi ayarıdır. Yükseldikçe yavaşlar ve kotayı hızlı harcar.
- GPT ve Google modelleri şef değilken önceki konuşmayı görmez, en fazla 600 karakter alır.
- Google modellerine giden görev metni ve dosya Google'a, GPT'ye giden OpenAI'a gider. Şifre veya anahtar gibi görünen
  değerin yerine işaret gider, cevap gelince dosyada yerine konur.
- Claude, Codex ve Antigravity kendini güncelleyebilir. Restoran Codex ve Antigravity'nin yeni sürümünü yayımcısının
  Windows imzasından tanır (OpenAI, Google). İmza tutmazsa o üyeyi çalıştırmaz ve nedenini yazar.
- Üyeler sol alttaki "Ayarlar"dan açılıp kapanır. Kapalı üye ekranda görünmez, iş almaz. GPT ve Antigravity açılırken
  hesabı kontrol edilir, uygun değilse nedeni yazar. En az bir üye açık kalır.
- Yeni bir program veya model kurunca Ayarlar'ı aç, üye listeye gelir.

Ekip panelinde Claude, GPT ve Google'ın kalan hakkı ile yenilenme saati (↻) görünür. Google'da Gemini ile Claude'un
hakkı ayrıdır. Sayıyı servisin kendisi verir, soru gönderilmez ve kota harcanmaz; okunamazsa "bilinmiyor" yazar. Hak
%20'ye düşünce plan onayının üstünde uyarı çıkar.

**Ayarlar > Yedek şef** seçiliyse baş şefin hakkı bitince o üye sormadan yerine geçer ve metnin kime gittiği sohbette
yazar. Adıyla (@opus) çağırdığın üyenin yerine kimse geçmez. Fotoğraflı isteği ve okutulan sohbeti göremeyecek üye
devralmaz.

## Sohbetler nerede durur

Kurulumda sorulur. Değiştirmek için `Install.cmd`'yi yeniden aç.

- **Kendi diskimde:** yalnızca `restoran\sohbetler` klasöründe. Drive'a hiçbir şey yazılmaz, günlük yedek de alınmaz.
- **Google Drive'da:** çalışma kopyası yine bu bilgisayarda durur, her değişiklik yarım dakika içinde Drive'daki `Junior
  AI Restaurant` klasörüne yazılır, fotoğraflar da. Hiçbir satır gizlenmez; sohbete yazdığın şifre de gider. Drive
  kapalıyken restoran çalışır, açılınca eşitler. Yeni bilgisayara kurup aynı hesapla Drive'ı seçince sohbetler geri
  gelir; yarım planlar ve proje dosyaları gelmez. Aynı sohbeti iki bilgisayarda birden sürdürme, Drive'da son yazılan
  kalır.

## Drive yedeği

Yalnızca bu bilgisayarda saklamayı seçmediysen: Sohbetler her gün 04.00'te, restoran o saatte kapalıysa açılınca, Google
Drive klasöründeki `Junior AI Restaurant Yedek` içine tarihli tek zip olarak kopyalanır. Google Drive uygulaması
kendiliğinden bulunur; bulunamazsa **Ayarlar > Yedek klasörünü seç** (bilgisayarda). Şifre gibi görünen satırlar
gizlenir ama süzgeç her şeyi yakalayamaz. Fotoğraflar, planlar, giriş anahtarları ve ayarlar yedeğe girmez. Eski
yedekler silinmez. Son yedeğin zamanı veya sorun sol altta yazar.

## Telefon ve internet

- **Telefonu bağla** (yalnızca bilgisayarda) restoran internete açıkken karekod gösterir, değilse önce **İnternete
  aç**'ı önerir. Yalnızca evdeki Wi-Fi'de veya telefonda Tailscale ile kullanacaksan yanındaki düğme karekodu açmadan
  çıkarır.
- Karekodu telefonun kamerasıyla okutunca şifresiz girilir. Kod bir kez işe yarar, 10 dakika yaşar; yenisi çıkınca veya
  o pencere kapanınca geçersiz olur. Okutan girer: ekranını paylaşırken açma.
- iPhone'da ana ekrandaki simge Safari'nin girişini görmez, bunun için bir gün geçerli, tek kullanımlık kendi koduyla
  eklenir. Simgeyi ekleyince bir kez aç. Giriş isterse şifreyle girilir.
- Tailscale açıksa yalnızca onun şifreli hattını dinler; kapalıysa şifresiz ev ağına düşer, yabancı ağda kullanma.
  Restoran penceresi kapanınca telefon da kopar.
- **Bilgisayarla birlikte başlasın:** bilgisayarda Ayarlar'dan açılır. Windows oturumu açılınca pencere kendiliğinden
  gelir, telefon adresi de çalışır. Windows şifre soruyorsa oturum açılana kadar başlamaz.
- "İnternete aç" restoranı Tailscale Funnel ile https adresine koyar, telefonda VPN gerekmez. Karekodsuz yeni cihaz
  yalnızca "Yeni cihaza izin ver" düğmesinden sonra 10 dakika içinde, bir kez, şifreyle girer. Şifre belirlemediysen tek
  yol karekoddur.
- **Bildirimler:** telefonda sol üstteki düğme → Ayarlar'dan açılır. İş bitince veya yarıda kalınca, cevap ya da plan
  hazır olunca, hata olunca ve şef soru sorunca gelir. Yalnızca sohbetin adı (ilk mesajının başı) ve durumu yazar; Apple
  veya Google sunucusundan şifreli geçer. O sohbet ekranındaysa gelmez. iPhone'da iOS 16.4 ve ana ekrandaki simge
  gerekir. Şifre değişince veya telefonlar çıkarılınca bildirim de kesilir.
- Telefondan daha önce kullanılmış klasörler seçilir. Yeni klasör göstermek ve telefon ayarları yalnızca bilgisayarda.

## Yeni sürüm

Restoran her açılışta GitHub'da yeni sürüm var mı bakar; varsa kurar, sonra açılır. Birkaç saniye sürer, "Sürüm …
kuruluyor" yazan küçük bir pencere görünür. Sohbetler, işler, ayarlar ve bağlı telefonlar kalır; telefonda açık duran
sayfa, yazılmamış mesaj yoksa kendini yeniler. Eldeki sürüm, son kontrol ve varsa sorun **Ayarlar**'ın altında yazar.

- Restoran zaten açıksa dosyaları değişmez. Pencereyi kapat, on saniye bekle, yeniden aç.
- İnternet yoksa eldeki sürüm açılır. Kontrol sırasında yalnızca sürüm dosyası istenir, hiçbir bilgi gönderilmez.
- Her sürüm yayınlayanın anahtarıyla imzalıdır; imzası tutmayan veya eksik inen kurulmaz.
- Yeni sürüm bu bilgisayarda açılmazsa eskisi geri konur, aynı sürüm bir gün sonra yeniden denenir. Önceki sürümün
  dosyaları `.junior\guncelleme\onceki.zip` içinde durur.
- Klasör bir git deposuysa (`.git`) güncellenmez.

## Komut satırı

```
python restoran.py yap "topla(a, b) fonksiyonunu yaz" --dosya hesap.py --test "python test_hesap.py" --klasor C:\proje
python restoran.py devam     Bekleyen görevleri sürdür (limit dolduysa veya Ollama kapalıysa)
python restoran.py rapor     Kim ne kadar çalıştı, kaçında şefe sorulmadı
python restoran.py kontrol   Ekibin durumunu yaz
python restoran.py dil tr    Dili değiştir
python -m unittest           Restoranın kendi testleri
```

`--ek dosya.py` modele yardımcı bir dosya gösterir. `python restoran.py sinav` yerel modelleri yarıştırıp işçiyi seçer.
Komutların İngilizceleri de çalışır (`do`, `resume`, `report`, `check`, `language`, `race`; `--file`, `--folder`,
`--extra`).

## Dosyalar

| Dosya | Ne yapar |
|---|---|
| `restoran.py` | işi yürütür: model, test, yeniden deneme, şef |
| `salon.py` | ekip, plan ve kimin hangi görevi yapacağı |
| `sunucu.py` | bağlantı, sohbetler ve pencere |
| `arayuz.html` | ekran |
| `dil.py`, `diller` | diller |
| `kota.py` | kalan hak |
| `harita.py` | kod haritası |
| `bildirim.py`, `sw.js` | telefon bildirimi |
| `karekod.py` | karekod |
| `yedek.py` | Drive kopyası ve yedeği |
| `guncelle.py` | yeni sürüm |
| `install.ps1`, `install.xaml` | kurulum penceresi |
| `..\chefs.py`, `..\advisors.py` | Codex ve Antigravity bağlantısı |

Ayarlar `ayar.json`, giriş anahtarları `salon.json`, sohbet ve fotoğraflar `sohbetler`, geçmiş `restoran.db` içindedir.
Bu dördünü kimseyle paylaşma.
