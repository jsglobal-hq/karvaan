# Karvaan

**A complete ERP for traders, wholesalers, shops and flour mills, written in plain Python with zero dependencies. In 10 languages.**

*Karvaan* means "caravan": the trading caravans that once joined markets across Asia, Africa and Europe. The name is close to the same word in Urdu, Hindi, Persian (kârvân), Turkish (kervan), English (caravan), French (caravane) and Spanish (caravana).

Karvaan runs a real wholesale business and a flour mill every day. It is built for the way small and medium traders actually work: goods on credit, every bill with its own payment terms, cash registers, warehouses, trucks and daily collections.

![Karvaan dashboard](docs/screenshots/dashboard.png)

## Try it in one minute

Requires Python 3.10 or newer. Nothing to install.

```bash
git clone https://github.com/jsglobal-hq/karvaan.git
cd karvaan
python3 tools/demo_data.py                 # a sample shop with 30 days of made-up bills
ERP_DB=data/demo.db python3 server.py      # then open http://localhost:8000
```

Log in as **demo / demo1234**. Pick your language from the list at the top of the screen.

To start your own books instead: `python3 setup_admin.py` (creates the admin user and prints its password), then `python3 server.py`. On Windows use `run.bat`. Your data lives in `data/erp.db` and is never committed. Hosting it online: see `docs/ONLINE_SETUP.txt`.

## Who it is for

| | Today | Coming |
|---|---|---|
| **Grocery and convenience stores** | Barcode POS with several registers, shift cash-up per cashier, expiry tracking, reorder sheet, inventory counts | Promotions (mix and match), loyalty, card terminal links |
| **Wholesale and distribution** | Sales orders, delivery notes and loading, salesman phone app for orders and collections, payment terms per customer and per item, A/R and A/P aging | Routes and van sales |
| **Gas station shops** | The store side: POS, inventory, cash-up, accounts | Fuel tanks, pump meter readings per shift, wet-stock reconciliation |
| **Franchises and multi-store owners** | Several warehouses and registers in one company, a shop server that syncs with an online copy | Central price lists, store-by-store and combined reports, royalty fees |

## Why Karvaan

- **Zero dependencies.** Only the Python standard library and SQLite. No pip install, no database server.
- **Offline first.** A store computer runs everything on the local network; an online copy can sync with it.
- **Your language.** English, اردو, العربية, हिन्दी, বাংলা, Türkçe, Bahasa Indonesia, Español, Français and Kiswahili. Urdu and Arabic turn the whole screen right to left.
- **Your region.** Currency ($, €, £, ₹, Rs, AED, ...), date format, time zone and business words (warehouse / delivery note / check, or godown / chalan / cheque) are set once in Settings > Region.
- **Built for credit trade.** Payment terms per bill and per item, A/R and A/P aging, collection lists, post-dated checks.
- **Fast registers.** Keyboard-only POS with barcode scanning, several registers with their own price lists, cash-up per user.
- **Two-step approvals.** Staff entries wait for checking and final approval before they hit the books.
- **Warehouse and inventory.** Warehouse slips from the phone, goods received notes, daily inventory counts, several warehouses.
- **Trading extras.** Freight, gate passes, purchase and sales contracts, payroll; flour-trade menus (mill direct trips, bardana) turn on in Settings > Region.
- **Full accounts.** Cash book, journal entries, ledgers, trial balance, profit and loss, balance sheet.

## Screenshots

| | |
|---|---|
| ![Sales invoice](docs/screenshots/sale-invoice.png) **Sales invoice** with payment terms and delivery | ![POS register](docs/screenshots/pos-counter.png) **POS register**, keyboard and barcode only |
| ![Inventory report](docs/screenshots/stock-report.png) **Inventory report** by warehouse, with cost and value | ![Spanish](docs/screenshots/spanish-dashboard.png) **Dashboard in Spanish** |
| ![Urdu](docs/screenshots/urdu-sale-invoice.png) **Sales invoice in Urdu**, right to left | ![Arabic](docs/screenshots/arabic-pos-counter.png) **POS register in Arabic**, right to left |

Every name and number in the screenshots is invented by `tools/demo_data.py`.

## Languages

Every screen is written in English; `static/i18n.js` swaps the words for the user's language from `static/i18n/<code>.json` before the page is drawn. The menus, dashboard, sale invoice and POS counter are translated today; words not yet in a list stay in English. The translations are a first draft: native speakers, your corrections are very welcome. See [CONTRIBUTING.md](CONTRIBUTING.md#translations).

## Status

Karvaan is young as an open project. It comes from a live business system and is being cleaned up for everyone: some longer screens are only partly translated so far, and the WhatsApp / Telegram bot still writes amounts as Rs. See [ROADMAP.md](ROADMAP.md) for what is next.

## License

Karvaan is **fair source** under the [Functional Source License 1.1 (FSL-1.1-ALv2)](LICENSE.md):

- You may read, use, self-host and change it for your own business.
- You may not offer it as a competing commercial product or service.
- Each version becomes Apache 2.0 two years after its release.

Copyright (c) 2026 Manesh Kumar.

## Contributing

Issues and pull requests are welcome, translations most of all. See [CONTRIBUTING.md](CONTRIBUTING.md).
