# Aplica a identidade visual do Monitor de Links no Grafana:
#  - logo (menu e login), icone da aba, icone de atalho e fundo do login;
#  - nome "Monitor de Links" no lugar de "Grafana" e "Welcome to Grafana".
# Guarda os arquivos originais em bin\grafana\_original (uma vez) e pode desfazer.
# Rode de novo depois de atualizar o Grafana (a atualizacao traz os arquivos originais de volta).
#
# Uso:  powershell -ExecutionPolicy Bypass -File .\personalizar-visual.ps1
#       powershell -ExecutionPolicy Bypass -File .\personalizar-visual.ps1 -Desfazer

param([switch]$Desfazer)

$raiz = $PSScriptRoot
$pub  = Join-Path $raiz 'bin\grafana\public'
$orig = Join-Path $raiz 'bin\grafana\_original'
$marca = Join-Path $raiz 'branding'

$TITULO    = 'Monitor de Links'
$SUBTITULO = "Empresa $([char]0xB7) links das unidades"   # acentos por codigo: o arquivo fica so com ASCII

$imagens = @{
  'img\grafana_icon.svg'              = 'logo.svg'
  'img\grafana_mask_icon.svg'         = 'logo-mascara.svg'
  'img\grafana_mask_icon_white.svg'   = 'logo-mascara.svg'
  'img\login_background_dark.svg'     = 'fundo-login.svg'
  'img\login_background_light.svg'    = 'fundo-login.svg'
  'img\g8_login_dark.svg'             = 'fundo-login.svg'
  'img\g8_login_light.svg'            = 'fundo-login.svg'
  'img\fav32.png'                     = 'fav32.png'
  'img\apple-touch-icon.png'          = 'apple-touch-icon.png'
  # modelo dos e-mails de alerta (portugues, sem imagens externas, sem marca do Grafana)
  'emails\ng_alert_notification.html' = 'emails\ng_alert_notification.html'
  'emails\ng_alert_notification.txt'  = 'emails\ng_alert_notification.txt'
}
$textoOriginal = 'static AppTitle="Grafana";static LoginTitle="Welcome to Grafana";static HideEdition=!1;static GetLoginSubTitle=()=>null'
$textoNovo     = "static AppTitle=""$TITULO"";static LoginTitle=""$TITULO"";static HideEdition=!0;static GetLoginSubTitle=()=>""$SUBTITULO"""

function Copia-Original($rel) {
  $de = Join-Path $pub $rel; $para = Join-Path $orig $rel
  if ((Test-Path $de) -and -not (Test-Path $para)) { New-Item -ItemType Directory -Force (Split-Path $para) | Out-Null; Copy-Item $de $para }
}

# ---------------------------------------------------------------- desfazer
if ($Desfazer) {
  if (-not (Test-Path $orig)) { Write-Host 'Nada para desfazer.'; exit }
  Get-ChildItem $orig -Recurse -File | ForEach-Object { Copy-Item $_.FullName (Join-Path $pub $_.FullName.Substring($orig.Length + 1)) -Force }
  Write-Host 'Visual original do Grafana restaurado. Reinicie o Grafana (parar.ps1 + iniciar.ps1) e recarregue a pagina com Ctrl+F5.'
  exit
}

