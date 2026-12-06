"""
Entry point for Diary of Chitragupta.

Run with: python main.py
Package for distribution with PyInstaller (see README.md).
"""

import threading

import webview

from app.api import app


def run_flask():
    # use_reloader must be off — it doesn't play well with running inside
    # a background thread. debug stays off in the packaged app.
    # NOTE: deliberately NOT threaded=True. Python's sqlite3 connections
    # are not safe to use across threads, and this app keeps one open
    # connection per unlocked vault (see app/store.py) — turning on
    # threading here caused "SQLite objects created in a thread can only
    # be used in that same thread" errors under real testing. For a
    # single-user local app, single-threaded is simpler and safer.
    app.run(host="127.0.0.1", port=5847, debug=False, use_reloader=False)


def main():
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    webview.create_window(
        "Diary of Chitragupta",
        "http://127.0.0.1:5847",
        width=1200,
        height=800,
        min_size=(900, 600),
    )
    webview.start()


if __name__ == "__main__":
    main()
