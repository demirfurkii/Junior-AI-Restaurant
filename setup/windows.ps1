<#
Junior AI Restaurant for Windows: installs it, repairs it and removes it. People double-click Install.cmd in the folder above.
Running it again is safe: it replaces the program and leaves chats, settings and sign-ins alone.

  (no option)     Opens the window.
  -Yes            Opens the window and starts at once. For AI assistants, after the user has agreed. Returns right away; the work
                  is over when the last line of setup.log, in the folder of the restaurant, starts with DONE or STOPPED.
  -Language de    The language of the app: en or the name of a file in restaurant\locales. Normally that of Windows.
  -Uninstall      Opens the window that removes the restaurant. The Windows settings start it like this.

It installs Python, only if there is none, and the folder this file came in. Nothing needs administrator rights.
The window is drawn in window.xaml. The texts are translated in restaurant\locales\*.json.
#>
param([switch]$Yes, [string]$Language, [switch]$Uninstall,
  [switch]$Window, $Shared, [hashtable]$Places)  # For its own use: the window that -Yes opens, the work beside the window, other places for the tests.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$env:PSModulePath = "$PSHOME\Modules;$([Environment]::GetEnvironmentVariable('PSModulePath', 'Machine'))"  # Started from PowerShell 7 it would look for its commands in that one's folders.
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Web.Extensions

function L($text) {  # The text in the chosen language, with the other arguments in the places of {0}, {1}.
  if ($words -and $words.ContainsKey($text)) { $text = $words[$text] }
  if ($args) { $text -f @($args | ForEach-Object { Ltr $_ }) } else { $text }
}
function Ltr($text) { if ($culture.TextInfo.IsRightToLeft) { "$([char]0x200E)$text$([char]0x200E)" } else { $text } }  # In an Arabic line the last sign of a path would move to the other end.
function Stop-Setup($reason) {
  if ($Shared) { $Shared.Reason = $reason; $Shared.End = 'STOPPED' }
  elseif ($Yes -and -not $Window) { Write-Host "STOPPED: $reason" }
  else { [void][Windows.MessageBox]::Show($reason, 'Junior AI Restaurant', 'OK', 'Error') }
  exit 1
}
trap { Stop-Setup $_.Exception.Message }

# --- What is here ------------------------------------------------------------------
$web = 'https://github.com/demirfurkii/Junior-AI-Restaurant'
$source = Split-Path $PSScriptRoot
$at = @{
  App = "$env:USERPROFILE\Junior-AI-Restaurant"
  Desktop = [Environment]::GetFolderPath('Desktop')
  Menu = [Environment]::GetFolderPath('Programs')
  Listed = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Junior-AI-Restaurant'
  Autostart = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
  Browser = "$env:LOCALAPPDATA\Junior-AI-Restaurant"  # The profile of the restaurant's window.
  Pythons = @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object { Split-Path $_.Source }) +
    "$env:LOCALAPPDATA\Programs\Python\Python3*", "$env:ProgramFiles\Python3*", "$env:LOCALAPPDATA\Python\pythoncore-3*"
  Installer = 'https://www.python.org/ftp/python/3.14.9/python-3.14.9-{0}.exe'
  Start = 'open'
}
$pythonMB = 33
if ($Places) { foreach ($k in $Places.Keys) { $at[$k] = $Places[$k] } }
if ($Uninstall -or (Test-Path -LiteralPath "$source\data\settings.json") -or (Test-Path -LiteralPath "$source\restoran\salon.json")) { $at.App = $source }  # The one in use is this one.
$app = $at.App
$log = if ($Uninstall) { "$env:TEMP\Junior-AI-Restaurant-removed.log" } else { "$app\setup.log" }
function Read-Json($file) { if (Test-Path -LiteralPath $file) { [IO.File]::ReadAllText($file) | ConvertFrom-Json } }
$version = (Read-Json "$source\restaurant\version.json").number
$update = (Test-Path -LiteralPath "$app\data\settings.json") -or (Test-Path -LiteralPath "$app\restoran\salon.json")

