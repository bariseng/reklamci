"""Application launcher — python run.py [--port PORT] [--no-browser]"""

import argparse
import sys
import webbrowser

import uvicorn


def main():
    parser = argparse.ArgumentParser(description="Icerik Fabrikasi")
    parser.add_argument("--port", type=int, default=8585, help="Server port (default: 8585)")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Server host")
    parser.add_argument("--no-browser", action="store_true", help="Don't open browser")
    args = parser.parse_args()

    if not args.no_browser:
        import threading
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{args.port}")).start()

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=True,
    )


if __name__ == "__main__":
    main()
