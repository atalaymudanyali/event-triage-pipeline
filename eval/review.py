"""Local page for checking the pipeline's replies by hand. Uses no AI and no internet.

Run:  python3 eval/review.py      then open http://localhost:8766

Turkish replies come first, then English. Answers are saved next to the run file.
"""

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


def make_handler(run_path: Path):
    tickets = {}
    for name in ("practice", "final"):
        for t in json.loads((HERE / f"tickets_{name}.json").read_text(encoding="utf-8")):
            tickets[t["id"]] = t
    rows = [json.loads(line) for line in run_path.read_text(encoding="utf-8").splitlines()]
    items = [
        {
            "id": r["id"],
            "language": tickets[r["id"]]["language"],
            "customer": tickets[r["id"]]["customer_name"],
            "subject": tickets[r["id"]]["subject"],
            "message": tickets[r["id"]]["message"],
            "reply": r["result"]["draft_response"],
        }
        for r in rows
        if r["type"] == "ticket" and "result" in r
    ]
    items.sort(key=lambda i: (i["language"] != "tr", i["id"]))
    ids = {i["id"] for i in items}
    path = run_path.with_name(run_path.stem + "_review.json")
    answers = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, status=200, content_type="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                self.reply((HERE / "review.html").read_bytes(), content_type="text/html")
            elif self.path == "/api/state":
                rules = (HERE / "REPLY_RULES.md").read_text(encoding="utf-8")
                self.reply({"items": items, "answers": answers, "rules": rules})
            else:
                self.reply({"error": "not found"}, 404)

        def do_POST(self):
            # Browsers can't send this type from another site without asking us first.
            if self.headers.get("Content-Type") != "application/json":
                return self.reply({"error": "send JSON"}, 415)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                answer = {k: body[k] for k in ("clean_language", "unbacked_claim")}
                known = body["id"] in ids and all(isinstance(v, bool) for v in answer.values())
            except (ValueError, KeyError, TypeError):
                known = False
            if not known:
                return self.reply({"error": "bad request"}, 400)
            answers[body["id"]] = answer | {"note": str(body.get("note", "")).strip()}
            temp = path.with_suffix(".tmp")
            text = json.dumps(dict(sorted(answers.items())), ensure_ascii=False, indent=2)
            temp.write_text(text + "\n", encoding="utf-8")
            temp.replace(path)  # swap in one move, so a crash can't leave half a file
            self.reply(answers[body["id"]])

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Check the pipeline's replies by hand.")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--file", type=Path, help="a run file; the newest final run by default")
    args = parser.parse_args()
    runs = sorted((HERE / "results").glob("final_*.jsonl"), key=lambda p: p.stat().st_mtime)
    if not args.file and not runs:
        sys.exit("No final run found yet.")
    run_path = args.file or runs[-1]
    rows = [json.loads(line) for line in run_path.read_text(encoding="utf-8").splitlines()]
    done = sum(r["type"] == "ticket" for r in rows)
    if done < rows[0]["tickets"]:
        sys.exit(f"This run isn't finished yet: {done} of {rows[0]['tickets']} tickets.")
    server = HTTPServer(("127.0.0.1", args.port), make_handler(run_path))
    print(f"Checking {run_path.name}")
    print(f"Open http://localhost:{args.port}  (stop with Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Your answers are saved.")


if __name__ == "__main__":
    main()
