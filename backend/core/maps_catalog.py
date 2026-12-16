import json
import math
import re
import sqlite3
from pathlib import Path

from backend.config import MAPS_DIR
from backend.core.map_context_vi import (
    DIALOG_SYNOPSIS_VI,
    ENCOUNTER_TITLE_VI_OVERRIDES,
)


def _gender_label_vi(g: str | None) -> str:
    gl = (g or "").strip().lower()
    if gl == "male":
        return "Nam"
    if gl == "female":
        return "Nữ"
    return "Trung tính"

# 6 major playable BG3 regions matching real Larian (x, z) world coordinates
REGION_MAPS = [
    {
        "map_key": "TUT_Avernus_C",
        "act": "Act 1",
        "display_name_vi": "Tàu Chiến Hạm Nautiloid (Mở đầu — Avernus)",
        "display_name_en": "The Nautiloid (Prologue — Avernus)",
        "image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -120.0,
        "world_max_x": 140.0,
        "world_min_z": -380.0,
        "world_max_z": 120.0,
        "img_width": 1920,
        "img_height": 1080,
        "subregions": [
            {"id": "TUT_Start", "name_vi": "Buồng Kén Cấy Ấu Trùng", "x": 10, "z": -300, "r": 55, "color": "#5b2a4a"},
            {"id": "TUT_Brain", "name_vi": "Đài Mổ — Kẻ Nuốt Trí Tuệ (Us)", "x": 20, "z": -190, "r": 50, "color": "#6f3353"},
            {"id": "TUT_Deck", "name_vi": "Boong Ngoại — Gặp Lae'zel", "x": -15, "z": -80, "r": 55, "color": "#7b3d28"},
            {"id": "TUT_Pod", "name_vi": "Khoang Giam Shadowheart", "x": 45, "z": -20, "r": 48, "color": "#3d3363"},
            {"id": "TUT_Helm", "name_vi": "Buồng Lái — Zhalk & Bộ Điều Khiển", "x": 5, "z": 70, "r": 60, "color": "#942b2b"},
        ],
        "routes": [
            [[10, -300], [20, -190], [-15, -80], [45, -20], [5, 70]],
        ],
    },
    {
        "map_key": "WLD_Main_A",
        "act": "Act 1",
        "display_name_vi": "Bờ Biển Hoang Tàn, Rừng Ngọc Lục Bảo & Trại Goblin",
        "display_name_en": "Wilderness — Ravaged Beach, Emerald Grove & Goblin Camp",
        "image_url": "/assets/maps/BG3_Worldmap_A.png",
        "world_min_x": -620.0,
        "world_max_x": 380.0,
        "world_min_z": 120.0,
        "world_max_z": 720.0,
        "img_width": 2048,
        "img_height": 1024,
        "subregions": [
            {"id": "WLD_Beach", "name_vi": "Bờ Biển Hoang Tàn", "x": 250, "z": 250, "r": 80, "color": "#3c6e71"},
            {"id": "WLD_Chapel", "name_vi": "Tàn Tích Đổ Nát (Withers)", "x": 280, "z": 360, "r": 70, "color": "#6d5f4b"},
            {"id": "WLD_Grove", "name_vi": "Rừng Ngọc Lục Bảo", "x": 210, "z": 490, "r": 90, "color": "#2f6b47"},
            {"id": "WLD_Village", "name_vi": "Làng Bị Tàn Phá", "x": 20, "z": 400, "r": 80, "color": "#69553b"},
            {"id": "WLD_Swamp", "name_vi": "Đầm Lầy Đầy Nắng (Dì Ethel)", "x": -110, "z": 220, "r": 85, "color": "#4f6234"},
            {"id": "WLD_Risen", "name_vi": "Con Đường Cao (Waukeen's Rest)", "x": -60, "z": 580, "r": 95, "color": "#875c2f"},
            {"id": "WLD_Goblin", "name_vi": "Trại Goblin & Đền Thánh Vỡ Nát", "x": -290, "z": 430, "r": 105, "color": "#7f2d2d"},
        ],
        "routes": [
            [[250, 250], [210, 320], [160, 360], [210, 440], [210, 490]],
            [[210, 320], [280, 360]],
            [[210, 440], [20, 400], [-290, 430]],
            [[20, 400], [-60, 580], [-290, 430]],
            [[20, 400], [-110, 220]],
        ],
    },
    {
        "map_key": "UND_Underdark",
        "act": "Act 1b",
        "display_name_vi": "Thế Giới Ngầm & Lò Rèn Grymforge",
        "display_name_en": "The Underdark & Grymforge",
        "image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -750.0,
        "world_max_x": 300.0,
        "world_min_z": -500.0,
        "world_max_z": 480.0,
        "img_width": 1920,
        "img_height": 1080,
        "subregions": [
            {"id": "UND_Selune", "name_vi": "Tiền Đồn Selûne", "x": 140, "z": -240, "r": 90, "color": "#34507a"},
            {"id": "UND_Myconid", "name_vi": "Lãnh Địa Nấm Myconid", "x": 80, "z": -60, "r": 105, "color": "#4f3a82"},
            {"id": "UND_Beach", "name_vi": "Bến Tàu Hoang Tàn (Duergar)", "x": -10, "z": -190, "r": 80, "color": "#5d3f4a"},
            {"id": "UND_Tower", "name_vi": "Tháp Huyền Bí (Lenore)", "x": -35, "z": -310, "r": 75, "color": "#2f5f73"},
            {"id": "UND_Grymforge", "name_vi": "Pháo Đài Grymforge & Lò Rèn Adamantine", "x": -590, "z": 310, "r": 140, "color": "#8f3b24"},
        ],
        "routes": [
            [[140, -240], [-10, -190], [80, -60]],
            [[140, -240], [-35, -310]],
            [[-10, -190], [-590, 310]],
        ],
    },
    {
        "map_key": "CRE_Main_A",
        "act": "Act 1b",
        "display_name_vi": "Đèo Núi, Tu Viện Rosymorn & Trại Ấp Y'llek",
        "display_name_en": "Mountain Pass — Rosymorn Monastery & Crèche Y'llek",
        "image_url": "/assets/maps/BG3_Worldmap_A.png",
        "world_min_x": -180.0,
        "world_max_x": 280.0,
        "world_min_z": -240.0,
        "world_max_z": 220.0,
        "img_width": 2048,
        "img_height": 1024,
        "subregions": [
            {"id": "CRE_Trail", "name_vi": "Đường Mòn Trielta & Bà Esther", "x": -40, "z": -130, "r": 65, "color": "#7d6435"},
            {"id": "CRE_Monastery", "name_vi": "Tu Viện Rosymorn", "x": 85, "z": 45, "r": 75, "color": "#9a7432"},
            {"id": "CRE_Creche", "name_vi": "Trại Ấp Githyanki Y'llek", "x": 140, "z": 120, "r": 80, "color": "#7f352e"},
        ],
        "routes": [
            [[-40, -130], [85, 45], [140, 120]],
        ],
    },
    {
        "map_key": "SCL_Main_A",
        "act": "Act 2",
        "display_name_vi": "Vùng Đất Bị Nguyền Rủa Bởi Bóng Tối (Chương 2)",
        "display_name_en": "Shadow-Cursed Lands",
        "image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -450.0,
        "world_max_x": 180.0,
        "world_min_z": -260.0,
        "world_max_z": 360.0,
        "img_width": 1920,
        "img_height": 1080,
        "subregions": [
            {"id": "SCL_LastLight", "name_vi": "Quán Trọ Ánh Đèn Cuối (Jaheira)", "x": -65, "z": 150, "r": 75, "color": "#3d6b7d"},
            {"id": "SCL_Ambush", "name_vi": "Đoàn Hộ Tống Kar'niss (Phục kích)", "x": -35, "z": 10, "r": 65, "color": "#6f4d35"},
            {"id": "SCL_Reithwin", "name_vi": "Thị Trấn Reithwin (Nhà Thorm)", "x": -185, "z": -15, "r": 90, "color": "#453a54"},
            {"id": "SCL_Gauntlet", "name_vi": "Lăng Mộ Lớn & Thử Thách của Shar", "x": -240, "z": 160, "r": 85, "color": "#4f2c68"},
            {"id": "SCL_Moonrise", "name_vi": "Tháp Trăng Mọc (Ketheric Thorm)", "x": -160, "z": -165, "r": 95, "color": "#6d2945"},
        ],
        "routes": [
            [[-65, 150], [-35, 10], [-185, -15], [-160, -165]],
            [[-65, 150], [-240, 160], [-185, -15]],
        ],
    },
    {
        "map_key": "CTY_Main_A",
        "act": "Act 3",
        "display_name_vi": "Rivington, Pháo Đài Wyrm & Hạ Thành Baldur's Gate",
        "display_name_en": "Rivington, Wyrm's Crossing & Lower City",
        "image_url": "/assets/maps/BG3_Worldmap_A.png",
        "world_min_x": -320.0,
        "world_max_x": 360.0,
        "world_min_z": -240.0,
        "world_max_z": 320.0,
        "img_width": 2048,
        "img_height": 1024,
        "subregions": [
            {"id": "BGO_Rivington", "name_vi": "Rivington & Rạp Xiếc Tận Thế", "x": 15, "z": -145, "r": 80, "color": "#7a5e34"},
            {"id": "BGO_Wyrm", "name_vi": "Cầu Wyrm & Pháo Đài Đá Wyrm (Gortash)", "x": -20, "z": 45, "r": 80, "color": "#8b3636"},
            {"id": "CTY_Elfsong", "name_vi": "Quán Rượu Tiếng Hát Tiên (Đông Hạ Thành)", "x": 115, "z": 120, "r": 75, "color": "#6b4c32"},
            {"id": "CTY_Sundries", "name_vi": "Cửa Hàng Pháp Khí & Quảng Trường", "x": -10, "z": 150, "r": 85, "color": "#35537a"},
            {"id": "CTY_Bhaal", "name_vi": "Đền Thờ Bhaal (Orin) & Cung Điện Cazador", "x": -190, "z": 165, "r": 95, "color": "#6f1d28"},
        ],
        "routes": [
            [[15, -145], [-20, 45], [115, 120], [-10, 150], [-190, 165]],
        ],
    },
]

