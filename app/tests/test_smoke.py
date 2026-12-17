"""Kiểm thử nhanh ứng dụng Upbase Đăng Bài ở chế độ chạy thử (DRY_RUN=true)."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import AppRuntime, create_server


class SmokeTestUpbaseDangBai(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmp.name)
        self.runtime = AppRuntime(
            data_dir=tmp_path / "data",
            uploads_dir=tmp_path / "uploads",
            dry_run=True,
            auto_scan_seconds=0,
            seed_sample=False,
        )
        self.server = create_server("127.0.0.1", 0, self.runtime)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _req(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_full_dry_run_workflow(self) -> None:
        # 1. Trang chủ trả 200 và mặc định DRY_RUN=true
        with urllib.request.urlopen(self.base_url + "/", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("Upbase Đăng Bài", html)

        _, cfg = self._req("GET", "/api/config")
        self.assertTrue(cfg["dry_run"])

        past = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M")
        future = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")

        # 2. Tạo 4 bài: Nháp (đến giờ), Đã duyệt (tương lai), Đã duyệt (đến giờ + có ảnh), Đã duyệt (đến giờ nhưng thiếu caption -> Lỗi)
        img_name = self.runtime.save_uploaded_image("demo.png", b"\x89PNG\r\n\x1a\nfake")
        _, p_draft = self._req("POST", "/api/posts", {"scheduled_at": past, "content": "Bài nháp", "status": "Nháp"})
        _, p_future = self._req("POST", "/api/posts", {"scheduled_at": future, "content": "Bài tương lai", "status": "Đã duyệt"})
        _, p_ready = self._req(
            "POST",
            "/api/posts",
            {"scheduled_at": past, "content": "Bài sẵn sàng đăng thử", "image_ref": img_name, "status": "Đã duyệt"},
        )
        _, p_empty = self._req("POST", "/api/posts", {"scheduled_at": past, "content": "", "status": "Đã duyệt"})

        # 3. Chạy quét lần 1
        _, run1 = self._req("POST", "/api/run-due")
        self.assertEqual(run1["due_count"], 2)
        self.assertTrue(run1["dry_run"])

        # Kiểm tra kết quả từng bài
        posts = {p["id"]: p for p in self._req("GET", "/api/posts")[1]["posts"]}
        self.assertEqual(posts[p_draft["post"]["id"]]["status"], "Nháp")
        self.assertEqual(posts[p_future["post"]["id"]]["status"], "Đã duyệt")
        self.assertEqual(posts[p_ready["post"]["id"]]["status"], "Đã đăng")
        self.assertIn("facebook.com/dry-run/", posts[p_ready["post"]["id"]]["post_url"])
        self.assertEqual(posts[p_empty["post"]["id"]]["status"], "Lỗi")
        self.assertIn("Thiếu nội dung", posts[p_empty["post"]["id"]]["error_note"])

        # 4. Chạy quét lần 2 -> không đăng trùng bài đã có link
        _, run2 = self._req("POST", "/api/run-due")
        self.assertEqual(run2["due_count"], 0)


if __name__ == "__main__":
    unittest.main()
