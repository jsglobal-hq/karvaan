"""Check the word lists in static/i18n/: which English words each language is still missing.
Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

    python3 tools/i18n_check.py                 # a short report per language
    python3 tools/i18n_check.py ur              # list the words Urdu is missing
    python3 tools/i18n_check.py --add new.json  # add new English words (from KV_I18N.missing()) to every list, empty

A word with an empty translation stays in English on the screen, so a list can be filled bit by bit."""
import json
import os
import sys
from collections import OrderedDict

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "i18n")


def load(code):
    with open(os.path.join(DIR, code + ".json"), encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=OrderedDict)


def save(code, d):
    with open(os.path.join(DIR, code + ".json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")


def main(argv):
    codes = sorted(f[:-5] for f in os.listdir(DIR) if f.endswith(".json"))
    lists = {c: load(c) for c in codes}
    words = OrderedDict()
    for d in lists.values():
        for k in d:
            if not k.startswith("_"):
                words[k] = 1
    if argv[:1] == ["--add"]:
        with open(argv[1], encoding="utf-8") as f:
            new = [k for k in json.load(f) if k and not k.startswith("_")]
        for c, d in lists.items():
            n = 0
            for k in new:
                if k not in d:
                    d[k] = ""; n += 1
            save(c, d)
            print("%s: %d new words added (empty)" % (c, n))
        return 0
    if argv and argv[0] in lists:
        d = lists[argv[0]]
        for k in words:
            if not d.get(k):
                print(k)
        return 0
    print("%d English words in use" % len(words))
    bad = 0
    for c, d in lists.items():
        done = sum(1 for k in words if d.get(k))
        same = sum(1 for k in words if d.get(k) and d[k].count("{") != k.count("{"))
        print("  %-3s %-12s %4d / %d translated (%3d%%)%s" % (c, d.get("_language", ""), done, len(words), 100 * done // max(1, len(words)),
                                                         "  - %d with a {placeholder} problem" % same if same else ""))
        bad += same
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
