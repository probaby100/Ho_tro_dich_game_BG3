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

# 6 major playable BG3 regions + Camp aligned 1:1 with real extracted VirtualTexture in-game Act maps & Larian (x, z) coordinates
CATALOG_VERSION = "v4_combat_phases_and_spacing"

REGION_MAPS = [
    {
        "map_key": "TUT_Avernus_C",
        "act": "Act 1",
        "display_name_vi": "Tàu Chiến Hạm Nautiloid (Mở đầu — Avernus)",
        "display_name_en": "The Nautiloid (Prologue — Avernus)",
        "image_url": "/assets/maps/act_TUT_Avernus_C.png",
        "fallback_image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -116.58,
        "world_max_x": 97.62,
        "world_min_z": -473.06,
        "world_max_z": -310.06,
        "img_width": 1071,
        "img_height": 815,
        "start_point": {
            "x": 53.1,
            "z": -422.5,
            "label_vi": "Buồng Kén Xuất Phát (Đuôi Tàu Nautiloid)",
            "origin_starts": {
                "tav": {"x": 54.7, "z": -419.3, "label_vi": "Buồng Kén Cấy Ấu Trùng (Kén Nhân vật chính)"},
                "gale": {"x": 54.7, "z": -419.3, "label_vi": "Buồng Kén Cấy Ấu Trùng (Gale tỉnh giấc)"},
                "astarion": {"x": 54.7, "z": -419.3, "label_vi": "Buồng Kén Cấy Ấu Trùng (Astarion tỉnh giấc)"},
                "dark_urge": {"x": 55.6, "z": -419.5, "label_vi": "Buồng Kén Cấy Ấu Trùng (Dark Urge tỉnh giấc)"},
                "shadowheart": {"x": 53.3, "z": -425.5, "label_vi": "Buồng Kén Xuất Phát (Shadowheart ôm Khối Cổ Vật)"},
                "laezel": {"x": 57.9, "z": -429.7, "label_vi": "Bệ Cao Buồng Kén (Điểm xuất phát của Lae'zel)"},
                "karlach": {"x": 41.6, "z": -432.4, "label_vi": "Khoang Vỡ Đuôi Tàu (Karlach thoát khỏi Avernus)"},
                "wyll": {"x": 41.3, "z": -432.0, "label_vi": "Khoang Vỡ Đuôi Tàu (Wyll truy đuổi tới Nautiloid)"},
            },
        },
        "subregions": [
            {"id": "TUT_Start", "name_vi": "Buồng Kén Cấy Ấu Trùng (Xuất phát)", "x": 52.0, "z": -423.0, "r": 24, "color": "#5b2a4a"},
            {"id": "TUT_Brain", "name_vi": "Đài Mổ — Kẻ Nuốt Trí Tuệ (Us)", "x": 2.4, "z": -436.4, "r": 22, "color": "#6f3353"},
            {"id": "TUT_Deck", "name_vi": "Boong Ngoại — Gặp Lae'zel", "x": -14.5, "z": -427.2, "r": 22, "color": "#7b3d28"},
            {"id": "TUT_Pod", "name_vi": "Khoang Giam Shadowheart", "x": -8.4, "z": -350.7, "r": 24, "color": "#3d3363"},
            {"id": "TUT_Helm", "name_vi": "Buồng Lái — Zhalk & Bộ Điều Khiển", "x": -53.7, "z": -391.8, "r": 28, "color": "#942b2b"},
        ],
        "routes": [
            [[57.9, -429.7], [53.1, -422.5], [41.5, -432.0], [24.6, -422.5], [2.4, -436.4], [-14.5, -427.2], [-18.0, -388.0], [-8.4, -350.7], [-28.0, -378.0], [-53.7, -391.8]],
        ],
    },
    {
        "map_key": "WLD_Main_A",
        "act": "Act 1",
        "display_name_vi": "Bờ Biển Hoang Tàn, Rừng Ngọc Lục Bảo & Trại Goblin",
        "display_name_en": "Wilderness — Ravaged Beach, Emerald Grove & Goblin Camp",
        "image_url": "/assets/maps/act_WLD_Main_A.png",
        "fallback_image_url": "/assets/maps/BG3_Worldmap_A.png",
        "world_min_x": -195.0,
        "world_max_x": 395.0,
        "world_min_z": 155.77,
        "world_max_z": 659.16,
        "img_width": 1475,
        "img_height": 1258,
        "start_point": {
            "x": 255.5,
            "z": 197.5,
            "label_vi": "Mũi Cát Bãi Biển Rơi Tàu (Điểm tỉnh giấc đầu Chương 1)",
        },
        "subregions": [
            {"id": "WLD_Beach", "name_vi": "Bãi Biển Rơi Tàu (Điểm xuất phát)", "x": 265.0, "z": 212.0, "r": 52, "color": "#3c6e71"},
            {"id": "WLD_Chapel", "name_vi": "Tàn Tích Đổ Nát (Withers)", "x": 286.0, "z": 334.0, "r": 46, "color": "#6d5f4b"},
            {"id": "WLD_Grove", "name_vi": "Rừng Ngọc Lục Bảo", "x": 228.0, "z": 525.0, "r": 68, "color": "#2f6b47"},
            {"id": "WLD_Village", "name_vi": "Làng Bị Tàn Phá", "x": 26.0, "z": 402.0, "r": 62, "color": "#69553b"},
            {"id": "WLD_Swamp", "name_vi": "Đầm Lầy Đầy Nắng (Dì Ethel)", "x": -55.0, "z": 262.0, "r": 64, "color": "#4f6234"},
            {"id": "WLD_Risen", "name_vi": "Con Đường Cao (Karlach & Waukeen's Rest)", "x": -40.0, "z": 555.0, "r": 68, "color": "#875c2f"},
            {"id": "WLD_Goblin", "name_vi": "Trại Goblin & Đền Thánh Vỡ Nát", "x": -108.0, "z": 435.0, "r": 68, "color": "#7f2d2d"},
        ],
        "routes": [
            [[255.5, 197.5], [263.5, 210.5], [281.5, 246.0], [284.6, 305.2], [222.1, 324.3], [241.9, 371.7], [190.4, 448.7], [205.7, 542.9], [245.0, 538.0], [260.0, 524.0]],
            [[263.5, 210.5], [239.4, 274.1], [168.8, 287.7], [222.1, 324.3]],
            [[284.6, 305.2], [292.0, 344.0]],
            [[190.4, 448.7], [112.0, 415.0], [38.0, 398.0], [-42.0, 412.0], [-108.0, 435.0]],
            [[190.4, 448.7], [110.7, 500.2], [38.0, 515.0], [-72.0, 580.0], [-144.0, 558.0]],
            [[38.0, 398.0], [45.7, 305.6], [-9.9, 250.5], [-65.0, 263.7]],
        ],
    },
    {
        "map_key": "UND_Underdark",
        "act": "Act 1b",
        "display_name_vi": "Thế Giới Ngầm & Bến Thuyền Grymforge",
        "display_name_en": "The Underdark & Grymforge Ferry",
        "image_url": "/assets/maps/act_UND_Underdark.png",
        "fallback_image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -106.64,
        "world_max_x": 197.47,
        "world_min_z": -347.83,
        "world_max_z": -28.31,
        "img_width": 1451,
        "img_height": 1525,
        "start_point": {
            "x": 176.0,
            "z": -235.0,
            "label_vi": "Tiền Đồn Selûne (Thang dây xuống từ Đền Goblin)",
        },
        "subregions": [
            {"id": "UND_Selune", "name_vi": "Tiền Đồn Selûne (Điểm xuất phát)", "x": 172.0, "z": -236.0, "r": 36, "color": "#34507a"},
            {"id": "UND_Myconid", "name_vi": "Lãnh Địa Nấm Myconid", "x": 82.0, "z": -102.0, "r": 42, "color": "#4f3a82"},
            {"id": "UND_Beach", "name_vi": "Bến Tàu Duergar (Đi Grymforge)", "x": 21.5, "z": -205.0, "r": 36, "color": "#5d3f4a"},
            {"id": "UND_Tower", "name_vi": "Tháp Huyền Bí (Lenore & Bernard)", "x": -28.0, "z": -286.0, "r": 34, "color": "#2f5f73"},
            {"id": "UND_Hollow", "name_vi": "Cây Sussur & Hốc Đá Kinh Hoàng", "x": -48.6, "z": -142.0, "r": 34, "color": "#6b3b2a"},
        ],
        "routes": [
            [[176.0, -235.0], [132.0, -242.0], [119.0, -245.4], [82.0, -206.0], [21.5, -205.0], [45.0, -142.0], [79.7, -106.6]],
            [[82.0, -206.0], [28.0, -265.0], [-26.9, -283.7]],
            [[21.5, -205.0], [-48.6, -142.0], [-19.5, -61.6], [79.7, -106.6]],
        ],
    },
    {
        "map_key": "CRE_Main_A",
        "act": "Act 1b",
        "display_name_vi": "Đèo Núi, Tu Viện Rosymorn & Trại Ấp Y'llek",
        "display_name_en": "Mountain Pass — Rosymorn Monastery & Crèche Y'llek",
        "image_url": "/assets/maps/act_CRE_Main_A.png",
        "fallback_image_url": "/assets/maps/BG3_Worldmap_A.png",
        "world_min_x": -195.12,
        "world_max_x": 181.71,
        "world_min_z": -254.52,
        "world_max_z": 138.72,
        "img_width": 942,
        "img_height": 983,
        "start_point": {
            "x": -48.1,
            "z": -182.9,
            "label_vi": "Đầu Đèo Núi Trielta (Lối vào từ Chương 1)",
            "entry_from": {
                "SCL_Main_A": {"x": -142.0, "z": -142.5, "label_vi": "Đèo Tây Trielta (Lối về từ Chương 2)"},
            },
        },
        "subregions": [
            {"id": "CRE_Trail", "name_vi": "Đầu Đèo Trielta & Bà Esther (Xuất phát)", "x": -52.0, "z": -155.0, "r": 40, "color": "#7d6435"},
            {"id": "CRE_Monastery", "name_vi": "Tu Viện Bình Minh Rosymorn", "x": 42.0, "z": 32.0, "r": 44, "color": "#9a7432"},
            {"id": "CRE_Creche", "name_vi": "Trại Ấp Y'llek (Githyanki)", "x": 88.0, "z": 52.0, "r": 42, "color": "#7f352e"},
        ],
        "routes": [
            [[-48.1, -182.9], [-63.7, -147.6], [-43.6, -129.6], [-8.0, -45.0], [16.4, 22.6], [52.0, 36.0], [75.8, 41.0], [92.0, 56.0]],
            [[-142.0, -142.5], [-91.2, -115.7], [-63.7, -147.6]],
        ],
    },
    {
        "map_key": "SCL_Main_A",
        "act": "Act 2",
        "display_name_vi": "Vùng Đất Bị Nguyền Rủa Bởi Bóng Tối (Chương 2)",
        "display_name_en": "Shadow-Cursed Lands",
        "image_url": "/assets/maps/act_SCL_Main_A.png",
        "fallback_image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -331.04,
        "world_max_x": 196.35,
        "world_min_z": -266.80,
        "world_max_z": 268.80,
        "img_width": 1318,
        "img_height": 1339,
        "start_point": {
            "x": 113.0,
            "z": 204.0,
            "label_vi": "Thang Máy Từ Grymforge (Điểm đặt chân vào Chương 2)",
            "entry_from": {
                "CRE_Main_A": {"x": 158.2, "z": -31.0, "label_vi": "Đường Đèo Phía Đông (Lối vào Chương 2 từ Đèo Núi)"},
                "UND_Underdark": {"x": 113.0, "z": 204.0, "label_vi": "Thang Máy Từ Grymforge (Lối vào Chương 2 từ Thế Giới Ngầm)"},
            },
        },
        "subregions": [
            {"id": "SCL_EntryNorth", "name_vi": "Cửa Thang Máy Grymforge (Xuất phát)", "x": 96.0, "z": 182.0, "r": 42, "color": "#2f5f73"},
            {"id": "SCL_LastLight", "name_vi": "Quán Trọ Ánh Đèn Cuối (Jaheira)", "x": -48.0, "z": 142.0, "r": 54, "color": "#3d6b7d"},
            {"id": "SCL_Ambush", "name_vi": "Đường Đèo Đông & Đoàn Kar'niss", "x": 96.4, "z": -52.3, "r": 50, "color": "#6f4d35"},
            {"id": "SCL_Reithwin", "name_vi": "Thị Trấn Reithwin (Nhà Thorm)", "x": -118.0, "z": -38.0, "r": 60, "color": "#453a54"},
            {"id": "SCL_Gauntlet", "name_vi": "Lăng Mộ Lớn & Thử Thách của Shar", "x": -175.0, "z": 92.0, "r": 54, "color": "#4f2c68"},
            {"id": "SCL_Moonrise", "name_vi": "Tháp Trăng Mọc (Ketheric Thorm)", "x": -152.5, "z": -192.0, "r": 60, "color": "#6d2945"},
        ],
        "routes": [
            [[113.0, 204.0], [57.6, 134.4], [-5.3, 119.6], [-28.2, 129.4], [-54.4, 144.8]],
            [[158.2, -31.0], [96.4, -52.3], [28.0, -20.1], [3.8, -22.4], [-78.1, -47.6], [-152.5, -203.4]],
            [[-28.2, 129.4], [-10.0, 75.0], [3.8, -22.4]],
            [[-78.1, -47.6], [-158.0, -22.0], [-172.5, 78.3], [-198.0, 165.0]],
        ],
    },
    {
        "map_key": "CTY_Main_A",
        "act": "Act 3",
        "display_name_vi": "Hạ Thành Baldur's Gate, Cổng Basilisk & Bến Cảng Xám",
        "display_name_en": "Lower City Baldur's Gate, Basilisk Gate & Grey Harbour",
        "image_url": "/assets/maps/act_CTY_Main_A.png",
        "fallback_image_url": "/assets/maps/BG3_Worldmap_A.png",
        "world_min_x": -366.92,
        "world_max_x": 198.79,
        "world_min_z": -309.75,
        "world_max_z": 84.98,
        "img_width": 2048,
        "img_height": 1429,
        "start_point": {
            "x": 142.0,
            "z": -55.0,
            "label_vi": "Cổng Thành Basilisk (Điểm khởi đầu khi bước vào Baldur's Gate)",
        },
        "subregions": [
            {"id": "CTY_Basilisk", "name_vi": "Cổng Basilisk (Điểm xuất phát Chương 3)", "x": 135.0, "z": -55.0, "r": 46, "color": "#8b3636"},
            {"id": "CTY_Elfsong", "name_vi": "Quán Rượu Tiếng Hát Tiên", "x": 72.4, "z": -16.0, "r": 44, "color": "#6b4c32"},
            {"id": "CTY_Sundries", "name_vi": "Cửa Hàng Pháp Khí & Báo Baldur's Mouth", "x": -12.0, "z": -55.0, "r": 52, "color": "#35537a"},
            {"id": "CTY_Harbour", "name_vi": "Nhà Kiểm Đếm, Bến Cảng Xám & Xưởng Thép", "x": -185.0, "z": -165.0, "r": 62, "color": "#3a5a5e"},
            {"id": "CTY_Bhaal", "name_vi": "Lối Xuống Đền Thờ Bhaal (Orin)", "x": -22.0, "z": 26.0, "r": 48, "color": "#6f1d28"},
        ],
        "routes": [
            [[142.0, -55.0], [122.0, -54.0], [72.4, -16.0], [45.7, -53.4], [-12.0, -55.0], [-122.3, -77.8], [-199.5, -25.3]],
            [[-12.0, -55.0], [-22.0, 26.0]],
            [[-122.3, -77.8], [-103.6, -181.2], [-218.0, -154.8], [-285.0, -165.0]],
        ],
    },
    {
        "map_key": "CAMP_Main_A",
        "act": "Camp",
        "display_name_vi": "Trại Dã Ngoại Bên Bờ Sông (Lều Đồng Đội & Nghỉ Dài)",
        "display_name_en": "Wilderness Riverside Camp (Companion Tents & Long Rest)",
        "image_url": "/assets/maps/act_CAMP_Main_A.png",
        "fallback_image_url": "/assets/maps/worldMap_bg.png",
        "world_min_x": -55.0,
        "world_max_x": 55.0,
        "world_min_z": -50.0,
        "world_max_z": 50.0,
        "img_width": 1704,
        "img_height": 1552,
        "start_point": {
            "x": -8.2,
            "z": -6.5,
            "label_vi": "Bên Đống Lửa Trại Trung Tâm",
        },
        "subregions": [
            {"id": "CAMP_Fire", "name_vi": "Đống Lửa Trại & Túi Ngủ", "x": -10.4, "z": -7.5, "r": 14, "color": "#d97706"},
            {"id": "CAMP_River", "name_vi": "Bến Thuyền & Bãi Cát Bờ Sông", "x": -8.0, "z": 26.0, "r": 16, "color": "#0284c7"},
            {"id": "CAMP_West", "name_vi": "Hốc Đá Khuất (Lều Astarion & Lae'zel)", "x": -28.0, "z": -15.0, "r": 16, "color": "#7e22ce"},
            {"id": "CAMP_East", "name_vi": "Bãi Cỏ Đông (Shadowheart & Thú Cưng)", "x": 8.0, "z": 4.0, "r": 16, "color": "#15803d"},
            {"id": "CAMP_Ruins", "name_vi": "Phế Tích Đá Cổ Qua Cầu (Withers)", "x": 34.1, "z": -27.0, "r": 16, "color": "#64748b"},
        ],
        "routes": [
            [[-10.4, -7.5], [-8.8, 10.0], [-17.6, 19.0], [0.0, 27.0], [9.9, 10.0], [5.5, -1.0], [-10.4, -7.5]],
            [[-10.4, -7.5], [-18.7, 3.0], [-24.0, 12.0]],
            [[-10.4, -7.5], [-28.6, -4.0], [-27.5, -27.0], [-12.5, -22.5], [-10.4, -7.5]],
            [[-10.4, -7.5], [2.2, -16.5], [10.5, -16.0], [11.0, -23.0], [18.7, -27.0], [26.0, -27.0], [34.1, -27.0]],
        ],
    },
]

