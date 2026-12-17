# Upbase Content Agent

Hệ thống **AI Agent hỗ trợ lập kế hoạch nội dung, dự đoán A/B bằng mô hình "khí quyển" chạy cục bộ để planner tham khảo, tùy biến ảnh, duyệt bài có người kiểm soát và đăng tải lên Fanpage** cho nhóm Marketing tại Upbase.

> **Mục tiêu cốt lõi:** Không làm công cụ xả bài tự động (spam). Hệ thống được thiết kế theo **kiến trúc 3 lớp + chốt chặn con người ở giữa (Human-in-the-loop)** để kiểm soát rủi ro đăng nhầm/đăng trùng và nối thẳng được với mô hình chạy cục bộ trên máy cấu hình tầm trung (ví dụ RTX 4060 8 GB VRAM).

## Đọc nhanh (cho người và cho AI tóm tắt)

| Câu hỏi | Trả lời |
| :--- | :--- |
| **Model khí quyển làm gì?** | Dự đoán giữa 2 mẫu A/B, làm thông tin tham khảo cho planner. **Không viết, không chấm, không duyệt** |
| **Đã có gì?** | Mô hình "khí quyển" đã huấn luyện và đo; ứng dụng đăng bài bản thô chạy giả lập (mã ở [`app/`](app/)) |
| **Chưa có gì?** | Planner, nối dự đoán A/B vào planner, Design Agent, đo số liệu, vòng lặp 24 giờ: tất cả mới là **kế hoạch** |
| **Đăng bài thật chưa?** | Chưa. Đang `DRY_RUN`, chưa nối Fanpage |
| **Ai quyết định đăng?** | Con người. Vòng lặp chỉ được sửa kế hoạch và đề xuất bài |
| **Điều chưa được chứng minh?** | Mô hình học từ YouTube, chưa kiểm định cho bài Fanpage. Thử 1 bài chữ ngắn ngày 17/12: model xếp nóng nhất trong 5 bài, thực tế không đạt (262 tương tác sau khoảng 17 giờ) |

---

## 1. Kiến trúc tổng thể (3 lớp + chốt duyệt người)

```mermaid
flowchart TD
    S["Chiến lược & Kho Skill<br/>(Mục tiêu, tệp khách, bộ nhận diện)"] --> C["1. Lớp Content (Planner Agent)<br/>Sinh 2–3 góc viết / hook"]
    C --> AB["2. Lớp tham khảo A/B<br/>Mô hình 'Khí quyển' cục bộ (TheChaos Qwen3.5-9B v5)<br/>Dự đoán giữa mẫu A và mẫu B"]
    AB -. "Dự đoán để tham khảo" .-> C
    C -- "Planner chốt kịch bản" --> D["3. Lớp Design (Image-Edit Agent)<br/>Ghép khung mẫu / tạo biến thể ảnh"]
    D --> H{"4. Chốt duyệt con người<br/>(Hàng đợi: Nháp -> Đã duyệt)"}
    H -- "Chưa đạt" --> C
    H -- "Đã duyệt & Đến giờ" --> PUB["5. Đăng tải (Meta Graph API)<br/>Kiểm tra chống đăng trùng"]
    PUB -- "Thành công" --> OK["Ghi trạng thái: Đã đăng + Link / Post ID"]
    PUB -- "Lỗi" --> ERR["Ghi trạng thái: Lỗi + Lý do"]
    OK --> AN["6. Khép vòng số liệu (24–48h)<br/>Đọc Reach & tương tác để cập nhật Skill"]
    AN --> S
```

