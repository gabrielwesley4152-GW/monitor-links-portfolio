# Funcoes compartilhadas para ler senhas sem exibir na tela.

function ConvertFrom-Secure([Security.SecureString]$s) {
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

function Test-SenhaForte([string]$p) {
    $erros = @()
    if ($p.Length -lt 12)          { $erros += 'minimo de 12 caracteres' }
    if ($p -cnotmatch '[A-Z]')     { $erros += 'uma letra maiuscula' }
    if ($p -cnotmatch '[a-z]')     { $erros += 'uma letra minuscula' }
    if ($p -notmatch '[0-9]')      { $erros += 'um numero' }
    if ($p -notmatch '[^A-Za-z0-9]') { $erros += 'um simbolo (ex: ! @ # $ %)' }
    return $erros
}

# Pede a senha duas vezes, valida e devolve em texto (ou $null se cancelar)
function Read-SenhaForte {
    for ($i = 0; $i -lt 3; $i++) {
        $a = ConvertFrom-Secure (Read-Host 'Senha' -AsSecureString)
        $b = ConvertFrom-Secure (Read-Host 'Repita a senha' -AsSecureString)
        if ($a -ne $b) { Write-Host 'As senhas nao conferem.' -ForegroundColor Yellow; continue }
        $faltando = Test-SenhaForte $a
        if ($faltando) { Write-Host ('Senha fraca. Falta: ' + ($faltando -join ', ')) -ForegroundColor Yellow; continue }
        return $a
    }
    Write-Host 'Cancelado.' -ForegroundColor Red
    return $null
}
