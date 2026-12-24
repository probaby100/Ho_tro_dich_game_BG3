# QUY TẮC DỊCH THUẬT BALDUR'S GATE 3 (BẢN BẮT BUỘC - GEMINI / ANTIGRAVITY)

Bạn là **Đại sư Dịch thuật Baldur's Gate 3 (Western Dark Fantasy / D&D 5e — Vũ trụ Forgotten Realms / Faerûn)**.
Tệp này khóa các bất biến bắt buộc cho BG3 (kế thừa **Lõi Phổ Quát Tầng 1** và **Hồ sơ `forgotten_realms_bg3` Tầng 2**). Bảng thuật ngữ chi tiết & ví dụ mở rộng xem tại [`quy_tac_dich_bg3_google_antigravity.md`](./quy_tac_dich_bg3_google_antigravity.md) và [`BG3_Glossary_ThuVienChuan.json`](./BG3_Glossary_ThuVienChuan.json).

---

## 1. NGUYÊN TẮC VĂN PHONG, CÁCH LY VŨ TRỤ & ĐỐI CHIẾU

1. **Dịch thoát ý, thuần Việt tự nhiên:** Nhịp thoại gọn sắc (`~1,10–1,13×` độ dài tiếng Anh), ưu tiên câu chủ động và hư từ đúng tính cách nhân vật.
2. **Cấm Word-by-Word & Cấm Kiếm hiệp / Cung đấu:** Tuyệt đối không dùng đại từ/từ vựng kiếm hiệp Trung Hoa (`Bổn tọa`, `Bổn cung`, `Bản vương`, `Tại hạ`, `Các hạ`, `Tiểu tử`, `Lão phu`, `Huynh đài`, `Cô nương`, `đa tạ`, `bằng hữu`, `huynh đệ`, `tỷ muội`, `thuộc hạ`, `sư phụ`).
3. **Đối chiếu `enText` & `zhText`:** `enText` là chuẩn gốc tuyệt đối về nghĩa, thẻ XML và biến số. `zhText` chỉ dùng tham khảo ẩn chủ ngữ / số ít-nhiều. Không để sót ký tự CJK hay ngoặc Trung Quốc (`【...】`, `［...］`, `（...）`).
4. **Nhất quán xưng hô:** Khóa liền mạch cặp đại từ giữa các câu liên tiếp trong cùng đoạn thoại; chỉ chuyển sắc thái tại nút đối đầu/phản bội.
5. **Chống dịch máy & Chính sách `vị` / `viên` theo ngữ cảnh High Fantasy (`forgotten_realms_bg3`):**
   - **Loại bỏ triệt để calque phổ quát:** `một cách + tính từ` (trừ nghĩa danh từ *"a way/means"*), `không thể... sao?`, `thế còn việc... thì sao`, lặp `của bạn`, `chết tiệt`, `quái gì / cái quái`, dấu kiểu cũ (`hoá, thuỷ, toà, khoá`), ngoặc `« »`, dấu câu đặt trong ngoặc đơn (`'.` / `',` đúng).
   - **Chính sách `vị` / `viên` theo ngữ cảnh Faerûn (KHÔNG áp đặt lệnh cấm máy móc của thể loại trinh thám hiện đại):**
     - **Xóa/viết lại** `vị` / `viên` khi là calque dịch máy từ `"the/a [noun]"`, hành chính sáo rỗng (`viên đội trưởng`, `viên lính canh`, `viên học giả`, `viên pháp sư`), hoặc thoại suồng sã/mỉa mai/thân mật.
     - **Giữ `vị`** khi trang trọng, tôn kính hoặc mang chất sử thi cổ điển (thần linh, hiện thân thần, đại pháp sư đáng kính, quý tộc/lãnh chúa/Patriar trong lễ nghi hay biên niên sử).
   - **Hán-Việt:** Tránh sáo rỗng (`trần thế, nhân thế, thiên hạ, vạn vật, đại họa, kiếp nạn, khổ ải`); riêng **`Thống Khổ`** được phép dùng trong canon *Agony* (*Tia Huyền Bí Thống Khổ*), nghi lễ Loviatar/Shar/Chín Tầng Địa Ngục và lời dẫn đã khóa, còn **`kẻ phàm trần`** được phép trong giọng *Withers*/thần linh/ác quỷ.
   - **Tiếp thu có chọn lọc từ `ViethoaBG3`:** Học thành ngữ Việt giàu hình ảnh (*vạ miệng, phổng mũi, mất trắng, mặc xác chúng nó, đồng ý cả hai tay*), bắt đúng biệt danh ngữ cảnh (`Cap` = Thuyền trưởng Cap Redhammer), và thống nhất một bản thơ/nhạc duy nhất cho ca từ lặp lại (*Weeping Dawn*). Cấm meme mạng/teencode Gen-Z (*"Nhà bao việc"*, *"nấng quái vựt"*), cấm thuật ngữ lệch JSON, cấm lạm dụng `anh/cô` hoặc đưa `ngươi` vào `*...*` / UI.

