import os
import time
import uuid
from functools import wraps

import bcrypt
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request

from db import friendship_key, get_db

load_dotenv()

app = Flask(__name__)

# token -> username. In-memory on purpose: this is a small fan-project server,
# not a production auth system. Sessions are lost on restart.
SESSIONS = {}

# username -> last heartbeat unix time, used to show "online" in the friends list.
ONLINE = {}
ONLINE_TTL_SECONDS = 30


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else None
        username = SESSIONS.get(token)
        if not username:
            return jsonify(error="unauthorized"), 401
        g.username = username
        ONLINE[username] = time.time()
        return fn(*args, **kwargs)

    return wrapper


def is_online(username):
    last = ONLINE.get(username)
    return last is not None and (time.time() - last) < ONLINE_TTL_SECONDS


def bad_request(message):
    return jsonify(error=message), 400


@app.post("/signup")
def signup():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    if not username or not password:
        return bad_request("username and password are required")
    if len(password) < 4:
        return bad_request("password must be at least 4 characters")

    db = get_db()
    if db.users.find_one({"username": username}):
        return jsonify(error="username already taken"), 409

    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    db.users.insert_one(
        {
            "username": username,
            "password_hash": password_hash,
            "high_score": 0,
            "pvp_wins": 0,
            "created_at": time.time(),
        }
    )

    token = uuid.uuid4().hex
    SESSIONS[token] = username
    ONLINE[username] = time.time()
    return jsonify(token=token, username=username), 201


@app.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""

    db = get_db()
    user = db.users.find_one({"username": username})
    if not user or not bcrypt.checkpw(password.encode("utf-8"), user["password_hash"]):
        return jsonify(error="invalid username or password"), 401

    token = uuid.uuid4().hex
    SESSIONS[token] = username
    ONLINE[username] = time.time()
    return jsonify(token=token, username=username), 200


@app.post("/heartbeat")
@require_auth
def heartbeat():
    return jsonify(ok=True)


@app.post("/friends/request")
@require_auth
def friend_request():
    data = request.get_json(silent=True) or {}
    target = (data.get("username") or "").strip().lower()
    me = g.username
    if not target:
        return bad_request("username is required")
    if target == me:
        return bad_request("you can't friend yourself")

    db = get_db()
    if not db.users.find_one({"username": target}):
        return jsonify(error="no such user"), 404

    user_a, user_b = friendship_key(me, target)
    existing = db.friendships.find_one({"user_a": user_a, "user_b": user_b})

    if existing:
        if existing["status"] == "accepted":
            return jsonify(status="accepted", message="already friends")
        if existing["requested_by"] == me:
            return jsonify(status="pending", message="request already sent")
        # the target had already requested us -> this request accepts it
        db.friendships.update_one({"_id": existing["_id"]}, {"$set": {"status": "accepted"}})
        return jsonify(status="accepted", message="friend request accepted")

    db.friendships.insert_one(
        {
            "user_a": user_a,
            "user_b": user_b,
            "status": "pending",
            "requested_by": me,
            "created_at": time.time(),
        }
    )
    return jsonify(status="pending"), 201


@app.post("/friends/accept")
@require_auth
def friend_accept():
    data = request.get_json(silent=True) or {}
    requester = (data.get("username") or "").strip().lower()
    me = g.username
    if not requester:
        return bad_request("username is required")

    db = get_db()
    user_a, user_b = friendship_key(me, requester)
    existing = db.friendships.find_one({"user_a": user_a, "user_b": user_b})
    if not existing or existing["status"] != "pending" or existing["requested_by"] != requester:
        return jsonify(error="no pending request from that user"), 404

    db.friendships.update_one({"_id": existing["_id"]}, {"$set": {"status": "accepted"}})
    return jsonify(status="accepted")


@app.get("/friends/requests")
@require_auth
def friend_requests():
    me = g.username
    db = get_db()
    docs = db.friendships.find(
        {"status": "pending", "requested_by": {"$ne": me}, "$or": [{"user_a": me}, {"user_b": me}]}
    )
    requesters = [d["user_a"] if d["user_b"] == me else d["user_b"] for d in docs]
    return jsonify(requests=requesters)


@app.get("/friends")
@require_auth
def friends_list():
    me = g.username
    db = get_db()
    docs = db.friendships.find({"status": "accepted", "$or": [{"user_a": me}, {"user_b": me}]})
    friends = []
    for d in docs:
        other = d["user_a"] if d["user_b"] == me else d["user_b"]
        friends.append({"username": other, "online": is_online(other)})
    return jsonify(friends=friends)


