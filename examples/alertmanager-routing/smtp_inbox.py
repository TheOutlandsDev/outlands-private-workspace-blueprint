"""Loopback-only SMTP inbox for the fictional Alertmanager replay."""

import queue
import socketserver


MAX_MESSAGE = 64 * 1024


class Inbox(socketserver.TCPServer):
    def __init__(self):
        self.messages = queue.Queue()
        super().__init__(("127.0.0.1", 0), ReceiveMessage)


class ReceiveMessage(socketserver.StreamRequestHandler):
    timeout = 2

    def reply(self, line):
        self.wfile.write(line + b"\r\n")

    def receive_data(self):
        self.reply(b"354 End with a dot on its own line")
        data = bytearray()
        while len(data) < MAX_MESSAGE:
            line = self.rfile.readline(MAX_MESSAGE - len(data))
            if not line:
                return False
            if line == b".\r\n":
                self.reply(b"250 Message received")
                self.server.messages.put(bytes(data))
                return True
            data.extend(line[1:] if line.startswith(b"..") else line)
        self.reply(b"552 Message too large for fixture")
        return False

    def handle(self):
        self.reply(b"220 example.invalid SMTP replay")
        sender = False
        recipient = False
        while line := self.rfile.readline(512):
            command = line.strip().lower()
            if command.startswith((b"helo ", b"ehlo ")):
                self.reply(b"250 example.invalid")
            elif command == b"mail from:<alerts@example.invalid>":
                sender, recipient = True, False
                self.reply(b"250 Sender OK")
            elif command == b"rcpt to:<inbox@example.invalid>" and sender:
                recipient = True
                self.reply(b"250 Recipient OK")
            elif command == b"data" and recipient:
                if not self.receive_data():
                    return
                sender, recipient = False, False
            elif command == b"quit":
                self.reply(b"221 Bye")
                return
            else:
                self.reply(b"550 Unsupported command or address")
