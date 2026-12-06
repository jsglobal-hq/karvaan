#!/bin/sh
# Start Karvaan in a container. KARVAAN_DEMO=1: a fresh sample business (demo / demo1234), rebuilt at every start.
# Otherwise your own books in /app/data/erp.db: the first start creates the admin user and prints its password.
set -e
cd /app
mkdir -p data
if [ "${KARVAAN_DEMO:-0}" = "1" ]; then
  python3 tools/demo_data.py --force data/demo.db
  export ERP_DB=data/demo.db
else
  export ERP_DB="${ERP_DB:-data/erp.db}"
  python3 setup_admin.py
fi
exec python3 server.py