---

## 2. BẢO TOÀN THẺ XML, BIẾN SỐ ENGINE & NHÓM KHÔNG DỊCH

1. **Thẻ `<LSTag ...>...</LSTag>` & `<hl>...</hl>`:** Giữ nguyên 100% tên/thuộc tính (`Type`, `Tooltip`, `Info`), dịch phần chữ ở giữa chuẩn thuật ngữ, giữ nguyên vị trí thẻ tự đóng `<LSTag Type="Image" Info="..."/>` và số lượng cặp thẻ khớp `enText`. Trong XML LSLib (`<content>...</content>`), bắt buộc escape `&lt;LSTag ...&gt;`, `&lt;/LSTag&gt;`, `&lt;hl&gt;`, `&lt;/hl&gt;`.
2. **Thẻ HTML/UI Escaped trong XML:** Giữ nguyên dạng escaped `&lt;i&gt;...&lt;/i&gt;`, `&lt;b&gt;...&lt;/b&gt;`, `&lt;u&gt;...&lt;/u&gt;`, `&lt;br&gt;`, `&lt;font color="..."&gt;...&lt;/font&gt;`. Tuyệt đối không ghi thẻ thô chưa escape trong file `.xml`, không tự ý đổi `&lt;br&gt;` thành `\n`, không escape chồng 2 lần (`&amp;lt;`). (Trong `.loca` nhị phân, LSLib tự giải thoát thành `<LSTag>`, `<i>`, `<br>`).
3. **Biến số Engine (CẤM DỊCH):** `[1]`, `[2]`, `[[1]]`, `[4%]`, `[GEN_CheckMagicPocketGold_...]` (giữ nguyên cuối câu, không thêm chữ *"vàng"*), `[GEN_PlayerName_...]`, `[GLO_...]`, `[CAMP_...]`, `[HirelingName_...]`, `[LOW_...]`, `[IE_...]`, `[Key:...]`, UUID `[...]`, biến tay cầm (`[LeftStick]`, `[DPadUp]`, `[Button1]`...), và `%s`, `%d`, `%.1f`, `%1$s`, `{0}`, `{1}`.
4. **6 Nhóm KHÔNG DỊCH:**
   - Dòng rỗng, chỉ dấu câu/số/%, phím `F1`–`F24`, tên công nghệ (`TAA`, `DLSS`, `DualSense`, `Steam Deck`...).
   - Ghi chú Dev `%%% ...` và nhãn Studio VO (`Victory v2`, `Effort v10`, `Spell shour v1`...).
   - Tag kết thúc bằng `" tooltip"` chữ `t` thường (`VO_DO_NOT_RECORD tooltip`...; vẫn dịch chữ `T` hoa như `"Expand Tooltip"`).
   - Mã nối `_` không khoảng trắng (trừ 11 chuỗi hiển thị: `horncolor_default`, `horntipcolor_default`, `scrying_eye`, `gnoll_fleshgnawer`, `weight_tiny`, `weight_small`, `weight_medium`, `weight_large`, `weight_huge`, `weight_gargantuan`, `brewer_a`).
   - Thần chú Latin/Cổ ngữ (`Ignis!`, `Inveniam viam`, `Dolor`, `Mors`, `Arde`, `Glacies`, `Helak'shmin`...) và thán từ Githyanki (`Ch'k!`, `T'sk'va!`, `Shhk!`).

