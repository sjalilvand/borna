<#
.SYNOPSIS
    برنا — استقرار خودکار روی Windows Server (بدون داکر)

.DESCRIPTION
    این اسکریپت همه‌چیز را روی سرور ویندوزی شما نصب و اجرا می‌کند:
      1) نصب Python 3.12 در صورت نبود (با winget یا نصب‌کننده python.org)
      2) دانلود آخرین نسخه کد برنا از GitHub (ZIP شاخه main)
      3) ساخت محیط مجازی پایتون و نصب وابستگی‌ها (دیتابیس: SQLite، بدون نیاز به Postgres)
      4) باز کردن پورت در فایروال ویندوز
      5) ثبت Scheduled Task برای اجرای خودکار پس از روشن شدن سرور + راه‌اندازی مجدد خودکار
      6) اجرای فوری سرویس و بررسی سلامت

    داده‌ها (backend\borna.db و backend\storage و logs) هنگام به‌روزرسانی حفظ می‌شوند؛
    برای به‌روزرسانی کافی است همین اسکریپت را دوباره اجرا کنید.

.EXAMPLE
    .\deploy-borna.ps1 -Port 8225

.EXAMPLE
    .\deploy-borna.ps1 -Uninstall

.NOTES
    باید با Run as Administrator اجرا شود.
    در Windows PowerShell 5.1 و PowerShell 7+ کار می‌کند.
#>
#Requires -RunAsAdministrator
param(
    [int]$Port = 8225,
    [string]$InstallDir = 'C:\Borna',
    [string]$Repo = 'sjalilvand/borna',
    [string]$Branch = 'main',
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$TaskName     = 'BornaServer'
$FirewallName = 'Borna HTTP ' + $Port
$ZipUrl       = 'https://codeload.github.com/' + $Repo + '/zip/refs/heads/' + $Branch

function Info { param($m) Write-Host ('[برنا] ' + $m) -ForegroundColor Cyan }

# ---------- حذف کامل ----------
if ($Uninstall) {
    Info 'توقف و حذف سرویس برنا...'
    Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue | Stop-ScheduledTask -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Remove-NetFirewallRule -DisplayName $FirewallName -ErrorAction SilentlyContinue
    if (Test-Path $InstallDir) {
        Remove-Item -Path $InstallDir -Recurse -Force
        Info ('پوشه ' + $InstallDir + ' حذف شد.')
    }
    Info 'حذف کامل انجام شد.'
    exit 0
}

# ---------- 1) پایتون ----------
Info 'بررسی پایتون...'
$PyExe = $null
$cands = @(
    'C:\Program Files\Python312\python.exe',
    'C:\Program Files\Python311\python.exe',
    'C:\Program Files\Python310\python.exe'
)
if ($env:LOCALAPPDATA) {
    $cands = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe')
    ) + $cands
}
foreach ($c in $cands) {
    if (Test-Path $c) { $PyExe = $c; break }
}
if (-not $PyExe) {
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd -and ($cmd.Source -notlike '*WindowsApps*')) { $PyExe = $cmd.Source }
}

if (-not $PyExe) {
    Info 'پایتون نصب نیست؛ نصب Python 3.12 آغاز می‌شود (چند دقیقه طول می‌کشد)...'
    $installed = $false
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if ($winget) {
        Info 'نصب با winget...'
        try {
            & winget install --id Python.Python.3.12 --scope machine --silent --accept-package-agreements --accept-source-agreements | Out-Null
            if ($LASTEXITCODE -eq 0) { $installed = $true }
        } catch { $installed = $false }
    }
    if (-not $installed) {
        Info 'نصب مستقیم با نصب‌کننده python.org...'
        $installer = Join-Path $env:TEMP 'python-3.12.10-amd64.exe'
        Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile $installer -UseBasicParsing
        Start-Process -FilePath $installer -ArgumentList '/quiet', 'InstallAllUsers=1', 'PrependPath=1', 'Include_launcher=1' -Wait
    }
    foreach ($c in @('C:\Program Files\Python312\python.exe', 'C:\Program Files\Python311\python.exe')) {
        if (Test-Path $c) { $PyExe = $c; break }
    }
    if (-not $PyExe) {
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($cmd -and ($cmd.Source -notlike '*WindowsApps*')) { $PyExe = $cmd.Source }
    }
}
if (-not $PyExe) {
    throw 'پایتون پیدا یا نصب نشد. Python 3.12 را از python.org دستی نصب کنید و اسکریپت را دوباره اجرا کنید.'
}
Info ('پایتون: ' + $PyExe)
& $PyExe --version

