"""Cổng đăng bài lên Facebook Fanpage qua Meta Graph API chính thức.

Mặc định chạy ở chế độ DRY_RUN=True (chạy thử cục bộ, không gọi mạng,
không chạm Fanpage thật).
"""

from __future__ import annotations

import json
import mimetypes
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class PublishResult:
    ok: bool
    post_url: str = ""
    error: str = ""
    dry_run: bool = True
    endpoint: str = ""


def _build_multipart(fields: dict[str, str], file_field: str, file_path: Path) -> tuple[bytes, str]:
    boundary = f"----UpbaseForm{uuid.uuid4().hex}"
    parts: list[bytes] = []

    for key, value in fields.items():
        parts.append(f"--{boundary}\r\n".encode("utf-8"))
        parts.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        parts.append(value.encode("utf-8"))
        parts.append(b"\r\n")

    mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    parts.append(f"--{boundary}\r\n".encode("utf-8"))
    parts.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode("utf-8")
    )
    parts.append(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
    parts.append(file_path.read_bytes())
    parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))

    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def publish_to_facebook_page(
    post_id: int,
    content: str,
    image_ref: str = "",
    *,
    dry_run: bool = True,
    page_id: str = "",
    access_token: str = "",
    graph_version: str = "v25.0",
    uploads_dir: Optional[Path] = None,
) -> PublishResult:
    """Đăng 1 bài lên Fanpage (hoặc giả lập khi dry_run=True)."""
    clean_content = (content or "").strip()
    clean_image = (image_ref or "").strip()

    if not clean_content:
        return PublishResult(
            ok=False,
            error="Thiếu nội dung bài đăng (caption trống).",
            dry_run=dry_run,
        )

    local_image_path: Optional[Path] = None
    is_remote_image = clean_image.startswith(("http://", "https://"))
    if clean_image and not is_remote_image:
        if uploads_dir is None:
            return PublishResult(
                ok=False,
                error=f"Không tìm thấy thư mục ảnh để đọc file: {clean_image}",
                dry_run=dry_run,
            )
        candidate = (uploads_dir / Path(clean_image).name).resolve()
        if not candidate.is_file() or candidate.parent != uploads_dir.resolve():
            return PublishResult(
                ok=False,
                error=f"Không tìm thấy file ảnh cục bộ: {clean_image}",
                dry_run=dry_run,
            )
        local_image_path = candidate

    target_page = page_id.strip() or "<META_PAGE_ID>"
    endpoint_suffix = "photos" if clean_image else "feed"
    endpoint = f"https://graph.facebook.com/{graph_version}/{target_page}/{endpoint_suffix}"

    if dry_run:
        fake_post_url = f"https://facebook.com/dry-run/page/posts/{post_id}"
        return PublishResult(
            ok=True,
            post_url=fake_post_url,
            dry_run=True,
            endpoint=endpoint,
        )

    if not page_id.strip() or not access_token.strip():
        return PublishResult(
            ok=False,
            error="Chưa cấu hình META_PAGE_ID hoặc META_PAGE_ACCESS_TOKEN trong file .env.",
            dry_run=False,
            endpoint=endpoint,
        )

    try:
        if local_image_path is not None:
            body, content_type = _build_multipart(
                {"caption": clean_content, "access_token": access_token.strip()},
                "source",
                local_image_path,
            )
            req = urllib.request.Request(
                endpoint,
                data=body,
                headers={"Content-Type": content_type},
                method="POST",
            )
        elif is_remote_image:
            encoded = urllib.parse.urlencode(
                {
                    "caption": clean_content,
                    "url": clean_image,
                    "access_token": access_token.strip(),
                }
            ).encode("utf-8")
            req = urllib.request.Request(endpoint, data=encoded, method="POST")
        else:
            encoded = urllib.parse.urlencode(
                {
                    "message": clean_content,
                    "access_token": access_token.strip(),
                }
            ).encode("utf-8")
            req = urllib.request.Request(endpoint, data=encoded, method="POST")

        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            fb_post_id = payload.get("post_id") or payload.get("id") or ""
            post_url = f"https://www.facebook.com/{fb_post_id}" if fb_post_id else ""
            return PublishResult(ok=True, post_url=post_url, dry_run=False, endpoint=endpoint)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        return PublishResult(
            ok=False,
            error=f"Meta API lỗi HTTP {exc.code}: {detail[:300]}",
            dry_run=False,
            endpoint=endpoint,
        )
    except Exception as exc:
        return PublishResult(
            ok=False,
            error=f"Lỗi kết nối Meta API: {exc}",
            dry_run=False,
            endpoint=endpoint,
        )
