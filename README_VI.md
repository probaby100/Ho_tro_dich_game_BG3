# BG3 Việt Hóa Studio — Ứng dụng Dịch thuật Cộng đồng Baldur's Gate 3

Ứng dụng cục bộ gọn nhẹ (**Python FastAPI + React/TypeScript + SQLite WAL/FTS5 + LSLib `Divine.exe`**) giúp cộng đồng dịch thuật **Baldur's Gate 3** sang tiếng Việt trực quan như đang chơi game thực thụ — **100% chỉ đọc (Read-Only)** với thư mục game gốc.

## 1. Cách khởi chạy nhanh (1 cú nhấp — Chạy được ngay trên mọi máy Windows 10/11 64-bit)
- Chạy **`Start_BG3_VietHoa_Studio.bat`** (hoặc **`Start_BG3_VietHoa_Studio_Silent.vbs`** để ẩn cửa sổ dòng lệnh).
- Ứng dụng ưu tiên sử dụng môi trường **Python 3.12 Portable** tích hợp sẵn trong `runtime\python\` (**không cần cài Python, không cần Node.js**).
- Nếu mang sang máy mới mà chưa có `runtime\python\`, file `Start_BG3_VietHoa_Studio.bat` sẽ **tự động tải và cài đặt Python 3.12 Portable** + thư viện (`requirements.txt`) trong 1 lần chạy đầu tiên (cần kết nối mạng ~30–90 giây, không cần quyền Admin).
- Ứng dụng tự khởi động máy chủ cục bộ tại `http://127.0.0.1:8765`, chờ sẵn sàng rồi mở cửa sổ giao diện (Edge/Chrome App Mode hoặc trình duyệt mặc định).
- **Lưu ý khi chia sẻ cho người khác:** Không cần nén kèm `.venv\` hay `frontend\node_modules\` (giao diện đã build sẵn trong `backend\static\`). Chỉ cần cài thêm **.NET 8.0 Runtime (x64)** nếu muốn bấm *Trích xuất lại từ thư mục game BG3 gốc* (`Divine.exe`); toàn bộ thao tác dịch, tra cứu, bản đồ 2D, AI và xuất `.bg3vh`/`.xml`/`.loca`/`.pak` đều chạy bình thường mà không cần .NET 8.

## 2. Các không gian làm việc chính
1. **Tổng quan & Trích xuất:** Trỏ tới `Baldur's Gate 3\Data` (mặc định `D:\Baldur's Gate 3\Data`) và thư mục Việt hóa hiện có (`e:\Việt hóa\3 Baldur's Gate 3`) ở chế độ **chỉ đọc**. Đọc chọn lọc LSPK v18 (`.pak`) cực nhanh, giải nén `.lsj`/`.lsf`/`.loca`/`.dds` vào `data/` và lập chỉ mục SQLite.
2. **Cây Hội Thoại (Visual Dialog Flow):** Mô phỏng trực tiếp như chơi game: hiển thị chân dung nhân vật, tên/chủng tộc/giới tính `Speaker → Listener`, `Synopsis`, `HowToTrigger`, `Emotion`, bấm chọn trực tiếp **A, B, C, D**, bấm **Lùi lại (Back)** hoặc breadcrumb lịch sử, xem **Approval (+/-)**, **CheckFlags / SetFlags**, **Hệ quả hành động** và chuyển sang **Sơ đồ nhánh (DAG)**. Hỗ trợ song song **Bản 100**, **Bản 50** và **8 biến thể giới tính**.
3. **Bản Đồ 2D (Interactive 2D Story Explorer):** 6 bản đồ lớn từ Chương 1 đến Chương 3 (`TUT_Avernus_C`, `WLD_Main_A`, `UND_Underdark`, `CRE_Main_A`, `SCL_Main_A`, `CTY_Main_A`) gắn tọa độ thế giới `(x, z)` thực. Phóng to/thu nhỏ, bấm di chuyển avatar **A → B → C**, xem điểm chạm trán (NPC, quái vật, bẫy, phục kích, sự kiện ẩn), thử ngã rẽ hành động, **giả lập đổ xúc xắc D20** kèm tỉ lệ thành công/thất bại và mở thẳng cây hội thoại tương ứng.
4. **Bảng 233K Chuỗi:** Tìm kiếm toàn văn **FTS5** siêu tốc trong toàn bộ `232.878` dòng (hỗ trợ lọc theo Chương, loại, `TranslatedString` vs `TranslatedFSString`, Handle `h...`) và mở trực tiếp vào cây hội thoại.
5. **Từ Điển & Sửa Lô (`thuvien.json`):** Đồng bộ hai chiều với tệp `thuvien.json` (tương thích 100% `BG3_Glossary_ThuVienChuan.json`). Tự động tô sáng thuật ngữ trong câu tiếng Anh gốc, gợi ý khi gõ, cảnh báo từ cũ cần tránh, và **Tìm & Thay thế hàng loạt** có màn hình **Xem trước (Preview)** + **Hoàn tác (Undo)**.
6. **Nhập Diff & Xuất RAM / `.pak`:**
   - Nhập `.xml`, `.loca`, `.pak`, `.bg3vh`, `.json`, `.bg3proj.zip` để so sánh 3 cột (**Tiếng Anh gốc | Bản dịch hiện tại | Bản dịch mới nhập**) với tô màu diff từng từ và gộp từng dòng hoặc hàng loạt.
   - Xuất không ghi đè game gốc:
     - **`bg3_viethoa.bg3vh`** (gói RAM `BG3VH v1`, Murmur3-128 + CRC32 — chép vào `bin\BG3VietHoa\` và bấm **`F11`** tải nóng ngay trong game).
     - **Mod `.pak` chuẩn LSPK v18** (kèm `Mods/<TenMod>/meta.lsx` + `Localization/English/english.loca`).
     - **File Larian `.xml` / `.loca` chuẩn** (giữ nguyên `contentuid`, `version`, UTF-8 NFC, escape `<LSTag>`).
     - **Gói `.bg3proj.zip`** (chia sẻ bản dịch + `thuvien.json` cho cộng đồng).
7. **Trợ Lý AI (OpenAI-compatible / Vilao AI / DeepSeek):**
   - Quản lý nhiều **Profile kết nối AI** với preset sẵn: **Vilao AI** (`https://api.vilao.ai/v1`), **OpenAI**, **DeepSeek**, hoặc **Custom Base URL** (hỗ trợ mọi cổng trung gian chuẩn OpenAI `/v1/chat/completions`).
   - Hỗ trợ **Tải danh sách Model** (`GET /models`) hoặc nhập tay tên model, kèm nút **Kiểm tra kết nối (Test)**.
   - **Gợi ý dịch theo ngữ cảnh** ngay trong **Cây Hội Thoại** (từng câu hoặc cả cụm nhánh đang mở) và **Bảng 233K Chuỗi**: tự đính kèm `Speaker → Listener` (tên, giới tính, chủng tộc), `Synopsis`, `Emotion`, 2–3 câu liền trước/sau, ép buộc thuật ngữ từ `thuvien.json`, kiểm tra bảo toàn thẻ `<LSTag>`, `[1]`, `%s`, hiển thị ở khung gợi ý riêng **không ghi đè bản dịch người** với nhãn phân biệt **`Gợi ý AI (Chờ duyệt)`** và **`Người dịch đã duyệt`**.
   - **Dịch gợi ý hàng loạt (Batch):** Lọc theo nhân vật, Chương, bản đồ, nhóm/file, tùy chỉnh số luồng song song (`1–16`), **Tạm dừng / Tiếp tục từ checkpoint SQLite**, tùy chỉnh **System Prompt** văn phong (mặc định Dark Fantasy phương Tây tự nhiên, không kiếm hiệp Hán-Việt) và **Thống kê Token** (`prompt_tokens`, `completion_tokens`, tổng theo phiên & tích lũy).

## 3. Lưu ý an toàn
- Thư mục game gốc (`D:\Baldur's Gate 3`) và thư mục phát hành (`e:\Việt hóa\3 Baldur's Gate 3`) **không bao giờ bị ghi đè** bởi ứng dụng.
- Mọi tệp xuất ra đều nằm trong `data\exports\`.
- **API Key AI** chỉ lưu cục bộ trên máy tại `data\ai_settings.local.json` (hoặc đọc từ tệp `.env`, đã chặn trong `.gitignore`) và **tuyệt đối không được đóng gói** vào bất kỳ tệp xuất hay gói chia sẻ cộng đồng nào.