# Rich curated encounters with Action Forks & real BG3 DC checks; automatically linked to exact canonical dialogs & portraits
CURATED_ENCOUNTERS = [
    {
        "encounter_id": "enc_tut_us",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Cứu hoặc tiêu diệt Us (Kẻ Nuốt Trí Tuệ)",
        "title_en": "Us — Intellect Devourer on the Operating Chair",
        "encounter_type": "npc",
        "world_x": 20.0,
        "world_z": -190.0,
        "summary_vi": "Trên đài mổ, một bộ não sống van xin bạn giải thoát khỏi hộp sọ người chết. Quyết định ở đây ảnh hưởng trực tiếp tới việc Us theo nhóm ở Nautiloid và gặp lại ở Chương 2.",
        "dialog_patterns": ["TUT_Lab_TrappedDevourer"],
        "speaker_hint": "Us",
        "speaker_internal": "Intellect_Devourer_024",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Giải thoát khéo léo (Kiểm tra Y thuật / Khéo léo)", "check_label": "Medicine / Dexterity DC 10", "skill": "Medicine", "ability": "Wisdom", "dc": 10, "win": "Giải phóng Us nguyên vẹn, gia nhập đội hình tạm thời.", "lose": "Phạm sai lầm làm Us kích động và lao vào tấn công.", "dialog_patterns": ["TUT_Lab_TrappedDevourer"]},
            {"id": "secret", "kind": "secret", "label": "Làm suy yếu bộ não trước khi rút ra", "check_label": "Sleight of Hand / Dexterity DC 10", "skill": "SleightOfHand", "ability": "Dexterity", "dc": 10, "win": "Us yếu hơn nhưng ngoan ngoãn khi về cuối Chương 2.", "lose": "Hộp sọ vỡ nát, Us chết tại chỗ.", "dialog_patterns": ["TUT_Lab_TrappedDevourer"]},
            {"id": "follower", "kind": "parley", "label": "Trò chuyện với Us sau khi giải thoát", "check_label": "Hội thoại đồng hành", "skill": None, "ability": None, "dc": None, "win": "Us kết nối tâm trí và đi theo bạn rời Nautiloid.", "lose": "—", "dialog_patterns": ["TUT_Lab_DevourerFollower"]},
        ],
    },
    {
        "encounter_id": "enc_tut_laezel",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Chạm trán Lae'zel trên boong tàu",
        "title_en": "Lae'zel — Githyanki Warrior Ambush",
        "encounter_type": "npc",
        "world_x": -15.0,
        "world_z": -80.0,
        "summary_vi": "Lae'zel nhảy xuống kề kiếm vào cổ bạn vì tưởng bạn là nô lệ của Kẻ Nuốt Trí Tuệ. Liên kết ấu trùng Illithid khiến cả hai buộc phải hợp tác tiến về buồng lái.",
        "dialog_patterns": ["TUT_LowerDeck_AfterImpFight"],
        "speaker_hint": "Lae'zel",
        "speaker_internal": "S_Player_Laezel",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Hòa giải & liên minh tiến tới buồng lái", "check_label": "Hội thoại cốt truyện", "skill": None, "ability": None, "dc": None, "win": "Lae'zel gia nhập nhóm (xưng hô ta–ngươi / istik).", "lose": "—", "dialog_patterns": ["TUT_LowerDeck_AfterImpFight"]},
            {"id": "combat", "kind": "combat", "label": "Phản kháng / tấn công Lae'zel", "check_label": "Giao tranh ngay lập tức", "skill": None, "ability": None, "dc": None, "win": "Đánh bại Lae'zel (mất đồng đội ở Nautiloid).", "lose": "Bị chém gục trên boong.", "dialog_patterns": ["TUT_LowerDeck_AfterImpFight"]},
        ],
    },
    {
        "encounter_id": "enc_tut_shadowheart",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Giải cứu Shadowheart khỏi kén giam",
        "title_en": "Shadowheart — Mind Flayer Pod",
        "encounter_type": "npc",
        "world_x": 45.0,
        "world_z": -20.0,
        "summary_vi": "Shadowheart bị nhốt trong kén kính, ôm chặt Khối Lăng Kính Tinh Giới. Bạn có thể đọc cổ ngữ Illithid để mở khóa hoặc tìm Cổ Ngữ Bí Ẩn ở phòng bên cạnh.",
        "dialog_patterns": ["TUT_TransformChamber_ShadowheartFreed", "TUT_TransformChamber_PodGirl"],
        "speaker_hint": "Shadowheart",
        "speaker_internal": "S_Player_ShadowHeart",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Cảm nhận kết nối Illithid mở khóa kén", "check_label": "Wisdom (Illithid) DC 2", "skill": None, "ability": "Wisdom", "dc": 2, "win": "Shadowheart được giải thoát & tăng thiện cảm (+5).", "lose": "Kén vẫn khóa, phải tìm Cổ Ngữ Bí Ẩn.", "dialog_patterns": ["TUT_TransformChamber_PodGirl", "TUT_TransformChamber_PodLock"]},
            {"id": "freed", "kind": "parley", "label": "Trò chuyện & mời Shadowheart đồng hành sau khi mở kén", "check_label": "Hội thoại đồng hành", "skill": None, "ability": None, "dc": None, "win": "Shadowheart gia nhập đội tiến tới buồng lái.", "lose": "—", "dialog_patterns": ["TUT_TransformChamber_ShadowheartFreed"]},
        ],
    },
    {
        "encounter_id": "enc_wld_astarion",
        "map_key": "WLD_Main_A",
        "title_vi": "Astarion phục kích gần xác tàu",
        "title_en": "Astarion — Ravaged Beach Ambush",
        "encounter_type": "ambush",
        "world_x": 165.0,
        "world_z": 295.0,
        "summary_vi": "Astarion vờ cầu cứu bạn bắt 'con lợn rừng' trong bụi rậm rồi bất ngờ kề dao găm vào cổ bạn. Điểm chốt xưng hô cực kỳ quan trọng của Astarion!",
        "dialog_patterns": ["Astarion_Recruitment"],
        "speaker_hint": "Astarion",
        "speaker_internal": "S_Player_Astarion",
        "approaches": [
            {"id": "ambush", "kind": "ambush", "label": "Phát hiện cú đâm lén (Kiểm tra bị động)", "check_label": "Perception Passive DC 12", "skill": "Perception", "ability": "Wisdom", "dc": 12, "win": "Né được cú kề dao, lật thế chủ động (Astarion ấn tượng).", "lose": "Bị Astarion quật ngã và dí dao vào cổ."},
            {"id": "parley", "kind": "parley", "label": "Lật người húc đầu hoặc thuyết phục bình tĩnh", "check_label": "Athletics DC 10 / Persuasion DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Thoát khỏi dao găm & chiêu mộ Astarion vào nhóm.", "lose": "Astarion cười khẩy trước khi ấu trùng kết nối cả hai."},
            {"id": "combat", "kind": "combat", "label": "Rút vũ khí đánh nhau", "check_label": "Giao tranh thù địch", "skill": None, "ability": None, "dc": None, "win": "Chuyển Astarion sang nhánh thoại thù địch.", "lose": "Thất bại trước Astarion."},
        ],
    },
    {
        "encounter_id": "enc_wld_gale",
        "map_key": "WLD_Main_A",
        "title_vi": "Cổng Cổ Ngữ Bất Ổn — Kéo Gale ra ngoài",
        "title_en": "Gale — Roadside Cliffs Ancient Sigil",
        "encounter_type": "secret_event",
        "world_x": 215.0,
        "world_z": 325.0,
        "summary_vi": "Một cổ ngữ phát sáng kỳ dị bên vách đá. Một bàn tay thò ra cầu cứu — chính là Đại Pháp sư Gale xứ Waterdeep.",
        "dialog_patterns": ["Gale_Recruitment2"],
        "speaker_hint": "Gale",
        "speaker_internal": "S_Player_Gale",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Dùng sức kéo mạnh Gale ra khỏi cổng", "check_label": "Strength DC 7", "skill": "Athletics", "ability": "Strength", "dc": 7, "win": "Gale thoát hiểm an toàn, mở nhánh thoại chào hỏi dí dỏm.", "lose": "Vấp ngã, cần thử lại lần hai hoặc dùng phép thuật."},
            {"id": "secret", "kind": "secret", "label": "Ổn định dòng ma pháp bằng kiến thức Huyền bí", "check_label": "Arcana DC 5", "skill": "Arcana", "ability": "Intelligence", "dc": 5, "win": "Gale khen ngợi trí tuệ của bạn (+Approval).", "lose": "Dòng năng lượng giật ngược."},
        ],
    },
    {
        "encounter_id": "enc_wld_withers",
        "map_key": "WLD_Main_A",
        "title_vi": "Withers trong Hầm Mộ Đổ Nát",
        "title_en": "Withers — Dank Crypt Sarcophagus",
        "encounter_type": "secret_event",
        "world_x": 285.0,
        "world_z": 355.0,
        "summary_vi": "Sau khi vượt qua bẫy lửa và đám bộ xương trong hầm mộ cổ, bạn đánh thức Withers với câu hỏi triết học nổi tiếng: 'Giá trị của một sinh mệnh phàm trần là gì?'",
        "dialog_patterns": ["CHA_Crypt_Jergal"],
        "speaker_hint": "Withers",
        "speaker_internal": "S_GLO_JergalAvatar",
        "approaches": [
            {"id": "trap", "kind": "trap", "label": "Phát hiện & vô hiệu hóa bẫy dầu/lửa hầm mộ", "check_label": "Perception DC 10 / Sleight of Hand DC 10", "skill": "Perception", "ability": "Wisdom", "dc": 10, "win": "Vô hiệu hóa lỗ phun dầu an toàn.", "lose": "Cả căn phòng bùng cháy sau khi mở quan tài."},
            {"id": "parley", "kind": "parley", "label": "Đối đáp triết học với Withers", "check_label": "Hội thoại T4 (Ta–ngươi)", "skill": None, "ability": None, "dc": None, "win": "Withers đồng ý về trại dã ngoại của bạn.", "lose": "—"},
        ],
    },
    {
        "encounter_id": "enc_wld_grove_gate",
        "map_key": "WLD_Main_A",
        "title_vi": "Cổng Rừng Ngọc Lục Bảo — Trận đánh Goblin",
        "title_en": "Emerald Grove Gate — Aradin vs Zevlor",
        "encounter_type": "monster",
        "world_x": 205.0,
        "world_z": 430.0,
        "summary_vi": "Nhóm Aradin bị đám Goblin truy đuổi tới sát cổng Rừng Ngọc Lục Bảo. Wyll xuất hiện đầy hào nhoáng, tiếp nối là màn tranh cãi nảy lửa giữa Zevlor và Aradin.",
        "dialog_patterns": ["DEN_RaidingParty_Confrontation", "DEN_TieflingLeader_DenIntro"],
        "speaker_hint": "Zevlor",
        "speaker_internal": "S_DEN_TieflingLeader",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Can ngăn Aradin và Zevlor ngay sau trận đánh cổng", "check_label": "Persuasion / Intimidation DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Tránh ẩu đả đổ máu, giữ nguyên thiện cảm đôi bên.", "lose": "Aradin đấm gục Zevlor (hoặc ngược lại).", "dialog_patterns": ["DEN_RaidingParty_Confrontation"]},
            {"id": "combat", "kind": "combat", "label": "Nói chuyện với Zevlor về tình cảnh người tị nạn", "check_label": "Hội thoại sau trận đánh", "skill": None, "ability": None, "dc": None, "win": "Cứu cổng thành công, Zevlor kể về xung đột với hội Druid.", "lose": "Thất bại trước binh đoàn Goblin.", "dialog_patterns": ["DEN_TieflingLeader_DenIntro"]},
        ],
    },
    {
        "encounter_id": "enc_wld_kagha",
        "map_key": "WLD_Main_A",
        "title_vi": "Kagha xét xử cô bé Arabella",
        "title_en": "Kagha & Arabella — Inner Sanctum",
        "encounter_type": "npc",
        "world_x": 225.0,
        "world_z": 525.0,
        "summary_vi": "Kagha ra lệnh cho con rắn độc Teela đe dọa cô bé Tiefling Arabella vì tội trộm Tượng Thần Silvanus. Một trong những phân cảnh có nhiều nhánh rẽ & Approval nhất Chương 1.",
        "dialog_patterns": ["DEN_ShadowDruid_SnakesCourt"],
        "speaker_hint": "Kagha",
        "speaker_internal": "S_DEN_DruidLeader",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Thuyết phục Kagha tha cho Arabella", "check_label": "Persuasion DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Arabella sống sót, Gale/Wyll/Shadowheart tăng thiện cảm.", "lose": "Con rắn lao tới cắn chết Arabella!", "dialog_patterns": ["DEN_ShadowDruid_SnakesCourt"]},
            {"id": "secret", "kind": "secret", "label": "Nhận diện tín hiệu con rắn / Nói chuyện loài vật", "check_label": "Nature DC 10 / Animal Handling DC 10", "skill": "Nature", "ability": "Intelligence", "dc": 10, "win": "Làm dịu con rắn Teela, mở nhánh cứu Arabella.", "lose": "Con rắn nổi giận.", "dialog_patterns": ["DEN_ShadowDruid_SnakesCourt"]},
            {"id": "combat", "kind": "combat", "label": "Vạch trần âm mưu Shadow Druid / đối chất Kagha", "check_label": "Kích hoạt đối chất nội bộ Druid", "skill": None, "ability": None, "dc": None, "win": "Lật tẩy Kagha hoặc thuyết phục bà ta quay đầu.", "lose": "Bị nhóm Shadow Druid bao vây.", "dialog_patterns": ["DEN_ShadowDruid_Denouncing", "DEN_ShadowDruid_Leader"]},
        ],
    },
    {
        "encounter_id": "enc_wld_nettie",
        "map_key": "WLD_Main_A",
        "title_vi": "Nettie & Nhánh Gai Độc Wyvern",
        "title_en": "Nettie — Emerald Grove Enclave Library",
        "encounter_type": "npc",
        "world_x": 200.0,
        "world_z": 540.0,
        "summary_vi": "Nữ học trò Nettie của Trưởng lão Halsin đưa bạn vào phòng thí nghiệm kín để kiểm tra ấu trùng Illithid và bí mật chuẩn bị nhánh gai độc phòng khi bạn biến đổi.",
        "dialog_patterns": ["DEN_Apprentice_Cyanide"],
        "speaker_hint": "Nettie",
        "speaker_internal": "S_DEN_Apprentice",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Thề uống thuốc độc nếu bắt đầu biến đổi", "check_label": "Persuasion DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Nettie tin tưởng trao lọ độc Wyvern và chỉ hướng cứu Halsin.", "lose": "Nettie cảnh giác cao độ, khó hợp tác."},
            {"id": "combat", "kind": "combat", "label": "Từ chối thề & cướp thuốc giải", "check_label": "Giao tranh trong phòng kín", "skill": None, "ability": None, "dc": None, "win": "Hạ gục Nettie để lấy vòng mở cửa đá và ghi chép.", "lose": "Trúng độc Wyvern trong phòng kín."},
        ],
    },
    {
        "encounter_id": "enc_wld_village_ambush",
        "map_key": "WLD_Main_A",
        "title_vi": "Bẫy phục kích Goblin tại Làng Bị Tàn Phá",
        "title_en": "Blighted Village — Goblin Rooftop Ambush",
        "encounter_type": "ambush",
        "world_x": 40.0,
        "world_z": 395.0,
        "summary_vi": "Đám Goblin ẩn nấp trên mái nhà đổ nát chờ phục kích lữ khách. Có thể dùng Dấu Ấn Kẻ Tuyệt Đối, hóa trang Drow hoặc lẻn qua tường vỡ.",
        "dialog_patterns": ["FOR_GoblinAmbush"],
        "speaker_hint": "Goblin",
        "speaker_internal": "S_FOR_Ambush_Goblins_Caster_01",
        "approaches": [
            {"id": "ambush", "kind": "ambush", "label": "Phát hiện cung thủ trên mái nhà", "check_label": "Perception Passive DC 12", "skill": "Perception", "ability": "Wisdom", "dc": 12, "win": "Không bị trạng thái Bất Ngờ (Surprised).", "lose": "Rơi thẳng vào ổ phục kích."},
            {"id": "parley", "kind": "parley", "label": "Dùng quyền uy Illithid ra lệnh rút lui", "check_label": "Illithid Wisdom DC 2 / Persuasion DC 15", "skill": "Persuasion", "ability": "Charisma", "dc": 15, "win": "Đám Goblin cúi đầu cho đi tự do trong làng.", "lose": "Nổ ra giao tranh trên phố."},
            {"id": "stealth", "kind": "stealth", "label": "Lẻn vòng qua sườn dốc phía đông", "check_label": "Stealth DC 12", "skill": "Stealth", "ability": "Dexterity", "dc": 12, "win": "Vào làng an toàn, giành lợi thế độ cao.", "lose": "Bị phát hiện giữa đường."},
        ],
    },
    {
        "encounter_id": "enc_wld_ethel",
        "map_key": "WLD_Main_A",
        "title_vi": "Dì Ethel & Hai anh em Mayrina",
        "title_en": "Auntie Ethel & Brothers — Sunlit Wetlands",
        "encounter_type": "npc",
        "world_x": -85.0,
        "world_z": 310.0,
        "summary_vi": "Dì Ethel giả làm bà lão hiền lành bị Johl và Demir chất vấn về em gái Mayrina. Ẩn sau màn sương đầm lầy là một mụ Phù Thủy Xanh đầy mưu mô.",
        "dialog_patterns": ["HAG_HagAmbush_Confrontation"],
        "speaker_hint": "Auntie Ethel",
        "speaker_internal": "S_HAG_Hag",
        "approaches": [
            {"id": "secret", "kind": "secret", "label": "Nhìn thấu ảo ảnh đầm lầy", "check_label": "Investigation DC 20", "skill": "Investigation", "ability": "Intelligence", "dc": 20, "win": "Phá vỡ ảo ảnh, lộ nguyên hình Đầm Lầy Thối Rữa.", "lose": "Vẫn thấy khung cảnh đồng cỏ đầy nắng giả tạo.", "dialog_patterns": ["HAG_ForestIllusion_Illusioncheck"]},
            {"id": "parley", "kind": "parley", "label": "Chất vấn Dì Ethel / Hòa giải với Johl & Demir", "check_label": "Insight / Persuasion DC 10", "skill": "Insight", "ability": "Wisdom", "dc": 10, "win": "Mở nhánh vạch trần lời nói dối về Mayrina.", "lose": "Hai anh em lao sâu vào đầm lầy nguy hiểm.", "dialog_patterns": ["HAG_HagAmbush_Confrontation"]},
            {"id": "teahouse", "kind": "parley", "label": "Đối chất Dì Ethel & cứu Mayrina trong Quán Trà", "check_label": "Intimidation / Persuasion DC 20", "skill": "Persuasion", "ability": "Charisma", "dc": 20, "win": "Ép Dì Ethel lộ nguyên hình hoặc mặc cả cứu Mayrina.", "lose": "Dì Ethel kéo Mayrina xuống hang ngầm.", "dialog_patterns": ["HAG_Hagspawn_StartScene"]},
        ],
    },
    {
        "encounter_id": "enc_wld_goblin_camp",
        "map_key": "WLD_Main_A",
        "title_vi": "Cổng Trại Goblin & Nữ Tư Tế Gut / Minthara",
        "title_en": "Goblin Camp & Shattered Sanctum",
        "encounter_type": "monster",
        "world_x": -290.0,
        "world_z": 430.0,
        "summary_vi": "Đại bản doanh của Kẻ Tuyệt Đối tại Chương 1 với ba thủ lĩnh: Nữ Tư Tế Gut, Drow Minthara và Dror Ragzlin.",
        "dialog_patterns": ["GOB_DrowCommander"],
        "speaker_hint": "Minthara",
        "speaker_internal": "S_GOB_DrowCommander",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Thuyết phục lính gác cổng mở đường (hoặc bôi phân Worg)", "check_label": "Intimidation / Persuasion DC 10", "skill": "Intimidation", "ability": "Charisma", "dc": 10, "win": "Bước thẳng vào đại sảnh Trại Goblin không đổ máu.", "lose": "Toàn bộ trại Goblin nổi trống báo động!", "dialog_patterns": ["GOB_Checkpoint_Guard001"]},
            {"id": "stealth", "kind": "stealth", "label": "Gặp Nữ Tư Tế Gut tại giáo đường / Trà trộn sân trại", "check_label": "Deception DC 15", "skill": "Deception", "ability": "Charisma", "dc": 15, "win": "Tiếp cận riêng Nữ Tư Tế Gut mà không đánh động cả trại.", "lose": "Bị đánh thuốc mê hoặc bao vây.", "dialog_patterns": ["GOB_GoblinPriest_Chapel"]},
            {"id": "combat", "kind": "combat", "label": "Đối đầu Tư lệnh Drow Minthara", "check_label": "Đại chiến căn cứ", "skill": None, "ability": None, "dc": None, "win": "Giải cứu Halsin & Rừng Ngọc Lục Bảo.", "lose": "Đội hình bị áp đảo.", "dialog_patterns": ["GOB_DrowCommander"]},
        ],
    },
    {
        "encounter_id": "enc_und_myconid",
        "map_key": "UND_Underdark",
        "title_vi": "Vua Nấm Spaw — Lãnh Địa Myconid",
        "title_en": "Sovereign Spaw — Myconid Colony",
        "encounter_type": "npc",
        "world_x": 80.0,
        "world_z": -60.0,
        "summary_vi": "Lãnh địa phát sáng của tộc nấm Myconid giữa Thế Giới Ngầm. Spaw nhờ bạn dẹp loạn đám Người Lùn Xám Duergar ở bến tàu.",
        "dialog_patterns": ["UND_MyconidSovereign"],
        "speaker_hint": "Sovereign Spaw",
        "speaker_internal": "S_UND_MyconidSovereign",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Giao tiếp thần giao cách cảm bằng hòa bình", "check_label": "Hội thoại T4 (Bào tử)", "skill": None, "ability": None, "dc": None, "win": "Được phép tự do giao thương, gặp Omeluum & nhận nhiệm vụ.", "lose": "—"},
            {"id": "combat", "kind": "combat", "label": "Tấn công đàn nấm Myconid", "check_label": "Giao tranh toàn khu vực", "skill": None, "ability": None, "dc": None, "win": "Mất căn cứ thân thiện tại Underdark.", "lose": "Bị bao vây bởi đám bào tử hồi sinh."},
        ],
    },
    {
        "encounter_id": "enc_und_nere",
        "map_key": "UND_Underdark",
        "title_vi": "Giải cứu hoặc đối đầu Nere tại Grymforge",
        "title_en": "True Soul Nere — Grymforge Cave-In",
        "encounter_type": "monster",
        "world_x": -590.0,
        "world_z": 310.0,
        "summary_vi": "Kẻ Mang Hồn Thật Nere bị kẹt sau đống đá sập cùng khí độc. Bạn có thể liên minh ngầm với Elder Brithvar để lật đổ Nere và cứu đám Gnome Sâu Thẳm.",
        "dialog_patterns": ["UND_TheDrowNere_Mutiny"],
        "speaker_hint": "Nere",
        "speaker_internal": "S_UND_TheDrowNere",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Ngăn Nere đẩy tù binh Gnome xuống dung nham", "check_label": "Persuasion / Wisdom DC 14", "skill": "Persuasion", "ability": "Charisma", "dc": 14, "win": "Cứu sống đám Gnome Sâu Thẳm & mở nhánh Barcus Wroot.", "lose": "Nere ra tay tàn sát tù binh.", "dialog_patterns": ["UND_TheDrowNere_Mutiny"]},
            {"id": "stealth", "kind": "stealth", "label": "Ký giao kèo phản gián với Elder Brithvar trước khi nổ mìn", "check_label": "Deception DC 14", "skill": "Deception", "ability": "Charisma", "dc": 14, "win": "Chia đôi lực lượng Duergar quay sang giúp bạn đánh Nere.", "lose": "Phải chiến đấu chống cả Nere lẫn toàn bộ lính Duergar.", "dialog_patterns": ["UND_DuergarCamp_Mutineers"]},
        ],
    },
    {
        "encounter_id": "enc_cre_inquisitor",
        "map_key": "CRE_Main_A",
        "title_vi": "Thẩm Phán W'wargaz & Nữ Hoàng Vlaakith",
        "title_en": "Inquisitor W'wargaz & Vlaakith — Crèche Y'llek",
        "encounter_type": "npc",
        "world_x": 140.0,
        "world_z": 120.0,
        "summary_vi": "Cao trào của Trại Ấp Y'llek: trao nộp hay giữ Khối Lăng Kính Tinh Giới, diện kiến ảo ảnh Nữ Hoàng Bất Tử Vlaakith (nơi có thể ăn ngay phép Wish nếu khiêu khích!).",
        "dialog_patterns": ["CRE_ChainOfCommand_Templar"],
        "speaker_hint": "W'wargaz",
        "speaker_internal": "S_CRE_Templar",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Đối chất Thẩm Phán W'wargaz / Vờ phục tùng", "check_label": "Deception / Persuasion DC 15", "skill": "Deception", "ability": "Charisma", "dc": 15, "win": "Giữ nguyên cục diện, vào gặp Người Bảo Hộ.", "lose": "W'wargaz hạ lệnh hành quyết cả nhóm.", "dialog_patterns": ["CRE_ChainOfCommand_Templar"]},
            {"id": "combat", "kind": "combat", "label": "Diện kiến & khiêu khích Nữ Hoàng Vlaakith", "check_label": "Cảnh báo: Nguy cơ Game Over!", "skill": None, "ability": None, "dc": None, "win": "Sống sót mở nhánh Lae'zel nghi ngờ Vlaakith.", "lose": "Vlaakith niệm phép Ước Nguyện tiêu diệt toàn đội.", "dialog_patterns": ["CRE_ChainOfCommand_Vlaakith"]},
        ],
    },
    {
        "encounter_id": "enc_scl_lastlight",
        "map_key": "SCL_Main_A",
        "title_vi": "Jaheira chặn cửa Quán Trọ Ánh Đèn Cuối",
        "title_en": "Jaheira — Last Light Inn Arrival",
        "encounter_type": "npc",
        "world_x": -65.0,
        "world_z": 150.0,
        "summary_vi": "Thủ lĩnh Hội Đàn Hạc Jaheira trói dây leo quanh chân bạn để kiểm tra xem bạn có phải tay sai của Kẻ Tuyệt Đối hay không.",
        "dialog_patterns": ["HAV_EnteringHaven_TadpoleCheckpoint"],
        "speaker_hint": "Jaheira",
        "speaker_internal": "S_Player_Jaheira",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Chứng minh bạn kháng lại được Kẻ Tuyệt Đối", "check_label": "Persuasion DC 14", "skill": "Persuasion", "ability": "Charisma", "dc": 14, "win": "Jaheira hạ dây leo, mời bạn vào Quán Trọ gặp Isobel.", "lose": "Không khí căng thẳng (Mol/Marcus có thể can thiệp)."},
            {"id": "combat", "kind": "combat", "label": "Vùng thoát dây leo & tấn công", "check_label": "Strength Saving Throw DC 14", "skill": None, "ability": "Strength", "dc": 14, "win": "Biến toàn bộ phe Harper thành kẻ địch!", "lose": "Bị trói chặt trước mặt Jaheira."},
        ],
    },
    {
        "encounter_id": "enc_scl_moonrise",
        "map_key": "SCL_Main_A",
        "title_vi": "Diện kiến Tướng Quân Ketheric Thorm",
        "title_en": "Ketheric Thorm — Moonrise Towers Throne",
        "encounter_type": "monster",
        "world_x": -160.0,
        "world_z": -165.0,
        "summary_vi": "Tại đại sảnh Tháp Trăng Mọc, Ketheric Thorm trình diễn sự bất tử rợn người trước đám Goblin thất bại và giao số phận chúng vào tay bạn.",
        "dialog_patterns": ["MOO_Execution"],
        "speaker_hint": "Ketheric",
        "speaker_internal": "S_MOO_Ketheric",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Nhập vai Kẻ Mang Hồn Thật trước Ketheric Thorm", "check_label": "Persuasion DC 18 (DC 30 ở hồi kết)", "skill": "Persuasion", "ability": "Charisma", "dc": 18, "win": "Giữ vỏ bọc an toàn trong đại sảnh Tháp Trăng Mọc.", "lose": "Bị vạch trần thân phận tại Tháp Trăng Mọc.", "dialog_patterns": ["MOO_Execution"]},
            {"id": "stealth", "kind": "stealth", "label": "Lẻn xuống hầm ngục giải cứu tù binh Tiefling & Wulbren", "check_label": "Stealth / Sleight of Hand DC 15", "skill": "Stealth", "ability": "Dexterity", "dc": 15, "win": "Cứu toàn bộ tù nhân trước khi đánh tổng lực.", "lose": "Lính gác kích hoạt báo động.", "dialog_patterns": ["MOO_Jailbreak_Wulbren"]},
        ],
    },
    {
        "encounter_id": "enc_cty_gortash",
        "map_key": "CTY_Main_A",
        "title_vi": "Lễ tấn phong Đại Công Tước Enver Gortash",
        "title_en": "Lord Gortash — Wyrm's Rock Coronation",
        "encounter_type": "npc",
        "world_x": -20.0,
        "world_z": 45.0,
        "summary_vi": "Gortash đề nghị lập liên minh chia đôi quyền lực kiểm soát Baldur's Gate và yêu cầu bạn mang về Viên Đá Netherstone của Orin.",
        "dialog_patterns": ["WYR_KillDirectorGortash_Ceremony"],
        "speaker_hint": "Gortash",
        "speaker_internal": "S_GLO_Gortash",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Tạm bắt tay thỏa thuận với Gortash", "check_label": "Insight DC 16", "skill": "Insight", "ability": "Wisdom", "dc": 16, "win": "Phát hiện Gortash thực sự định giữ lời hứa; cứu được cha của Wyll dễ hơn.", "lose": "Karlach phẫn nộ tột độ."},
            {"id": "combat", "kind": "combat", "label": "Tấn công ngay giữa lễ tấn phong", "check_label": "Cực khó — Dàn Steel Watch", "skill": None, "ability": None, "dc": None, "win": "Hạ Gortash sớm (nhưng có thể làm mất mạng Đại Công Tước Ravengard).", "lose": "Bị hàng loạt Người Máy Thép nghiền nát."},
        ],
    },
    {
        "encounter_id": "enc_cty_orin",
        "map_key": "CTY_Main_A",
        "title_vi": "Orin Kẻ Đỏ Thẫm — Đền Thờ Bhaal",
        "title_en": "Orin the Red — Temple of Bhaal",
        "encounter_type": "monster",
        "world_x": -190.0,
        "world_z": 165.0,
        "summary_vi": "Orin bắt cóc đồng đội của bạn đặt trên bàn tế máu giữa Đền Thờ Bhaal. Một lời thách đấu đẫm máu quyết định số phận con tin và Viên Đá Netherstone.",
        "dialog_patterns": ["LOW_BhaalTemple_Orin"],
        "speaker_hint": "Orin",
        "speaker_internal": "S_GLO_Orin",
        "approaches": [
            {"id": "parley", "kind": "parley", "label": "Đe dọa / Thuyết phục Orin chĩa mũi dao vào bạn thay vì con tin", "check_label": "Intimidation / Persuasion DC 25", "skill": "Persuasion", "ability": "Charisma", "dc": 25, "win": "Bảo toàn mạng sống con tin trong suốt trận đấu.", "lose": "Orin ra tay hạ sát con tin ngay trên bàn tế!"},
            {"id": "secret", "kind": "secret", "label": "Phơi bày bí mật về Sarevok & mẹ của Orin", "check_label": "Tự động mở khóa (nếu đã nói chuyện xác Helena)", "skill": "Deception", "ability": "Charisma", "dc": 15, "win": "Làm Orin suy sụp tinh thần, không cần roll DC 25!", "lose": "Orin nổi điên hóa dạng Slayer."},
        ],
    },
]


