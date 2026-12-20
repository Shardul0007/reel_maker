"""python -m reelkit.webapp [--port 8000]: the web app on this computer only (127.0.0.1)."""
import argparse

import uvicorn


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m reelkit.webapp")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    print(f"reelkit web app: http://127.0.0.1:{a.port}")
    uvicorn.run("reelkit.webapp.main:app", host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
