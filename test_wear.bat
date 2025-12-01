@echo off
cd /d C:\ssd-fairness-feature-metrics-fairness
echo Running wear test...
echo Current directory: %CD%
echo.
echo Building...
cd build
cmake --build . --config Release
cd ..
echo.
echo Running simulator...
.\build\Release\ssd-fairness.exe --trace traces\baleen\Region2.csv --scheduler wear --wear-blocks 64 --results results\wear_batch_test.csv
echo.
echo Done. Check results\wear_batch_test.csv
pause

