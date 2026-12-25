"""Chronological BG3 Camp & Long-Rest Storyline Catalog (Evening Tent Reactions + Before-Sleep/Dream Cutscenes)."""

from __future__ import annotations

import sqlite3

# 10 Chronological Story Nights spanning Act 1 -> Act 2 -> Act 3
# Each Night defines:
#   - evening_reactions: list of {encounter_id, badge_label, title_vi, dialog_name, summary_vi}
#     -> lights up golden "!" markers over those companions during Evening phase at Camp!
#   - sleep_events: list of {id, title_vi, kind_label, dialog_name, speaker_hint, summary_vi, is_primary, origin_hint}
#     -> triggered when the player clicks the Central Campfire / "Đi ngủ (Nghỉ dài)" before falling asleep!
CAMP_STORY_NIGHTS: list[dict] = [
    {
        "night_id": "night_01_crash",
        "order": 1,
        "act_label": "Chương 1 • Đêm 1",
        "title_vi": "Đêm đầu tiên sau vụ rơi tàu Nautiloid",
        "subtitle_vi": "Cả nhóm dựng trại bên bờ sông, hoang mang về ký sinh trùng Illithid trong đầu.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_gale",
                "title_vi": "Gale soi bóng bên lửa trại ('Go to Hell')",
                "dialog_name": "Gale_InParty2_Nested_TopicalGreetings",
                "summary_vi": "Gale trò chuyện về hoàn cảnh kỳ quặc của cả nhóm và những ngày đếm ngược biến đổi.",
            },
            {
                "encounter_id": "enc_camp_shadowheart",
                "title_vi": "Shadowheart cảnh giác ôm chặt Khối Cổ Vật",
                "dialog_name": "Shadowheart_InParty_Nested_TopicalGreetings",
                "summary_vi": "Shadowheart nhắc nhở cả nhóm phải sớm tìm người chữa trị trước khi quá muộn.",
            },
            {
                "encounter_id": "enc_camp_laezel",
                "title_vi": "Lae'zel thúc giục tìm Trại Ấp Githyanki",
                "dialog_name": "Laezel_InParty2_Nested_TopicalGreetings",
                "summary_vi": "Lae'zel khẳng định chỉ máy Thanh Lọc Zaith'isk của tộc Gith mới cứu được cả bọn.",
            },
        ],
        "sleep_events": [
            {
                "id": "n1_first_night",
                "title_vi": "Trằn trọc trên túi ngủ — Suy ngẫm đêm đầu tiên",
                "kind_label": "Trước khi ngủ",
                "dialog_name": "CAMP_FirstNight_AvD_PostEA",
                "speaker_hint": "Người Dẫn Truyện",
                "summary_vi": "Bạn nằm xuống túi ngủ bên đống lửa nhưng không sao chợp mắt được, hồi tưởng lại toàn bộ biến cố trên tàu Nautiloid.",
                "is_primary": True,
            },
        ],
    },
    {
        "night_id": "night_02_astarion_bite",
        "order": 2,
        "act_label": "Chương 1 • Đêm 2",
        "title_vi": "Cơn khát lúc nửa đêm — Bí mật Ma cà rồng của Astarion",
        "subtitle_vi": "Khi cả trại đã say ngủ, một bóng đen lặng lẽ cúi xuống cổ bạn...",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_astarion",
                "title_vi": "Astarion có vẻ bồn chồn và xanh xao bất thường",
                "dialog_name": "Astarion_InParty2_Nested_TopicalGreetings",
                "summary_vi": "Astarion cố giấu cơn đói cồn cào bằng nụ cười nhếch mép quen thuộc trước giờ đi ngủ.",
            },
            {
                "encounter_id": "enc_camp_withers",
                "title_vi": "Withers xuất hiện nơi Phế tích Đá cổ",
                "dialog_name": "CAMP_Jergal",
                "summary_vi": "Hộ mệnh của cái chết hỏi bạn câu hỏi triết học về giá trị của một sinh mạng phàm nhân.",
            },
        ],
        "sleep_events": [
            {
                "id": "n2_bite_companion",
                "title_vi": "Giật mình tỉnh giấc — Astarion nhe nanh định hút máu bạn!",
                "kind_label": "Sự kiện nửa đêm",
                "dialog_name": "CAMP_AstarionHunger_SCO_Companion",
                "speaker_hint": "Astarion",
                "summary_vi": "Bạn choàng tỉnh thấy Astarion đang cúi sát cổ mình. Bạn có thể cho phép anh ta hút máu, thuyết phục dừng lại hoặc đóng cọc gỗ!",
                "is_primary": True,
            },
            {
                "id": "n2_bite_avatar",
                "title_vi": "(Nếu bạn nhập vai Astarion) Cơn ác mộng về Cazador & Cơn khát máu",
                "kind_label": "Giấc mơ Origin Astarion",
                "dialog_name": "CAMP_AstarionHunger_IVB_SCO_Avatar_Choice",
                "speaker_hint": "Astarion",
                "summary_vi": "Nhập vai Astarion: mơ thấy chúa tể Cazador và quyết định có lén hút máu một đồng đội đang ngủ hay không.",
                "is_primary": False,
                "origin_hint": "astarion",
            },
        ],
    },
    {
        "night_id": "night_03_artefact_climax",
        "order": 3,
        "act_label": "Chương 1 • Đêm 3",
        "title_vi": "Lưỡi dao trong bóng tối — Xung đột Shadowheart & Lae'zel",
        "subtitle_vi": "Bí mật về Khối Lăng Kính Githyanki đẩy hai nữ chiến binh tới bờ vực đổ máu.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_astarion",
                "title_vi": "Astarion phân trần vào sáng sau đêm lộ thân phận Ma cà rồng",
                "dialog_name": "CAMP_AstarionHungerC_CRD_Astarion_MorningAfter",
                "summary_vi": "Cuộc trò chuyện sau đêm Astarion hút máu: thỏa thuận quy tắc săn mồi từ nay về sau.",
            },
            {
                "encounter_id": "enc_camp_volo",
                "title_vi": "Volo đề nghị 'phẫu thuật' móc ấu trùng bằng que chọc băng!",
                "dialog_name": "CAMP_VoloOperation",
                "summary_vi": "Thi sĩ Volo tự tin có thể gắp ký sinh trùng qua hốc mắt bạn — đổi lại Con Mắt Tàng Hình huyền thoại.",
            },
            {
                "encounter_id": "enc_camp_gale",
                "title_vi": "Gale dạy bạn cảm nhận Mạng Lưới Ma Pháp (Weave)",
                "dialog_name": "CAMP_Gale_CRD_SpellTeaching2",
                "summary_vi": "Gale triệu hồi ảo ảnh nữ thần Mystra và hướng dẫn bạn chạm vào dòng chảy phép thuật trong đêm.",
            },
        ],
        "sleep_events": [
            {
                "id": "n3_sh_lz_fight",
                "title_vi": "Shadowheart kề dao vào cổ Lae'zel lúc nửa đêm!",
                "kind_label": "Biến cố trước bình minh",
                "dialog_name": "CAMP_Shadowheart_IVB_CFM_LaezelFight",
                "speaker_hint": "Shadowheart & Lae'zel",
                "summary_vi": "Lae'zel đòi quyết đấu vì Khối Cổ Vật, và Shadowheart bất ngờ khống chế cô trong đêm. Bạn phải đứng ra hòa giải hoặc chọn phe!",
                "is_primary": True,
            },
        ],
    },
    {
        "night_id": "night_04_dream_visitor",
        "order": 4,
        "act_label": "Chương 1 • Đêm 4",
        "title_vi": "Cơn sốt biến đổi & Người Bảo Hộ Trong Mộng",
        "subtitle_vi": "Triệu chứng biến thành Illithid ập đến, nhưng một bóng hình bí ẩn xuất hiện trong giấc mơ cứu lấy bạn.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_laezel",
                "title_vi": "Lae'zel phát hiện bạn vã mồ hôi lạnh vì triệu chứng biến đổi",
                "dialog_name": "CAMP_Daisy1_CRD_Laezel_BeforeDream",
                "summary_vi": "Lae'zel cảnh báo cơn sốt Illithid đang bắt đầu và canh chừng sẵn sàng kết liễu nếu bạn biến hình.",
            },
            {
                "encounter_id": "enc_camp_pets",
                "title_vi": "Chú chó Scratch & Gấu Cú Con kết bạn tại trại",
                "dialog_name": "CAMP_OwlbearCub_CRD_2",
                "summary_vi": "Băng bó vết thương cho Gấu Cú Con để bé chính thức ở lại trại cùng chú chó Scratch.",
            },
        ],
        "sleep_events": [
            {
                "id": "n4_daisy_intro",
                "title_vi": "Gặp gỡ Người Bảo Hộ Trong Mộng lần đầu tiên",
                "kind_label": "Giấc mơ Tinh Giới",
                "dialog_name": "CAMP_DaisyIntro_AvD",
                "speaker_hint": "Người Bảo Hộ Trong Mộng",
                "summary_vi": "Giữa cõi mộng đầy ánh sao, Người Bảo Hộ tiết lộ chính họ đang chặn đứng lệnh biến hình của Kẻ Tuyệt Đối.",
                "is_primary": True,
            },
            {
                "id": "n4_owlbear_dog",
                "title_vi": "Tiếng động lạ trong đêm: Scratch an ủi Gấu Cú Con khỏi ác mộng",
                "kind_label": "Khoảnh khắc đêm trại",
                "dialog_name": "CAMP_OwlbearCub_CFM_Dog",
                "speaker_hint": "Scratch & Gấu Cú Con",
                "summary_vi": "Bạn thức giấc vì tiếng kêu bên lều và bắt gặp khoảnh khắc ấm áp bậc nhất giữa hai thú cưng của trại.",
                "is_primary": False,
            },
        ],
    },
    {
        "night_id": "night_05_celebration",
        "order": 5,
        "act_label": "Chương 1 • Đêm 5",
        "title_vi": "Đêm Đại Tiệc Ăn Mừng Giải Cứu Rừng Ngọc Lục Bảo",
        "subtitle_vi": "Rượu vang, tiếng đàn của Alfira, và lời hẹn ước riêng tư trước khi đi ngủ!",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_shadowheart",
                "title_vi": "Shadowheart nâng ly rượu bên vách đá trong đêm hội",
                "dialog_name": "CAMP_GoblinHuntTieflingCelebration_CRD_Shadowheart",
                "summary_vi": "Shadowheart mở lòng về bản thân và rủ bạn cùng uống cạn ly rượu đêm khuya khi mọi người đã ngủ.",
            },
            {
                "encounter_id": "enc_camp_astarion",
                "title_vi": "Astarion cầm chai rượu vang mời bạn hẹn hò trong rừng đêm",
                "dialog_name": "CAMP_GoblinHuntTieflingCelebration_CRD_Astarion",
                "summary_vi": "Astarion trêu chọc bữa tiệc ồn ào và ngỏ lời mời gặp riêng bạn khi lửa trại tàn.",
            },
            {
                "encounter_id": "enc_camp_wyll",
                "title_vi": "Wyll đứng trầm tư bên bờ sông giữa tiếng nhạc mừng",
                "dialog_name": "CAMP_GoblinHuntTieflingCelebration_CRD_ROM_Wyll_PostEA",
                "summary_vi": "Wyll trốn khỏi đám đông vì cặp sừng quỷ mới mọc, mở ra khoảnh khắc chân thành bên bờ nước.",
            },
            {
                "encounter_id": "enc_camp_volo",
                "title_vi": "Volo & Nữ thi sĩ Alfira biểu diễn quanh lửa trại",
                "dialog_name": "CAMP_GoblinHuntCelebration_Bard",
                "summary_vi": "Alfira gảy đàn chúc tụng chiến công cứu mạng đoàn người tị nạn Tiefling.",
            },
        ],
        "sleep_events": [
            {
                "id": "n5_night_astarion",
                "title_vi": "Khi lửa trại tàn — Đêm hẹn hò riêng cùng Astarion",
                "kind_label": "Cắt cảnh đêm khuya",
                "dialog_name": "CAMP_GoblinHuntCelebration_SD_ROM_NightWithAstarion",
                "speaker_hint": "Astarion",
                "summary_vi": "Sau khi cả trại đã say ngủ sau bữa tiệc, bạn bước vào rừng đêm theo lời hẹn của Astarion.",
                "is_primary": True,
            },
            {
                "id": "n5_night_laezel",
                "title_vi": "Khi lửa trại tàn — Đêm hẹn của Chiến binh Lae'zel",
                "kind_label": "Cắt cảnh đêm khuya",
                "dialog_name": "CAMP_GoblinHuntCelebration_SC_NightWithLaezel",
                "speaker_hint": "Lae'zel",
                "summary_vi": "Lae'zel tìm đến túi ngủ của bạn với phong thái chinh phục thẳng thừng đặc trưng Githyanki.",
                "is_primary": False,
            },
        ],
    },
    {
        "night_id": "night_06_mizora_karlach",
        "order": 6,
        "act_label": "Chương 1 • Đêm 6",
        "title_vi": "Lửa Địa Ngục tại Trại — Phán xét của Ác quỷ Mizora",
        "subtitle_vi": "Wyll phải trả giá đắt cho quyết định tha mạng Karlach khi Mizora đích thân hiện thân.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_karlach",
                "title_vi": "Karlach hân hoan được tự do hít thở khí trời Faerûn",
                "dialog_name": "Karlach_InParty_Nested_TopicalGreetings",
                "summary_vi": "Karlach tâm sự về động cơ địa ngục trong lồng ngực và nỗi khát khao được chạm vào người khác.",
            },
            {
                "encounter_id": "enc_camp_wyll",
                "title_vi": "Wyll lo âu chờ đợi cơn thịnh nộ của chủ khế ước Mizora",
                "dialog_name": "Wyll_InParty2_Nested_TopicalGreetings",
                "summary_vi": "Wyll biết việc không giết Karlach đã vi phạm điều khoản khế ước huyết thống nhưng không hề hối hận.",
            },
        ],
        "sleep_events": [
            {
                "id": "n6_mizora_judgement",
                "title_vi": "Mizora xuất hiện từ cột lửa Avernus trừng phạt Wyll!",
                "kind_label": "Sự kiện trước khi ngủ",
                "dialog_name": "CAMP_MizorasJudgement_CFM",
                "speaker_hint": "Mizora & Wyll",
                "summary_vi": "Ngay khi nhóm định nghỉ ngơi, ác quỷ Mizora giáng xuống trại phán xử khế ước của Wyll trước mặt Karlach.",
                "is_primary": True,
            },
            {
                "id": "n6_wyll_confront",
                "title_vi": "(Biến thể) Wyll đột kích trại truy đuổi Karlach trong đêm",
                "kind_label": "Biến cố lửa trại",
                "dialog_name": "CAMP_WyllConfrontation_NotRecruited_CFM",
                "speaker_hint": "Wyll & Karlach",
                "summary_vi": "Nếu chiêu mộ Karlach trước Wyll, Kiếm sĩ Biên Cương sẽ tìm đến tận trại của bạn trong đêm để đối đầu.",
                "is_primary": False,
            },
        ],
    },
    {
        "night_id": "night_07_dark_urge_alfira",
        "order": 7,
        "act_label": "Chương 1 • Đêm 7 (Nhánh Dục Vọng Hắc Ám)",
        "title_vi": "Khúc nhạc đẫm máu — Đêm định mệnh của Dark Urge",
        "subtitle_vi": "Nữ thi sĩ Alfira hào hứng xin gia nhập trại của bạn, không hề biết cơn điên sát lục đang chực chờ trong giấc ngủ...",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_astarion",
                "title_vi": "Astarion cởi áo nhờ bạn đọc cổ ngữ khế ước khắc trên lưng",
                "dialog_name": "CAMP_Astarion_CRD_ScarReading",
                "summary_vi": "Astarion không thể tự nhìn gương nên nhờ bạn chạm tay phác lại những vết sẹo tiếng Địa Ngục do Cazador khắc lên lưng.",
            },
        ],
        "sleep_events": [
            {
                "id": "n7_alfira_arrives",
                "title_vi": "Trước khi ngủ: Alfira ôm cây đàn luýt tìm đến xin ngủ nhờ tại trại",
                "kind_label": "Trước khi ngủ (Dark Urge)",
                "dialog_name": "CAMP_DarkUrge_MurderOfAlfira_CFM_AlfiraArrives",
                "speaker_hint": "Alfira",
                "summary_vi": "Alfira muốn đồng hành cùng bạn để viết khúc anh hùng ca — mở đầu cho đêm kinh hoàng nhất của Dục Vọng Hắc Ám.",
                "is_primary": True,
                "origin_hint": "dark_urge",
            },
            {
                "id": "n7_blood_hands",
                "title_vi": "Nửa đêm choàng tỉnh: Đôi bàn tay đẫm máu & Thi thể giữa vòng nghi lễ",
                "kind_label": "Nửa đêm (Dark Urge)",
                "dialog_name": "CAMP_DarkUrge_MurderOfAlfira_SD_BloodOnHands",
                "speaker_hint": "Người Dẫn Truyện",
                "summary_vi": "Bạn tỉnh giấc giữa đêm với hai tay bê bết máu tươi và phải chọn cách phi tang hoặc thú nhận trước khi trời sáng.",
                "is_primary": False,
                "origin_hint": "dark_urge",
            },
            {
                "id": "n7_morning_after",
                "title_vi": "Sáng hôm sau: Cả trại chất vấn về án mạng rùng rợn trong đêm!",
                "kind_label": "Bình minh tại trại",
                "dialog_name": "CAMP_DarkUrge_MurderOfAlfira_GD_MorningAfter",
                "speaker_hint": "Toàn đội",
                "summary_vi": "Shadowheart, Astarion, Gale và Lae'zel vây quanh hiện trường chất vấn bạn về những gì đã xảy ra tối qua.",
                "is_primary": False,
                "origin_hint": "dark_urge",
            },
        ],
    },
    {
        "night_id": "night_08_shadow_curse",
        "order": 8,
        "act_label": "Chương 2 • Đêm 8",
        "title_vi": "Đêm giữa Vùng Đất Bóng Tối — Vũ điệu dưới trăng & Lò rèn trái tim",
        "subtitle_vi": "Giữa bóng tối u ám của Chương 2, ngọn lửa trại trở thành nơi sưởi ấm những tâm hồn thương tổn.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_halsin",
                "title_vi": "Đại Druid Halsin bàn kế hoạch hóa giải Lời Nguyền Bóng Tối",
                "dialog_name": "Halsin_InParty",
                "summary_vi": "Halsin tâm sự về món nợ năm xưa với linh hồn đất mẹ Thaniel tại Chương 2.",
            },
            {
                "encounter_id": "enc_camp_shadowheart",
                "title_vi": "Shadowheart chia sẻ cảm giác kỳ lạ khi miễn nhiễm với Bóng Tối của Shar",
                "dialog_name": "ShadowHeart_InParty2_Nested_ShadowCurseChapter",
                "summary_vi": "Shadowheart tin rằng nữ thần Shar đang ban phước và dẫn lối cô tới Thử Thách để trở thành Bóng Tối Phán Quyết.",
            },
        ],
        "sleep_events": [
            {
                "id": "n8_wyll_dance",
                "title_vi": "Đêm trăng yên bình — Wyll mời bạn khiêu vũ bên đống lửa",
                "kind_label": "Cắt cảnh đêm khuya",
                "dialog_name": "CAMP_Wyll_SD_HavenRomance_ROM",
                "speaker_hint": "Wyll",
                "summary_vi": "Khi cả trại đã đi ngủ, bạn bắt gặp Wyll đang tập những bước khiêu vũ quý tộc Baldur's Gate dưới ánh lửa.",
                "is_primary": True,
            },
            {
                "id": "n8_karlach_heart",
                "title_vi": "Đêm sau khi nâng cấp tim — Karlach lần đầu có thể chạm vào người thương",
                "kind_label": "Cắt cảnh đêm khuya",
                "dialog_name": "CAMP_Karlach_SD_ROM_ForgingOfTheHeart",
                "speaker_hint": "Karlach",
                "summary_vi": "Sau khi Dammon rèn lại động cơ lần hai, Karlach tìm đến bạn trong đêm khi ngọn lửa trên da cô đã dịu đi.",
                "is_primary": False,
            },
            {
                "id": "n8_durge_isobel",
                "title_vi": "(Dark Urge) Quản gia Sceleritas buộc bạn sát hại người thương trong đêm!",
                "kind_label": "Thử thách đêm Dark Urge",
                "dialog_name": "CAMP_DarkUrge_SparedIsobel_SD",
                "speaker_hint": "Quản gia Sceleritas Fel",
                "summary_vi": "Vì bạn dám tha mạng cho Isobel, cơn Dục Vọng Hắc Ám trỗi dậy ép bạn ra tay với đồng đội thân thiết nhất lúc nửa đêm.",
                "is_primary": False,
                "origin_hint": "dark_urge",
            },
        ],
    },
    {
        "night_id": "night_09_vlaakith_tears",
        "order": 9,
        "act_label": "Chương 2.5 • Đêm 9",
        "title_vi": "Nữ hoàng Vlaakith & Giọt nước mắt đầu tiên của Shadowheart",
        "subtitle_vi": "Bước ngoặt đức tin chấn động của cả Lae'zel lẫn Shadowheart trước ngưỡng cửa Baldur's Gate.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_laezel",
                "title_vi": "Lae'zel bàng hoàng về sự thật phản bội của Nữ thần Vương Vlaakith",
                "dialog_name": "CAMP_Laezel_WRD_AfterVlaakithVisit",
                "summary_vi": "Đức tin cả đời của Lae'zel sụp đổ sau cuộc chạm trán Hoàng tử Orpheus và Kith'rak Voss.",
            },
            {
                "encounter_id": "enc_camp_jaheira",
                "title_vi": "Nữ kiệt Jaheira gia nhập trại tiến về Baldur's Gate",
                "dialog_name": "Jaheira_InParty",
                "summary_vi": "Thủ lĩnh Harper huyền thoại từ các phần Baldur's Gate cổ điển trò chuyện cùng bạn bên lửa trại.",
            },
        ],
        "sleep_events": [
            {
                "id": "n9_vlaakith_visit",
                "title_vi": "Ảo ảnh khổng lồ của Nữ hoàng Vlaakith giáng lâm giữa trại đêm!",
                "kind_label": "Biến cố nửa đêm",
                "dialog_name": "CAMP_Laezel_VlaakithVisit_CFM_LaezelCom",
                "speaker_hint": "Nữ hoàng Vlaakith & Lae'zel",
                "summary_vi": "Nữ hoàng bất tử của tộc Githyanki hiện hình ra tối hậu thư cuối cùng buộc Lae'zel phải sát hại Orpheus.",
                "is_primary": True,
            },
            {
                "id": "n9_sh_tears",
                "title_vi": "Nửa đêm tĩnh lặng — Giọt nước mắt đầu tiên sau hàng chục năm của Shadowheart",
                "kind_label": "Tâm sự đêm khuya",
                "dialog_name": "CAMP_Shadowheart_DaughterTears_SD",
                "speaker_hint": "Shadowheart",
                "summary_vi": "Shadowheart ngồi khóc một mình trong bóng đêm khi toàn bộ ký ức bị đánh cắp và sự thật về cha mẹ ùa về.",
                "is_primary": False,
            },
            {
                "id": "n9_voss_visit",
                "title_vi": "Kith'rak Voss bí mật đột nhập trại thuyết phục Lae'zel tạo phản",
                "kind_label": "Sự kiện nửa đêm",
                "dialog_name": "CAMP_Laezel_VossCampConfrontation_SCO_LaezelCom",
                "speaker_hint": "Kith'rak Voss & Lae'zel",
                "summary_vi": "Kỵ sĩ rồng Voss lén tìm đến túi ngủ của nhóm trước bình minh để bàn mưu giải phóng Hoàng tử Sao Chổi.",
                "is_primary": False,
            },
        ],
    },
    {
        "night_id": "night_10_baldurs_gate",
        "order": 10,
        "act_label": "Chương 3 • Đêm 10",
        "title_vi": "Đêm trước trận chiến cuối — Bầu trời sao, Phục kích & Chân tướng Hoàng Đế",
        "subtitle_vi": "Tại Baldur's Gate, mọi bí mật cuối cùng được phơi bày trong những đêm nghỉ dài trước thềm đại chiến.",
        "evening_reactions": [
            {
                "encounter_id": "enc_camp_minsc",
                "title_vi": "Minsc & chuột thần Boo kể chuyện hào hùng bên lửa trại",
                "dialog_name": "Minsc_InParty",
                "summary_vi": "Người hùng xứ Rashemen cùng chú chuột không gian tí hon Boo khuấy động bầu không khí cả trại.",
            },
            {
                "encounter_id": "enc_camp_gale",
                "title_vi": "Gale bàn về Vương Miện Karsus & Tham vọng bước lên ngôi Thần",
                "dialog_name": "CAMP_Gale_CRD_ROM_BeMyGod",
                "summary_vi": "Cuộc đối thoại định đoạt linh hồn Gale: theo đuổi quyền năng thần thánh hay giữ lại nhân tính phàm trần.",
            },
            {
                "encounter_id": "enc_camp_mizora",
                "title_vi": "Mizora & Công tước Ravengard định đoạt vận mệnh của Wyll",
                "dialog_name": "CAMP_Mizora",
                "summary_vi": "Giao kèo sinh tử giữa linh hồn tự do của Wyll và tính mạng người cha tại Ngai Sắt.",
            },
        ],
        "sleep_events": [
            {
                "id": "n10_gale_stars",
                "title_vi": "Ảnh ảo Tinh Giới — Đêm ngắm sao tại Waterdeep cùng Gale",
                "kind_label": "Cắt cảnh đêm khuya",
                "dialog_name": "CAMP_GalesLastNightAlive_SD_ROM",
                "speaker_hint": "Gale",
                "summary_vi": "Ảnh chiếu ma thuật của Gale mời bạn rời túi ngủ bước vào không gian ảo ảnh bầu trời sao đêm tuyệt đẹp.",
                "is_primary": True,
            },
            {
                "id": "n10_emperor_dream",
                "title_vi": "Giấc mơ phơi bày quá khứ của Hoàng Đế & Công tước Stelmane",
                "kind_label": "Giấc mơ Hoàng Đế",
                "dialog_name": "CAMP_DaisyStelmane_AvD",
                "speaker_hint": "Hoàng Đế (The Emperor)",
                "summary_vi": "Trong giấc ngủ, bạn lạc vào ký ức bí mật của Hoàng Đế và chứng kiến bản chất thật đằng sau lớp mặt nạ đồng minh.",
                "is_primary": False,
            },
            {
                "id": "n10_vampire_ambush",
                "title_vi": "Đột kích lúc nửa đêm — Đàn Ma cà rồng của Cazador tấn công trại!",
                "kind_label": "Phục kích ban đêm",
                "dialog_name": "CAMP_VampireAmbush_SCO_Companion",
                "speaker_hint": "Astarion & Huynh đệ Ma cà rồng",
                "summary_vi": "Các anh chị em ma cà rồng xông thẳng vào trại lúc nửa đêm hòng bắt cóc Astarion về làm vật hiến tế Nghi Lễ Đen.",
                "is_primary": False,
            },
            {
                "id": "n10_sh_swim",
                "title_vi": "Bờ vịnh vắng dưới ánh trăng — Shadowheart tập bơi trong đêm",
                "kind_label": "Cắt cảnh đêm khuya",
                "dialog_name": "CAMP_Shadowheart_SkinnyDipping_SD_ROM",
                "speaker_hint": "Shadowheart",
                "summary_vi": "Shadowheart rủ bạn lén rời trại ra bờ biển đêm yên tĩnh để đối diện nỗi sợ nước thời thơ ấu.",
                "is_primary": False,
            },
        ],
    },
]


