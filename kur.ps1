<#
Junior AI Restaurant kurucusu. İnsan Kur.cmd'ye çift tıklar, yapay zekâ README.md'deki bölümü izler.
Yeniden çalıştırmak zararsızdır: kurulu olanı atlar, eksikten sürer.

  -Liste        Ne kurulacağını yazar, hiçbir şeye dokunmaz.
  -Evet         Soru sormadan, kendi penceresinde kurar. Yalnızca kullanıcı listeyi onayladıysa.
  -Telefon      Telefondan kullanmak için Tailscale'i de kurar.
  -GPT          ChatGPT uygulamasını da kurar (Plus, Pro veya Team aboneliği ister).
  -Antigravity  Antigravity'yi de kurar (Google AI Pro veya Ultra aboneliği ister).
  -YerelYok     Yerel modelleri kurmaz.
  -Sohbet Disk  Sohbetler yalnızca bu bilgisayarda durur.
  -Sohbet Drive Sohbetler Google Drive'a da yazılır; Google Drive uygulaması yoksa kurar.

Her şey kurulum.log'a yazılır. Son satır BİTTİ veya DURDU ile başlayınca kurulum bitmiştir.
#>
param([switch]$Liste, [switch]$Evet, [switch]$Telefon, [switch]$GPT, [switch]$Antigravity, [switch]$YerelYok, [ValidateSet('Disk', 'Drive')][string]$Sohbet, [switch]$Pencere)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
# Kurulum da restoran gibi kullanıcının varsayılan Claude hesabına bakar, çağıran oturumunkine değil.
foreach ($d in @([Environment]::GetEnvironmentVariables().Keys) -match '^(CLAUDE|ANTHROPIC_)') { [Environment]::SetEnvironmentVariable($d, $null) }

# --- Yardımcılar --------------------------------------------------------------
function Yaz($metin, $renk = 'Gray') {
  Write-Host $metin -ForegroundColor $renk
  if (Test-Path -LiteralPath $gunluk) { Add-Content -LiteralPath $gunluk -Value $metin -Encoding UTF8 }
}
function Dur($neden) { Yaz "DURDU: $neden" 'Red'; exit 1 }
trap { Dur $_.Exception.Message }
function Dene($ad, [scriptblock]$is) {  # İsteğe bağlı adım olmazsa kurulum sürer.
  try { & $is } catch { Yaz "ATLANDI: $($_.Exception.Message)" 'Yellow'; $script:atlanan += $ad }
}
function Bekle([scriptblock]$hazir, $dakika = 15) {
  $bitis = (Get-Date).AddMinutes($dakika)
  while (-not (& $hazir)) { if ((Get-Date) -gt $bitis) { return $false }; Start-Sleep 2 }
  $true
}
function Oku($program) {  # Programın yalnızca çıktısını döner; uyarı yazması kurulumu durdurmaz.
  $ErrorActionPreference = 'Continue'
  & $program @args 2>$null
}
function WingetKur($ad, $kimlik, $depo = 'winget') {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw 'winget yok. Microsoft Store''dan "Uygulama Yükleyicisi"ni (App Installer) kur, sonra Kur.cmd''yi yeniden aç.'
  }
  Yaz "$ad kuruluyor..."
  winget install --id $kimlik -e --source $depo --silent --accept-source-agreements --accept-package-agreements @args | Out-Host
}
function ResmiKur($ad, $adres) {  # Yayımcının kendi kurucusu. "exit" kullandığı için ayrı süreçte çalışır.
  Yaz "$ad kuruluyor..."
  powershell -NoProfile -ExecutionPolicy Bypass -Command "`$ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'; irm $adres | iex" | Out-Host
}
function Kisayol($klasor, $ad, $program, $arg, $yer) {  # WScript.Shell yolda ğ, ş veya ı varsa kaydedemeyebiliyor.
  [IO.File]::WriteAllBytes("$klasor\$ad", [byte[]]@())
  $k = (New-Object -ComObject Shell.Application).NameSpace([string]$klasor).ParseName($ad).GetLink
  $k.Path = $program; $k.Arguments = $arg; $k.WorkingDirectory = $yer; $k.Save()
}

