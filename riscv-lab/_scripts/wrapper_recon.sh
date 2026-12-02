#!/bin/bash
# Runs the *exact* lab2_debug init command from the lab sheet, but feeds the
# in-container debug shell its commands from a file instead of a TTY, so the
# whole session is reproducible and fully logged.
cd /app
python3 main.py lab2_debug --mode init --seed 241 \
    --jail-exec '' --jail-path '' \
    -i --print-task-when-interactive < /host/recon.sh
