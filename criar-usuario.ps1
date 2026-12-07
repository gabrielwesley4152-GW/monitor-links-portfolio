# Cria um usuario para acessar o monitor.
# Perfis:
#   Viewer = so visualiza o dashboard (recomendado para a maioria)
#   Editor = pode editar paineis e alertas
#   Admin  = tudo, inclusive gerenciar usuarios
# Uso: powershell -ExecutionPolicy Bypass -File .\criar-usuario.ps1

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
. (Join-Path $root 'scripts\senha.ps1')
$api = 'http://127.0.0.1:3000/api'

try { Invoke-RestMethod "$api/health" -TimeoutSec 5 | Out-Null }
catch { Write-Host 'O Grafana nao esta rodando. Rode iniciar.ps1 primeiro.' -ForegroundColor Red; exit 1 }

Write-Host '== Autenticacao do administrador =='
$adminPass = ConvertFrom-Secure (Read-Host 'Senha do admin do Grafana' -AsSecureString)
$auth = @{ Authorization = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("admin:$adminPass")) }
$adminPass = $null
try { Invoke-RestMethod "$api/user" -Headers $auth | Out-Null }
catch { Write-Host 'Senha do admin incorreta.' -ForegroundColor Red; exit 1 }

Write-Host ''
Write-Host '== Novo usuario =='
$nome  = Read-Host 'Nome completo'
$login = (Read-Host 'Login (ex: joao.silva)').Trim().ToLower()
$email = (Read-Host 'E-mail (opcional, Enter para pular)').Trim()
$perfil = Read-Host 'Perfil [1] Viewer (so ver)  [2] Editor  [3] Admin   (Enter = 1)'
$role = switch ($perfil) { '2' { 'Editor' } '3' { 'Admin' } default { 'Viewer' } }

if (-not $login) { Write-Host 'Login obrigatorio.' -ForegroundColor Red; exit 1 }

Write-Host "Senha para $login (12+ caracteres, maiuscula, minuscula, numero e simbolo):"
$senha = Read-SenhaForte
if (-not $senha) { exit 1 }

$body = @{ name = $nome; login = $login; password = $senha; OrgId = 1 }
if ($email) { $body.email = $email }
try {
    $u = Invoke-RestMethod -Method Post "$api/admin/users" -Headers $auth -ContentType 'application/json' -Body ($body | ConvertTo-Json)
} catch {
    $msg = $_.ErrorDetails.Message
    Write-Host "Erro ao criar usuario: $msg" -ForegroundColor Red
    exit 1
} finally { $senha = $null; $body = $null }

Invoke-RestMethod -Method Patch "$api/org/users/$($u.id)" -Headers $auth -ContentType 'application/json' -Body (@{ role = $role } | ConvertTo-Json) | Out-Null
Write-Host "Usuario '$login' criado com perfil $role." -ForegroundColor Green
