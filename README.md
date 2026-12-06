# Karvaan

**A complete ERP for traders, wholesalers, shops and flour mills, written in plain Python with zero dependencies.**

*Karvaan* means "caravan": the trading caravans that once joined markets across Asia, Africa and Europe. The name is close to the same word in Urdu, Hindi, Persian (kârvân), Turkish (kervan), English (caravan), French (caravane) and Spanish (caravana).

Karvaan runs a real wholesale business and a flour mill every day. It is built for the way small and medium traders actually work: goods on credit, every bill with its own credit days, cash counters, godowns, trucks and daily recovery.

## Why Karvaan

- **Zero dependencies.** Only the Python standard library and SQLite. No pip install, no database server.
- **Offline first.** A shop computer runs everything on the local network; an online copy can sync with it.
- **Built for credit trade.** Credit days per bill and per item, purchase and sale aging, recovery lists, post-dated cheques.
- **Fast counters.** Keyboard-only POS with barcode scanning, several counters with their own rate lists, cash closing per user.
- **Two-step approvals.** Staff entries wait for checking and final approval before they hit the books.
- **Godown and stock.** Loading slips from the phone, goods received notes, daily stock counts, multiple godowns.
- **Trading extras.** Mill direct trips, transport fares, gate passes, purchase/sale contracts, payroll.
- **Full accounts.** Cash book, journal vouchers, ledgers, trial balance, profit and loss, balance sheet.
- **Bills your customers can read.** English, Roman Urdu and Urdu script on printed bills.

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/jsglobal-hq/karvaan.git
cd karvaan
python3 setup_admin.py     # creates the admin user and prints its password
python3 server.py          # then open http://localhost:8000
```

On Windows use `run.bat`. Your data lives in `data/erp.db` (never committed). Hosting it online: see `docs/ONLINE_SETUP.txt`.

## Status

Karvaan is young as an open project. It is being cleaned up from a live business system. See [ROADMAP.md](ROADMAP.md) for what is next, including many more languages.

## License

Karvaan is **fair source** under the [Functional Source License 1.1 (FSL-1.1-ALv2)](LICENSE.md):

- You may read, use, self-host and change it for your own business.
- You may not offer it as a competing commercial product or service.
- Each version becomes Apache 2.0 two years after its release.

Copyright (c) 2026 Manesh Kumar.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
