@echo off
title Gerar o Hydra para Windows
cd /d "%~dp0"
echo Instalando o que precisa (so na primeira vez)...
py -m pip install --upgrade pyinstaller pywebview
echo.
py versao_exe.py
echo Gerando o Hydra...
if exist dist\Hydra rmdir /s /q dist\Hydra
py -m PyInstaller --noconfirm --onedir --windowed --noupx --name Hydra --icon hydra.ico --version-file versao_exe.txt --add-data "interface.html;." --add-data "meus_matchups.json;." hydra.py
echo.
if exist dist\Hydra\Hydra.exe (
  echo Pronto: pasta dist\Hydra  ^(o programa e o Hydra.exe dentro dela^)
  echo Agora rode:  py publicar_versao.py
) else (
  echo Algo deu errado. Veja as mensagens acima.
)
pause
