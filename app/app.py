"""Ứng dụng web cục bộ hỗ trợ nhóm thực tập Upbase lên lịch & đăng bài Fanpage.

Chỉ dùng thư viện chuẩn Python 3 (không cần cài thêm gói ngoài).
Mặc định chạy ở chế độ DRY_RUN=true (chạy thử, không đăng thật).
"""

from __future__ import annotations

import csv
import io
import json
import mimetypes
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import uuid
from datetime import datetime
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from meta_client import publish_to_facebook_page

BASE_DIR = Path(__file__).resolve().parent
VALID_STATUSES = ("Nháp", "Đã duyệt", "Đã đăng", "Lỗi")
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def normalize_schedule(value: str) -> str:
    raw = (value or "").strip().replace("T", " ")
    if not raw:
        return datetime.now().strftime("%Y-%m-%d %H:%M")
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            continue
    raise ValueError("Định dạng giờ đăng phải là YYYY-MM-DD HH:MM (ví dụ: 2026-12-18 09:00).")


class PostStore:
    def __init__(self, db_path: Path, sample_csv: Path | None = None) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()
        if sample_csv and sample_csv.is_file():
            self._seed_if_empty(sample_csv)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scheduled_at TEXT NOT NULL,
                    content TEXT NOT NULL,
                    image_ref TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'Nháp',
                    post_url TEXT NOT NULL DEFAULT '',
                    error_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _seed_if_empty(self, sample_csv: Path) -> None:
        with self._lock, self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
            if count > 0:
                return
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with sample_csv.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    status = (row.get("Trạng thái") or "Nháp").strip()
                    if status not in VALID_STATUSES:
                        status = "Nháp"
                    try:
                        sched = normalize_schedule(row.get("Ngày giờ đăng") or "")
                    except ValueError:
                        sched = datetime.now().strftime("%Y-%m-%d %H:%M")
                    conn.execute(
                        """
                        INSERT INTO posts (scheduled_at, content, image_ref, status, post_url, error_note, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            sched,
                            (row.get("Nội dung") or "").strip(),
                            (row.get("Link ảnh/video") or "").strip(),
                            status,
                            (row.get("Link bài") or "").strip(),
                            (row.get("Ghi chú lỗi") or "").strip(),
                            now,
                            now,
                        ),
                    )
            conn.commit()

    def list_posts(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM posts ORDER BY scheduled_at ASC, id ASC").fetchall()
            return [dict(r) for r in rows]

    def get_post(self, post_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
            return dict(row) if row else None

    def create_post(
        self,
        scheduled_at: str,
        content: str,
        image_ref: str = "",
        status: str = "Nháp",
    ) -> dict[str, Any]:
        if status not in VALID_STATUSES:
            raise ValueError(f"Trạng thái không hợp lệ. Chỉ nhận: {', '.join(VALID_STATUSES)}")
        sched = normalize_schedule(scheduled_at)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO posts (scheduled_at, content, image_ref, status, post_url, error_note, created_at, updated_at)
                VALUES (?, ?, ?, ?, '', '', ?, ?)
                """,
                (sched, (content or "").strip(), (image_ref or "").strip(), status, now, now),
            )
            conn.commit()
            post_id = cur.lastrowid
            row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
            return dict(row)

    def update_post(self, post_id: int, updates: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {"scheduled_at", "content", "image_ref", "status", "post_url", "error_note"}
        fields: dict[str, Any] = {}
        for k, v in updates.items():
            if k not in allowed:
                continue
            if k == "status" and v not in VALID_STATUSES:
                raise ValueError(f"Trạng thái không hợp lệ. Chỉ nhận: {', '.join(VALID_STATUSES)}")
            if k == "scheduled_at":
                v = normalize_schedule(str(v))
            fields[k] = str(v).strip()

        if not fields:
            return self.get_post(post_id)

        fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [post_id]

        with self._lock, self._connect() as conn:
            cur = conn.execute(f"UPDATE posts SET {set_clause} WHERE id = ?", values)
            conn.commit()
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
            return dict(row)

    def delete_post(self, post_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
            conn.commit()
            return cur.rowcount > 0

    def find_due_posts(self, now_str: str | None = None) -> list[dict[str, Any]]:
        """Chỉ lấy bài thỏa đủ 3 điều kiện: Đã duyệt + đến giờ + chưa có link bài."""
        cutoff = now_str or datetime.now().strftime("%Y-%m-%d %H:%M")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM posts
                WHERE status = 'Đã duyệt'
                  AND scheduled_at <= ?
                  AND TRIM(COALESCE(post_url, '')) = ''
                ORDER BY scheduled_at ASC, id ASC
                """,
                (cutoff,),
            ).fetchall()
            return [dict(r) for r in rows]

    def export_csv(self) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ID", "Ngày giờ đăng", "Nội dung", "Link ảnh/video", "Trạng thái", "Link bài", "Ghi chú lỗi"])
        for p in self.list_posts():
            writer.writerow(
                [
                    p["id"],
                    p["scheduled_at"],
                    p["content"],
                    p["image_ref"],
                    p["status"],
                    p["post_url"],
                    p["error_note"],
                ]
            )
        return buf.getvalue()


class AppRuntime:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        uploads_dir: Path | None = None,
        dry_run: bool | None = None,
        page_id: str | None = None,
        access_token: str | None = None,
        graph_version: str | None = None,
        auto_scan_seconds: int | None = None,
        seed_sample: bool = True,
    ) -> None:
        self.data_dir = data_dir or (BASE_DIR / "data")
        self.uploads_dir = uploads_dir or (BASE_DIR / "uploads")
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        sample_csv = (BASE_DIR / "sample_posts.csv") if seed_sample else None
        self.store = PostStore(self.data_dir / "posts.db", sample_csv=sample_csv)

        if dry_run is None:
            self.dry_run = os.environ.get("DRY_RUN", "true").strip().lower() != "false"
        else:
            self.dry_run = dry_run
        self.page_id = (page_id if page_id is not None else os.environ.get("META_PAGE_ID", "")).strip()
        self.access_token = (
            access_token if access_token is not None else os.environ.get("META_PAGE_ACCESS_TOKEN", "")
        ).strip()
        self.graph_version = (
            graph_version if graph_version is not None else os.environ.get("META_GRAPH_VERSION", "v25.0")
        ).strip()
        self.auto_scan_seconds = (
            auto_scan_seconds
            if auto_scan_seconds is not None
            else max(0, int(os.environ.get("AUTO_SCAN_SECONDS", "60")))
        )
        self._publish_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._scheduler_thread: threading.Thread | None = None

    def save_uploaded_image(self, filename: str, raw_bytes: bytes) -> str:
        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise ValueError("Chỉ hỗ trợ ảnh định dạng: PNG, JPG, JPEG, WEBP, GIF.")
        if len(raw_bytes) > 10 * 1024 * 1024:
            raise ValueError("Ảnh vượt quá giới hạn 10 MB.")
        safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(filename).stem).strip("-")[:32] or "anh"
        stored_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}_{safe_stem}{ext}"
        target = self.uploads_dir / stored_name
        target.write_bytes(raw_bytes)
        return stored_name

    def run_due_posts(self) -> dict[str, Any]:
        with self._publish_lock:
            due = self.store.find_due_posts()
            processed: list[dict[str, Any]] = []
            for post in due:
                res = publish_to_facebook_page(
                    post_id=post["id"],
                    content=post["content"],
                    image_ref=post["image_ref"],
                    dry_run=self.dry_run,
                    page_id=self.page_id,
                    access_token=self.access_token,
                    graph_version=self.graph_version,
                    uploads_dir=self.uploads_dir,
                )
                if res.ok:
                    note = "[Chạy thử] Không đăng thật lên Facebook" if res.dry_run else ""
                    updated = self.store.update_post(
                        post["id"],
                        {"status": "Đã đăng", "post_url": res.post_url, "error_note": note},
                    )
                else:
                    updated = self.store.update_post(
                        post["id"],
                        {"status": "Lỗi", "error_note": res.error},
                    )
                processed.append(
                    {
                        "id": post["id"],
                        "ok": res.ok,
                        "status": updated["status"] if updated else "Lỗi",
                        "post_url": res.post_url,
                        "error": res.error,
                        "dry_run": res.dry_run,
                    }
                )
            return {
                "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "dry_run": self.dry_run,
                "due_count": len(due),
                "processed": processed,
            }

    def start_scheduler(self) -> None:
        if self.auto_scan_seconds <= 0:
            return

        def _loop() -> None:
            while not self._stop_event.wait(self.auto_scan_seconds):
                try:
                    self.run_due_posts()
                except Exception:
                    pass

        self._scheduler_thread = threading.Thread(target=_loop, daemon=True)
        self._scheduler_thread.start()

    def stop_scheduler(self) -> None:
        self._stop_event.set()


def _parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], tuple[str, bytes] | None]:
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    msg = BytesParser(policy=email_default_policy).parsebytes(header + body)
    fields: dict[str, str] = {}
    uploaded: tuple[str, bytes] | None = None
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename:
            if payload:
                uploaded = (filename, payload)
        else:
            fields[name] = payload.decode("utf-8", errors="replace")
    return fields, uploaded


def make_handler(runtime: AppRuntime):
    index_html_path = BASE_DIR / "static" / "index.html"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if os.environ.get("APP_QUIET_LOG") == "1":
                return
            super().log_message(format, *args)

        def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 12 * 1024 * 1024:
                raise ValueError("Dữ liệu gửi lên quá lớn (tối đa 12 MB).")
            return self.rfile.read(length) if length > 0 else b""

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                body = index_html_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/config":
                self._send_json(
                    {
                        "dry_run": runtime.dry_run,
                        "auto_scan_seconds": runtime.auto_scan_seconds,
                        "meta_configured": bool(runtime.page_id and runtime.access_token),
                        "graph_version": runtime.graph_version,
                    }
                )
                return

            if path == "/api/posts":
                self._send_json({"posts": runtime.store.list_posts()})
                return

            if path == "/api/export.csv":
                csv_text = runtime.store.export_csv().encode("utf-8-sig")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="upbase-bang-noi-dung.csv"')
                self.send_header("Content-Length", str(len(csv_text)))
                self.end_headers()
                self.wfile.write(csv_text)
                return

            if path.startswith("/uploads/"):
                name = Path(urllib.parse.unquote(path[len("/uploads/") :])).name
                target = (runtime.uploads_dir / name).resolve()
                if not target.is_file() or target.parent != runtime.uploads_dir.resolve():
                    self._send_json({"error": "Không tìm thấy ảnh."}, HTTPStatus.NOT_FOUND)
                    return
                raw = target.read_bytes()
                mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            self._send_json({"error": "Không tìm thấy đường dẫn."}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/run-due":
                summary = runtime.run_due_posts()
                self._send_json(summary)
                return

            if path == "/api/posts":
                try:
                    raw = self._read_body()
                    ctype = self.headers.get("Content-Type", "")
                    if "multipart/form-data" in ctype:
                        fields, uploaded = _parse_multipart(ctype, raw)
                        image_ref = fields.get("image_ref", "").strip()
                        if uploaded is not None:
                            image_ref = runtime.save_uploaded_image(uploaded[0], uploaded[1])
                        post = runtime.store.create_post(
                            scheduled_at=fields.get("scheduled_at", ""),
                            content=fields.get("content", ""),
                            image_ref=image_ref,
                            status=fields.get("status", "Nháp") or "Nháp",
                        )
                    else:
                        data = json.loads(raw.decode("utf-8") or "{}")
                        post = runtime.store.create_post(
                            scheduled_at=data.get("scheduled_at", ""),
                            content=data.get("content", ""),
                            image_ref=data.get("image_ref", ""),
                            status=data.get("status", "Nháp") or "Nháp",
                        )
                    self._send_json({"post": post}, HTTPStatus.CREATED)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                except Exception as exc:
                    self._send_json({"error": f"Không tạo được bài: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            self._send_json({"error": "Không tìm thấy đường dẫn."}, HTTPStatus.NOT_FOUND)

        def do_PATCH(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            match = re.fullmatch(r"/api/posts/(\d+)", parsed.path)
            if not match:
                self._send_json({"error": "Không tìm thấy đường dẫn."}, HTTPStatus.NOT_FOUND)
                return
            post_id = int(match.group(1))
            try:
                data = json.loads(self._read_body().decode("utf-8") or "{}")
                updated = runtime.store.update_post(post_id, data)
                if updated is None:
                    self._send_json({"error": "Không tìm thấy bài viết."}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json({"post": updated})
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            match = re.fullmatch(r"/api/posts/(\d+)", parsed.path)
            if not match:
                self._send_json({"error": "Không tìm thấy đường dẫn."}, HTTPStatus.NOT_FOUND)
                return
            post_id = int(match.group(1))
            deleted = runtime.store.delete_post(post_id)
            if not deleted:
                self._send_json({"error": "Không tìm thấy bài viết."}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"deleted": True, "id": post_id})

    return Handler


def create_server(host: str, port: int, runtime: AppRuntime) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(runtime))


def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "8787"))
    runtime = AppRuntime()
    runtime.start_scheduler()
    server = create_server(host, port, runtime)
    mode_text = "CHẠY THỬ (DRY_RUN=true, không đăng thật)" if runtime.dry_run else "ĐĂNG THẬT (Meta Graph API)"
    print(f"Upbase Đăng Bài đang chạy tại: http://{host}:{port}")
    print(f"Chế độ hiện tại: {mode_text}")
    print("Nhấn Ctrl+C để dừng.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng ứng dụng.")
    finally:
        runtime.stop_scheduler()
        server.server_close()


if __name__ == "__main__":
    main()
