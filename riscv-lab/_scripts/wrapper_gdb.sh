#!/bin/bash
# Same exact lab2_debug init command as the lab sheet; the in-container debug
# shell receives its commands from /host/gdb_session.sh instead of a TTY.
cd /app
python3 main.py lab2_debug --mode init --seed 241 \
    --jail-exec '' --jail-path '' \
    -i --print-task-when-interactive < /host/gdb_session.sh
