# Contributing to Karvaan

Thank you for helping.

1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Keep the zero-dependency rule: Python standard library only.
3. Never commit data: no `.db` files, customer names, phone numbers, passwords or API keys.
4. Run the tests before a pull request: `python3 run_tests.py`.
5. Try your change on the demo shop: `python3 tools/demo_data.py` then `ERP_DB=data/demo.db python3 server.py`.

## Contributor License Agreement (CLA)

By sending a contribution you agree that:

- you wrote it, or have the right to give it;
- you grant Manesh Kumar a perpetual, worldwide, royalty-free licence to use, change, sublicense and relicense your contribution, including under other licences;
- you keep the copyright of your own contribution.

This lets the project stay under one owner and one licence.

## Translations

Every language is welcome, and you do not need to know Python.

- Each language is one file: `static/i18n/<code>.json`, for example `ur.json` for Urdu. It maps the English text on the screen to your language:
  `"Sale invoice": "سیل بل"`. A word with an empty translation simply stays in English.
- Numbers go in as `{0}`, `{1}`: `"You have {0} things to do": "Tiene {0} tareas pendientes"`.
- To find words that are still in English: start the demo (see README), open the browser console and run `KV_I18N.collect(true)`,
  click through the screens, then run `KV_I18N.missing()`. It copies the untranslated words as JSON.
  Save them to a file and run `python3 tools/i18n_check.py --add thatfile.json` to add them to every language.
- `python3 tools/i18n_check.py` shows how complete each language is.
- A new language: copy any file to `static/i18n/<code>.json`, translate it, and add the language to the `LANGS` list at the top of `static/i18n.js`.

The current lists are a first draft. Corrections from native speakers are the most useful pull requests of all.
