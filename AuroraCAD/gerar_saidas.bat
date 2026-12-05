@echo off
REM ============================================================
REM  AuroraCAD - Regenera todas as saidas do zero
REM  Apaga a pasta output/ e gera: all + dossier + relatorio
REM ============================================================
cd /d "%~dp0"

echo.
echo [1/4] Apagando conteudo de output\ ...
if exist output (
    rmdir /s /q output
    echo       output\ removido.
) else (
    echo       output\ nao existe - nada a apagar.
)

echo.
echo [2/4] Gerando todos os documentos (aurora.py all) ...
"C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe" aurora.py all
if errorlevel 1 goto :falhou

echo.
echo [3/4] Gerando Dossie consolidado (aurora.py dossier) ...
"C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe" aurora.py dossier
if errorlevel 1 goto :falhou

echo.
echo [4/4] Gerando Relatorio tecnico consolidado (aurora.py relatorio) ...
"C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe" aurora.py relatorio
if errorlevel 1 goto :falhou

echo.
echo Pronto! Todas as saidas foram regeneradas em output\ .
pause
exit /b 0

:falhou
echo.
echo ERRO: a geracao falhou. Verifique as mensagens acima.
pause
exit /b 1
