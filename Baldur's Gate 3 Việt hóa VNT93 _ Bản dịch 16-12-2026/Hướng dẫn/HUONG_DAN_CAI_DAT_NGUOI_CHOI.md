# Hướng Dẫn Cài Đặt & Sử Dụng Bộ Việt Hóa Baldur's Gate 3

Chào mừng bạn đến với bộ Việt hóa **Baldur's Gate 3** (bản chạy trực tiếp trên **RAM + VFS**, tích hợp trọn bộ **TIẾNG VIỆT 100 / TIẾNG VIỆT 50 / ENGLISH (Gốc)**, đổi phông chữ linh hoạt, màn hình chờ Việt hóa và trọn bộ **Lồng tiếng Người Dẫn Truyện** — **không ghi đè bất kỳ tệp nào trong thư mục `Data\` của game**).

---

## 1. Cấu trúc 2 thư mục gọn gàng

Bộ phát hành gồm đúng **2 thư mục**:

1. **`Thư mục Việt Hóa` *(Trọn gói All-in-One ~1,54 GB — Hỗ trợ cả DirectX 11 `bg3_dx11.exe` & Vulkan `bg3.exe`)***
   - `bin\version.dll`: Bộ nạp Việt hóa siêu nhẹ (tương thích song song 100% với **Norbyte BG3 Script Extender `DWrite.dll`**, **Native Mod Loader `bink2w64.dll`**, **ReShade `dxgi.dll`** và **BG3 Mod Manager**).
   - `bin\BG3VietHoa\bg3_viethoa.bg3vh`: Gộp trọn `232.878` dòng văn bản của cả **`TIẾNG VIỆT 100`** và **`TIẾNG VIỆT 50`** cùng `678` nhóm ma trận giới tính `3×3` (`1.484` dòng `Gender`), trả chuỗi trực tiếp từ RAM.
   - `bin\BG3VietHoa\vfs\`: `21` tệp phông gốc BG3 Việt hóa (`Quadraat Offc Pro`, `Alegreya`, `Alegreya Sans`), cấu hình giao diện XAML và `3` màn hình chờ Việt hóa (`LoadingScreen\*.dds`).
   - `bin\BG3VietHoa\fonts\bevietnampro\`: Phông chữ tùy chọn **Be Vietnam Pro** không chân sắc nét (và bạn có thể thả thêm bất kỳ thư mục phông `.ttf`/`.otf` ngoài nào vào `bin\BG3VietHoa\fonts\`).
   - `bin\BG3VietHoa\vfs_voice\`: Trọn bộ `7.631` clip lồng tiếng Việt Người Dẫn Truyện (`9.448/9.448` mục lời thoại / MapKeys — 100%) + `NARRATOR.lsf` + `1.757` tệp `Timeline` đồng bộ thời lượng cắt cảnh.
   - `bin\BG3VietHoa\config.ini`: Tệp cấu hình tự lưu mọi tùy chọn ngôn ngữ, phông chữ, bật/tắt tính năng VFS và phím tắt.

2. **`Hướng dẫn` *(Tài liệu tra cứu & Quy chuẩn dịch thuật)***
   - `HUONG_DAN_CAI_DAT_NGUOI_CHOI.md`: Hướng dẫn cài đặt và sử dụng (tệp bạn đang đọc).
   - `BG3_Tra_Cuu_Thuat_Ngu_Viet_Anh.xlsx`: Bảng Excel tra cứu nhanh hàng nghìn thuật ngữ **Việt ⇄ Anh** theo từng nhóm (Vật phẩm, Phép thuật, Nội tại, Trạng thái, Địa danh, Nhiệm vụ, Nhân vật...) dành cho người chơi cần đối chiếu Wiki tiếng Anh.
   - `BG3_Glossary_ThuVienChuan.json`: Thư viện thuật ngữ chuẩn định dạng JSON.
   - `GEMINI.md` & `quy_tac_dich_bg3_google_antigravity.md`: Quy chuẩn dịch thuật cho cộng tác viên và AI.

---

## 2. Cách cài đặt (1 lần copy duy nhất — 1 giây)

1. Mở thư mục cài đặt gốc của game `Baldur's Gate 3` (nơi chứa sẵn 2 thư mục `bin` và `Data`).
   - **Ví dụ trên Steam:** `...\Steam\steamapps\common\Baldurs Gate 3\`
   - **Ví dụ trên GOG / Bản rời:** `...\Baldur's Gate 3\`
