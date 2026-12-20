"""A tiny local mail server that keeps what it receives instead of delivering it. For tests and the local demo only.

    from scripts.mail_sink import MailSink
    sink = MailSink(); sink.start(); ... sink.messages ... sink.stop()

It speaks just enough SMTP (EHLO, optional AUTH PLAIN, MAIL, RCPT, DATA, QUIT). Nothing leaves this computer.
"""

import base64
import socketserver
import threading
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Received:
    mail_from: str
    rcpt_to: tuple[str, ...]
    data: bytes


class MailSink:
    def __init__(self, port: int = 0, require_auth: tuple[str, str] | None = None, save_to: Path | None = None) -> None:
        self.messages: list[Received] = []
        self.logins: list[str] = []  # user names that logged in (never the password)
        self.failures_left = 0
        self._auth, self._save_to, self._lock = require_auth, save_to, threading.Lock()
        sink = self

        class Handler(socketserver.StreamRequestHandler):
            def reply(self, line: str) -> None:
                self.wfile.write((line + "\r\n").encode())

            def handle(self) -> None:
                self.reply("220 mail-sink ready")
                mail_from, authed = "", sink._auth is None
                rcpts: list[str] = []
                while True:
                    raw = self.rfile.readline()
                    if not raw:
                        return
                    line = raw.decode(errors="replace").strip()
                    verb = line.split(" ", 1)[0].upper()
                    if verb in ("EHLO", "HELO"):
                        self.reply("250-mail-sink")
                        if sink._auth is not None:
                            self.reply("250-AUTH PLAIN")
                        self.reply("250 OK")
                    elif verb == "AUTH":
                        _, _, rest = line.split(" ", 2) if line.count(" ") >= 2 else (None, None, "")
                        user, password = (base64.b64decode(rest).split(b"\0")[1:] + [b"", b""])[:2] if rest else (b"", b"")
                        authed = sink._auth is not None and (user.decode(), password.decode()) == sink._auth
                        if authed:
                            sink.logins.append(user.decode())
                        self.reply("235 authenticated" if authed else "535 authentication failed")
                    elif verb == "MAIL":
                        with sink._lock:
                            failing = sink.failures_left > 0
                            if failing:
                                sink.failures_left -= 1
                        if failing:
                            self.reply("421 try again later")
                            return
                        if not authed:
                            self.reply("530 authentication required")
                            continue
                        mail_from, rcpts = line.split(":", 1)[1].strip().strip("<>"), []
                        self.reply("250 OK")
                    elif verb == "RCPT":
                        rcpts.append(line.split(":", 1)[1].strip().strip("<>"))
                        self.reply("250 OK")
                    elif verb == "DATA":
                        self.reply("354 end with a line holding only a dot")
                        chunks = []
                        while True:
                            part = self.rfile.readline()
                            if part in (b".\r\n", b""):
                                break
                            chunks.append(part[1:] if part.startswith(b"..") else part)
                        got = Received(mail_from, tuple(rcpts), b"".join(chunks))
                        with sink._lock:
                            sink.messages.append(got)
                            if sink._save_to:
                                sink._save_to.mkdir(parents=True, exist_ok=True)
                                (sink._save_to / f"{len(sink.messages):04d}.eml").write_bytes(got.data)
                        self.reply("250 OK queued")
                    elif verb in ("RSET", "NOOP"):
                        self.reply("250 OK")
                    elif verb == "QUIT":
                        self.reply("221 bye")
                        return
                    else:
                        self.reply("502 not supported")

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self._server = Server(("127.0.0.1", port), Handler)
        self.port: int = self._server.server_address[1]

    def start(self) -> "MailSink":
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
