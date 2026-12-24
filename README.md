# BG3 Việt Hóa Studio — Công Cụ Dịch & Hiệu Đính Trực Quan Baldur's Gate 3 (v1.2)

<p align="center">
  <img src="Quang_cao_Facebook/01_Banner_Chinh_BG3_Studio.png" alt="BG3 Việt Hóa Studio v1.2 (VNT93)" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Phi%C3%AAn%20b%E1%BA%A3n-v1.2-2ea44f?style=flat-square" alt="Phiên bản: v1.2">
  <img src="https://img.shields.io/badge/B%E1%BA%A3n%20d%E1%BB%8Bch%20n%E1%BB%81n-v4.1.1.7631656.26-0969da?style=flat-square" alt="Bản dịch nền: v4.1.1.7631656.26">
  <img src="https://img.shields.io/badge/Ch%E1%BA%A1y%20ngay-Python%203.12%20Portable-8250df?style=flat-square" alt="Chạy ngay: Python 3.12 Portable">
  <img src="https://img.shields.io/badge/An%20to%C3%A0n-100%25%20Read--Only-1f883d?style=flat-square" alt="An toàn: 100% Read-Only">
  <img src="https://img.shields.io/badge/Ph%C3%A1t%20h%C3%A0nh-Mi%E1%BB%85n%20ph%C3%AD%20%E2%80%A2%20VNT93-d97706?style=flat-square" alt="Phát hành: Miễn phí • VNT93">
</p>