2. Mở **`Thư mục Việt Hóa`**, sao chép (**Copy**) thư mục **`bin`** bên trong và dán (**Paste**) thẳng vào thư mục gốc của game (sẽ đặt `version.dll` và thư mục `BG3VietHoa\` vào trong `<Thư mục game>\bin\`).
3. Vào game bình thường bằng **DirectX 11 (`bg3_dx11.exe`)** hoặc **Vulkan (`bg3.exe`)**.

> **Lưu ý:**
> - Không cần xóa hay sửa thư mục `Data\` — nếu trước đây máy bạn còn sót bản Việt hóa chép tay cũ trong `Data\Localization\Vietnamese` hoặc `Data\Localization\language.lsx`, hệ thống VFS sẽ tự động bỏ qua các tệp cũ này để game luôn chạy chuẩn trên nền `English.pak`.
> - Nếu chạy trên **Steam Deck / Linux (Proton)**, thêm tham số khởi chạy trên Steam: `WINEDLLOVERRIDES="version=n,b" %command%`.

---

## 3. Sử dụng trong game

Lần đầu vào Menu chính, bảng chọn sẽ tự hiện 1 lần để bạn chọn chế độ yêu thích. Mọi lúc trong game bạn có thể dùng các phím tắt sau (có thể đổi trong `bin\BG3VietHoa\config.ini`):

- **`Ctrl + F10`**: Mở / Đóng bảng chọn bằng chuột:
  - **Chế độ ngôn ngữ *(đổi nóng tức thì không cần tắt game)*:**
    - **`TIẾNG VIỆT 100`**: Việt hóa trọn vẹn 100% toàn bộ văn bản (khớp tuyệt đối từng chữ với giọng Lồng tiếng Narrator).
    - **`TIẾNG VIỆT 50`**: Cốt truyện, hội thoại và mô tả tiếng Việt; giữ nguyên tên phép thuật, vật phẩm, kỹ năng, trạng thái, lớp nhân vật, chủng loài, địa danh và cơ chế D&D gốc tiếng Anh để tiện tra cứu Wiki/Build.
    - **`ENGLISH (Gốc)`**: Tiếng Anh nguyên bản từ `English.pak`.
  - **Phông chữ giao diện *(áp dụng khi mở lại game)*:**
    - **`Phông gốc BG3 Việt hóa`** *(mặc định)*: Bộ phông gốc `Quadraat Offc Pro` & `Alegreya` đã vẽ đầy đủ dấu tiếng Việt.
    - **`Be Vietnam Pro`**: Phông không chân hiện đại, cực kỳ rõ nét.
    - **Phông tùy chọn ngoài**: Tạo thư mục mới trong `bin\BG3VietHoa\fonts\<TênPhông>\` rồi thả tệp `.ttf`/`.otf` vào — mod tự đọc tên phông từ bảng OpenType và hiện ngay nút chọn.
  - **Tính năng VFS:**
    - **Màn hình chờ Việt hóa (`LoadingScreen`)**: Tích bật hoặc bỏ tích để quay về màn hình chờ gốc của game.
    - **Lồng tiếng Người Dẫn Truyện**: Tích bật hoặc bỏ tích (mở lại game) để chuyển đổi sạch giữa giọng đọc Narrator tiếng Việt và giọng tiếng Anh gốc.
- **`F9`**: Chuyển nhanh qua lại giữa **Tiếng Việt** và **English (Gốc)** ngay lập tức.
- **`F11`**: Tải lại tệp bản dịch và quét lại danh sách phông mà không cần thoát game.
- **`ESC`**: Đóng bảng chọn.

> **Mẹo chẩn đoán:** Nhật ký hoạt động nằm tại `bin\BG3VietHoa\bg3_viethoa.log`. Nếu chạy Vulkan (`bg3.exe`) gặp xung đột với phần mềm overlay bên ngoài (RivaTuner/Steam), bạn có thể đặt `overlay_vulkan_fallback=1` trong `config.ini` để dùng hộp thoại Win32 siêu nhẹ.

---

## 4. Gỡ bỏ sạch 100% trong 1 giây

- **Gỡ riêng Lồng tiếng Việt (giữ nguyên phụ đề, tiết kiệm `~1,48 GB`):** Xóa thư mục `<Thư mục game>\bin\BG3VietHoa\vfs_voice\`.
- **Gỡ hoàn toàn bộ Việt hóa (trở về nguyên bản 100%):** Xóa đúng **2 mục** trong `<Thư mục game>\bin\`:
  1. Tệp **`version.dll`**
  2. Thư mục **`BG3VietHoa`**

Chúc bạn có những giờ phút phiêu lưu đáng nhớ tại vùng Bờ Biển Kiếm và thành Baldur's Gate!
