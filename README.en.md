# SalesOps · CRM migration and revenue operations

**[Open the public demo](https://egor-ivanov-demo-lab.s1lm3n.chatgpt.site/salesops/index.html)** · Synthetic data, browser-local reset, no connection to production systems.

A reproducible portfolio lab, **not a client deployment**. Synthetic contacts, deals, tasks and inbound events make a migration failure visible and recoverable. No paid accounts are needed.

[Interactive model (RU / EN)](public-demo/) · [Watch the 66-second walkthrough](docs/walkthrough.mp4) · [Reconciliation JSON](reports/evidence.json) · [Proposal PDF](docs/example.pdf) · [Русский](README.md)

**What if a salesperson edits a deal during migration?** The first run verifies all 300 deals. On a second pass the simulated sales rep changes deal `d001` from B2B to VIP after approval. The worker preserves the edit and flags one deal for review instead of reporting a false success. [Result screen](docs/screenshots/06-manager-edit.png) · [Before and after](reports/manager-edit.json). To reproduce this second example without the UI, install the development dependencies and run `python -m scripts.report_drift` outside the networked lab.

**Try it without a server.** Download [public-demo](public-demo/) as a directory, open `index.html` and select **EN**. Resume at row 495, edit d001 in the new CRM and recheck all 300 deals. The separate inbox compares 50 lead IDs; each recovery requires confirmation. Reload or reset to clear this in-memory model. It does not expose a server or contact a CRM. [Desktop](docs/screenshots/07-interactive.png) · [Mobile](docs/screenshots/08-mobile-demo.png) · [Portfolio assets](docs/CASE.md).

## Run locally

```bash
docker compose up --build
```

Open [127.0.0.1:3722](http://127.0.0.1:3722). Select **Администратор** (Admin) and choose **Войти**. A public demo password is prefilled. The UI is in Russian. Do not expose this local demo to the internet.

On Linux with Python 3.12, Node.js 24, npm, curl and DejaVu Sans, **`bash demo.sh`** builds a second, tested profile with SQLite, an embedded worker and in-process simulator ports. The full profile uses PostgreSQL, Redis and two HTTP simulator processes.

1. On **Миграция**, select **Создать снимок**. Set the fault selector to **Остановка на 50%**.
2. Inspect the preview. Email and phone matches are not permission to merge contact histories.
3. Approve, start and resume at 494/988 using **Продолжить**. Read the destination and inspect the ID map. The fixture reconciles 300 deals, 988 records and 2,215 links.
4. Open **Диагностика**. Find five absent external IDs; confirm a single recovery.
5. From **Заявки**, generate a PDF/DOCX using **Подготовить КП**. If consent is present, **Скачать черновик .eml** exports a real MIME draft with the proposal PDF and no recipient. The app’s delivery test is an audit event only. A separate [SMTP capture test](reports/local-mail.txt) verified one export on loopback with no relay. No external delivery or compatibility with a specific mail client is claimed.

**Verification boundary:** the API, web UI, persistence, recovery, document rendering, Redis worker and browser journeys ran locally. The official CRM read clients have HTTP contract tests only. There is no live write adapter. The [original hosted run](https://github.com/s1lmn/salesops/actions/runs/49385558519) exercised Compose and Chromium. See [CI by commit](https://github.com/s1lmn/salesops/actions/workflows/ci.yml) for subsequent revisions. Local checks used native processes without Docker. No sales impact is claimed.

[Runbook](RUNBOOK.md) · [Security](SECURITY.md) · [Evidence](reports/TESTS.md) · [OpenAPI](docs/openapi.json)
