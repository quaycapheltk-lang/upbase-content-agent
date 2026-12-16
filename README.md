# Upbase Content Agent

Hệ thống **AI Agent hỗ trợ lập kế hoạch nội dung, chấm A/B bằng mô hình "khí quyển" chạy cục bộ, tùy biến ảnh, duyệt bài có người kiểm soát và đăng tải lên Fanpage** cho nhóm Marketing tại Upbase.

> **Mục tiêu cốt lõi:** Không làm công cụ xả bài tự động (spam). Hệ thống được thiết kế theo **kiến trúc 3 lớp + chốt chặn con người ở giữa (Human-in-the-loop)** để lọc nội dung nhạt sớm, kiểm soát rủi ro đăng nhầm/đăng trùng và nối thẳng được với mô hình chạy cục bộ trên máy cấu hình tầm trung (ví dụ RTX 4060 8 GB VRAM).

---

## 1. Kiến trúc tổng thể (3 lớp + chốt duyệt người)

```mermaid
flowchart TD
    S["Chiến lược & Kho Skill\n(Mục tiêu, tệp khách, bộ nhận diện)"] --> C["1. Lớp Content (Planner Agent)\nSinh 2–3 góc viết / hook"]
    C --> AB["2. Lớp Chấm A/B\nMô hình 'Khí quyển' cục bộ (TheChaos Qwen3.5-9B v5)\nLọc nguy cơ bài nguội & xếp hạng biến thể"]
    AB -- "Chưa đạt hướng chiến lược:\nphản hồi điểm yếu để sửa tiếp" --> C
    AB -- "Chốt kịch bản thắng A/B" --> D["3. Lớp Design (Image-Edit Agent)\nGhép khung mẫu / tạo biến thể ảnh"]
    D --> H{"4. Chốt duyệt con người\n(Hàng đợi: Nháp -> Đã duyệt)"}
    H -- "Chưa đạt" --> C
    H -- "Đã duyệt & Đến giờ" --> PUB["5. Đăng tải (Meta Graph API)\nKiểm tra chống đăng trùng"]
    PUB -- "Thành công" --> OK["Ghi trạng thái: Đã đăng + Link / Post ID"]
    PUB -- "Lỗi" --> ERR["Ghi trạng thái: Lỗi + Lý do"]
    OK --> AN["6. Khép vòng số liệu (24–48h)\nĐọc Reach & tương tác để cập nhật Skill"]
    AN --> S
```

### Nguyên tắc thiết kế chính
1. **Chấm A/B trước khi dựng hình:** Kịch bản có nguy cơ nguội (dễ flop) sẽ bị phát hiện và chỉnh hook ngay ở lớp 2, tránh tốn công và tài nguyên dựng ảnh cho một bài viết nhạt.
2. **Bắt buộc có vị trí con người ở giữa:** Bài chỉ được phép đăng khi đủ 3 điều kiện: trạng thái **`Đã duyệt`**, **đã đến giờ hẹn**, và **chưa có link bài** (khóa chống đăng trùng).
3. **Đăng bài qua Meta App (Graph API chính chủ), không dùng tự bấm trình duyệt:**
   - Đi đường API chính thức của Meta giúp tránh bị quét hành vi bot/checkpoint, ổn định khi chạy theo lịch, lấy lại được `post_id` để đo hiệu quả sau đăng và gần như không tốn thêm tài nguyên máy.
   - Với Fanpage thử nghiệm/nội bộ do nhóm quản lý, chỉ cần dùng **Meta App ở chế độ Development Mode** với 3 quyền: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts` (không cần xét duyệt App Review hay giấy phép kinh doanh ở giai đoạn thử nghiệm).
4. **Chạy tuần tự theo hàng đợi trên phần cứng cục bộ (8 GB VRAM):** Các tác vụ nặng không chạy song song; chấm A/B xong sẽ giải phóng VRAM rồi mới chuyển sang bước tiếp theo.

---

## 2. Chi tiết từng thành phần & Hiện trạng

| Thành phần | Vai trò | Hiện trạng |
| :--- | :--- | :--- |
| **Mô hình "Khí quyển" (`TheChaos Qwen3.5-9B v5`)** | Đọc kịch bản để đo phân phối mức nhiệt (`nguoi / thuong / tranh_cai / viral`) và khí quyển thái độ người xem, phục vụ so sánh A/B | **Đã hoàn tất & kiểm định** (xem [hồ sơ model](docs/thechaos-qwen35-9b-v5.md)) |
| **Ứng dụng đăng bài cục bộ** | Giao diện web gọn cho thành viên thêm bài, chọn ảnh, hẹn giờ, duyệt trạng thái và gọi Meta Graph API | **Bản thô chạy thử (`DRY_RUN`)** — chưa đẩy mã nguồn lên repo này, chưa nối Fanpage thật |
| **Lớp Content (Planner Agent)** | Sinh nhiều biến thể kịch bản/caption theo chiến dịch và kho skill | **Kế hoạch** |
| **Lớp Dịch & Xếp hạng A/B tự động** | Đọc xác suất `p_heat` + gom phổ thái độ từ TheChaos thành chỉ báo gọn gắn vào thẻ duyệt | **Kế hoạch** |
| **Lớp Design (Image-Edit Agent)** | **Pha 1 (ưu tiên):** ghép ảnh sản phẩm gốc vào khung mẫu (template) và thay chữ/CTA để an toàn, ít méo bao bì. **Pha 2:** biến thể ảnh bằng AI có khóa sản phẩm | **Kế hoạch** |
| **Khép vòng số liệu (Analytics 24–48h)** | Đọc Reach/tương tác theo `post_id` sau khi đăng để cập nhật skill và hiệu chuẩn bộ chấm A/B | **Kế hoạch** |

---

## 3. Tài liệu trong kho

```text
upbase-content-agent/
├── README.md                          # Tổng quan kiến trúc, nguyên tắc & hiện trạng hệ thống
├── .gitignore                         # Chặn file bí mật (.env), trọng số model và dữ liệu train
└── docs/
    └── thechaos-qwen35-9b-v5.md       # Hồ sơ thông số, cách dùng & kết quả đo mô hình "Khí quyển"
```

- **Hồ sơ mô hình "Khí quyển":** [docs/thechaos-qwen35-9b-v5.md](docs/thechaos-qwen35-9b-v5.md)

---

## 4. Nguyên tắc bảo mật kho mã nguồn

- Tuyệt đối không đưa token, `App Secret`, file `.env`, trọng số model hoặc dữ liệu huấn luyện lên kho git.
- Mọi thử nghiệm đăng bài mặc định chạy ở chế độ giả lập (`DRY_RUN=true`) cho tới khi được duyệt kết nối Fanpage thử nghiệm.
