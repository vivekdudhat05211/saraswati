#!/bin/bash
# Drop + recreate the ie_clothing database (clothing products only), then start it on http://localhost:8078
BASE=/home/codetrade/odoo19
$BASE/import_export_addons/stop_clothing.sh; sleep 3
psql -d postgres -qc "drop database if exists ie_clothing"
cd $BASE/odoo19 && IE_DEMO_PROFILE=clothing $BASE/venv/bin/python odoo-bin --addons-path=addons,odoo/addons,../import_export_addons \
  -d ie_clothing -i ie_demo --stop-after-init --http-port=8098 --log-level=warn 2>&1 | grep -E "Traceback|ERROR|Error" | grep -v "Unexpected indentation"
(nohup $BASE/import_export_addons/run_clothing.sh > /tmp/ie_clothing_server.log 2>&1 &)
for i in $(seq 1 40); do curl -s -o /dev/null -w "%{http_code}" http://localhost:8078/web/login | grep -q 200 && break; sleep 2; done
echo "clothing demo ready: http://localhost:8078  (db ie_clothing)"
