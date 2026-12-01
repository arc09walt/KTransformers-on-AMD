@echo off
setlocal
rem KT REPAIR - stone one-b. The foundation run's ROCm 7.14.1 pin (the
rem Maya road) downgraded the ROCm runtime that the TheRock torch was
rem built against (10.0.0), and torch now fails to import. This stone
rem puts the 10.0.0 line back, WITH the devel piece, from the same
rem AMD stable index the torch came from, then re-proves the card.
set "ROOT=D:\ktransformers-amd-interface"
if defined KT_ROOT set "ROOT=%KT_ROOT%"
if not defined KT_GFX_TARGET set "KT_GFX_TARGET=gfx1030"
if defined KT_UV set "UV=%KT_UV%"
if not defined UV if exist "C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe" set "UV=C:\Users\waltt\AppData\Local\Python\pythoncore-3.15-64\Scripts\uv.exe"
if not defined UV set "UV=uv.exe"
set "VPY=%ROOT%\.venv\Scripts\python.exe"
set "REPORT=%ROOT%\kt-repair-report.txt"

echo KT REPAIR - %DATE% %TIME% > "%REPORT%"

echo.
echo [1/3] Restoring the ROCm 10.0.0 line, devel included
"%UV%" pip install --python "%VPY%" "rocm[libraries,devel,device-%KT_GFX_TARGET%]==10.0.0" --index-url https://stable.repo.amd.com/rocm/whl-next/ >> "%REPORT%" 2>&1
echo install step done, full output in the report.

echo.
echo [2/3] The proof - torch imports and the card answers
"%VPY%" -c "import torch; print('torch', torch.__version__); print('hip', torch.version.hip); print('gpu available', torch.cuda.is_available()); print('card', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NONE'); a=torch.randn((1024,1024), device='cuda'); b=a@a; print('matmul on gpu ok', float(b[0,0]))" >> "%REPORT%" 2>&1
type "%REPORT%" | findstr /C:"torch" /C:"hip" /C:"gpu available" /C:"card" /C:"matmul" /C:"Error"

echo.
echo [3/3] What stands in the venv now
"%VPY%" -m pip list 2>nul | findstr /C:"torch" /C:"rocm" >> "%REPORT%"
type "%REPORT%" | findstr /C:"rocm" /C:"torch"
echo --- rocm devel pieces inside the venv --- >> "%REPORT%"
dir /s /b "%ROOT%\.venv\hipcc.exe" >> "%REPORT%" 2>&1
dir /s /b "%ROOT%\.venv\amdhip64.lib" >> "%REPORT%" 2>&1
dir /s /b "%ROOT%\.venv\hip_runtime_api.h" >> "%REPORT%" 2>&1

echo.
echo DONE. The report is at:
echo %REPORT%
echo If the proof lines above show the card and matmul ok, the
echo foundation is green and stone two is next.
endlocal
