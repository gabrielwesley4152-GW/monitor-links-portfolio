# Baixa Prometheus, blackbox_exporter e Grafana (versoes oficiais para Windows)
# para a pasta bin\ deste projeto. Nao instala nada no sistema.
# Uso: powershell -ExecutionPolicy Bypass -File .\instalar.ps1

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'

$root = $PSScriptRoot
$bin  = Join-Path $root 'bin'
$tmp  = Join-Path $root 'bin\_download'
New-Item -ItemType Directory -Force $bin, $tmp | Out-Null
New-Item -ItemType Directory -Force (Join-Path $root 'data\prometheus'), (Join-Path $root 'data\grafana') | Out-Null

function Get-LatestTag($repo, $fallback) {
    try {
        $r = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers @{ 'User-Agent' = 'monitor-links-installer' }
        return $r.tag_name.TrimStart('v')
    } catch {
        Write-Host "  (nao consegui consultar a versao mais nova de $repo, usando $fallback)"
        return $fallback
    }
}

function Install-Zip($name, $url, $dest) {
    if (Test-Path $dest) { Write-Host "[ok] $name ja instalado em $dest"; return }
    $zip = Join-Path $tmp "$name.zip"
    Write-Host "[..] Baixando $name"
    Write-Host "     $url"
    Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
    $ex = Join-Path $tmp $name
    if (Test-Path $ex) { Remove-Item $ex -Recurse -Force }
    Expand-Archive $zip -DestinationPath $ex -Force
    $inner = Get-ChildItem $ex -Directory | Select-Object -First 1
    Move-Item $inner.FullName $dest
    Remove-Item $zip, $ex -Recurse -Force
    Write-Host "[ok] $name instalado"
}

$promVer = Get-LatestTag 'prometheus/prometheus' '3.5.0'
$bbVer   = Get-LatestTag 'prometheus/blackbox_exporter' '0.27.0'
$grafVer = Get-LatestTag 'grafana/grafana' '12.0.2'

Install-Zip 'prometheus' "https://github.com/prometheus/prometheus/releases/download/v$promVer/prometheus-$promVer.windows-amd64.zip" (Join-Path $bin 'prometheus')
Install-Zip 'blackbox'   "https://github.com/prometheus/blackbox_exporter/releases/download/v$bbVer/blackbox_exporter-$bbVer.windows-amd64.zip" (Join-Path $bin 'blackbox')
Install-Zip 'grafana'    "https://dl.grafana.com/oss/release/grafana-$grafVer.windows-amd64.zip" (Join-Path $bin 'grafana')

Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host ''
Write-Host 'Instalacao concluida. Agora rode iniciar.ps1 como Administrador.'