def calc_d20_probability(dc: int, bonus: int = 0, mode: str = "normal") -> dict:
    """Exact BG3 tabletop d20 probability (Nat 20 = auto-success, Nat 1 = auto-fail)."""
    wins = 0
    for roll in range(1, 21):
        if roll == 20:
            wins += 1
        elif roll == 1:
            continue
        elif roll + bonus >= dc:
            wins += 1
    p_single = wins / 20.0
    if mode == "advantage":
        p = 1.0 - (1.0 - p_single) ** 2
    elif mode == "disadvantage":
        p = p_single ** 2
    else:
        p = p_single
    return {
        "dc": dc,
        "bonus": bonus,
        "mode": mode,
        "success_pct": round(p * 100.0, 2),
        "fail_pct": round((1.0 - p) * 100.0, 2),
        "needed_roll": max(2, min(20, dc - bonus)),
    }


_INTERACTIVE_DLG_FILTER = (
    "automated = 0 "
    "AND UPPER(name) NOT LIKE '%POINTNCLICK%' "
    "AND UPPER(name) NOT LIKE '%\\_AD\\_%' ESCAPE '\\' "
    "AND UPPER(name) NOT LIKE '%\\_AD' ESCAPE '\\' "
    "AND UPPER(name) NOT LIKE '%\\_PAD\\_%' ESCAPE '\\' "
    "AND UPPER(name) NOT LIKE '%\\_VB\\_%' ESCAPE '\\' "
    "AND UPPER(name) NOT LIKE '%\\_IVB\\_%' ESCAPE '\\'"
)

