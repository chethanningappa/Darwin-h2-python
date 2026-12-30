@echo off
cd /d "%~dp0"
if not exist lib mkdir lib
if exist lib\h2.jar (
 echo H2 JDBC jar already available.
 exit /b 0
)
echo Downloading H2 JDBC jar automatically. No Windows H2 installer required.
powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://repo.maven.apache.org/maven2/com/h2database/h2/2.6.260/h2-2.6.260.jar' -OutFile 'lib/h2.jar'"
if errorlevel 1 (echo Download failed. Check network/proxy and README. & exit /b 1)
echo H2 jar downloaded.
