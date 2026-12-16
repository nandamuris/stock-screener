#!/bin/bash
cd /home/runner/work/${{ github.repository }}/${{ github.repository }}
export PYTHONPATH=/home/runner/work/${{ github.repository }}/${{ github.repository }}/shared/src
export PYTHONPATH=/home/runner/work/${{ github.repository }}/${{ github.repository }}
python -c "import nandamuri_shared; print('OK')"
python run_optimized_scan.py --workers 10