# Rich curated encounters ordered chronologically along each Act's progression from its true starting point
CURATED_ENCOUNTERS = [
    {
        "encounter_id": "enc_tut_nursery",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Buồng Kén Xuất Phát — Tỉnh giấc trên tàu Nautiloid",
        "title_en": "Nautiloid Nursery — Awakening from the Mind Flayer Pod",
        "encounter_type": "waypoint",
        "world_x": 43.5,
        "world_z": -428.5,
        "summary_vi": "Điểm khởi đầu của toàn bộ trò chơi: kén kính bật mở ngay sau khi Kẻ Nuốt Trí Tuệ cấy ấu trùng Illithid vào mắt bạn, giữa cảnh chiến hạm Nautiloid bốc cháy trên bầu trời Avernus.",
        "dialog_patterns": ["TUT_Start_Brinepool"],
        "speaker_hint": "",
        "speaker_internal": "",
        "approaches": [
            {"id": "pool", "combat_phase": "no_combat", "kind": "secret", "label": "Kiểm tra Bể Dịch Não Illithid giữa buồng kén", "check_label": "Arcana / Investigation DC 10", "skill": "Arcana", "ability": "Intelligence", "dc": 10, "win": "Hiểu về dịch nuôi ấu trùng trước khi bể phát nổ (không giao tranh).", "lose": "Bể dịch phát nổ bắn văng mảnh vỡ!", "dialog_patterns": ["TUT_Start_Brinepool"]},
            {"id": "laezel_intro", "combat_phase": "no_combat", "kind": "parley", "label": "Độc thoại mở đầu của Lae'zel / Shadowheart tại buồng kén", "check_label": "Độc thoại mở màn (Không giao tranh)", "skill": None, "ability": None, "dc": None, "win": "Xem lời tự sự khi nhập vai nhân vật Origin.", "lose": "—", "dialog_patterns": ["TUT_Start_Laezel"]},
        ],
    },
    {
        "encounter_id": "enc_tut_us",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Cứu hoặc tiêu diệt Us (Kẻ Nuốt Trí Tuệ)",
        "title_en": "Us — Intellect Devourer on the Operating Chair",
        "encounter_type": "npc",
        "world_x": 2.4,
        "world_z": -436.4,
        "summary_vi": "Trên đài mổ, một bộ não sống van xin bạn giải thoát khỏi hộp sọ người chết. Quyết định ở đây có thể cứu Us êm đẹp hoặc làm Us nổi điên tấn công ngay tại chỗ.",
        "dialog_patterns": ["TUT_Lab_TrappedDevourer"],
        "speaker_hint": "Us",
        "speaker_internal": "Intellect_Devourer_024",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Giải thoát khéo léo (Thất bại hoặc bóp nát não sẽ mở đầu giao tranh)", "check_label": "Medicine / Dexterity DC 10", "skill": "Medicine", "ability": "Wisdom", "dc": 10, "win": "Giải phóng Us nguyên vẹn, không cần đánh nhau.", "lose": "Phạm sai lầm làm Us kích động và lao vào tấn công!", "dialog_patterns": ["TUT_Lab_TrappedDevourer"]},
            {"id": "follower", "combat_phase": "no_combat", "kind": "parley", "label": "Trò chuyện với Us sau khi giải thoát thành công", "check_label": "Đồng hành hòa bình (Không giao tranh)", "skill": None, "ability": None, "dc": None, "win": "Us kết nối tâm trí và đi theo bạn rời Nautiloid.", "lose": "—", "dialog_patterns": ["TUT_Lab_DevourerFollower"]},
        ],
    },
    {
        "encounter_id": "enc_tut_laezel",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Chạm trán Lae'zel trên boong tàu",
        "title_en": "Lae'zel — Githyanki Warrior Ambush",
        "encounter_type": "npc",
        "world_x": -14.5,
        "world_z": -427.2,
        "summary_vi": "Lae'zel nhảy xuống kề kiếm vào cổ bạn rồi cùng bạn tiêu diệt đàn quỷ Imp đầu tiên trên boong tàu trước khi tiến về buồng lái.",
        "dialog_patterns": ["TUT_LowerDeck_AfterImpFight"],
        "speaker_hint": "Lae'zel",
        "speaker_internal": "S_Player_Laezel",
        "approaches": [
            {"id": "before_imps", "combat_phase": "combat_start", "kind": "combat", "label": "Chạm mặt trên cầu thang boong tàu — Hô hào mở màn trận đánh đàn Imp", "check_label": "Câu mở đầu trận chiến Imp", "skill": None, "ability": None, "dc": None, "win": "Lae'zel gia nhập đội và mở màn trận đánh Imp đầu tiên.", "lose": "—", "dialog_patterns": ["TUT_LowerDeck_LaezelStairs"]},
            {"id": "after_imps", "combat_phase": "post_combat", "kind": "parley", "label": "Trò chuyện với Lae'zel ngay sau khi tiêu diệt đàn Imp trên boong tàu", "check_label": "Sau trận đánh Imp đầu tiên", "skill": None, "ability": None, "dc": None, "win": "Bàn kế hoạch tiến thẳng tới buồng lái Nautiloid.", "lose": "—", "dialog_patterns": ["TUT_LowerDeck_AfterImpFight"]},
        ],
    },
    {
        "encounter_id": "enc_tut_shadowheart",
        "map_key": "TUT_Avernus_C",
        "title_vi": "Giải cứu Shadowheart khỏi kén giam",
        "title_en": "Shadowheart — Mind Flayer Pod",
        "encounter_type": "npc",
        "world_x": -8.4,
        "world_z": -350.7,
        "summary_vi": "Shadowheart bị nhốt trong kén kính, ôm chặt Khối Lăng Kính Tinh Giới. Cuộc giải cứu thuần tương tác & giải đố, không có giao tranh trực tiếp trong hội thoại.",
        "dialog_patterns": ["TUT_TransformChamber_ShadowheartFreed", "TUT_TransformChamber_PodGirl"],
        "speaker_hint": "Shadowheart",
        "speaker_internal": "S_Player_ShadowHeart",
        "approaches": [
            {"id": "parley", "combat_phase": "no_combat", "kind": "parley", "label": "Trò chuyện qua lớp kính & cảm nhận cổ ngữ Illithid mở khóa kén", "check_label": "Wisdom (Illithid) DC 2 • Không giao tranh", "skill": None, "ability": "Wisdom", "dc": 2, "win": "Shadowheart được giải thoát & tăng thiện cảm (+5).", "lose": "Kén vẫn khóa, phải tìm Cổ Ngữ Bí Ẩn.", "dialog_patterns": ["TUT_TransformChamber_PodGirl", "TUT_TransformChamber_PodLock"]},
            {"id": "freed", "combat_phase": "no_combat", "kind": "parley", "label": "Mời Shadowheart đồng hành ngay sau khi mở kén", "check_label": "Hội thoại đồng hành • Không giao tranh", "skill": None, "ability": None, "dc": None, "win": "Shadowheart gia nhập đội tiến tới buồng lái.", "lose": "—", "dialog_patterns": ["TUT_TransformChamber_ShadowheartFreed"]},
        ],
    },
    {
        "encounter_id": "enc_wld_beach_wake",
        "map_key": "WLD_Main_A",
        "title_vi": "Bãi Biển Rơi Tàu — Tỉnh giấc sau vụ đắm tàu",
        "title_en": "Ravaged Beach — Awakening at the Crash Site",
        "encounter_type": "waypoint",
        "world_x": 263.5,
        "world_z": 210.5,
        "summary_vi": "Điểm đặt chân đầu tiên tại Chương 1: bạn tỉnh dậy trên bờ cát phương Nam giữa đống đổ nát của chiến hạm Nautiloid. Độc thoại nội tâm mở màn hoàn toàn không có giao tranh.",
        "dialog_patterns": ["CRA_AvatarWakesUp"],
        "speaker_hint": "",
        "speaker_internal": "",
        "approaches": [
            {"id": "wakeup", "combat_phase": "no_combat", "kind": "parley", "label": "Tỉnh dậy trên bãi cát & lắng nghe độc thoại mở đầu Chương 1", "check_label": "69 câu • Không có trận chiến", "skill": None, "ability": None, "dc": None, "win": "Định thần và bắt đầu hành trình tìm đồng đội dọc bờ biển.", "lose": "—", "dialog_patterns": ["CRA_AvatarWakesUp"]},
        ],
    },
    {
        "encounter_id": "enc_wld_shadowheart",
        "map_key": "WLD_Main_A",
        "title_vi": "Shadowheart nằm bất tỉnh trên Bãi Biển",
        "title_en": "Shadowheart — Unconscious on Ravaged Beach",
        "encounter_type": "npc",
        "world_x": 281.5,
        "world_z": 246.0,
        "summary_vi": "Dọc bờ cát phía bắc điểm tỉnh giấc, Shadowheart nằm bất tỉnh (hoặc đứng trước cửa Hầm Mộ cổ nếu chưa mở kén trên tàu), ôm chặt Khối Cổ Vật bí ẩn vừa cứu mạng cả hai.",
        "dialog_patterns": ["ShadowHeart_Recruitment_Beach", "ShadowHeart_Recruitment"],
        "speaker_hint": "Shadowheart",
        "speaker_internal": "S_Player_ShadowHeart",
        "approaches": [
            {"id": "beach", "combat_phase": "no_combat", "kind": "parley", "label": "Đánh thức Shadowheart trên bãi biển & rủ đi cùng", "check_label": "Chiêu mộ hòa bình • Không giao tranh", "skill": None, "ability": None, "dc": None, "win": "Shadowheart cảm kích vì bạn đã cứu cô trên tàu và gia nhập đội ngay.", "lose": "—", "dialog_patterns": ["ShadowHeart_Recruitment_Beach"]},
            {"id": "crypt_door", "combat_phase": "pre_combat", "kind": "parley", "label": "Gặp Shadowheart trước cửa Hầm Mộ (có nhánh đòi cướp Cổ Vật gây xung đột)", "check_label": "Nhánh chưa mở kén trên tàu", "skill": None, "ability": None, "dc": None, "win": "Chiêu mộ Shadowheart trước cửa hầm mộ cổ.", "lose": "Ép cướp Khối Cổ Vật có thể châm ngòi đánh nhau.", "dialog_patterns": ["ShadowHeart_Recruitment"]},
        ],
    },
    {
        "encounter_id": "enc_wld_astarion",
        "map_key": "WLD_Main_A",
        "title_vi": "Astarion phục kích gần xác tàu",
        "title_en": "Astarion — Ravaged Beach Ambush",
        "encounter_type": "ambush",
        "world_x": 168.8,
        "world_z": 287.7,
        "summary_vi": "Astarion vờ cầu cứu bạn bắt 'con lợn rừng' rồi bất ngờ kề dao găm vào cổ bạn, nhưng liên kết ấu trùng kịp thời ngăn trận chiến nổ ra và biến cả hai thành đồng minh.",
        "dialog_patterns": ["Astarion_Recruitment"],
        "speaker_hint": "Astarion",
        "speaker_internal": "S_Player_Astarion",
        "approaches": [
            {"id": "parley", "combat_phase": "no_combat", "kind": "parley", "label": "Phát hiện cú kề dao & kết nối tâm trí qua ấu trùng để chiêu mộ Astarion", "check_label": "Perception DC 12 / Strength DC 10 • Hóa giải không đánh nhau", "skill": "Perception", "ability": "Wisdom", "dc": 12, "win": "Ấu trùng kết nối giúp cả hai hạ vũ khí và Astarion gia nhập đội.", "lose": "Bị Astarion đè xuống đất trước khi ấu trùng lên tiếng hòa giải.", "dialog_patterns": ["Astarion_Recruitment"]},
        ],
    },
    {
        "encounter_id": "enc_wld_gale",
        "map_key": "WLD_Main_A",
        "title_vi": "Cổng Cổ Ngữ Bất Ổn — Kéo Gale ra ngoài",
        "title_en": "Gale — Roadside Cliffs Ancient Sigil",
        "encounter_type": "secret_event",
        "world_x": 222.1,
        "world_z": 324.3,
        "summary_vi": "Một cổ ngữ phát sáng kỳ dị bên vách đá với bàn tay của Pháp sư Gale thò ra cầu cứu. Hội thoại chào hỏi dí dỏm, chỉ nổ ra giao tranh nếu bạn cố tình tấn công anh sau khi kéo ra.",
        "dialog_patterns": ["Gale_Recruitment2"],
        "speaker_hint": "Gale",
        "speaker_internal": "S_Player_Gale",
        "approaches": [
            {"id": "parley", "combat_phase": "no_combat", "kind": "parley", "label": "Dùng sức kéo hoặc ổn định ma pháp đưa Gale ra khỏi cổng an toàn", "check_label": "Strength DC 7 / Arcana DC 5 • Chiêu mộ hòa bình", "skill": "Athletics", "ability": "Strength", "dc": 7, "win": "Gale thoát hiểm an toàn và gia nhập nhóm mà không có trận chiến nào.", "lose": "Cần thử kéo lại lần hai.", "dialog_patterns": ["Gale_Recruitment2"]},
        ],
    },
    {
        "encounter_id": "enc_wld_withers",
        "map_key": "WLD_Main_A",
        "title_vi": "Withers trong Hầm Mộ Đổ Nát",
        "title_en": "Withers — Dank Crypt Sarcophagus",
        "encounter_type": "secret_event",
        "world_x": 292.0,
        "world_z": 344.0,
        "summary_vi": "Sau khi vượt qua đám bộ xương canh mộ, bạn mở quan tài đánh thức Withers với câu hỏi triết học nổi tiếng: 'Giá trị của một sinh mệnh phàm trần là gì?'",
        "dialog_patterns": ["CHA_Crypt_Jergal"],
        "speaker_hint": "Withers",
        "speaker_internal": "S_GLO_JergalAvatar",
        "approaches": [
            {"id": "parley", "combat_phase": "post_combat", "kind": "parley", "label": "Đối đáp triết học với Withers sau khi dọn sạch đám xương canh hầm mộ", "check_label": "Sau trận đánh hầm mộ • Không thể hạ sát Withers", "skill": None, "ability": None, "dc": None, "win": "Withers hài lòng với câu trả lời và về trại dã ngoại của bạn.", "lose": "Nếu chọn tấn công, Withers cũng chỉ phớt lờ sự vô nghĩa của bạo lực.", "dialog_patterns": ["CHA_Crypt_Jergal"]},
        ],
    },
    {
        "encounter_id": "enc_wld_laezel",
        "map_key": "WLD_Main_A",
        "title_vi": "Lae'zel bị nhốt trong lồng gỗ của Tiefling",
        "title_en": "Lae'zel — Trapped in the Tiefling Cage",
        "encounter_type": "npc",
        "world_x": 241.9,
        "world_z": 371.7,
        "summary_vi": "Lae'zel bị mắc vào bẫy lồng treo lơ lửng trước mũi tên của Damays và Nymessa. Tình huống có đầy đủ nhánh Trước trận chiến, Mở đầu trận chiến và Sau trận chiến!",
        "dialog_patterns": ["CHA_LaeZelRecruitment_TieflingsScene", "Laezel_Recruitment_Crash"],
        "speaker_hint": "Lae'zel",
        "speaker_internal": "S_Player_Laezel",
        "approaches": [
            {"id": "deceive", "combat_phase": "pre_combat", "kind": "parley", "label": "Thương thuyết / đánh lừa hai người Tiefling rời đi trước khi nổ ra xung đột", "check_label": "Deception / Persuasion DC 10", "skill": "Deception", "ability": "Charisma", "dc": 10, "win": "Hai người Tiefling bỏ đi êm thấm — không cần đánh nhau.", "lose": "Đàm phán vỡ lở, chuyển sang chọn phe mở màn giao tranh!", "dialog_patterns": ["CHA_LaeZelRecruitment_TieflingsScene"]},
            {"id": "pick_side", "combat_phase": "combat_start", "kind": "combat", "label": "Chọn phe tuyên chiến: Đánh hai người Tiefling hoặc hạ sát Lae'zel", "check_label": "Câu nói mở đầu trận chiến", "skill": None, "ability": None, "dc": None, "win": "Kích hoạt giao tranh ngay sau câu tuyên bố chọn phe.", "lose": "—", "dialog_patterns": ["CHA_LaezelRecruitment_PickASide"]},
            {"id": "recruit", "combat_phase": "post_combat", "kind": "parley", "label": "Trò chuyện chiêu mộ Lae'zel sau khi giải quyết xong vụ lồng giam", "check_label": "Sau khi hóa giải / Sau trận chiến", "skill": None, "ability": None, "dc": None, "win": "Lae'zel chính thức gia nhập đội ngũ đi tìm Trại Ấp.", "lose": "—", "dialog_patterns": ["Laezel_Recruitment_Crash"]},
        ],
    },
    {
        "encounter_id": "enc_wld_grove_gate",
        "map_key": "WLD_Main_A",
        "title_vi": "Cổng Rừng Ngọc Lục Bảo — Trận đánh Goblin",
        "title_en": "Emerald Grove Gate — Goblin Raid & Zevlor vs Aradin",
        "encounter_type": "monster",
        "world_x": 190.4,
        "world_z": 448.7,
        "summary_vi": "Phân cảnh kinh điển chia làm 2 pha rõ rệt: Tiếng kêu mở cửa mở đầu trận công kích của Goblin bên ngoài cổng, và màn cãi vã nảy lửa giữa Zevlor với Aradin ngay sau khi trận chiến kết thúc!",
        "dialog_patterns": ["DEN_RaidingParty_Confrontation", "DEN_TieflingLeader_DenIntro"],
        "speaker_hint": "Zevlor",
        "speaker_internal": "S_DEN_TieflingLeader",
        "approaches": [
            {"id": "gate_plea", "combat_phase": "combat_start", "kind": "combat", "label": "Nhóm Aradin hét mở cổng — Câu nói mở màn trận chiến phòng thủ cổng Rừng", "check_label": "Mở đầu trận đánh cổng Goblin", "skill": None, "ability": None, "dc": None, "win": "Wyll tung mình xuất hiện với câu hô hào 'Khiêu khích lũ quỷ dữ!' mở màn trận đánh.", "lose": "—", "dialog_patterns": ["DEN_RaidingParty_PleaAtTheGate"]},
            {"id": "parley", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận đánh cổng: Can ngăn màn ẩu đả giữa Zevlor và Aradin", "check_label": "Sau trận chiến • Persuasion / Intimidation DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Hòa giải êm đẹp sau trận chiến, cả hai bên bình tĩnh lại.", "lose": "Aradin hoặc Zevlor tung cú đấm gục đối phương.", "dialog_patterns": ["DEN_RaidingParty_Confrontation"]},
            {"id": "zevlor_intro", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận đánh cổng: Zevlor cảm ơn bạn và nhờ khuyên nhủ Kagha", "check_label": "Sau trận chiến • Giao nhiệm vụ cứu người tị nạn", "skill": None, "ability": None, "dc": None, "win": "Nhận nhiệm vụ vào điện thờ gặp Kagha & tìm Halsin.", "lose": "—", "dialog_patterns": ["DEN_TieflingLeader_DenIntro"]},
        ],
    },
    {
        "encounter_id": "enc_wld_wyll",
        "map_key": "WLD_Main_A",
        "title_vi": "Wyll dạy kiếm thuật trong Rừng Ngọc Lục Bảo",
        "title_en": "Wyll — The Blade of Frontiers in the Training Hollow",
        "encounter_type": "npc",
        "world_x": 205.7,
        "world_z": 542.9,
        "summary_vi": "Sau trận bảo vệ cổng rừng, 'Kiếm Sĩ Biên Cương' Wyll hướng dẫn lũ trẻ Tiefling tập kiếm và trò chuyện hòa bình mời bạn cùng đi săn lùng Karlach.",
        "dialog_patterns": ["Wyll_Recruitment_PostEA"],
        "speaker_hint": "Wyll",
        "speaker_internal": "S_Player_Wyll",
        "approaches": [
            {"id": "recruit", "combat_phase": "no_combat", "kind": "parley", "label": "Trò chuyện & mời Kiếm Sĩ Biên Cương Wyll gia nhập đội ngũ", "check_label": "180 câu • Không có trận chiến", "skill": None, "ability": None, "dc": None, "win": "Wyll gia nhập đội và mở nhiệm vụ truy tìm Karlach dọc bờ suối.", "lose": "—", "dialog_patterns": ["Wyll_Recruitment_PostEA"]},
        ],
    },
    {
        "encounter_id": "enc_wld_nettie",
        "map_key": "WLD_Main_A",
        "title_vi": "Nettie & Nhánh Gai Độc Wyvern",
        "title_en": "Nettie — Emerald Grove Enclave Library",
        "encounter_type": "npc",
        "world_x": 245.0,
        "world_z": 538.0,
        "summary_vi": "Nettie đưa bạn vào phòng kín kiểm tra ấu trùng và lén cầm nhánh gai độc Wyvern. Nếu thuyết phục khéo sẽ không có giao tranh; nếu từ chối thề sẽ châm ngòi đánh nhau ngay trong phòng đá!",
        "dialog_patterns": ["DEN_Apprentice_Cyanide"],
        "speaker_hint": "Nettie",
        "speaker_internal": "S_DEN_Apprentice",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Thương thuyết trước nguy cơ bị đầu độc (Thề uống thuốc độc để tránh giao tranh)", "check_label": "Trước trận chiến • Persuasion DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Hóa giải hoàn toàn nguy cơ đánh nhau, Nettie trao lọ độc Wyvern & chỉ đường tìm Halsin.", "lose": "Từ chối thề sẽ kích hoạt câu nói mở đầu trận chiến của Nettie!", "dialog_patterns": ["DEN_Apprentice_Cyanide"]},
        ],
    },
    {
        "encounter_id": "enc_wld_kagha",
        "map_key": "WLD_Main_A",
        "title_vi": "Kagha xét xử cô bé Arabella",
        "title_en": "Kagha & Arabella — Inner Sanctum",
        "encounter_type": "npc",
        "world_x": 260.0,
        "world_z": 524.0,
        "summary_vi": "Tại điện thờ Rừng Ngọc Lục Bảo: từ phiên xét xử căng thẳng trước xung đột, đến màn vạch trần Shadow Druid mở đầu trận chiến và cuộc đối thoại sau khi Kagha thất bại / tỉnh ngộ.",
        "dialog_patterns": ["DEN_ShadowDruid_SnakesCourt"],
        "speaker_hint": "Kagha",
        "speaker_internal": "S_DEN_DruidLeader",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Trước xung đột: Thuyết phục Kagha tha mạng cho Arabella (hoặc tấn công ngay)", "check_label": "Trước trận chiến • Persuasion / Nature DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Arabella sống sót mà không nổ ra đại chiến trong điện thờ.", "lose": "Con rắn độc cắn Arabella hoặc bùng nổ giao tranh với hội Druid!", "dialog_patterns": ["DEN_ShadowDruid_SnakesCourt"]},
            {"id": "denounce", "combat_phase": "combat_start", "kind": "combat", "label": "Đối chất & vạch trần gián điệp Olodan — Mở đầu trận chiến chống Shadow Druid", "check_label": "Mở đầu trận chiến • Persuasion DC 15", "skill": "Persuasion", "ability": "Charisma", "dc": 15, "win": "Lôi kéo Kagha quay giáo đánh đám Shadow Druid cùng bạn!", "lose": "Phải chiến đấu chống lại cả Kagha lẫn nhóm Shadow Druid.", "dialog_patterns": ["DEN_ShadowDruid_Denouncing"]},
            {"id": "after_shadow", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận chiến Shadow Druid: Kagha hối hận và dừng Nghi Lễ Gai Nhọn", "check_label": "Sau trận chiến trong điện thờ", "skill": None, "ability": None, "dc": None, "win": "Nghi lễ phong tỏa rừng chấm dứt, người Tiefling được an toàn.", "lose": "—", "dialog_patterns": ["DEN_ShadowDruid_LeaderPersuaded"]},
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
        "summary_vi": "Đám Goblin phục kích từ mái nhà khi bạn bước vào cổng làng: một cuộc đối thoại điển hình Trước trận chiến nơi bạn có thể dùng uy quyền Illithid hóa giải êm đẹp hoặc buông lời khiêu chiến mở màn trận đánh!",
        "dialog_patterns": ["FOR_GoblinAmbush"],
        "speaker_hint": "Goblin",
        "speaker_internal": "S_FOR_Ambush_Goblins_Caster_01",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Trước trận phục kích: Dùng uy quyền Illithid / Thuyết phục hóa giải hoặc Tuyên chiến", "check_label": "Trước & Mở đầu trận chiến • Illithid DC 2 / Persuasion DC 15", "skill": "Persuasion", "ability": "Charisma", "dc": 15, "win": "Đám Goblin sợ hãi cho cả nhóm đi tự do khắp làng (không giao tranh).", "lose": "Tên cầm đầu hô lớn câu mở đầu trận chiến từ trên mái nhà!", "dialog_patterns": ["FOR_GoblinAmbush"]},
        ],
    },
    {
        "encounter_id": "enc_wld_karlach",
        "map_key": "WLD_Main_A",
        "title_vi": "Karlach bên bờ suối Con Đường Cao",
        "title_en": "Karlach — Wounded by the Risen Road Stream",
        "encounter_type": "npc",
        "world_x": 110.7,
        "world_z": 500.2,
        "summary_vi": "Karlach thủ thế bên bờ suối vì tưởng bạn là thợ săn của Zariel. Thoại đối mặt trước giao tranh có thể hóa giải hoàn toàn nhờ ký ức ấu trùng hoặc bùng nổ thành trận chiến sinh tử nếu bạn rút kiếm theo lời dụ của Mizora!",
        "dialog_patterns": ["PLA_KarlachRecruitment_Karlach_PostEA", "PLA_KarlachRecruitment_Karlach"],
        "speaker_hint": "Karlach",
        "speaker_internal": "S_Player_Karlach",
        "approaches": [
            {"id": "recruit", "combat_phase": "pre_combat", "kind": "parley", "label": "Đối mặt bên bờ suối: Hạ vũ khí chiêu mộ Karlach hoặc Tuyên chiến lấy đầu cô", "check_label": "Trước trận chiến (268 câu • Có nhánh hóa giải & nhánh mở đầu giao tranh)", "skill": None, "ability": None, "dc": None, "win": "Hóa giải hiểu lầm, chiêu mộ Karlach mà không cần đánh nhau.", "lose": "Chọn tấn công sẽ kích hoạt câu mở đầu trận chiến với Karlach!", "dialog_patterns": ["PLA_KarlachRecruitment_Karlach_PostEA"]},
        ],
    },
    {
        "encounter_id": "enc_wld_ethel",
        "map_key": "WLD_Main_A",
        "title_vi": "Dì Ethel & Hai anh em Mayrina",
        "title_en": "Auntie Ethel & Brothers — Sunlit Wetlands Entrance",
        "encounter_type": "npc",
        "world_x": 45.7,
        "world_z": 305.6,
        "summary_vi": "Chuỗi hội thoại Phù Thủy Xanh trải dài đủ cả 3 giai đoạn: tranh cãi ngoài bìa đầm lầy (Trước xung đột), lật mặt trong Quán Trà (Mở đầu đấu trùm) và màn van xin tha mạng cuối trận (Sau/Cuối trận chiến)!",
        "dialog_patterns": ["HAG_HagAmbush_Confrontation"],
        "speaker_hint": "Auntie Ethel",
        "speaker_internal": "S_HAG_Hag",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Ngoài cửa rừng: Chất vấn Dì Ethel cùng hai anh em Johl & Demir", "check_label": "Trước trận chiến • Insight / Persuasion DC 10", "skill": "Insight", "ability": "Wisdom", "dc": 10, "win": "Vạch trần lời nói dối của bà lão trước khi bà ta biến mất về Quán Trà.", "lose": "Hai anh em lao sâu vào bẫy đầm lầy hoặc nổ ra giao tranh tại chỗ.", "dialog_patterns": ["HAG_HagAmbush_Confrontation"]},
            {"id": "teahouse", "combat_phase": "combat_start", "kind": "combat", "label": "Trong Quán Trà: Đối chất cứu Mayrina — Dì Ethel lộ nguyên hình mở đầu trận đấu trùm", "check_label": "Trước & Mở đầu trận đấu trùm", "skill": "Persuasion", "ability": "Charisma", "dc": 20, "win": "Bóc trần bộ mặt Phù Thủy Xanh và bước vào trận chiến giải cứu Mayrina.", "lose": "Dì Ethel dịch chuyển Mayrina xuống hang sâu và khai chiến!", "dialog_patterns": ["HAG_Hagspawn_StartScene"]},
            {"id": "mercy", "combat_phase": "post_combat", "kind": "secret", "label": "Cuối trận chiến dưới hang: Dì Ethel hấp hối xin tha mạng đổi lấy Tóc Phù Thủy (+1 Chỉ số)", "check_label": "Sau khi đánh gục trùm • Intimidation / Deception DC 15", "skill": "Intimidation", "ability": "Charisma", "dc": 15, "win": "Ép Dì Ethel vừa nhả Mayrina vừa dâng Tóc Phù Thủy!", "lose": "Kết liễu Dì Ethel và giải thoát Mayrina.", "dialog_patterns": ["HAG_HagLair_HagBegsForMercy"]},
        ],
    },
    {
        "encounter_id": "enc_wld_goblin_camp",
        "map_key": "WLD_Main_A",
        "title_vi": "Cổng Trại Goblin & Nữ Tư Tế Gut / Minthara",
        "title_en": "Goblin Camp & Shattered Sanctum",
        "encounter_type": "monster",
        "world_x": -108.0,
        "world_z": 435.0,
        "summary_vi": "Đại bản doanh của Kẻ Tuyệt Đối tại Chương 1: thương thuyết qua cổng gác, đấu trí với Tư lệnh Drow Minthara trước giờ nổ súng, và giải cứu Đại Druid Halsin sau trận đánh chuồng sói.",
        "dialog_patterns": ["GOB_DrowCommander"],
        "speaker_hint": "Minthara",
        "speaker_internal": "S_GOB_DrowCommander",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Cổng ngoài Trại Goblin: Hù dọa lính gác để đi qua không cần đánh nhau", "check_label": "Trước trận chiến • Intimidation / Illithid DC 10", "skill": "Intimidation", "ability": "Charisma", "dc": 10, "win": "Bước thẳng vào sân trại hòa bình, không có trận chiến nào nổ ra.", "lose": "Cả cổng trại nổi trống mở màn giao tranh!", "dialog_patterns": ["GOB_Checkpoint_Guard001"]},
            {"id": "combat", "combat_phase": "pre_combat", "kind": "combat", "label": "Trong Đền Vỡ: Đối thoại chiến thuật hoặc Tuyên chiến trực diện với Drow Minthara", "check_label": "Trước & Mở đầu trận đấu trùm Minthara", "skill": None, "ability": None, "dc": None, "win": "Vờ chỉ điểm để dụ Minthara đi hoặc tuyên chiến tiêu diệt thủ lĩnh tại chỗ.", "lose": "Bị phát hiện thân phận, Minthara hạ lệnh tấn công ngay!", "dialog_patterns": ["GOB_DrowCommander"]},
            {"id": "halsin_after", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận chiến Chuồng Sói: Đại Druid Halsin hóa lại hình người và bàn kế hoạch diệt 3 thủ lĩnh", "check_label": "Sau trận chiến (265 câu)", "skill": None, "ability": None, "dc": None, "win": "Halsin cảm ơn bạn đã sát cánh chiến đấu và mở đường giải cứu Rừng Ngọc Lục Bảo.", "lose": "—", "dialog_patterns": ["GOB_WolfPens_HalsinsBear_AfterCombat"]},
        ],
    },
    {
        "encounter_id": "enc_und_dhourn",
        "map_key": "UND_Underdark",
        "title_vi": "Pháp sư Drow Dhourn ngoài Tiền Đồn Selûne",
        "title_en": "Dhourn & the Spectator — Outside Selûnite Outpost",
        "encounter_type": "ambush",
        "world_x": 119.0,
        "world_z": -245.4,
        "summary_vi": "Ngay sau khi hạ Quái Nhãn Spectator ngoài Tiền Đồn Selûne, Pháp sư Drow Dhourn thoát khỏi trạng thái hóa đá: bạn có thể lừa lấy mảnh ký ức Lò Rèn êm thấm hoặc châm ngòi trận chiến thứ hai với nhóm Drow!",
        "dialog_patterns": ["UND_PetrifiedDrow_Wizard"],
        "speaker_hint": "Dhourn",
        "speaker_internal": "S_UND_PetrifiedDrow_Wizard",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Sau khi diệt Spectator / Trước xung đột với Dhourn: Thuyết phục lấy ký ức Lò Rèn hoặc khai chiến", "check_label": "Sau trận 1 & Trước trận 2 • Deception / Intimidation DC 15", "skill": "Deception", "ability": "Charisma", "dc": 15, "win": "Dhourn giao mảnh ký ức Adamantine và rút lui không đánh nhau.", "lose": "Dhourn hô câu mở đầu trận chiến tấn công cả đội!", "dialog_patterns": ["UND_PetrifiedDrow_Wizard"]},
        ],
    },
    {
        "encounter_id": "enc_und_nere",
        "map_key": "UND_Underdark",
        "title_vi": "Bến thuyền đi Grymforge — Giải cứu hoặc đối đầu Nere",
        "title_en": "True Soul Nere — Grymforge Ferry & Cave-In",
        "encounter_type": "monster",
        "world_x": 21.5,
        "world_z": -205.0,
        "summary_vi": "Cao trào tại Grymforge với đầy đủ 3 hồi rõ rệt: bàn mưu phản biến ngầm trước khi phá đá, đối mặt Nere tuyên chiến mở màn đại chiến, và hội thoại phân chia chiến quả giải phóng Gnome sau trận chiến!",
        "dialog_patterns": ["UND_TheDrowNere_Mutiny"],
        "speaker_hint": "Nere",
        "speaker_internal": "S_UND_TheDrowNere",
        "approaches": [
            {"id": "stealth", "combat_phase": "pre_combat", "kind": "stealth", "label": "Trước trận chiến: Lén lập giao kèo phản biến với Elder Brithvar trước khi nổ mìn phá đá", "check_label": "Trước trận chiến • Deception DC 14", "skill": "Deception", "ability": "Charisma", "dc": 14, "win": "Nửa quân đoàn Duergar sẵn sàng trở giáo giúp bạn khi trận chiến nổ ra.", "lose": "Không đạt được thỏa thuận ngầm.", "dialog_patterns": ["UND_DuergarCamp_Mutineers"]},
            {"id": "parley", "combat_phase": "combat_start", "kind": "combat", "label": "Mở đầu đại chiến: Ngăn Nere giết tù binh Gnome & hô hào phát động cuộc nổi loạn", "check_label": "Câu nói mở đầu trận chiến Nere", "skill": "Persuasion", "ability": "Charisma", "dc": 14, "win": "Tuyên chiến hạ bệ Nere cùng phe nổi dậy Brithvar!", "lose": "Phải một mình chống lại cả Nere lẫn toàn bộ lính Duergar.", "dialog_patterns": ["UND_TheDrowNere_Mutiny"]},
            {"id": "followup", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận chiến: Đàm phán buộc Brithvar trả tự do cho toàn bộ nô lệ Gnome & Barcus Wroot", "check_label": "Sau trận chiến (91 câu) • Persuasion / Intimidation DC 14", "skill": "Intimidation", "ability": "Charisma", "dc": 14, "win": "Giải phóng hoàn toàn tộc Gnome Sâu Thẳm sau khi Nere ngã xuống.", "lose": "Đám Duergar đòi giữ lại nô lệ, có thể nổ ra xung đột tiếp.", "dialog_patterns": ["UND_TheDrowNere_FollowUp"]},
        ],
    },
    {
        "encounter_id": "enc_und_myconid",
        "map_key": "UND_Underdark",
        "title_vi": "Vua Nấm Spaw — Lãnh Địa Myconid",
        "title_en": "Sovereign Spaw — Myconid Colony",
        "encounter_type": "npc",
        "world_x": 79.7,
        "world_z": -106.6,
        "summary_vi": "Lãnh địa phát sáng của tộc nấm Myconid giữa Thế Giới Ngầm: giao tiếp bào tử hòa bình để nhận nhiệm vụ và báo công sau khi bạn đã dẹp xong bãi Duergar và mang đầu Nere về.",
        "dialog_patterns": ["UND_MyconidSovereign"],
        "speaker_hint": "Sovereign Spaw",
        "speaker_internal": "S_UND_MyconidSovereign",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Diện kiến Vua Nấm Spaw (Hòa bình nhận nhiệm vụ hoặc báo công sau khi diệt Duergar/Nere)", "check_label": "Hòa bình / Có nhánh khiêu khích mở giao tranh", "skill": None, "ability": None, "dc": None, "win": "Mở khu giao thương hòa bình với Blurg & Omeluum, nhận thưởng sau trận đánh Duergar.", "lose": "Cố tình từ chối rời đi khi bị cảnh cáo sẽ mở màn giao tranh với cả đàn nấm.", "dialog_patterns": ["UND_MyconidSovereign"]},
        ],
    },
    {
        "encounter_id": "enc_cre_esther",
        "map_key": "CRE_Main_A",
        "title_vi": "Quý bà Esther trên Đường Mòn Trielta",
        "title_en": "Lady Esther — Trielta Crags Trail",
        "encounter_type": "npc",
        "world_x": -43.6,
        "world_z": -129.6,
        "summary_vi": "Nhà buôn Quý bà Esther dựng trại ven đèo thuê bạn tìm trứng Githyanki. Đây chủ yếu là cuộc thương lượng mua bán (chỉ nổ ra đánh nhau nếu bạn hoặc Lae'zel nổi giận rút vũ khí).",
        "dialog_patterns": ["CRE_Expeditioner"],
        "speaker_hint": "Lady Esther",
        "speaker_internal": "S_GLO_Expeditioner",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Thương lượng thù lao ứng trước hoặc đánh tráo bằng trứng Gấu Cú (Hòa bình giao thương)", "check_label": "Persuasion / Deception DC 15 • Có nhánh rút kiếm tấn công", "skill": "Deception", "ability": "Charisma", "dc": 15, "win": "Giao dịch thành công êm đẹp mà không có trận chiến nào.", "lose": "Khiêu khích vì danh dự Githyanki sẽ châm ngòi câu mở đầu giao tranh.", "dialog_patterns": ["CRE_Expeditioner"]},
        ],
    },
    {
        "encounter_id": "enc_cre_inquisitor",
        "map_key": "CRE_Main_A",
        "title_vi": "Thẩm Phán W'wargaz & Nữ Hoàng Vlaakith",
        "title_en": "Inquisitor W'wargaz & Vlaakith — Crèche Y'llek",
        "encounter_type": "npc",
        "world_x": 92.0,
        "world_z": 56.0,
        "summary_vi": "Đỉnh điểm căng thẳng tại Trại Ấp Y'llek: cuộc thẩm vấn trước trận chiến với W'wargaz và buổi diện kiến Nữ Hoàng Vlaakith quyết định thời điểm bùng nổ trận quyết chiến với đội cận vệ Githyanki.",
        "dialog_patterns": ["CRE_ChainOfCommand_Templar"],
        "speaker_hint": "W'wargaz",
        "speaker_internal": "S_CRE_Templar",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Trước trận chiến: Đấu trí với Thẩm Phán W'wargaz quanh Khối Lăng Kính Tinh Giới", "check_label": "Trước & Mở đầu trận đấu trùm W'wargaz", "skill": "Deception", "ability": "Charisma", "dc": 15, "win": "Tạm hoãn trận đánh để diện kiến Vlaakith trước.", "lose": "Từ chối nộp Cổ Vật sẽ kích hoạt câu tuyên chiến mở màn trận đánh ngay!", "dialog_patterns": ["CRE_ChainOfCommand_Templar"]},
            {"id": "combat", "combat_phase": "pre_combat", "kind": "combat", "label": "Diện kiến Nữ Hoàng Bất Tử Vlaakith trước khi bước vào Lăng Kính & tử chiến lúc trở ra", "check_label": "Cảnh báo phép Wish • Trước đại chiến toàn Trại Ấp", "skill": None, "ability": None, "dc": None, "win": "Sống sót bước vào Lăng Kính Tinh Giới, chuẩn bị cho trận đánh lớn khi quay ra.", "lose": "Khiêu khích quá trớn bị Vlaakith dùng phép Wish xóa sổ tức khắc!", "dialog_patterns": ["CRE_ChainOfCommand_Vlaakith"]},
        ],
    },
    {
        "encounter_id": "enc_scl_harpers",
        "map_key": "SCL_Main_A",
        "title_vi": "Trinh sát Harper Lassandra — Lối vào từ Thang Máy",
        "title_en": "Harper Lassandra — Shadow-Cursed Lands Northern Entry",
        "encounter_type": "ambush",
        "world_x": 57.6,
        "world_z": 134.4,
        "summary_vi": "Chạm trán đầu tiên ở Chương 2 được chia tách cực rõ thành 2 cuộc hội thoại trước và sau trận phục kích của Bóng Ma!",
        "dialog_patterns": ["SCL_HarperScouts_ShadowCreatures"],
        "speaker_hint": "Harper Lassandra",
        "speaker_internal": "S_SCL_HarperScout_000",
        "approaches": [
            {"id": "pre_shadows", "combat_phase": "combat_start", "kind": "ambush", "label": "Trước & Mở đầu trận chiến: Lassandra chất vấn bạn ngay khi Bóng Ma từ bóng tối lao ra", "check_label": "Mở đầu trận đánh Bóng Ma đầu Chương 2", "skill": None, "ability": None, "dc": None, "win": "Cầm đuốc sát cánh cùng đội Harper bước vào trận chiến chống Bóng Ma.", "lose": "—", "dialog_patterns": ["SCL_HarperScouts_ShadowCreatures"]},
            {"id": "post_shadows", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận chiến: Lassandra cảm ơn và chỉ đường về Quán Trọ Ánh Đèn Cuối", "check_label": "Sau trận chiến Bóng Ma", "skill": None, "ability": None, "dc": None, "win": "Nhận tọa độ Quán Trọ Ánh Đèn Cuối và được Lassandra bảo lãnh trước Jaheira.", "lose": "—", "dialog_patterns": ["SCL_HarperScouts_PostCombat_HarperScout_000"]},
        ],
    },
    {
        "encounter_id": "enc_scl_karniss",
        "map_key": "SCL_Main_A",
        "title_vi": "Yêu Nhền Nhện Kar'niss — Lối vào từ Đèo Núi",
        "title_en": "Kar'niss & the Moonlantern Caravan — Mountain Pass Entry",
        "encounter_type": "monster",
        "world_x": 96.4,
        "world_z": -52.3,
        "summary_vi": "Đoàn hộ tống Đèn Lồng Ánh Trăng của Kar'niss có đủ cả 3 chặng: đi cùng đoàn trước trận phục kích, hô hiệu lệnh mở màn trận phục kích cùng Harper, và lời cảm ơn sau khi trận chiến kết thúc!",
        "dialog_patterns": ["SCL_Drider_CaravanStart", "SCL_Drider_HarpersAndPlayersAmbush"],
        "speaker_hint": "Kar'niss",
        "speaker_internal": "S_SCL_Drider",
        "approaches": [
            {"id": "caravan", "combat_phase": "pre_combat", "kind": "parley", "label": "Trước trận chiến: Gảy Đàn Tỳ Bà Nhện nhập đoàn hộ tống của Kar'niss", "check_label": "Trước trận phục kích • Performance / Illithid DC 10", "skill": "Performance", "ability": "Charisma", "dc": 10, "win": "Đi an toàn dưới ánh đèn lồng tới điểm phục kích (hoặc khai chiến ngay tại trại).", "lose": "Bị nghi ngờ thân phận và nổ ra giao tranh sớm.", "dialog_patterns": ["SCL_Drider_CaravanStart"]},
            {"id": "ambush", "combat_phase": "combat_start", "kind": "ambush", "label": "Mở đầu trận phục kích: Trở mặt đánh Kar'niss cùng nhóm Harper (hoặc lừa anh ta bỏ đèn đi)", "check_label": "Mở đầu trận chiến / Thuyết phục DC 16", "skill": "Persuasion", "ability": "Charisma", "dc": 16, "win": "Thuyết phục Kar'niss tự nộp Đèn Lồng hoặc khai hỏa cùng nhóm Harper!", "lose": "Đại chiến ba bên giữa màn đêm bóng nguyền.", "dialog_patterns": ["SCL_Drider_HarpersAndPlayersAmbush"]},
            {"id": "after_ambush", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận phục kích: Đội Harper cảm ơn và bàn giao Đèn Lồng Ánh Trăng", "check_label": "Sau trận chiến (61 câu)", "skill": None, "ability": None, "dc": None, "win": "Giữ Đèn Lồng giải thoát Tiên Pixie và tiến về Quán Trọ Ánh Đèn Cuối.", "lose": "—", "dialog_patterns": ["SCL_Drider_ThanksAfterAmbush"]},
        ],
    },
    {
        "encounter_id": "enc_scl_lastlight",
        "map_key": "SCL_Main_A",
        "title_vi": "Jaheira chặn cửa Quán Trọ Ánh Đèn Cuối",
        "title_en": "Jaheira — Last Light Inn Bridge Checkpoint",
        "encounter_type": "npc",
        "world_x": -28.2,
        "world_z": 129.4,
        "summary_vi": "Ngay đầu cầu bước vào Quán Trọ Ánh Đèn Cuối, Jaheira trói dây leo thẩm vấn bạn: đối thoại căng thẳng trước xung đột nhưng sẽ hóa giải hoàn toàn không có giao tranh nếu chứng minh được thiện chí.",
        "dialog_patterns": ["HAV_EnteringHaven_TadpoleCheckpoint"],
        "speaker_hint": "Jaheira",
        "speaker_internal": "S_Player_Jaheira",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Đối chất đầu cầu: Hóa giải nghi ngờ để vào Quán Trọ hòa bình (hoặc vùng dây leo khai chiến)", "check_label": "Trước nguy cơ giao tranh • Persuasion / Strength DC 14", "skill": "Persuasion", "ability": "Charisma", "dc": 14, "win": "Jaheira thu dây leo, mở cửa Quán Trọ hòa bình không có trận chiến nào.", "lose": "Giật đứt dây leo tấn công sẽ mở đầu trận chiến với toàn bộ phe Harper!", "dialog_patterns": ["HAV_EnteringHaven_TadpoleCheckpoint"]},
        ],
    },
    {
        "encounter_id": "enc_scl_moonrise",
        "map_key": "SCL_Main_A",
        "title_vi": "Diện kiến Tướng Quân Ketheric Thorm",
        "title_en": "Ketheric Thorm — Moonrise Towers Throne",
        "encounter_type": "monster",
        "world_x": -152.5,
        "world_z": -203.4,
        "summary_vi": "Tại đại sảnh Tháp Trăng Mọc, Ketheric Thorm phô diễn sự bất tử trước mặt bạn. Cuộc trà trộn căng thẳng trước đại chiến cuối Chương 2 (nếu lộ mặt sẽ kích hoạt giao tranh ngay giữa sảnh).",
        "dialog_patterns": ["MOO_Execution"],
        "speaker_hint": "Ketheric",
        "speaker_internal": "S_MOO_Ketheric",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Trà trộn đại sảnh: Phán xử đám Goblin dưới vỏ bọc Kẻ Mang Hồn Thật", "check_label": "Trước đại chiến • Persuasion / Wisdom DC 18", "skill": "Persuasion", "ability": "Charisma", "dc": 18, "win": "Giữ trọn vỏ bọc, tự do thám thính Tháp Trăng Mọc mà chưa nổ ra giao tranh.", "lose": "Tuyên chiến quá sớm giữa đại sảnh khi Ketheric vẫn còn bất tử!", "dialog_patterns": ["MOO_Execution"]},
            {"id": "stealth", "combat_phase": "pre_combat", "kind": "stealth", "label": "Dưới hầm ngục: Bàn kế hoạch vượt ngục ngầm cùng Wulbren trước khi đánh cai ngục", "check_label": "Trước trận vượt ngục • Stealth / Persuasion DC 15", "skill": "Stealth", "ability": "Dexterity", "dc": 15, "win": "Đưa búa cho Wulbren phá tường hậu trốn thoát êm thấm.", "lose": "Cai ngục phát hiện mở màn trận đánh dưới hầm ngục.", "dialog_patterns": ["MOO_Jailbreak_Wulbren"]},
        ],
    },
    {
        "encounter_id": "enc_cty_gortash",
        "map_key": "CTY_Main_A",
        "title_vi": "Cổng Basilisk — Lễ tấn phong Đại Công Tước Gortash",
        "title_en": "Lord Gortash — Basilisk Gate & Wyrm's Rock Coronation",
        "encounter_type": "npc",
        "world_x": 122.0,
        "world_z": -52.0,
        "summary_vi": "Giữa vòng vây Người Máy Thép tại lễ tấn phong, Gortash đề nghị lập hiệp ước đình chiến với bạn: có thể tạm bắt tay không đổ máu hoặc rút vũ khí mở màn trận đại chiến cực khó ngay giữa lễ đường!",
        "dialog_patterns": ["WYR_KillDirectorGortash_Ceremony"],
        "speaker_hint": "Gortash",
        "speaker_internal": "S_GLO_Gortash",
        "approaches": [
            {"id": "parley", "combat_phase": "pre_combat", "kind": "parley", "label": "Tại lễ tấn phong: Tạm ký hiệp ước hòa hoãn với Gortash (hoặc Tuyên chiến giữa dàn Steel Watch)", "check_label": "Trước trận chiến • Insight DC 16 (40 nút mở giao tranh nếu khiêu khích)", "skill": "Insight", "ability": "Wisdom", "dc": 16, "win": "Rời lễ đường an toàn không giao tranh, giữ mạng Công tước Ravengard.", "lose": "Chọn tấn công sẽ kích hoạt câu mở đầu trận chiến với Gortash & toàn bộ Steel Watch!", "dialog_patterns": ["WYR_KillDirectorGortash_Ceremony"]},
        ],
    },
    {
        "encounter_id": "enc_cty_minsc",
        "map_key": "CTY_Main_A",
        "title_vi": "Nhà Kiểm Đếm — Truy tìm & Chiêu mộ Minsc (& Boo)",
        "title_en": "The Counting House & Sewers — Recruiting Minsc & Boo",
        "encounter_type": "npc",
        "world_x": -103.6,
        "world_z": -181.2,
        "summary_vi": "Cuộc hội thoại chiêu mộ Minsc diễn ra NGAY SAU trận chiến dưới cống ngầm khi bạn dùng đòn đánh ngất (Non-Lethal) để giữ mạng anh khỏi sự khống chế của Kẻ Tuyệt Đối!",
        "dialog_patterns": ["Minsc_Recruitment"],
        "speaker_hint": "Minsc",
        "speaker_internal": "S_Player_Minsc",
        "approaches": [
            {"id": "recruit", "combat_phase": "post_combat", "kind": "parley", "label": "Sau trận đánh ngất Minsc: Thuyết phục Hoàng Đế mở khiên tâm linh cứu anh & đoàn tụ với Boo", "check_label": "Sau trận chiến (110 câu)", "skill": None, "ability": None, "dc": None, "win": "Minsc tỉnh táo lại, ôm chú chuột Boo và gia nhập đội ngũ!", "lose": "Nếu Hoàng Đế từ chối bảo vệ, Minsc hóa điên buộc phải chiến đấu tiếp.", "dialog_patterns": ["Minsc_Recruitment"]},
        ],
    },
    {
        "encounter_id": "enc_cty_orin",
        "map_key": "CTY_Main_A",
        "title_vi": "Orin Kẻ Đỏ Thẫm — Lối Xuống Đền Thờ Bhaal",
        "title_en": "Orin the Red — Temple of Bhaal",
        "encounter_type": "monster",
        "world_x": -22.0,
        "world_z": 26.0,
        "summary_vi": "Tại bàn tế Đền Thờ Bhaal: cuộc đàm phán cân não cứu con tin ngay trước khi bước vào trận quyết đấu sinh tử với Orin, tiếp nối bởi cắt cảnh định mệnh sau khi trận chiến khép lại!",
        "dialog_patterns": ["LOW_BhaalTemple_Orin"],
        "speaker_hint": "Orin",
        "speaker_internal": "S_GLO_Orin",
        "approaches": [
            {"id": "parley", "combat_phase": "combat_start", "kind": "combat", "label": "Trước & Mở đầu quyết đấu: Cứu mạng con tin trên bàn tế trước khi Orin hóa Slayer khai chiến", "check_label": "Trước & Mở đầu trận đấu trùm • Persuasion / Intimidation DC 25", "skill": "Persuasion", "ability": "Charisma", "dc": 25, "win": "Orin tha con tin và gầm vang câu mở đầu trận quyết đấu tay đôi với bạn!", "lose": "Orin sát hại con tin ngay trước khi trận chiến nổ ra.", "dialog_patterns": ["LOW_BhaalTemple_Orin"]},
            {"id": "post_bhaal", "combat_phase": "post_combat", "kind": "secret", "label": "Sau trận quyết đấu hạ Orin: Khước từ huyết thống sát thần Bhaal & được Withers hồi sinh", "check_label": "Sau trận chiến trùm Orin (71 câu)", "skill": None, "ability": None, "dc": None, "win": "Thoát khỏi lời nguyền Dục Vọng Hắc Ám mãi mãi trong khoảnh khắc hào hùng nhất Chương 3!", "lose": "—", "dialog_patterns": ["LOW_BhaalTemple_PostBattleDarkUrge_Resistance"]},
        ],
    },
    # === INTERACTIVE CAMP & LONG-REST ENCOUNTERS (CAMP_Main_A) ===
    {
        "encounter_id": "enc_camp_campfire",
        "map_key": "CAMP_Main_A",
        "title_vi": "🔥 Đống Lửa Trại & Túi Ngủ — Nghỉ Dài Qua Đêm",
        "title_en": "Campfire & Bedrolls — Long Rest & Nighttime Events",
        "encounter_type": "waypoint",
        "world_x": -10.4,
        "world_z": -7.5,
        "summary_vi": "Trung tâm sinh hoạt của cả đội. Sau khi đi dạo trò chuyện quanh các lều, hãy nghỉ ngơi tại đây để kích hoạt chuỗi cắt cảnh trước khi ngủ, biến cố nửa đêm và các giấc mơ cốt truyện!",
        "dialog_patterns": ["CAMP_FirstNight_AvD_PostEA"],
        "speaker_hint": "Dream Guardian",
        "speaker_internal": "",
        "approaches": [
            {"id": "first_night", "kind": "parley", "label": "Suy ngẫm trên túi ngủ đêm đầu tiên sau vụ rơi tàu", "check_label": "Trước khi ngủ (Chương 1)", "skill": None, "ability": None, "dc": None, "win": "Mở đoạn độc thoại nội tâm bên đống lửa đêm đầu.", "lose": "—", "dialog_patterns": ["CAMP_FirstNight_AvD_PostEA"]},
            {"id": "dream_intro", "kind": "secret", "label": "Bước vào giấc mơ gặp Người Bảo Hộ Trong Mộng", "check_label": "Giấc mơ Tinh Giới", "skill": None, "ability": None, "dc": None, "win": "Khám phá bí mật sức mạnh chặn đứng quá trình biến hình.", "lose": "—", "dialog_patterns": ["CAMP_DaisyIntro_AvD"]},
            {"id": "emperor_dream", "kind": "secret", "label": "Giấc mơ ký ức của Hoàng Đế & Công tước Stelmane", "check_label": "Giấc mơ Chương 3", "skill": None, "ability": None, "dc": None, "win": "Chứng kiến góc khuất thật sự của Hoàng Đế.", "lose": "—", "dialog_patterns": ["CAMP_DaisyStelmane_AvD"]},
        ],
    },
    {
        "encounter_id": "enc_camp_gale",
        "map_key": "CAMP_Main_A",
        "title_vi": "Gale — Lều Pháp Sư & Bếp Lửa",
        "title_en": "Gale's Tent — Wizard of Waterdeep",
        "encounter_type": "npc",
        "world_x": -8.8,
        "world_z": 10.0,
        "summary_vi": "Gale dựng lều cạnh bếp nấu ăn của trại, nghiên cứu sách phép và vật lộn với Quả Cầu Hủy Diệt Netherese trong lồng ngực.",
        "dialog_patterns": ["Gale_InParty2"],
        "speaker_hint": "Gale",
        "speaker_internal": "S_Player_Gale",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện tự do với Gale tại lều (271 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Hỏi thăm về Waterdeep, Mystra và tình hình nhóm.", "lose": "—", "dialog_patterns": ["Gale_InParty2"]},
            {"id": "topical", "kind": "parley", "label": "Bình luận của Gale theo tiến độ cốt truyện (373 câu)", "check_label": "Mạch game hiện tại", "skill": None, "ability": None, "dc": None, "win": "Nghe phản ứng của Gale sau từng biến cố lớn.", "lose": "—", "dialog_patterns": ["Gale_InParty2_Nested_TopicalGreetings"]},
            {"id": "weave", "kind": "secret", "label": "Đêm Gale hướng dẫn bạn chạm vào Mạng Lưới Ma Pháp (Weave)", "check_label": "Arcana / Insight DC 10", "skill": "Arcana", "ability": "Intelligence", "dc": 10, "win": "Kết nối tâm trí với Gale qua dòng chảy phép thuật của Mystra.", "lose": "Dòng ma pháp tan biến.", "dialog_patterns": ["CAMP_Gale_CRD_SpellTeaching2"]},
            {"id": "stars", "kind": "secret", "label": "Đêm ngắm bầu trời sao ảo ảnh cùng Gale (Chương 3)", "check_label": "Cắt cảnh đêm khuya", "skill": None, "ability": None, "dc": None, "win": "Tâm sự đêm sinh tử trước trận chiến cuối.", "lose": "—", "dialog_patterns": ["CAMP_GalesLastNightAlive_SD_ROM"]},
        ],
    },
    {
        "encounter_id": "enc_camp_shadowheart",
        "map_key": "CAMP_Main_A",
        "title_vi": "Shadowheart — Lều Nữ Tu Sĩ & Khối Cổ Vật",
        "title_en": "Shadowheart's Tent — Mysterious Artefact",
        "encounter_type": "npc",
        "world_x": 5.5,
        "world_z": -1.0,
        "summary_vi": "Tại góc lều yên tĩnh, Shadowheart cầu nguyện và canh giữ Khối Lăng Kính Tinh Giới. Nơi diễn ra những tâm sự sâu kín nhất về ký ức bị xóa sạch của cô.",
        "dialog_patterns": ["ShadowHeart_InParty2"],
        "speaker_hint": "Shadowheart",
        "speaker_internal": "S_Player_ShadowHeart",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện tự do với Shadowheart tại lều (322 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Tìm hiểu về đức tin, hoa lan đêm và nỗi sợ sói.", "lose": "—", "dialog_patterns": ["ShadowHeart_InParty2"]},
            {"id": "topical", "kind": "parley", "label": "Bình luận theo tiến độ cốt truyện (368 câu)", "check_label": "Mạch game hiện tại", "skill": None, "ability": None, "dc": None, "win": "Nghe suy nghĩ của Shadowheart qua từng chặng đường.", "lose": "—", "dialog_patterns": ["Shadowheart_InParty_Nested_TopicalGreetings"]},
            {"id": "party_wine", "kind": "secret", "label": "Uống rượu đêm khuya trên vách đá cùng Shadowheart", "check_label": "Đêm tiệc mừng", "skill": None, "ability": None, "dc": None, "win": "Mở đầu tuyến tình cảm lãng mạn với Shadowheart.", "lose": "—", "dialog_patterns": ["CAMP_GoblinHuntTieflingCelebration_CRD_Shadowheart"]},
            {"id": "tears", "kind": "secret", "label": "An ủi giọt nước mắt đêm khuya của Shadowheart (Chương 3)", "check_label": "Cắt cảnh đêm khuya", "skill": None, "ability": None, "dc": None, "win": "Đồng hành cùng cô vượt qua nỗi đau mất cha mẹ / đức tin.", "lose": "—", "dialog_patterns": ["CAMP_Shadowheart_DaughterTears_SD"]},
        ],
    },
    {
        "encounter_id": "enc_camp_astarion",
        "map_key": "CAMP_Main_A",
        "title_vi": "Astarion — Lều Đỏ Góc Khuất Vách Đá",
        "title_en": "Astarion's Tent — Secluded Alcove",
        "encounter_type": "npc",
        "world_x": -28.6,
        "world_z": -4.0,
        "summary_vi": "Lều của Astarion nằm tách biệt dưới bóng vách đá với tấm gương soi mà anh chẳng bao giờ thấy được phản chiếu của chính mình.",
        "dialog_patterns": ["Astarion_InParty2"],
        "speaker_hint": "Astarion",
        "speaker_internal": "S_Player_Astarion",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện tự do với Astarion tại lều (703 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Đàm đạo đầy châm biếm về tự do, quyền lực và Cazador.", "lose": "—", "dialog_patterns": ["Astarion_InParty2"]},
            {"id": "bite_night", "kind": "ambush", "label": "Sự kiện nửa đêm: Astarion lén hút máu khi bạn đang ngủ", "check_label": "Persuasion / Constitution DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Giữ mạng sống và thiết lập lòng tin với Astarion.", "lose": "Bị hút cạn máu nếu không ngăn anh ta dừng lại!", "dialog_patterns": ["CAMP_AstarionHunger_SCO_Companion"]},
            {"id": "scars", "kind": "secret", "label": "Phác lại vết sẹo cổ ngữ Địa Ngục trên lưng Astarion", "check_label": "Perception / Arcana DC 12", "skill": "Perception", "ability": "Wisdom", "dc": 12, "win": "Giúp Astarion lần đầu tiên 'nhìn thấy' giao ước khắc trên lưng.", "lose": "Nét vẽ chưa trọn vẹn.", "dialog_patterns": ["CAMP_Astarion_CRD_ScarReading"]},
            {"id": "after_cazador", "kind": "secret", "label": "Đêm sau khi kết liễu Cazador (Nghi Lễ Đen)", "check_label": "Cắt cảnh đêm Chương 3", "skill": None, "ability": None, "dc": None, "win": "Kết thúc trọn vẹn tuyến tâm lý của Astarion.", "lose": "—", "dialog_patterns": ["CAMP_Astarion_SD_ROM_BlackMassAftermath"]},
        ],
    },
    {
        "encounter_id": "enc_camp_laezel",
        "map_key": "CAMP_Main_A",
        "title_vi": "Lae'zel — Lều Chiến Binh & Đá Mài Kiếm",
        "title_en": "Lae'zel's Tent — Githyanki Grindstone",
        "encounter_type": "npc",
        "world_x": -27.5,
        "world_z": -27.0,
        "summary_vi": "Lae'zel liên tục mài sắc thanh trường kiếm bạc bên lều, luôn trong tư thế sẵn sàng chiến đấu hoặc tra khảo về phương thức thanh lọc Githyanki.",
        "dialog_patterns": ["Laezel_InParty2"],
        "speaker_hint": "Lae'zel",
        "speaker_internal": "S_Player_Laezel",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện tự do với Lae'zel tại lều (302 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Bàn chiến lược và quan điểm thẳng thắn của Lae'zel.", "lose": "—", "dialog_patterns": ["Laezel_InParty2"]},
            {"id": "questions", "kind": "parley", "label": "Hỏi sâu về nền văn minh Tinh Giới Githyanki (487 câu)", "check_label": "Kho câu hỏi mở rộng", "skill": None, "ability": None, "dc": None, "win": "Hiểu rõ về Tu'narath, rồng đỏ và Vlaakith.", "lose": "—", "dialog_patterns": ["Laezel_InParty2_Nested_DefaultQuestionBank"]},
            {"id": "sh_fight", "kind": "combat", "label": "Biến cố nửa đêm: Xung đột sinh tử với Shadowheart vì Khối Cổ Vật", "check_label": "Persuasion DC 10", "skill": "Persuasion", "ability": "Charisma", "dc": 10, "win": "Hòa giải thành công, giữ mạng cả hai đồng đội chủ lực!", "lose": "Một trong hai người ngã xuống ngay tại trại.", "dialog_patterns": ["CAMP_Shadowheart_IVB_CFM_LaezelFight"]},
            {"id": "vlaakith", "kind": "secret", "label": "Đêm Nữ hoàng Vlaakith hiện hình phán xét tại trại", "check_label": "Biến cố nửa đêm", "skill": None, "ability": None, "dc": None, "win": "Bước ngoặt thức tỉnh đức tin của Lae'zel.", "lose": "—", "dialog_patterns": ["CAMP_Laezel_VlaakithVisit_CFM_LaezelCom"]},
        ],
    },
    {
        "encounter_id": "enc_camp_wyll",
        "map_key": "CAMP_Main_A",
        "title_vi": "Wyll — Lều Kiếm Sĩ Biên Cương Bên Bến Thuyền",
        "title_en": "Wyll's Tent — The Blade of Frontiers",
        "encounter_type": "npc",
        "world_x": -17.6,
        "world_z": 19.0,
        "summary_vi": "Wyll đóng trại gần bến thuyền ven sông, nơi anh nhớ về thành Baldur's Gate, người cha Ravengard và cái giá của bản khế ước với Mizora.",
        "dialog_patterns": ["Wyll_InParty2"],
        "speaker_hint": "Wyll",
        "speaker_internal": "S_Player_Wyll",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện tự do với Wyll tại lều (267 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Nghe chuyện săn quỷ và quá khứ bị trục xuất khỏi quê hương.", "lose": "—", "dialog_patterns": ["Wyll_InParty2"]},
            {"id": "topical", "kind": "parley", "label": "Bình luận theo tiến độ cốt truyện (402 câu)", "check_label": "Mạch game hiện tại", "skill": None, "ability": None, "dc": None, "win": "Chia sẻ góc nhìn hiệp nghĩa của Wyll.", "lose": "—", "dialog_patterns": ["Wyll_InParty2_Nested_TopicalGreetings"]},
            {"id": "dance", "kind": "secret", "label": "Vũ điệu dưới ánh trăng bên đống lửa cùng Wyll", "check_label": "Performance DC 10", "skill": "Performance", "ability": "Charisma", "dc": 10, "win": "Khoảnh khắc khiêu vũ lãng mạn nhất Chương 2.", "lose": "Vấp bước chân hài hước nhưng vẫn ấm áp.", "dialog_patterns": ["CAMP_Wyll_SD_HavenRomance_ROM"]},
        ],
    },
    {
        "encounter_id": "enc_camp_karlach",
        "map_key": "CAMP_Main_A",
        "title_vi": "Karlach — Lều Bãi Cát Bờ Sông & Gấu Bông Clive",
        "title_en": "Karlach's Tent — Riverside Sandbank",
        "encounter_type": "npc",
        "world_x": 0.0,
        "world_z": 27.0,
        "summary_vi": "Karlach chọn dựng lều sát mép nước mát lạnh để hạ nhiệt cho Động Cơ Địa Ngục rực cháy trong ngực, cạnh chú gấu nhồi bông Clive.",
        "dialog_patterns": ["Karlach_InParty"],
        "speaker_hint": "Karlach",
        "speaker_internal": "S_Player_Karlach",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện tự do với Karlach tại lều (489 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Tràn ngập năng lượng tích cực và khát vọng sống.", "lose": "—", "dialog_patterns": ["Karlach_InParty"]},
            {"id": "topical", "kind": "parley", "label": "Bình luận theo tiến độ cốt truyện (521 câu)", "check_label": "Mạch game hiện tại", "skill": None, "ability": None, "dc": None, "win": "Nghe Karlach chia sẻ cảm xúc từ Avernus tới Gortash.", "lose": "—", "dialog_patterns": ["Karlach_InParty_Nested_TopicalGreetings"]},
            {"id": "heart", "kind": "secret", "label": "Đêm Karlach lần đầu chạm được vào người thương sau khi rèn tim", "check_label": "Cắt cảnh đêm Chương 2", "skill": None, "ability": None, "dc": None, "win": "Khoảnh khắc xúc động khi ngọn lửa trên da cô dịu xuống.", "lose": "—", "dialog_patterns": ["CAMP_Karlach_SD_ROM_ForgingOfTheHeart"]},
            {"id": "date", "kind": "secret", "label": "Karlach rủ bạn đi ăn tối hẹn hò tại Baldur's Gate", "check_label": "Hẹn hò Chương 3", "skill": None, "ability": None, "dc": None, "win": "Buổi tối hẹn hò bình dị và sâu sắc nhất game.", "lose": "—", "dialog_patterns": ["CAMP_Karlach_CRD_ROM_Date"]},
        ],
    },
    {
        "encounter_id": "enc_camp_withers",
        "map_key": "CAMP_Main_A",
        "title_vi": "Withers — Phế Tích Đá Cổ Bên Kia Suối",
        "title_en": "Withers — Ancient Stone Ruins Across the Stream",
        "encounter_type": "secret_event",
        "world_x": 34.1,
        "world_z": -27.0,
        "summary_vi": "Bước qua cây cầu gỗ bắc ngang con suối nhỏ, Withers trầm mặc đứng trong phế tích cổ xưa, nắm giữ Sổ Sinh Tử để hồi sinh đồng đội và tái tạo vận mệnh.",
        "dialog_patterns": ["CAMP_Jergal"],
        "speaker_hint": "Withers",
        "speaker_internal": "",
        "approaches": [
            {"id": "withers", "kind": "parley", "label": "Trò chuyện với Withers (Hồi sinh, Đổi hệ phái & Thuê lính)", "check_label": "276 câu thoại", "skill": None, "ability": None, "dc": None, "win": "Sử dụng dịch vụ của Hộ mệnh Sinh Tử.", "lose": "—", "dialog_patterns": ["CAMP_Jergal"]},
            {"id": "oathbreaker", "kind": "secret", "label": "Gặp Hiệp Sĩ Phá Lời Thề (Oathbreaker Knight)", "check_label": "Nhánh Hiệp sĩ Thánh chiến", "skill": None, "ability": None, "dc": None, "win": "Thức tỉnh hệ phái Oathbreaker hoặc chuộc lại lời thề.", "lose": "—", "dialog_patterns": ["CAMP_OathbreakerKnight"]},
            {"id": "arabella", "kind": "parley", "label": "Withers trò chuyện và an ủi cô bé Arabella tại trại", "check_label": "Nhánh Chương 2", "skill": None, "ability": None, "dc": None, "win": "Chứng kiến nét nhân từ hiếm hoi của Withers.", "lose": "—", "dialog_patterns": ["CAMP_ArabellaPowers_ThreeWay_ArabellaJergal"]},
        ],
    },
    {
        "encounter_id": "enc_camp_volo",
        "map_key": "CAMP_Main_A",
        "title_vi": "Thi sĩ Volo — Ghi Chép Sử Thi & 'Phẫu Thuật' Mắt",
        "title_en": "Volo — Chronicler & Amateur Surgeon",
        "encounter_type": "npc",
        "world_x": -18.7,
        "world_z": 3.0,
        "summary_vi": "Nhà du hành Volothamp Geddarm luôn phóng đại chiến tích của bạn thêm vài con rồng đồng, và sẵn sàng cầm que nhọn... chọc mắt bạn tìm ấu trùng!",
        "dialog_patterns": ["CAMP_Volo"],
        "speaker_hint": "Volo",
        "speaker_internal": "",
        "approaches": [
            {"id": "talk", "kind": "parley", "label": "Nghe Volo kể chuyện và ghi chép chiến công tại trại", "check_label": "Hội thoại Trại", "skill": None, "ability": None, "dc": None, "win": "Trao đổi tin tức khắp Duyên Hải Kiếm.", "lose": "—", "dialog_patterns": ["CAMP_Volo"]},
            {"id": "eye_surgery", "kind": "trap", "label": "Nằm lên ghế cho Volo dùng que chọc băng gắp ấu trùng!", "check_label": "Thử thách thần kinh thép", "skill": None, "ability": None, "dc": None, "win": "Mất một mắt thật nhưng nhận Con Mắt Giả nhìn thấu Tàng Hình vĩnh viễn!", "lose": "Bỏ chạy giữa chừng.", "dialog_patterns": ["CAMP_VoloOperation"]},
        ],
    },
    {
        "encounter_id": "enc_camp_pets",
        "map_key": "CAMP_Main_A",
        "title_vi": "Chú Chó Scratch & Gấu Cú Con — Bãi Cỏ Xanh",
        "title_en": "Scratch & the Owlbear Cub",
        "encounter_type": "npc",
        "world_x": 9.9,
        "world_z": 10.0,
        "summary_vi": "Hai người bạn bốn chân đáng yêu nhất trại luôn chạy nhảy quấn quýt trên bãi cỏ, mang lại tiếng cười bình yên sau những trận đánh đẫm máu.",
        "dialog_patterns": ["CAMP_Courier_Dog"],
        "speaker_hint": "Scratch",
        "speaker_internal": "",
        "approaches": [
            {"id": "scratch", "kind": "parley", "label": "Gãi đầu & chơi ném bóng cùng chú chó Scratch", "check_label": "Animal Handling", "skill": "AnimalHandling", "ability": "Wisdom", "dc": 5, "win": "Scratch vẫy đuôi tặng túi quà nhỏ nhặt được quanh trại.", "lose": "—", "dialog_patterns": ["CAMP_Courier_Dog"]},
            {"id": "owlbear", "kind": "parley", "label": "Cho ăn & băng bó bàn chân bị thương cho Gấu Cú Con", "check_label": "Animal Handling / Medicine DC 10", "skill": "AnimalHandling", "ability": "Wisdom", "dc": 10, "win": "Gấu Cú Con tin tưởng ở lại trại mãi mãi.", "lose": "Gấu Cú Con hoảng sợ chạy trốn vào rừng.", "dialog_patterns": ["CAMP_OwlbearCub_CRD_2"]},
            {"id": "two_friends", "kind": "secret", "label": "Đêm Scratch nằm cạnh trấn an Gấu Cú Con khỏi cơn ác mộng", "check_label": "Speak with Animals", "skill": None, "ability": None, "dc": None, "win": "Mở khóa thành tựu đôi bạn thân tại trại!", "lose": "—", "dialog_patterns": ["CAMP_OwlbearCub_CFM_Dog"]},
        ],
    },
    {
        "encounter_id": "enc_camp_halsin",
        "map_key": "CAMP_Main_A",
        "title_vi": "Halsin — Lều Đại Druid Rừng Sồi",
        "title_en": "Halsin's Tent — Archdruid of Oak Father",
        "encounter_type": "npc",
        "world_x": 2.2,
        "world_z": -16.5,
        "summary_vi": "Đại Druid Halsin chạm khắc tượng vịt gỗ bên lều, trăn trở về sự cân bằng của thiên nhiên và lời nguyền hắc ám đang đè nặng lên vùng Reithwin.",
        "dialog_patterns": ["Halsin_InParty"],
        "speaker_hint": "Halsin",
        "speaker_internal": "S_GLO_Halsin",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện cùng Halsin khi đã là đồng đội (384 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Đàm đạo về thiên nhiên, Thaniel và thành phố quá tải.", "lose": "—", "dialog_patterns": ["Halsin_InParty"]},
            {"id": "camp_early", "kind": "parley", "label": "Trò chuyện với Halsin khi ông vừa tới trú tại trại (242 câu)", "check_label": "Hội thoại Chương 1-2", "skill": None, "ability": None, "dc": None, "win": "Nghe chỉ dẫn đường xuống Thế Giới Ngầm và Đèo Núi.", "lose": "—", "dialog_patterns": ["CAMP_Halsin2"]},
        ],
    },
    {
        "encounter_id": "enc_camp_jaheira",
        "map_key": "CAMP_Main_A",
        "title_vi": "Jaheira — Lều Thủ Lĩnh Hội Harper",
        "title_en": "Jaheira's Tent — High Harper",
        "encounter_type": "npc",
        "world_x": 10.5,
        "world_z": -16.0,
        "summary_vi": "Nữ chiến binh Bán Elf từng sát cánh bên Bhaalspawn huyền thoại thế kỷ trước nay đồng hành cùng bạn bảo vệ thành Baldur's Gate.",
        "dialog_patterns": ["Jaheira_InParty"],
        "speaker_hint": "Jaheira",
        "speaker_internal": "S_Player_Jaheira",
        "approaches": [
            {"id": "inparty", "kind": "parley", "label": "Trò chuyện với Jaheira tại lều (191 câu)", "check_label": "Hội thoại Lều trại", "skill": None, "ability": None, "dc": None, "win": "Nghe chuyện xưa về Khalid, các con nuôi và mạng lưới Harper.", "lose": "—", "dialog_patterns": ["Jaheira_InParty"]},
            {"id": "topical", "kind": "parley", "label": "Nhận định sắc sảo của Jaheira theo mạch cốt truyện (273 câu)", "check_label": "Mạch game Chương 2-3", "skill": None, "ability": None, "dc": None, "win": "Kinh nghiệm dày dạn trước âm mưu giáo phái Tuyệt Đối.", "lose": "—", "dialog_patterns": ["Jaheira_InParty_Nested_TopicalGreetings"]},
        ],
    },
    {
        "encounter_id": "enc_camp_minsc",
        "map_key": "CAMP_Main_A",
        "title_vi": "Minsc & Boo (+ Minthara) — Lều Chiến Hào",
        "title_en": "Minsc & Boo / Minthara's Tent",
        "encounter_type": "npc",
        "world_x": -12.5,
        "world_z": -22.5,
        "summary_vi": "Góc lều dành cho những đồng đội gia nhập sau những ngã rẽ lớn: tráng sĩ Minsc cùng chú chuột thần Boo, hoặc nữ tư lệnh Drow Minthara.",
        "dialog_patterns": ["Minsc_InParty"],
        "speaker_hint": "Minsc",
        "speaker_internal": "S_Player_Minsc",
        "approaches": [
            {"id": "minsc", "kind": "parley", "label": "Trò chuyện hào sảng cùng Minsc & Boo (326 câu)", "check_label": "Hội thoại Minsc", "skill": None, "ability": None, "dc": None, "win": "Nghe lời khuyên khôn ngoan bất ngờ từ Boo!", "lose": "—", "dialog_patterns": ["Minsc_InParty"]},
            {"id": "minsc_personal", "kind": "parley", "label": "Kho câu hỏi sâu về quá khứ Rashemen của Minsc (441 câu)", "check_label": "Tâm sự mở rộng", "skill": None, "ability": None, "dc": None, "win": "Hỏi về phù thủy Dynaheir, Jaheira và thời bị hóa đá.", "lose": "—", "dialog_patterns": ["Minsc_InParty_Nested_PersonalQuestions"]},
            {"id": "minthara", "kind": "secret", "label": "Trò chuyện cùng Nữ tư lệnh Drow Minthara tại trại (354 câu)", "check_label": "Nhánh chiêu mộ Minthara", "skill": None, "ability": None, "dc": None, "win": "Đối thoại sắc lạnh về Menzoberranzan, Orin và tham vọng quyền lực.", "lose": "—", "dialog_patterns": ["Minthara_InParty"]},
        ],
    },
    {
        "encounter_id": "enc_camp_mizora",
        "map_key": "CAMP_Main_A",
        "title_vi": "Mizora & Khách Quý Tại Trại (Isobel, Aylin, Ravengard)",
        "title_en": "Camp Visitors — Mizora, Isobel, Dame Aylin & Duke Ravengard",
        "encounter_type": "secret_event",
        "world_x": -24.0,
        "world_z": 12.0,
        "summary_vi": "Những nhân vật định mệnh ghé thăm và lưu lại trại của bạn xuyên suốt hành trình từ Chương 1 đến Chương 3.",
        "dialog_patterns": ["CAMP_Mizora"],
        "speaker_hint": "Mizora",
        "speaker_internal": "",
        "approaches": [
            {"id": "mizora", "kind": "parley", "label": "Đấu trí điều khoản khế ước với Ác quỷ Mizora (397 câu)", "check_label": "Hội thoại Mizora", "skill": None, "ability": None, "dc": None, "win": "Tìm kẽ hở giải phóng Wyll khỏi xiềng xích Avernus.", "lose": "—", "dialog_patterns": ["CAMP_Mizora"]},
            {"id": "isobel_aylin", "kind": "parley", "label": "Trò chuyện với Nữ tu Isobel & Dame Aylin (Nightsong)", "check_label": "Đồng minh Chương 2-3", "skill": None, "ability": None, "dc": None, "win": "Đoàn tụ đôi uyên ương Selûne tại trại của nhóm.", "lose": "—", "dialog_patterns": ["CAMP_Isobel"]},
            {"id": "ravengard", "kind": "parley", "label": "Trò chuyện với Đại Công tước Ulder Ravengard (358 câu)", "check_label": "Sau giải cứu Ngai Sắt", "skill": None, "ability": None, "dc": None, "win": "Hòa giải cha con Wyll và mở lối tìm Rồng Đồng Ansur!", "lose": "—", "dialog_patterns": ["CAMP_Ravengard"]},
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


_POST_COMBAT_DLG_RE = re.compile(
    r"(?:postcombat|aftercombat|afterfight|afterbattle|postbattle|postfight|_victory|defeated|afterambush|thanksafterambush|afterko|raidingparty_confrontation|wolfpens_halsinsbear_aftercombat|_followup)",
    re.I,
)
_POST_COMBAT_SYNOPSIS_RE = re.compile(
    r"(?:\bafter (?:the |their )?(?:fight|combat|battle|ambush|defeating|fighting off)\b|\bpost[- ]combat\b|\bonce .* is defeated\b)",
    re.I,
)


def _infer_dialog_combat_phase(conn: sqlite3.Connection, dialog_uuid: str, dialog_name: str = "", synopsis: str = "") -> str:
    if not dialog_uuid:
        return "no_combat"
    if not dialog_name:
        drow = conn.execute("SELECT name, synopsis FROM dialogs WHERE dialog_uuid = ?", (dialog_uuid,)).fetchone()
        if drow:
            dialog_name = drow["name"] or ""
            synopsis = synopsis or (drow["synopsis"] or "")
    if _POST_COMBAT_DLG_RE.search(dialog_name) or _POST_COMBAT_SYNOPSIS_RE.search(synopsis):
        return "post_combat"
    combat_nodes = conn.execute(
        "SELECT COUNT(*) FROM dialog_nodes WHERE dialog_uuid = ? AND consequences_json LIKE '%\"combat\"%'",
        (dialog_uuid,),
    ).fetchone()[0]
    if combat_nodes > 0:
        return "pre_combat"
    return "no_combat"


def populate_maps_and_encounters(conn: sqlite3.Connection) -> tuple[int, int]:
    """Populate maps_2d, map_encounters & map_books aligned with real BG3 Act maps."""
    has_worldmap = (MAPS_DIR / "BG3_Worldmap_A.png").is_file()
    has_bg = (MAPS_DIR / "worldMap_bg.png").is_file()

    for m in REGION_MAPS:
        img = m["image_url"]
        act_png_name = Path(img).name
        if not (MAPS_DIR / act_png_name).is_file():
            fb = m.get("fallback_image_url", "")
            if fb.endswith("BG3_Worldmap_A.png") and has_worldmap:
                img = fb
            elif fb.endswith("worldMap_bg.png") and has_bg:
                img = fb
            else:
                img = ""
        waypoints_payload = json.dumps(
            {
                "catalog_version": CATALOG_VERSION,
                "start_point": m.get("start_point") or {},
            },
            ensure_ascii=False,
        )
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
                display_name_en=excluded.display_name_en,
                world_min_x=excluded.world_min_x,
                world_max_x=excluded.world_max_x,
                world_min_z=excluded.world_min_z,
                world_max_z=excluded.world_max_z,
                img_width=excluded.img_width,
                img_height=excluded.img_height,
                waypoints_json=excluded.waypoints_json,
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
                waypoints_payload,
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
            if not ap_copy.get("combat_phase"):
                ap_copy["combat_phase"] = (
                    "combat_start"
                    if ap_copy.get("kind") == "combat"
                    else _infer_dialog_combat_phase(conn, ap_copy["dialog_uuid"])
                )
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
        if mk == "CAMP_Main_A":
            continue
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
            auto_phase = _infer_dialog_combat_phase(
                conn,
                dlg_row["dialog_uuid"],
                dlg_row["name"],
                syn_en,
            )
            ap = [{
                "id": "talk",
                "combat_phase": auto_phase,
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

    # Seed real in-world collectible & readable BG3 Books, Letters, Journals & Tablets per Act
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS map_books (
            book_id TEXT PRIMARY KEY,
            map_key TEXT NOT NULL,
            book_kind TEXT NOT NULL DEFAULT 'book',
            title_handle TEXT NOT NULL DEFAULT '',
            title_fallback_en TEXT NOT NULL DEFAULT '',
            title_fallback_vi TEXT NOT NULL DEFAULT '',
            content_handle TEXT NOT NULL,
            world_x REAL NOT NULL,
            world_y REAL NOT NULL DEFAULT 0.0,
            world_z REAL NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_map_books_map ON map_books(map_key)")
    seed_path = Path(__file__).resolve().parent / "map_books_seed.json"
    if seed_path.is_file():
        try:
            seed_books = json.loads(seed_path.read_text(encoding="utf-8"))
            conn.execute("DELETE FROM map_books")
            conn.executemany(
                """
                INSERT OR REPLACE INTO map_books(
                    book_id, map_key, book_kind, title_handle,
                    title_fallback_en, title_fallback_vi, content_handle,
                    world_x, world_y, world_z
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        b["book_id"],
                        b["map_key"],
                        b.get("book_kind", "book"),
                        b.get("title_handle", ""),
                        b.get("title_fallback_en", ""),
                        b.get("title_fallback_vi", ""),
                        b["content_handle"],
                        float(b["world_x"]),
                        float(b.get("world_y", 0.0)),
                        float(b["world_z"]),
                    )
                    for b in seed_books
                ],
            )
        except Exception:
            pass

    conn.commit()
    return len(REGION_MAPS), enc_count
