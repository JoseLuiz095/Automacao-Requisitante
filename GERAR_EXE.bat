@echo off
cd /d "%~dp0"
py -3 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Falha ao instalar as dependencias. Confira o erro acima.
  pause
  exit /b 1
)
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --collect-all cv2 --add-data "assets;assets" --name AutomacaoRequisitanteAuditor automacao_requisitante.py
if errorlevel 1 (
  echo Falha ao gerar o executavel. Confira o erro acima.
  pause
  exit /b 1
)
echo Executavel criado em dist\AutomacaoRequisitanteAuditor.exe
pause