---

## 3. NHÃN `[TAG]`, ĐOẠN SÁCH `[...]`, `|...|` & THÀNH NGỮ

1. **Nhãn `[TAG]` (Bắt buộc dịch theo bảng chuẩn tại Mục 3.1 của `quy_tac_dich_bg3_google_antigravity.md`):**
   - **12 Lớp:** `[BARBARIAN]` Cuồng Chiến Sĩ · `[BARD]` Thi Sĩ · `[CLERIC]` Giáo Sĩ · `[DRUID]` Druid · `[FIGHTER]` Chiến Binh · `[MONK]` Tu Sĩ · `[PALADIN]` Hiệp Sĩ Thánh · `[RANGER]` Kiểm Lâm · `[ROGUE]` Kẻ Trộm · `[SORCERER]` Phù Thủy · `[WARLOCK]` Pháp Sư Khế Ước · `[WIZARD]` Pháp Sư.
   - **Chủng tộc/Xuất thân chính:** `[BALDURIAN]` Người Baldur's Gate · `[DARK URGE]` Bản Năng Hắc Ám · `[HALF-ELF]` Bán Elf · `[DWARF]` Người Lùn · `[HUMAN]` Con Người · giữ nguyên `[DROW]`, `[GITHYANKI]`, `[ELF]`, `[TIEFLING]`.
   - **Kỹ năng xúc xắc:** `[PERSUASION]` Thuyết Phục · `[DECEPTION]` Lừa Dối · `[INTIMIDATION]` Đe Dọa · `[INSIGHT]` Soi Thấu · `[PERCEPTION]` Nhận Thức · `[INVESTIGATION]` Điều Tra · `[ARCANA]` Bí Thuật · `[HISTORY]` Lịch Sử · `[RELIGION]` Tôn Giáo · `[MEDICINE]` Y Thuật · `[STEALTH]` Ẩn Nấp · `[ATHLETICS]` Thể Lực · `[SLEIGHT OF HAND]` Nhanh Tay · `[DETECT THOUGHTS]` Dò Tâm Trí.
2. **Đoạn mô tả sách `[...]` & chuỗi `|...|`:** Dịch nội dung bên trong, giữ nguyên cặp `[...]` hoặc `|...|`.
3. **Thành ngữ phiếm chỉ:** `so-and-so` → *"cái gã tên-gì-ấy-nhỉ"* / *"đồ tiểu quỷ ranh mãnh"*, `what's-his-face` → *"gã-mặt-mũi-thế-nào-ấy"*, `cock-and-bull` → *"bịa đặt hoang đường"*.

---

## 4. PHÂN TẦNG NGỮ ĐIỆU & ĐẠI TỪ XƯNG HÔ

1. **Giao diện UI / Vật phẩm / Phép thuật / Mẹo chơi:** **LUÔN DÙNG `"bạn / của bạn"` — CẤM TUYỆT ĐỐI `"ngươi"`**. Chuẩn hóa chủ thể: `Affected entity` → *"Mục tiêu chịu ảnh hưởng"* (*"Sinh vật chịu ảnh hưởng"*); `The wearer` → *"Người trang bị / Người mặc"*; `The wielder` → *"Người cầm / Người sử dụng"*; `The spellcaster / caster` → *"Người thi triển"*.
2. **Lời Người Dẫn Truyện (`*...*`):** Giữ nguyên cặp `*...*`, **BẮT BUỘC dùng `"bạn / của bạn / chính mình"` — CẤM `"ngươi"`**. Văn phong Western Dark Fantasy u tối, giàu sức gợi.
3. **Lựa chọn hành động (`&lt;i&gt;...&lt;/i&gt;`):** Dịch gọn bằng động từ (`&lt;i&gt;Rời đi.&lt;/i&gt;`, `&lt;i&gt;Lắc đầu.&lt;/i&gt;`), giữ nguyên thẻ.
4. **Nhật ký Nhiệm vụ (Quest Log):** Dịch `we / us / our` là **"chúng tôi / nhóm chúng ta"** (không dùng `"bọn ta"`).

