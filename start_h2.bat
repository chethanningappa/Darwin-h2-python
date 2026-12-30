@echo off
cd /d "%~dp0"
if not exist lib\h2.jar (call setup_h2.bat || exit /b 1)
if not exist data mkdir data
echo Starting H2 TCP on localhost:9092 and web console on localhost:8082.
echo Keep this window open. Open http://localhost:8082 in Chrome.
java -cp lib\h2.jar org.h2.tools.Server -tcp -tcpPort 9092 -web -webPort 8082 -ifNotExists
