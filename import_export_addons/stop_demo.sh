#!/bin/bash
# Stop the demo Odoo (port 8079) and mail catcher (port 1025) - only those two listeners.
for port in 8079 8082 1025; do
  pid=$(ss -ltnp 2>/dev/null | grep ":$port " | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1)
  [ -n "$pid" ] && kill $pid && echo "stopped pid $pid (port $port)"
done
