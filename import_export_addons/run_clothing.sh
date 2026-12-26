#!/bin/bash
# Start the CLOTHING demo: mail catcher (127.0.0.1:1025) + Odoo 19 CE on http://localhost:8078  (db: ie_clothing)
BASE=/home/codetrade/odoo19
python3 $BASE/import_export_addons/mail_catcher.py >/dev/null 2>&1 &
cd $BASE/odoo19
exec $BASE/venv/bin/python odoo-bin -c $BASE/config/ie_clothing.conf
