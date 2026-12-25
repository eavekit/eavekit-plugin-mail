"""假的邮箱服务器，收到的信放在 box 里。"""
import email
import email.policy
import socketserver
import threading
from contextlib import contextmanager


class FakePost(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self):
        self.box, self.broken = [], False
        super().__init__(("127.0.0.1", 0), Talk)


class Talk(socketserver.StreamRequestHandler):
    def handle(self):
        say = lambda line: self.wfile.write(line.encode() + b"\r\n")
        if self.server.broken:
            return say("554 busy")
        say("220 fake")
        for line in self.rfile:
            word = line[:4].upper()
            if word == b"DATA":
                say("354 go")
                raw = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    raw += part.removeprefix(b".")
                self.server.box.append(email.message_from_bytes(raw, policy=email.policy.default))
            say("221 bye" if word == b"QUIT" else "250 ok")
            if word == b"QUIT":
                return


@contextmanager
def fake_post():
    with FakePost() as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()



