#!/bin/bash
# Rebuild the public Karvaan demo shop (run it every night, e.g. as a PythonAnywhere scheduled task),
# so every visitor starts with fresh sample data and nobody's changes stay.
# Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).
set -e
cd "$(dirname "$0")/.."
git pull --ff-only -q || true                       # the demo always runs the latest code
python3 tools/demo_data.py --force data/demo.db > /dev/null
touch "/var/www/${USER}_pythonanywhere_com_wsgi.py" 2>/dev/null || true   # PythonAnywhere: reload the site
echo "Demo rebuilt $(date '+%Y-%m-%d %H:%M')"
