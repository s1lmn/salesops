from datetime import datetime
from email import policy
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from threading import Lock

from docx import Document
from docx.shared import Mm, Pt, RGBColor
from fastapi import HTTPException
from jinja2 import Environment, StrictUndefined
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from .db import audit, short_id, utcnow
from .models import Lead, Payload, Proposal, Template
from .schemas import DocInput

PDF_LOCK = Lock()
INK = "#172F38"
TEAL = "#086F62"
MUTED = "#56707D"
FOG = "#E9F4F3"


def prepare(db: Session, req: DocInput, actor: str) -> Payload:
    if not db.get(Lead, req.lead):
        raise HTTPException(404, "Нет такой заявки")
    lines = [{**line.model_dump(), "total": line.qty * line.price} for line in req.lines]
    proposal = Proposal(
        id=short_id(),
        buyer=req.buyer,
        lead=req.lead,
        lines=lines,
        total=sum(row["total"] for row in lines),
        created=utcnow(),
    )
    db.add(proposal)
    audit(db, actor, "proposal.preview", proposal.id)
    return {
        "id": proposal.id,
        "total": proposal.total,
        "lines": proposal.lines,
        "buyer": proposal.buyer,
        "lead": proposal.lead,
    }


def confirm(db: Session, uid: str, actor: str) -> Payload:
    proposal = db.get(Proposal, uid)
    if not proposal:
        raise HTTPException(404, "Документ не найден")
    lead = db.get(Lead, proposal.lead)
    if not lead or not lead.consent:
        raise HTTPException(409, "Нет согласия на контакт")
    created = not proposal.simulated
    if created:
        proposal.simulated = utcnow()
        audit(db, actor, "proposal.simulation-only", uid)
    return {"id": uid, "simulated": True, "created": created, "delivered": False}


def rub(amount: int) -> str:
    return (f"{amount // 100:,},{amount % 100:02d} ₽").replace(
        ",", " ", f"{amount // 100:,}".count(",")
    )


def footer(doc: Proposal, tpl: Template) -> str:
    return (
        Environment(undefined=StrictUndefined, autoescape=False)
        .from_string(tpl.footer)
        .render(buyer=doc.buyer)
    )


def row_values(row: Payload) -> list[str]:
    return [row["title"], str(row["qty"]), rub(row["price"]), rub(row["total"])]


def pdf(doc: Proposal, tpl: Template) -> bytes:
    with PDF_LOCK:
        folder = Path("/usr/share/fonts/truetype/dejavu")
        for face, file in (("Sans", "DejaVuSans.ttf"), ("Bold", "DejaVuSans-Bold.ttf")):
            if face not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(face, str(folder / file)))
        stream = BytesIO()
        page = canvas.Canvas(stream, pagesize=A4)
        page.setTitle(tpl.heading)
        w, h = A4

        def write(
            x: float,
            y: float,
            value: str,
            size: float = 10,
            face: str = "Sans",
            color: str = INK,
            limit: float = 500,
            right: bool = False,
        ):
            width = pdfmetrics.stringWidth(value, face, size)
            size *= min(1, limit / max(width, 1))
            page.setFont(face, size)
            page.setFillColor(HexColor(color))
            (page.drawRightString if right else page.drawString)(x, h - y, value)

        def box(y: float, height: float, color: str):
            page.setFillColor(HexColor(color))
            page.roundRect(38, h - y - height, w - 76, height, 5, stroke=0, fill=1)

        write(42, 54, tpl.seller, 14, "Bold", TEAL)
        write(
            w - 42,
            53,
            "№ " + doc.id.upper() + "  /  " + doc.created[:10],
            10,
            "Sans",
            MUTED,
            right=True,
        )
        write(42, 76, tpl.details, 9, "Sans", MUTED)
        write(42, 140, tpl.heading, 27, "Bold")
        write(42, 171, "Заказчик: " + doc.buyer, 12)
        write(42, 199, "Заявка " + doc.lead, 10, "Sans", MUTED)
        box(226, 34, INK)
        for x, title, right in (
            (48, "Услуга", False),
            (319, "Кол-во", True),
            (422, "Цена", True),
            (546, "Стоимость", True),
        ):
            write(x, 247, title, 9, "Bold", "#FFFFFF", right=right)
        for i, line in enumerate(doc.lines):
            y = 266 + i * 35
            if i % 2 == 0:
                box(y, 33, "#F2F7F7")
            for j, value in enumerate(row_values(line)):
                write(
                    (48, 319, 422, 546)[j],
                    y + 21,
                    value,
                    10,
                    "Bold" if j == 3 else "Sans",
                    limit=(225, 42, 94, 117)[j],
                    right=j > 0,
                )
        y = 275 + len(doc.lines) * 35
        box(y, 52, FOG)
        write(48, y + 33, "Итого", 14, "Bold", TEAL)
        write(546, y + 33, rub(doc.total), 16, "Bold", TEAL, right=True)
        write(42, 759, footer(doc, tpl), 9, "Sans", MUTED)
        write(42, 796, "SALESOPS   /   ПРЕДПРОСМОТР", 8, "Bold", TEAL)
        write(551, 796, "01   /   01", 8, "Bold", MUTED, right=True)
        page.showPage()
        page.save()
        return stream.getvalue()


def draft(doc: Proposal, tpl: Template) -> bytes:
    """Portable MIME draft. No envelope, recipient, contact lookup or transport."""
    msg = EmailMessage(policy=policy.SMTP)
    msg["Date"] = datetime.fromisoformat(doc.created)
    msg["Subject"] = f"{tpl.heading} № {doc.id.upper()} · Демо"
    msg["X-Unsent"] = "1"
    msg.set_content(
        f"Здравствуйте!\n\nВо вложении предложение для {doc.buyer}.\n"
        f"Позиций: {len(doc.lines)}. Итого: {rub(doc.total)} (без НДС).\n"
        "Срок действия: 14 дней. Демо, не для оплаты.\n\n"
        f"{tpl.seller}\n",
        charset="utf-8",
        cte="quoted-printable",
    )
    msg.add_attachment(
        pdf(doc, tpl),
        maintype="application",
        subtype="pdf",
        filename=f"salesops-{doc.id}.pdf",
    )
    return msg.as_bytes()


def docx(doc: Proposal, tpl: Template) -> bytes:
    file = Document()
    section = file.sections[0]
    section.page_height = Mm(297)
    section.page_width = Mm(210)
    section.left_margin = section.right_margin = Mm(16)
    file.styles["Normal"].font.size = Pt(10)
    file.styles["Normal"].font.name = "Arial"
    file.add_paragraph(tpl.seller + " · " + tpl.details)
    file.add_heading(tpl.heading, 0)
    file.add_paragraph(f"№ {doc.id.upper()} от {doc.created[:10]} · Заявка {doc.lead}")
    file.add_paragraph("Заказчик: " + doc.buyer)
    table = file.add_table(rows=0, cols=4)
    table.style = "Light Shading Accent 1"
    table.autofit = False
    for col, width in zip(table.columns, [77, 18, 39, 44], strict=True):
        col.width = Mm(width)
    for values in [["Услуга", "Кол-во", "Цена", "Стоимость"], *[row_values(row) for row in doc.lines]]:
        for i, cell in enumerate(table.add_row().cells):
            cell.text = values[i]
    total = file.add_heading("Итого: " + rub(doc.total), 1)
    total.runs[0].font.color.rgb = RGBColor.from_string("086F62")
    file.add_paragraph(footer(doc, tpl))
    buf = BytesIO()
    file.save(buf)
    return buf.getvalue()
