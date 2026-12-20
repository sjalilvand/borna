# برنا — اجراکننده پایدار بک‌اند FastAPI (بدون داکر)
# این فایل توسط deploy-borna.ps1 نصب و به‌صورت Scheduled Task اجرا می‌شود.
# در صورت توقف فرآیند، تا ۵ ثانیه بعد دوباره راه‌اندازی می‌شود.

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot          # پوشه نصب (والد پوشه deploy)
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'borna.log'

# --- پورت (از فایل deploy\port.txt خوانده می‌شود) ---
$Port = 8225
$portFile = Join-Path $PSScriptRoot 'port.txt'
if (Test-Path $portFile) {
    try { $Port = [int]((Get-Content $portFile -Raw).Trim()) } catch { $Port = 8225 }
}

# --- پایتون: اول venv، سپس مسیر ذخیره‌شده، سپس PATH ---
$py = $null
$venvPy = Join-Path $root '.venv\Scripts\python.exe'
if (Test-Path $venvPy) { $py = $venvPy }
if (-not $py) {
    $pyFile = Join-Path $PSScriptRoot 'python_path.txt'
    if (Test-Path $pyFile) {
        $p = (Get-Content $pyFile -Raw).Trim()
        if ($p -and (Test-Path $p)) { $py = $p }
    }
}
if (-not $py) {
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd) { $py = $cmd.Source }
}
if (-not $py) {
    Write-Output 'ERROR: python.exe پیدا نشد.'
    exit 1
}

# --- چرخش گزارش: بزرگ‌تر از ۵۰ مگابایت آرشیو می‌شود (حداکثر ۷ آرشیو) ---
function Rotate-Log {
    if ((Test-Path $log) -and ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 50MB)) {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        Move-Item -Force -Path $log -Destination ($log + '.' + $stamp + '.bak')
        Get-ChildItem -Path ($log + '.*.bak') -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            Select-Object -Skip 7 |
            ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
    }
}

function Get-TimeStamp {
    return Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
}

while ($true) {
    Rotate-Log
    Write-Output ('[' + (Get-TimeStamp) + '] شروع برنا: uvicorn app.main:app --host 0.0.0.0 --port ' + $Port)
    & $py -m uvicorn app.main:app --app-dir (Join-Path $root 'backend') --host 0.0.0.0 --port $Port *>> $log
    Write-Output ('[' + (Get-TimeStamp) + '] فرآیند پایان یافت؛ راه‌اندازی مجدد تا ۵ ثانیه دیگر')
    Start-Sleep -Seconds 5
}