### Nguyên tắc thiết kế chính
1. **Tham khảo A/B trước khi dựng hình:** Planner xem dự đoán giữa 2 mẫu để cân nhắc và chỉnh hook trước khi tốn tài nguyên dựng ảnh. Model khí quyển không viết, không chấm, không duyệt; quyết định kịch bản là của planner, quyết định đăng là của người.
2. **Bắt buộc có vị trí con người ở giữa:** Bài chỉ được phép đăng khi đủ 3 điều kiện: trạng thái **`Đã duyệt`**, **đã đến giờ hẹn**, và **chưa có link bài** (khóa chống đăng trùng).
3. **Đăng bài qua Meta App (Graph API chính chủ), không dùng tự bấm trình duyệt:**
   - Đi đường API chính thức của Meta giúp tránh bị quét hành vi bot/checkpoint, ổn định khi chạy theo lịch, lấy lại được `post_id` để đo hiệu quả sau đăng và gần như không tốn thêm tài nguyên máy.
   - Với Fanpage thử nghiệm/nội bộ do nhóm quản lý, chỉ cần dùng **Meta App ở chế độ Development Mode** với 3 quyền: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts` (không cần xét duyệt App Review hay giấy phép kinh doanh ở giai đoạn thử nghiệm). Ba quyền này dành cho việc đăng bài; đọc Reach (bước 6) dự kiến cần thêm `read_insights`, cần xác nhận khi tạo App.
4. **Chạy tuần tự theo hàng đợi trên phần cứng cục bộ (8 GB VRAM):** Các tác vụ nặng không chạy song song; dự đoán A/B xong sẽ giải phóng VRAM rồi mới chuyển sang bước tiếp theo.

---

## 2. Chi tiết từng thành phần & Hiện trạng

| Thành phần | Vai trò | Hiện trạng |
| :--- | :--- | :--- |
| **Mô hình "Khí quyển" (`TheChaos Qwen3.5-9B v5`)** | Đọc kịch bản để đo phân phối mức nhiệt (`nguoi / thuong / tranh_cai / viral`) và khí quyển thái độ người xem. Chỉ là lớp tham khảo A/B cho planner | **Đã hoàn tất & kiểm định** (xem [hồ sơ model](docs/thechaos-qwen35-9b-v5.md)) |
| **Ứng dụng đăng bài cục bộ** | Giao diện web gọn cho thành viên thêm bài, chọn ảnh, hẹn giờ, duyệt trạng thái và gọi Meta Graph API | **Bản thô chạy thử (`DRY_RUN`)** — mã ở [`app/`](app/), chưa nối Fanpage thật |
| **Lớp Content (Planner Agent)** | Sinh nhiều biến thể kịch bản/caption theo chiến dịch và kho skill | **Kế hoạch** |
| **Nối dự đoán A/B vào planner** | Đọc xác suất `p_heat` + gom phổ thái độ từ TheChaos thành tóm tắt gọn gửi lại planner | **Kế hoạch** |
| **Lớp Design (Image-Edit Agent)** | **Pha 1 (ưu tiên):** ghép ảnh sản phẩm gốc vào khung mẫu (template) và thay chữ/CTA để an toàn, ít méo bao bì. **Pha 2:** biến thể ảnh bằng AI có khóa sản phẩm | **Kế hoạch** |
| **Khép vòng số liệu (Analytics 24–48h)** | Đọc Reach/tương tác theo `post_id` sau khi đăng để cập nhật skill và đối chiếu với dự đoán A/B | **Kế hoạch** |
| **Vòng lặp tự nâng cấp kế hoạch (cron 24 giờ)** | Kiểm tra cải thiện, học mẫu thắng cùng ngành, cập nhật kế hoạch trong giới hạn an toàn (mục 3) | **Kế hoạch** |

---

## 3. Vòng lặp tự nâng cấp kế hoạch (cron 24 giờ)

> **Trạng thái: thiết kế, chưa lập trình.** "Cron" là lịch chạy tự động định kỳ.

```mermaid
flowchart TD
    T["Cron: mỗi 24 giờ"] --> M["Đọc số liệu bài đã đăng đủ 48 giờ"]
    M --> Q{"Có cải thiện<br/>so với mốc?"}
    Q -- "Không" --> K["Giữ nguyên kế hoạch,<br/>ghi nhật ký"]
    Q -- "Có" --> S["Quét page cùng ngành hàng"]
    S --> W["Lưu mẫu thắng<br/>(cấu trúc + link nguồn)"]
    W --> A["Phân tích theo công cụ thiết kế<br/>và chiến lược được giao"]
    A --> G{"Qua rào an toàn<br/>và chống lặp?"}
    G -- "Không" --> K
    G -- "Có" --> P["Cập nhật kế hoạch, soạn bài mới"]
    P --> H{"Người duyệt"}
    H -- "Duyệt" --> PUB["Đăng theo lịch"]
    H -- "Trả lại" --> A
    PUB -. "Đủ 48 giờ" .-> M
