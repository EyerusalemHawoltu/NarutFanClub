"""Starts the REST API and the match relay together.

    python run.py
"""
import os
import threading

from dotenv import load_dotenv

load_dotenv()

import relay
from app import app


def main():
    relay_thread = threading.Thread(target=relay.serve, daemon=True)
    relay_thread.start()

    app.run(
        host=os.environ.get("API_HOST", "0.0.0.0"),
        port=int(os.environ.get("API_PORT", 5000)),
        threaded=True,
    )


if __name__ == "__main__":
    main()
