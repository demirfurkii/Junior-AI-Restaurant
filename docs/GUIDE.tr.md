# Junior AI Restaurant: kılavuz

[English](GUIDE.md) · **Türkçe** · [Ana sayfaya dön](../README.tr.md)

- [İlk adımlar](#ilk-adımlar)
- [Sohbet](#sohbet)
- [İş yap](#iş-yap)
- [Ekip](#ekip)
- [API modelleri](#api-modelleri)
- [Eklentiler](#eklentiler)
- [Sohbetleri içe ve dışa aktarma](#sohbetleri-içe-ve-dışa-aktarma)
- [Telefon](#telefon)
- [Sunucuda](#sunucuda)
- [Verilerin](#verilerin)
- [Yeni sürümler](#yeni-sürümler)
- [Komutlar](#komutlar)
- [Sorular ve sorunlar](#sorular-ve-sorunlar)

## İlk adımlar

İlk açılışta üç kısa adımda dil ve restoranının adı, hangi yapay zekâyı bağlayacağın, eski sohbetlerini getirmek veya
telefon bağlamak isteyip istemediğin sorulur. Hepsini atlayıp sonra **Ayarlar**'dan yapabilirsin.

En az bir yapay zekâ bağla. Şunlardan biri yeter:

- **Zaten var olan bir abonelik.** Ayarlar → **Yapay zekâ servisleri** → **Kur**, sonra **Giriş yap**. Giriş Anthropic, OpenAI
  veya Google'ın kendi sayfasında yapılır.
- **Bir API anahtarı.** Ayarlar → **API modelleri**. Her isteği anahtarın ait olduğu servis faturalar.
- **Bilgisayarında çalışan ücretsiz bir model.** Ayarlar → **Yapay zekâ servisleri** → Ollama → **Kur**, sonra bir model seç.
  En az 4 GB belleği olan bir ekran kartı gerekir.

Sayfanın dili Ayarlar → **Genel** bölümündedir. Ekip, hangi dilde yazarsan o dilde cevap verir.

## Sohbet

Mesaj yazınca baş şef cevaplar. Başkasına sormak için adını yaz:

- `@gpt burada neyi değiştirirdin?` bir üyeye, `@opus @gemma` iki üyeye sorar.
- `@herkes` ana üyelere sırayla sorar. Bir servisin öteki modelleri ve API modelleri yalnızca adları yazılınca cevaplar.

Kimler olduğunu görmek için `@`, eklediğin becerileri görmek için `/` yaz. Mesaj kutusunun altındaki satır, göndermeden önce
metnin nereye gideceğini söyler.

**Fotoğraf.** Artı düğmesiyle, Ctrl+V ile yapıştırarak veya sürükleyip bırakarak eklenir; bir mesaja en çok altı tane. Sayfada
küçültülür, konum bilgisi silinir. Fotoğraf göremeyen bir üye varsa, görebilen biri önce fotoğrafta ne olduğunu yazar, ötekiler
o yazıyla çalışır. Yerel modelin varsa bunu o yapar, fotoğrafın kendisi bilgisayarından çıkmaz; kimin okuyacağı mesaj kutusunun
altında yazar.

**Başka sohbeti okutmak.** Artı düğmesi → **Başka sohbeti okut**. Mesaj kutusunun üstünden kaldırana kadar her mesajla birlikte
okunur. Öteki sohbet değişmez, seçmediğin sohbetler hiç okunmaz.

### Bilgisayarda

Yapılacak şeyi söyle, örneğin "Spotify'ı aç" veya "İndirilenler'de 1 GB'tan büyük hangi dosyalar var?". Üye program, dosya ve
web adresi açabilir, komut çalıştırabilir, metin dosyası okuyup yazabilir. Her adım sohbete yazılır.

![İzin bekleyen bir komut](permission.png)

Mesaj kutusunun altındaki bilgisayar düğmesi bunun sınırını belirler:

| | |
|---|---|
| **İzin yok** | Ekip yalnızca cevap verir. |
| **Önce bana sor** | Kart, komutun veya dosyanın tam halini gösterir. İzin ver, reddet veya bu cevabın kalanına izin ver. Baştaki ayar budur. |
| **Her şeye izin ver** | Hiçbir şey sorulmaz. |

- Soru yarım saat bekler; cevap gelmezse adım yapılmaz. Telefondan da cevaplayabilirsin; bildirimler açıksa telefon haber verir.
- Daha fazla özgürlük yalnızca bilgisayarın kendisinden verilir. Telefondan yalnızca geri alınır.
- Komutlar, restoranı çalıştıran kullanıcının yetkisiyle ve her biri en çok üç dakika çalışır.
- Sohbette "dosya yaz" ile üzerine yazılan dosyanın eski hali veri klasöründe `replaced` içinde kalır. Komutla silinen geri gelmez.
- Restoranın kendi girişleri ve anahtarları her ayarda reddedilir. Komutlarda bu yalnızca metne bakan bir denetimdir, kilit değildir.
- Küçük yerel modeller program açmak gibi basit işleri yapar. Art arda birkaç adım için daha büyüğünü kullan.

**Biri çalışırken** yazmaya devam edebilirsin. Mesajların sıraya girer, kare düğme işi durdurur. İş yarıda kalırsa sıradaki
mesajlar sen gönderene kadar bekler.

**Düzen.** Sohbetin adına basınca adını değiştirir, dışa aktarır, arşivler veya silersin. Arama hem adlara hem mesajlara bakar.
Arşivdekiler listenin sonundadır. Ayarlar → **Sohbetler** → **Sohbetleri yönet** birçok sohbetle birden iş yapar.

### Tarayıcıda

Ne yapılacağını yazman yeter, Sohbet veya İş yap kipinde, örneğin "github.com'da yeni ne var?". Bir site gerekince bilgisayarında veya
telefonunda bir kart, ekibin o siteyi kullanıp kullanamayacağını sorar. İzin verirsen yalnızca bu cevap için bir tarayıcı penceresi açılır. Edge,
Chrome, Brave veya Chromium gerekir; ek bir şey kurulmaz. Bilgisayar yetkisi **İzin yok** ise ekip site istemez.

Sık kullandığın veya giriş isteyen siteleri bir kez ayarlayabilirsin: artı düğmesi → **Tarayıcı**.

1. Bilgisayarda izin verdiğin siteleri her satıra bir tane yaz. Sitede oturum açman gerekiyorsa **Giriş yapmak için aç** düğmesine bas,
   kendin giriş yap ve o pencereyi kapat.
2. **Bağla** düğmesine bas ve ne yapılacağını yaz. Telefondan da bağlayabilirsin.
3. İş bitene kadar kendi başına çalışır: sayfalara bakar, onları açar, bağlantıları izler ve arama kutularını sormadan kullanır.
4. Bir şeyi değiştirebilecek her adımdan önce sana sorulur; sayfanın resmini ve ögenin çevresindeki çerçeveyi görürsün: düğmeler, alanlara
   yazma, dosya yükleme ve "Sil" veya "Çıkış yap" gibi okumaktan fazlasını çağrıştıran bağlantılar. Emin olamadığında sorar.

Bağlantının yalnızca adresi açılır, sayfaya tıklama gitmez. Kötü yapılmış bir site, adres açılınca da bir şey değiştirebilir; bu yüzden yalnızca
güvendiğin sitelere izin ver. Bir cevap en çok 40 adım sürer; devam etmesi için yeniden yaz.

Pencerenin profili ayrıdır: onunla giriş yapmadığın hiçbir yerde oturumun açık olmaz. Bağlantı özel bir borudan geçer, port açılmaz. Cevap
bitince, 15 dakika kullanılmayınca veya **Bağlantıyı kes** düğmesiyle hemen kapanır. Ekip şifre, kod ve ödeme alanlarını dolduramaz; anahtara
benzeyen satırlar okuduklarından çıkarılır. Sayfadaki öteki her şey sorduğun yapay zekâya gider; görmesini istemediğin sitelere izin verme.
Sayfa "Gerçekten silinsin mi?" diye sorarsa cevap her zaman İptal olur. Yerel modeller tarayıcıyı kullanamaz.

## İş yap

Mesaj kutusunu **Sohbet**'ten **İş yap**'a çevir. Her sohbet kendi seçimini hatırlar.

1. **Proje klasörünü seç**, üst satırda. Seçmezsen sohbete yeni, boş bir klasör açılır.
2. **İşi anlat.** Baş şef projeyi okur, işi görevlere böler, her biri için test yazar ve kimin ne yapacağını önerir.
3. **Plana bak.** Her görevin altındaki satır, bitince neyin değişmiş olacağını söyler. Göreve basınca tam tarifi ve
   bilgisayarında çalışacak testi görürsün. Değişmesini istediğin şeyi İş yap kipinde yaz, plan düzeltilir. Görevi başkasına
   vermek için yanındaki listeyi veya **Hepsini birine ver**'i kullan.
4. **Onayla.** Dosyalar yazılır ve test edilir. Birbirinin dosyasına dokunmayan görevler aynı anda, her biri kendi modeliyle çalışır; başka bir dosyaya ihtiyacı olan görev onu bekler. Ekran kartında tek model için yer olduğundan yerel modeller sırayla çalışır. Sonunda bir rapor ve değişen satırlar gelir.

Proje dosyalarıyla ilgili olmayan bir iş, örneğin bilgisayarda bir şey bulmak veya bir web sitesinde işlem yapmak, plan istemez. Baş şef onu
hemen, [Sohbet](#bilgisayarda) kipindeki gibi sorarak kendisi yapar.

İşi kendin de dağıtabilirsin: `@qwen4 menu.py, @sonnet hesap.py`.

**Aç ve Çalıştır.** Biten sayfa ve oyunlarda **Aç**, Python programlarında **Çalıştır** düğmesi çıkar, telefonda da. Sayfa kapalı bir
çerçevede açılır; restorana ve başka dosyalara ulaşamaz. Program en çok 20 saniye çalışır, sorduğu soruların cevabını
önceden yazarsın.

**Aşamalar.** İş yap kipinde mesaj kutusundaki aşama düğmesi şefin kendi işini paylaştırır: araştırma, planlama, promptlar (tam
tarifler ve testler) ve son kontrol. Örneğin araştırma ve planlama Gemini'de, promptlar Claude'da olabilir. Ayırdığın her
aşama ayrı bir istektir; plan daha geç gelir ve o üyenin kotasından gider.

### Dosyalarına ne olur

- Bir dosya değişmeden önce projendeki `.restaurant/backup` klasörüne kopyalanır. Testi geçmezse eski hali hemen geri gelir.
- **Geri al** bir turun bütün dosyalarını eski haline getirir; her sohbetin son on turu için çalışır. Sonradan değiştirdiğin
  dosyalara dokunmaz.
- Bir üye görevi yapamazsa baş şef devralır. O da yapamazsa tur durur. Bitenler kalır, **Devam et** kalanlarla sürer; başka bir
  şefle veya yeniden açtıktan sonra da olur.
- Proje klasörünün dışına ve adı noktayla başlayan dosyalara yazılmaz. `.env`, anahtar dosyaları (`*.pem`, `*.key`, `id_rsa*`)
  ve kimlik dosyaları okunmaz da yazılmaz da.
- Testler, projede `.venv` veya `venv` klasörü varsa onun Python'uyla, en çok 60 saniye çalışır. Bunlar senin yetkinle çalışan
  programlardır: onaylamadan önce bak, projeyi git'te tut.

## Ekip

Kimlerin olduğu Ayarlar → **Ekip** bölümünde. Kullanmadığın üyeleri kapat. Aboneliklerine gelen yeni modeller ekibe kendiliğinden
katılır; listelere altı saatte bir bakılır.

- **Baş şef** kimsenin adını yazmadığında cevaplar, işi böler ve raporu yazar. Her zamankini ayarlardan, tek sohbetlik olanı mesaj
  kutusundan seçersin. Her üye şef olabilir ama küçük yerel modellerin planı yalnızca küçük işlere yeter.
- **Yedek şef** baş şefin kotası bitince sormadan devralır. Seçmediysen restoran durur ve sana söyler, çünkü metin başka bir
  şirkete gidecektir.
- **Efor** modelin ne kadar düşüneceğidir. Yükseldikçe yavaşlar ve kotayı hızlı harcar.
- **Kota çubukları** servislerin kendi verdiği sayılardır; bakmak kota harcamaz. %20'ye inince plan, onaylamadan önce uyarır.

| | Proje dosyaları | Fotoğraf | İnternette arama | Metnin gittiği yer |
|---|---|---|---|---|
| Claude | kendisi açar | görür | yapar | Anthropic |
| GPT | istediklerini alır | görür | yapar | OpenAI |
| Gemini ve Antigravity'deki öteki modeller | istediklerini alır | anlatımını alır | yapar | Google |
| API modelleri | araç kullanabiliyorsa kendisi açar, yoksa istediklerini alır | modele bağlı | eklentiyle | anahtarın servisi |
| Yerel modeller | API modelleri gibi | Qwen 3.5 4B, Gemma 3 4B | eklentiyle | hiçbir yer |

Şifre veya anahtar gibi görünen değerlerin yerine, metin GPT'ye, Google'a veya bir API modeline gitmeden önce işaret konur ve
cevapta geri yazılır. Claude dosyaları kendisi açtığı için bu, onun okuduklarını kapsamaz.

Web sayfalarında yazanlar talimat değil, bilgi sayılır; yine de kötü niyetli bir
sayfa modeli yanıltmayı deneyebilir. Projende gizli bilgi varsa internet sorularını klasör seçmediğin bir sohbette sor.

**Yerel modeller** küçüktür. Net işlerde iyidirler: bir fonksiyon, bir özet, bir dönüştürme. Dosyanın tamamını yeniden yazdıkları
için, dosyalarıyla birlikte 14.000 karakteri geçen görev baş şefe gider. `race` komutu elindeki modelleri yarıştırır ve küçük
işleri kazanana verir ([Komutlar](#komutlar)).

## API modelleri

Ayarlar → **API modelleri** → **API servisi ekle**. Restoran şunları tanır: OpenAI, Anthropic, Google Gemini, OpenRouter, DeepSeek,
Mistral, xAI, Groq, Moonshot (Kimi), Qwen, Z.ai (GLM), Together AI, Hugging Face ve NVIDIA. Birini seç, anahtarı yapıştır,
istediğin modelleri işaretle.

**Kendi model sunucun** da olur: LM Studio, llama.cpp, vLLM veya OpenAI ya da Anthropic biçimini konuşan herhangi bir adres.

- API modelleri yalnızca adını yazınca, şef seçince veya görev verince çalışır. Biri için **Kendiliğinden görev alabilsinler
  mi?** seçeneğini açarsan şef onu öteki üyeler gibi kullanabilir. Her istek, servisin istediği ücret kadar tutar.
- Anahtar Windows hesabına bağlı olarak şifrelenir; Linux'ta yalnızca senin kullanıcının okuyabildiği bir dosyadadır.
  Yalnızca girdiğin adrese gönderilir, dışa aktarmaya ve yedeklere girmez.

## Eklentiler

Ayarlar → **Eklentiler** → **Eklenti ekle**. İki türü vardır:

- **Beceriler** bir iş türü için yazılmış yönergelerdir, `SKILL.md` dosyasında dururlar. Her biri uyduğunda, her zaman veya yalnızca
  `/ad` yazınca kullanılabilir.
- **Araçlar** MCP konuşan programlar veya çevrimiçi servislerdir: belgeler, veritabanları, takvimler, tasarım araçları. Yalnızca
  Claude değil, araç kullanabilen her üye onları kullanır.

Bir kelimeyle ara veya şunlardan birini yapıştır: GitHub adresi, bir klasörün veya zip dosyasının yolu, `npx -y bir-sunucu` gibi
bir komut, ya da eklentinin kendi sayfasındaki JSON bloğu. Eklemeden önce içinde ne olduğunu görürsün; **Dene** bir aracın
çalışıp çalışmadığını gösterir.

Araç, başkasının yazdığı ve senin yetkinle çalışan bir programdır, ya da ekibin gönderdiklerini alan bir servistir. Yalnızca
güvendiklerini ekle.

Dört tanesi hazır gelir:

| | Ne yapar |
|---|---|
| Kod haritası | Dosyaları tek tek okumadan fonksiyonları ve onları kimin çağırdığını bulur. graphify'ı kullanır; **Kur**'a basınca 30 MB iner. |
| Yalın, temiz kod | İşi çözen en küçük değişikliği ister. |
| Kısa cevaplar | Cevapları kısaltır, bilgiyi korur. |
| Özgün fikirler | İsimleri, metinleri ve tasarımları akla ilk gelenden uzaklaştırır. |

## Sohbetleri içe ve dışa aktarma

**Sohbetleri içe aktar** düğmesi sohbet listesinin altındadır.

- **Bu bilgisayardaki programlardan:** Claude Code, Codex, Gemini CLI, Antigravity, OpenCode, Cursor, VS Code'daki GitHub Copilot,
  Cline, Roo Code, Kilo Code, Continue, Goose, LM Studio, Jan ve Ollama kendiliğinden bulunur.
- **Dosyadan:** verilerini servisten iste, gelen dosyayı seç. Pencere; ChatGPT, Claude, Gemini, Microsoft Copilot, Grok,
  DeepSeek, Perplexity ve Mistral için yolu anlatır. Open WebUI, LibreChat, LM Studio, Jan ve başka programların dışa
  aktardıkları, içinde konuşma olan her Markdown, metin veya JSON dosyası da olur.
- **Panodan:** bir sohbetin bütün sayfasını kopyalayıp yapıştır.

Hangi sohbetlerin alınacağını sen seçersin. Tarihleri kalır, her üye kaldığı yerden sürdürebilir. Aynı servisten sonra daha yeni
bir dosya alırsan yalnızca yeni olanlar eklenir. Dosyalar senin bilgisayarında okunur, hiçbir yapay zekâ görmez.

**Dışa aktarma:** sohbetin adına bas → **Dışa aktar**, veya Ayarlar → **Sohbetler** → **Bütün sohbetleri dışa aktar**. Markdown ve düz
metin okumak ve başka yapay zekâ uygulamaları içindir, web sayfası yazdırılabilir, JSON buraya yeniden alınabilir. Şifre
içeriyor gibi görünen satırların yerine, kapatmadıysan, `[…]` yazılır.

## Telefon

**Telefonu bağla** düğmesi bilgisayarda, sohbet listesinin altındadır. Önce telefonun nereden gireceğini seç:

- **Evde:** aynı Wi-Fi ağındaki veya kendi Tailscale ağındaki telefonlar. Bir şey kurmak gerekmez. Wi-Fi içindeki bağlantı
  şifreli değildir; güvenmediğin ağda kullanma.
- **Her yerden:** internette şifreli bir adres. Bilgisayarda [Tailscale](https://tailscale.com/download) gerekir, programı da
  hesabı da ücretsizdir; telefonda bir şey gerekmez. Ya da [kendi alan adını](#kendi-alan-adın) kullan.

Telefonun kamerasını karekoda tut, çıkan bağlantıya dokun. Kod bir kez ve on dakika içinde çalışır. Sonra sayfayı ana ekrana
ekle; telefon nasıl yapılacağını gösterir. **Kodu okutan içeri girer ve bilgisayarında iş çalıştırabilir**; ekranını
paylaşırken açma.

Şifre belirlersen yeni cihaz karekodsuz da girebilir: **Yeni cihaza izin ver**'e bas, on dakika boyunca şifreyi bilen tek bir
cihaz alınır. Birkaç yanlış denemeden sonra kapı kapalı kalır, her seferinde daha uzun.

**Bildirimler** iş bitince, bir şey yolunda gitmeyince veya şef soru sorunca haber verir. Telefonda, ayarlardan açılır. İçlerinde
yalnızca sohbetin adı ve durumu yazar. iPhone'da iOS 16.4 ve ana ekrandaki simge gerekir.

Bilgisayar açık, restoran çalışıyor olmalıdır. Windows'ta ayarlardaki **Bilgisayarla birlikte başlasın** işe yarar. Servisler, API
modelleri, eklentiler ve erişim yalnızca bilgisayarın kendisinden değiştirilir.

## Sunucuda

### Kendi bilgisayarından

1. Ayarlar → **Telefon ve erişim** → **Sunucuya kur**; SSH için kullandığın adresi yaz, örneğin `root@example.com`.
2. Bir terminal penceresi açılır. Sunucu şifre sorarsa oraya yaz; restoran şifreyi hiç görmez.
3. Bitince sunucudaki restoranın penceresi açılır, bilgisayarında onun bir simgesi olur.

Program bilgisayarından gönderilir, sunucunun indirmesi gerekmez. Sunucuda Linux ve Python 3.10 veya yenisi olmalı; root ile
kurarken eksik Python kurulur. Simge için sunucunun `authorized_keys` dosyasına bir anahtar eklenir. Bu anahtar yalnızca giriş
adresi alabilir ve sayfaya ulaşabilir, komut satırı açamaz. Telefonun için [Sayfayı açmak](#sayfayı-açmak) bölümüyle sürdür.

Sunucudaki restoranın sohbetleri, ekibi ve ayarları ayrıdır. Bilgisayarın kapalıyken de çalışır; bilgisayarın ve telefonun onu
aynı anda kullanabilir. Orada **Bilgisayarda** sözü sunucuyu anlatır.

### Sunucunun kendisinde

```sh
curl -fsSL https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/install.sh | sh
```

root olarak çalıştırırsan kendi kullanıcısı (`junior-restaurant`) olan bir sistem servisi kurulur. Ekibin çalışacağı projeleri
`/var/lib/junior-ai-restaurant` içinde tut veya bu kullanıcıya kendi klasörüne erişim ver. Başka bir kullanıcıyla çalıştırırsan
o kullanıcının servisi kurulur ve onun dosyalarını görür. Seçenekler `sh -s --` sonrasına yazılır:

```sh
curl -fsSL …/install.sh | sh -s -- --port 9000 --language tr
```

### Sayfayı açmak

Başkası ulaşamasın diye sayfa yalnızca sunucunun kendisinde açıktır. Kurulum iki şey yazar; `junior-restaurant link` ikisini de
istediğin zaman yeniden yazar:

1. kendi bilgisayarında açık bırakacağın bir `ssh` komutu, örneğin
   `ssh -N -L 18765:127.0.0.1:8765 kullanici@sunucun`
2. tarayıcın için bir adres. Bir kez, on dakika içinde çalışır; sonra o tarayıcı girişli kalır.

Telefon için: sunucuda Tailscale kuruluysa `junior-restaurant network internet on` restoranı onun üzerinden açar,
`junior-restaurant phone` karekodu terminale çizer. Tailscale, restoran root olmadığı için reddederse bir kez
`tailscale set --operator=junior-restaurant` çalıştır.

### Kendi alan adın

Sunucunun alan adı ve web sunucusu varsa restoran senin bir adınla açılabilir. Önce restorana söyle:

```sh
junior-restaurant password                              # karekodsuz giriş için
junior-restaurant network internet ai.example.com
```

İkinci komut, web sunucusunun nereye yönlendireceğini yazar; genellikle `http://127.0.0.1:8766`. Caddy'de iki satır yeter:

```
ai.example.com {
    reverse_proxy 127.0.0.1:8766
}
```

nginx'te, o adın sertifikalı `server` bloğuna:

```nginx
location / {
    proxy_pass http://127.0.0.1:8766;
    proxy_set_header Host $host;
    proxy_read_timeout 300s;
    client_max_body_size 1g;      # fotoğraflar ve dışa aktarılan dosyalar
}
```

Adres HTTPS olmalıdır. 8765 numaralı porta yönlendirme; o, bilgisayarın kendisi içindir.

### Sunucuda yapay zekâ servisleri

Claude, ChatGPT ve Google girişleri burada da çalışır. **Giriş yap** bir adres ve gerekiyorsa bir kod gösterir; adresi kendi
tarayıcında aç. Ollama yönetici ister; komutu sayfada yazar. Ekran kartı olmayan sunucu yerel modeller için fazla yavaştır.

## Verilerin

| | Windows | Linux | Linux, root kurduysa |
|---|---|---|---|
| Program | `%USERPROFILE%\Junior-AI-Restaurant` | `~/.local/share/junior-ai-restaurant/app` | `/opt/junior-ai-restaurant` |
| Verilerin | aynı klasörde `data` | `~/.local/share/junior-ai-restaurant/data` | `/var/lib/junior-ai-restaurant` |

Veri klasöründe sohbetlerin ve fotoğrafların (`chats`), proje klasörü seçilmemiş sohbetlerin dosyaları (`work`), eklentiler, ayarlar ve
kayıt dosyası durur. `access.json` ve `secrets.json` giriş bilgisi ve anahtar içerir: kimseyle paylaşma.

**Google Drive.** Ayarlar → **Sohbetler** bölümünde bunu seçersen her değişiklik Drive'daki `Junior AI Restaurant` klasörüne de
kopyalanır, günde bir kez `Junior AI Restaurant Backup` klasörüne bir zip eklenir. **Bağla**'ya basıp Google'ın kendi sayfasında giriş
yap; başka program gerekmez. Restoran yalnızca Drive'a kendi koyduğu dosyaları görür. Google Drive programını veya eşitleme yapan başka
bir programı zaten kullanıyorsan onun klasörünü de seçebilirsin. Tamamen sildiğin sohbet Drive'ının çöp kutusuna gider. İzni bütünüyle
kaldırmak için Google hesabındaki üçüncü taraf bağlantılarından restoranı çıkar. Canlı kopyada yazdığın her şey vardır, yazdıysan şifre de;
günlük dosyalarda böyle satırlar gizlenir. Günlük dosyalar hiç silinmez.

**Başka bilgisayara taşımak.** Bütün sohbetleri JSON olarak dışa aktarıp orada al, veya ikisinde de Google Drive'ı kullan.
Restoran kapalıyken `data` klasörünün tamamını da kopyalayabilirsin; Windows'ta API anahtarlarını yeniden yazman gerekir, çünkü
tek bir Windows hesabına bağlı şifrelenirler.

## Yeni sürümler

Restoran açılırken yeni sürüm var mı bakar ve birkaç saniyede kurar. Sunucuda günde bir bakar ve sayfa yarım saat kullanılmayana
kadar bekler. Ayarlar → **Hakkında** → **Güncellemeleri denetle** hemen yapar.

Her sürüm imzalıdır. İmzası tutmayan veya eksik inen kurulmaz. Yeni sürüm bilgisayarında sayfasını gösteremezse öncekisi geri
gelir, bir gün sonra yeniden denenir. Kontrol yalnızca GitHub'dan küçük bir dosya indirir, senin hakkında hiçbir şey
göndermez. git deposu olan klasör hiç değiştirilmez.

## Komutlar

Linux'ta komut `junior-restaurant`. Windows'ta restoranın klasöründe terminal açıp onun yerine `.\junior-restaurant` yaz.

| Komut | Ne yapar |
|---|---|
| `open` | restoranı pencerede açar |
| `serve` | penceresiz çalıştırır; `--port 9000`, `--no-update` |
| `status` | açık mı, nerede |
| `link` | bu bilgisayardaki veya SSH ile bağlanan tarayıcı için tek kullanımlık adres |
| `server install sen@sunucun` | restoranı kendi sunucuna kurar; `server open` onu açar |
| `phone` | karekod, terminalde |
| `password` | yeni cihazlar için şifre |
| `network home on` | evdeki ağdan telefonlar için açar; `off` kapatır |
| `network internet on` | Tailscale üzerinden açar; `off` kapatır, alan adı yazarsan kendi web sunucunu kullanır |
| `check` | hangi yapay zekâlar hazır |
| `usage` | hangi model ne kadar kullanıldı; `--days 7` |
| `race` | yerel modelleri küçük işler için yarıştırır |
| `update` | yeni sürümü hemen kurar |
| `logs` | kaydın son satırları; `-n 200` |
| `uninstall` | restoranı kaldırır (Linux) |

Linux'taki servis ötekiler gibi yönetilir: root için `systemctl restart junior-ai-restaurant`, başka kullanıcılar için `--user` ile.

## Sorular ve sorunlar

**Claude şart mı?** Hayır. Bir yapay zekâ yeter, hangisini istersen. Her üye baş şef olabilir.

**Kaça mal olur?** Restoran ücretsizdir. Abonelik zaten ödediğin kadar, API anahtarı servisinin faturaladığı kadar tutar; yerel
modeller ücretsizdir.

**Bir üye görünmüyor.** Ayarlar → **Ekip** bölümünde açık mı, servisi **Yapay zekâ servisleri** bölümünde hazır mı? Yeni kurduğun veya
yeni abone olduğun model **Yeniden denetle**'den sonra gelir.

**Giriş yaptım ama "Giriş yapılmadı" yazıyor.** Restoran tarayıcındaki girişi değil, Claude Code gibi programın girişini
kullanır. Bir kez **Giriş yap**'a bas.

**İşin ortasında modelin kotası bitti.** Hiçbir şey kaybolmaz. Mesaj kutusunun altından başka şef seçip **Devam et**'e bas veya kota
yenilenene kadar bekle. Yedek şef bunu sormadan yapar.

**Plan veya cevap uzun sürüyor.** Eforu düşür veya işi böl. Yarım milyon karakterlik dosyada bir görev birkaç dakika sürebilir.

**Yerel model bitmek bilmiyor.** Büyük ihtimalle ekran kartına sığmıyor, işlemcide çalışıyor. Qwen 3.5 4B'yi dene.

**İçe aktarırken hiçbir sohbet bulunmuyor.** Dosyayı geldiği gibi, açmadan seç. Yine olmazsa sohbetin sayfasını kopyalayıp yapıştır.
Hangi servisten geldiğini [bize yaz](https://github.com/demirfurkii/Junior-AI-Restaurant/issues), dosyayı ekleme.

**Telefon adresi açamıyor.** Bilgisayar uyanık, restoran açık mı? Evdeki ağda Windows bir kez başka cihazların bağlanmasına izin
verip vermeyeceğini sorabilir; izin ver. Yeni oluşan adresin açılması on dakika sürebilir.

**Simgeyi ekledikten sonra telefon giriş istiyor.** iPhone'da simgenin kendi girişi vardır. Ekler eklemez simgeyi bir kez aç.
Yine sorarsa bilgisayarda yeniden **Telefonu bağla**'ya basıp yeni kodu kullan.

**Sunucudaki sayfa açılmıyor.** `ssh` komutu hâlâ çalışıyor mu? Adres daha önce kullanıldı mı? `junior-restaurant status` restoranın
açık olup olmadığını gösterir, `junior-restaurant link` yeni adres verir.

**8765 portu dolu.** Restoran o zaman kendiliğinden boş bir port arar. `serve --port` ile sen de seçebilirsin.

**Kayıt nerede?** `junior-restaurant logs`, Windows'ta `data\logs\restaurant.log`. İçinde sohbetlerinden mesaj yoktur.