function PythonBul {
  $yollar = @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object Source) +
    @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe",
      "$env:LOCALAPPDATA\Python\pythoncore-3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName)
  foreach ($y in $yollar | Where-Object { $_ -like '*\python.exe' -and $_ -notlike '*\WindowsApps\*' } | Select-Object -Unique) {
    if ((Test-Path -LiteralPath ($y -replace 'python\.exe$', 'pythonw.exe')) -and
        (Oku $y -c 'import sys, sqlite3, ssl; print((3, 11, 5) <= sys.version_info[:3] < (3, 15) and sys.maxsize > 2**32)') -eq 'True') { return $y }
  }
}
function ProgramBul($ad, $yer) {
  @(Get-Command $ad -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object Source) + $yer |
    Where-Object { $_ -match '\.(exe|cmd)$' -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
}
function ClaudeBul { ProgramBul 'claude' "$env:USERPROFILE\.local\bin\claude.exe" }
function AgyBul { ProgramBul 'agy' "$env:LOCALAPPDATA\agy\bin\agy.exe" }
function DriveBul { Get-ChildItem "$env:ProgramFiles\Google\Drive File Stream\*\GoogleDriveFS.exe" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1 -ExpandProperty FullName }
function DriveHazir { Restoran sohbet-yeri drive | Out-Null; -not $LASTEXITCODE }  # Seçimi de kaydeder.
function OllamaBul { ProgramBul 'ollama' "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
function ChatGptVar { [bool](Get-AppxPackage OpenAI.Codex) }
function GraphifyVar { $python -and (Oku $python -c 'import importlib.util as i; print(bool(i.find_spec(''graphify'')))') -eq 'True' }
function ModelVar($m) { Test-Path ("$modelKok\" + $m.Replace(':', '\')) }
function OllamaAcik { try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $true } catch { $false } }
function KartBul {  # Windows'un genel sorgusu 4 GB'tan büyük belleği yanlış söyler, sürücünün kaydı doğrudur.
  $takili = @(Get-CimInstance Win32_VideoController | ForEach-Object Name)
  Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue |
    Where-Object PSChildName -Match '^\d{4}$' | ForEach-Object { Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue } |
    Where-Object { $_.DriverDesc -match 'NVIDIA|AMD|Radeon' -and $takili -contains $_.DriverDesc } | ForEach-Object {
      $b = $_.'HardwareInformation.qwMemorySize'; if ($b -is [byte[]]) { $b = [BitConverter]::ToInt64($b, 0) }
      [pscustomobject]@{ Ad = $_.DriverDesc; GB = [int][math]::Round($b / 1GB) }
    } | Sort-Object GB -Descending | Select-Object -First 1
}
function TsDurum { try { (Oku $tailscale status --json) -join "`n" | ConvertFrom-Json } catch { $null } }
function RestoranAcik {
  [bool](Get-NetTCPConnection -LocalPort $kapi -State Listen -ErrorAction SilentlyContinue |
    Where-Object { (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).Name -like 'python*' })
}
function Restoran {  # Restoranın kendi komutu.
  $ErrorActionPreference = 'Continue'
  Push-Location -LiteralPath "$hedef\restoran"
  & $python restoran.py @args 2>&1 | ForEach-Object { "$_" }
  Pop-Location
}
function HesapHazir($uye) {  # Soru göndermeden bakar. GPT ve Antigravity'yi sonuca göre ekranda açar veya kapatır.
  $script:durum = (Restoran kurulum $uye) -join "`n"
  -not $LASTEXITCODE
}
function HesapBekle($uye) {
  # Girişin düzeltemeyeceği bir neden varsa (abonelik yok, imza tutmuyor, ayar, başka hesap) beklemez.
  Bekle { (HesapHazir $uye) -or $script:durum -cmatch '\bPro\b|imza|ayar|değişti' } | Out-Null
  if ($LASTEXITCODE) { throw $script:durum }
}

# --- Ne var, ne eksik ---------------------------------------------------------
$kaynak = $PSScriptRoot
$hedef = "$env:USERPROFILE\Junior-AI-Restaurant"
if (Test-Path -LiteralPath "$kaynak\restoran\salon.json") { $hedef = $kaynak }  # Zaten buradan kullanılıyor.
$tasi = $kaynak -ne $hedef
$masa = [Environment]::GetFolderPath('Desktop')
$gunluk = "$hedef\kurulum.log"
$tailscale = "$env:ProgramFiles\Tailscale\tailscale.exe"
$modelKok = "$(if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { "$env:USERPROFILE\.ollama\models" })\manifests\registry.ollama.ai\library"
$kapi = [int](Select-String -LiteralPath "$kaynak\restoran\sunucu.py" -Pattern '^KAPI, DIS_KAPI = (\d+)').Matches[0].Groups[1].Value
$atlanan = @()

$surum = [Environment]::OSVersion.Version.Build
if ($surum -lt 17763 -or -not [Environment]::Is64BitOperatingSystem) { Dur 'Windows 10 (1809 veya sonrası, 64 bit) ya da Windows 11 gerekir.' }
if ($tasi -and (Test-Path -LiteralPath "$hedef\.git")) { Dur "$hedef bir git deposu, üstüne yazmam." }

if ($Evet -and -not $Pencere) {  # Çağıran yapay zekânın ortamı, süre sınırı ve kapanması kuruluma karışmasın diye Gezgin açar.
  if (Test-Path -LiteralPath $gunluk) { Remove-Item -LiteralPath $gunluk }
  Unblock-File -LiteralPath "$kaynak\Kur.cmd"
  $arg = '-Evet -Pencere' + $(foreach ($s in 'Telefon', 'GPT', 'Antigravity', 'YerelYok') { if ((Get-Variable $s).Value) { " -$s" } }) + $(if ($Sohbet) { " -Sohbet $Sohbet" })
  Kisayol $kaynak 'kurulum.lnk' "$kaynak\Kur.cmd" $arg $kaynak
  Start-Process explorer.exe -ArgumentList "`"$kaynak\kurulum.lnk`""
  if (-not (Bekle { Test-Path -LiteralPath $gunluk } 1)) { Dur 'Kurulum penceresi açılamadı. Kullanıcı Kur.cmd dosyasına çift tıklasın.' }
  Remove-Item -LiteralPath "$kaynak\kurulum.lnk"
  Write-Host "Kurulum kendi penceresinde sürüyor. İzle, son satır BİTTİ veya DURDU ile başlayınca bitmiştir:`n  Get-Content '$gunluk' -Encoding UTF8 -Tail 15"
  exit 0
}
function GunlukAc {
  New-Item -ItemType Directory -Force $hedef | Out-Null
  Set-Content -LiteralPath $gunluk -Value "Kurulum $(Get-Date -Format 'yyyy-MM-dd HH:mm')" -Encoding UTF8
}
if ($Pencere) { GunlukAc }

$python = PythonBul; $claude = ClaudeBul; $ollama = OllamaBul; $kart = KartBul
$edge = [bool](@(${env:ProgramFiles(x86)}, $env:ProgramFiles) | Where-Object { Test-Path "$_\Microsoft\Edge\Application\msedge.exe" })
$boy = [ordered]@{ 'qwen3.5:4b' = 3.3; 'gemma3:4b' = 3.4; 'qwen3:8b' = 5.2 }
$sigar = if ($kart.GB -ge 8) { 3 } elseif ($kart.GB -ge 6) { 2 } elseif ($kart.GB -ge 4) { 1 } else { 0 }
if ($surum -lt 19045) { $sigar = 0 }  # Ollama Windows 10 22H2 ister.
$modeller = @(@($boy.Keys) | Select-Object -First $sigar)

function Eksikler {
  if (-not $edge) { , @('Microsoft Edge, restoranın penceresi', 0.2) }
  if (-not $python) { , @('Python 3.13', 0.03) }
  if (-not $claude) { , @('Claude Code, baş şef', 0.33) }
  if (-not (GraphifyVar)) { , @('graphify, kod haritası', 0.03) }
  if (-not $YerelYok -and $sigar) {
    if (-not $ollama) { , @('Ollama, yerel modelleri çalıştırır', 2.1) }
    foreach ($m in $modeller) { if (-not (ModelVar $m)) { , @("$m, ücretsiz yerel üye", $boy[$m]) } }
  }
  if ($Sohbet -eq 'Drive' -and -not (DriveBul)) { , @('Google Drive, sohbetleri saklama', 0.28) }
  if ($Telefon -and -not (Test-Path $tailscale)) { , @('Tailscale, telefondan kullanma', 0.17) }
  if ($GPT -and -not (ChatGptVar)) { , @('ChatGPT uygulaması, GPT üyesi', 1.9) }
  if ($Antigravity -and -not (AgyBul)) { , @('Antigravity üyesi', 0.34) }
}

Write-Host "`nJunior AI Restaurant kurulumu`n" -ForegroundColor Cyan
$ayar = "$hedef\restoran\ayar.json"
$simdiki = if (Test-Path -LiteralPath $ayar) { (Get-Content -LiteralPath $ayar -Raw -Encoding UTF8 | ConvertFrom-Json).sohbet_yeri }
if ($Liste) {
  Write-Host 'Sohbetler nerede saklansın?'
  Write-Host '  [-Sohbet Disk]   Yalnızca bu bilgisayarda'
  Write-Host "  [-Sohbet Drive]  Google Drive'da (0,28 GB'lık Drive uygulaması yoksa kurulur)`n"
} elseif (-not $Evet -and -not $Sohbet) {
  if ([Console]::IsInputRedirected) { Dur 'Burada soru soramıyorum. Önce -Liste ile göster, kullanıcı onaylayınca -Evet ile başlat.' }
  Write-Host 'Sohbetlerin nerede saklansın?'
  Write-Host '  1  Kendi diskimde: yalnızca bu bilgisayarda durur. Bilgisayar bozulursa sohbetler de gider.'
  Write-Host "  2  Google Drive'da: bu bilgisayardaki sohbetler Drive'ına da yazılır, yeni bilgisayarda geri gelir."
  Write-Host '     Sohbete yazdığın her şey, şifre yazdıysan o da Google hesabına gider.'
  $bos = @{ disk = '1'; drive = '2' }["$simdiki"]
  do {
    $cevap = (Read-Host $(if ($bos) { "1 veya 2 yaz, Enter'a bas (şimdiki $bos, değişmeyecekse boş bırak)" } else { "1 veya 2 yaz, Enter'a bas" })).Trim()
    if (-not $cevap) { $cevap = $bos }
  } until ($cevap -in '1', '2')
  $Sohbet = if ($cevap -eq '2') { 'Drive' } else { 'Disk' }
  Write-Host ''
}
$eksik = @(Eksikler)
if ($eksik) {
  Write-Host 'İndirilip kurulacaklar:'
  $eksik | ForEach-Object { Write-Host ('  {0,-38}{1,6:N2} GB' -f $_[0], $_[1]) }
} else { Write-Host 'Gereken her şey kurulu, indirme yok.' }
if (-not $YerelYok) {
  Write-Host $(if ($sigar) { "Yerel modeller ekran kartına göre seçildi: $($kart.Ad), $($kart.GB) GB." }
    else { 'Yerel modeller atlanıyor: en az 4 GB belleği olan NVIDIA veya AMD ekran kartı bulunamadı. Restoran onlarsız da çalışır.' })
}
$secenek = [ordered]@{}
if (-not $Telefon -and -not (Test-Path $tailscale)) { $secenek['Telefon'] = 'Telefondan da kullanacağım (Tailscale, 0,2 GB, ücretsiz hesap ister)' }
if (-not $GPT -and -not (ChatGptVar)) { $secenek['GPT'] = 'ChatGPT Plus, Pro veya Team aboneliğim var, GPT de gelsin (1,9 GB)' }
if (-not $Antigravity -and -not (AgyBul)) { $secenek['Antigravity'] = 'Google AI Pro veya Ultra aboneliğim var, Antigravity de gelsin (0,3 GB)' }
if (-not $YerelYok -and ($eksik | Where-Object { $_[0] -match 'yerel' })) { $secenek['YerelYok'] = 'Ücretsiz yerel modeller KURULMASIN' }
if ($secenek.Count -and -not $Evet) {
  Write-Host "`nSeçmeli olanlar:"
  $n = 0; foreach ($s in $secenek.GetEnumerator()) { $n++; Write-Host "  $n  $($s.Value)$(if ($Liste) { "  [-$($s.Key)]" })" }
}
if ($Liste) { exit 0 }
if (-not $Evet) {
  if ($eksik -or $secenek.Count) {
    if ([Console]::IsInputRedirected) { Dur 'Burada soru soramıyorum. Önce -Liste ile göster, kullanıcı onaylayınca -Evet ile başlat.' }
    Write-Host "`nEnter'a basınca programlar resmî kaynaklarından indirilir ve lisans sözleşmelerini kabul etmiş olursun."
    Write-Host 'Vazgeçmek için bu pencereyi kapat.'
    $cevap = Read-Host $(if ($secenek.Count) { 'İstediklerinin numarasını yaz (ör. 1 2) ya da boş bırak, Enter''a bas' } else { 'Başlamak için Enter''a bas' })
    $n = 0; foreach ($s in @($secenek.Keys)) { $n++; if ($cevap -match "\b$n\b") { Set-Variable $s $true } }
    $eksik = @(Eksikler)
  }
  GunlukAc
}
Yaz "Restoran klasörü: $hedef"
$gerek = ($eksik | ForEach-Object { $_[1] } | Measure-Object -Sum).Sum * 1.5 + 2
if ((New-Object IO.DriveInfo $env:SystemDrive).AvailableFreeSpace / 1GB -lt $gerek) { Dur ('{0} sürücüsünde en az {1:N0} GB boş yer gerekir.' -f $env:SystemDrive, $gerek) }

# --- Dosyalar -----------------------------------------------------------------
Get-ChildItem -LiteralPath $kaynak -File -Force | Unblock-File
if ($tasi) {
  if (RestoranAcik) {
    Yaz 'Restoran açık. Penceresini kapat, bekliyorum...' 'Yellow'
    if (-not (Bekle { -not (RestoranAcik) })) { Dur 'Restoran açık kaldı. Penceresini kapatıp yeniden dene.' }
  }
  Get-ChildItem -LiteralPath $kaynak -Force | Where-Object Name -NE '.git' | Copy-Item -Destination $hedef -Recurse -Force
}

# --- Gerekenler ---------------------------------------------------------------
if (-not $edge) { WingetKur 'Microsoft Edge' 'Microsoft.Edge' }
if (-not $python) {
  WingetKur 'Python' 'Python.Python.3.13' 'winget' '--scope' 'user'
  if (-not ($python = PythonBul)) { Dur 'Python kurulamadı. İnternetini kontrol edip yeniden dene.' }
}
Yaz "Python: $python"
if (-not $claude) {
  ResmiKur 'Claude Code' 'https://claude.ai/install.ps1'
  if (-not ($claude = ClaudeBul)) { Dur 'Claude Code kurulamadı. İnternetini kontrol edip yeniden dene.' }
}
if ("$(Oku $claude --help)" -notmatch '--restricted') { Yaz 'Claude Code güncelleniyor...'; & $claude update | Out-Host }
if (-not (HesapHazir 'opus')) {
  if ($durum -notmatch 'oturumu kapalı') { Yaz $durum }
  Yaz 'Claude giriş penceresi açıldı. Tarayıcıda ücretli aboneliğin (Pro, Max, Ultra veya Team) olan hesapla gir, kurulum kendisi sürer.' 'Yellow'
  Start-Process $claude -ArgumentList 'auth', 'login'
  if (-not (Bekle { HesapHazir 'opus' })) { Dur "Claude hesabı hazır değil. $durum Kur.cmd'yi yeniden açınca kurulum kaldığı yerden sürer." }
}
Yaz $durum

# --- Seçmeli hesaplar, kullanıcı başındayken ----------------------------------
if ($Sohbet -eq 'Disk') { Yaz "$(Restoran sohbet-yeri disk)" }
if ($Sohbet -eq 'Drive') {
  Dene 'Google Drive' {
    if (-not (DriveHazir)) {
      if (-not (DriveBul)) { Yaz 'Windows izin sorarsa Evet de.' 'Yellow'; WingetKur 'Google Drive' 'Google.GoogleDrive' }
      if (-not ($drive = DriveBul)) { throw 'Google Drive kurulamadı. Sohbetler şimdilik yalnızca bu bilgisayarda.' }
      Yaz 'Google Drive açıldı. Google hesabınla gir, kurulum kendisi sürer. Pencere görünmüyorsa saatin yanındaki Drive simgesine tıkla.' 'Yellow'
      Start-Process $drive
      if (-not (Bekle { DriveHazir })) { throw 'Google Drive hesabına girilmedi. Sohbetler şimdilik yalnızca bu bilgisayarda, girince kendiliğinden Drive''a da yazılır.' }
    }
    Yaz "$(Restoran sohbet-yeri drive)"
  }
}
if ($GPT) {
  Dene 'GPT' {
    if (-not (ChatGptVar)) { WingetKur 'ChatGPT uygulaması' '9PLM9XGG6VKS' 'msstore' }
    if (-not (ChatGptVar)) { throw 'ChatGPT uygulaması kurulamadı.' }
    if (-not (HesapHazir 'gpt')) {
      Yaz 'ChatGPT uygulaması açıldı. Abonelik hesabınla gir ve içindeki Codex''e bir kez "merhaba" yaz, kurulum kendisi sürer.' 'Yellow'
      Start-Process 'shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App'
      HesapBekle 'gpt'
    }
    Yaz $durum
  }
}
if ($Antigravity) {
  Dene 'Antigravity' {
    if (-not (AgyBul)) { ResmiKur 'Antigravity' 'https://antigravity.google/cli/install.ps1' }
    if (-not ($agy = AgyBul)) { throw 'Antigravity kurulamadı.' }
    if (-not (HesapHazir 'antigravity')) {
      Yaz 'Antigravity giriş penceresi açıldı. Tarayıcıda Google hesabınla gir, kurulum kendisi sürer.' 'Yellow'
      Start-Process $agy -ArgumentList 'login'
      HesapBekle 'antigravity'
    }
    Yaz $durum
  }
}
if ($Telefon) {
  Dene 'Telefon' {
    $yeni = -not (Test-Path $tailscale)
    if ($yeni) { Yaz 'Windows izin sorarsa Evet de.' 'Yellow'; WingetKur 'Tailscale' 'Tailscale.Tailscale' }
    if (-not (Test-Path $tailscale)) { throw 'Tailscale kurulamadı.' }
    if ((TsDurum).BackendState -ne 'Running') {
      Yaz 'Tailscale giriş sayfası açılıyor. Tarayıcıda hesabınla gir, kurulum kendisi sürer.' 'Yellow'
      # Bilgisayarın adı internet adresinde herkese görünür; yeni kurulumda kişisel ad yerine "restoran" yazılır.
      Start-Process $tailscale -ArgumentList (@('up', '--timeout=15m') + @(if ($yeni) { '--hostname=restoran' })) -WindowStyle Hidden
      $script:acilan = ''
      if (-not (Bekle {
        $d = TsDurum
        if ($d.AuthURL -and $d.AuthURL -ne $script:acilan) { $script:acilan = $d.AuthURL; Start-Process $d.AuthURL }
        $d.BackendState -eq 'Running'
      })) { throw 'Tailscale hesabına girilmedi.' }
    }
    Yaz 'Telefon: Tailscale bağlı. Restoran penceresinde Telefonu bağla, sonra İnternete aç düğmesine bas; çıkan karekodu telefonun kamerasıyla okut.'
  }
}

# --- Restoran -----------------------------------------------------------------
if (-not (GraphifyVar)) {
  Dene 'graphify' {
    Yaz 'graphify kuruluyor...'
    & $python -m pip install --quiet --disable-pip-version-check graphifyy==0.9.129 | Out-Host
    if (-not (GraphifyVar)) { throw 'graphify kurulamadı.' }
  }
}
if ($tasi) {
  Dene 'Testler' {
    Yaz 'Restoranın kendi testleri çalışıyor, yarım dakika kadar...'
    foreach ($t in @($hedef, '-m', 'unittest', '-b', 'test_chefs'), @("$hedef\restoran", '-m', 'unittest', '-b')) {
      $yer, $arg = $t
      if ((Start-Process $python -ArgumentList $arg -WorkingDirectory $yer -WindowStyle Hidden -Wait -PassThru).ExitCode) { throw "$yer klasöründeki testler geçmedi. Restoran yine açılacak; sorun çıkarsa bunu yapay zekâna göster." }
    }
    Yaz 'Testler geçti.'
  }
}
Restoran kurulum | Where-Object { $_ -match 'Kapattım' } | ForEach-Object { Yaz $_ 'Yellow' }
foreach ($d in 'OLLAMA_CONTEXT_LENGTH', 'OLLAMA_NO_CLOUD') { [Environment]::SetEnvironmentVariable($d, [Environment]::GetEnvironmentVariable($d, 'User')) }
Kisayol $masa 'Junior AI Restaurant.lnk' ($python -replace 'python\.exe$', 'pythonw.exe') 'salon.py' "$hedef\restoran"
if (-not (RestoranAcik)) {
  Start-Process explorer.exe -ArgumentList "`"$masa\Junior AI Restaurant.lnk`""
  if (-not (Bekle { RestoranAcik } 1)) { Dur 'Restoran açılmadı. restoran klasöründe "python sunucu.py" çalıştırıp hatayı oku.' }
}
Yaz 'Restoran açıldı. Bundan sonra masaüstündeki Junior AI Restaurant simgesiyle açılır.' 'Green'

# --- Yerel modeller, en uzunu; restoran bu sırada kullanılabilir ---------------
if (-not $YerelYok -and $sigar) {
  Dene 'Yerel modeller' {
    if (-not $ollama) {
      WingetKur 'Ollama' 'Ollama.Ollama'
      if (-not ($ollama = OllamaBul)) { throw 'Ollama kurulamadı.' }
    }
    if (-not (OllamaAcik)) {
      Start-Process (Join-Path (Split-Path $ollama) 'ollama app.exe')
      if (-not (Bekle { OllamaAcik } 2)) { throw 'Ollama açılmadı.' }
    }
    foreach ($m in $modeller | Where-Object { -not (ModelVar $_) }) {
      Yaz "$m indiriliyor ($($boy[$m]) GB)..."
      foreach ($i in 1..3) { & $ollama pull $m; if (-not $LASTEXITCODE) { break } }  # Kopan indirme kaldığı yerden sürer.
      if (-not (ModelVar $m)) { throw "$m indirilemedi." }
    }
  }
}

Yaz "`nEkip:"
Restoran kontrol | ForEach-Object { Yaz "  $_" }
Yaz 'Claude hesabının ayarlarında "ek kullanım" (extra usage) kapalı olsun; bunu program göremez.'
if ($atlanan) { Yaz "BİTTİ, ama şunlar olmadı: $($atlanan -join ', '). Restoran onlarsız çalışır. Kur.cmd'yi yeniden açarsan yalnızca eksikleri dener." 'Yellow' }
else { Yaz 'BİTTİ. Restoran penceresinde "Merhaba" yazarak başla. Yeni üye görünmüyorsa Ayarlar''ı aç.' 'Green' }
