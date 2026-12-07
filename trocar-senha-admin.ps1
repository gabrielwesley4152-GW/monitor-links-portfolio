# Troca a senha do usuario "admin" do Grafana.
# A senha e digitada aqui (oculta) e passada ao Grafana pela entrada padrao,
# sem aparecer na tela, em arquivo ou na lista de processos.
# Uso: powershell -ExecutionPolicy Bypass -File .\trocar-senha-admin.ps1

$root = $PSScriptRoot
. (Join-Path $root 'scripts\senha.ps1')

Write-Host 'Nova senha do admin (12+ caracteres, com maiuscula, minuscula, numero e simbolo).'
$senha = Read-SenhaForte
if (-not $senha) { exit 1 }

$env:MONITOR_HOME = $root.Replace('\', '/')
$g = Join-Path $root 'bin\grafana'
# O pipe do PowerShell adiciona quebra de linha e o Grafana grava junto na senha.
# Por isso a senha vai por um arquivo temporario exato, apagado logo em seguida.
$tmp = [IO.Path]::GetTempFileName()
try {
    [IO.File]::WriteAllText($tmp, $senha, (New-Object Text.UTF8Encoding $false))
    $p = Start-Process (Join-Path $g 'bin\grafana.exe') -NoNewWindow -Wait -PassThru `
        -ArgumentList 'cli', "--homepath=`"$g`"", "--config=`"$root\config\grafana.ini`"", 'admin', 'reset-admin-password', '--password-from-stdin' `
        -RedirectStandardInput $tmp -RedirectStandardOutput "$tmp.out" -RedirectStandardError "$tmp.err"
} finally {
    $senha = $null
    Remove-Item $tmp, "$tmp.out", "$tmp.err" -Force -ErrorAction SilentlyContinue
}

if ($p.ExitCode -eq 0) {
    Write-Host 'Senha do admin alterada.' -ForegroundColor Green
} else {
    Write-Host 'Falhou ao alterar a senha (veja a mensagem acima).' -ForegroundColor Red
}
