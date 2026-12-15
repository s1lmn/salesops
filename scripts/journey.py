"""Exercise the production web entry point on a fresh, synthetic workspace.

Set CAPTURE=1 to refresh six screenshots, CAPTURE_CONFLICT=1 to refresh both reports,
and RECORD=1 for a human-paced
walkthrough. CHROMIUM_PATH can point to an installed Chromium instead of Playwright's.
"""

import os
from contextlib import suppress
from email import policy
from email.parser import BytesParser
from pathlib import Path
from time import perf_counter

from playwright.sync_api import Page, expect, sync_playwright

BASE = "http://127.0.0.1:3722"
CAPTURE = os.getenv("CAPTURE") == "1"
RECORD = os.getenv("RECORD") == "1"
ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"
VIEW = {"width": 1440, "height": 960}


def assert_fit(page: Page):
    size = page.evaluate("[document.documentElement.scrollWidth,window.innerWidth]")
    assert size[0] <= size[1], (page.url, size)


def snapshot(page: Page, name: str):
    page.evaluate("document.fonts.ready")
    assert_fit(page)
    if CAPTURE:
        SHOTS.mkdir(parents=True, exist_ok=True)
        close = page.get_by_role("button", name="Скрыть", exact=True)
        if close.is_visible():
            close.click()
        page.evaluate("window.scrollTo(0,0)")
        target = page.evaluate("document.documentElement.scrollHeight")
        page.set_viewport_size({"width": VIEW["width"], "height": target})
        page.screenshot(path=SHOTS / (name + ".png"), animations="disabled")
        page.set_viewport_size(VIEW)


def hold(page: Page, seconds: float):
    if RECORD:
        page.wait_for_timeout(int(seconds * 1000))


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def click(page: Page, name: str):
    elem = button(page, name)
    elem.scroll_into_view_if_needed()
    if RECORD:
        elem.hover()
        hold(page, 0.45)
    elem.click()


def nav(page: Page, name: str):
    if page.viewport_size and page.viewport_size["width"] < 1041:
        click(page, "Меню")
    page.get_by_role("link", name=name, exact=True).click()


