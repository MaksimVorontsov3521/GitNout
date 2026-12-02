#!/bin/bash
# То самое условие текущего дня (01.12.2026 MSK -> SEED=20261201,
# усложняющий флаг --starting-section-length 15), но команды отладочного
# шела подаются из файла: сессия полностью логируется и воспроизводится.
cd /app
python3 main.py lab2_debug \
    --mode init --seed 20261201 --starting-section-length 15 \
    --jail-exec '' --jail-path '' \
    -i --print-task-when-interactive < /host/solve.sh
