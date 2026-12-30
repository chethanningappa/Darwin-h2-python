"""Start the dashboard: python run.py. Add --api to start the scoring API too. Ctrl+C stops both."""
import signal,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
COMMANDS=[['uvicorn','app.api:app','--host','127.0.0.1','--port','8000'],
          ['streamlit','run','dashboard.py','--server.address','127.0.0.1','--server.port','8501','--server.showEmailPrompt','false']]

def stop(*_):raise KeyboardInterrupt

def main():
 signal.signal(signal.SIGTERM,stop)
 running=[];commands=COMMANDS if '--api' in sys.argv else COMMANDS[1:]
 try:
  for command in commands:running.append(subprocess.Popen([sys.executable,'-m',*command],cwd=ROOT))
  while all(p.poll() is None for p in running):time.sleep(.5)
  return 'A component stopped; see the messages above.'
 except KeyboardInterrupt:return 0
 finally:
  for p in running:
   if p.poll() is None:p.terminate()
  for p in running:
   try:p.wait(timeout=10)
   except subprocess.TimeoutExpired:p.kill()

if __name__=='__main__':sys.exit(main())
