# Roadmap

## Done
- [x] Translation layer: English base; Urdu and Arabic (right to left), Hindi, Bengali, Turkish, Indonesian, Spanish, French, Swahili (all menus, dashboard, sale invoice, POS counter)
- [x] Screens, messages and bot replies written in English first (the Roman Urdu + Urdu customer bills are still there, off by default)
- [x] Region settings: currency, date format, time zone, default language
- [x] Flour-trade menus (mill direct trips, bardana, full rates, loose oil) hidden unless turned on
- [x] Demo data generator: `tools/demo_data.py` makes a sample shop with a month of bills
- [x] Brand-new databases start without the `erp/packs.py` warning

## Industry editions
- [ ] **Gas stations:** fuel tanks and dip readings, pumps and meter readings per shift, fuel deliveries, wet-stock reconciliation, fuel price changes
- [ ] **Franchises and multi-store:** central item and price lists, store-by-store and combined reports, royalty and marketing fees
- [ ] **Distribution:** routes, van sales, delivery runs
- [ ] **Convenience and grocery:** promotions (mix and match), loyalty, age check for restricted items, card terminal links

## Next
- [x] International business words (warehouse, delivery note, check, register) for English screens
- [ ] Translate the longer screens (reports, purchase, stock, payroll) and get each language checked by native speakers
- [ ] Currency and date format in the WhatsApp / Telegram bot messages and their PDFs
- [ ] Tax (VAT / GST) on bills
- [ ] Company logo on printed bills
- [ ] Books start date from settings (today fixed in `erp/dash2.py` and `erp/abotbd.py`)
- [ ] Remove one-off data repair modules that only made sense for the first live install
- [ ] Docker image and one-click hosting guide
- [ ] Update the 6 older tests that no longer match the current rules

## Later
- [ ] Production module (flour mill: wheat to flour, by-products, daily costing) from the mill edition
- [ ] More bot work: order booking and recovery reminders over WhatsApp and Telegram
- [ ] Mobile app for order booking, recovery and godown work
