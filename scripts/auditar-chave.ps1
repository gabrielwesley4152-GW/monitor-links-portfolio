# Auditoria: procura copias da chave do Meraki fora do lugar certo.
# NUNCA mostra a chave: so compara e lista ONDE ela aparece.
# Uso: powershell -ExecutionPolicy Bypass -File scripts\auditar-chave.ps1

$raiz  = Split-Path $PSScriptRoot -Parent
$arqChave = Join-Path $raiz 'config\meraki_api_key.txt'
if (-not (Test-Path $arqChave)) { Write-Host 'Sem arquivo de chave.'; exit }
$chave = ([IO.File]::ReadAllText($arqChave)).TrimStart([char]0xFEFF).Trim()
if ($chave.Length -ne 40) { Write-Host 'Arquivo de chave vazio ou invalido.'; $chave = $null; exit }

$achados = New-Object System.Collections.Generic.List[string]
function Testar($onde, $texto) { if ($texto -and $texto.IndexOf($chave, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $achados.Add($onde) } }

# 1) arquivos de texto em pastas onde ela poderia ter sido colada/salva
$pastas = @(
  $raiz,
  "$env:USERPROFILE\Desktop", "$env:USERPROFILE\Downloads", "$env:USERPROFILE\Documents",
  $env:TEMP,
  "$env:APPDATA\Microsoft\Windows\PowerShell\PSReadLine",
  "$env:LOCALAPPDATA\Packages\Microsoft.WindowsNotepad_8wekyb3d8bbwe\LocalState",
  "$env:USERPROFILE\.claude\projects"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique
$vistos = 0
foreach ($p in $pastas) {
  Get-ChildItem $p -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Length -lt 20MB -and $_.FullName -ne $arqChave -and $_.FullName -notlike "$raiz\bin\*" -and $_.FullName -notlike "$raiz\data\prometheus\*" } |
    ForEach-Object {
      $vistos++
      try {
        $b = [IO.File]::ReadAllBytes($_.FullName)
        Testar $_.FullName ([Text.Encoding]::UTF8.GetString($b))
        Testar "$($_.FullName) (UTF-16)" ([Text.Encoding]::Unicode.GetString($b))
      } catch {}
    }
}

# 2) area de transferencia atual
try { Add-Type -AssemblyName System.Windows.Forms; Testar 'AREA DE TRANSFERENCIA (Ctrl+V)' ([Windows.Forms.Clipboard]::GetText()) } catch {}

# 3) linha de comando de processos em execucao
Get-CimInstance Win32_Process | ForEach-Object { Testar "processo $($_.Name) pid $($_.ProcessId)" $_.CommandLine }

# 4) variaveis de ambiente
Get-ChildItem Env: | ForEach-Object { Testar "variavel de ambiente $($_.Name)" $_.Value }

# 5) o que os servicos do monitor expoem
foreach ($u in 'http://127.0.0.1:9822/metrics', 'http://127.0.0.1:9090/api/v1/label/__name__/values') {
  try { Testar "resposta de $u" (Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 5).Content } catch {}
}

$chave = $null
[GC]::Collect()
Write-Host "Arquivos verificados: $vistos"
if ($achados.Count) { Write-Host "CHAVE ENCONTRADA FORA DO LUGAR ($($achados.Count)):" -ForegroundColor Red; $achados | ForEach-Object { "  - $_" } }
else { Write-Host 'Nenhuma copia da chave encontrada fora de config\meraki_api_key.txt.' -ForegroundColor Green }
