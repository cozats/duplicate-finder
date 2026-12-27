"""Mac entry point. The UI and the loopback server share a single process."""

import os
import secrets
import signal
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn

import main


def run(headless: bool):
    import native

    assets = (Path(sys._MEIPASS) / "web" if getattr(sys, "frozen", False)
              else Path(__file__).resolve().parents[1] / "frontend" / "dist")
    if not (assets / "index.html").is_file():
        raise RuntimeError("The user interface is missing from this build.")

    token = secrets.token_urlsafe(32)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        host = f"127.0.0.1:{listener.getsockname()[1]}"
        address = f"http://{host}/{token}/"
        app = main.desktop_app(assets, token, host)
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=listener.getsockname()[1],
            loop="asyncio", http="h11", ws="none", lifespan="off",
            access_log=False, proxy_headers=False, server_header=False,
            log_config=None, log_level="error", timeout_graceful_shutdown=2,
        ))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, name="local-api")
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("The private local server did not start.")
                time.sleep(0.01)
            if headless:
                # A test harness owns the pipe. Closing stdin also ends the app.
                stop = threading.Event()
                signal.signal(signal.SIGTERM, lambda *_: stop.set())
                signal.signal(signal.SIGINT, lambda *_: stop.set())

                def read_pipe():
                    try:
                        os.read(0, 1)
                    finally:
                        stop.set()

                threading.Thread(target=read_pipe, daemon=True).start()
                os.write(1, (address + "\n").encode())
                while thread.is_alive() and not stop.wait(0.25):
                    pass
            else:
                native.run_window(address)
        finally:
            # Protect confirmed moves before bounding the wait for stale readers.
            main.prepare_shutdown()
            server.should_exit = True
            thread.join()


if __name__ == "__main__":
    headless = "--headless" in sys.argv
    try:
        run(headless)
    except Exception as error:
        if headless:
            raise
        import native
        native.alert(str(error))
        sys.exit(1)