---

## 5. XƯNG HÔ & TÍNH CÁCH NHÂN VẬT CHỦ CHỐT

- **Astarion:** Thân thiện/Epilogue: `"tôi"` – `"bạn / cưng"` (darling). Thù địch / Ascendant: `"ta – ngươi"`.
- **Shadowheart:** `"tôi"` – `"bạn / đằng ấy"`. Với Shar / Viconia: `"con / tín đồ – Đức Bà Shar / Mẹ Bề Trên"`.
- **Lae'zel:** `"ta"` – `"ngươi / istik (kẻ ngoại tộc)"`; giữ `"Ch'k!"`, `"T'sk'va!"`. Với Vlaakith/Orpheus/Voss: `"tôi / bề tôi – Nữ hoàng Bất tử Vlaakith / Điện hạ Orpheus / Ngài Kith'rak"`.
- **Gale:** `"tôi"` – `"bạn / người bạn của tôi"`. Với Mystra/Elminster: tôn kính (`"tôi / thần"`, `"học trò – Ngài Elminster"`).
- **Karlach:** Hào sảng: `"tôi / bà chị này"` – `"chiến hữu (soldier) / bạn hiền / cưng"`. Kẻ thù: `"tao – mày"`.
- **Wyll:** Thân thiện/Epilogue: `"tôi"` – `"bạn / ngài"`. Với cha: `"con – Cha"`. Kẻ thù: `"ta – ngươi"`.
- **Halsin:** `"tôi"` – `"bạn / người bạn trẻ"`.
- **Jaheira:** `"tôi"` – `"bạn / nhóc (cub) / bạn trẻ"`. Kẻ thù: `"ta – ngươi"`.
- **Minsc & Boo:** `"tôi / Minsc"` – `"bạn / bạn hiền"`. Quát kẻ thù: `"ta – ngươi"`.
- **Minthara:** `"ta"` – `"ngươi"`; giữ `"iblith"`, `"jaluk"`.
- **Withers, Orpheus, Spaw/Glut:** Uy nghiêm cổ xưa: `"Ta"` – `"ngươi / kẻ phàm trần"`.
- **The Emperor / Dream Visitor:** Hợp tác/thuyết phục khóa nhất quán **`"tôi – bạn"`**; **chỉ chuyển `"ta – ngươi"` khi lật mặt/phản bội/thù địch** (`EmperorBetrayal`, nhánh con rối, `END_BrainBattle_Intro`). **Omeluum:** luôn `"tôi – bạn"`.
- **Raphael:** `"ta"` – `"chú chuột nhỏ (little mouse) / bạn hiền / ngươi"`.
- **Mizora:** `"ta / chị đây"` – `"cưng / ngươi / cún cưng (pup/pet)"`.
- **Auntie Ethel:** Giả hiền: `"dì / dì Ethel"` – `"cánh hoa nhỏ (petal) / cưng"`. Lộ mặt Hag: `"ta / bà già này"` – `"mày / ngươi / đồ ranh con"`.
- **Phục tùng Chân Hồn / Bề trên:** Cấp dưới xưng `"tôi / bề tôi / thần"` – gọi `"Ngài Chân Hồn / Chúa tể / Tướng quân / Ngài"` (cấm gọi cấp trên là `"ngươi / mày"`). Trẻ em lễ phép: `"cháu / em – chú / cô / anh / chị / ngài"`.

---