def build_camp_storyline_payload(conn: sqlite3.Connection, search_q: str = "", limit: int = 80) -> dict:
    """Resolve all 10 chronological Camp Story Nights + searchable catalog of all 500 real Camp dialogs."""
    # Preload dialog UUID + progress lookup by dialog name
    wanted_names: set[str] = set()
    for night in CAMP_STORY_NIGHTS:
        for ev in night["evening_reactions"]:
            wanted_names.add(ev["dialog_name"])
        for sl in night["sleep_events"]:
            wanted_names.add(sl["dialog_name"])

    by_name: dict[str, dict] = {}
    if wanted_names:
        ph = ",".join("?" * len(wanted_names))
        rows = conn.execute(
            f"""
            SELECT dialog_uuid, name, line_count, translated_count, synopsis_vi, synopsis
            FROM dialogs
            WHERE name IN ({ph})
            """,
            list(wanted_names),
        ).fetchall()
        for r in rows:
            lc = int(r["line_count"] or 0)
            tc = int(r["translated_count"] or 0)
            by_name[r["name"]] = {
                "dialog_uuid": r["dialog_uuid"],
                "name": r["name"],
                "line_count": lc,
                "translated_count": tc,
                "progress_pct": round((tc / lc) * 100.0, 1) if lc > 0 else 100.0,
                "synopsis_vi": r["synopsis_vi"] or r["synopsis"] or "",
            }

    nights_out: list[dict] = []
    for night in CAMP_STORY_NIGHTS:
        ev_out = []
        for ev in night["evening_reactions"]:
            meta = by_name.get(ev["dialog_name"])
            if not meta:
                continue
            ev_out.append({
                **ev,
                "dialog_uuid": meta["dialog_uuid"],
                "line_count": meta["line_count"],
                "progress_pct": meta["progress_pct"],
            })

        sl_out = []
        for sl in night["sleep_events"]:
            meta = by_name.get(sl["dialog_name"])
            if not meta:
                continue
            sl_out.append({
                **sl,
                "dialog_uuid": meta["dialog_uuid"],
                "line_count": meta["line_count"],
                "progress_pct": meta["progress_pct"],
            })

        nights_out.append({
            "night_id": night["night_id"],
            "order": night["order"],
            "act_label": night["act_label"],
            "title_vi": night["title_vi"],
            "subtitle_vi": night["subtitle_vi"],
            "evening_reactions": ev_out,
            "sleep_events": sl_out,
        })

    # Also return searchable catalog of ALL real Camp / InParty / Sleep / Dream dialogs in BG3
    q_clean = (search_q or "").strip()
    params: list = []
    extra_sql = ""
    if q_clean:
        like_v = f"%{q_clean}%"
        extra_sql = "AND (name LIKE ? OR synopsis_vi LIKE ? OR synopsis LIKE ?)"
        params.extend([like_v, like_v, like_v])

    cat_rows = conn.execute(
        f"""
        SELECT dialog_uuid, name, internal_path, line_count, translated_count, synopsis_vi, synopsis
        FROM dialogs
        WHERE line_count > 0 AND automated = 0
          AND (
              act = 'Camp' OR name LIKE 'CAMP_%' OR internal_path LIKE '%/Camp/%'
              OR name LIKE '%_InParty%'
          )
          {extra_sql}
        ORDER BY line_count DESC
        LIMIT ?
        """,
        [*params, max(10, min(250, int(limit)))],
    ).fetchall()

    total_camp_dialogs = conn.execute(
        """
        SELECT COUNT(*) FROM dialogs
        WHERE line_count > 0 AND automated = 0
          AND (act = 'Camp' OR name LIKE 'CAMP_%' OR internal_path LIKE '%/Camp/%' OR name LIKE '%_InParty%')
        """
    ).fetchone()[0]

    catalog = []
    for r in cat_rows:
        lc = int(r["line_count"] or 0)
        tc = int(r["translated_count"] or 0)
        ipath = (r["internal_path"] or "").lower()
        if "solodreams" in ipath or "sleep_cutscenes" in ipath:
            phase_tag = "Giấc mơ / Đêm khuya"
        elif "campfire_moments" in ipath:
            phase_tag = "Sự kiện Lửa trại / Trước khi ngủ"
        elif "camp_relationship" in ipath:
            phase_tag = "Tâm sự / Hẹn hò tại trại"
        elif "_inparty" in (r["name"] or "").lower():
            phase_tag = "Trò chuyện tại Lều đồng đội"
        else:
            phase_tag = "Khách & Sự kiện Trại"
        catalog.append({
            "dialog_uuid": r["dialog_uuid"],
            "name": r["name"],
            "phase_tag": phase_tag,
            "line_count": lc,
            "progress_pct": round((tc / lc) * 100.0, 1) if lc > 0 else 100.0,
            "summary_vi": (r["synopsis_vi"] or r["synopsis"] or "").strip(),
        })

    return {
        "nights": nights_out,
        "total_camp_dialogs": total_camp_dialogs,
        "catalog": catalog,
    }
