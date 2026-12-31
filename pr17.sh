#!/bin/sh
# PR 17 with its documented settings. "exec" keeps the wrapper's own cost near 1 ms.
export OCEANSEEK_HOST=127.0.0.1 OCEANSEEK_PORT=32881 OCEANSEEK_USER=root@fs OCEANSEEK_PASSWORD= OCEANSEEK_DATABASE=pr17
exec "$PR17_DIR/venv/bin/python" "$PR17_DIR/tools/oceanfs/oceanfs.py" "$@"
