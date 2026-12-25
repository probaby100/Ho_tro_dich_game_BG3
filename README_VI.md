# BG3 Việt Hóa Studio — Ứng dụng Dịch thuật Cộng đồng Baldur's Gate 3 (v1.3)

Ứng dụng cục bộ gọn nhẹ (**Python FastAPI + React/TypeScript + Three.js 3D + SQLite WAL/FTS5 + LSLib `Divine.exe` + `ww2ogg`**) giúp cộng đồng dịch thuật **Baldur's Gate 3** sang tiếng Việt trực quan như đang chơi game thực thụ — **100% chỉ đọc (Read-Only)** với thư mục game gốc.

## 1. Cách khởi chạy nhanh (1 cú nhấp — Chạy được ngay trên mọi máy Windows 10/11 64-bit)
- Chạy **`Start_BG3_VietHoa_Studio.bat`** (hoặc **`Start_BG3_VietHoa_Studio_Silent.vbs`** để ẩn cửa sổ dòng lệnh).
- Ứng dụng ưu tiên sử dụng môi trường **Python 3.12 Portable** tích hợp sẵn trong `runtime\python\` (**không cần cài Python, không cần Node.js**).
- Nếu mang sang máy mới mà chưa có `runtime\python\`, file `Start_BG3_VietHoa_Studio.bat` sẽ **tự động tải và cài đặt Python 3.12 Portable** + thư viện (`requirements.txt`) trong 1 lần chạy đầu tiên (cần kết nối mạng ~30–90 giây, không cần quyền Admin).
- Ứng dụng tự khởi động máy chủ cục bộ tại `http://127.0.0.1:8765`, chờ sẵn sàng rồi mở cửa sổ giao diện (Edge/Chrome App Mode hoặc trình duyệt mặc định).
- **Tính năng giọng lồng tiếng thực:** Tự động đọc chỉ-đọc `Voice.pak` và giải mã bằng `tools\ww2ogg\` khi máy có cài game gốc BG3; nếu không cài game, tính năng loa tự ẩn êm và mọi chức năng khác hoạt động bình thường.
- **Lưu ý khi chia sẻ cho người khác:** Không cần nén kèm `.venv\` hay `frontend\node_modules\` (giao diện đã build sẵn trong `backend\static\`). Chỉ cần cài thêm **.NET 8.0 Runtime (x64)** nếu muốn bấm *Trích xuất lại từ thư mục game BG3 gốc* (`Divine.exe`).

## 2. Các không gian làm việc chính
1. **Tổng quan & Trích xuất:** Trỏ tới `Baldur's Gate 3\Data` và thư mục Việt hóa hiện có (`Baldur's Gate 3 Việt hóa VNT93 _ v4.1.1.7631656.26`) ở chế độ **chỉ đọc**. Đọc chọn lọc LSPK v18 (`.pak`) và VirtualTexture (`.gts/.gtp`), giải nén `.lsj`/`.lsf`/`.loca`/`.dds` vào `data/` và lập chỉ mục SQLite.
2. **Bản Đồ 2D & Đấu Trường 3D (Interactive 2D/3D Story Explorer):** 7 bản đồ thực tế từ Chương 1 đến Chương 3 + **Trại Dã Ngoại (`CAMP_Main_A`)** gắn tọa độ `(x, z)` chuẩn 1:1. Hỗ trợ chế độ 3D Three.js dẫn đường A*, gom cụm ghim, nhập vai **8 Origin** & **3 giới tính (`M/F/X`)**, chọn đội hình đồng đội với **6 bậc Thiện cảm**, trò chuyện & sửa dịch ngay trong khung hội thoại phong cách trong game, **tung xúc xắc D20 3D**, **nghe lồng tiếng gốc**, **10 Đêm Nghỉ Dài Trại Dã Ngoại (`450+` hội thoại)**, **138 cuốn Sách/Nhật ký/Thư tín/Phiến đá Illithid** và **Tán chuyện Đồng đội dọc đường (`PB_*`)**.
3. **Cây Hội Thoại (Visual Dialog Flow):** Mô phỏng trực tiếp như chơi game với `295` ảnh chân dung tích hợp sẵn, tên/chủng tộc/giới tính `Speaker → Listener`, `Synopsis`, `HowToTrigger`, `Emotion`, bấm chọn trực tiếp **A, B, C, D**, **Lùi lại (Back)**, **Approval (+/-)**, **CheckFlags / SetFlags**, **Hệ quả hành động** và **Sơ đồ nhánh (DAG)**. Hỗ trợ song song **Bản 100**, **Bản 50** và **8 biến thể giới tính**.
4. **Bảng 233K Chuỗi:** Tìm kiếm toàn văn **FTS5** siêu tốc trong toàn bộ `232.878` dòng (lọc theo Chương, loại, `TranslatedString` vs `TranslatedFSString`, Handle `h...`) và mở trực tiếp vào cây hội thoại.
5. **Từ Điển & Sửa Lô (`thuvien.json`):** Đồng bộ hai chiều với tệp `thuvien.json` (`8.295` thuật ngữ, tương thích 100% `BG3_Glossary_ThuVienChuan.json`), tự tô sáng thuật ngữ, cảnh báo từ cũ và **Tìm & Thay thế hàng loạt** có **Xem trước (Preview)** + **Hoàn tác (Undo)**.
6. **Nhập Diff & Xuất gói ngôn ngữ / `.pak`:**
   - Nhập `.xml`, `.loca`, `.pak`, `.bg3vh`, `.json`, `.bg3proj.zip` để so sánh 3 cột (**Tiếng Anh gốc | Bản dịch hiện tại | Bản dịch mới nhập**) và gộp từng dòng hoặc hàng loạt.
   - Xuất không ghi đè game gốc:
     - **`bg3_viethoa.bg3vh`** (gói ngôn ngữ `BG3VH v1`, Murmur3-128 + CRC32 — chép vào `bin\BG3VietHoa\` và bấm **`F11`** nạp trực tiếp ngay trong game).
     - **Mod `.pak` chuẩn LSPK v18** (kèm `Mods/<TenMod>/meta.lsx` + `Localization/English/english.loca`).
     - **File Larian `.xml` / `.loca` chuẩn** (giữ nguyên `contentuid`, `version`, UTF-8 NFC, escape `<LSTag>`).
     - **Gói `.bg3proj.zip`** (chia sẻ bản dịch + `thuvien.json` cho cộng đồng).
7. **Trợ Lý AI (OpenAI-compatible / Vilao AI / DeepSeek):**
   - Quản lý nhiều **Profile kết nối AI** với preset **Vilao AI**, **OpenAI**, **DeepSeek**, hoặc **Custom Base URL**, hỗ trợ tải danh sách model và kiểm tra kết nối.
   - **Gợi ý dịch theo ngữ cảnh** và **Dịch hàng loạt (Batch)** từ checkpoint SQLite, bảo toàn thẻ `<LSTag>`, `[1]`, `%s` và hiển thị ở khung gợi ý riêng không ghi đè bản dịch người.

## 3. Lưu ý an toàn
- Thư mục game gốc (*Baldur's Gate 3*) và thư mục bản Việt hóa phát hành **không bao giờ bị ghi đè** bởi ứng dụng.
- Mọi tệp xuất ra đều nằm trong `data\exports\`.
- **API Key AI** chỉ lưu cục bộ trên máy tại `data\ai_settings.local.json` (hoặc tệp `.env`, đã chặn trong `.gitignore`) và **tuyệt đối không được đóng gói** vào bất kỳ tệp xuất hay gói chia sẻ cộng đồng nào.
