"""假的邮箱服务器，收到的信放在 box 里。"""
import email
import email.policy
import socketserver
import threading
from base64 import b64decode
from contextlib import contextmanager


class FakePost(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self):
        self.box, self.broken, self.lines, self.most = [], False, 0, 0  # most 是一个连接最多收几封，0 不限
        self.says = {}  # 哪个命令要回什么难听的话，例如 {"DATA": "550 too many"}
        super().__init__(("127.0.0.1", 0), Talk)


class Talk(socketserver.StreamRequestHandler):
    def handle(self):
        say = lambda line: self.wfile.write(line.encode() + b"\r\n")
        if self.server.broken:
            return say("554 busy")
        self.server.lines += 1
        got = 0
        say("220 fake")
        for line in self.rfile:
            word = line[:4].upper()
            if word == b"MAIL" and self.server.most and got == self.server.most:
                return say("421 enough")
            if word.decode() in self.server.says:
                say(self.server.says[word.decode()])
                continue
            if word == b"EHLO":
                say("250-fake\r\n250 AUTH PLAIN")
                continue
            if word == b"AUTH":
                self.server.login = b64decode(line.split()[2]).decode().split("\0")[1:]
                say("235 ok")
                continue
            if word == b"DATA":
                got += 1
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



