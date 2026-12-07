# Cria a tarefa "MonitorLinks-Login": sobe o monitor sempre que este usuario faz login no Windows.
# Nao precisa de Administrador. Se o monitor ja estiver rodando, o iniciar.ps1 nao duplica nada.
# Para remover: Unregister-ScheduledTask -TaskName MonitorLinks-Login -Confirm:$false
# (Para subir mesmo sem login, use iniciar-com-windows.ps1 como Administrador.)

$script = Join-Path $PSScriptRoot 'iniciar.ps1'
$usuario = "$env:USERDOMAIN\$env:USERNAME"

$action    = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" -WorkingDirectory $PSScriptRoot
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User $usuario
$trigger.Delay = 'PT30S'
$principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
$settings  = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName 'MonitorLinks-Login' -Description 'Sobe Prometheus, blackbox e Grafana do monitor de links' `
    -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "Tarefa MonitorLinks-Login criada: o monitor sobe 30 s depois do login de $usuario."
