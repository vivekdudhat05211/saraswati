#!/bin/bash
# Drop + recreate the ie_demo database with all demo data (about 40 s), then start the demo.
BASE=/home/codetrade/odoo19
$BASE/import_export_addons/stop_demo.sh; sleep 3
psql -d postgres -qc "drop database if exists ie_demo"
cd $BASE/odoo19 && $BASE/venv/bin/python odoo-bin --addons-path=addons,odoo/addons,../import_export_addons \
  -d ie_demo -i ie_demo --stop-after-init --http-port=8099 --log-level=warn 2>&1 | grep -E "Traceback|ERROR" | grep -v "Unexpected indentation"
(nohup $BASE/import_export_addons/run_demo.sh > /tmp/ie_demo_server.log 2>&1 &)
for i in $(seq 1 40); do curl -s -o /dev/null -w "%{http_code}" http://localhost:8079/web/login | grep -q 200 && break; sleep 2; done
rm -f /tmp/ie_mails/*; echo "demo ready: http://localhost:8079  (db ie_demo)"
