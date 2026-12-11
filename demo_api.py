"""Standalone demo API (port 8081) - the original demo, kept runnable.

The main app (app.py) already includes this API under /demo/*, so you
only need this file if you want the demo as a separate service, e.g.
to practise testing an "external" API.

    python demo_api.py     # http://127.0.0.1:8081

Demo login: user@example.com / ValidPassword123
"""
from flask import Flask, jsonify, request

import core

app = Flask(__name__)


@app.get("/")
def info():
    return jsonify({
        "service": "demo-api",
        "endpoints": ["GET /health", "POST /login", "GET /users", "POST /register"],
        "demo_credentials": {"email": core.DEMO_EMAIL, "password": core.DEMO_PASSWORD},
    })


@app.get("/health")
def health():
    return jsonify({"status": "ok", "service": "demo-api"})


@app.post("/login")
def login():
    status, body = core.demo_login(request.get_json(silent=True))
    return jsonify(body), status


@app.get("/users")
def users():
    return jsonify({"users": core.demo_users()})


@app.post("/register")
def register():
    status, body = core.demo_register(request.get_json(silent=True))
    return jsonify(body), status


if __name__ == "__main__":
    print("Demo API running at http://127.0.0.1:8081")
    app.run(host="127.0.0.1", port=8081)
