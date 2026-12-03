#!/bin/bash
# Install shared library in development mode
SHARED_DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="${SHARED_DIR}/src:${PYTHONPATH}"
echo "Shared library added to PYTHONPATH: ${SHARED_DIR}/src"