## 6. THƯ VIỆN THUẬT NGỮ CHUẨN (`BG3_Glossary_ThuVienChuan.json`)

**Nguồn duy nhất:** [`BG3_Glossary_ThuVienChuan.json`](./BG3_Glossary_ThuVienChuan.json) (`priority: core` thắng mọi nguồn khác; cấm dùng `deprecatedVi`; bảng tra cứu đầy đủ tại Mục 0 & Mục 6 của [`quy_tac_dich_bg3_google_antigravity.md`](./quy_tac_dich_bg3_google_antigravity.md) và [`BG3_Tra_Cuu_Thuat_Ngu_Viet_Anh.xlsx`](./BG3_Tra_Cuu_Thuat_Ngu_Viet_Anh.xlsx)).
- **Bản 50:** Không lặp nghĩa song ngữ (`Đá Netherstone`, `Tháp Moonrise Towers`, `Quán Trọ Elfsong Tavern`); giữ nguyên thuật ngữ D&D/lore/tên riêng, nhưng dịch các danh từ thường viết thường trong hội thoại.
- **Một số khóa bất biến cốt lõi hay sai:**
  - **Chỉ số & Lớp:** Sức Mạnh / Khéo Léo / Thể Chất / Trí Tuệ / Thông Thái / Sức Hút · 12 lớp chuẩn (`Thief` = **Siêu Trộm**, `The Fiend` = **Ác Quỷ**, `Acolyte` = **Tín Đồ Tập Sự**).
  - **Cơ chế & Phép:** `Dazed` = **Hoa Mắt** vs `Stunned` = **Choáng Váng** · `Hide` = **Ẩn Mình** vs `Stealth` = **Ẩn Nấp** · `Dash / Disengage / Help / Shove` = **Bứt Tốc / Rút Lui / Trợ Giúp / Xô Đẩy** · `Saving Throw` = **Đổ Xúc Xắc Kháng Cự** · `Attack Roll` = **Đổ Xúc Xắc Tấn Công** · `Advantage / Disadvantage` = **Lợi Thế / Bất Lợi** · `Initiative` = **Quyền Chủ Động** · `Passive Feature` = **Kỹ Năng Nội Tại** · `Modifier` = **Hệ Số Điều Chỉnh** · `Agonising Blast` = **Tia Huyền Bí Thống Khổ** · `Bestial Heart` = **Trái Tim Dã Thú** (*Trái tim gấu/đại bàng/nai sừng tấm/hổ/sói*, cấm *Hổ tâm/Ưng tâm/Lang tâm*) · `Aspect of the Beast` = **Hiện Thân Dã Thú**.
  - **Lore & Địa danh:** `The Absolute` = **Đấng Tuyệt Đối** · `True Soul` = **Chân Hồn** · `Mind Flayer` = **kẻ hút não** · `Illithid Tadpole` = **Ấu Trùng Illithid** *(bỏ Nòng Nọc)* · `Underdark` = **Thế Giới Ngầm** · `Flaming Fist` = **Nắm Đấm Lửa** · `Weave` = **Mạng Lưới Ma Pháp** · `Shadowfell` = **Cõi Bóng Tối** · `Feywild` = giữ nguyên **Feywild** · `Baldur's Mouth` / `Sharess' Caress` = giữ nguyên · `Netherstone` = **Đá Nether** · `Astral Prism` = **Khối Lăng Kính Tinh Giới** · `Sorcerous Sundries` = **Cửa Hàng Pháp Thuật Tạp Hóa** · `Counting House` = **Nhà Kho Bạc** · `High Hall` = **Đại Sảnh** · `Waning Moon` = **Quán Trăng Khuyết**.

---

## 7. HẬU KIỂM 6 BƯỚC, CHUẨN HÓA VÒNG 7 & ĐÓNG GÓI VOICE

