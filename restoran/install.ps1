<#
Junior AI Restaurant setup. People open Install.cmd in the folder above; AI assistants follow the last section of README.md.
Running it again is safe: it skips what is already installed and continues with what is missing.

  (no option)    Opens the setup window with the choices.
  -List          Prints the choices and what would be downloaded. Changes nothing.
  -Yes           Opens the setup window and starts at once with the options below. Only after the user has approved the list.
  -Language en   Language of the app: en tr de fr es pt-BR it nl pl ru uk ar hi id vi ja ko zh-Hans
  -Chats Disk    Chats stay on this computer only.
  -Chats Drive   Chats are also written to Google Drive; installs the Google Drive app if it is missing.
  -Phone         Also installs Tailscale, for using the restaurant from a phone.
  -GPT           Also installs the ChatGPT app (needs a ChatGPT Plus, Pro or Team subscription).
  -Antigravity   Also installs Antigravity (needs a Google AI Pro or Ultra subscription).
  -NoLocal       Leaves out the free local models.

Everything is written to install.log. Setup is over when its last line starts with DONE or STOPPED.
The window is drawn in install.xaml. Its texts are translated in diller\*.json.
#>
param([switch]$List, [switch]$Yes, [string]$Language, [ValidateSet('Disk', 'Drive')][string]$Chats, [switch]$Phone, [switch]$GPT, [switch]$Antigravity, [switch]$NoLocal,
  [switch]$Window, $Screen)  # For its own use: the window that -Yes opens, and what the work behind a window shows in it.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
# Like the restaurant itself, setup uses the default Claude account of this user, not the one of a calling session.
foreach ($v in @([Environment]::GetEnvironmentVariables().Keys) -match '^(CLAUDE|ANTHROPIC_)') { [Environment]::SetEnvironmentVariable($v, $null) }
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Web.Extensions

function L($text) {  # The text in the chosen language, with the other arguments in the places of {0}, {1}.
  if ($words -and $words.ContainsKey($text)) { $text = $words[$text] }
  if ($args) { $text -f @($args | ForEach-Object { Ltr $_ }) } else { $text }
}
function Ltr($text) { if ($culture.TextInfo.IsRightToLeft) { "$([char]0x200E)$text$([char]0x200E)" } else { $text } }  # In an Arabic line the last sign, such as a parenthesis, would move to the other end.
function Stop-Setup($reason) {
  if ($List -or ($Yes -and -not $Window)) { Write-Host "STOPPED: $reason" -ForegroundColor Red }
  else { [void][Windows.MessageBox]::Show($reason, 'Junior AI Restaurant Setup', 'OK', 'Error') }
  exit 1
}
trap { Stop-Setup $_.Exception.Message }

# --- What is here, what is missing ------------------------------------------------
$source = Split-Path $PSScriptRoot
$target = "$env:USERPROFILE\Junior-AI-Restaurant"
if (Test-Path -LiteralPath "$source\restoran\salon.json") { $target = $source }  # Already in use from here.
$copy = $source -ne $target
$desktop = [Environment]::GetFolderPath('Desktop')
$log = "$target\install.log"
$tailscale = "$env:ProgramFiles\Tailscale\tailscale.exe"
$modelRoot = "$(if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { "$env:USERPROFILE\.ollama\models" })\manifests\registry.ollama.ai\library"
$port = [int](Select-String -LiteralPath "$PSScriptRoot\sunucu.py" -Pattern '^KAPI, DIS_KAPI = (\d+)').Matches[0].Groups[1].Value
$build = [Environment]::OSVersion.Version.Build

$languages = [ordered]@{}  # Code and own name.
foreach ($m in [regex]::Matches([IO.File]::ReadAllText("$PSScriptRoot\dil.py"), '"([a-z]{2}(?:-\w+)?)": \("[^"]+", "([^"]+)"\)')) { $languages[$m.Groups[1].Value] = $m.Groups[2].Value }
$settings = "$target\restoran\ayar.json"
$saved = if (Test-Path -LiteralPath $settings) { [IO.File]::ReadAllText($settings) | ConvertFrom-Json }
if (-not $Language) {  # A copy from before the languages were added is Turkish. A new one starts with the language of Windows.
  $own = [Globalization.CultureInfo]::CurrentUICulture
  $Language = if ($saved.dil) { $saved.dil } elseif ($saved -or (Test-Path -LiteralPath "$target\restoran\salon.json")) { 'tr' }
    else { @(@($own.Name, $own.Parent.Name, $own.TwoLetterISOLanguageName) | Where-Object { $languages.Contains($_) }) + 'en' | Select-Object -First 1 }
}
if (-not $languages.Contains($Language)) { $wrong, $Language = $Language, 'en'; Stop-Setup "Unknown language '$wrong'. Use one of: $(@($languages.Keys) -join ', ')" }
$Language = @($languages.Keys | Where-Object { $_ -eq $Language })[0]  # pt-br -> pt-BR
if (-not $Chats) { $Chats = if ($saved.sohbet_yeri -eq 'drive') { 'Drive' } else { 'Disk' } }

