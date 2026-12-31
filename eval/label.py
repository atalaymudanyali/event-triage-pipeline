"""Local page for labelling the test tickets by hand. Uses no AI and no internet.

Run:  python3 eval/label.py      then open http://localhost:8765

Every choice is saved straight away in eval/labels/human.json. The first pick is stored
before the draft label is shown, so how often the two agree can be reported honestly.
"""

import argparse
import json
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).parent
CATEGORIES = [
    "order_issue",
    "payment_problem",
    "product_defect",
    "delivery_delay",
    "account_access",
    "refund_request",
    "general_inquiry",
]
URGENCIES = ["low", "medium", "high", "critical"]


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def make_handler(labels_path: Path):
    tickets = read_json(HERE / "tickets_practice.json") + read_json(HERE / "tickets_final.json")
    ids = {t["id"] for t in tickets}
    drafts = read_json(HERE / "labels" / "draft.json")
    labels = read_json(labels_path, {})

    def save():
        labels_path.parent.mkdir(parents=True, exist_ok=True)
        temp = labels_path.with_suffix(".tmp")
        text = json.dumps(dict(sorted(labels.items())), ensure_ascii=False, indent=2)
        temp.write_text(text + "\n", encoding="utf-8")
        temp.replace(labels_path)  # swap in one move, so a crash can't leave half a file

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
                self.reply((HERE / "label.html").read_bytes(), content_type="text/html")
            elif self.path == "/api/state":
                # Drafts are sent only for tickets that already have a first pick.
                self.reply(
                    {
                        "tickets": tickets,
                        "labels": labels,
                        "drafts": {i: drafts[i] for i in labels},
                    }
                )
            elif self.path == "/api/rules":
                self.reply((HERE / "LABEL_RULES.md").read_bytes(), content_type="text/plain")
            else:
                self.reply({"error": "not found"}, 404)

        def do_POST(self):
            # Browsers can't send this type from another site without asking us first.
            if self.headers.get("Content-Type") != "application/json":
                return self.reply({"error": "send JSON"}, 415)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                ticket_id = body["id"]
                pick = {"category": body["category"], "urgency": body["urgency"]}
            except (ValueError, KeyError, TypeError):
                return self.reply({"error": "bad request"}, 400)
            if (
                ticket_id not in ids
                or pick["category"] not in CATEGORIES
                or pick["urgency"] not in URGENCIES
            ):
                return self.reply({"error": "unknown ticket or label"}, 400)

            if self.path == "/api/pick":
                # The first pick is written once and never replaced.
                labels.setdefault(ticket_id, {"first_pick": pick, **pick, "done": False})
            elif self.path == "/api/final" and ticket_id in labels:
                labels[ticket_id] |= {
                    **pick,
                    "note": str(body.get("note", "")).strip(),
                    "done": True,
                    "labelled_at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
            else:
                return self.reply({"error": "not found"}, 404)
            save()
            self.reply({"label": labels[ticket_id], "draft": drafts[ticket_id]})

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Label the test tickets by hand.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--labels", type=Path, default=HERE / "labels" / "human.json")
    args = parser.parse_args()
    server = HTTPServer(("127.0.0.1", args.port), make_handler(args.labels))
    print(f"Open http://localhost:{args.port}  (stop with Ctrl+C)")
    print(f"Labels are saved in {args.labels}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. Your labels are saved.")


if __name__ == "__main__":
    main()
