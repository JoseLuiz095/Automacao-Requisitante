@echo off
setlocal
cd /d "%~dp0"

if not exist "AutomacaoRequisitanteAuditor.exe" if not exist "dist\AutomacaoRequisitanteAuditor.exe" (
  echo Executavel nao encontrado.
  echo Execute GERAR_EXE.bat primeiro ou use o pacote de release que ja inclui o executavel.
  pause
  exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALAR.ps1"
if errorlevel 1 goto :erro

echo.
echo Instalacao concluida. O atalho esta na area de trabalho.
pause
exit /b 0

:erro
echo.
echo A instalacao falhou. Confira a mensagem acima.
pause
exit /b 1