function Set-Words {
  $file = "$PSScriptRoot\diller\$Language.json"
  $script:words = if (Test-Path -LiteralPath $file) { (New-Object Web.Script.Serialization.JavaScriptSerializer).DeserializeObject([IO.File]::ReadAllText($file)) }
  $script:culture = [Globalization.CultureInfo]::GetCultureInfo($Language)
}
if (-not $List) { Set-Words }
if ($build -lt 17763 -or -not [Environment]::Is64BitOperatingSystem) { Stop-Setup (L 'Windows 10 (1809 or later, 64-bit) or Windows 11 is required.') }
if ($copy -and (Test-Path -LiteralPath "$target\.git")) { Stop-Setup "$target is a git repository, it will not be overwritten." }

function Read-Output($program) {  # Only what the program prints; a warning on stderr must not stop the setup.
  $ErrorActionPreference = 'Continue'
  & $program @args 2>$null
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
function Test-Edge { [bool](@(${env:ProgramFiles(x86)}, $env:ProgramFiles) | Where-Object { Test-Path "$_\Microsoft\Edge\Application\msedge.exe" }) }
function Test-ChatGpt { [bool](Get-AppxPackage OpenAI.Codex) }
function Test-Graphify { $python -and (Read-Output $python -c 'import importlib.util as i; print(bool(i.find_spec(''graphify'')))') -eq 'True' }
function Test-Model($m) { Test-Path ("$modelRoot\" + $m.Replace(':', '\')) }
function Get-Card {  # The usual Windows query is wrong above 4 GB of memory, the driver's own record is right.
  $present = @(Get-CimInstance Win32_VideoController | ForEach-Object Name)
  Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue |
    Where-Object PSChildName -Match '^\d{4}$' | ForEach-Object { Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue } |
    Where-Object { $_.DriverDesc -match 'NVIDIA|AMD|Radeon' -and $present -contains $_.DriverDesc } | ForEach-Object {
      $b = $_.'HardwareInformation.qwMemorySize'; if ($b -is [byte[]]) { $b = [BitConverter]::ToInt64($b, 0) }
      [pscustomobject]@{ Name = $_.DriverDesc; GB = [int][math]::Round($b / 1GB) }
    } | Sort-Object GB -Descending | Select-Object -First 1
}
$size = [ordered]@{ 'qwen3.5:4b' = 3.3; 'gemma3:4b' = 3.4; 'qwen3:8b' = 5.2 }
function Find-All {  # Fills $missing: what each step still has to download, in GB.
  $script:python = Find-Python; $script:claude = Find-Claude; $script:ollama = Find-Ollama; $script:card = Get-Card
  $count = if ($build -lt 19045) { 0 } elseif ($card.GB -ge 8) { 3 } elseif ($card.GB -ge 6) { 2 } elseif ($card.GB -ge 4) { 1 } else { 0 }  # Ollama needs Windows 10 22H2.
  $script:models = @(@($size.Keys) | Select-Object -First $count)
  $local = 2.1 * [int](-not $ollama); foreach ($m in $models) { if (-not (Test-Model $m)) { $local += $size[$m] } }
  $script:missing = @{
    Files = 0.2 * [int](-not (Test-Edge)) + 0.03 * [int](-not $python); Claude = 0.33 * [int](-not $claude); Drive = 0.28 * [int](-not (Find-Drive))
    GPT = 1.9 * [int](-not (Test-ChatGpt)); Antigravity = 0.34 * [int](-not (Find-Agy)); Phone = 0.17 * [int](-not (Test-Path $tailscale))
    Check = 0.03 * [int](-not (Test-Graphify)); Open = 0; Local = $local }
}
function Get-Steps {
  $names = [ordered]@{ Files = L 'The restaurant'; Claude = 'Claude'; Drive = 'Google Drive'; GPT = 'GPT'; Antigravity = Ltr 'Gemini (Antigravity)'; Phone = "$(L 'Phone') (Tailscale)"
    Check = L 'Final checks'; Open = L 'Opening the restaurant'; Local = L 'Free local models' }
  $wanted = @{ Files = 1; Claude = 1; Check = 1; Open = 1; Drive = $Chats -eq 'Drive'; GPT = $GPT; Antigravity = $Antigravity; Phone = $Phone; Local = $models -and -not $NoLocal }
  foreach ($id in @($names.Keys)) { if ($wanted[$id]) { [hashtable]::Synchronized(@{ Id = $id; Name = $names[$id]; GB = $missing[$id]; Got = 0.0; State = ''; Note = '' }) } }
}
function Get-Needed { [math]::Ceiling((Get-Steps | ForEach-Object { $_.GB } | Measure-Object -Sum).Sum * 1.5 + 2) }  # Free space: the installers unpack before they install.
function Size($all, $got) {  # "2.1 GB", or "1.1 / 2.1 GB" when it is under way.
  $times, $format, $unit = if ($all -lt 1) { 1000, '#,0', 'MB' } elseif ($null -eq $got) { 1, '#,0.#', 'GB' } else { 1, '#,0.0', 'GB' }
  $(if ($null -ne $got) { ($got * $times).ToString($format, $culture) + ' / ' }) + ($all * $times).ToString($format, $culture) + " $unit"
}
function Get-Free { (New-Object IO.DriveInfo $env:SystemDrive).AvailableFreeSpace / 1GB }

if ($List) {
  Find-All
  Write-Host "`nAsk the user:"
  Write-Host "  [-Language $Language]  Language of the app. Others: $(@($languages.Keys | Where-Object { $_ -ne $Language }) -join ' ')"
  Write-Host '  [-Chats Disk]    Chats stay on this computer only'
  Write-Host "  [-Chats Drive]   Chats are also written to Google Drive (+$($missing.Drive) GB)"
  Write-Host "  [-Phone]         They will also use it from their phone; needs a free Tailscale account (+$($missing.Phone) GB)"
  Write-Host "  [-GPT]           They have ChatGPT Plus, Pro or Team (+$($missing.GPT) GB)"
  Write-Host "  [-Antigravity]   They have Google AI Pro or Ultra (+$($missing.Antigravity) GB)"
  if ($models) { Write-Host "  [-NoLocal]       They do NOT want the free local models: $($models -join ', ') ($($card.Name), $($card.GB) GB)" }
  else { Write-Host '  Free local models are left out: they need an NVIDIA or AMD graphics card with at least 4 GB of memory. The restaurant works without them.' }
  Write-Host "`nWith the switches you gave, this will be downloaded and installed:"
  $steps = @(Get-Steps | Where-Object { $_.GB })
  foreach ($s in $steps) { Write-Host ('  {0,-28}{1,6:N2} GB' -f $s.Name, $s.GB) }
  if (-not $steps) { Write-Host '  nothing, everything is already here' }
  Write-Host ('  Free space on {0} {1:N0} GB, needed {2:N0} GB.' -f $env:SystemDrive, (Get-Free), (Get-Needed))
  exit 0
}

function Wait-For([scriptblock]$ready, $minutes = 15) {
  $end = (Get-Date).AddMinutes($minutes)
  while (-not (& $ready)) { if ((Get-Date) -gt $end) { return $false }; Start-Sleep 1 }
  $true
}
function New-Link($folder, $name, $program, $arguments, $start) {  # WScript.Shell can fail to save when the path has letters like g with a breve.
  [IO.File]::WriteAllBytes("$folder\$name", [byte[]]@())
  $link = (New-Object -ComObject Shell.Application).NameSpace([string]$folder).ParseName($name).GetLink
  $link.Path = $program; $link.Arguments = $arguments; $link.WorkingDirectory = $start; $link.Save()
}
if ($Yes -and -not $Window) {  # Opened by Explorer, so that the caller's environment, time limit or closing doesn't touch the setup.
  if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log }
  Unblock-File -LiteralPath "$source\Install.cmd"
  $a = "-Yes -Window -Language $Language -Chats $Chats" + $(foreach ($s in 'Phone', 'GPT', 'Antigravity', 'NoLocal') { if ((Get-Variable $s).Value) { " -$s" } })
  New-Link $source 'install.lnk' "$source\Install.cmd" $a $source
  Start-Process explorer.exe -ArgumentList "`"$source\install.lnk`""
  $started = Wait-For { Test-Path -LiteralPath $log } 1
  Remove-Item -LiteralPath "$source\install.lnk"
  if (-not $started) { Stop-Setup 'The setup window could not be opened, or another one is already open. Ask the user to double-click Install.cmd.' }
  Write-Host "Setup is running in its own window. Watch the log; it is over when the last line starts with DONE or STOPPED:`n  Get-Content '$log' -Encoding UTF8 -Tail 15"
  exit 0
}

# --- The window ---------------------------------------------------------------------
if (-not $Screen) {
  [Windows.Media.RenderOptions]::ProcessRenderMode = 'SoftwareOnly'  # With some graphics drivers the window stays white otherwise.
  $first = $false
  $bell = New-Object Threading.EventWaitHandle $false, 'AutoReset', 'Local\Junior-AI-Restaurant-Setup', ([ref]$first)
  if (-not $first) { [void]$bell.Set(); exit }  # Already open: that window comes to the front.

  function Show-Page {  # The window's content in the chosen language.
    $xaml = [regex]::Replace([IO.File]::ReadAllText("$PSScriptRoot\install.xaml"), '\{\{(.+?)\}\}', { param($m) [Security.SecurityElement]::Escape((L $m.Groups[1].Value)) })
    $page = [Windows.Markup.XamlReader]::Parse($xaml)
    $script:ui = @{}
    foreach ($m in [regex]::Matches($xaml, 'x:Name="(\w+)"')) { $c = $page.FindName($m.Groups[1].Value); if ($c) { $ui[$m.Groups[1].Value] = $c } }
    if ($frame) { $content = $page.Content; $page.Content = $null; $frame.Content = $content } else { $script:frame = $page }
    $frame.Language = [Windows.Markup.XmlLanguage]::GetLanguage($Language)
    $frame.FlowDirection = if ($culture.TextInfo.IsRightToLeft) { 'RightToLeft' } else { 'LeftToRight' }
    $ui.Logo.Source = $frame.Icon
    foreach ($k in $languages.Keys) { [void]$ui.Languages.Items.Add($languages[$k]) }
    $ui.Languages.SelectedItem = $languages[$Language]
    $ui.Languages.Add_SelectionChanged({
      $script:Language = @($languages.Keys)[$ui.Languages.SelectedIndex]
      Set-Words; Show-Page; Show-Choices
    })
    foreach ($n in 'GPT', 'Antigravity', 'Local', 'Phone', 'Disk', 'Drive') { $ui[$n].Add_Checked({ Read-Choices }); $ui[$n].Add_Unchecked({ Read-Choices }) }
    $ui.Install.Add_Click({ Start-Work })
    $ui.Retry.Add_Click({ Find-All; Start-Work })
    $ui.Done.Add_Click({ $frame.Close() })
    $ui.Log.Add_Click({ Start-Process notepad.exe -ArgumentList "`"$log`"" })
    $ui.Again.Add_Click({ $state.Again = $true })
    $ui.Skip.Add_Click({ $state.Skip = $true; $ui.Skip.IsEnabled = $false })
  }
  function Read-Choices {
    if ($filling) { return }
    $script:GPT = [bool]$ui.GPT.IsChecked; $script:Antigravity = [bool]$ui.Antigravity.IsChecked; $script:Phone = [bool]$ui.Phone.IsChecked
    $script:NoLocal = -not $ui.Local.IsChecked; $script:Chats = if ($ui.Drive.IsChecked) { 'Drive' } else { 'Disk' }
    Show-Sum
  }
  function Show-Choices {
    $script:filling = $true
    foreach ($n in 'GPT', 'Antigravity', 'Phone', 'Local') { $ui[$n].Tag = if ($missing[$n]) { Size $missing[$n] } else { L 'Installed' } }
    $ui.Drive.Tag = if ($missing.Drive) { Size $missing.Drive } else { '' }
    $ui.GPT.IsChecked = [bool]$GPT; $ui.Antigravity.IsChecked = [bool]$Antigravity; $ui.Phone.IsChecked = [bool]$Phone; $ui.Local.IsChecked = -not $NoLocal
    $ui.Drive.IsChecked = $Chats -eq 'Drive'; $ui.Disk.IsChecked = $Chats -ne 'Drive'
    if (-not $models) {
      $ui.Local.IsChecked = $false; $ui.Local.IsEnabled = $false; $ui.Local.Tag = ''
      [Windows.Automation.AutomationProperties]::SetHelpText($ui.Local, (L 'They need an NVIDIA or AMD graphics card with at least 4 GB of memory. The restaurant works without them.'))
    }
    $script:filling = $false
    Show-Sum
  }
  function Show-Sum {
    $gb = (Get-Steps | ForEach-Object { $_.GB } | Measure-Object -Sum).Sum; $needed = Get-Needed; $fits = (Get-Free) -ge $needed
    $ui.Sum.Text = if ($gb) { L 'Download: {0}' (Size $gb) } else { L 'Nothing to download' }
    $ui.Foot.Text = if (-not $fits) { L 'Not enough free space: {0} is needed on drive {1}.' (Size $needed) $env:SystemDrive }
      else { "$(L 'Free space: {0}.' (Size (Get-Free))) $(L 'The programs come from their own publishers. Clicking Install accepts their license terms.')" }
    $ui.Foot.Foreground = $frame.FindResource($(if ($fits) { 'Soft' } else { 'Red' }))
    $ui.Install.IsEnabled = $fits
  }
  function Start-Work {  # The work runs beside the window; the two meet in $state.
    $script:state = [hashtable]::Synchronized(@{ Steps = @(Get-Steps); Ask = ''; Round = $state.Round + 1; Copied = $state.Copied; Tested = $state.Tested })
    $script:rows = @{}; $ui.Steps.Children.Clear()
    $ui.Choose.Visibility = $ui.LanguageBox.Visibility = $ui.Install.Visibility = $ui.Log.Visibility = $ui.Retry.Visibility = $ui.Done.Visibility = 'Collapsed'; $ui.Work.Visibility = 'Visible'
    $space = [runspacefactory]::CreateRunspace($Host); $space.ApartmentState = 'STA'; $space.Open()
    $script:work = [powershell]::Create(); $work.Runspace = $space
    [void]$work.AddCommand($PSCommandPath).AddParameters(@{ Screen = $state; Language = $Language; Chats = $Chats; Phone = $Phone; GPT = $GPT; Antigravity = $Antigravity; NoLocal = $NoLocal })
    $script:running = $work.BeginInvoke()
    Show-Work
  }
  $marks = @{  # Of each state: the colors of the circle and of the sign in it, and the sign.
    '' = 'Line', 'White', 'Line', ''; run = 'Blue', 'White', 'Blue', 'M8,9 L10,9 M9,8 L9,10'; done = 'Green', 'Green', 'White', 'M5,9.5 L8,12.5 L13.5,6'
    ask = 'Yellow', 'Yellow', 'Dark', 'M9,4.5 L9,9.5 M9,13 L9,13.01'; skip = 'Yellow', 'Yellow', 'Dark', 'M9,4.5 L9,9.5 M9,13 L9,13.01'; fail = 'Red', 'Red', 'White', 'M6,6 L12,12 M12,6 L6,12' }
  $brushes = @{ White = [Windows.Media.Brushes]::White; Dark = [Windows.Media.Brushes]::Black }
  function Get-Brush($name) { if ($brushes[$name]) { $brushes[$name] } else { $frame.FindResource($name) } }
  function Show-Work {
    if ($running.IsCompleted -and -not $state.End) {  # Ended without saying how.
      $state.Reason = "$(@($work.Streams.Error)[0]) $($work.InvocationStateInfo.Reason.Message)"; $state.End = 'STOPPED'
    }
    foreach ($s in $state.Steps) {
      $row = $rows[$s.Id]
      if (-not $row) {
        $r = $frame.FindResource('Step').LoadContent(); $row = $rows[$s.Id] = @{ Root = $r }
        foreach ($n in 'Dot', 'Mark', 'Name', 'Info', 'Note', 'Bar') { $row[$n] = $r.FindName($n) }
        $row.Name.Text = $s.Name; [void]$ui.Steps.Children.Add($r)
      }
      $loading = $s.State -eq 'run' -and $s.GB -and $s.Got -gt 0 -and $s.Got -lt $s.GB * 0.995
      $row.Info.Text = if ($loading) { Size $s.GB $s.Got } elseif ($s.State -eq 'ask') { L 'Waiting for you' } elseif ($s.State -eq 'run' -and $s.Got) { L 'Installing...' }
        elseif ($s.State -in '', 'run' -and $s.GB) { Size $s.GB }
      $row.Bar.Visibility = if ($s.State -eq 'run') { 'Visible' } else { 'Collapsed' }
      $row.Bar.IsIndeterminate = $s.State -eq 'run' -and -not $loading
      $row.Bar.Value = if ($loading) { $s.Got / $s.GB } else { 0 }
      if ($row.State -ne $s.State -or $row.Note.Text -ne $s.Note) {
        $c = $marks[$s.State]; $row.State = $s.State
        $row.Dot.Stroke = Get-Brush $c[0]; $row.Dot.Fill = Get-Brush $c[1]; $row.Mark.Stroke = Get-Brush $c[2]; $row.Mark.Data = [Windows.Media.Geometry]::Parse($c[3])
        $row.Name.FontWeight = if ($s.State -in 'run', 'ask') { 'SemiBold' } else { 'Normal' }
        $row.Note.Text = $s.Note; $row.Note.Visibility = if ($s.Note) { 'Visible' } else { 'Collapsed' }
        if ($s.State -in 'run', 'ask', 'fail') { $row.Root.BringIntoView() }
      }
    }
    $all = $got = $full = $part = 0.0
    foreach ($s in $state.Steps) {
      $over = $s.State -in 'done', 'skip'
      $all += $s.GB; $got += if ($over) { $s.GB } else { $s.Got }
      $full += $s.GB + 0.05; $part += if ($over) { $s.GB + 0.05 } else { $s.Got }
    }
    $part = if ($state.End -eq 'DONE') { 1 } else { [math]::Min(0.99, $part / $full) }
    $ui.Total.Value = $part; $ui.Percent.Text = ([math]::Floor($part * 100) / 100).ToString('P0', $culture)
    $ui.Sum.Text = if ($all -and $state.End -ne 'DONE') { L 'Download: {0}' (Size $all $got) } else { '' }
    $ui.Ask.Visibility = if ($state.Ask) { 'Visible' } else { 'Collapsed' }; $ui.AskText.Text = $state.Ask
    $ui.AskButtons.Visibility = if ($state.CanOpen) { 'Visible' } else { 'Collapsed' }; $ui.Skip.Visibility = if ($state.CanSkip) { 'Visible' } else { 'Collapsed' }; $ui.Skip.IsEnabled = -not $state.Skip
    $skipped = @($state.Steps | Where-Object { $_.State -eq 'skip' }).Count
    $ui.Heading.Text, $ui.Under.Text = if ($state.End -eq 'STOPPED') { (L 'Setup stopped'), $state.Reason }
      elseif ($state.End) { (L 'Your restaurant is ready'), "$(L 'From now on, open it with the Junior AI Restaurant icon on your desktop.')$(if ($skipped) { ' ' + (L 'What is marked yellow did not work. The restaurant works without it.') })`n$(L 'Keep "extra usage" turned off in the settings of your Claude account. This program can''t see that setting.')" }
      elseif ($state.Open) { (L 'Your restaurant is open'), (L 'You can already use it. The free local models are still downloading; keep this window open.') }
      else { (L 'Installing...'), (L 'You can keep using your computer. When a sign-in page opens, sign in there.') }
    $ui.Foot.Text = ''
    $bar = $frame.TaskbarItemInfo
    $bar.ProgressValue = $part; $bar.ProgressState = if ($state.End -eq 'STOPPED') { 'Error' } elseif ($state.End) { 'None' } elseif ($state.Ask) { 'Paused' } else { 'Normal' }
    if ($state.End -and $ui.Done.Visibility -ne 'Visible') {
      $ui.Done.Visibility = 'Visible'
      if ($skipped -or $state.End -eq 'STOPPED') { $ui.Log.Visibility = $ui.Retry.Visibility = 'Visible' }
      [void]$frame.Activate()  # Blinks in the taskbar if the user is busy with something else.
    }
    if ($state.Front) { $state.Front = $false; Show-Front }
  }
  function Show-Front {
    if ($frame.WindowState -eq 'Minimized') { $frame.WindowState = 'Normal' }
    $frame.Topmost = $true; $frame.Topmost = $false; [void]$frame.Activate()
  }

  Show-Page
  $frame.Icon = [Windows.Media.Imaging.BitmapImage]::new([uri]"$PSScriptRoot\simge.png"); $ui.Logo.Source = $frame.Icon
  $frame.Height = [math]::Min($frame.Height, [Windows.SystemParameters]::WorkArea.Height)
  $ui.Sum.Text = L 'Checking your computer...'
  $timer = New-Object Windows.Threading.DispatcherTimer; $timer.Interval = [timespan]::FromMilliseconds(250)
  $timer.Add_Tick({
    try { if ($bell.WaitOne(0)) { Show-Front }; if ($state) { Show-Work } } catch { Write-Host $_ }
  })
  $frame.Add_ContentRendered({
    if ($missing) { return }
    Show-Front
    Find-All
    if (-not $Yes) {  # What is installed already is ticked, so that its account is checked too.
      $script:GPT = $GPT -or -not $missing.GPT; $script:Antigravity = $Antigravity -or -not $missing.Antigravity; $script:Phone = $Phone -or -not $missing.Phone
    }
    Show-Choices
    if ($Yes) { Start-Work }
    $timer.Start()
  })
  $frame.Add_Closing({
    if ($state -and -not $state.End -and [Windows.MessageBox]::Show($frame, (L 'Setup is not finished. Close it anyway? If you open Install again later, it continues where it stopped.'), $frame.Title, 'YesNo', 'Question', 'No') -ne 'Yes') { $_.Cancel = $true }
  })
  [void]$frame.ShowDialog()
  if ($work) { $work.Stop() }  # Before the download is ended, or it would be started again.
  if ($state.Child -and -not $state.Child.HasExited) { $state.Child.Kill() }
  [Environment]::Exit(0)
}

# --- The work ------------------------------------------------------------------------
function Say($text) { Add-Content -LiteralPath $log -Value $text -Encoding UTF8 }
function Step($id, [scriptblock]$do, [switch]$Must) {
  $script:step = $Screen.Steps | Where-Object { $_.Id -eq $id }
  if (-not $step) { return }
  Say "$($step.Name)..."
  $step.State = 'run'
  try { & $do; $step.State = 'done' } catch {
    if ($Must) { $step.State = 'fail'; throw }
    $step.State = 'skip'; $step.Note = $_.Exception.Message
    Say "SKIPPED: $($step.Name): $($step.Note)"
  }
}
function Stop-Child($wait = 0) {
  $c = $Screen.Child; $Screen.Child = $null
  if ($c -and -not $c.WaitForExit($wait)) { $c.Kill() }
}
function Wait-User($text, [scriptblock]$ready, [scriptblock]$open, [switch]$Must) {  # Until the user has done what the yellow box says.
  Say "  Waiting for the user: $text"
  $Screen.CanOpen = $Screen.Again = [bool]$open; $Screen.CanSkip = -not $Must; $Screen.Skip = $false; $Screen.Ask = $text; $step.State = 'ask'
  $end = (Get-Date).AddMinutes(15)
  try {
    while (-not (& $ready)) {
      if ($Screen.Again) { $Screen.Again = $false; Stop-Child; $Screen.Child = & $open }
      if ($Screen.Skip) { throw (L 'Skipped.') }
      if ((Get-Date) -gt $end) { throw (L 'Nobody signed in for 15 minutes.') }
      Start-Sleep 1
    }
  } finally { $Screen.Ask = ''; $Screen.CanOpen = $false; $step.State = 'run'; Stop-Child 5000 }
  $Screen.Front = $true
}

function Read-Console {  # The lines around the cursor of the hidden console.
  $raw = $Host.UI.RawUI; $y = $raw.CursorPosition.Y; $width = $raw.BufferSize.Width
  $cells = $raw.GetBufferContents((New-Object Management.Automation.Host.Rectangle 0, ([math]::Max(0, $y - 8)), ($width - 1), ([math]::Min($raw.BufferSize.Height - 1, $y + 3))))
  $text = -join ($cells | ForEach-Object Character)
  for ($i = 0; $i -lt $text.Length; $i += $width) { $text.Substring($i, $width).Trim() }
}
function Read-Progress($gb, $percent) {  # From the program's own progress bar: "1.1 GB / 2.1 GB", from the Microsoft Store only "52%".
  $unit = @{ K = 1e-6; M = 1e-3; G = 1 }; $text = (Read-Console) -join "`n"
  $hit = [regex]::Matches($text, '([\d.,]+) ?([KMG])i?B ?/ ?([\d.,]+) ?([KMG])i?B') | Select-Object -Last 1
  if ($hit) {
    $got, $all = foreach ($i in 1, 3) { [double]($hit.Groups[$i].Value -replace ',', '.') * $unit[$hit.Groups[$i + 1].Value] }
    if ($all -gt $gb / 2) { return $got / $all * $gb }  # Smaller ones are lists and labels, not the program itself.
  } elseif ($percent) {
    $hit = [regex]::Matches($text, '(\d{1,3}) ?%') | Select-Object -Last 1
    if ($hit) { return [double]$hit.Groups[1].Value / 100 * $gb }
  }
}
function Watch-Program($gb, $program, $arguments, [scriptblock]$measure, [switch]$Stoppable) {  # Runs it in the hidden console and shows how far its download is.
  $before = $step.Got
  Clear-Host
  $p = Start-Process $program -ArgumentList $arguments -NoNewWindow -PassThru
  $null = $p.Handle  # Without this the exit code is lost.
  if ($Stoppable) { $Screen.Child = $p }
  do {
    $over = $p.WaitForExit(300)
    $got = if ($measure) { & $measure } else { Read-Progress $gb ("$arguments" -match 'msstore') }
    if ($got) { $step.Got = $before + [math]::Min($got, $gb) }
  } until ($over)
  if ($Stoppable) { $Screen.Child = $null }
  $step.Got = $before + $(if (-not $p.ExitCode) { $gb })
  if ($p.ExitCode) { Say "  $(Split-Path $program -Leaf) ended with code $($p.ExitCode): $(@(Read-Console | Where-Object { $_ } | Select-Object -Last 5) -join ' | ')" }
  $script:code = $p.ExitCode
}
function Install-Winget($gb, $id, $from = 'winget', $more = '', [switch]$Admin) {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {  # On a new Windows account it is there but not registered yet.
    try { Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe } catch { }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw (L 'winget is missing. Install "App Installer" from the Microsoft Store, then try again.') }
  }
  Say "  Installing $id"
  if ($Admin) { $Screen.Ask = L 'If Windows asks for permission, choose Yes. If you see no question, click the flashing shield in the taskbar.' }
  try { Watch-Program $gb 'winget' "install --id $id -e --source $from --silent --accept-source-agreements --accept-package-agreements $more" } finally { $Screen.Ask = '' }
}
function Install-Official($gb, $address, $file) {  # The publisher's own installer. It calls "exit", so it runs in a process of its own.
  Say "  Installing from $address"
  Watch-Program $gb 'powershell' "-NoProfile -ExecutionPolicy Bypass -Command `"`$ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'; irm $address | iex`"" {
    (Get-ChildItem $file -ErrorAction SilentlyContinue | ForEach-Object { ([IO.FileInfo]$_.FullName).Length } | Measure-Object -Maximum).Maximum / 1e9  # The folder's own list shows old sizes.
  }
}
function Assert-Here($found, $name) { if (-not $found) { throw (L '{0} could not be installed. Check your internet connection and try again.' $name) } }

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
function Connect-Account($member, $text, [scriptblock]$open) {
  if (-not (Test-Account $member) -and -not $hopeless) { Wait-User $text { (Test-Account $member) -or $hopeless } $open }
  if ($hopeless) { throw ($status -replace '^[^:]+: ') }  # The step already carries the name.
  Say "  $status"
}
function Get-Tailscale { try { (Read-Output $tailscale status --json) -join "`n" | ConvertFrom-Json } catch { $null } }
function Test-Ollama { try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $true } catch { $false } }

try {
  New-Item -ItemType Directory -Force $target | Out-Null
  if ($Screen.Round -eq 1) { Set-Content -LiteralPath $log -Value 'Junior AI Restaurant setup' -Encoding UTF8 }
  Say "$(Get-Date -Format 'yyyy-MM-dd HH:mm') Folder: $target"
  $env:RESTORAN_DIL = $Language  # What the restaurant's own commands print. The choice itself is saved below.
  Find-All

  Step 'Files' -Must {
    if ((Get-Free) -lt (Get-Needed)) { throw (L 'Not enough free space: {0} is needed on drive {1}.' (Size (Get-Needed)) $env:SystemDrive) }
    Get-ChildItem -LiteralPath $source -File -Force | Unblock-File
    if ($copy -and -not $Screen.Copied) {
      if (Test-Restaurant) { Wait-User (L 'The restaurant is open. Close its window and setup continues.') { -not (Test-Restaurant) } -Must }
      Get-ChildItem -LiteralPath $source -Force | Where-Object Name -NE '.git' | Copy-Item -Destination $target -Recurse -Force
      $Screen.Copied = $true
    }
    if (-not (Test-Edge)) { Install-Winget 0.2 'Microsoft.Edge' -Admin; Assert-Here (Test-Edge) 'Microsoft Edge' }
    if (-not $python) { Install-Winget 0.03 'Python.Python.3.13' -more '--scope user'; $script:python = Find-Python; Assert-Here $python 'Python' }
    Say "  Python: $python"
    Invoke-Restaurant language $Language | Out-Null
    if ($Chats -eq 'Disk') { Say "  $(Invoke-Restaurant chats disk)" }
  }
  Step 'Claude' -Must {
    if (-not $claude) { Install-Official 0.33 'https://claude.ai/install.ps1' "$env:USERPROFILE\.claude\downloads\claude-*"; $script:claude = Find-Claude; Assert-Here $claude 'Claude Code' }
    if ("$(Read-Output $claude --help)" -notmatch '--restricted') { Say '  Updating Claude Code'; & $claude update | Out-Host }
    if (-not (Test-Account 'opus')) {
      $text = L 'Sign in to Claude in your browser, with the account that has your paid plan. Setup then continues by itself.'
      Wait-User $text { (Test-Account 'opus') -or $(if ($status -notlike '*claude auth login*') { $Screen.Ask = "$text`n$($status -replace '^[^:]+: ')" }) } { Start-Process $claude -ArgumentList 'auth', 'login' -WindowStyle Hidden -PassThru } -Must
    }
    Say "  $status"
  }

  # Accounts, while the user is at the computer.
  Step 'Drive' {
    if (-not (Test-Drive)) {
      if (-not (Find-Drive)) { Install-Winget 0.28 'Google.GoogleDrive' -Admin }
      $drive = Find-Drive; Assert-Here $drive 'Google Drive'
      Wait-User (L 'Sign in to Google Drive. If you see no window, click the Drive icon next to the clock.') { Test-Drive } { Start-Process $drive }
    }
    Say "  $(Invoke-Restaurant chats drive)"
  }
  Step 'GPT' {
    if (-not (Test-ChatGpt)) { Install-Winget 1.9 '9PLM9XGG6VKS' 'msstore'; Assert-Here (Test-ChatGpt) 'ChatGPT' }
    Connect-Account 'gpt' (L 'Sign in to the ChatGPT app that has opened, then say "hello" to Codex in it once.') { Start-Process 'shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App' }
  }
  Step 'Antigravity' {
    if (-not (Find-Agy)) { Install-Official 0.34 'https://antigravity.google/cli/install.ps1' "$env:LOCALAPPDATA\antigravity\staging\agy.exe" }
    $agy = Find-Agy; Assert-Here $agy 'Antigravity'
    Connect-Account 'antigravity' (L 'Sign in to your Google account in the browser.') { Start-Process $agy -ArgumentList 'login' -WindowStyle Hidden -PassThru }
  }
  Step 'Phone' {
    $new = -not (Test-Path $tailscale)
    if ($new) { Install-Winget 0.17 'Tailscale.Tailscale' -Admin; Assert-Here (Test-Path $tailscale) 'Tailscale' }
    if ((Get-Tailscale).BackendState -ne 'Running') {
      $script:opened = $null
      Wait-User (L 'Sign in to Tailscale in your browser. A free account is enough.') {
        $s = Get-Tailscale
        if ($null -ne $opened -and $s.AuthURL -and $s.AuthURL -ne $opened) { $script:opened = $s.AuthURL; Start-Process $s.AuthURL }
        $s.BackendState -eq 'Running'
      } {  # The computer's name is visible to everyone in the internet address, so a new Tailscale gets a neutral one.
        $script:opened = ''
        Start-Process $tailscale -ArgumentList (@('up', '--timeout=15m') + @(if ($new) { '--hostname=restaurant' })) -WindowStyle Hidden -PassThru
      }
    }
    $step.Note = L 'Next: in the restaurant, click "{0}", then "{1}".' (L 'Connect a phone') (L 'Open to the internet')
    Say "  $($step.Note)"
  }

  Step 'Check' {
    $bad = @()
    if (-not (Test-Graphify)) {
      Say '  Installing graphify'
      Watch-Program 0.03 $python '-m pip install --quiet --disable-pip-version-check graphifyy==0.9.129'
      if (-not (Test-Graphify)) { $bad += L '{0} could not be installed. Check your internet connection and try again.' 'graphify' }
    }
    if ($copy -and -not $Screen.Tested) {
      foreach ($t in @($target, '-m', 'unittest', '-b', 'test_chefs'), @("$target\restoran", '-m', 'unittest', '-b')) {
        $where, $a = $t
        if ((Start-Process $python -ArgumentList $a -WorkingDirectory $where -WindowStyle Hidden -Wait -PassThru).ExitCode) { $bad += L 'The tests in {0} did not pass. The restaurant still opens; if something goes wrong, show this to your AI.' $where }
      }
      if (-not $bad) { $Screen.Tested = $true; Say '  The tests passed.' }
    }
    if ($bad) { throw ($bad -join "`n") }
  }
  Step 'Open' -Must {
    Invoke-Restaurant setup | ForEach-Object { Say "  $_" }  # The state of the team. Members whose account doesn't qualify are turned off.
    foreach ($v in 'OLLAMA_CONTEXT_LENGTH', 'OLLAMA_NO_CLOUD') { [Environment]::SetEnvironmentVariable($v, [Environment]::GetEnvironmentVariable($v, 'User')) }
    New-Link $desktop 'Junior AI Restaurant.lnk' ($python -replace 'python\.exe$', 'pythonw.exe') 'salon.py' "$target\restoran"
    if (-not (Test-Restaurant)) {
      Start-Process explorer.exe -ArgumentList "`"$desktop\Junior AI Restaurant.lnk`""
      if (-not (Wait-For { Test-Restaurant } 1)) { throw (L 'The restaurant did not open. Run "python sunucu.py" in the restoran folder and read the error.') }
    }
    $Screen.Open = $true
  }
  Step 'Local' {  # Takes longest; the restaurant can be used meanwhile.
    if (-not $ollama) { Install-Winget 2.1 'Ollama.Ollama'; $script:ollama = Find-Ollama; Assert-Here $ollama 'Ollama' }
    if (-not (Test-Ollama)) {
      Start-Process (Join-Path (Split-Path $ollama) 'ollama app.exe')
      if (-not (Wait-For { Test-Ollama } 2)) { throw (L '{0} did not open.' 'Ollama') }
    }
    foreach ($m in $models | Where-Object { -not (Test-Model $_) }) {
      Say "  Downloading $m"
      foreach ($i in 1..3) { Watch-Program $size[$m] $ollama "pull $m" -Stoppable; if (-not $code) { break } }  # An interrupted download continues where it stopped.
      if (-not (Test-Model $m)) { throw (L '{0} could not be downloaded. Check your internet connection and try again.' $m) }
    }
  }

  $skipped = @($Screen.Steps | Where-Object { $_.State -eq 'skip' } | ForEach-Object { $_.Name })
  Say $(if ($skipped) { "DONE, but these did not work: $($skipped -join ', '). The restaurant works without them. Open Install again to retry only what is missing." } else { 'DONE. Say "Hello" in the restaurant''s window to start.' })
  $Screen.End = 'DONE'
} catch {
  $Screen.Reason = $_.Exception.Message
  Say "STOPPED: $($Screen.Reason)"
  $Screen.End = 'STOPPED'
}