> [!IMPORTANT]
> **👉 [TẢI BẢN ĐẦY ĐỦ TẠI MỤC RELEASES (Phiên bản v1.2)](https://github.com/probaby100/Ho_tro_dich_game_BG3/releases/latest)**  
> Kho mã nguồn Git không chứa tệp cơ sở dữ liệu `data\studio.sqlite` (`~421 MB`) và môi trường `Python 3.12 Portable` do giới hạn dung lượng `100 MB/tệp` của GitHub. Hãy tải qua mục **Releases** theo đúng nhu cầu bên dưới:
> - **Người tải mới (`BG3_VietHoa_Studio_v1.2_Full_24-12-2026.zip`):** Gói đầy đủ từ A–Z đã nạp sẵn bản dịch mới nhất **`v4.1.1.7631656.26`** vào cơ sở dữ liệu `data\studio.sqlite` (`232.878` chuỗi + `9.371` hội thoại + `1.484` dòng giới tính), kèm sẵn môi trường `Python 3.12 Portable` (`runtime\python\`) và thư mục `Baldur's Gate 3 Việt hóa VNT93 _ v4.1.1.7631656.26`. Tải về, giải nén và nhấp đúp **`Start_BG3_VietHoa_Studio.bat`** là chạy ngay!
> - **Người đã tải bản `v1.1` (`BG3_Studio_Patch_v1.2_Cap_Nhat_Ban_Dich_26.zip`, ~40 MB):** Giải nén **chép đè** vào thư mục `Hỗ trợ dịch BG3` cũ (có thể xóa thư mục `Baldur's Gate 3 Việt hóa VNT93 _ Bản dịch 16-12-2026` cũ cho gọn), sau đó mở Studio → tại tab **Tổng quan**, chọn thư mục `Baldur's Gate 3 Việt hóa VNT93 _ v4.1.1.7631656.26` và bấm **Nạp vào Studio (Pull)** để cập nhật toàn bộ `data\studio.sqlite` lên bản `.26` trong vài giây mà không phải tải lại `~230 MB`.
>
> **Ứng dụng này hoàn toàn miễn phí — phát triển & chia sẻ cho cộng đồng bởi VNT93.**

---

Ứng dụng cục bộ gọn nhẹ (**Python FastAPI + React/TypeScript + SQLite WAL/FTS5 + LSLib `Divine.exe`**) giúp cộng đồng dịch và hiệu đính **Baldur's Gate 3** sang tiếng Việt trực quan như đang chơi game thực thụ — **100% chỉ đọc (Read-Only)** với thư mục game gốc.

---

## 1. Cách khởi chạy nhanh (1 cú nhấp — Windows 10/11 64-bit)

1. Tải và giải nén gói **`BG3_VietHoa_Studio_v1.2_Full_24-12-2026.zip`** từ mục **[Releases](https://github.com/probaby100/Ho_tro_dich_game_BG3/releases/latest)** (hoặc cập nhật từ `v1.1` bằng gói Patch).
2. Chạy **`Start_BG3_VietHoa_Studio.bat`** (hoặc **`Start_BG3_VietHoa_Studio_Silent.vbs`** nếu muốn mở ẩn cửa sổ dòng lệnh).
3. Ứng dụng dùng sẵn môi trường **Python 3.12.9 Portable** trong `runtime\python\` (**không cần cài Python, không cần cài Node.js**, tự động gỡ chặn bảo mật Windows `Zone.Identifier`).
   - *Dự phòng cho mã nguồn:* Nếu tải mã nguồn Git chưa có thư mục `runtime\python\`, tệp `Start_BG3_VietHoa_Studio.bat` sẽ **tự động tải và thiết lập Python 3.12 Portable** + thư viện (`requirements.txt`) trong lần chạy đầu tiên (~30–90 giây, không cần quyền Admin).
4. Máy chủ cục bộ tự khởi động tại `http://127.0.0.1:8765`, kiểm tra sẵn sàng (`/api/health`) rồi mở giao diện ứng dụng (Edge/Chrome App Mode hoặc trình duyệt mặc định).
5. **Tùy chọn `.NET 8.0 Runtime (x64)`:** Chỉ cần cài nếu bạn muốn bấm *Trích xuất lại từ thư mục game BG3 gốc* bằng `Divine.exe`; toàn bộ tính năng dịch, tra cứu 233K chuỗi, cây hội thoại, bản đồ 2D, trợ lý AI và xuất `.bg3vh`/`.xml`/`.loca`/`.pak` đều chạy bình thường mà không cần cài thêm gì.

---

## 2. Các không gian làm việc chính

1. **Tổng quan & Trích xuất:** Trỏ tới `Baldur's Gate 3\Data` và thư mục Việt hóa hiện có ở chế độ **chỉ đọc**. Đọc chọn lọc LSPK v18 (`.pak`) cực nhanh, giải nén `.lsj`/`.lsf`/`.loca`/`.dds` vào `data/` và lập chỉ mục SQLite. Hỗ trợ đồng bộ 2 chiều (**Nạp vào Studio** / **Lưu ra thư mục Việt hóa**) với bản dịch tích hợp sẵn `Baldur's Gate 3 Việt hóa VNT93 _ v4.1.1.7631656.26`.
2. **Cây Hội Thoại (Visual Dialog Flow):** Mô phỏng trực tiếp như chơi game: hiển thị chân dung nhân vật, tên/chủng tộc/giới tính `Speaker → Listener`, `Synopsis`, `HowToTrigger`, `Emotion`, bấm chọn trực tiếp **A, B, C, D**, bấm **Lùi lại (Back)** hoặc breadcrumb lịch sử, xem **Approval (+/-)**, **CheckFlags / SetFlags**, **Hệ quả hành động** và chuyển sang **Sơ đồ nhánh (DAG)**. Hỗ trợ song song **Bản 100**, **Bản 50** và **8 biến thể giới tính**.
3. **Bản Đồ 2D (Interactive 2D Story Explorer):** 6 bản đồ lớn từ Chương 1 đến Chương 3 (`TUT_Avernus_C`, `WLD_Main_A`, `UND_Underdark`, `CRE_Main_A`, `SCL_Main_A`, `CTY_Main_A`) gắn tọa độ thế giới `(x, z)` thực. Phóng to/thu nhỏ, bấm di chuyển avatar **A → B → C**, xem điểm chạm trán (NPC, quái vật, bẫy, phục kích, sự kiện ẩn), thử ngã rẽ hành động, **giả lập đổ xúc xắc D20** kèm tỉ lệ thành công/thất bại và mở thẳng cây hội thoại tương ứng.
4. **Bảng 233K Chuỗi:** Tìm kiếm toàn văn **FTS5** siêu tốc trong toàn bộ `232.878` dòng (hỗ trợ lọc theo Chương, loại, `TranslatedString` vs `TranslatedFSString`, Handle `h...`) và mở trực tiếp vào cây hội thoại.
5. **Từ Điển & Sửa Lô (`thuvien.json`):** Đồng bộ hai chiều với tệp `thuvien.json` (`8.295` thuật ngữ, tương thích 100% `BG3_Glossary_ThuVienChuan.json`). Tự động tô sáng thuật ngữ trong câu tiếng Anh gốc, gợi ý khi gõ, cảnh báo từ cũ cần tránh, và **Tìm & Thay thế hàng loạt** có màn hình **Xem trước (Preview)** + **Hoàn tác (Undo)**.
6. **Nhập Diff & Xuất gói ngôn ngữ / `.pak`:**
   - Nhập `.xml`, `.loca`, `.pak`, `.bg3vh`, `.json`, `.bg3proj.zip` để so sánh 3 cột (**Tiếng Anh gốc | Bản dịch hiện tại | Bản dịch mới nhập**) với tô màu diff từng từ và gộp từng dòng hoặc hàng loạt.
   - Xuất không ghi đè game gốc:
     - **`bg3_viethoa.bg3vh`** (gói ngôn ngữ `BG3VH v1`, Murmur3-128 + CRC32 — chép vào `bin\BG3VietHoa\` và bấm **`F11`** nạp trực tiếp ngay trong game).
     - **Mod `.pak` chuẩn LSPK v18** (kèm `Mods/<TenMod>/meta.lsx` + `Localization/English/english.loca`).
     - **File Larian `.xml` / `.loca` chuẩn** (giữ nguyên `contentuid`, `version`, UTF-8 NFC, escape `<LSTag>`).
     - **Gói `.bg3proj.zip`** (chia sẻ bản dịch + `thuvien.json` cho cộng đồng).
7. **Trợ Lý AI (OpenAI-compatible / Vilao AI / DeepSeek):**
   - Quản lý nhiều **Profile kết nối AI** với preset sẵn: **Vilao AI** (`https://api.vilao.ai/v1`), **OpenAI**, **DeepSeek**, hoặc **Custom Base URL** (hỗ trợ mọi cổng trung gian chuẩn OpenAI `/v1/chat/completions`).
   - Hỗ trợ **Tải danh sách Model** (`GET /models`) hoặc nhập tay tên model, kèm nút **Kiểm tra kết nối (Test)**.
   - **Gợi ý dịch theo ngữ cảnh** ngay trong **Cây Hội Thoại** và **Bảng 233K Chuỗi**: tự đính kèm `Speaker → Listener`, `Synopsis`, `Emotion`, 2–3 câu liền trước/sau, ép buộc thuật ngữ từ `thuvien.json`, kiểm tra bảo toàn thẻ `<LSTag>`, `[1]`, `%s`, hiển thị ở khung gợi ý riêng **không ghi đè bản dịch người** với nhãn phân biệt **`Gợi ý AI (Chờ duyệt)`** và **`Người dịch đã duyệt`**.
   - **Dịch gợi ý hàng loạt (Batch):** Lọc theo nhân vật, Chương, bản đồ, nhóm/file, tùy chỉnh số luồng song song (`1–16`), **Tạm dừng / Tiếp tục từ checkpoint SQLite**, tùy chỉnh **System Prompt** và **Thống kê Token**.

---

## 3. Lịch sử cập nhật

<details open>
<summary>Xem chi tiết thay đổi theo phiên bản (v1.0 → v1.2)</summary>

- **v1.2 (24-12-2026) — Cập nhật bản dịch nền mới nhất `v4.1.1.7631656.26`:**
  - Thay thế hoàn toàn bản dịch cũ `16-12-2026` bằng **`Baldur's Gate 3 Việt hóa VNT93 _ v4.1.1.7631656.26`** (đại tu văn phong toàn bộ `232.878` chuỗi + `1.484` dòng giới tính, tinh chỉnh chọn lọc `2.390` câu hội thoại/thơ ca, chuẩn hóa xưng hô NPC trẻ em, rà soát ngữ dụng `889` câu thoại trọng điểm và sửa `16` lỗi từ đồng âm giao diện/phím bấm).
  - Nạp đồng bộ toàn bộ dữ liệu `.26` vào sẵn `data\studio.sqlite`, tái lập chỉ mục tìm kiếm toàn văn FTS5 và đồng bộ `data\exports\bg3_viethoa.bg3vh`.
  - Cập nhật đường dẫn nhận diện mặc định trong backend & giao diện sang `Baldur's Gate 3 Việt hóa VNT93 _ v4.1.1.7631656.26`, đồng thời phát hành kèm gói **Patch nâng cấp gọn (~40 MB)** cho người dùng `v1.1`.
- **v1.1 (23-12-2026) — Python 3.12 Portable chạy ngay 1 cú nhấp trên mọi máy Windows:**
  - Tích hợp sẵn môi trường **Python 3.12.9 Portable (`runtime\python\`)** chạy độc lập không cần cài Python hay Node.js, tự gỡ chặn bảo mật `Zone.Identifier`, nâng cấp `.bat`/`.vbs`/`run_server.py`, tự làm sạch đường dẫn máy cũ trong `studio.sqlite`, hiển thị ảnh chân dung từ bộ nhớ đệm không cần cài game gốc, và hướng dẫn rõ khi thiếu `.NET 8.0 Runtime`.
- **v1.0 (16-12-2026) — Phát hành lần đầu:**
  - Ra mắt trọn bộ 7 không gian làm việc (Tổng quan & Trích xuất, Cây Hội Thoại, Bản Đồ 2D 6 chương, Bảng 233K Chuỗi FTS5, Từ Điển `thuvien.json`, Nhập Diff & Xuất `.bg3vh`/`.pak`/`.xml`/`.loca`, Trợ Lý AI).

</details>

---

## 4. Lưu ý an toàn & bảo mật

- Thư mục game gốc (*Baldur's Gate 3*) và thư mục bản Việt hóa phát hành **không bao giờ bị ghi đè** bởi ứng dụng.
- Mọi tệp xuất ra đều nằm gọn trong `data\exports\`.
- **API Key AI** chỉ lưu cục bộ trên máy tại `data\ai_settings.local.json` (hoặc tệp `.env`, đã chặn trong `.gitignore`) và **tuyệt đối không được đóng gói** vào bất kỳ tệp xuất hay gói chia sẻ cộng đồng nào.
- Tài liệu hướng dẫn bản rút gọn cũng có sẵn trong tệp [README_VI.md](README_VI.md).
