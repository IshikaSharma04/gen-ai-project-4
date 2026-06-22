"""
app.py - Flask Web Frontend for the Website Automation Agent
Provides a beautiful UI for running the agent with real-time log streaming via SSE.
"""
import os
import sys
import time
import json
import queue
import logging
import threading
import glob
from pathlib import Path
from flask import Flask, render_template, request, jsonify, Response, send_file

# ─────────────────────────── Flask Setup ─────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.urandom(24)

BASE_DIR = Path(__file__).parent

# ─────────────────────── Global Run State ────────────────────────────────────
_run_lock = threading.Lock()
_is_running = False
_log_queue: queue.Queue = queue.Queue()
_last_run_result: dict = {}

# ────────────────────── In-Process Log Handler ───────────────────────────────
class QueueLogHandler(logging.Handler):
    """Pushes log records into a shared queue for SSE streaming."""
    LEVEL_MAP = {
        logging.DEBUG:    "debug",
        logging.INFO:     "info",
        logging.WARNING:  "warning",
        logging.ERROR:    "error",
        logging.CRITICAL: "critical",
    }

    def __init__(self, q: queue.Queue):
        super().__init__()
        self._q = q

    def emit(self, record: logging.LogRecord):
        level = self.LEVEL_MAP.get(record.levelno, "info")
        self._q.put({"type": "log", "level": level, "msg": self.format(record)})


def _plain_formatter():
    return logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                             datefmt="%H:%M:%S")


# ─────────────────────────── Agent Runner ────────────────────────────────────
def _run_agent_thread(mode: str, provider: str, url: str, task: str,
                      headless: bool, gemini_key: str, openai_key: str,
                      log_q: queue.Queue):
    """Target function executed in a background thread."""
    global _is_running, _last_run_result

    # Temporarily patch environment so config.py picks up the new values
    if gemini_key:
        os.environ["GEMINI_API_KEY"] = gemini_key
    if openai_key:
        os.environ["OPENAI_API_KEY"] = openai_key
    os.environ["HEADLESS"] = "true" if headless else "false"

    # We must reload config after env mutation
    import importlib
    import config as cfg
    importlib.reload(cfg)

    # Wire up logging for this run
    queue_handler = QueueLogHandler(log_q)
    queue_handler.setFormatter(_plain_formatter())
    root = logging.getLogger()
    root.addHandler(queue_handler)
    root.setLevel(logging.DEBUG)

    start = time.time()
    success = False

    try:
        from browser_controller import BrowserController
        from agent import HeuristicAgent, LLMAgent

        browser = BrowserController()

        resolved_mode = mode
        if mode == "auto":
            has_gemini = bool(cfg.GEMINI_API_KEY)
            has_openai = bool(cfg.OPENAI_API_KEY)
            if (provider == "gemini" and has_gemini) or (provider == "openai" and has_openai):
                resolved_mode = "llm"
            elif has_gemini or has_openai:
                resolved_mode = "llm"
                provider = "gemini" if has_gemini else "openai"
            else:
                resolved_mode = "heuristic"

        agent = None
        if resolved_mode == "llm":
            try:
                agent = LLMAgent(browser, model_provider=provider)
            except Exception as e:
                logging.getLogger("WebUI").error(f"LLM init failed: {e}. Falling back to heuristic.")
                resolved_mode = "heuristic"

        if resolved_mode == "heuristic" or agent is None:
            agent = HeuristicAgent(browser)

        success = agent.run(task, url)

    except Exception as exc:
        logging.getLogger("WebUI").critical(f"Unhandled error: {exc}", exc_info=True)
    finally:
        try:
            browser.close_browser()
        except Exception:
            pass
        root.removeHandler(queue_handler)

    elapsed = time.time() - start
    _last_run_result = {
        "success": success,
        "elapsed": round(elapsed, 2),
        "mode": resolved_mode,
    }
    log_q.put({"type": "done", "success": success, "elapsed": round(elapsed, 2), "mode": resolved_mode})

    with _run_lock:
        _is_running = False


# ────────────────────────────── Routes ───────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/run", methods=["POST"])
def api_run():
    global _is_running, _log_queue

    with _run_lock:
        if _is_running:
            return jsonify({"error": "Agent is already running."}), 409
        _is_running = True

    data = request.get_json(force=True)
    mode      = data.get("mode", "auto")
    provider  = data.get("provider", "gemini")
    url       = data.get("url", "https://ui.shadcn.com/docs/forms/react-hook-form")
    task      = data.get("task", "Navigate to the URL, fill in the Name and Description fields, and click Submit.")
    headless  = bool(data.get("headless", True))
    gemini_key = data.get("gemini_key", "").strip()
    openai_key = data.get("openai_key", "").strip()

    # Fresh queue per run
    _log_queue = queue.Queue()

    t = threading.Thread(
        target=_run_agent_thread,
        args=(mode, provider, url, task, headless, gemini_key, openai_key, _log_queue),
        daemon=True,
    )
    t.start()
    return jsonify({"status": "started"})


@app.route("/api/status")
def api_status():
    return jsonify({"running": _is_running, "last_result": _last_run_result})


@app.route("/api/stream")
def api_stream():
    """Server-Sent Events endpoint – streams log messages to the browser."""

    def generate():
        yield "data: {\"type\": \"connected\"}\n\n"
        while True:
            try:
                item = _log_queue.get(timeout=30)
                yield f"data: {json.dumps(item)}\n\n"
                if item.get("type") == "done":
                    break
            except queue.Empty:
                yield "data: {\"type\": \"ping\"}\n\n"

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/screenshots")
def api_screenshots():
    """Returns a list of screenshot filenames from the most recent run."""
    patterns = [
        "heuristic_*.png",
        "step_*_annotated.png",
        "step_*_raw.png",
    ]
    found = []
    for pat in patterns:
        found.extend(glob.glob(str(BASE_DIR / pat)))

    # Sort by modification time descending
    found.sort(key=os.path.getmtime, reverse=False)

    names = [Path(p).name for p in found]
    return jsonify({"screenshots": names})


@app.route("/screenshots/<filename>")
def serve_screenshot(filename):
    path = BASE_DIR / filename
    if not path.exists() or not path.suffix == ".png":
        return "Not found", 404
    return send_file(str(path), mimetype="image/png")


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000, threaded=True)
