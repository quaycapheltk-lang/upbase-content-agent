# Upbase Đăng Bài (Nhóm 4 — GĐ4)

Ứng dụng cục bộ gọn nhẹ giúp thành viên nhóm thực tập Upbase **lên lịch, duyệt bài và tự động đăng lên Facebook Fanpage** qua API chính thức của Meta.

> **An toàn mặc định:** Ứng dụng luôn chạy ở chế độ **CHẠY THỬ (`DRY_RUN=true`)**. Ở chế độ này, mọi thao tác đều giả lập trên máy, **không đăng bài thật** và **không chạm vào Fanpage thật**.

---

## 1. Sơ đồ luồng hoạt động

```mermaid
flowchart TD
    A["Thành viên thêm bài trên web\n(Nội dung, Ảnh, Giờ đăng, Trạng thái)"] --> B["Lưu bảng bài đăng\n(data/posts.db)"]
    B --> C{"Bộ quét kiểm tra 3 điều kiện:\n1. Trạng thái = Đã duyệt?\n2. Đã đến giờ đăng?\n3. Link bài còn trống?"}
    C -- "Không đủ" --> Z["Bỏ qua\n(Không đăng nháp / không đăng trùng)"]
    C -- "Đủ cả 3" --> D{"Chế độ chạy?"}
    D -- "DRY_RUN=true (Mặc định)" --> E["Giả lập đăng bài\nTạo link chạy thử"]
    D -- "DRY_RUN=false (Khi anh Kiệt duyệt)" --> F["Gọi Meta Graph API chính thức\nPOST /{page_id}/feed hoặc /photos"]
    E --> OK["Cập nhật: Đã đăng + Link bài"]
    F -- "Thành công" --> OK
    F -- "Lỗi" --> ERR["Cập nhật: Lỗi + Ghi rõ lý do"]
```

---

## 2. Cách mở và dùng thử (3 bước, không cần biết code)

Yêu cầu duy nhất: máy có sẵn **Python 3** (không cần cài thêm thư viện ngoài).

1. Mở terminal tại thư mục dự án:
   ```bash
   cd app
   ```
2. Chạy lệnh mở ứng dụng:
   ```bash
   python3 app.py
   ```
   *(Hoặc chạy `./chay-app.sh`)*
3. Mở trình duyệt và vào địa chỉ: **`http://127.0.0.1:8787`**

### Các thao tác chính trên giao diện
* **Thêm bài mới:** nhập nội dung, chọn ảnh từ máy (hoặc dán link ảnh), chọn ngày giờ đăng, chọn `Nháp` hoặc `Đã duyệt`.
* **Duyệt bài:** bấm nút **Duyệt bài** ở dòng cần duyệt (chỉ bài `Đã duyệt` mới được hệ thống quét).
* **Kiểm tra ngay:** bấm nút **Quét & Đăng bài đến giờ** ở góc trên (ngoài ra hệ thống tự quét nền mỗi 60 giây).
* **Xuất bảng Excel/Google Sheet:** bấm **Xuất file CSV** để tải file chuẩn 7 cột (`ID, Ngày giờ đăng, Nội dung, Link ảnh/video, Trạng thái, Link bài, Ghi chú lỗi`).

---

## 3. Khi nào chuyển sang đăng thật qua Meta App?

**Chỉ làm bước này khi anh Kiệt duyệt và đã có Fanpage thử nghiệm:**

1. Tạo Meta App ở chế độ **Development Mode** tại `developers.facebook.com`, bật 3 quyền: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`.
2. Lấy `Page ID` và `Page Access Token` dài hạn của Fanpage thử nghiệm.
3. Sao chép file mẫu `.env.example` thành `.env`, điền `META_PAGE_ID`, `META_PAGE_ACCESS_TOKEN` và đổi `DRY_RUN=false`.
4. Khởi động lại `python3 app.py`.

> **Lưu ý bảo mật:** File `.env` đã được chặn trong `.gitignore`. Tuyệt đối không gửi token hay file `.env` lên GitHub hoặc nhóm chat.

---

## 4. Tự kiểm tra bằng lệnh

```bash
python3 -m unittest discover -s tests -v
```

---

## 5. Cấu trúc thư mục

```text
app/
├── app.py              # Máy chủ web cục bộ + bộ quét hẹn giờ (chỉ dùng stdlib Python)
├── meta_client.py      # Cổng gọi Meta Graph API (mặc định DRY_RUN=true)
├── static/index.html   # Giao diện tiếng Việt cho thành viên
├── sample_posts.csv    # 3 dòng nội dung mẫu (tương thích bảng Google Sheet GĐ4)
├── tests/test_smoke.py # Kiểm thử tự động luồng chạy thử
├── .env.example        # File cấu hình mẫu (không chứa token thật)
├── chay-app.sh         # Lệnh mở nhanh ứng dụng
└── README.md           # Hướng dẫn này
```