def walkthrough(page: Page):
    page.goto(BASE)
    expect(button(page, "Войти")).to_be_visible()
    hold(page, 2)
    click(page, "Войти")
    expect(page.get_by_role("heading", name="Новый перенос")).to_be_visible()
    expect(page.get_by_role("table").get_by_text("Переносов пока нет")).to_be_visible()
    snapshot(page, "00-migration")
    nav(page, "Обзор")
    expect(page.get_by_role("heading", name="Обзор продаж")).to_be_visible()
    expect(page.get_by_text("300", exact=True).first).to_be_visible()
    snapshot(page, "01-overview")
    hold(page, 4)
    click(page, "Начать перенос")
    expect(page.get_by_role("heading", name="Новый перенос")).to_be_visible()
    hold(page, 2)
    click(page, "Создать снимок")
    expect(page.get_by_text("500", exact=True)).to_be_visible()
    hold(page, 2)
    page.get_by_label("Испытание устойчивости").select_option("half")
    hold(page, 2)
    click(page, "Предпросмотр")
    expect(page.get_by_text("Совпадений email: 20", exact=False)).to_be_visible()
    expect(page.get_by_text("Общих телефонов: 1", exact=False)).to_be_visible()
    snapshot(page, "02-preview")
    hold(page, 3)
    page.get_by_text("Кандидаты и ручная проверка").click()
    expect(page.get_by_text("Общий телефон", exact=True)).to_be_visible()
    hold(page, 2)
    button(page, "Оставить раздельно").first.click()
    expect(page.get_by_text("Решено: оставить раздельно")).to_be_visible()
    hold(page, 1.5)
    page.get_by_text("Кандидаты и ручная проверка").click()
    click(page, "К подтверждению")
    expect(button(page, "Подтвердить перенос")).to_be_disabled()
    hold(page, 1.5)
    page.get_by_role("checkbox", name="Я проверил соответствия и исключения").check()
    click(page, "Подтвердить перенос")
    hold(page, 1.5)
    started = perf_counter()
    click(page, "Запустить перенос")
    expect(page.get_by_text("494 / 988 записей")).to_be_visible(timeout=35000)
    expect(button(page, "Продолжить")).to_be_visible(timeout=35000)
    hold(page, 2)
    click(page, "Продолжить")
    expect(page.get_by_text("Расхождений нет")).to_be_visible(timeout=45000)
    print(f"Browser migration incl. 50% pause & manual resume: {perf_counter() - started:.2f}s")
    expect(page.get_by_text("2215", exact=True)).to_be_visible()
    expect(page.get_by_text("988 / 988", exact=True)).to_be_visible()
    snapshot(page, "03-reconciled")
    if os.getenv("CAPTURE_CONFLICT") == "1":
        page.screenshot(path=SHOTS / "03-reconciled.png", full_page=True, animations="disabled")
    hold(page, 4)
    click(page, "Сверить сейчас")
    hold(page, 2)
    click(page, "Проверить заявки")
    expect(button(page, "Восстановить")).to_have_count(5)
    snapshot(page, "04-diagnostics")
    hold(page, 3)
    button(page, "Восстановить").first.click()
    hold(page, 2)
    click(page, "Подтвердить")
    expect(button(page, "Восстановить")).to_have_count(4)
    hold(page, 2)
    nav(page, "Заявки")
    expect(page.get_by_text("L-0050", exact=True)).to_be_visible()
    hold(page, 2)
    click(page, "Подготовить КП")
    expect(page.get_by_text("Позиции · 10 / 10")).to_be_visible()
    expect(page.get_by_role("combobox", name="Заявка", exact=True)).to_have_value("L-0050")
    hold(page, 2)
    click(page, "Создать предпросмотр")
    expect(page.get_by_role("heading", name="Предпросмотр КП")).to_be_visible()
    expect(page.locator(".total strong")).to_have_text("65 000 ₽")
    snapshot(page, "05-proposal")
    hold(page, 3)
    for fmt, caption in (("pdf", "Открыть PDF"), ("docx", "Скачать DOCX")):
        link = page.get_by_role("link", name=caption).get_attribute("href")
        assert link
        res = page.request.get(BASE + link)
        assert res.status == 200 and res.body().startswith(b"%PDF" if fmt == "pdf" else b"PK")
    if os.getenv("CAPTURE_DRAFT") == "1":
        if button(page, "Скрыть").is_visible():
            click(page, "Скрыть")
        page.screenshot(path=SHOTS / "05-proposal.png", full_page=True, animations="disabled")
    with page.expect_download() as downloaded:
        page.get_by_role("link", name="Скачать черновик .eml", exact=True).click()
    message = BytesParser(policy=policy.default).parsebytes(downloaded.value.path().read_bytes())
    assert message["To"] is None and message["X-Unsent"] == "1"
    (attachment,) = message.iter_attachments()
    assert attachment.get_content().startswith(b"%PDF")
    print("Desktop: .eml draft download, no addressee, one PDF attached")
    click(page, "Тест отправки")
    hold(page, 2)
    click(page, "Только симуляция")
    expect(button(page, "Симуляция выполнена")).to_be_disabled()
    hold(page, 3)
    print(
        "Desktop: login → snapshot → preview → approval → 300 deals → recovery → PDF + DOCX → simulation OK"
    )


def protect_edits(page: Page):
    nav(page, "Миграция")
    click(page, "Создать снимок")
    page.get_by_label("Конфликт с целевой записью").select_option("update")
    page.get_by_label("Испытание устойчивости").select_option("edit")
    expect(page.get_by_text("симулятор изменит сегмент", exact=False)).to_be_visible()
    click(page, "Предпросмотр")
    click(page, "К подтверждению")
    page.get_by_role("checkbox", name="Я проверил соответствия и исключения").check()
    click(page, "Подтвердить перенос")
    click(page, "Запустить перенос")
    notice = page.get_by_text("Изменения после предпросмотра: 1", exact=True)
    expect(notice).to_be_visible(timeout=45000)
    expect(page.get_by_text("d001.", exact=False).first).to_be_visible()
    expect(page.get_by_text("299", exact=True)).to_be_visible()
    click(page, "Сверить сейчас")
    expect(page.get_by_text("Назначение прочитано заново")).to_be_visible()
    expect(notice).to_be_visible()
    assert_fit(page)
    if os.getenv("CAPTURE_CONFLICT") == "1":
        click(page, "Скрыть")
        page.screenshot(path=SHOTS / "06-manager-edit.png", full_page=True, animations="disabled")
    print("Desktop: 299 verified deals, d001 protected from stale update and flagged for review")