_REGION_DIALOG_SQL = {
    "TUT_Avernus_C": "d.map_key = 'TUT_Avernus_C'",
    "WLD_Main_A": "d.map_key = 'WLD_Main_A' AND d.act IN ('Act 1', 'Camp') AND d.name NOT LIKE 'UND\\_%' ESCAPE '\\' AND d.name NOT LIKE '%\\_InParty%' ESCAPE '\\'",
    "UND_Underdark": "(d.map_key = 'UND_Underdark' OR d.name LIKE 'UND\\_%' ESCAPE '\\')",
    "CRE_Main_A": "(d.map_key = 'CRE_Main_A' OR d.name LIKE 'CRE\\_%' ESCAPE '\\')",
    "SCL_Main_A": "d.map_key = 'SCL_Main_A'",
    "CTY_Main_A": "d.map_key = 'CTY_Main_A'",
}

_DEBUG_OR_HELPER_RE = re.compile(r"(?:debug|dummy|helper|test)", re.I)
_RAW_PREFIX_TUPLE = ("S_", "PUZZLE_", "Helper_")


def _find_best_dialog(conn: sqlite3.Connection, patterns: list[str], map_key: str) -> tuple[str, str]:
    for pat in patterns:
        # 1. Exact case-insensitive canonical dialog name match first
        row = conn.execute(
            "SELECT dialog_uuid, root_nodes_json FROM dialogs WHERE LOWER(name) = LOWER(?) AND line_count > 0 LIMIT 1",
            (pat,),
        ).fetchone()
        if row:
            roots = json.loads(row["root_nodes_json"] or "[]")
            return row["dialog_uuid"], (roots[0] if roots else "")
    for pat in patterns:
        # 2. Filtered substring fallback (strictly interactive non-bark dialogs)
        row = conn.execute(
            f"""
            SELECT dialog_uuid, root_nodes_json FROM dialogs
            WHERE name LIKE ? AND line_count > 0 AND {_INTERACTIVE_DLG_FILTER}
            ORDER BY (CASE WHEN synopsis != '' THEN 0 ELSE 1 END), LENGTH(name) ASC, line_count DESC
            LIMIT 1
            """,
            (f"%{pat}%",),
        ).fetchone()
        if row:
            roots = json.loads(row["root_nodes_json"] or "[]")
            return row["dialog_uuid"], (roots[0] if roots else "")
    # 3. Last-resort regional fallback
    row = conn.execute(
        f"""
        SELECT dialog_uuid, root_nodes_json FROM dialogs
        WHERE map_key = ? AND line_count > 0 AND {_INTERACTIVE_DLG_FILTER}
        ORDER BY line_count DESC LIMIT 1
        """,
        (map_key,),
    ).fetchone()
    if row:
        roots = json.loads(row["root_nodes_json"] or "[]")
        return row["dialog_uuid"], (roots[0] if roots else "")
    return "", ""


