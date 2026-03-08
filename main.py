"""
Pacifica Intelligence — unified entry point.
Usage:
  python main.py             # Run everything (pipeline + analytics server)
  python main.py --pipeline  # Data pipeline only
  python main.py --api       # API server only
"""

import argparse
import threading
import subprocess
import sys


def run_pipeline():
    from data.pipeline import run_poll_loop
    run_poll_loop(interval_seconds=60)


def run_api():
    import uvicorn
    uvicorn.run("analytics.api:app", host="0.0.0.0", port=8000, reload=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pipeline", action="store_true")
    parser.add_argument("--api", action="store_true")
    args = parser.parse_args()

    if args.pipeline:
        run_pipeline()
    elif args.api:
        run_api()
    else:
        # Run both
        pipeline_thread = threading.Thread(target=run_pipeline, daemon=True)
        pipeline_thread.start()
        print("Data pipeline started.")
        run_api()


if __name__ == "__main__":
    main()
