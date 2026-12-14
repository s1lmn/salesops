"""CSV import and deduplication. Keep raw input records separate from matching keys."""

import csv
import io
import json
import re
from typing import Any

import phonenumbers
from fastapi import HTTPException

from .fixtures import KINDS
from .models import Payload

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
KEY = re.compile(r"^[A-Za-z0-9_.-]{1,60}$")


def phone(value: str, region: str | None = None) -> str | None:
    if not value.startswith("+") and not region:
        return None
    try:
        parsed = phonenumbers.parse(value, region)
        if phonenumbers.is_valid_number(parsed) and not parsed.extension:
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException:
        pass
    return None


def matches(contacts: list[Payload]) -> list[Payload]:
    seen_mail: dict[str, str] = {}
    seen_phone: dict[str, str] = {}
    pairs: list[Payload] = []
    for row in contacts:
        address = row["email"].strip().casefold()
        number = phone(row.get("phone", ""), row.get("country") or None)
        uid = row["id"]
        email_match = seen_mail.get(address)
        tel_match = seen_phone.get(number) if number else None
        if email_match:
            pairs.append({"left": email_match, "right": uid, "reason": "email"})
        if tel_match and tel_match != email_match:
            pairs.append({"left": tel_match, "right": uid, "reason": "phone"})
        if address:
            seen_mail.setdefault(address, uid)
        if number:
            seen_phone.setdefault(number, uid)
    return pairs


def parse_csv(raw: str) -> tuple[Payload, list[Payload]]:
    if len(raw.encode()) > 250000 or "\x00" in raw:
        raise HTTPException(413, "Лимит UTF-8 CSV: 250 КБ; без нулевых байтов")
    data: Payload = {k: [] for k in KINDS}
    errors = []
    seen = set()
    try:
        reader = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")), strict=True)
        headers = reader.fieldnames or []
        if (
            not {"id", "name", "email"} <= set(headers)
            or not set(headers) <= {"id", "name", "email", "phone", "country"}
            or len(set(headers)) != len(headers)
        ):
            raise HTTPException(422, "Заголовок: id,name,email[,phone,country]")
        for row in reader:
            if reader.line_num > 1001:
                raise HTTPException(413, "Максимум 1000 строк")
            cleaned = {k: (v or "").strip() for k, v in row.items() if k is not None}
            key = cleaned["id"]
            issues = []
            if None in row or any(len(v) > 150 or not v.isprintable() for v in cleaned.values() if v):
                issues.append("Неверное число столбцов, длина или управляющий символ")
            if not KEY.fullmatch(key) or key in seen:
                issues.append("Некорректный или повторный id")
            if not cleaned["name"]:
                issues.append("Пустое имя")
            if not EMAIL.fullmatch(cleaned["email"]):
                issues.append("Неверный email")
            if cleaned.get("country") and cleaned["country"] not in phonenumbers.SUPPORTED_REGIONS:
                issues.append("Неверная страна ISO-2")
            if issues:
                errors.append({"line": reader.line_num, "errors": issues})
            else:
                seen.add(key)
                data["contacts"].append(cleaned)
    except csv.Error as exc:
        raise HTTPException(422, f"Ошибка CSV в строке {reader.line_num}") from exc
    return data, errors


def safe_cell(value: Any) -> str:
    result = (
        json.dumps(value, ensure_ascii=False)
        if isinstance(value, (dict, list))
        else str(value if value is not None else "")
    )
    if result.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) or result.startswith(
        ("\r", "\n", "\t")
    ):
        return "'" + result
    return result


def export_csv(items: list[Payload]) -> bytes:
    buf = io.StringIO(newline="")
    keys = list(dict.fromkeys(k for row in items for k in row))
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)
    writer.writerow([safe_cell(k) for k in keys])
    for row in items:
        writer.writerow([safe_cell(row.get(k)) for k in keys])
    return buf.getvalue().encode("utf-8-sig")