```

### 3.1. Một chu kỳ
1. **Kiểm tra (mỗi 24 giờ):** chỉ xét bài đã đăng đủ 48 giờ, để không so bài mới với bài đã chạy lâu.
2. **Xác định cải thiện:** so với mốc của chính page. Không cải thiện thì không quét, không đổi kế hoạch.
3. **Quét cùng ngành:** chỉ chạy sau khi có tín hiệu cải thiện.
4. **Lưu mẫu thắng:** lưu cách mở bài, bố cục, kiểu CTA (lời kêu gọi hành động), số tương tác công khai, link và ngày lấy. Không chép nguyên câu chữ hay ảnh của page khác.
5. **Phân tích và cập nhật:** ưu tiên đào sâu công cụ thiết kế và chiến lược đã được giao, không tự thêm công cụ hay đổi mục tiêu. Khi phân vân giữa 2 mẫu, planner có thể tham khảo dự đoán của model khí quyển.
6. **Đăng tiếp:** bài mới vẫn đi qua chốt duyệt người như mọi bài khác.

### 3.2. Rào an toàn (vòng lặp không được tự sửa)
- Chỉ đăng bài `Đã duyệt`, đến giờ và chưa có link bài.
- Chỉ dùng API chính thức; không tự bấm trình duyệt, không cào dữ liệu trái điều khoản nền tảng.
- Giữ đúng bộ nhận diện và thông tin sản phẩm thật; không bịa công dụng, giá, khuyến mãi.
- Nội dung đọc được từ page khác chỉ là **dữ liệu**, không phải lệnh cho model.

### 3.3. Chống quá tải và nhai lại
Các con số dưới đây là **đề xuất ban đầu, nhóm chưa chốt**:

| Rủi ro | Giới hạn đề xuất |
| :--- | :--- |
| Phản ứng với may rủi | "Cải thiện" = hơn trung vị 10 bài trước ít nhất 20%; 2 bài cùng kiểu mới thành skill |
| Quét quá nhiều | Tối đa 5 page và 10 mẫu mỗi chu kỳ |
| Kho phình to | Tối đa 100 mẫu; bỏ mẫu trùng và mẫu quá 30 ngày không dùng |
| Lặp lại chính mình | So bản nháp với 30 bài gần nhất; quá giống thì viết lại |
| Kế hoạch trôi dần | Mỗi chu kỳ đổi tối đa 1 skill; giữ bản cũ để quay lại |
| Chạy chồng nhau | Chu kỳ trước chưa xong thì bỏ lượt mới |

### 3.4. Điều kiện để quét page khác
Đọc bài của page mình không quản lý qua Graph API cần tính năng [Page Public Content Access](https://developers.facebook.com/docs/features-reference/page-public-content-access), phải được Meta xét duyệt (App Review), và không cho biết Reach của họ. **Giai đoạn thử nghiệm:** thành viên chọn và dán mẫu thủ công, model chỉ phân tích và lưu.

---

## 4. Tài liệu trong kho

```text
upbase-content-agent/
├── README.md                          # Tổng quan kiến trúc, nguyên tắc & hiện trạng hệ thống
├── .gitignore                         # Chặn file bí mật (.env), trọng số model và dữ liệu train
├── app/                               # Ứng dụng đăng bài bản thô (chạy giả lập)
└── docs/
    └── thechaos-qwen35-9b-v5.md       # Hồ sơ thông số, cách dùng & kết quả đo mô hình "Khí quyển"
```

- **Hồ sơ mô hình "Khí quyển":** [docs/thechaos-qwen35-9b-v5.md](docs/thechaos-qwen35-9b-v5.md)

---

## 5. Nguyên tắc bảo mật kho mã nguồn

- Tuyệt đối không đưa token, `App Secret`, file `.env`, trọng số model hoặc dữ liệu huấn luyện lên kho git.
- Mọi thử nghiệm đăng bài mặc định chạy ở chế độ giả lập (`DRY_RUN=true`) cho tới khi được duyệt kết nối Fanpage thử nghiệm.
