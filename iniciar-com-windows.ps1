# OPCIONAL: cria uma tarefa agendada que roda iniciar.ps1 sempre que o Windows ligar
# (como SYSTEM, sem precisar fazer login). Rode como Administrador.
# Para remover: Unregister-ScheduledTask -TaskName MonitorLinks -Confirm:$false

$script = Join-Path $PSScriptRoot 'iniciar.ps1'
$action  = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT1M'
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings  = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'MonitorLinks' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Write-Host 'Tarefa MonitorLinks criada: o monitor sobe sozinho 1 minuto depois do Windows ligar.'
