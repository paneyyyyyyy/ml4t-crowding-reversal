@echo off
chcp 65001 >nul
cd /d "%~dp0"
where streamlit >nul 2>nul
if errorlevel 1 (
  if exist "%USERPROFILE%\anaconda3\Scripts\activate.bat" call "%USERPROFILE%\anaconda3\Scripts\activate.bat"
  if exist "%USERPROFILE%\miniconda3\Scripts\activate.bat" call "%USERPROFILE%\miniconda3\Scripts\activate.bat"
)
echo 正在啟動 Crowding Terminal，瀏覽器會自動打開 http://localhost:8501 ...
python -m streamlit run app\terminal.py
pause