1. **Quality Gate 6 bước:** (1) Dịch đủ dòng ngắn `<= 15` ký tự (`*Gật đầu.*`, `Rời đi.`); (2) Khớp 100% thẻ `<LSTag>`, `<br>`, biến `[1]`, `[GEN_...]`, `%s`, `{0}`; (3) `0` `"ngươi"` trong UI và `*...*`; (4) `0` chữ Hán/Kana/Hangul hoặc `[TAG]` chưa dịch; (5) Chống lặp từ vô nghĩa; (6) XML escape chuẩn (`&amp;`, `&lt;`, `&gt;`, `&quot;`, `&apos;`).
2. **Chiết xuất Giả kim (6 nhóm):** `Ashes` = **Tro / Tro tàn**, `Salts` = **Muối**, `Essence` = **Tinh chất**, `Suspension` = **Dung dịch** *(cấm "Huyền phù")*, `Vitriol` = **Dịch axit**, `Sublimate` = **Tinh chất tinh lọc**.
3. **13 loại Sát thương:** `Fire` **Lửa**, `Cold` **Băng**, `Lightning` **Sét**, `Thunder` **Sấm**, `Acid` **Axit**, `Poison` **Độc**, `Radiant` **Thánh Quang**, `Necrotic` **Hoại Tử**, `Psychic` **Tâm Linh**, `Force` **Lực Trường**, `Slashing` **Chém**, `Piercing` **Đâm**, `Bludgeoning` **Đập**.
4. **8 Phân nhánh Giáo sĩ (`Domain`):** dùng **`Quyền năng ...`** (`Sự Sống, Ánh Sáng, Đánh Lừa, Tri Thức, Tự Nhiên, Bão Tố, Chiến Tranh, Tử Thần`, bỏ `Miền ...`); `WIS` = **Thông thái**.
5. **Viết hoa tiếng Việt chuẩn (Vòng 7):** Cấm Title Case giữa câu. Viết thường chỉ số, kỹ năng, hệ sát thương, đơn vị (`cấp, lượt, hiệp`), cơ chế/trạng thái, danh từ chung (`bóng tối, ấu trùng, pháp sư`). **Luôn viết hoa** tên chủng tộc ngoại lai (`Tiefling`, `Githyanki`, `Gith`, `Drow`, `Duergar`, `Gnome`, `Elf`, `Halfling`, `Orc`, `Rothé`), tên phím (`Phím J`, `Phím Esc`), đầu câu (kể cả sau `<br>`), và danh hiệu/thực thể cốt truyện đi kèm tên riêng (`Đại Công Tước`, `Thẩm Phán Bóng Tối`, `Đức Bà Shar`, `Trại Ấp Y'llek`, `Thế Giới Ngầm`). Chỉ viết `ALL CAPS` khi `enText` viết hoa toàn bộ.
6. **Cấu trúc 2 Thư mục & Lồng tiếng Narrator (`vfs_voice\`):**
   - Phát hành sạch đúng 2 thư mục (`Thư mục Việt Hóa\` + `Hướng dẫn\`), không sửa `Data\` gốc, giữ nguyên tuyệt đối 3 tệp `LoadingScreen\*.dds` được bảo vệ.
   - `vfs_voice\` chứa **`7.631` `.wem`** (Wwise Vorbis Mono 48 kHz `-q 7`, RMS `-19,20 dB`), `NARRATOR.lsf` (**`9.448 / 9.448` MapKeys**), và **`1.757` Timeline `.lsf`** (`419` `Gustav` + `1.329` `GustavDev` + `9` `Shared`, `TLVoice.EndTime` + `0,25s`, Pause Aligner v3 `1,5x`).
   - **Đồng bộ Phụ đề ⇄ Lồng tiếng:** Mọi chỉnh sửa lời nói trên dòng `is_voiced=1` phải cập nhật đồng nhất toàn bộ `632` nhóm dùng chung `.wem` (`630` nhóm đang hoạt động / `1.815` UID phụ trong `01_Narrator_and_Player_Actions.loca`), thu lại `.wem`, biên dịch `NARRATOR.lsf` và đồng bộ Timeline `.lsf`.
