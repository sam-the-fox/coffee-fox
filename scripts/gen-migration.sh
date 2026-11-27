#!/usr/bin/env bash
set -euo pipefail
alembic revision --autogenerate -m "$@"
