# Junior AI Restaurant

**Claude, GPT, Gemini, API modelleri ve ücretsiz yerel modeller tek sohbet penceresinde, tek ekip olarak çalışır. Windows ve Linux için.**

[![Son sürüm](https://img.shields.io/github/v/release/demirfurkii/Junior-AI-Restaurant?label=s%C3%BCr%C3%BCm&color=1f43a8)](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest)
[![Testler](https://github.com/demirfurkii/Junior-AI-Restaurant/actions/workflows/tests.yml/badge.svg)](https://github.com/demirfurkii/Junior-AI-Restaurant/actions/workflows/tests.yml)
![Windows ve Linux](https://img.shields.io/badge/sistem-Windows%20%7C%20Linux-1f43a8)
![18 dil](https://img.shields.io/badge/dil-18-1f43a8)
[![MIT lisansı](https://img.shields.io/badge/lisans-MIT-1f43a8)](LICENSE)

[English](README.md) · **Türkçe** · [Kılavuz](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.tr.md)

İşi anlat; baş şef görevlere böler, testleri yazar, kimin ne yapacağını önerir. Sen planı onaylamadan hiçbir şey çalışmaz.
Sonra ekip dosyaları yazar; birbirine bağlı olmayan görevlerde birkaç model aynı anda çalışır. Testler bilgisayarında çalışır. Sonucu beğenmezsen bütün tur tek tıkla geri alınır.

Tek bir yapay zekâ yeter, hangisini istersen: zaten ödediğin bir abonelik, bir API anahtarı veya bilgisayarında çalışan
ücretsiz bir model. Gerisi isteğe bağlıdır.

![Onay bekleyen üç görevlik plan; her görevin yanında kimin yapacağını seçmek için bir liste var](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/plan.png)

<sub>Resimlerdeki sohbetler ve kota sayıları örnek veridir.</sub>

## Neler yapar

- **Tek sohbet, birçok model.** Normal yazarsan baş şef cevaplar. Başkalarına sormak için `@opus`, `@gpt` veya `@herkes` yaz.
  Her üye baş şef olabilir.
- **İş yap kipi.** Şef proje klasörünü okur ve plan hazırlar. Onaylamadan önce istediğin görevi başkasına verebilirsin.
  İş dosyalarla ilgili değilse plan olmaz, şef işi adım adım kendisi yapar.
- **Bilgisayarında.** Yapılacak şeyi söyle; üye programı açar, komutu çalıştırır veya dosyayı okur. İzin verilmesin mi, her
  adımda sorulsun mu, hep izinli mi olsun, sen seçersin.
- **Tarayıcıda.** Bir web sitesinde ekibe iş ver. Siteyi kullanmak için bir kez izin ister, sonra sayfaları kendisi açar, bağlantıları izler,
  arama yapar. Bir düğmeye basmadan, alan doldurmadan veya dosya yüklemeden önce sayfanın resmini bilgisayarında veya
  telefonunda görür, adıma izin verir veya vermezsin.
- **Geri alınabilen değişiklikler.** Dosyalar değişmeden önce kopyalanır. Test geçmezse dosya eski haline döner.
- **Fotoğraf herkese.** Sohbette fotoğraf göster. Üye fotoğraf göremiyorsa önce başka bir üye anlatır; yerel modelin varsa bunu o
  yapar ve fotoğraf bilgisayarından çıkmaz.
- **Sohbetlerini getir.** ChatGPT, Claude, Gemini, Copilot, Grok, DeepSeek, Mistral, Perplexity ve başka uygulamalardan içe
  aktar, istediğin modelle sürdür. Markdown, web sayfası, düz metin veya JSON olarak dışa aktar.
- **API modelleri.** OpenAI, Anthropic, Google, OpenRouter, DeepSeek, Mistral ve başkalarının anahtarını veya kendi model
  sunucunun adresini ekle. Yalnızca sen isteyince kullanılırlar.
- **Eklentiler.** GitHub'dan veya herkese açık kayıttan beceri ve MCP sunucusu ekle: belgeler, veritabanları, tasarım araçları.
  Tek model değil, bütün ekip kullanır.
- **Kendi sunucunda.** Ayarlara adresini yaz, restoran SSH ile oraya kendini kursun. Bilgisayarın ve telefonun onu aynı anda
  kullanır.
- **Telefonun.** Karekodu okut, aynı sohbetleri her yerden kullan. Telefona hiçbir şey kurulmaz.
- **Yerel modeller.** Ekran kartında çalışırlar, ücretsizdirler, onlara yazdıkların bilgisayarında kalır.
- **Kota gözünün önünde.** Ekip panelinde her abonelikten ne kaldığı görünür. Baş şefin hakkı bitince yedek şef devralabilir.

![GPT bir komut için izin istiyor; komutun tamamı ve izin düğmeleri görünüyor](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/permission.png)

Hepsinin ayrıntısı [kılavuzda](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.tr.md).

![Aynı soruya tek sohbette cevap veren dört üye](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/chat.png)

![Bir üye web sayfasında Yayınla düğmesine basmak istiyor; kartta sayfanın resmi ve düğmenin çevresinde çerçeve var](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/browser.png)

## Windows'a kurulum

1. [Son sürümü indir](https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/Junior-AI-Restaurant.zip)
   ve çıkar (sağ tık → **Tümünü ayıkla**).
2. Çıkan klasörde **Install**'a çift tıkla, açılan pencerede **Kur**'a bas.
3. Restoran açılır ve hangi yapay zekâyı bağlamak istediğini sorar.

![Üç adımlı kurulum penceresi](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/setup.png)

Windows 10 (1809 ve sonrası, 64 bit) veya Windows 11 gerekir, yönetici yetkisi gerekmez. Uygulamanın kendisi yaklaşık 1
MB'dir. Kurulumun kurduğu tek başka şey Python'dur (33 MB, python.org'dan), o da bilgisayarında yoksa.

Kurulum, kod imzalama sertifikası olmayan bir betiktir; Windows uyarabilir. **Çalıştır**'ı seç, "Windows kişisel
bilgisayarınızı korudu" yazarsa **Ek bilgi → Yine de çalıştır**. İstersen önce [windows.ps1](setup/windows.ps1) dosyasını oku.

## Linux'a kurulum

```sh
curl -fsSL https://github.com/demirfurkii/Junior-AI-Restaurant/releases/latest/download/install.sh | sh
```

Python 3.10 veya üstü gerekir, güncel her dağıtımda vardır. İstersen önce [betiği](setup/linux.sh) oku.

- **Masaüstünde** menünde bir uygulama olur.
- **Sunucuda, normal kullanıcıyla** o kullanıcının servisi olarak çalışır.
- **Sunucuda, root ile** kendi kullanıcısı olan bir sistem servisi olur; bu kullanıcı sistemin geri kalanını değiştiremez.
  Python yoksa dağıtımın kendi paketinden kurulur.

Sunucuda sayfaya yalnızca sunucunun kendisinden ulaşılır. Kurulum, kendi bilgisayarında çalıştıracağın bir `ssh` komutu ve
tek kullanımlık bir adres yazar; adresi açınca içeridesin. `junior-restaurant link` istediğin zaman yenisini yazar. Kendi
alan adını veya telefonunu kullanmayı [kılavuz](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.tr.md#sunucuda) anlatır.

## Bir yapay zekâ bağla

Aşağıdakilerin herhangi birini **Ayarlar → Yapay zekâ servisleri** veya **API modelleri** bölümünden bağla. Uygulama bir
programı ancak yanındaki **Kur** düğmesine basınca, kendi yayıncısından indirir; giriş de yayıncının kendi sayfasında
yapılır.

| Elinde olan | Kurulan | İndirme |
|---|---|---|
| Claude Pro, Max, Team veya Enterprise | Claude Code | 330 MB |
| ChatGPT Plus, Pro veya Team | Codex | 210 MB |
| Google AI Pro veya Ultra | Antigravity | 340 MB |
| Bir API anahtarı | hiçbir şey | – |
| En az 4 GB belleği olan ekran kartı | Ollama ve ücretsiz bir model | 2,1 GB, her model için 3-5 GB |

![Ayarlarda yapay zekâ servisleri ve API modelleri](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/services.png)

## Telefon

![Telefonda açılış sayfası, bir plan ve biten bir iş](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/phone.png)

Bilgisayarda **Telefonu bağla**'ya bas ve telefonun kamerasını karekoda tut. Telefona uygulama da VPN de gerekmez. Evde aynı
Wi-Fi yeter; her yerden kullanmak için bilgisayarda ücretsiz [Tailscale](https://tailscale.com/download) programı veya kendi
alan adın gerekir. Her kod bir kez çalışır, 10 dakika sonra geçersiz olur.

İçeri giren bilgisayarında iş çalıştırabilir, bu yüzden kodu paylaşma. Bütün adımlar ve telefonunda farklı görünen bir şey
olursa ne yapacağın [kılavuzda](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.tr.md#telefon).

## Gizlilik ve güvenlik

- Yazdıkların, kullandığın modelin şirketine gider: Anthropic, OpenAI, Google veya API anahtarının servisi. Yerel modeller
  bilgisayarında çalışır. Metnin nereye gittiği her zaman mesaj kutusunun altında yazar.
- Restoranın kendi sunucusu yoktur, kullanım verisi toplamaz. Sohbetler, ayarlar ve girişler bilgisayarında kalır. API
  anahtarları Windows hesabına bağlı olarak şifrelenir, Linux'ta yalnızca senin kullanıcının okuyabildiği bir dosyada durur.
- Abonelikler yayıncıların resmî ve değiştirilmemiş programlarıyla, kendi hesabınla kullanılır. Restoran şifreni hiç görmez ve
  sen seçmedikçe istek başına ücret alan bir modele geçmez.
- `.env`, anahtar ve kimlik dosyaları okunmaz da değiştirilmez de; bunu yalnızca izin verdiğin bir komut yapabilir. Şifre gibi görünen değerlerin yerine, metin GPT'ye,
  Google'a veya bir API modeline gitmeden önce işaret konur. Claude proje dosyalarını kendisi açtığı için bu, onun
  okuduklarını kapsamaz. Hiçbir süzgeç her şeyi yakalayamaz: sohbete, göreve veya koda gizli bilgi yazma.
- Ekip sohbette bilgisayarında iş yapabilir. Baştaki ayarda her adımdan önce sana sorar. Her şeye izin verirsen, yanılan veya
  bir web sayfasının yanılttığı bir model dosya silebilir veya dışarı gönderebilir. Giriş yapmış telefonlar da adım
  onaylayabilir; kaybettiğin telefonun girişini kapat.
- Tarayıcı penceresinin profili ayrıdır; onunla giriş yapmadığın hiçbir yerde oturumun açık olmaz. Ekip şifre, kod ve ödeme
  bilgisi yazamaz, bağlantı cevapla birlikte biter. Sayfada okudukları sorduğun modele gider; yalnızca içeriğini görebileceği
  sitelere izin ver.
- Testler ve eklentiler senin yetkinle çalışan programlardır. Onaylamadan önce plandaki teste bak, yalnızca güvendiğin
  eklentileri ekle, projelerini git'te tut.

Güvenlik açığı mı buldun? Lütfen herkese açık sorun kaydı yerine
[özel olarak](https://github.com/demirfurkii/Junior-AI-Restaurant/security/advisories/new) bildir.

## Güncelleme ve kaldırma

Restoran açılırken, sunucuda günde bir kez, yeni sürüm var mı bakar ve kendisi kurar. Sohbetler, ayarlar ve bağlı telefonlar
kalır. Yalnızca yayınlayanın imzaladığı sürümler kabul edilir; yeni sürüm bilgisayarında açılmazsa öncekisi geri konur.

- **Windows:** Ayarlar → Uygulamalar → Junior AI Restaurant → **Kaldır**. Pencere, sohbetlerin kalsın mı diye sorar.
- **Linux:** `junior-restaurant uninstall` aynı soruyu sorar.

Python ve yapay zekâ programları kalır; artık gerekmiyorlarsa onları öteki programlar gibi kaldır.

## Diller

English, Türkçe, Deutsch, Français, Español, Português (Brasil), Italiano, Nederlands, Polski, Русский, Українська,
العربية, हिन्दी, Bahasa Indonesia, Tiếng Việt, 日本語, 한국어 ve 简体中文. Uygulama bilgisayarının diliyle başlar, ekip senin
yazdığın dilde cevap verir.

![Almanca açılış sayfası, Japonca plan ve Arapça açılış sayfası](https://raw.githubusercontent.com/demirfurkii/Junior-AI-Restaurant/main/docs/languages.png)

Türkçe dışındaki çevirileri makine yaptı, o dilleri konuşanlar denetlemedi. Dilinde yanlış duran bir şey görürsen düzeltebilirsin:
her dil [`restaurant/locales`](restaurant/locales) içinde tek dosyadır.

## Bir şey çalışmazsa

| Gördüğün | Ne yapmalı |
|---|---|
| Kurulum penceresinde "Bir sorun çıktı" | Nedeni altında yazar. Düzeltip **Yeniden dene**'ye bas; kaldığı yerden sürer. |
| Bir servisin yanında "Giriş yapılmadı" | Ayarlar → Yapay zekâ servisleri bölümünde **Giriş yap**'a bas. |
| Claude'un yanında "Kullandıkça ücretli" | Console hesabıyla giriş yapılmış. Aboneliğinle giriş yap; istediğin buysa ücretli kullanıma orada izin ver. |
| "Hakkı bitti" | Hiçbir şey kaybolmaz. Kota yenilenince **Devam et**'e bas veya mesaj kutusunun altından başka şef seç. |
| Yerel model çok yavaş | Büyük ihtimalle ekran kartına sığmıyor. Daha küçüğünü dene. |
| Hiçbir şey açılmıyor | Nedeni kayıtta yazar. Windows: restoranın klasöründe `data\logs`. Linux: `junior-restaurant logs`. |
| Telefon, karekodun kullanıldığını veya süresinin dolduğunu söylüyor | Yeniden **Telefonu bağla**'ya basıp yeni kodu okut. |
| Adres telefonda açılmıyor | Bilgisayar uyanık, restoran açık mı? Yepyeni bir internet adresinin açılması 10 dakika sürebilir. |

Daha fazlası [kılavuzda](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/GUIDE.tr.md#sorular-ve-sorunlar). Başka bir şey mi var? Ekrandaki mesajı ve kaydın son satırlarını
yazarak [sorun bildir](https://github.com/demirfurkii/Junior-AI-Restaurant/issues). Şifre, adres ve karekod ekleme.

## Geliştiriciler için

Python 3.10 veya üstü, yalnızca standart kitaplık; sayfa, derleme adımı olmayan düz HTML, CSS ve JavaScript.

```sh
python -m restaurant          # bütün komutlar
python -m restaurant serve    # penceresiz çalıştır
python -m unittest            # bütün testler; gerçek sohbetlerine, hesaplarına ve ayarlarına dokunmazlar
```

Programın nasıl kurulduğunu, dil ve yapay zekâ servisi eklemeyi [docs/DEVELOPMENT.md](https://github.com/demirfurkii/Junior-AI-Restaurant/blob/main/docs/DEVELOPMENT.md) anlatır (İngilizce).
Katkılar memnuniyetle karşılanır.

## Lisans ve teşekkür

Junior AI Restaurant [MIT lisansıyla](LICENSE) yayınlanır.

[`restaurant/skills`](restaurant/skills) içinde kendi lisans dosyalarıyla üç beceri bulunur: ponytail (MIT), antialgorithm (MIT)
ve caveman (Apache-2.0). İsteğe bağlı kod haritası graphify'ı kullanır; uygulama onu **Kur**'a basınca PyPI'dan indirir.

Bu bağımsız bir projedir. Anthropic, OpenAI, Google veya burada adı geçen öteki programların yapımcılarıyla bağlantısı, onların
onayı yoktur. Ürün adları sahiplerinindir. Kendi hesaplarını kullanırsın, o servislerin koşullarına uymak senin
sorumluluğundadır.

Kurulumu senin yerine yapacak bir yapay zekâ için yönergeler [İngilizce sayfanın sonunda](README.md#installing-with-an-ai-assistant).

## İsteğe bağlı beceriler

Bilgisayarda **Eklentiler → Eklenti ekle** menüsünden bir kaynak seçip ekleyeceğiniz becerileri inceleyin. 16 kaynak arasında Archify, Understand Anything, I Have ADHD, Agent Reach, OpenMontage ve REA var. Katalogdan eklenen beceriler yalnızca adıyla çağrıldığında çalışır. Eklentiler bölümünde kısa ad belirleyebilirsiniz. Örneğin Understand Anything için `/anla` yazın. Mevcut kısaltmalarınız cihazınızda kalır.

OpenMontage, REA ve Hallmark için katalog yalnızca seçilen SKILL.md dosyalarını indirir. Programlar, panolar, hesaplar ve model erişimi ayrı kurulum gerektirir. Kullanmadan önce üçüncü taraf kodlarını ve lisanslarını inceleyin.
