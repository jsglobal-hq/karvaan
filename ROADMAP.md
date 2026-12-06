# Roadmap

## Done
- [x] Translation layer: English base; Urdu and Arabic (right to left), Hindi, Bengali, Turkish, Indonesian, Spanish, French, Swahili (all menus, dashboard, sale invoice, POS counter)
- [x] Screens, messages and bot replies written in English first (the Roman Urdu + Urdu customer bills are still there, off by default)
- [x] Region settings: currency, date format, time zone, default language
- [x] Flour-trade menus (mill direct trips, bardana, full rates, loose oil) hidden unless turned on
- [x] Demo data generator: `tools/demo_data.py` makes a sample business with a month of bills, a gas station, stores and routes
- [x] Brand-new databases start without the `erp/packs.py` warning
- [x] Every screen, phone app page and server message in English (Roman Urdu is left only in the optional Urdu customer bills)
- [x] Tests run on every push (GitHub Actions, Python 3.10 to 3.13)

## Industry editions
- [x] **Gas stations:** fuel grades, tanks and dip readings, pumps and meter readings per shift (posted as cash sales), pump tests, cash over / short, fuel deliveries (purchase invoices), wet-stock reconciliation, fuel price changes with history
- [x] **Franchises and multi-store:** stores mapped to warehouses, store-by-store and combined sales / cost / gross profit / tickets / growth, royalty and marketing-fund fees posted once per period
- [x] **Distribution:** routes with ordered stops and days, daily route sheets, visit results and collections (receipts), van warehouses (load, sell, unload), route performance
- [x] **Convenience and grocery:** promotions (N for a price with mix and match, percent off, dates) applied at the register, ID check for age-restricted items with a log, loyalty points with redemption
- [x] Business type switches in Settings > Region (show only the menus you use)
- [ ] Gas stations: import from automatic tank gauges and pump controllers
- [ ] Multi-store: central price lists per store group, transfers between stores with in-transit stock
- [ ] Distribution: route map, printing on handheld printers, van sales from the phone app
- [ ] Convenience: card terminal links, customer display, loyalty lookup by phone at the register
- [x] The industry screens translated into all 10 languages

## Next
- [x] International business words (warehouse, delivery note, check, register) for English screens
- [x] Translate the longer screens (reports, purchase, stock, payroll)
- [ ] Get each language checked by native speakers (good first issue)
- [x] Currency and date format in the WhatsApp / Telegram bot messages and their PDFs
- [ ] Tax (VAT / GST) on bills
- [ ] Company logo on printed bills
- [ ] Books start date from settings (today fixed in `erp/dash2.py` and `erp/abotbd.py`)
- [ ] Remove one-off data repair modules that only made sense for the first live install
- [x] Docker image (`Dockerfile`) and a one-click demo in GitHub Codespaces
- [x] Update the 6 older tests that no longer match the current rules (all 57 tests pass)

## Later
- [ ] Production module (flour mill: wheat to flour, by-products, daily costing) from the mill edition
- [ ] More bot work: order booking and recovery reminders over WhatsApp and Telegram
- [ ] Mobile app for order booking, recovery and godown work
