#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
echo "Đang mở Upbase Đăng Bài (mặc định chế độ chạy thử)..."
python3 app.py
