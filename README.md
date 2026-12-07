# Karvaan

[![tests](https://github.com/jsglobal-hq/karvaan/actions/workflows/tests.yml/badge.svg)](https://github.com/jsglobal-hq/karvaan/actions/workflows/tests.yml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue) ![dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen) ![license: FSL-1.1-ALv2](https://img.shields.io/badge/license-FSL--1.1--ALv2-orange)

**A complete ERP for convenience stores, gas stations, distributors, multi-store owners and wholesalers, written in plain Python with zero dependencies. In 10 languages.**

*Karvaan* means "caravan": the trading caravans that once joined markets across Asia, Africa and Europe. The name is close to the same word in Urdu, Hindi, Persian (kârvân), Turkish (kervan), English (caravan), French (caravane) and Spanish (caravana).

Karvaan runs a real wholesale business and a flour mill every day. It is built for the way small and medium businesses actually work: goods on credit, every bill with its own payment terms, cash registers, warehouses, trucks, fuel pumps and daily collections.

![Karvaan in 18 seconds: scan items, a promotion and an ID check at the register, cash and change, then the dashboard](docs/screenshots/tour.gif)

## Try it in one minute

**Live demo: [karvaan.imatched.net](https://karvaan.imatched.net)**. Log in as **demo / demo1234** (filled in for you). Everyone shares the same sample shop and it resets every hour, so try anything: ring a sale at the register, receive stock, look at the reports.

To run it on your own computer: Python 3.10 or newer, nothing to install.

```bash
git clone https://github.com/jsglobal-hq/karvaan.git
cd karvaan
python3 tools/demo_data.py                 # a sample business with 30 days of made-up bills
ERP_DB=data/demo.db python3 server.py      # then open http://localhost:8000
```

Log in as **demo / demo1234**. Pick your language from the list at the top of the screen.

No Python on your computer? Two other ways:

- [![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/jsglobal-hq/karvaan): the demo opens in your browser (a free GitHub account is enough).
- Docker: `docker build -t karvaan . && docker run -p 8000:8000 -e KARVAAN_DEMO=1 karvaan`. For your own books use `docker run -p 8000:8000 -v karvaan-data:/app/data karvaan`; the admin password is printed on the first start.

To start your own books instead: `python3 setup_admin.py` (creates the admin user and prints its password), then `python3 server.py`. On Windows use `run.bat`. Your data lives in `data/erp.db` and is never committed. Hosting it online: see `docs/ONLINE_SETUP.txt`.

## Who it is for

| | Today | Coming |
|---|---|---|
| **Convenience and grocery stores** | Barcode POS with several registers, promotions (2 for $5, mix and match, % off), ID check for age-restricted items with a log, loyalty points, shift cash-up per cashier, expiry tracking, reorder sheet | Card terminal links, customer display |
| **Gas stations** | Fuel grades, tanks and pumps; shifts with opening and closing meter readings posted as sales; tanker deliveries; tank dips; wet-stock reconciliation (gain / loss per day and % of sales); the store side with the same POS | Automatic tank gauge and pump controller imports |
| **Wholesale and distribution** | Delivery routes with stops in order, daily route sheets (balances, open orders, collections), van stock (load, sell, unload), route performance, sales orders, delivery notes, salesman phone app, A/R and A/P aging | Route map, handheld printing |
| **Franchises and multi-store owners** | Each store is a warehouse: store-by-store sales, cost, gross profit, tickets and growth; franchise royalty and marketing-fund fees posted to the books; several registers; a shop server that syncs with an online copy | Central price lists per store group |

Turn on only what you use in **Settings > Region > Business type**.

## Why Karvaan

- **Zero dependencies.** Only the Python standard library and SQLite. No pip install, no database server.
- **Offline first.** A store computer runs everything on the local network; an online copy can sync with it.
- **Your language.** English, اردو, العربية, हिन्दी, বাংলা, Türkçe, Bahasa Indonesia, Español, Français and Kiswahili. Urdu and Arabic turn the whole screen right to left.
- **Your region.** Currency ($, €, £, ₹, Rs, AED, ...), date format, time zone and business words (warehouse / delivery note / check, or godown / chalan / cheque) are set once in Settings > Region.
- **Built for credit trade.** Payment terms per bill and per item, A/R and A/P aging, collection lists, post-dated checks.
- **Fast registers.** Keyboard-only POS with barcode scanning, several registers with their own price lists, cash-up per user.
- **Two-step approvals.** Staff entries wait for checking and final approval before they hit the books.
- **Warehouse and inventory.** Warehouse slips from the phone, goods received notes, daily inventory counts, several warehouses.
- **Industry editions.** Gas station, distribution routes and vans, multi-store and franchise fees, convenience-store promotions, ID checks and loyalty. Each one is plain Python on the same books.
- **Trading extras.** Freight, gate passes, purchase and sales contracts, payroll; flour-trade menus (mill direct trips, bardana) turn on in Settings > Region.
- **Full accounts.** Cash book, journal entries, ledgers, trial balance, profit and loss, balance sheet.

## Screenshots

| | |
|---|---|
| ![Gas station](docs/screenshots/gas-station.png) **Gas station**: tanks, shifts and cash over / short | ![Wet-stock reconciliation](docs/screenshots/wet-stock.png) **Wet-stock reconciliation**: book vs dip, day by day |
| ![ID check at the register](docs/screenshots/pos-id-check.png) **ID check and promotions** at the register | ![Route sheet](docs/screenshots/route-sheet.png) **Route sheet** with balances, visits and collections |
| ![Store performance](docs/screenshots/store-performance.png) **Store performance**: sales, gross profit, tickets, growth | ![Inventory report](docs/screenshots/stock-report.png) **Inventory report** by warehouse, with cost and value |
| ![Sales invoice](docs/screenshots/sale-invoice.png) **Sales invoice** with payment terms and delivery | ![POS register](docs/screenshots/pos-counter.png) **POS register**, keyboard and barcode only |
| ![Spanish](docs/screenshots/spanish-dashboard.png) **Dashboard in Spanish** | ![Urdu](docs/screenshots/urdu-sale-invoice.png) **Sales invoice in Urdu**, right to left |
| ![Arabic](docs/screenshots/arabic-pos-counter.png) **POS register in Arabic**, right to left | |

Every name and number in the screenshots is invented by `tools/demo_data.py`.

## Languages

Every screen is written in English; `static/i18n.js` swaps the words for the user's language from `static/i18n/<code>.json` before the page is drawn. Every screen and help text is translated, about 2,200 phrases per language; a word not yet in a list stays in English. The translations are a first draft: native speakers, your corrections are very welcome. See [CONTRIBUTING.md](CONTRIBUTING.md#translations).

## Status

Karvaan is young as an open project. It comes from a live business system and has been cleaned up for everyone: every screen, help text and the four industry editions are translated into all 10 languages (about 2,200 phrases each), and the WhatsApp / Telegram bot writes amounts and dates in the shop's own currency and format. Translation fixes from native speakers are very welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). See [ROADMAP.md](ROADMAP.md) for what is next.

## License

Karvaan is **fair source** under the [Functional Source License 1.1 (FSL-1.1-ALv2)](LICENSE.md):

- You may read, use, self-host and change it for your own business.
- You may not offer it as a competing commercial product or service.
- Each version becomes Apache 2.0 two years after its release.

Copyright (c) 2026 Manesh Kumar.

## Contributing

Issues and pull requests are welcome, translations most of all. See [CONTRIBUTING.md](CONTRIBUTING.md).