def _find_speaker_portrait(conn: sqlite3.Connection, hint: str, exact_internal: str = "") -> tuple[str, str]:
    if exact_internal:
        row = conn.execute(
            """
            SELECT character_uuid, portrait_url FROM characters
            WHERE LOWER(internal_name) = LOWER(?) AND portrait_url != ''
            LIMIT 1
            """,
            (exact_internal,),
        ).fetchone()
        if row:
            return row["character_uuid"], row["portrait_url"]
    if not hint:
        return "", ""
    norm_hint = hint.replace("'", "").strip().lower()
    row = conn.execute(
        """
        SELECT character_uuid, portrait_url FROM characters
        WHERE REPLACE(LOWER(display_name_en), '''', '') = ? AND portrait_url != ''
        ORDER BY is_origin DESC, LENGTH(internal_name) ASC LIMIT 1
        """,
        (norm_hint,),
    ).fetchone()
    if row:
        return row["character_uuid"], row["portrait_url"]
    row = conn.execute(
        """
        SELECT character_uuid, portrait_url FROM characters
        WHERE (REPLACE(LOWER(display_name_en), '''', '') LIKE ? OR LOWER(internal_name) LIKE ?)
          AND portrait_url != ''
        ORDER BY is_origin DESC, LENGTH(internal_name) ASC LIMIT 1
        """,
        (f"%{norm_hint}%", f"%{norm_hint}%"),
    ).fetchone()
    return (row["character_uuid"], row["portrait_url"]) if row else ("", "")


