# Para os 3 servicos do monitor (somente os que rodam a partir desta pasta).
$bin = Join-Path $PSScriptRoot 'bin'
Get-Process -Name grafana, grafana-server, prometheus, blackbox_exporter -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($bin, [StringComparison]::OrdinalIgnoreCase) } |
    ForEach-Object { Write-Host "Parando $($_.Name) (PID $($_.Id))"; Stop-Process -Id $_.Id -Force }
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*meraki_exporter.py*' } |
    ForEach-Object { Write-Host "Parando meraki (PID $($_.ProcessId))"; Stop-Process -Id $_.ProcessId -Force }
Write-Host 'Pronto.'
