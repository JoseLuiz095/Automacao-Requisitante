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

if not exist ".git" (
  echo Esta pasta veio de um ZIP e nao possui o historico do GitHub.
  echo Clone o repositorio e aplique as alteracoes no clone antes de publicar.
  pause
  exit /b 1
)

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

git fetch origin
if errorlevel 1 goto :erro
git merge-base HEAD origin/main >nul 2>nul
if errorlevel 1 goto :historico_independente
git merge-base --is-ancestor origin/main HEAD >nul 2>nul
if errorlevel 1 goto :remoto_mais_novo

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

echo.
echo Para criar uma publicacao instalavel, informe a versao APP_VERSION do codigo (ex.: 1.0.7).
set "VERSAO="
set /p "VERSAO=Versao para tag/release (ENTER para nao criar release agora): "
if not defined VERSAO goto :enviar_main
if /i "!VERSAO:~0,1!"=="v" set "VERSAO=!VERSAO:~1!"
echo(!VERSAO!| findstr /r "^[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*$" >nul
if errorlevel 1 goto :versao_invalida

set "CODIGO_VERSAO="
for /f "tokens=2 delims== " %%V in ('findstr /b /c:"APP_VERSION =" automacao_requisitante.py') do set "CODIGO_VERSAO=%%~V"
if not defined CODIGO_VERSAO goto :versao_divergente
if /i not "!VERSAO!"=="!CODIGO_VERSAO!" goto :versao_divergente

git rev-parse "refs/tags/v!VERSAO!" >nul 2>nul
if not errorlevel 1 (
  echo A tag v!VERSAO! ja existe localmente. Informe uma versao nova.
  pause
  exit /b 1
)

set "TAG_CHECK=%TEMP%\Automacao-Requisitante-tag-%RANDOM%.txt"
git ls-remote --tags origin "refs/tags/v!VERSAO!" >"!TAG_CHECK!" 2>nul
if errorlevel 1 (
  del "!TAG_CHECK!" >nul 2>nul
  goto :erro
)
for %%F in ("!TAG_CHECK!") do if %%~zF GTR 0 (
  del "!TAG_CHECK!" >nul 2>nul
  echo A tag v!VERSAO! ja existe no GitHub. Informe uma versao nova.
  pause
  exit /b 1
)
del "!TAG_CHECK!" >nul 2>nul

:enviar_main
git push -u origin main
if errorlevel 1 goto :erro
echo Codigo enviado para %REPO_NAME%.
if not defined VERSAO goto :fim
git tag -a "v!VERSAO!" -m "Release v!VERSAO!"
if errorlevel 1 goto :erro
git push origin "v!VERSAO!"
if errorlevel 1 goto :erro
echo Tag v!VERSAO! enviada. O GitHub Actions vai gerar o executavel e a publicacao.

:fim
pause
exit /b 0

:historico_independente
echo.
echo O historico local nao possui um ancestral em comum com origin/main.
echo Use um clone limpo do repositorio e copie nele as alteracoes deste ZIP.
pause
exit /b 1

:remoto_mais_novo
echo.
echo A main do GitHub possui commits que ainda nao estao no clone local.
echo Atualize o clone com git pull --rebase origin main e reaplique suas alteracoes.
pause
exit /b 1

:versao_invalida
echo Informe a versao no formato 1.0.7, somente com numeros e pontos.
pause
exit /b 1

:versao_divergente
echo A versao informada nao corresponde ao APP_VERSION de automacao_requisitante.py.
echo Corrija a versao antes de publicar para nao criar um release com codigo antigo.
pause
exit /b 1

:erro
echo.
echo O envio foi interrompido. Confira a mensagem do Git e tente novamente.
pause
exit /b 1