# ---------------------------------------------------------------- icones PNG a partir do desenho
Add-Type -AssemblyName System.Drawing
function Desenha-Icone($arquivo, $tam) {
  $bmp = New-Object Drawing.Bitmap $tam, $tam
  $g = [Drawing.Graphics]::FromImage($bmp); $g.SmoothingMode = 'AntiAlias'; $g.Clear([Drawing.Color]::Transparent)
  $s = $tam / 64.0; $r = 14 * $s * 2
  $caminho = New-Object Drawing.Drawing2D.GraphicsPath
  $caminho.AddArc(0, 0, $r, $r, 180, 90); $caminho.AddArc($tam - $r, 0, $r, $r, 270, 90)
  $caminho.AddArc($tam - $r, $tam - $r, $r, $r, 0, 90); $caminho.AddArc(0, $tam - $r, $r, $r, 90, 90); $caminho.CloseFigure()
  $g.FillPath((New-Object Drawing.SolidBrush ([Drawing.ColorTranslator]::FromHtml('#4a8ad6'))), $caminho)
  $caneta = New-Object Drawing.Pen ([Drawing.Color]::White), ([Math]::Max(2, 5 * $s))
  $caneta.LineJoin = 'Round'; $caneta.StartCap = 'Round'; $caneta.EndCap = 'Round'
  $pts = @(@(9,35),@(22,35),@(27,22),@(34,46),@(40,28),@(44,35),@(55,35)) | ForEach-Object { New-Object Drawing.PointF ($_[0] * $s), ($_[1] * $s) }
  $g.DrawLines($caneta, [Drawing.PointF[]]$pts)
  $bmp.Save($arquivo, [Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
}
Desenha-Icone (Join-Path $marca 'fav32.png') 32
Desenha-Icone (Join-Path $marca 'apple-touch-icon.png') 180

# ---------------------------------------------------------------- imagens
foreach ($rel in $imagens.Keys) {
  # o arquivo em public\img e as copias com hash em public\build\static\img (ex.: g8_login_dark.3d4d343b.svg)
  $base = [IO.Path]::GetFileNameWithoutExtension($rel); $ext = [IO.Path]::GetExtension($rel)
  $alvos = @(Join-Path $pub $rel) + @(Get-ChildItem (Join-Path $pub 'build\static\img') -File -Filter "$base.*$ext" -ErrorAction SilentlyContinue | ForEach-Object FullName)
  foreach ($destino in $alvos) {
    if (-not (Test-Path $destino)) { continue }
    Copia-Original $destino.Substring($pub.Length + 1)
    Copy-Item (Join-Path $marca $imagens[$rel]) $destino -Force
  }
}
Write-Host '[ok] logo, icones e fundo do login aplicados'

# ---------------------------------------------------------------- textos do login e do menu
# parte sempre do original guardado, para poder reaplicar com outro texto
$origBuild = Join-Path $orig 'build'
if (Test-Path $origBuild) {
  Get-ChildItem $origBuild -Filter *.js -File | ForEach-Object { Copy-Item $_.FullName (Join-Path $pub "build\$($_.Name)") -Force }
}
$alterados = 0
Get-ChildItem (Join-Path $pub 'build') -Filter *.js -Recurse | Select-String -Pattern $textoOriginal -SimpleMatch -List | ForEach-Object {
  $rel = $_.Path.Substring($pub.Length + 1)
  Copia-Original $rel
  $t = [IO.File]::ReadAllText($_.Path)
  [IO.File]::WriteAllText($_.Path, $t.Replace($textoOriginal, $textoNovo), (New-Object Text.UTF8Encoding $false))
  $alterados++
}
$jaAplicado = Get-ChildItem (Join-Path $pub 'build') -Filter *.js -Recurse | Select-String -Pattern $textoNovo -SimpleMatch -List
if ($alterados) { Write-Host "[ok] titulo '$TITULO' aplicado ($alterados arquivo)" }
elseif ($jaAplicado) { Write-Host "[ok] titulo '$TITULO' ja estava aplicado" }
else { Write-Host '[!] Nao achei o texto do login nesta versao do Grafana: o titulo continua o padrao (as imagens foram aplicadas).' -ForegroundColor Yellow }

# ---------------------------------------------------------------- rodape do login (Documentacao | Suporte | Comunidade | versao)
$rodapeOriginal = 'let a=(e||c()).concat(function(e){let{buildInfo:t,licenseInfo:a}=o.$'
$rodapeNovo     = 'let a=[];[].concat(function(e){let{buildInfo:t,licenseInfo:a}=o.$'
$rod = 0
Get-ChildItem (Join-Path $pub 'build') -Filter *.js -Recurse | Select-String -Pattern $rodapeOriginal -SimpleMatch -List | ForEach-Object {
  Copia-Original $_.Path.Substring($pub.Length + 1)
  $t = [IO.File]::ReadAllText($_.Path, [Text.Encoding]::UTF8)
  [IO.File]::WriteAllText($_.Path, $t.Replace($rodapeOriginal, $rodapeNovo), (New-Object Text.UTF8Encoding $false))
  $rod++
}
if ($rod) { Write-Host '[ok] rodape do Grafana removido do login' }
else { Write-Host '[!] Rodape do login nao encontrado nesta versao (fica como esta).' -ForegroundColor Yellow }

Write-Host ''
Write-Host 'Pronto. Recarregue a pagina com Ctrl+F5 (o navegador guarda os arquivos antigos em cache).'