def additional(page: Page):
    nav(page, "Обзор")
    page.get_by_label("Когорта").select_option("2026-11")
    expect(page.locator(".metric strong").first).to_have_text("110")
    page.get_by_label("Воронка продаж").select_option("p1")
    expect(page.get_by_label("Воронка продаж")).to_have_value("p1")
    nav(page, "Подключения")
    button(page, "Проверить").first.click()
    expect(page.get_by_text("Проверено ", exact=False).first).to_be_visible()
    nav(page, "Правила и SLA")
    page.get_by_label("Лимит, мин").fill("30")
    click(page, "Сохранить правила")
    expect(page.get_by_text("Правила для новых заявок сохранены")).to_be_visible()
    nav(page, "Заявки")
    click(page, "Добавить заявку")
    page.get_by_role("combobox", name="Источник", exact=True).select_option("telegram")
    page.get_by_label("External ID").fill("e2e-optin")
    page.get_by_placeholder("Например: аудит CRM").fill("Тестовая заявка")
    page.get_by_label("Пользователь сам отправил /start").check()
    page.get_by_label("У заявителя есть согласие на обработку и ответ").check()
    click(page, "Принять заявку")
    expect(page.get_by_text("e2e-optin", exact=True)).to_be_visible()
    click(page, "+1 час")
    click(page, "Перевести")
    expect(page.get_by_text("Связаться с заявителем", exact=False)).to_be_visible()
    click(page, "Отметить ответ")
    click(page, "Отметить")
    expect(page.get_by_text("Ответ зафиксирован")).to_be_visible()
    nav(page, "Воронка")
    page.locator(".kanban button").first.click()
    page.get_by_role("combobox", name="Этап", exact=True).select_option("won")
    click(page, "Сохранить этап")
    expect(page.get_by_text("Сделка обновлена")).to_be_visible()
    nav(page, "Миграция")
    history = page.get_by_role("table")
    expect(history.get_by_text("Завершено", exact=True)).to_be_visible()
    history.get_by_role("row").filter(has_text="Завершено").get_by_role("button").click()
    expect(page.get_by_text("Расхождений нет")).to_be_visible()
    click(page, "К списку переносов")
    page.get_by_role("combobox", name="Источник", exact=True).select_option("csv")
    page.get_by_label("Содержимое CSV").fill("id,name,email\n1,Демо,valid@example.invalid\n2,,missing")
    click(page, "Создать снимок")
    expect(page.get_by_text("Исключено строк: 1")).to_be_visible()
    click(page, "Предпросмотр")
    expect(page.get_by_text("Новых записей")).to_be_visible()
    print(
        "Desktop: filters, connection, rules, Telegram opt-in, SLA, reply, kanban, history reopen and CSV OK"
    )


def mobile(page: Page):
    page.set_viewport_size({"width": 375, "height": 812})
    for route, heading in (
        ("Обзор", "Обзор продаж"),
        ("Заявки", "Заявки"),
        ("Воронка", "Воронка"),
        ("Документы", "Коммерческое предложение"),
        ("Миграция", "Миграция"),
        ("Диагностика", "Диагностика"),
        ("Подключения", "Подключения"),
        ("Правила и SLA", "Правила и SLA"),
    ):
        nav(page, route)
        expect(page.get_by_role("heading", name=heading, exact=True).first).to_be_visible()
        page.evaluate("document.fonts.ready")
        assert_fit(page)
    click(page, "Меню")
    click(page, "Выйти")
    expect(page.get_by_role("heading", name="Вход в рабочую область")).to_be_visible()
    assert_fit(page)
    click(page, "Наблюдатель")
    click(page, "Войти")
    expect(page.get_by_role("heading", name="Обзор продаж")).to_be_visible()
    expect(button(page, "Начать перенос")).to_have_count(0)
    assert page.request.get(BASE + "/api/inbox").status == 403
    assert_fit(page)
    print("Mobile: 375px, 8 views, viewer restrictions OK")


def main():
    with sync_playwright() as pw:
        args = ["--disable-gpu", "--disable-dev-shm-usage"]
        if os.getenv("CHROMIUM_LOW_MEMORY") == "1":
            args.extend(["--single-process", "--no-zygote", "--renderer-process-limit=1"])
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"), args=args)
        print("Chromium", browser.version)
        options = {"record_video_dir": str(ROOT / ".data"), "record_video_size": VIEW} if RECORD else {}
        context = browser.new_context(viewport=VIEW, locale="ru-RU", **options)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on(
            "response",
            lambda r: (
                errors.append(str(r.status) + " " + r.url)
                if r.status >= 400 and not r.url.endswith("/api/inbox")
                else None
            ),
        )
        page.set_default_timeout(8000)
        try:
            walkthrough(page)
            if not RECORD:
                protect_edits(page)
                additional(page)
                mobile(page)
            assert not errors, errors
        except Exception:
            with suppress(Exception):
                page.screenshot(path=".data/failed.png", full_page=True, timeout=2000)
                print(
                    "Last page:", page.url, page.locator("body").inner_text(timeout=2000)[-700:], errors
                )
            raise
        finally:
            video = page.video
            context.close()
            if video:
                video.save_as(ROOT / ".data" / "journey.webm")
            browser.close()


if __name__ == "__main__":
    main()
