# Roadmap

## Done
- [x] Translation layer: English base; Urdu and Arabic (right to left), Hindi, Bengali, Turkish, Indonesian, Spanish, French, Swahili (menus, dashboard, sale invoice, POS counter)
- [x] Demo data generator: `tools/demo_data.py` makes a sample shop with a month of bills
- [x] Brand-new databases start without the `erp/packs.py` warning

## Next: make it ready for everyone
- [ ] Translate more screens (reports, purchase, stock, payroll) and get each language checked by native speakers
- [ ] Replace the remaining Roman Urdu notes and messages with English (they are then translated like everything else)
- [ ] Country settings: currency, number and date format, time zone (today fixed to Pakistan time), tax (VAT / GST)
- [ ] Company details (name, address, phone, logo) everywhere from settings; remove the remaining fixed "KARVAAN" print headers
- [ ] Books start date from settings (today fixed in `erp/dash2.py` and `erp/abotbd.py`)
- [ ] A setting to hide trade-specific menus (mill trips, bardana) for shops that do not need them
- [ ] Remove one-off data repair modules that only made sense for the first live install
- [ ] Docker image and one-click hosting guide
- [ ] Update the 6 older tests that no longer match the current rules

## Later
- [ ] Production module (flour mill: wheat to flour, by-products, daily costing) from the mill edition
- [ ] WhatsApp and Telegram bots: recovery reminders, owner reports, order booking
- [ ] Mobile app for order booking, recovery and godown work
