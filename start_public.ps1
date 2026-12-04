# Показ «Делово» в интернете через ngrok: сайт в боевом режиме (DEBUG=0) + туннель.
# Использование: powershell -ExecutionPolicy Bypass -File .\start_public.ps1
# Перед первым запуском: установить ngrok и один раз выполнить  ngrok config add-authtoken <ваш токен>.
# Обычный сервер (start_dev.ps1) перед этим остановите: оба занимают порт 8000.
# Постоянный адрес ngrok (Domains в личном кабинете) можно задать переменной NGROK_DOMAIN.

Set-Location $PSScriptRoot

# ngrok ищется в NGROK_EXE, затем в Desktop\ngrok\ngrok.exe, затем в PATH.
$ngrok = if ($env:NGROK_EXE) { $env:NGROK_EXE } else { Join-Path $env:USERPROFILE 'Desktop\ngrok\ngrok.exe' }
if (-not (Test-Path $ngrok)) { $ngrok = (Get-Command ngrok -ErrorAction SilentlyContinue).Source }
if (-not $ngrok) {
    Write-Warning 'ngrok не найден. Положите ngrok.exe в Desktop\ngrok и выполните: ngrok config add-authtoken <ваш токен>.'
    exit 1
}

function Test-Port([int]$port) {
    $client = New-Object Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $port); return $true } catch { return $false } finally { $client.Dispose() }
}

if (Test-Port 8000) {
    Write-Warning 'Порт 8000 занят — вероятно, запущен start_dev.ps1. Остановите его (Ctrl+C в его окне) и запустите этот скрипт снова.'
    exit 1
}

# Письма по-прежнему уходят в Mailpit (http://127.0.0.1:8025), настоящим адресатам — нет.
$mailpit = if ($env:MAILPIT_EXE) { $env:MAILPIT_EXE } else { Join-Path $env:USERPROFILE 'Desktop\mailpit\mailpit.exe' }
$mailpitDb = Join-Path (Split-Path $mailpit) 'mailpit.db'  # тот же файл писем, что в start_dev.ps1
if (-not (Test-Port 1025) -and (Test-Path $mailpit)) {
    Start-Process -FilePath $mailpit -WorkingDirectory (Split-Path $mailpit) -ArgumentList '--database', "`"$mailpitDb`""
}
$env:DJANGO_EMAIL_HOST = '127.0.0.1'
$env:DJANGO_EMAIL_PORT = '1025'

# Секретный ключ создаётся один раз и хранится в secret_key.local.txt (в .gitignore).
$keyFile = Join-Path $PSScriptRoot 'secret_key.local.txt'
if (-not (Test-Path $keyFile)) {
    & .\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(50))" | Set-Content $keyFile -Encoding ascii
}
$env:DJANGO_SECRET_KEY = (Get-Content $keyFile -TotalCount 1).Trim()
$env:DJANGO_DEBUG = '0'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1,.ngrok-free.app,.ngrok-free.dev,.ngrok.app,.ngrok.dev'
$env:DJANGO_CSRF_TRUSTED_ORIGINS = 'https://*.ngrok-free.app,https://*.ngrok-free.dev,https://*.ngrok.app,https://*.ngrok.dev'
$env:DJANGO_PROXY_HTTPS = '1'

$ngrokArgs = @('http', '8000')
if ($env:NGROK_DOMAIN) { $ngrokArgs += "--url=$env:NGROK_DOMAIN" }
Start-Process -FilePath $ngrok -ArgumentList $ngrokArgs

$url = $null
for ($i = 0; $i -lt 15 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    try {
        $tunnels = Invoke-RestMethod -Uri 'http://127.0.0.1:4040/api/tunnels' -TimeoutSec 2
        $url = ($tunnels.tunnels | Where-Object { $_.public_url -like 'https://*' } | Select-Object -First 1).public_url
    } catch {}
}
if ($url) {
    Write-Host "Сайт в интернете: $url"
} else {
    Write-Warning 'ngrok не сообщил адрес — посмотрите его окно (там может быть ошибка входа или блокировка).'
}
Write-Host 'Локально: http://127.0.0.1:8000  (остановить — Ctrl+C здесь и закрыть окно ngrok)'

# --insecure: при DEBUG=0 runserver сам статику не раздаёт; для показа этого достаточно.
& .\.venv\Scripts\python manage.py runserver --insecure
