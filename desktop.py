"""AstraMind Agent — desktop launcher

Double-clicking the executable opens a desktop window; if that fails, it opens the browser.
"""

import os
import sys
import threading
import asyncio
import argparse
import webbrowser


def start_desktop():
    """Start the desktop app with pywebview, falling back to the browser."""
    from main import app

    # Start the service first.
    server_thread, port = _start_server(app)
    import time
    url = f"http://127.0.0.1:{port}?_t={int(time.time() * 1000)}"

    # try pywebview desktop window
    try:
        import webview
        # pywebview is available, so create a desktop window.
        webview.create_window(
            title="AstraMind Agent",
            url=url,
            width=1280,
            height=860,
            min_size=(960, 640),
            resizable=True,
            text_select=True,
            easy_drag=False,
        )
        webview.start(debug=False)
        return  # normal exit
    except ImportError:
        print("pywebview is not installed; opening the browser...")
    except Exception as e:
        print(f"Desktop window failed to open ({e}); opening the browser...")

    # Fallback: open in the browser.
    _open_browser(url)

    # keep the server running
    print(f"AstraMind Agentrunning: {url}")
    print("Press Ctrl+C to stop the service")
    try:
        server_thread.join()
    except KeyboardInterrupt:
        pass


def start_server_only():
    """start only the web service and open it in the browser"""
    from main import app
    import uvicorn

    url = "http://127.0.0.1:8000"
    print("=" * 50)
    print("  AstraMind Agent v1.0.0.1-Beta")
    print("=" * 50)
    print(f"  URL: {url}")
    print("  Press Ctrl+C to stop the service")
    print("=" * 50)

    # automatically openbrowser
    _open_browser(url)

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


def _open_browser(url: str):
    """Open the URL in the browser after a short startup delay."""
    def _delayed_open():
        import time
        time.sleep(1.5)
        try:
            webbrowser.open(url)
        except Exception:
            pass
    threading.Thread(target=_delayed_open, daemon=True).start()


def _start_server(app):
    """Start the uvicorn server in a background thread."""
    from uvicorn.config import Config
    from uvicorn.server import Server

    port = 8000

    config = Config(
        app=app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
    )

    ready_event = threading.Event()

    def run_server():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            config.load()
            server = Server(config=config)

            original_startup = server.startup

            async def startup_with_signal(sockets=None):
                await original_startup(sockets)
                ready_event.set()

            server.startup = startup_with_signal
            loop.run_until_complete(server.serve())
        finally:
            loop.close()

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()

    if not ready_event.wait(timeout=15):
        print("Warning: server startup timed out")

    return thread, port


def _log_launch_error(exc: BaseException) -> None:
    try:
        log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
        os.makedirs(log_dir, exist_ok=True)
        path = os.path.join(log_dir, "launcher.log")
        with open(path, "a", encoding="utf-8") as f:
            import traceback
            f.write(traceback.format_exc())
            f.write("\n")
    except Exception:
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AstraMind Agent")
    parser.add_argument(
        "--mode",
        choices=["desktop", "web"],
        default="desktop",
        help="Startup mode: desktop=desktop window, web=browser access (default: desktop)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Service port (default: 8000)",
    )
    args = parser.parse_args()

    try:
        if args.mode == "desktop":
            start_desktop()
        else:
            start_server_only()
    except Exception as e:
        _log_launch_error(e)
        raise
