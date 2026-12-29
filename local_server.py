"""Run a local ASGI server until its launcher closes the input pipe."""
import sys
import threading

import uvicorn


def run(port):
    server = uvicorn.Server(uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=3,
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    ))

    def watch_launcher():
        sys.stdin.buffer.read(1)
        server.should_exit = True

    threading.Thread(target=watch_launcher, daemon=True).start()
    server.run()


if __name__ == "__main__":
    run(int(sys.argv[1]))
