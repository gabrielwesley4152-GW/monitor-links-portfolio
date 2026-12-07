# Recarrega as regras e configuracoes do Prometheus (alarmes, limites, alvos) SEM reiniciar,
# para nao "piscar" os alarmes nem disparar e-mails.
try { Invoke-WebRequest -Method Post http://127.0.0.1:9090/-/reload -UseBasicParsing | Out-Null; Write-Host 'Regras recarregadas.' -ForegroundColor Green }
catch { Write-Host "Falhou: $($_.Exception.Message)" -ForegroundColor Red }