# ---------- 2) دانلود کد ----------
Info ('دانلود آخرین نسخه برنا از GitHub (شاخه ' + $Branch + ')...')
$zip = Join-Path $env:TEMP ('borna-' + $Branch + '.zip')
Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing
$tmpExtract = Join-Path $env:TEMP 'borna-extract'
if (Test-Path $tmpExtract) { Remove-Item -Path $tmpExtract -Recurse -Force }
Expand-Archive -Path $zip -DestinationPath $tmpExtract -Force
$src = Get-ChildItem -Path $tmpExtract -Directory | Select-Object -First 1
Info ('نسخه دانلودشده: ' + $src.Name)

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
# کپی بدون حذف داده‌ها: borna.db ، storage ، .venv و logs دست‌نخورده می‌مانند
Copy-Item -Path (Join-Path $src.FullName '*') -Destination $InstallDir -Recurse -Force

# ---------- 3) محیط مجازی و وابستگی‌ها ----------
$VenvDir = Join-Path $InstallDir '.venv'
$VenvPy  = Join-Path $VenvDir 'Scripts\python.exe'
if (-not (Test-Path $VenvPy)) {
    Info 'ساخت محیط مجازی پایتون...'
    & $PyExe -m venv $VenvDir
}
Info 'نصب وابستگی‌ها (فقط چند بسته، بدون داکر و بدون Postgres)...'
& $VenvPy -m pip install --upgrade pip --quiet
& $VenvPy -m pip install --quiet --disable-pip-version-check -r (Join-Path $InstallDir 'backend\requirements-deploy.txt')

# ---------- 4) تنظیم پورت و مسیر پایتون برای اجراکننده ----------
Set-Content -Path (Join-Path $InstallDir 'deploy\port.txt') -Value $Port -Encoding Ascii
Set-Content -Path (Join-Path $InstallDir 'deploy\python_path.txt') -Value $VenvPy -Encoding Ascii

# ---------- 5) فایروال ----------
Info ('باز کردن پورت ' + $Port + ' در فایروال ویندوز...')
if (-not (Get-NetFirewallRule -DisplayName $FirewallName -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $FirewallName -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Any | Out-Null
    Info ('قانون فایروال «' + $FirewallName + '» ساخته شد.')
} else {
    Info 'قانون فایروال از قبل موجود است.'
}

# ---------- 6) Scheduled Task (اجرای خودکار پس از راه‌اندازی سرور) ----------
Info 'ثبت سرویس اجرای خودکار (Scheduled Task)...'
Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue | Stop-ScheduledTask -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + (Join-Path $InstallDir 'deploy\run.ps1') + '"') `
    -WorkingDirectory $InstallDir
$trigger   = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings  = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Info ('Scheduled Task «' + $TaskName + '» ثبت شد (اجرای خودکار پس از هر بار روشن شدن سرور).')

# ---------- 7) اجرای فوری و بررسی سلامت ----------
Info 'راه‌اندازی برنا...'
Start-ScheduledTask -TaskName $TaskName

$health = $null
for ($i = 0; $i -lt 24; $i++) {
    Start-Sleep -Seconds 5
    try {
        $health = Invoke-RestMethod -Uri ('http://127.0.0.1:' + $Port + '/api/v1/health') -TimeoutSec 4
        break
    } catch { }
}

Write-Host ''
if ($health -and $health.status -eq 'ok') {
    Info 'برنا با موفقیت اجرا شد!'
    Write-Host ''
    Write-Host ('  پوسته برنا (اصلی)    : http://127.0.0.1:' + $Port + '/') -ForegroundColor Green
    Write-Host ('  پوسته راهبر React    : http://127.0.0.1:' + $Port + '/shell/') -ForegroundColor Green
    Write-Host ('  مستندات API          : http://127.0.0.1:' + $Port + '/docs') -ForegroundColor Green
    Write-Host ''
    Write-Host ('  از سایر رایانه‌ها روی شبکه/اینترنت:  http://<IP-این-سرور>:' + $Port + '/')
    Write-Host ('  گزارش اجرا: ' + (Join-Path $InstallDir 'logs\borna.log'))
    Write-Host ''
    Write-Host '  نکته امنیتی: سرویس روی HTTP بدون احراز هویت است؛ توصیه می‌شود در فایروال،'
    Write-Host '  دسترسی به این پورت را به IPهای سازمان محدود کنید.'
} else {
    Write-Warning 'بررسی سلامت ناموفق بود؛ ۲۰ خط آخر گزارش:'
    Get-Content -Path (Join-Path $InstallDir 'logs\borna.log') -Tail 20 -ErrorAction SilentlyContinue
    Write-Host ''
    Write-Host ('  برای تلاش مجدد:  Start-ScheduledTask ' + $TaskName)
}
