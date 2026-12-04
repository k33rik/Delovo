# Запуск «Делово» для разработки: Mailpit (почта) и сервер Django.
# Использование: .\start_dev.ps1
# Путь к Mailpit можно задать переменной окружения MAILPIT_EXE.

$mailpit = if ($env:MAILPIT_EXE) { $env:MAILPIT_EXE } else { Join-Path $env:USERPROFILE 'Desktop\mailpit\mailpit.exe' }
# Письма хранятся в mailpit.db рядом с mailpit.exe, поэтому не пропадают при перезапуске Mailpit.
$mailpitDb = Join-Path (Split-Path $mailpit) 'mailpit.db'

function Test-Port([int]$port) {
    $client = New-Object Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $port); return $true } catch { return $false } finally { $client.Dispose() }
}

if (Test-Port 1025) {
    Write-Host 'Mailpit уже запущен: письма — http://127.0.0.1:8025'
} elseif (Test-Path $mailpit) {
    Start-Process -FilePath $mailpit -WorkingDirectory (Split-Path $mailpit) -ArgumentList '--database', "`"$mailpitDb`""
    Write-Host 'Mailpit запущен в отдельном окне: письма — http://127.0.0.1:8025'
} else {
    Write-Warning "Mailpit не найден: $mailpit. Письма отправляться не будут. Укажите путь в MAILPIT_EXE."
}

Set-Location $PSScriptRoot
Write-Host 'Сайт: http://127.0.0.1:8000  (остановить — Ctrl+C)'
& .\.venv\Scripts\python manage.py runserver
