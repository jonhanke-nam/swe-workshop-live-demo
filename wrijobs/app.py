"""Flask app: JSON API + React UI for the WRI job-postings catalog."""

from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from . import db

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = Flask(__name__, static_folder=None)


@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/api/counts")
def api_counts():
    return jsonify(db.counts())


@app.get("/api/jobs")
def api_jobs():
    query = request.args.get("q", "")
    status = request.args.get("status", "open")
    new_since = request.args.get("new_since") or None
    rows = db.search_jobs(query=query, status=status, new_since=new_since)
    return jsonify([dict(r) for r in rows])


@app.get("/api/jobs/<slug>")
def api_job(slug: str):
    row = db.get_job(slug)
    if row is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(dict(row))


def main() -> None:
    db.init_db()
    app.run(debug=True, port=5000)


if __name__ == "__main__":
    main()
