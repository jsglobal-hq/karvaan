# Roadmap

## Next: make it ready for everyone
- [ ] Translation layer (`i18n/`): English base; then Urdu, Arabic (right to left), Hindi, Bengali, Turkish, Indonesian, Spanish, French, Swahili
- [ ] Country settings: currency, number and date format, time zone (today fixed to Pakistan time), tax (VAT / GST)
- [ ] Company details (name, address, phone, logo) everywhere from settings; remove the remaining fixed "KARVAAN" print headers
- [ ] Books start date from settings (today fixed in `erp/dash2.py` and `erp/abotbd.py`)
- [ ] Remove one-off data repair modules that only made sense for the first live install
- [ ] Demo data generator with sample parties, items and a month of bills
- [ ] Docker image and one-click hosting guide
- [ ] Update the 6 older tests that no longer match the current rules
- [ ] Fix the warning from `erp/packs.py` on a brand-new database

## Later
- [ ] Production module (flour mill: wheat to flour, by-products, daily costing) from the mill edition
- [ ] WhatsApp and Telegram bots: recovery reminders, owner reports, order booking
- [ ] Mobile app for order booking, recovery and godown work