def _pick_auto_npc_dialog(conn: sqlite3.Connection, char_row: sqlite3.Row, map_key: str) -> sqlite3.Row | None:
    """Pick the best regional interactive dialog where char_row is the primary speaker (slot 0/1)."""
    cu = char_row["character_uuid"]
    internal = char_row["internal_name"] or ""
    disp_en = char_row["display_name_en"] or ""
    is_origin = bool(char_row["is_origin"])
    region_sql = _REGION_DIALOG_SQL.get(map_key, "d.map_key = ?")

    is_ethel = internal.lower() == "s_hag_hag"
    if is_ethel:
        spk_where = "(d.speakers_json LIKE ? OR d.speakers_json LIKE '%GROUP_Act1_GLO_HagHuman%' OR d.speakers_json LIKE '%Auntie Ethel%')"
    else:
        spk_where = "d.speakers_json LIKE ?"

    params: list = [f"%{cu}%"]
    if "?" in region_sql:
        params.append(map_key)

    candidates = conn.execute(
        f"""
        SELECT d.dialog_uuid, d.name, d.act, d.map_key, d.synopsis, d.synopsis_vi, d.root_nodes_json,
               d.line_count, d.speakers_json
        FROM dialogs d
        WHERE {spk_where}
          AND {region_sql}
          AND d.automated = 0
          AND d.line_count >= 4
          AND UPPER(d.name) NOT LIKE '%POINTNCLICK%'
          AND UPPER(d.name) NOT LIKE '%\\_AD\\_%' ESCAPE '\\'
          AND UPPER(d.name) NOT LIKE '%\\_AD' ESCAPE '\\'
          AND UPPER(d.name) NOT LIKE '%\\_PAD\\_%' ESCAPE '\\'
          AND UPPER(d.name) NOT LIKE '%\\_VB\\_%' ESCAPE '\\'
          AND UPPER(d.name) NOT LIKE '%\\_IVB\\_%' ESCAPE '\\'
          AND d.name NOT LIKE 'EPI\\_%' ESCAPE '\\'
          AND d.name NOT LIKE 'END\\_GatherYourAllies%' ESCAPE '\\'
        ORDER BY d.line_count DESC
        LIMIT 40
        """,
        params,
    ).fetchall()

    name_tokens = [
        t for t in re.findall(r"[a-z]{4,}", disp_en.replace("'", "").lower())
        if t not in ("auntie", "lord", "lady", "captain", "elder", "master", "sister", "brother", "guard", "adept", "zealot", "fist", "disciple", "sovereign", "goblin", "warrior", "raider", "novice", "stone", "general", "queen")
    ]
    if is_ethel:
        name_tokens.extend(["hagtrader", "hag"])

    def _matches_speaker(sp: dict) -> bool:
        if sp.get("uuid") == cu:
            return True
        if is_ethel:
            ne = (sp.get("name_en") or "").lower()
            if "haghuman" in ne or "auntie ethel" in ne:
                return True
        return False

    best_score = None
    best_row = None
    for cand in candidates:
        spks = json.loads(cand["speakers_json"] or "[]")
        spks.sort(key=lambda s: int(s.get("slot", 999)))
        slot0 = spks[0] if len(spks) > 0 else {}
        slot1 = spks[1] if len(spks) > 1 else {}
        dname_low = cand["name"].lower()

        is_slot0 = _matches_speaker(slot0)
        slot0_is_generic = slot0.get("uuid") == "player" or str(slot0.get("name_en") or "").startswith("GROUP_")
        is_slot1_after_generic = slot0_is_generic and _matches_speaker(slot1)
        name_in_dlg = any(tok in dname_low for tok in name_tokens)

        if not (is_slot0 or is_slot1_after_generic or name_in_dlg):
            continue

        # Score: lower tuple is better
        rank_slot = 0 if is_slot0 else (1 if is_slot1_after_generic else 2)
        rank_name = 0 if name_in_dlg else 1
        rank_camp = 0 if cand["act"] != "Camp" else 1
        if is_origin and map_key == "WLD_Main_A":
            # Prefer iconic Act 1 recruitment scenes (and beach/cage specifically) over _Den/_Gob/_Creche/_WyrmsPrison
            if "recruitment" in dname_low:
                rank_camp = 0
                if any(k in dname_low for k in ("_beach", "_incage", "_crash")):
                    rank_name = -2
                elif dname_low.endswith("_recruitment") or dname_low.endswith("_recruitment2"):
                    rank_name = -1
                elif any(k in dname_low for k in ("_den", "_gob", "_creche", "_camp", "_wyrms", "_plains")):
                    rank_name = 2
            elif dname_low.startswith("ori_"):
                rank_camp = 2
        if is_ethel and map_key == "WLD_Main_A" and "den_hagtrader" in dname_low:
            rank_name = -3
        if is_ethel and map_key == "WLD_Main_A" and any(k in dname_low for k in ("hagambush", "hagspawn", "forestillusion")):
            # Auntie Ethel's pin at (193, 546) is inside Emerald Grove; skip Sunlit Wetlands dialogs for this pin
            continue

        score = (rank_slot, rank_camp, rank_name, -int(cand["line_count"]))
        if best_score is None or score < best_score:
            best_score = score
            best_row = cand

    return best_row


