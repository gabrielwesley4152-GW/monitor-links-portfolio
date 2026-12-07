# Grava a chave da API do Meraki com seguranca e liga o coletor.
# - a chave e digitada/colada num campo oculto (nao aparece na tela nem no historico);
# - confere o formato (40 caracteres hexadecimais) antes de gravar;
# - grava so a chave, sem BOM, e deixa o arquivo legivel apenas pelo seu usuario, SYSTEM e Administradores.
# Uso (PowerShell normal, NESTE PC):  powershell -ExecutionPolicy Bypass -File .\definir-chave-meraki.ps1

$arq = Join-Path $PSScriptRoot 'config\meraki_api_key.txt'

Write-Host 'Cole a chave da API do Meraki (Ctrl+V ou botao direito) e tecle Enter. Ela nao aparece na tela.'
$seg = Read-Host 'Chave' -AsSecureString
$b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($seg)
try { $chave = ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($b)).Trim() }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }

if ($chave -notmatch '^[0-9a-fA-F]{40}$') {
    Write-Host "Isso nao parece uma chave do Meraki (deveria ter 40 caracteres 0-9/a-f; recebi $($chave.Length)). Nada foi gravado." -ForegroundColor Red
    $chave = $null; exit 1
}

# recria o arquivo com a permissao restrita e grava a chave sem BOM
if (Test-Path $arq) { Remove-Item $arq -Force }
New-Item -ItemType File $arq | Out-Null
icacls $arq /inheritance:r /grant:r "${env:USERDOMAIN}\${env:USERNAME}:(M)" "*S-1-5-18:(R)" "*S-1-5-32-544:(F)" | Out-Null
[IO.File]::WriteAllText($arq, $chave, (New-Object Text.UTF8Encoding $false))
$chave = $null
Write-Host 'Chave gravada e protegida.' -ForegroundColor Green

# religa o monitor (inclui o coletor do Meraki) pela tarefa agendada, independente desta janela
& (Join-Path $PSScriptRoot 'parar.ps1') | Out-Null
Start-ScheduledTask -TaskName 'MonitorLinks-Login'
Write-Host 'Monitor reiniciado. Em 1 a 2 minutos os links das operadoras aparecem no painel.'