def _are_friends(db, user1, user2):
    user_a, user_b = friendship_key(user1, user2)
    doc = db.friendships.find_one({"user_a": user_a, "user_b": user_b, "status": "accepted"})
    return doc is not None


@app.post("/challenges")
@require_auth
def create_challenge():
    data = request.get_json(silent=True) or {}
    opponent = (data.get("opponent") or "").strip().lower()
    me = g.username
    if not opponent:
        return bad_request("opponent is required")

    db = get_db()
    if not _are_friends(db, me, opponent):
        return jsonify(error="you can only challenge friends"), 403
    if not is_online(opponent):
        return jsonify(error="that friend is not online"), 409

    match_id = uuid.uuid4().hex
    db.matches.insert_one(
        {
            "match_id": match_id,
            "challenger": me,
            "opponent": opponent,
            "status": "pending",
            "winner": None,
            "created_at": time.time(),
        }
    )
    return jsonify(match_id=match_id, status="pending"), 201


@app.get("/challenges/pending")
@require_auth
def pending_challenges():
    me = g.username
    db = get_db()
    docs = db.matches.find({"opponent": me, "status": "pending"})
    return jsonify(challenges=[{"match_id": d["match_id"], "challenger": d["challenger"]} for d in docs])


def _find_match_for_user(db, match_id, username):
    match = db.matches.find_one({"match_id": match_id})
    if not match or username not in (match["challenger"], match["opponent"]):
        return None
    return match


@app.get("/challenges/<match_id>")
@require_auth
def challenge_status(match_id):
    db = get_db()
    match = _find_match_for_user(db, match_id, g.username)
    if not match:
        return jsonify(error="no such match"), 404
    return jsonify(
        match_id=match["match_id"],
        status=match["status"],
        challenger=match["challenger"],
        opponent=match["opponent"],
        winner=match.get("winner"),
        relay_port=int(os.environ.get("RELAY_PORT", 6001)),
    )


@app.post("/challenges/<match_id>/accept")
@require_auth
def accept_challenge(match_id):
    db = get_db()
    match = db.matches.find_one({"match_id": match_id})
    if not match or match["opponent"] != g.username:
        return jsonify(error="no such match"), 404
    if match["status"] != "pending":
        return bad_request("match is not pending")

    db.matches.update_one({"_id": match["_id"]}, {"$set": {"status": "active"}})
    return jsonify(
        match_id=match_id,
        status="active",
        relay_port=int(os.environ.get("RELAY_PORT", 6001)),
    )


@app.post("/challenges/<match_id>/decline")
@require_auth
def decline_challenge(match_id):
    db = get_db()
    match = db.matches.find_one({"match_id": match_id})
    if not match or match["opponent"] != g.username:
        return jsonify(error="no such match"), 404
    db.matches.update_one({"_id": match["_id"]}, {"$set": {"status": "declined"}})
    return jsonify(status="declined")


@app.post("/challenges/<match_id>/finish")
@require_auth
def finish_challenge(match_id):
    data = request.get_json(silent=True) or {}
    winner = (data.get("winner") or "").strip().lower()

    db = get_db()
    match = _find_match_for_user(db, match_id, g.username)
    if not match:
        return jsonify(error="no such match"), 404
    if winner not in (match["challenger"], match["opponent"]):
        return bad_request("winner must be one of the two players")

    db.matches.update_one({"_id": match["_id"]}, {"$set": {"status": "finished", "winner": winner}})
    db.users.update_one({"username": winner}, {"$inc": {"pvp_wins": 1}})
    return jsonify(status="finished", winner=winner)


@app.get("/leaderboard")
def leaderboard():
    db = get_db()
    docs = db.users.find({}, {"username": 1, "high_score": 1}).sort("high_score", -1).limit(20)
    return jsonify(leaderboard=[{"username": d["username"], "high_score": d.get("high_score", 0)} for d in docs])


@app.post("/leaderboard")
@require_auth
def post_score():
    data = request.get_json(silent=True) or {}
    try:
        score = int(data.get("score"))
    except (TypeError, ValueError):
        return bad_request("score must be an integer")

    db = get_db()
    user = db.users.find_one({"username": g.username})
    if score > user.get("high_score", 0):
        db.users.update_one({"username": g.username}, {"$set": {"high_score": score}})
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(
        host=os.environ.get("API_HOST", "0.0.0.0"),
        port=int(os.environ.get("API_PORT", 5000)),
        threaded=True,
    )
