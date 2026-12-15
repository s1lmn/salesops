"""Exercise one synthetic draft against a disposable, loopback-only SMTP sink.

Not part of SalesOps runtime. The sink cannot relay, has no mailbox and is
bound to a random port on 127.0.0.1. No input, host or recipient flags.
"""

import asyncio
import smtplib
from email import policy
from email.parser import BytesParser
from io import BytesIO

from aiosmtpd.smtp import SMTP
from pypdf import PdfReader

from salesops.documents import draft
from salesops.models import Proposal, Template

HOST = "127.0.0.1"
FROM = "local-test@example.invalid"
TO = "capture@example.invalid"


class Capture:
    def __init__(self) -> None:
        self.received: list[bytes] = []

    async def handle_DATA(self, server, session, envelope):
        if self.received or envelope.mail_from != FROM or envelope.rcpt_tos != [TO]:
            return "550 This sink accepts one fixed local test envelope"
        self.received.append(envelope.original_content)
        return "250 Captured in memory"


def submit(port: int, content: bytes):
    with smtplib.SMTP(HOST, port, local_hostname="localhost", timeout=5) as client:
        rejected = client.sendmail(FROM, [TO], content)
        assert not rejected


async def verify():
    tpl = Template(
        key="main",
        seller="Студия Демо",
        details="Локальная проверка",
        heading="Коммерческое предложение",
        footer="Демо, не для оплаты",
    )
    sample = Proposal(
        id="000000000001",
        buyer="Команда демо",
        lead="L-0001",
        created="2026-12-15T00:00:00+00:00",
        lines=[{"title": "Аудит", "qty": 2, "price": 12501, "total": 25002}],
        total=25002,
    )
    content = draft(sample, tpl)
    sink = Capture()
    loop = asyncio.get_running_loop()
    server = await loop.create_server(
        lambda: SMTP(sink, hostname="localhost", loop=loop, timeout=5, data_size_limit=500_000),
        HOST,
        0,
    )
    async with server:
        port = server.sockets[0].getsockname()[1]
        await asyncio.to_thread(submit, port, content)
    (payload,) = sink.received
    assert payload == content
    msg = BytesParser(policy=policy.default).parsebytes(payload)
    assert msg["To"] is None and msg["X-Unsent"] == "1"
    (pdf,) = msg.iter_attachments()
    assert pdf.get_content_type() == "application/pdf"
    assert "250,02 ₽" in PdfReader(BytesIO(pdf.get_content())).pages[0].extract_text()
    print("PASS 127.0.0.1 only: one MIME draft captured byte-for-byte; one PDF, RUB 250.02.")
    print("No relay, external recipient, production credentials or network CRM used.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to keep the checks enabled")
    asyncio.run(verify())
