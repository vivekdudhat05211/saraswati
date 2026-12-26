#!/bin/bash
# Stop only the clothing demo (ports 8078 / 8083); the electronics demo and mail catcher are left alone.
for port in 8078 8083; do
  for pid in $(ss -ltnp 2>/dev/null | grep ":$port " | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    kill $pid && echo "stopped pid $pid (port $port)"
  done
done
