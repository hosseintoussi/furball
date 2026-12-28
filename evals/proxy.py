"""The one way out of a sealed eval. `out SOCKET` stands outside and connects to Anthropic only; `in SOCKET` stands inside and brings connections to it."""
import re
import socket
import sys
import threading

ALLOWED = re.compile(rb"CONNECT ((?:[\w-]+\.)*(?:anthropic\.com|claude\.com|claude\.ai)):443 ")


def pour(a, b):
    try:
        while data := a.recv(65536):
            b.sendall(data)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def join(a, b):
    threading.Thread(target=pour, args=(a, b), daemon=True).start()
    pour(b, a)


def let_out(c):
    head = b""
    while b"\r\n\r\n" not in head and len(head) < 20000:
        more = c.recv(4096)
        if not more:
            return
        head += more
    to = ALLOWED.match(head)
    if not to:
        try:
            c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        except OSError:
            pass  # it has hung up already
        return c.close()
    there = socket.create_connection((to[1].decode(), 443), 20)
    there.settimeout(None)
    c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
    join(c, there)


def bring(c, path):
    s = socket.socket(socket.AF_UNIX)
    s.connect(path)
    join(c, s)


def serve(way, path):
    if way == "out":
        door = socket.socket(socket.AF_UNIX)
        door.bind(path)
    else:
        door = socket.create_server(("127.0.0.1", 3128))
    door.listen(50)
    while True:
        c, _ = door.accept()
        threading.Thread(target=let_out if way == "out" else bring, args=(c,) if way == "out" else (c, path), daemon=True).start()


if __name__ == "__main__":
    serve(*sys.argv[1:3])
