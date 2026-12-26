<#
Junior AI Restaurant installer. People double-click Install.cmd, AI assistants follow the last section of README.md.
Running it again is safe: it skips what is already installed and continues with what is missing.

  -List          Shows what would be installed and changes nothing.
  -Yes           Installs in its own window without asking. Only after the user has approved the list.
  -Language en   Language of the app: en tr de fr es pt-BR it nl pl ru uk ar hi id vi ja ko zh-Hans
  -Chats Disk    Chats stay on this computer only.
  -Chats Drive   Chats are also written to Google Drive; installs the Google Drive app if it is missing.
  -Phone         Also installs Tailscale, for using the restaurant from a phone.
  -GPT           Also installs the ChatGPT app (needs a ChatGPT Plus, Pro or Team subscription).
  -Antigravity   Also installs Antigravity (needs a Google AI Pro or Ultra subscription).
  -NoLocal       Leaves out the local models.

Everything is written to install.log. Setup is over when the last line starts with DONE or STOPPED (BİTTİ or DURDU in Turkish).
The installer itself speaks English and Turkish.
#>
param([switch]$List, [switch]$Yes, [string]$Language, [ValidateSet('Disk', 'Drive')][string]$Chats, [switch]$Phone, [switch]$GPT, [switch]$Antigravity, [switch]$NoLocal, [switch]$Window)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
# Like the restaurant itself, setup uses the default Claude account of this user, not the one of a calling session.
foreach ($v in @([Environment]::GetEnvironmentVariables().Keys) -match '^(CLAUDE|ANTHROPIC_)') { [Environment]::SetEnvironmentVariable($v, $null) }

# --- Helpers ------------------------------------------------------------------
function T($english, $turkish) { if ($script:Language -eq 'tr') { $turkish } else { $english } }
function Say($text, $color = 'Gray') {
  Write-Host $text -ForegroundColor $color
  if (Test-Path -LiteralPath $log) { Add-Content -LiteralPath $log -Value $text -Encoding UTF8 }
}
function Stop-Setup($reason) { Say "$(T 'STOPPED' 'DURDU'): $reason" 'Red'; exit 1 }
trap { Stop-Setup $_.Exception.Message }
function Invoke-Step($name, [scriptblock]$step) {  # An optional step that fails doesn't stop the setup.
  try { & $step } catch { Say "$(T 'SKIPPED' 'ATLANDI'): $($_.Exception.Message)" 'Yellow'; $script:skipped += $name }
}
function Wait-For([scriptblock]$ready, $minutes = 15) {
  $end = (Get-Date).AddMinutes($minutes)
  while (-not (& $ready)) { if ((Get-Date) -gt $end) { return $false }; Start-Sleep 2 }
  $true
}
function Read-Output($program) {  # Only what the program prints; a warning on stderr must not stop the setup.
  $ErrorActionPreference = 'Continue'
  & $program @args 2>$null
}
function Install-Winget($name, $id, $from = 'winget') {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    throw (T 'winget is missing. Install "App Installer" from the Microsoft Store, then open Install.cmd again.' 'winget yok. Microsoft Store''dan "Uygulama Yükleyicisi"ni (App Installer) kur, sonra Install.cmd''yi yeniden aç.')
  }
  Say (T "Installing $name..." "$name kuruluyor...")
  winget install --id $id -e --source $from --silent --accept-source-agreements --accept-package-agreements @args | Out-Host
}
function Install-Official($name, $address) {  # The publisher's own installer. It calls "exit", so it runs in a process of its own.
  Say (T "Installing $name..." "$name kuruluyor...")
  powershell -NoProfile -ExecutionPolicy Bypass -Command "`$ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'; irm $address | iex" | Out-Host
}
function New-Link($folder, $name, $program, $arguments, $start) {  # WScript.Shell can fail to save when the path has letters like ğ or ş.
  [IO.File]::WriteAllBytes("$folder\$name", [byte[]]@())
  $link = (New-Object -ComObject Shell.Application).NameSpace([string]$folder).ParseName($name).GetLink
  $link.Path = $program; $link.Arguments = $arguments; $link.WorkingDirectory = $start; $link.Save()
}

