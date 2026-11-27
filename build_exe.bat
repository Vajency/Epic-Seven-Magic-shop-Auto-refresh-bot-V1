@echo off
cd /d "%~dp0"
if not exist templates (
  echo Put your templates folder next to this file first.
  pause
  exit /b 1
)
python -m pip install --upgrade -r requirements.txt "pyinstaller>=6.21" || goto fail
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name itus-bot e7_shop_bot.py || goto fail
if exist release rmdir /s /q release
mkdir release
copy /y dist\itus-bot.exe release\ || goto fail
xcopy /e /i /y templates release\templates || goto fail
if exist clicks.json copy /y clicks.json release\
if exist scroll.json copy /y scroll.json release\
copy /y README.md release\
echo.
echo Done. Test release\itus-bot.exe, then zip the release folder.
pause
exit /b 0
:fail
echo.
echo Build failed. Copy the error shown above.
pause
exit /b 1
