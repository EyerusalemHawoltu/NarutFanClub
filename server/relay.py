"""Raw TCP relay for real-time PvP match traffic.

Protocol: a client connects and sends `JOIN <match_id> <username>\\n` as its
first line. Once two clients have JOINed the same match_id, both get a
`READY\\n` line back, and from then on every newline-delimited line one
client sends is forwarded verbatim to the other. The server does not
interpret game state at all -- it's a pure relay between two trusted peers.
"""
import os
import socket
import threading
import time

from dotenv import load_dotenv

load_dotenv()

JOIN_TIMEOUT_SECONDS = 120

_lock = threading.Lock()
_waiting = {}  # match_id -> (conn, username)
_peers = {}  # conn -> peer_conn


def _recv_line(conn, buf):
    while b"\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            return None, buf
        buf += chunk
    line, _, rest = buf.partition(b"\n")
    return line, rest


def _pair_with_waiting(conn, match_id):
    with _lock:
        if match_id in _waiting:
            peer_conn, _peer_username = _waiting.pop(match_id)
            _peers[conn] = peer_conn
            _peers[peer_conn] = conn
            return peer_conn
        _waiting[match_id] = (conn, None)
        return None


def _wait_for_pairing(conn, match_id):
    deadline = time.time() + JOIN_TIMEOUT_SECONDS
    while time.time() < deadline:
        with _lock:
            if conn in _peers:
                return True
        time.sleep(0.1)
    with _lock:
        waiting_entry = _waiting.get(match_id)
        if waiting_entry and waiting_entry[0] is conn:
            del _waiting[match_id]
    return False


def _cleanup(conn):
    with _lock:
        peer = _peers.pop(conn, None)
        if peer is not None:
            _peers.pop(peer, None)
    try:
        conn.close()
    except OSError:
        pass


def handle_client(conn, addr):
    buf = b""
    try:
        line, buf = _recv_line(conn, buf)
        if not line:
            conn.close()
            return

        parts = line.decode("utf-8", "ignore").split(" ", 2)
        if len(parts) < 3 or parts[0] != "JOIN":
            conn.close()
            return
        match_id = parts[1]

        peer_conn = _pair_with_waiting(conn, match_id)
        if peer_conn is None:
            if not _wait_for_pairing(conn, match_id):
                conn.close()
                return
        else:
            for c in (conn, peer_conn):
                try:
                    c.sendall(b"READY\n")
                except OSError:
                    pass

        while True:
            line, buf = _recv_line(conn, buf)
            if line is None:
                break
            with _lock:
                peer = _peers.get(conn)
            if peer is None:
                break
            try:
                peer.sendall(line + b"\n")
            except OSError:
                break
    except OSError:
        pass
    finally:
        _cleanup(conn)


def serve(host=None, port=None):
    host = host or os.environ.get("RELAY_HOST", "0.0.0.0")
    port = port or int(os.environ.get("RELAY_PORT", 6001))
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen(16)
    print("Relay server listening on {0}:{1}".format(host, port))
    while True:
        conn, addr = server.accept()
        threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()


if __name__ == "__main__":
    serve()