$languages = [ordered]@{}  # Code and own name.
foreach ($m in [regex]::Matches([IO.File]::ReadAllText("$source\restaurant\i18n.py"), '"([a-z]{2}(?:-\w+)?)": \("[^"]+", "([^"]+)"\)')) { $languages[$m.Groups[1].Value] = $m.Groups[2].Value }
if (-not $Language) {
  $own = [Globalization.CultureInfo]::CurrentUICulture
  $saved = (Read-Json "$app\data\settings.json").language, (Read-Json "$app\restoran\ayar.json").dil
  if (Test-Path -LiteralPath "$app\restoran\salon.json") { $saved += 'tr' }  # Copies from before the languages were added are Turkish.
  $Language = @($saved + $own.Name + $own.Parent.Name + $own.TwoLetterISOLanguageName + 'en' | Where-Object { $_ -and $languages.Contains($_) })[0]
}
$known = @($languages.Keys | Where-Object { $_ -eq $Language })[0]  # pt-br -> pt-BR
if (-not $known) { $wrong, $Language = $Language, 'en'; Stop-Setup "Unknown language '$wrong'. Use one of: $(@($languages.Keys) -join ', ')" }
$Language = $known

function Set-Words {
  $file = "$source\restaurant\locales\$Language.json"
  $script:words = if (Test-Path -LiteralPath $file) { (New-Object Web.Script.Serialization.JavaScriptSerializer).DeserializeObject([IO.File]::ReadAllText($file)) }
  $script:culture = [Globalization.CultureInfo]::GetCultureInfo($Language)
}
Set-Words
if ([Environment]::OSVersion.Version.Build -lt 17763 -or -not [Environment]::Is64BitOperatingSystem) { Stop-Setup (L 'Windows 10 (1809 or later, 64-bit) or Windows 11 is required.') }
if ((Test-Path -LiteralPath "$app\.git") -and ($Uninstall -or $source -ne $app)) { Stop-Setup (L '{0} is a git repository; setup leaves it alone.' $app) }

function Read-Output($program) {  # Only what the program prints; a warning on stderr must not stop the setup.
  $ErrorActionPreference = 'Continue'
  & $program @args 2>$null
}
function Find-Python {  # Not the one from the Microsoft Store: Windows shows it other folders than the rest of the programs.
  $all = @($at.Pythons | ForEach-Object { Get-ChildItem -Path "$_\python.exe" -ErrorAction SilentlyContinue } | ForEach-Object FullName | Where-Object { $_ -notlike '*\WindowsApps\*' } | Select-Object -Unique)
  foreach ($p in $all) {
    if ((Test-Path -LiteralPath ($p -replace 'python\.exe$', 'pythonw.exe')) -and
        (Read-Output $p -c 'import sys, sqlite3, ssl; print(sys.version_info >= (3, 10) and sys.maxsize > 2**32 and sys.prefix == sys.base_prefix)') -eq 'True') { return $p }
  }
}
function New-Link($folder, $file, $program, $arguments, $start, $icon) {  # WScript.Shell can fail to save when the path has letters like g with a breve.
  [IO.File]::WriteAllBytes("$folder\$file", [byte[]]@())
  $link = (New-Object -ComObject Shell.Application).NameSpace([string]$folder).ParseName($file).GetLink
  $link.Path = $program; $link.Arguments = $arguments; $link.WorkingDirectory = $start
  if ($icon) { $link.SetIconLocation($icon, 0) }
  $link.Save()
}

