@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "REPO_URL=https://github.com/JoseLuiz095/Automacao-Requisitante.git"
set "REPO_NAME=JoseLuiz095/Automacao-Requisitante"

where git >nul 2>nul
if errorlevel 1 (
  echo Git nao encontrado. Instale o Git for Windows e tente novamente.
  pause
  exit /b 1
)

if not exist ".git" git init
if errorlevel 1 goto :erro

git remote get-url origin >nul 2>nul
if errorlevel 1 (
  git remote add origin "%REPO_URL%"
  if errorlevel 1 goto :erro
) else (
  for /f "delims=" %%R in ('git remote get-url origin') do set "ATUAL=%%R"
  if /i not "!ATUAL!"=="%REPO_URL%" (
    echo O remoto origin aponta para outro repositorio: !ATUAL!
    echo Corrija o remoto antes de publicar para evitar envio ao local errado.
    pause
    exit /b 1
  )
)

git config user.name >nul 2>nul
if errorlevel 1 (
  set /p "GIT_NOME=Nome para os commits: "
  git config user.name "!GIT_NOME!"
)
git config user.email >nul 2>nul
if errorlevel 1 (
  set /p "GIT_EMAIL=E-mail configurado na sua conta GitHub: "
  git config user.email "!GIT_EMAIL!"
)

git branch -M main
git add -A
git diff --cached --quiet
if errorlevel 1 (
  set /p "MENSAGEM=Mensagem do commit: "
  if not defined MENSAGEM set "MENSAGEM=Atualiza Automacao de Requisitante"
  git commit -m "!MENSAGEM!"
  if errorlevel 1 goto :erro
) else (
  echo Nenhuma alteracao nova para commit.
)

git push -u origin main
if errorlevel 1 goto :erro

echo.
echo Codigo enviado para %REPO_NAME%.
echo Para criar uma publicacao instalavel, informe a versao APP_VERSION do codigo (ex.: 1.0.0).
set /p "VERSAO=Versao para tag/release (ENTER para nao criar release agora): "
if not defined VERSAO goto :fim

git rev-parse "v%VERSAO%" >nul 2>nul
if not errorlevel 1 (
  echo A tag v%VERSAO% ja existe localmente. Escolha uma versao nova.
  pause
  exit /b 1
)
git tag -a "v%VERSAO%" -m "Release v%VERSAO%"
if errorlevel 1 goto :erro
git push origin "v%VERSAO%"
if errorlevel 1 goto :erro
echo Tag v%VERSAO% enviada. O GitHub Actions vai gerar o executavel e a publicacao.

:fim
pause
exit /b 0

:erro
echo.
echo O envio foi interrompido. Confira a mensagem do Git e tente novamente.
pause
exit /b 1