function Find-Python {
  $paths = @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object Source) +
    @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe",
      "$env:LOCALAPPDATA\Python\pythoncore-3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName)
  foreach ($p in $paths | Where-Object { $_ -like '*\python.exe' -and $_ -notlike '*\WindowsApps\*' } | Select-Object -Unique) {
    if ((Test-Path -LiteralPath ($p -replace 'python\.exe$', 'pythonw.exe')) -and
        (Read-Output $p -c 'import sys, sqlite3, ssl; print((3, 11, 5) <= sys.version_info[:3] < (3, 15) and sys.maxsize > 2**32)') -eq 'True') { return $p }
  }
}
function Find-Program($name, $place) {
  @(Get-Command $name -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object Source) + $place |
    Where-Object { $_ -match '\.(exe|cmd)$' -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
}
function Find-Claude { Find-Program 'claude' "$env:USERPROFILE\.local\bin\claude.exe" }
function Find-Agy { Find-Program 'agy' "$env:LOCALAPPDATA\agy\bin\agy.exe" }
function Find-Ollama { Find-Program 'ollama' "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
function Find-Drive { Get-ChildItem "$env:ProgramFiles\Google\Drive File Stream\*\GoogleDriveFS.exe" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1 -ExpandProperty FullName }
function Test-ChatGpt { [bool](Get-AppxPackage OpenAI.Codex) }
function Test-Graphify { $python -and (Read-Output $python -c 'import importlib.util as i; print(bool(i.find_spec(''graphify'')))') -eq 'True' }
function Test-Model($m) { Test-Path ("$modelRoot\" + $m.Replace(':', '\')) }
function Test-Ollama { try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $true } catch { $false } }
function Get-Card {  # The usual Windows query is wrong above 4 GB of memory, the driver's own record is right.
  $present = @(Get-CimInstance Win32_VideoController | ForEach-Object Name)
  Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue |
    Where-Object PSChildName -Match '^\d{4}$' | ForEach-Object { Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue } |
    Where-Object { $_.DriverDesc -match 'NVIDIA|AMD|Radeon' -and $present -contains $_.DriverDesc } | ForEach-Object {
      $b = $_.'HardwareInformation.qwMemorySize'; if ($b -is [byte[]]) { $b = [BitConverter]::ToInt64($b, 0) }
      [pscustomobject]@{ Name = $_.DriverDesc; GB = [int][math]::Round($b / 1GB) }
    } | Sort-Object GB -Descending | Select-Object -First 1
}
function Get-Tailscale { try { (Read-Output $tailscale status --json) -join "`n" | ConvertFrom-Json } catch { $null } }
function Test-Restaurant {
  [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    Where-Object { (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).Name -like 'python*' })
}
function Invoke-Restaurant {  # The restaurant's own command line.
  $ErrorActionPreference = 'Continue'
  Push-Location -LiteralPath "$target\restoran"
  & $python restoran.py @args 2>&1 | ForEach-Object { "$_" }
  Pop-Location
}
function Test-Drive { Invoke-Restaurant chats drive | Out-Null; -not $LASTEXITCODE }  # Also saves the choice.
function Test-Account($member) {  # Sends no question. Turns GPT and Antigravity on or off in the app to match the result.
  $script:status = (Invoke-Restaurant setup $member) -join "`n"
  $script:hopeless = $LASTEXITCODE -eq 2  # Signing in won't fix it: no subscription, wrong signature, a setting or another account.
  -not $LASTEXITCODE
}
function Wait-Account($member) {
  if (-not (Wait-For { (Test-Account $member) -or $script:hopeless }) -or $script:hopeless) { throw $script:status }
}

# --- What is here, what is missing ----------------------------------------------
$source = $PSScriptRoot
$target = "$env:USERPROFILE\Junior-AI-Restaurant"
if (Test-Path -LiteralPath "$source\restoran\salon.json") { $target = $source }  # Already in use from here.
$copy = $source -ne $target
$desktop = [Environment]::GetFolderPath('Desktop')
$log = "$target\install.log"
$tailscale = "$env:ProgramFiles\Tailscale\tailscale.exe"
$modelRoot = "$(if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { "$env:USERPROFILE\.ollama\models" })\manifests\registry.ollama.ai\library"
$port = [int](Select-String -LiteralPath "$source\restoran\sunucu.py" -Pattern '^KAPI, DIS_KAPI = (\d+)').Matches[0].Groups[1].Value
$skipped = @()
$languages = [ordered]@{}
foreach ($m in [regex]::Matches((Get-Content -LiteralPath "$source\restoran\dil.py" -Raw -Encoding UTF8), '"([a-z]{2}(?:-\w+)?)": \("([^"]+)", "([^"]+)"\)')) {
  $own = $m.Groups[3].Value -replace ' \(.*'  # The console font has no Arabic, Indian or East Asian letters.
  $languages[$m.Groups[1].Value] = $m.Groups[2].Value + $(if ($own -ne $m.Groups[2].Value -and $own -notmatch '[\u0590-\u0DFF\u2E80-\uFFFF]') { " ($own)" })
}
$settings = "$target\restoran\ayar.json"
$saved = if (Test-Path -LiteralPath $settings) { Get-Content -LiteralPath $settings -Raw -Encoding UTF8 | ConvertFrom-Json }
# A copy from before the languages were added is Turkish, a new one starts in English.
$currentLanguage = if ("$($saved.dil)" -and $languages.Contains("$($saved.dil)")) { $saved.dil } elseif ($saved -or (Test-Path -LiteralPath "$target\restoran\salon.json")) { 'tr' } else { 'en' }
$askLanguage = -not $Language
if ($askLanguage) { $Language = $currentLanguage }
if (-not $languages.Contains($Language)) { $Language, $wrong = 'en', $Language; Stop-Setup "Unknown language '$wrong'. Use one of: $(@($languages.Keys) -join ', ')" }
$Language = @($languages.Keys | Where-Object { $_ -eq $Language })[0]  # pt-br -> pt-BR
$Language = @($languages.Keys | Where-Object { $_ -eq $Language })[0]  # pt-br -> pt-BR
$Language = @($languages.Keys | Where-Object { $_ -eq $Language })[0]  # pt-br -> pt-BR

$build = [Environment]::OSVersion.Version.Build
if ($build -lt 17763 -or -not [Environment]::Is64BitOperatingSystem) { Stop-Setup (T 'Windows 10 (1809 or later, 64-bit) or Windows 11 is required.' 'Windows 10 (1809 veya sonrası, 64 bit) ya da Windows 11 gerekir.') }
if ($copy -and (Test-Path -LiteralPath "$target\.git")) { Stop-Setup (T "$target is a git repository, it will not be overwritten." "$target bir git deposu, üstüne yazmam.") }

if ($Yes -and -not $Window) {  # Opened by Explorer, so that the caller's environment, time limit or closing doesn't touch the setup.
  if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log }
  Unblock-File -LiteralPath "$source\Install.cmd"
  $a = "-Yes -Window -Language $Language" + $(foreach ($s in 'Phone', 'GPT', 'Antigravity', 'NoLocal') { if ((Get-Variable $s).Value) { " -$s" } }) + $(if ($Chats) { " -Chats $Chats" })
  New-Link $source 'install.lnk' "$source\Install.cmd" $a $source
  Start-Process explorer.exe -ArgumentList "`"$source\install.lnk`""
  if (-not (Wait-For { Test-Path -LiteralPath $log } 1)) { Stop-Setup (T 'The setup window could not be opened. Ask the user to double-click Install.cmd.' 'Kurulum penceresi açılamadı. Kullanıcı Install.cmd dosyasına çift tıklasın.') }
  Remove-Item -LiteralPath "$source\install.lnk"
  Write-Host "$(T 'Setup is running in its own window. Watch it; it is over when the last line starts with DONE or STOPPED:' 'Kurulum kendi penceresinde sürüyor. İzle, son satır BİTTİ veya DURDU ile başlayınca bitmiştir:')`n  Get-Content '$log' -Encoding UTF8 -Tail 15"
  exit 0
}
function Open-Log {
  New-Item -ItemType Directory -Force $target | Out-Null
  Set-Content -LiteralPath $log -Value "$(T 'Setup' 'Kurulum') $(Get-Date -Format 'yyyy-MM-dd HH:mm')" -Encoding UTF8
}
function Stop-IfNoConsole { if ([Console]::IsInputRedirected) { Stop-Setup (T 'No questions can be asked here. Show the user the output of -List first, then start with -Yes once they approve.' 'Burada soru soramıyorum. Önce -List ile göster, kullanıcı onaylayınca -Yes ile başlat.') } }
if ($Window) { Open-Log }

Write-Host "`nJunior AI Restaurant`n" -ForegroundColor Cyan
if ($askLanguage -and -not $List -and -not $Yes) {
  Stop-IfNoConsole
  Write-Host 'Language of the app / Uygulamanın dili'
  $codes = @($languages.Keys); $rows = [int][math]::Ceiling($codes.Count / 2)
  foreach ($i in 0..($rows - 1)) {
    Write-Host ((@($i, ($i + $rows)) | Where-Object { $_ -lt $codes.Count } | ForEach-Object { '{0,4}  {1,-34}' -f ($_ + 1), $languages[$codes[$_]] }) -join '').TrimEnd()
  }
  do {
    $answer = (Read-Host "Number / Numara (Enter = $($languages[$currentLanguage]))").Trim()
    if (-not $answer) { $answer = [array]::IndexOf($codes, $currentLanguage) + 1 }
  } until ($answer -match '^\d{1,2}$' -and [int]$answer -ge 1 -and [int]$answer -le $codes.Count)
  $Language = $codes[[int]$answer - 1]
  Write-Host ''
}
$env:RESTORAN_DIL = T 'en' 'tr'  # What the restaurant's own commands print in this window. The choice itself is saved further down.

$python = Find-Python; $claude = Find-Claude; $ollama = Find-Ollama; $card = Get-Card
$edge = [bool](@(${env:ProgramFiles(x86)}, $env:ProgramFiles) | Where-Object { Test-Path "$_\Microsoft\Edge\Application\msedge.exe" })
$size = [ordered]@{ 'qwen3.5:4b' = 3.3; 'gemma3:4b' = 3.4; 'qwen3:8b' = 5.2 }
$count = if ($card.GB -ge 8) { 3 } elseif ($card.GB -ge 6) { 2 } elseif ($card.GB -ge 4) { 1 } else { 0 }
if ($build -lt 19045) { $count = 0 }  # Ollama needs Windows 10 22H2.
$models = @(@($size.Keys) | Select-Object -First $count)
$localMissing = $count -and (-not $ollama -or @($models | Where-Object { -not (Test-Model $_) }).Count)

function Get-Missing {
  if (-not $edge) { , @((T 'Microsoft Edge, the restaurant''s window' 'Microsoft Edge, restoranın penceresi'), 0.2) }
  if (-not $python) { , @('Python 3.13', 0.03) }
  if (-not $claude) { , @((T 'Claude Code, the head chef' 'Claude Code, baş şef'), 0.33) }
  if (-not (Test-Graphify)) { , @((T 'graphify, code map' 'graphify, kod haritası'), 0.03) }
  if (-not $NoLocal -and $count) {
    if (-not $ollama) { , @((T 'Ollama, runs the local models' 'Ollama, yerel modelleri çalıştırır'), 2.1) }
    foreach ($m in $models) { if (-not (Test-Model $m)) { , @("$m, $(T 'free local member' 'ücretsiz yerel üye')", $size[$m]) } }
  }
  if ($Chats -eq 'Drive' -and -not (Find-Drive)) { , @((T 'Google Drive, keeps your chats' 'Google Drive, sohbetleri saklama'), 0.28) }
  if ($Phone -and -not (Test-Path $tailscale)) { , @((T 'Tailscale, use from your phone' 'Tailscale, telefondan kullanma'), 0.17) }
  if ($GPT -and -not (Test-ChatGpt)) { , @((T 'ChatGPT app, the GPT members' 'ChatGPT uygulaması, GPT üyeleri'), 1.9) }
  if ($Antigravity -and -not (Find-Agy)) { , @((T 'Antigravity, the Google members' 'Antigravity, Google üyeleri'), 0.34) }
}

if ($List) {
  Write-Host (T 'Ask the user:' 'Kullanıcıya sor:')
  Write-Host "  [-Language $Language]  $(T 'Language of the app. Others:' 'Uygulamanın dili. Ötekiler:') $(@($languages.Keys | Where-Object { $_ -ne $Language }) -join ' ')"
  Write-Host "  [-Chats Disk]   $(T 'Chats stay on this computer only' 'Sohbetler yalnızca bu bilgisayarda')"
  Write-Host "  [-Chats Drive]  $(T 'Chats are also written to Google Drive (installs the 0.28 GB Drive app if it is missing)' 'Sohbetler Google Drive''a da yazılır (0,28 GB''lık Drive uygulaması yoksa kurulur)')`n"
} elseif (-not $Yes -and -not $Chats) {
  Stop-IfNoConsole
  Write-Host (T 'Where should your chats be kept?' 'Sohbetlerin nerede saklansın?')
  Write-Host (T '  1  On my disk: only on this computer. If the computer breaks, the chats are gone too.' '  1  Kendi diskimde: yalnızca bu bilgisayarda durur. Bilgisayar bozulursa sohbetler de gider.')
  Write-Host (T '  2  On Google Drive: the chats on this computer are also written to your Drive and come back on a new computer.' '  2  Google Drive''da: bu bilgisayardaki sohbetler Drive''ına da yazılır, yeni bilgisayarda geri gelir.')
  Write-Host (T '     Everything you write in a chat, including a password if you type one, goes to your Google account.' '     Sohbete yazdığın her şey, şifre yazdıysan o da Google hesabına gider.')
  $now = @{ disk = '1'; drive = '2' }["$($saved.sohbet_yeri)"]
  do {
    $answer = (Read-Host $(if ($now) { T "Type 1 or 2 and press Enter (now $now, leave empty to keep it)" "1 veya 2 yaz, Enter'a bas (şimdiki $now, değişmeyecekse boş bırak)" } else { T 'Type 1 or 2 and press Enter' '1 veya 2 yaz, Enter''a bas' })).Trim()
    if (-not $answer) { $answer = $now }
  } until ($answer -in '1', '2')
  $Chats = if ($answer -eq '2') { 'Drive' } else { 'Disk' }
  Write-Host ''
}
$missing = @(Get-Missing)
if ($missing) {
  Write-Host (T 'Will be downloaded and installed:' 'İndirilip kurulacaklar:')
  $missing | ForEach-Object { Write-Host ('  {0,-42}{1,6:N2} GB' -f $_[0], $_[1]) }
} else { Write-Host (T 'Everything needed is already installed, nothing to download.' 'Gereken her şey kurulu, indirme yok.') }
if (-not $NoLocal) {
  Write-Host $(if ($count) { T "Local models were picked for your graphics card: $($card.Name), $($card.GB) GB." "Yerel modeller ekran kartına göre seçildi: $($card.Name), $($card.GB) GB." }
    else { T 'Local models are left out: no NVIDIA or AMD graphics card with at least 4 GB of memory was found. The restaurant works without them.' 'Yerel modeller atlanıyor: en az 4 GB belleği olan NVIDIA veya AMD ekran kartı bulunamadı. Restoran onlarsız da çalışır.' })
}
$options = [ordered]@{}
if (-not $Phone -and -not (Test-Path $tailscale)) { $options['Phone'] = T 'I will also use it from my phone (Tailscale, 0.2 GB, needs a free account)' 'Telefondan da kullanacağım (Tailscale, 0,2 GB, ücretsiz hesap ister)' }
if (-not $GPT -and -not (Test-ChatGpt)) { $options['GPT'] = T 'I have ChatGPT Plus, Pro or Team, add GPT (1.9 GB)' 'ChatGPT Plus, Pro veya Team aboneliğim var, GPT de gelsin (1,9 GB)' }
if (-not $Antigravity -and -not (Find-Agy)) { $options['Antigravity'] = T 'I have Google AI Pro or Ultra, add Antigravity (0.3 GB)' 'Google AI Pro veya Ultra aboneliğim var, Antigravity de gelsin (0,3 GB)' }
if (-not $NoLocal -and $localMissing) { $options['NoLocal'] = T 'Do NOT install the free local models' 'Ücretsiz yerel modeller KURULMASIN' }
if ($options.Count -and -not $Yes) {
  Write-Host "`n$(T 'Optional:' 'Seçmeli olanlar:')"
  $n = 0; foreach ($o in $options.GetEnumerator()) { $n++; Write-Host "  $n  $($o.Value)$(if ($List) { "  [-$($o.Key)]" })" }
}
if ($List) { exit 0 }
if (-not $Yes) {
  if ($missing -or $options.Count) {
    Stop-IfNoConsole
    Write-Host "`n$(T 'Pressing Enter downloads the programs from their publishers and accepts their license terms.' 'Enter''a basınca programlar resmî kaynaklarından indirilir ve lisans sözleşmelerini kabul etmiş olursun.')"
    Write-Host (T 'To cancel, close this window.' 'Vazgeçmek için bu pencereyi kapat.')
    $answer = Read-Host $(if ($options.Count) { T 'Type the numbers you want (e.g. 1 2) or leave it empty, then press Enter' 'İstediklerinin numarasını yaz (ör. 1 2) ya da boş bırak, Enter''a bas' } else { T 'Press Enter to start' 'Başlamak için Enter''a bas' })
    $n = 0; foreach ($o in @($options.Keys)) { $n++; if ($answer -match "\b$n\b") { Set-Variable $o $true } }
    $missing = @(Get-Missing)
  }
  Open-Log
}
Say (T "Restaurant folder: $target" "Restoran klasörü: $target")
$needed = ($missing | ForEach-Object { $_[1] } | Measure-Object -Sum).Sum * 1.5 + 2
if ((New-Object IO.DriveInfo $env:SystemDrive).AvailableFreeSpace / 1GB -lt $needed) { Stop-Setup ((T 'At least {1:N0} GB of free space is needed on drive {0}.' '{0} sürücüsünde en az {1:N0} GB boş yer gerekir.') -f $env:SystemDrive, $needed) }

# --- Files --------------------------------------------------------------------
Get-ChildItem -LiteralPath $source -File -Force | Unblock-File
if ($copy) {
  if (Test-Restaurant) {
    Say (T 'The restaurant is open. Close its window, setup is waiting...' 'Restoran açık. Penceresini kapat, bekliyorum...') 'Yellow'
    if (-not (Wait-For { -not (Test-Restaurant) })) { Stop-Setup (T 'The restaurant is still open. Close its window and try again.' 'Restoran açık kaldı. Penceresini kapatıp yeniden dene.') }
  }
  Get-ChildItem -LiteralPath $source -Force | Where-Object Name -NE '.git' | Copy-Item -Destination $target -Recurse -Force
}

# --- Requirements ---------------------------------------------------------------
if (-not $edge) { Install-Winget 'Microsoft Edge' 'Microsoft.Edge' }
if (-not $python) {
  Install-Winget 'Python' 'Python.Python.3.13' 'winget' '--scope' 'user'
  if (-not ($python = Find-Python)) { Stop-Setup (T 'Python could not be installed. Check your internet connection and try again.' 'Python kurulamadı. İnternetini kontrol edip yeniden dene.') }
}
Say "Python: $python"
Invoke-Restaurant language $Language | Out-Null
if (-not $claude) {
  Install-Official 'Claude Code' 'https://claude.ai/install.ps1'
  if (-not ($claude = Find-Claude)) { Stop-Setup (T 'Claude Code could not be installed. Check your internet connection and try again.' 'Claude Code kurulamadı. İnternetini kontrol edip yeniden dene.') }
}
if ("$(Read-Output $claude --help)" -notmatch '--restricted') { Say (T 'Updating Claude Code...' 'Claude Code güncelleniyor...'); & $claude update | Out-Host }
if (-not (Test-Account 'opus')) {
  Say $status
  Say (T 'The Claude sign-in window is open. In the browser, sign in with the account that has your paid plan (Pro, Max, Ultra or Team). Setup continues by itself.' 'Claude giriş penceresi açıldı. Tarayıcıda ücretli aboneliğin (Pro, Max, Ultra veya Team) olan hesapla gir, kurulum kendisi sürer.') 'Yellow'
  Start-Process $claude -ArgumentList 'auth', 'login'
  if (-not (Wait-For { Test-Account 'opus' })) { Stop-Setup "$(T 'The Claude account is not ready.' 'Claude hesabı hazır değil.') $status $(T 'Open Install.cmd again to continue from here.' 'Install.cmd''yi yeniden açınca kurulum kaldığı yerden sürer.')" }
}
Say $status

# --- Optional accounts, while the user is at the computer -------------------------
if ($Chats -eq 'Disk') { Say "$(Invoke-Restaurant chats disk)" }
if ($Chats -eq 'Drive') {
  Invoke-Step 'Google Drive' {
    if (-not (Test-Drive)) {
      if (-not (Find-Drive)) { Say (T 'If Windows asks for permission, choose Yes.' 'Windows izin sorarsa Evet de.') 'Yellow'; Install-Winget 'Google Drive' 'Google.GoogleDrive' }
      if (-not ($drive = Find-Drive)) { throw (T 'Google Drive could not be installed. For now chats are kept on this computer only.' 'Google Drive kurulamadı. Sohbetler şimdilik yalnızca bu bilgisayarda.') }
      Say (T 'Google Drive is open. Sign in with your Google account, setup continues by itself. If you see no window, click the Drive icon next to the clock.' 'Google Drive açıldı. Google hesabınla gir, kurulum kendisi sürer. Pencere görünmüyorsa saatin yanındaki Drive simgesine tıkla.') 'Yellow'
      Start-Process $drive
      if (-not (Wait-For { Test-Drive })) { throw (T 'Nobody signed in to Google Drive. For now chats are kept on this computer only; after you sign in they go to Drive by themselves.' 'Google Drive hesabına girilmedi. Sohbetler şimdilik yalnızca bu bilgisayarda, girince kendiliğinden Drive''a da yazılır.') }
    }
    Say "$(Invoke-Restaurant chats drive)"
  }
}
if ($GPT) {
  Invoke-Step 'GPT' {
    if (-not (Test-ChatGpt)) { Install-Winget (T 'the ChatGPT app' 'ChatGPT uygulaması') '9PLM9XGG6VKS' 'msstore' }
    if (-not (Test-ChatGpt)) { throw (T 'The ChatGPT app could not be installed.' 'ChatGPT uygulaması kurulamadı.') }
    if (-not (Test-Account 'gpt')) {
      Say (T 'The ChatGPT app is open. Sign in with the account that has your plan and say "hello" to Codex in it once. Setup continues by itself.' 'ChatGPT uygulaması açıldı. Abonelik hesabınla gir ve içindeki Codex''e bir kez "merhaba" yaz, kurulum kendisi sürer.') 'Yellow'
      Start-Process 'shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App'
      Wait-Account 'gpt'
    }
    Say $status
  }
}
if ($Antigravity) {
  Invoke-Step 'Antigravity' {
    if (-not (Find-Agy)) { Install-Official 'Antigravity' 'https://antigravity.google/cli/install.ps1' }
    if (-not ($agy = Find-Agy)) { throw (T 'Antigravity could not be installed.' 'Antigravity kurulamadı.') }
    if (-not (Test-Account 'antigravity')) {
      Say (T 'The Antigravity sign-in window is open. Sign in with your Google account in the browser, setup continues by itself.' 'Antigravity giriş penceresi açıldı. Tarayıcıda Google hesabınla gir, kurulum kendisi sürer.') 'Yellow'
      Start-Process $agy -ArgumentList 'login'
      Wait-Account 'antigravity'
    }
    Say $status
  }
}
if ($Phone) {
  Invoke-Step (T 'Phone' 'Telefon') {
    $new = -not (Test-Path $tailscale)
    if ($new) { Say (T 'If Windows asks for permission, choose Yes.' 'Windows izin sorarsa Evet de.') 'Yellow'; Install-Winget 'Tailscale' 'Tailscale.Tailscale' }
    if (-not (Test-Path $tailscale)) { throw (T 'Tailscale could not be installed.' 'Tailscale kurulamadı.') }
    if ((Get-Tailscale).BackendState -ne 'Running') {
      Say (T 'The Tailscale sign-in page is opening. Sign in with your account in the browser, setup continues by itself.' 'Tailscale giriş sayfası açılıyor. Tarayıcıda hesabınla gir, kurulum kendisi sürer.') 'Yellow'
      # The computer's name is visible to everyone in the internet address, so a new Tailscale gets a neutral one.
      Start-Process $tailscale -ArgumentList (@('up', '--timeout=15m') + @(if ($new) { '--hostname=restaurant' })) -WindowStyle Hidden
      $script:opened = ''
      if (-not (Wait-For {
        $s = Get-Tailscale
        if ($s.AuthURL -and $s.AuthURL -ne $script:opened) { $script:opened = $s.AuthURL; Start-Process $s.AuthURL }
        $s.BackendState -eq 'Running'
      })) { throw (T 'Nobody signed in to Tailscale.' 'Tailscale hesabına girilmedi.') }
    }
    Say (T 'Phone: Tailscale is connected. In the restaurant''s window press Connect a phone, then Open to the internet, and scan the QR code with your phone''s camera.' 'Telefon: Tailscale bağlı. Restoran penceresinde Telefonu bağla, sonra İnternete aç düğmesine bas; çıkan karekodu telefonun kamerasıyla okut.')
  }
}

# --- The restaurant -------------------------------------------------------------
if (-not (Test-Graphify)) {
  Invoke-Step 'graphify' {
    Say (T 'Installing graphify...' 'graphify kuruluyor...')
    & $python -m pip install --quiet --disable-pip-version-check graphifyy==0.9.129 | Out-Host
    if (-not (Test-Graphify)) { throw (T 'graphify could not be installed.' 'graphify kurulamadı.') }
  }
}
if ($copy) {
  Invoke-Step (T 'Tests' 'Testler') {
    Say (T 'Running the restaurant''s own tests, about a minute...' 'Restoranın kendi testleri çalışıyor, bir dakika kadar...')
    foreach ($t in @($target, '-m', 'unittest', '-b', 'test_chefs'), @("$target\restoran", '-m', 'unittest', '-b')) {
      $where, $a = $t
      if ((Start-Process $python -ArgumentList $a -WorkingDirectory $where -WindowStyle Hidden -Wait -PassThru).ExitCode) { throw (T "The tests in $where did not pass. The restaurant will still open; if something goes wrong, show this to your AI." "$where klasöründeki testler geçmedi. Restoran yine açılacak; sorun çıkarsa bunu yapay zekâna göster.") }
    }
    Say (T 'The tests passed.' 'Testler geçti.')
  }
}
Invoke-Restaurant setup | Where-Object { $_ -like '- *' } | ForEach-Object { Say $_ 'Yellow' }  # Members that were just turned off, and why.
foreach ($v in 'OLLAMA_CONTEXT_LENGTH', 'OLLAMA_NO_CLOUD') { [Environment]::SetEnvironmentVariable($v, [Environment]::GetEnvironmentVariable($v, 'User')) }
New-Link $desktop 'Junior AI Restaurant.lnk' ($python -replace 'python\.exe$', 'pythonw.exe') 'salon.py' "$target\restoran"
if (-not (Test-Restaurant)) {
  Start-Process explorer.exe -ArgumentList "`"$desktop\Junior AI Restaurant.lnk`""
  if (-not (Wait-For { Test-Restaurant } 1)) { Stop-Setup (T 'The restaurant did not open. Run "python sunucu.py" in the restoran folder and read the error.' 'Restoran açılmadı. restoran klasöründe "python sunucu.py" çalıştırıp hatayı oku.') }
}
Say (T 'The restaurant is open. From now on, open it with the Junior AI Restaurant icon on your desktop.' 'Restoran açıldı. Bundan sonra masaüstündeki Junior AI Restaurant simgesiyle açılır.') 'Green'

# --- Local models take longest; the restaurant can be used meanwhile ----------------
if (-not $NoLocal -and $count) {
  Invoke-Step (T 'Local models' 'Yerel modeller') {
    if (-not $ollama) {
      Install-Winget 'Ollama' 'Ollama.Ollama'
      if (-not ($ollama = Find-Ollama)) { throw (T 'Ollama could not be installed.' 'Ollama kurulamadı.') }
    }
    if (-not (Test-Ollama)) {
      Start-Process (Join-Path (Split-Path $ollama) 'ollama app.exe')
      if (-not (Wait-For { Test-Ollama } 2)) { throw (T 'Ollama did not open.' 'Ollama açılmadı.') }
    }
    foreach ($m in $models | Where-Object { -not (Test-Model $_) }) {
      Say (T "Downloading $m ($($size[$m]) GB)..." "$m indiriliyor ($($size[$m]) GB)...")
      foreach ($i in 1..3) { & $ollama pull $m; if (-not $LASTEXITCODE) { break } }  # An interrupted download continues where it stopped.
      if (-not (Test-Model $m)) { throw (T "$m could not be downloaded." "$m indirilemedi.") }
    }
  }
}

Say "`n$(T 'Team:' 'Ekip:')"
Invoke-Restaurant check | ForEach-Object { Say "  $_" }
Say (T 'Keep "extra usage" turned off in the settings of your Claude account; this program can''t see it.' 'Claude hesabının ayarlarında "ek kullanım" (extra usage) kapalı olsun; bunu program göremez.')
if ($skipped) { Say (T "DONE, but these did not work: $($skipped -join ', '). The restaurant works without them. Open Install.cmd again to retry only what is missing." "BİTTİ, ama şunlar olmadı: $($skipped -join ', '). Restoran onlarsız çalışır. Install.cmd'yi yeniden açarsan yalnızca eksikleri dener.") 'Yellow' }
else { Say (T 'DONE. Say "Hello" in the restaurant''s window to start. If a new member is missing, open Settings.' 'BİTTİ. Restoran penceresinde "Merhaba" yazarak başla. Yeni üye görünmüyorsa Ayarlar''ı aç.') 'Green' }
