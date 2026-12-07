# Agenda o relatorio mensal: todo dia 1, as 07:00, envia o relatorio do mes anterior.
# Rode uma vez (no seu usuario, nao precisa de Administrador).
# Para remover: Unregister-ScheduledTask -TaskName MonitorLinksRelatorio -Confirm:$false
# Para testar agora sem enviar: python scripts\relatorio_mensal.py --mes AAAA-MM --sem-email --arquivo teste.html

$py = (Get-Command python -ErrorAction Stop).Source
$script = Join-Path $PSScriptRoot 'scripts\relatorio_mensal.py'
$log = Join-Path $PSScriptRoot 'data\logs\relatorio.log'

$action  = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"`"$py`" -I `"$script`" >> `"$log`" 2>&1`""
$trigger =(New-CimInstance -CimClass (Get-CimClass -Namespace ROOT\Microsoft\Windows\TaskScheduler -ClassName MSFT_TaskMonthlyTrigger) -ClientOnly -Property @{
    DaysOfMonth = 1; MonthsOfYear = 4095; StartBoundary = (Get-Date -Hour 7 -Minute 0 -Second 0).ToString('s'); Enabled = $true })
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'MonitorLinksRelatorio' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host 'Relatorio agendado: todo dia 1 as 07:00 (se o PC estiver desligado, roda quando ligar).'
Write-Host "Log: $log"
