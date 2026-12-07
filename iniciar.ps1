# Inicia blackbox_exporter, Prometheus e Grafana em segundo plano.

$root = $PSScriptRoot
$bin  = Join-Path $root 'bin'

if (-not (Test-Path (Join-Path $bin 'grafana'))) {
    Write-Host 'ERRO: rode instalar.ps1 primeiro.' -ForegroundColor Red
    exit 1
}

$env:MONITOR_HOME = $root.Replace('\', '/')

# Senha do e-mail (SMTP): lida de config\smtp_senha.txt, nunca gravada no grafana.ini
$senhaFile = Join-Path $root 'config\smtp_senha.txt'
if ((Test-Path $senhaFile) -and (Get-Item $senhaFile).Length -gt 0) {
    $env:GF_SMTP_PASSWORD = (Get-Content $senhaFile -Raw).Trim()
} else {
    Write-Host '[!] config\smtp_senha.txt vazio: alertas por e-mail nao vao funcionar.' -ForegroundColor Yellow
}
$logs = Join-Path $root 'data\logs'
New-Item -ItemType Directory -Force $logs, (Join-Path $root 'data\prometheus'), (Join-Path $root 'data\grafana') | Out-Null

function Start-Bg($name, $exe, $argList, $wd) {
    if (Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($exe)) -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
        Write-Host "[ok] $name ja esta rodando"; return
    }
    Start-Process -FilePath $exe -ArgumentList $argList -WorkingDirectory $wd -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "$name.out.log") -RedirectStandardError (Join-Path $logs "$name.log")
    Write-Host "[ok] $name iniciado"
}

$cfg = Join-Path $root 'config'

Start-Bg 'blackbox' (Join-Path $bin 'blackbox\blackbox_exporter.exe') @(
    "--config.file=`"$cfg\blackbox.yml`"",
    '--web.listen-address=127.0.0.1:9115'
) $root

Start-Bg 'prometheus' (Join-Path $bin 'prometheus\prometheus.exe') @(
    "--config.file=`"$cfg\prometheus.yml`"",
    "--storage.tsdb.path=`"$root\data\prometheus`"",
    '--storage.tsdb.retention.time=180d',
    '--web.listen-address=127.0.0.1:9090',
    '--web.enable-lifecycle'
) $root

$g = Join-Path $bin 'grafana'
$gexe = Join-Path $g 'bin\grafana.exe'
$gargs = @('server', "--homepath=`"$g`"", "--config=`"$cfg\grafana.ini`"")
if (-not (Test-Path $gexe)) { $gexe = Join-Path $g 'bin\grafana-server.exe'; $gargs = $gargs[1..2] }
Start-Bg 'grafana' $gexe $gargs $g

# Coletor Meraki (status, perda e latencia de cada WAN). So sobe se houver chave da API.
$chave = Join-Path $cfg 'meraki_api_key.txt'
$meraki = Join-Path $root 'scripts\meraki_exporter.py'
if ((Test-Path $chave) -and (Get-Item $chave).Length -gt 0) {
    $rodando = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object { $_.CommandLine -like '*meraki_exporter.py*' }
    if ($rodando) { Write-Host '[ok] meraki ja esta rodando' }
    else {
        $py = (Get-Command python -ErrorAction SilentlyContinue).Source
        if ($py) {
            Start-Process -FilePath $py -ArgumentList @('-I', "`"$meraki`"") -WorkingDirectory $root -WindowStyle Hidden `
                -RedirectStandardOutput (Join-Path $logs 'meraki.out.log') -RedirectStandardError (Join-Path $logs 'meraki.log')
            Write-Host '[ok] meraki iniciado'
        } else { Write-Host '[!] Python nao encontrado: coletor Meraki nao iniciado.' -ForegroundColor Yellow }
    }
} else {
    Write-Host '[!] config\meraki_api_key.txt vazio: links OperadoraA/OperadoraB da AL nao serao coletados.' -ForegroundColor Yellow
}

$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.*' } | Select-Object -First 1).IPAddress
Write-Host ''
Write-Host "Dashboard neste PC:   http://localhost:3000"
Write-Host "Dashboard na rede:    http://${ip}:3000"
Write-Host 'Acesso somente com login. Novos usuarios: criar-usuario.ps1'
Write-Host "Logs em: $logs"
