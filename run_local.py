import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import webbrowser

os.chdir(Path(__file__).resolve().parent)
services = []
try:
    services.append(subprocess.Popen([sys.executable, "local_server.py", "8000"], stdin=subprocess.PIPE))
    services.append(subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "5173", "--strictPort"], cwd="UI"))
    for _ in range(60):
        if any(p.poll() is not None for p in services):
            raise SystemExit("Не удалось запустить приложение. Проверьте порты 5173 и 8000.")
        try:
            for url in ("http://127.0.0.1:8000/health", "http://127.0.0.1:5173/"):
                with urllib.request.urlopen(url, timeout=1):
                    pass
            break
        except OSError:
            time.sleep(.25)
    else:
        raise SystemExit("Сервер не ответил.")
    webbrowser.open("http://127.0.0.1:5173/")
    print("Для остановки нажмите Ctrl+C.")
    while all(p.poll() is None for p in services):
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    for service in services:
        if service.poll() is None:
            if service.stdin:
                service.stdin.write(b"q")
                service.stdin.close()
                try:
                    service.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    service.terminate()
            else:
                service.terminate()
