$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'Programs\AutomacaoRequisitanteAuditor'
$target = Join-Path $folder 'AutomacaoRequisitanteAuditor.exe'
$candidates = @(
    (Join-Path $PSScriptRoot 'AutomacaoRequisitanteAuditor.exe'),
    (Join-Path $PSScriptRoot 'dist\AutomacaoRequisitanteAuditor.exe')
)
$source = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $source) {
    Write-Host 'Executavel nao encontrado. Extraia o pacote de release ou execute GERAR_EXE.bat primeiro.' -ForegroundColor Red
    exit 1
}
New-Item -ItemType Directory -Path $folder -Force | Out-Null
Copy-Item -LiteralPath $source -Destination $target -Force
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Automacao de Requisitante.lnk'
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $target
$shortcut.WorkingDirectory = $folder
$shortcut.Description = 'Automacao de Requisitante - Auditor'
$shortcut.Save()
Write-Host "Instalado em: $target" -ForegroundColor Green
Write-Host 'Atalho criado na area de trabalho.' -ForegroundColor Green