def populate_maps_and_encounters(conn: sqlite3.Connection) -> tuple[int, int]:
    """Populate maps_2d & map_encounters combining 19 exact curated BG3 encounters + cleaned auto-discovered level NPCs."""
    has_worldmap = (MAPS_DIR / "BG3_Worldmap_A.png").is_file()
    has_bg = (MAPS_DIR / "worldMap_bg.png").is_file()

    for m in REGION_MAPS:
        img = m["image_url"]
        if img.endswith("BG3_Worldmap_A.png") and not has_worldmap:
            img = ""
        elif img.endswith("worldMap_bg.png") and not has_bg:
            img = ""
        conn.execute(
            """
            INSERT INTO maps_2d(
                map_key, act, display_name_vi, display_name_en, image_url,
                world_min_x, world_max_x, world_min_z, world_max_z,
                img_width, img_height, waypoints_json, routes_json, subregions_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(map_key) DO UPDATE SET
                image_url=excluded.image_url,
                display_name_vi=excluded.display_name_vi,
                subregions_json=excluded.subregions_json,
                routes_json=excluded.routes_json
            """,
            (
                m["map_key"],
                m["act"],
                m["display_name_vi"],
                m["display_name_en"],
                img,
                m["world_min_x"],
                m["world_max_x"],
                m["world_min_z"],
                m["world_max_z"],
                m["img_width"],
                m["img_height"],
                "[]",
                json.dumps(m["routes"], ensure_ascii=False),
                json.dumps(m["subregions"], ensure_ascii=False),
            ),
        )

    conn.execute("DELETE FROM map_encounters")
    enc_count = 0
    curated_coords: list[tuple[str, str, str, float, float]] = []

    for enc in CURATED_ENCOUNTERS:
        dlg_uuid, root_node = _find_best_dialog(conn, enc["dialog_patterns"], enc["map_key"])
        spk_uuid, portrait_url = _find_speaker_portrait(
            conn,
            enc.get("speaker_hint", ""),
            exact_internal=enc.get("speaker_internal", ""),
        )
        approaches = []
        for ap in enc["approaches"]:
            ap_copy = {k: v for k, v in ap.items() if k != "dialog_patterns"}
            ap_pats = ap.get("dialog_patterns")
            if ap_pats:
                ap_dlg, ap_root = _find_best_dialog(conn, ap_pats, enc["map_key"])
                ap_copy["dialog_uuid"] = ap_dlg or dlg_uuid
                ap_copy["entry_node_uuid"] = ap_root or root_node
            else:
                ap_copy["dialog_uuid"] = dlg_uuid
                ap_copy["entry_node_uuid"] = root_node
            approaches.append(ap_copy)
        dlg_synopsis_en = ""
        if dlg_uuid:
            srow = conn.execute("SELECT synopsis FROM dialogs WHERE dialog_uuid = ?", (dlg_uuid,)).fetchone()
            if srow:
                dlg_synopsis_en = (srow["synopsis"] or "").strip()
        conn.execute(
            """
            INSERT INTO map_encounters(
                encounter_id, map_key, title_vi, title_en, encounter_type,
                world_x, world_z, radius, summary_vi, summary_en, portrait_url,
                speaker_uuid, primary_dialog_uuid, is_curated, approaches_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                enc["encounter_id"],
                enc["map_key"],
                enc["title_vi"],
                enc["title_en"],
                enc["encounter_type"],
                enc["world_x"],
                enc["world_z"],
                22.0,
                enc["summary_vi"],
                dlg_synopsis_en,
                portrait_url,
                spk_uuid,
                dlg_uuid,
                1,
                json.dumps(approaches, ensure_ascii=False),
            ),
        )
        curated_coords.append((
            enc["map_key"],
            spk_uuid,
            (enc.get("speaker_hint") or "").replace("'", "").lower(),
            float(enc["world_x"]),
            float(enc["world_z"]),
        ))
        enc_count += 1

    # Auto-discover up to 35 real extracted NPC coordinates per region linked strictly to their own regional interactive dialog
    level_alias = {
        "TUT_Avernus_C": ("TUT_Avernus_C",),
        "WLD_Main_A": ("WLD_Main_A",),
        "UND_Underdark": ("WLD_Main_A", "WLD_Underdark_C", "WLD_UnderdarkSubs_C"),
        "CRE_Main_A": ("CRE_Main_A",),
        "SCL_Main_A": ("SCL_Main_A",),
        "CTY_Main_A": ("CTY_Main_A", "BGO_Main_A"),
    }
    for m in REGION_MAPS:
        mk = m["map_key"]
        aliases = level_alias.get(mk, (mk,))
        ph = ",".join("?" * len(aliases))
        rows = conn.execute(
            f"""
            SELECT c.character_uuid, c.internal_name, c.display_name_handle,
                   c.display_name_en, c.display_name_vi,
                   c.race_name_vi, c.gender, c.portrait_url, c.pos_x, c.pos_z, c.is_origin, c.level_name
            FROM characters c
            WHERE c.level_name IN ({ph})
              AND c.pos_x IS NOT NULL AND c.pos_z IS NOT NULL
              AND c.pos_x BETWEEN ? AND ?
              AND c.pos_z BETWEEN ? AND ?
              AND c.display_name_en != ''
            ORDER BY c.is_origin DESC, (CASE WHEN c.portrait_url != '' THEN 0 ELSE 1 END), c.display_name_en ASC
            """,
            [*aliases, m["world_min_x"], m["world_max_x"], m["world_min_z"], m["world_max_z"]],
        ).fetchall()

        added_for_map = 0
        for r in rows:
            if added_for_map >= 35:
                break
            disp_en = r["display_name_en"] or ""
            disp_vi = r["display_name_vi"] or ""
            internal = r["internal_name"] or ""
            # Skip Origin companions' surface spawn coordinates leaking onto Underdark
            if mk == "UND_Underdark" and r["is_origin"] and r["level_name"] == "WLD_Main_A":
                continue
            # Skip debug/dummy/helper/test or unlocalized raw template characters
            if _DEBUG_OR_HELPER_RE.search(f"{disp_en} {disp_vi} {internal}"):
                continue
            if disp_en.startswith(_RAW_PREFIX_TUPLE) or disp_vi.startswith(_RAW_PREFIX_TUPLE):
                continue
            if not r["is_origin"] and not r["display_name_handle"] and internal.startswith(_RAW_PREFIX_TUPLE):
                continue

            px = float(r["pos_x"])
            pz = float(r["pos_z"])
            norm_en = disp_en.replace("'", "").lower()
            # Deduplicate against nearby curated pins for the same character (within 25.0 world units)
            is_dup_curated = False
            for cmk, c_spk, c_hint, cx, cz in curated_coords:
                if cmk != mk:
                    continue
                same_char = (c_spk and c_spk == r["character_uuid"]) or (c_hint and c_hint == norm_en)
                if same_char and math.hypot(px - cx, pz - cz) <= 25.0:
                    is_dup_curated = True
                    break
            if is_dup_curated:
                continue

            dlg_row = _pick_auto_npc_dialog(conn, r, mk)
            if not dlg_row:
                continue

            eid = f"auto_{mk}_{r['character_uuid'][:8]}"
            if disp_en == "Laezel":
                disp_en = "Lae'zel"
            name_vi = ENCOUNTER_TITLE_VI_OVERRIDES.get(
                disp_en,
                ENCOUNTER_TITLE_VI_OVERRIDES.get(disp_vi, disp_vi or disp_en),
            )
            syn_en = (dlg_row["synopsis"] or "").strip()
            syn_vi = (
                (dlg_row["synopsis_vi"] or "").strip()
                or DIALOG_SYNOPSIS_VI.get(dlg_row["name"], "").strip()
                or f"NPC tọa độ thực ({px:.1f}, {pz:.1f}) — {r['race_name_vi'] or 'Không rõ chủng tộc'}, {_gender_label_vi(r['gender'])}."
            )
            roots = json.loads(dlg_row["root_nodes_json"] or "[]")
            ap = [{
                "id": "talk",
                "kind": "parley",
                "label": f"Trò chuyện với {name_vi}",
                "check_label": dlg_row["name"],
                "skill": None,
                "ability": None,
                "dc": None,
                "win": "Mở cây hội thoại trực tiếp tại nút bắt đầu.",
                "lose": "—",
                "dialog_uuid": dlg_row["dialog_uuid"],
                "entry_node_uuid": roots[0] if roots else "",
            }]
            conn.execute(
                """
                INSERT OR IGNORE INTO map_encounters(
                    encounter_id, map_key, title_vi, title_en, encounter_type,
                    world_x, world_z, radius, summary_vi, summary_en, portrait_url,
                    speaker_uuid, primary_dialog_uuid, is_curated, approaches_json
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    eid,
                    mk,
                    name_vi,
                    disp_en,
                    "npc",
                    px,
                    pz,
                    14.0,
                    syn_vi,
                    syn_en,
                    r["portrait_url"] or "",
                    r["character_uuid"],
                    dlg_row["dialog_uuid"],
                    0,
                    json.dumps(ap, ensure_ascii=False),
                ),
            )
            enc_count += 1
            added_for_map += 1

    conn.commit()
    return len(REGION_MAPS), enc_count
