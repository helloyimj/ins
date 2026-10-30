@echo off
cd /d "%~dp0"
python -m pip install pyinstaller cryptography
if errorlevel 1 exit /b 1
python -c "import ii_pack; ii_pack.write_bundle(r'pack\cloudflare.bin')"
if errorlevel 1 exit /b 1
python -m PyInstaller --noconfirm II.spec
if errorlevel 1 exit /b 1
if not exist "dist\II\update.json" copy /Y "update.json" "dist\II\update.json" >nul
xcopy /E /I /Y "prompts" "dist\II\prompts" >nul
if not exist "dist\II\ig_queue" mkdir "dist\II\ig_queue"
copy /Y "ig_queue\rules.json" "dist\II\ig_queue\rules.json" >nul
if not exist "release" mkdir "release"
python -c "import version,json,os; os.makedirs('release', exist_ok=True); json.dump({'version': version.APP_VERSION, 'url': '', 'notes': ''}, open(r'release\version.json','w',encoding='utf-8'), ensure_ascii=False, indent=2)"
powershell -NoProfile -Command "if (Test-Path 'release\II.zip') { Remove-Item 'release\II.zip' -Force }; Compress-Archive -Path 'dist\II\*' -DestinationPath 'release\II.zip' -Force"
echo.
echo II.exe  : %~dp0dist\II\II.exe
echo zip     : %~dp0release\II.zip
