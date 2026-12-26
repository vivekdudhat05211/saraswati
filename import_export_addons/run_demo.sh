#!/bin/bash
# Start the demo: mail catcher (127.0.0.1:1025) + Odoo 19 CE on http://localhost:8079  (db: ie_demo)
BASE=/home/codetrade/odoo19
python3 $BASE/import_export_addons/mail_catcher.py >/dev/null 2>&1 &
cd $BASE/odoo19
exec $BASE/venv/bin/python odoo-bin --addons-path=$BASE/odoo19/addons,$BASE/odoo19/odoo/addons,$BASE/import_export_addons \
  -c $BASE/config/ie_demo.conf