if ($Yes -and -not $Window) {  # Explorer opens it, so that the caller's environment, time limit or closing doesn't touch the setup.
  if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log }
  Unblock-File -LiteralPath "$source\Install.cmd"
  New-Link $source 'setup.lnk' "$source\Install.cmd" "-Yes -Window -Language $Language$(if ($Uninstall) { ' -Uninstall' })" $source
  Start-Process explorer.exe -ArgumentList "`"$source\setup.lnk`""
  $end = (Get-Date).AddMinutes(1)
  while (-not (Test-Path -LiteralPath $log) -and (Get-Date) -lt $end) { Start-Sleep 1 }
  Remove-Item -LiteralPath "$source\setup.lnk"
  if (-not (Test-Path -LiteralPath $log)) { Stop-Setup 'The setup window could not be opened, or another one is already open. Ask the user to double-click Install.cmd.' }
  Write-Host "Setup is running in its own window. It is over when the last line of this file starts with DONE or STOPPED:`n  $log"
  exit 0
}

# --- The window --------------------------------------------------------------------
if (-not $Shared) {
  [Windows.Media.RenderOptions]::ProcessRenderMode = 'SoftwareOnly'  # With some graphics drivers the window stays white otherwise.
  $first = $false
  $bell = New-Object Threading.EventWaitHandle $false, 'AutoReset', 'Local\Junior-AI-Restaurant-Setup', ([ref]$first)
  if (-not $first) { [void]$bell.Set(); exit }  # Already open: that window comes to the front.
  Set-Location $env:SystemRoot; [Environment]::CurrentDirectory = $env:SystemRoot  # A folder that is somebody's working folder can't be removed.

  function Size($mb, $got) { $(if ($null -ne $got) { $got.ToString('#,0', $culture) + ' / ' }) + ([math]::Max(1, $mb)).ToString('#,0', $culture) + ' MB' }
  function Get-Rows {
    foreach ($r in @{ Id = 'App'; Name = 'Junior AI Restaurant'; Note = Ltr $app; MB = $appMB },
        @{ Id = 'Python'; Name = 'Python'; Note = L 'The app is written in it. It comes from python.org.'; MB = $pythonMB; Here = [bool]$python; State = $(if ($python) { 'done' }) },
        @{ Id = 'Open'; Name = L 'Open the restaurant'; Note = L 'There you connect the AI you want to use.' }) { [hashtable]::Synchronized($r) }
  }
  function Show-Page {  # The window's content in the chosen language.
    $xaml = [regex]::Replace([IO.File]::ReadAllText("$PSScriptRoot\window.xaml"), '\{\{(.+?)\}\}', { param($m) [Security.SecurityElement]::Escape((L $m.Groups[1].Value)) })
    $page = [Windows.Markup.XamlReader]::Parse($xaml)
    $script:ui = @{}; $script:lines = @{}
    foreach ($m in [regex]::Matches($xaml, 'x:Name="(\w+)"')) { $c = $page.FindName($m.Groups[1].Value); if ($c) { $ui[$m.Groups[1].Value] = $c } }
    if ($frame) { $content = $page.Content; $page.Content = $null; $frame.Content = $content } else { $script:frame = $page }
    $frame.Language = [Windows.Markup.XmlLanguage]::GetLanguage($Language)
    $frame.FlowDirection = if ($culture.TextInfo.IsRightToLeft) { 'RightToLeft' } else { 'LeftToRight' }
    $ui.Logo.Source = $picture
    foreach ($k in $languages.Keys) { [void]$ui.Languages.Items.Add($languages[$k]) }
    $ui.Languages.SelectedItem = $languages[$Language]
    $ui.Languages.Add_SelectionChanged({ $script:Language = @($languages.Keys)[$ui.Languages.SelectedIndex]; Set-Words; Show-Page; Show-Start })
    $ui.Main.Add_Click({ & $act.Main })
    $ui.Second.Add_Click({ & $act.Second })
    $ui.Keep.Add_Checked({ Show-Keep }); $ui.Keep.Add_Unchecked({ Show-Keep })
  }
  function Show-Texts($heading, $under) {
    $ui.Heading.Text = $heading; $ui.Under.Text = $under
    $ui.Under.Visibility = if ($under) { 'Visible' } else { 'Collapsed' }
  }
  function Show-Buttons($main, $second) {
    $ui.Main.Content = $main; $ui.Main.Visibility = if ($main) { 'Visible' } else { 'Collapsed' }; $ui.Main.IsEnabled = $true
    $ui.Second.Content = $second; $ui.Second.Visibility = if ($second) { 'Visible' } else { 'Collapsed' }
    $ui.Bottom.Visibility = if ($main) { 'Visible' } else { 'Hidden' }
  }
  function Show-Keep {
    [Windows.Automation.AutomationProperties]::SetHelpText($ui.Keep, $(if ($ui.Keep.IsChecked) { L 'They stay in {0} and are there again if you reinstall the restaurant.' $app }
      else { L 'Chats, settings, sign-ins and the files made in chats go to the Recycle Bin. Copies in Google Drive stay.' }))
  }
  function Show-Start {
    $script:act = @{ Main = { Start-Work }; Second = { $frame.Close() } }
    if ($Uninstall) {
      $ui.Ticket.Visibility = $ui.LanguageBox.Visibility = 'Collapsed'; $ui.Keep.Visibility = 'Visible'
      $ui.Keep.Content = L 'Keep my chats and settings'; Show-Keep
      $ui.Main.Background = $ui.Main.BorderBrush = $frame.FindResource('Red')
      Show-Texts (L 'Remove Junior AI Restaurant?') (L 'Python and the AI programs stay. You can remove them in the Windows settings, under Apps.')
      Show-Buttons (L 'Remove') (L 'Cancel')
      return
    }
    $drive = Split-Path $app -Qualifier
    $room = (New-Object IO.DriveInfo $drive).AvailableFreeSpace / 1MB -gt 300
    Show-Texts (L 'Set up your restaurant') $(if ($update) { L 'Version {0} replaces the one that is there. Your chats, settings and sign-ins stay.' $version }
      else { L 'Only what the app needs is installed. Everything else is up to you, later, in the app.' })
    Show-Rows @(Get-Rows)
    $ui.Foot.Text = if (-not $room) { L 'Not enough free space: {0} is needed on drive {1}.' (Size 300) $drive }
      elseif (-not $python) { "$(L 'Download: {0}' (Size $pythonMB)). $(L 'Clicking Install accepts the license of Python.')" } else { L 'Nothing to download' }
    $ui.Foot.Foreground = $frame.FindResource($(if ($room) { 'Soft' } else { 'Red' }))
    Show-Buttons (L 'Install')
    $ui.Main.IsEnabled = $room
  }
  function Start-Work {  # The work runs beside the window; the two meet in $state.
    $script:state = [hashtable]::Synchronized(@{ Rows = @($(if (-not $Uninstall) { Get-Rows })); Keep = [bool]$ui.Keep.IsChecked; Remove = [bool]$Uninstall; Ask = '' })
    $ui.Rows.Children.Clear(); $script:lines = @{}
    $ui.LanguageBox.Visibility = $ui.Keep.Visibility = 'Collapsed'; $ui.Foot.Text = ''
    Show-Texts $(if ($Uninstall) { L 'Removing...' } else { L 'Installing...' }) $(if (-not $Uninstall) { L 'You can keep using your computer.' })
    Show-Buttons
    $space = [runspacefactory]::CreateRunspace($Host); $space.ApartmentState = 'STA'; $space.Open()
    $script:work = [powershell]::Create(); $work.Runspace = $space
    [void]$work.AddCommand($PSCommandPath).AddParameters(@{ Shared = $state; Language = $Language; Uninstall = $Uninstall; Places = $Places })
    $script:running = $work.BeginInvoke()
    Show-Work
  }
  $marks = @{  # Of each state: the colors of the circle and of the sign in it, and the sign.
    '' = 'Strong', 'White', 'Strong', ''; run = 'Blue', 'White', 'Blue', 'M8.9,10 a1.1,1.1 0 1 0 2.2,0 a1.1,1.1 0 1 0 -2.2,0'
    done = 'Green', 'Green', 'White', 'M5.5,10.5 L8.7,13.6 L14.5,6.8'; fail = 'Red', 'Red', 'White', 'M7,7 L13,13 M13,7 L7,13' }
  function Show-Rows($rows) {
    foreach ($r in $rows) {
      $line = $lines[$r.Id]
      if (-not $line) {
        $root = $frame.FindResource('Row').LoadContent(); $line = $lines[$r.Id] = @{ State = 'new' }
        foreach ($n in 'Dot', 'Mark', 'Name', 'Note', 'Bar', 'Info') { $line[$n] = $root.FindName($n) }
        $line.Name.Text = $r.Name; $line.Note.Text = $r.Note; [void]$ui.Rows.Children.Add($root)
      }
      $loading = $r.State -eq 'run' -and $r.Got -gt 0 -and $r.Got -lt 1
      $line.Info.Text = if ($r.Here) { L 'Already installed' } elseif ($loading) { Size $r.MB ($r.Got * $r.MB) } elseif ($r.State -eq 'run' -and $r.Got) { L 'Installing...' } elseif ($r.MB) { Size $r.MB }
      $line.Bar.Visibility = if ($r.State -eq 'run') { 'Visible' } else { 'Collapsed' }
      $line.Bar.IsIndeterminate = $r.State -eq 'run' -and -not $loading; $line.Bar.Value = [double]$r.Got
      if ($line.State -ne "$($r.State)") {
        $line.State = "$($r.State)"; $c = $marks[$line.State]
        $brush = { param($name) if ($name -eq 'White') { [Windows.Media.Brushes]::White } else { $frame.FindResource($name) } }
        $line.Dot.Stroke = & $brush $c[0]; $line.Dot.Fill = & $brush $c[1]; $line.Mark.Stroke = & $brush $c[2]; $line.Mark.Data = [Windows.Media.Geometry]::Parse($c[3])
      }
    }
  }
  function Show-Work {
    if ($running.IsCompleted -and -not $state.End) {  # Ended without saying how.
      $state.Reason = "$(@($work.Streams.Error)[0]) $($work.InvocationStateInfo.Reason.Message)"; $state.End = 'STOPPED'
    }
    Show-Rows $state.Rows
    $ui.Ask.Visibility = if ($state.Ask) { 'Visible' } else { 'Collapsed' }; $ui.AskText.Text = $state.Ask
    $bar = $frame.TaskbarItemInfo
    $bar.ProgressState = if ($state.End -eq 'STOPPED') { 'Error' } elseif ($state.End) { 'None' } elseif ($state.Ask) { 'Paused' } else { 'Indeterminate' }
    $bar.ProgressValue = 1
    if ($state.Front) { $state.Front = $false; Show-Front }
    if (-not $state.End -or $state.Shown) { return }
    $state.Shown = Get-Date
    if ($state.End -eq 'STOPPED') {
      $script:act = @{ Main = { $script:python = Find-Python; Start-Work }; Second = { Start-Process notepad.exe -ArgumentList "`"$log`"" } }
      Show-Texts (L 'Something went wrong') $state.Reason
      Show-Buttons (L 'Try again') $(if (Test-Path -LiteralPath $log) { L 'Open the log' })
    } elseif ($Uninstall) {
      $script:act = @{ Main = { $frame.Close() } }
      Show-Texts (L 'Junior AI Restaurant has been removed') $(if ($state.Keep) { L 'Your chats and settings are still in {0}.' $app } else { L 'What you made with it is in the Recycle Bin.' })
      $ui.Main.Background = $ui.Main.BorderBrush = $frame.FindResource('Blue')
      Show-Buttons (L 'Close')
    } else { Show-Texts (L 'Your restaurant is open') (L 'You find it on the desktop and in the Start menu.') }
    [void]$frame.Activate()  # Blinks in the taskbar if the user is busy with something else.
  }
  function Show-Front {
    if ($frame.WindowState -eq 'Minimized') { $frame.WindowState = 'Normal' }
    $frame.Topmost = $true; $frame.Topmost = $false; [void]$frame.Activate()
  }

  $picture = New-Object Windows.Media.Imaging.BitmapImage
  $picture.BeginInit(); $picture.CacheOption = 'OnLoad'; $picture.UriSource = [uri]"$source\restaurant\web\icon.png"; $picture.EndInit()  # OnLoad: the file can be replaced and removed.
  $appMB = (Get-ChildItem -LiteralPath "$source\restaurant" -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
  Show-Page
  $frame.Icon = $picture
  $frame.Height = [math]::Min($frame.Height, [Windows.SystemParameters]::WorkArea.Height)
  Show-Texts (L 'Checking your computer...')
  $timer = New-Object Windows.Threading.DispatcherTimer; $timer.Interval = [timespan]::FromMilliseconds(200)
  $timer.Add_Tick({
    try {
      if ($bell.WaitOne(0)) { Show-Front }
      if ($state) { Show-Work }
      if ($state.Shown -and -not $Uninstall -and $state.End -eq 'DONE' -and (Get-Date) -gt $state.Shown.AddSeconds(3)) { $frame.Close() }  # The restaurant's own window is there now.
    } catch { Write-Host $_ }
  })
  $frame.Add_ContentRendered({
    if ($timer.IsEnabled) { return }
    Show-Front
    $script:python = Find-Python
    Show-Start
    if ($Yes) { Start-Work }
    $timer.Start()
  })
  $frame.Add_Closing({
    if (-not $state -or $state.End) { return }
    if ($Uninstall -or [Windows.MessageBox]::Show($frame, (L 'Setup is not finished. Close it anyway? If you open Install again later, it continues where it stopped.'), $frame.Title, 'YesNo', 'Question', 'No') -ne 'Yes') { $_.Cancel = $true }
  })
  [void]$frame.ShowDialog()
  [Environment]::Exit(0)
}

# --- The work ----------------------------------------------------------------------
function Say($text) { Add-Content -LiteralPath $log -Value $text -Encoding UTF8 }
function Step($id, [scriptblock]$do) {
  $script:row = @($Shared.Rows | Where-Object { $_.Id -eq $id })[0]
  if (-not $row) { $script:row = @{} }
  Say "$id..."
  $row.State = 'run'
  try { & $do; $row.State = 'done' } catch { $row.State = 'fail'; throw }
}
function Test-Open {  # The restaurant keeps a lock on this file while it is open. Versions 1 to 6 are found by their program.
  try {
    $file = [IO.File]::Open("$app\data\lock", 'Open', 'ReadWrite', 'ReadWrite')
    try { $file.Lock(0, 1) } finally { $file.Close() }
  } catch [IO.FileNotFoundException], [IO.DirectoryNotFoundException] { } catch [IO.IOException] { return $true }
  [bool](Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" | Where-Object { $_.CommandLine -like "*$([Management.Automation.WildcardPattern]::Escape("$app\restoran\sunucu.py"))*" })
}
function Wait-Closed {
  if (-not (Test-Open)) { return }
  Say '  Waiting until the restaurant is closed'
  $Shared.Ask = L 'The restaurant is open. Close its window to continue.'; $Shared.Front = $true
  try { while (Test-Open) { Start-Sleep 1 } } finally { $Shared.Ask = '' }
}
$files = 'start.pyw', 'Install.cmd', 'LICENSE', 'README.md', 'README.tr.md', 'restoran\salon.py', 'restoran\sunucu.py', 'restoran\surum.json'
function Copy-App {
  foreach ($folder in 'restaurant', 'setup') {  # /MIR also removes what the new version no longer has.
    & "$env:SystemRoot\System32\robocopy.exe" "$source\$folder" "$app\$folder" /MIR /R:5 /W:1 /NP /NJH /NJS /NDL /NFL | Out-Null
    if ($LASTEXITCODE -ge 8) { throw (L 'The files could not be copied to {0}.' $app) }
  }
  New-Item -ItemType Directory -Force "$app\restoran" | Out-Null
  foreach ($file in $files) { if (Test-Path -LiteralPath "$source\$file") { Copy-Item -LiteralPath "$source\$file" "$app\$file" -Force } }
  Get-ChildItem -LiteralPath $app, "$app\setup" -File | Unblock-File
}
function Save-Web($address, $file) {  # With the proxy of Windows. The window shows how far it is.
  [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
  $request = [Net.WebRequest]::Create($address); $request.Timeout = $request.ReadWriteTimeout = 30000
  $answer = $request.GetResponse()
  try {
    $from = $answer.GetResponseStream(); $to = [IO.File]::Create($file); $part = New-Object byte[] 262144; $sum = 0
    try { while ($n = $from.Read($part, 0, $part.Length)) { $to.Write($part, 0, $n); $sum += $n; $row.Got = [math]::Min($sum / $answer.ContentLength, 0.999) } } finally { $to.Close() }
    if ($sum -ne $answer.ContentLength) { throw (New-Object Net.WebException) }
  } finally { $answer.Close() }
}
function Install-Python {  # Only for this user and without the parts the restaurant doesn't need: half the size.
  $address = $at.Installer -f $(if ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture -eq 'Arm64') { 'arm64' } else { 'amd64' })
  $file = Join-Path $env:TEMP "python-$([guid]::NewGuid()).exe"
  try {
    Say "  Downloading $address"
    try { Save-Web $address $file } catch { Say "  $($_.Exception.Message)"; throw (L '{0} could not be downloaded. Check your internet connection and try again.' 'Python') }
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -ne 'Python Software Foundation') { throw (L 'The downloaded file is damaged. Try again.') }
    $row.Got = 1
    $code = (Start-Process $file -ArgumentList '/quiet', 'InstallAllUsers=0', 'Include_launcher=0', 'Include_test=0', 'Include_doc=0', 'Include_dev=0', 'Shortcuts=0', 'AssociateFiles=0' -Wait -PassThru).ExitCode
    Say "  The installer of Python ended with code $code"
  } finally { if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file } }
  $script:python = Find-Python
  if (-not $python) { throw (L '{0} could not be installed (code {1}).' 'Python' $code) }
}
function Register-App {
  foreach ($folder in $at.Desktop, $at.Menu) {
    New-Link $folder 'Junior AI Restaurant.lnk' ($python -replace 'python\.exe$', 'pythonw.exe') "`"$app\start.pyw`" open" $app "$app\restaurant\web\icon.ico"
  }
  New-Item -Path $at.Listed -Force | Out-Null
  $values = @{
    DisplayName = 'Junior AI Restaurant'; DisplayVersion = "$version"; Publisher = 'Junior AI Restaurant'; DisplayIcon = "$app\restaurant\web\icon.ico"
    InstallLocation = $app; InstallDate = Get-Date -Format yyyyMMdd; URLInfoAbout = $web; HelpLink = "$web/issues"; NoModify = 1; NoRepair = 1
    EstimatedSize = [int]((Get-ChildItem -LiteralPath "$app\restaurant" -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
    UninstallString = "`"$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe`" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$app\setup\windows.ps1`" -Uninstall"
  }
  foreach ($k in $values.Keys) { New-ItemProperty -Path $at.Listed -Name $k -Value $values[$k] -Force | Out-Null }
}
function Test-Answers {
  try {
    $port = (Read-Json "$app\data\running.json").port
    if (-not $port) { return $false }  # Not open yet. Without a port the address would lead to any other web server on this computer.
    $request = [Net.WebRequest]::Create("http://127.0.0.1:$port/"); $request.Proxy = $null; $request.Timeout = 5000
    $request.GetResponse().Close(); $true
  } catch { $false }
}
function Open-App {
  if (Test-Path -LiteralPath "$app\data\running.json") { Remove-Item -LiteralPath "$app\data\running.json" }  # Left behind if the computer went off.
  $p = Start-Process $python -ArgumentList "`"$app\start.pyw`" $($at.Start) --language $Language" -WorkingDirectory $app -WindowStyle Hidden -PassThru
  $end = (Get-Date).AddMinutes(2)
  while (-not (Test-Answers)) {
    if ($p.HasExited -or (Get-Date) -gt $end) { throw (L 'The restaurant did not open. The reason is in {0}' "$app\data\logs") }
    Start-Sleep -Milliseconds 300
  }
}

function Remove-ToBin($path) {
  Add-Type -AssemblyName Microsoft.VisualBasic
  for ($try = 1; Test-Path -LiteralPath $path; $try++) {  # A program that has just worked for the restaurant may need a moment to end.
    try { [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($path, 'OnlyErrorDialogs', 'SendToRecycleBin') } catch { if ($try -ge 10) { throw }; Start-Sleep 1 }
  }
}
function Remove-App {
  Wait-Closed
  if (-not $Shared.Keep) { foreach ($folder in 'data', 'restoran', '.junior') { Remove-ToBin "$app\$folder" } }  # First: if this fails, the program is still there.
  foreach ($folder in $at.Desktop, $at.Menu) {
    $item = (New-Object -ComObject Shell.Application).NameSpace([string]$folder).ParseName('Junior AI Restaurant.lnk')
    if ($item -and $item.GetLink.WorkingDirectory -like "$([Management.Automation.WildcardPattern]::Escape($app))*") { Remove-Item -LiteralPath "$folder\Junior AI Restaurant.lnk" }
  }
  if ((Get-ItemProperty -LiteralPath $at.Listed -ErrorAction SilentlyContinue).InstallLocation -eq $app) { Remove-Item -LiteralPath $at.Listed -Recurse }
  if ("$((Get-ItemProperty -LiteralPath $at.Autostart -ErrorAction SilentlyContinue).'Junior AI Restaurant')".Contains($app)) { Remove-ItemProperty -LiteralPath $at.Autostart -Name 'Junior AI Restaurant' }
  $old = 'junior-restaurant.cmd', 'setup.log', 'install.log', 'kur.log', 'install.ps1', 'kur.ps1', 'Kur.cmd', 'chefs.py', 'advisors.py', 'test_chefs.py', '.gitignore', '.gitattributes'  # The rest is from versions 1 to 6.
  foreach ($part in 'packages', 'maps', 'updates', 'scratch') {  # Can be fetched or made again; what the user has written stays.
    if (Test-Path -LiteralPath "$app\data\$part") { Remove-Item -LiteralPath "$app\data\$part" -Recurse -Force -ErrorAction SilentlyContinue }
  }
  foreach ($part in @('restaurant', 'setup') + $files + $old + 'restoran', '') {
    $path = "$app\$part".TrimEnd('\')
    if (-not (Test-Path -LiteralPath $path)) { continue }
    if ($part -in 'restoran', '') { if (Get-ChildItem -LiteralPath $path -Force) { continue } }  # Only when nothing of the user is left in it.
    Remove-Item -LiteralPath $path -Recurse -Force
  }
  if (-not $Shared.Keep -and (Test-Path -LiteralPath $at.Browser)) { Remove-Item -LiteralPath $at.Browser -Recurse -Force }
}

try {
  if (-not $Uninstall) { New-Item -ItemType Directory -Force $app | Out-Null }
  Set-Content -LiteralPath $log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm') Junior AI Restaurant $version, folder: $app" -Encoding UTF8
  if ($Uninstall) { Remove-App } else {
    Step 'App' { Wait-Closed; if ($source -ne $app) { Copy-App } }
    Step 'Python' { $script:python = Find-Python; if (-not $python) { Install-Python }; Say "  $python" }
    Step 'Open' { Register-App; Open-App }
  }
  Say 'DONE'
  $Shared.End = 'DONE'
} catch {
  Say "STOPPED: $($_.Exception.Message)"
  $Shared.Reason = $_.Exception.Message
  $Shared.End = 'STOPPED'
}
