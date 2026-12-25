import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable

from backend.config import (
    CACHE_DIR,
    GENDER_SLOTS,
    ICONS_DIR,
    LEGACY_GAME_META_CANDIDATES,
    MAPS_DIR,
    PORTRAITS_DIR,
    detect_game_data_dir,
    detect_release_dir,
    ensure_dirs,
    resolve_viethoa_paths,
)
from backend.core.bg3vh_codec import read_bg3vh
from backend.core.dds_converter import crop_atlas_icons, dds_bytes_to_png, parse_icon_atlas_uvs, sanitize_asset_name
from backend.core.glossary_engine import GLOBAL_MATCHER, import_glossary_json_file
from backend.core.loca_codec import read_loca_bytes
from backend.core.lslib_bridge import convert_resources_batch
from backend.core.lspk_reader import LspkReader
from backend.core.map_context_vi import seed_pretranslated_dialog_contexts
from backend.core.maps_catalog import populate_maps_and_encounters
from backend.db.queries import set_meta, utc_now
from backend.db.schema import (
    CREATE_FTS_TRIGGERS_SQL,
    DROP_FTS_TRIGGERS_SQL,
    _migrate_columns,
    get_connection,
    init_db,
    rebuild_fts,
)

# Shared live job state for SSE progress stream
EXTRACT_STATE = {
    "running": False,
    "phase": "idle",
    "percent": 0,
    "detail": "Sẵn sàng trích xuất dữ liệu BG3.",
    "error": "",
    "counts": {},
    "started_at": "",
    "finished_at": "",
}
_EXTRACT_LOCK = threading.Lock()
_PORTRAIT_INDEX: dict[str, tuple[str, str]] | None = None  # lowercase basename stem -> (pak_path, internal_path)
_PORTRAIT_LOCK = threading.Lock()

NARRATOR_SPEAKER_SLOT = -666
PLAYER_SPEAKER_TAG = "e0d1ff71-04a8-4340-ae64-9684d846eb83"

RACE_VI_MAP = {
    "Human": "Nhân loại",
    "Elf": "Tiên (Elf)",
    "HighElf": "Tiên Thượng Đẳng (High Elf)",
    "WoodElf": "Tiên Rừng (Wood Elf)",
    "Drow": "Drow",
    "HalfElf": "Bán Elf",
    "Tiefling": "Tiefling",
    "Githyanki": "Githyanki",
    "Dwarf": "Người Lùn (Dwarf)",
    "HillDwarf": "Người Lùn Đồi",
    "MountainDwarf": "Người Lùn Núi",
    "Duergar": "Duergar",
    "Gnome": "Gnome",
    "DeepGnome": "Gnome Sâu Thẳm",
    "Halfling": "Halfling",
    "Dragonborn": "Long Nhân (Dragonborn)",
    "HalfOrc": "Bán Orc",
    "Goblin": "Goblin",
    "MindFlayer": "Kẻ Nuốt Trí Tuệ (Illithid)",
    "Vampire": "Ma Cà Rồng",
    "UndeadHighElfHidden": "Ma Cà Rồng (High Elf)",
    "Skeleton": "Xương Khô",
    "Devil": "Ác Quỷ",
    "Demon": "Quỷ Dữ",
}

KNOWN_SPEAKER_ALIASES: dict[str, tuple[str, str]] = {
    "S_MOO_Ketheric": ("General Ketheric Thorm", "Tướng quân Ketheric Thorm"),
    "S_GLO_Vlaakith": ("Queen Vlaakith", "Nữ hoàng Vlaakith"),
    "S_Player_Laezel": ("Lae'zel", "Lae'zel"),
    "Laezel": ("Lae'zel", "Lae'zel"),
    "S_Player_ShadowHeart": ("Shadowheart", "Shadowheart"),
    "S_GLO_Hirelings_Barbarian": ("Hireling Barbarian", "Lính đánh thuê Barbarian"),
    "Hireling_Barbarian": ("Hireling Barbarian", "Lính đánh thuê Barbarian"),
    "S_GLO_Hirelings_Bard": ("Hireling Bard", "Lính đánh thuê Bard"),
    "Hireling_Bard": ("Hireling Bard", "Lính đánh thuê Bard"),
    "S_GLO_Hirelings_Cleric": ("Hireling Cleric", "Lính đánh thuê Cleric"),
    "Hireling_Cleric": ("Hireling Cleric", "Lính đánh thuê Cleric"),
    "S_GLO_Hirelings_Druid": ("Hireling Druid", "Lính đánh thuê Druid"),
    "Hireling_Druid": ("Hireling Druid", "Lính đánh thuê Druid"),
    "S_GLO_Hirelings_Fighter": ("Hireling Fighter", "Lính đánh thuê Fighter"),
    "Hireling_Fighter": ("Hireling Fighter", "Lính đánh thuê Fighter"),
    "S_GLO_Hirelings_Monk": ("Hireling Monk", "Lính đánh thuê Monk"),
    "Hireling_Monk": ("Hireling Monk", "Lính đánh thuê Monk"),
    "S_GLO_Hirelings_Paladin": ("Hireling Paladin", "Lính đánh thuê Paladin"),
    "Hireling_Paladin": ("Hireling Paladin", "Lính đánh thuê Paladin"),
    "S_GLO_Hirelings_Ranger": ("Hireling Ranger", "Lính đánh thuê Ranger"),
    "Hireling_Ranger": ("Hireling Ranger", "Lính đánh thuê Ranger"),
    "S_GLO_Hirelings_Rogue": ("Hireling Rogue", "Lính đánh thuê Rogue"),
    "Hireling_Rogue": ("Hireling Rogue", "Lính đánh thuê Rogue"),
    "S_GLO_Hirelings_Sorcerer": ("Hireling Sorcerer", "Lính đánh thuê Sorcerer"),
    "Hireling_Sorcerer": ("Hireling Sorcerer", "Lính đánh thuê Sorcerer"),
    "S_GLO_Hirelings_Warlock": ("Hireling Warlock", "Lính đánh thuê Warlock"),
    "Hireling_Warlock": ("Hireling Warlock", "Lính đánh thuê Warlock"),
    "S_GLO_Hirelings_Wizard": ("Hireling Wizard", "Lính đánh thuê Wizard"),
    "Hireling_Wizard": ("Hireling Wizard", "Lính đánh thuê Wizard"),
    "GROUP_Act1_GLO_HagHuman": ("Auntie Ethel", "Dì Ethel"),
    "GROUP_Daisy": ("Dream Visitor", "Người Bảo Hộ"),
    "GROUP_TutorialGuide": ("Lae'zel", "Lae'zel"),
    "GROUP_PartyMembers": ("Party Member", "Thành viên nhóm"),
    "GROUP_SteelWatchers": ("Steel Watcher", "Người Máy Thép"),
    "GROUP_UND_MyconidSovereign": ("Sovereign Spaw", "Vua Nấm Spaw"),
    "GROUP_UND_Myconids": ("Myconid", "Tộc Nấm Myconid"),
}

_KNOWN_ALIAS_LOWER = {k.lower(): v for k, v in KNOWN_SPEAKER_ALIASES.items()}
_RAW_SPEAKER_PREFIX_RE = re.compile(r"^(?:S_[A-Z0-9]+_|GROUP_(?:ACT\d+_[A-Z0-9]+_)?)")


def is_raw_internal_speaker(name: str) -> bool:
    if not name:
        return False
    return name.startswith(("S_", "GROUP_", "PUZZLE_", "Helper_"))


def humanize_speaker_label(raw_en: str, raw_vi: str = "", internal_name: str = "") -> tuple[str, str]:
    """Convert raw Larian internal speaker labels (S_*, GROUP_*) to clean EN/VI display names."""
    for cand in (raw_en, internal_name, raw_vi):
        if cand and cand.lower() in _KNOWN_ALIAS_LOWER:
            return _KNOWN_ALIAS_LOWER[cand.lower()]

    en = raw_en or internal_name or ""
    vi = raw_vi or en

    def _clean_token(tok: str) -> str:
        s = _RAW_SPEAKER_PREFIX_RE.sub("", tok.strip())
        s = re.sub(r"(?:_+\d+)+$", "", s)
        s = s.replace("_", " ")
        s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
        s = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s or tok

    if is_raw_internal_speaker(en):
        en = _clean_token(en)
    if is_raw_internal_speaker(vi):
        vi = en
    return en, vi

AREA_VI_BY_PREFIX = {
    "TUT": ("Act 1", "TUT_Avernus_C", "Tàu Chiến Hạm Nautiloid"),
    "CRA": ("Act 1", "WLD_Main_A", "Bờ Biển Hoang Tàn"),
    "CHA": ("Act 1", "WLD_Main_A", "Tàn Tích Đổ Nát / Hầm Mộ"),
    "DEN": ("Act 1", "WLD_Main_A", "Rừng Ngọc Lục Bảo"),
    "FOR": ("Act 1", "WLD_Main_A", "Làng Bị Tàn Phá"),
    "GOB": ("Act 1", "WLD_Main_A", "Trại Goblin"),
    "HAG": ("Act 1", "WLD_Main_A", "Đầm Lầy Đầy Nắng"),
    "PLA": ("Act 1", "WLD_Main_A", "Con Đường Cao / Waukeen's Rest"),
    "WLD": ("Act 1", "WLD_Main_A", "Vùng Hoang Dã (Chương 1)"),
    "UND": ("Act 1b", "UND_Underdark", "Thế Giới Ngầm & Grymforge"),
    "CRE": ("Act 1b", "CRE_Main_A", "Đèo Núi & Trại Ấp Y'llek"),
    "HAV": ("Act 2", "SCL_Main_A", "Quán Trọ Ánh Đèn Cuối"),
    "MOO": ("Act 2", "SCL_Main_A", "Tháp Trăng Mọc"),
    "SHA": ("Act 2", "SCL_Main_A", "Thử Thách của Shar"),
    "TWN": ("Act 2", "SCL_Main_A", "Thị Trấn Reithwin"),
    "COL": ("Act 2", "SCL_Main_A", "Thuộc Địa Illithid"),
    "SCL": ("Act 2", "SCL_Main_A", "Vùng Đất Bị Nguyền Rủa Bởi Bóng Tối"),
    "BGO": ("Act 3", "CTY_Main_A", "Rivington"),
    "WYR": ("Act 3", "CTY_Main_A", "Cầu Wyrm & Pháo Đài Đá Wyrm"),
    "LOW": ("Act 3", "CTY_Main_A", "Hạ Thành Baldur's Gate"),
    "CTY": ("Act 3", "CTY_Main_A", "Thành Phố Baldur's Gate"),
    "IRN": ("Act 3", "CTY_Main_A", "Ngai Sắt (Iron Throne)"),
    "END": ("Act 3", "CTY_Main_A", "Trận Chiến Cuối Cùng"),
    "CAMP": ("Camp", "WLD_Main_A", "Trại Dã Ngoại"),
    "ORI": ("Camp", "WLD_Main_A", "Cốt Truyện Đồng Đội"),
    "GLO": ("System/Global", "WLD_Main_A", "Sự Kiện Toàn Cục"),
    "INT": ("Act 1", "WLD_Main_A", "Bên Trong Lăng Kính Tinh Giới"),
    "EPI": ("Act 3", "CTY_Main_A", "Hậu Truyện (Epilogue)"),
}


def _emit(cb: Callable | None, phase: str, percent: int, detail: str, counts: dict | None = None) -> None:
    with _EXTRACT_LOCK:
        EXTRACT_STATE["phase"] = phase
        EXTRACT_STATE["percent"] = percent
        EXTRACT_STATE["detail"] = detail
        if counts is not None:
            EXTRACT_STATE["counts"] = dict(counts)
    if cb:
        cb(phase, percent, detail, counts or {})


def get_extract_state() -> dict:
    with _EXTRACT_LOCK:
        return dict(EXTRACT_STATE)


def _get_ordered_data_paks(data_dir: Path) -> list[Path]:
    """Load-order priority for Patch 7/8 BG3 .pak archives (read-only)."""
    ordered: list[Path] = []
    for name in ("Shared.pak", "Gustav.pak", "GustavDev.pak", "GustavX.pak"):
        p = data_dir / name
        if p.is_file():
            ordered.append(p)
    patches = sorted(data_dir.glob("Patch*.pak"), key=lambda x: x.name.lower())
    ordered.extend(patches)
    return ordered


def _infer_act_map_area(dialog_name: str, internal_path: str) -> tuple[str, str, str]:
    prefix = dialog_name.split("_", 1)[0].upper()
    if prefix in AREA_VI_BY_PREFIX:
        return AREA_VI_BY_PREFIX[prefix]
    pl = internal_path.lower()
    if "/act1/" in pl or "/tutorial/" in pl:
        return ("Act 1", "WLD_Main_A", "Chương 1")
    if "/act1b/" in pl or "/creche/" in pl:
        return ("Act 1b", "CRE_Main_A", "Chương 1b")
    if "/act2/" in pl:
        return ("Act 2", "SCL_Main_A", "Vùng Đất Hắc Ám")
    if "/act3/" in pl or "/act3b/" in pl or "/act3c/" in pl:
        return ("Act 3", "CTY_Main_A", "Baldur's Gate")
    if "/camp/" in pl or "/companions/" in pl or "/origins/" in pl:
        return ("Camp", "WLD_Main_A", "Trại Dã Ngoại")
    return ("System/Global", "", "Chung")


def _val(obj, default=None):
    if isinstance(obj, dict) and "value" in obj:
        return obj["value"]
    return obj if obj is not None else default


def _parse_editor_data(node: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    ed_list = node.get("editorData") or []
    for block in ed_list:
        if not isinstance(block, dict):
            continue
        for item in block.get("data") or []:
            if not isinstance(item, dict):
                continue
            k = str(_val(item.get("key"), ""))
            v = str(_val(item.get("val"), ""))
            if k:
                out[k] = v
    return out


def _parse_flag_groups(groups: list, flags_catalog: dict[str, tuple[str, str]]) -> list[dict]:
    out: list[dict] = []
    for block in groups or []:
        if not isinstance(block, dict):
            continue
        for fg in block.get("flaggroup") or []:
            if not isinstance(fg, dict):
                continue
            ftype = str(_val(fg.get("type"), "Global"))
            for fl in fg.get("flag") or []:
                if not isinstance(fl, dict):
                    continue
                fuuid = str(_val(fl.get("UUID"), "")).lower()
                fval = bool(_val(fl.get("value"), True))
                if not fuuid:
                    continue
                fname, fdesc = flags_catalog.get(fuuid, (fuuid[:8], ""))
                out.append({
                    "uuid": fuuid,
                    "type": ftype,
                    "value": fval,
                    "name": fname,
                    "description": fdesc,
                })
    return out


_NON_COMBAT_FLAG_SUFFIX_RE = re.compile(
    r"(?:resolvedpeacefully|peaceful|nonhostile|clearhostile|stopcombat|endcombat|postcombat|aftercombat|afterfight|afterbattle|"
    r"hasmet|knows_|questcompleted|questaccepted|accepted|completed|solved|agreedto|warning|going|talked|learned|visited|"
    r"wolfdreampoint|inparty|recruited|reward|paid|survived|defeated|permadefeated|spidersleave|spokeof)",
    re.I,
)
_TRUE_COMBAT_SET_FLAG_RE = re.compile(
    r"^(?:FactionHostile.*|TemporaryHostile.*|GLO_Companion_Combat|GLO_State_Attacked.*|"
    r".*_(?:Hostile|StartCombat|StartFight|StartFistFight|CombatStarts|SleepersFight)$|"
    r".*_(?:Event|State)_(?:.*(?:Hostile|StartFight|StartFistFight|StartCombat|CombatStarts|EnterCombat|InitiateCombat|FightStart|"
    r"AttackPlayer|PlayersAttack|Attacked|AttemptedAttack|PersuadedKill|TurnHostile|GoHostile|Aggro|Fight$|Fight_(?!Resolved)|FightJaheiraMinsc|SleepersFight).*))$",
    re.I,
)


def is_true_combat_trigger_flag(flag_name: str) -> bool:
    s = (flag_name or "").strip()
    if not s:
        return False
    parts = re.split(r"_(?:Event|State)_", s, maxsplit=1, flags=re.I)
    suffix = parts[1] if len(parts) > 1 else s
    if _NON_COMBAT_FLAG_SUFFIX_RE.search(suffix):
        return False
    return bool(_TRUE_COMBAT_SET_FLAG_RE.match(s))


def _classify_consequences(set_flags: list[dict], check_flags: list[dict], constructor: str) -> list[dict]:
    cons: list[dict] = []
    seen: set[tuple[str, str]] = set()
    if constructor == "Trade":
        cons.append({"kind": "trade", "label": "Mở giao dịch thương nhân"})
    for fl in set_flags:
        if not fl.get("value", True):
            continue
        nm = fl.get("name", "")
        nl = nm.lower()
        if is_true_combat_trigger_flag(nm):
            key = ("combat", nm)
            if key not in seen:
                seen.add(key)
                cons.append({"kind": "combat", "label": f"Kích hoạt giao tranh: {nm}"})
        elif any(k in nl for k in ("quest", "journal", "state_", "know", "solved", "completed", "accepted", "update")):
            key = ("quest", nm)
            if key not in seen:
                seen.add(key)
                cons.append({"kind": "quest", "label": f"Cập nhật nhiệm vụ/cốt truyện: {nm}"})
        elif any(k in nl for k in ("give", "reward", "item", "gold", "loot", "take", "key", "receive", "paid")):
            key = ("item", nm)
            if key not in seen:
                seen.add(key)
                cons.append({"kind": "item", "label": f"Nhận/mất vật phẩm: {nm}"})
        elif any(k in nl for k in ("leave", "left", "dismiss", "recruit", "join", "camp", "romance", "dating", "breakup", "permanently")):
            key = ("party", nm)
            if key not in seen:
                seen.add(key)
                cons.append({"kind": "party", "label": f"Biến động đồng đội: {nm}"})
    return cons


def _collect_fs_args(tag_text_obj: dict) -> list[dict]:
    args_out: list[dict] = []
    raw_args = tag_text_obj.get("arguments")
    if isinstance(raw_args, list):
        for a in raw_args:
            if not isinstance(a, dict):
                continue
            val = a.get("value")
            entry = {"key": str(a.get("key", "")), "type": "string", "value": ""}
            if isinstance(val, dict) and "handle" in val:
                entry["type"] = str(val.get("type", "TranslatedString"))
                entry["handle"] = str(val.get("handle", ""))
                entry["version"] = int(val.get("version", 1) or 1)
            else:
                entry["value"] = str(_val(val, ""))
            args_out.append(entry)
    return args_out


def build_portrait_index(game_data_dir: str) -> dict[str, tuple[str, str]]:
    global _PORTRAIT_INDEX
    with _PORTRAIT_LOCK:
        if _PORTRAIT_INDEX is not None:
            return _PORTRAIT_INDEX
        idx: dict[str, tuple[str, str]] = {}
        data_dir = Path(game_data_dir)
        for pak_name in ("Shared.pak", "Gustav_Textures.pak"):
            p = data_dir / pak_name
            if not p.is_file():
                continue
            try:
                with LspkReader(p) as r:
                    for k in r.entries:
                        kl = k.lower()
                        if "/gui/assets/portraits/" in kl and kl.endswith(".dds"):
                            stem = Path(k).stem.lower()
                            idx[stem] = (str(p), k)
                            # Also index by leading UUID prefix and Origin icon tag for fuzzy match
                            uid_pref = stem.split("-", 5)
                            if len(uid_pref) >= 5:
                                short_uid = "-".join(uid_pref[:5])
                                idx.setdefault(f"uid:{short_uid}", (str(p), k))
                            om = re.search(r"\(icon_origin_([a-z0-9_]+)\)", stem)
                            if om:
                                idx[f"origin:{om.group(1)}"] = (str(p), k)
                            elif "-eq_" in stem:
                                em = re.search(r"-eq_([a-z0-9_]+)_", stem)
                                if em:
                                    idx.setdefault(f"origin:{em.group(1)}", (str(p), k))
            except Exception:
                continue
        _PORTRAIT_INDEX = idx
        return idx


def ensure_portrait_png(portrait_key: str, game_data_dir: str) -> Path | None:
    """Lazily decode a BG3 portrait DDS to PNG and return cached path."""
    if not portrait_key:
        return None
    safe = sanitize_asset_name(portrait_key)
    out_png = PORTRAITS_DIR / f"{safe}.png"
    if out_png.is_file():
        return out_png
    if not game_data_dir or not Path(game_data_dir).is_dir():
        return None
    idx = build_portrait_index(game_data_dir)
    hit = idx.get(portrait_key.lower())
    if not hit:
        parts = portrait_key.lower().split("-")
        if len(parts) >= 5:
            hit = idx.get("uid:" + "-".join(parts[:5]))
    if not hit:
        return None
    pak_path, internal_path = hit
    try:
        with LspkReader(pak_path) as r:
            raw = r.read_bytes(internal_path)
        dds_bytes_to_png(raw, out_png, max_size=(152, 152))
        return out_png
    except Exception:
        return None


def _parse_lsx_characters(lsx_path: Path, en_map: dict[str, tuple[int, str]], vi_map: dict[str, str], races: dict[str, str], characters: dict[str, dict]) -> None:
    try:
        tree = ET.parse(lsx_path)
    except Exception:
        return
    root = tree.getroot()
    for node in root.iter("node"):
        if node.attrib.get("id") != "GameObjects":
            continue
        attrs = {}
        disp_handle = ""
        for a in node.findall("attribute"):
            aid = a.attrib.get("id", "")
            if aid == "DisplayName":
                disp_handle = a.attrib.get("handle", "")
            attrs[aid] = a.attrib.get("value", "")
        if attrs.get("Type") != "character":
            continue
        mk = attrs.get("MapKey", "").lower().strip()
        if not mk:
            continue
        pos_x = pos_y = pos_z = None
        ch = node.find("children")
        if ch is not None:
            for cn in ch.findall("node"):
                if cn.attrib.get("id") == "Transform":
                    for ta in cn.findall("attribute"):
                        if ta.attrib.get("id") == "Position":
                            parts = ta.attrib.get("value", "").split()
                            if len(parts) == 3:
                                try:
                                    pos_x, pos_y, pos_z = float(parts[0]), float(parts[1]), float(parts[2])
                                except ValueError:
                                    pass
        name_en = en_map[disp_handle][1] if disp_handle in en_map else attrs.get("Name", "")
        name_vi = vi_map.get(disp_handle, "") or name_en
        name_en, name_vi = humanize_speaker_label(name_en, name_vi, attrs.get("Name", ""))
        race_uuid = attrs.get("Race", "").lower()
        icon = attrs.get("Icon", "")
        gen_portrait = attrs.get("GeneratePortrait", "")
        gender = "Neutral"
        hint_str = f"{icon} {gen_portrait} {attrs.get('Name', '')}".lower()
        if "female" in hint_str or "_f_" in hint_str:
            gender = "Female"
        elif "male" in hint_str or "_m_" in hint_str:
            gender = "Male"
        race_en = races.get(race_uuid, "")
        if not race_en and gen_portrait:
            m = re.search(r"Icon_([A-Za-z]+)", gen_portrait)
            if m:
                race_en = m.group(1)
        race_vi = RACE_VI_MAP.get(race_en, race_en)

        existing = characters.get(mk, {})
        characters[mk] = {
            "character_uuid": mk,
            "internal_name": attrs.get("Name") or existing.get("internal_name", ""),
            "display_name_handle": disp_handle or existing.get("display_name_handle", ""),
            "display_name_en": name_en or existing.get("display_name_en", ""),
            "display_name_vi": name_vi or existing.get("display_name_vi", ""),
            "race_uuid": race_uuid or existing.get("race_uuid", ""),
            "race_name_en": race_en or existing.get("race_name_en", ""),
            "race_name_vi": race_vi or existing.get("race_name_vi", ""),
            "gender": gender if gender != "Neutral" else existing.get("gender", "Neutral"),
            "portrait_key": icon or existing.get("portrait_key", ""),
            "level_name": attrs.get("LevelName") or existing.get("level_name", ""),
            "pos_x": pos_x if pos_x is not None else existing.get("pos_x"),
            "pos_y": pos_y if pos_y is not None else existing.get("pos_y"),
            "pos_z": pos_z if pos_z is not None else existing.get("pos_z"),
            "faction_uuid": attrs.get("Faction") or existing.get("faction_uuid", ""),
            "anubis_config": attrs.get("AnubisConfigName") or existing.get("anubis_config", ""),
            "is_origin": existing.get("is_origin", 0),
        }


def run_extraction(
    game_data_dir: str = "",
    release_dir: str = "",
    seed_viethoa: bool = True,
    max_dialogs: int = 0,
    extract_portraits_limit: int = 200,
    progress_cb: Callable | None = None,
    db_path: Path | str | None = None,
) -> dict:
    """Full strictly read-only BG3 extraction & indexing pipeline."""
    ensure_dirs()
    init_db(db_path)
    t0 = time.perf_counter()

    gd = game_data_dir.strip() or detect_game_data_dir()
    if not gd or not (Path(gd) / "Localization" / "English.pak").is_file():
        raise FileNotFoundError(f"Không tìm thấy Localization/English.pak trong thư mục game: {gd}")
    rd = release_dir.strip() or detect_release_dir()
    data_dir = Path(gd)
    counts: dict = {}

    with _EXTRACT_LOCK:
        EXTRACT_STATE.update({
            "running": True,
            "error": "",
            "started_at": utc_now(),
            "finished_at": "",
            "phase": "starting",
            "percent": 1,
        })

    conn = get_connection(db_path)
    try:
        # ── STAGE A: Base English strings + optional Vietnamese seed ──
        _emit(progress_cb, "stage_a", 5, "Đang đọc Localization/English.pak (chỉ đọc)...")
        en_pak = data_dir / "Localization" / "English.pak"
        with LspkReader(en_pak) as r:
            en_map = read_loca_bytes(r.read_bytes("Localization/English/english.loca"))
        counts["english_handles"] = len(en_map)

        vi100_base: dict[str, str] = {}
        vi50_base: dict[str, str] = {}
        vi100_gender: dict[str, dict[int, str]] = {}
        vi50_gender: dict[str, dict[int, str]] = {}

        if seed_viethoa and rd:
            vh_paths = resolve_viethoa_paths(rd)
            bg3vh_path = vh_paths["bg3vh_path"]
            if vh_paths["has_bg3vh"] and bg3vh_path.is_file():
                _emit(progress_cb, "stage_a", 12, f"Đang nạp sẵn bản dịch từ {bg3vh_path.name} (chỉ đọc)...")
                vh = read_bg3vh(bg3vh_path, list(en_map.keys()))
                vi100_base = vh["d100_base"]
                vi50_base = vh["d50_base"]
                vi100_gender = vh["d100_gender"]
                vi50_gender = vh["d50_gender"]
                counts["seeded_vi100"] = len(vi100_base)
                counts["seeded_vi50"] = len(vi50_base)
                counts["seeded_gender_uids"] = len(vi100_gender)

            glossary_src = vh_paths["glossary_json_path"]
            if vh_paths["has_glossary"] and glossary_src.is_file():
                _emit(progress_cb, "stage_a", 18, f"Đang nạp {glossary_src.name} -> thuvien.json...")
                counts["glossary_terms"] = import_glossary_json_file(conn, glossary_src, write_thuvien=True)

        # Insert/update strings fast with FTS triggers paused
        _emit(progress_cb, "stage_a", 24, f"Đang ghi {len(en_map):,} dòng ngôn ngữ vào SQLite...")
        conn.executescript(DROP_FTS_TRIGGERS_SQL)
        str_rows = []
        for uid, (ver, en_txt) in en_map.items():
            v100 = vi100_base.get(uid, "")
            v50 = vi50_base.get(uid, "")
            gv: dict = {}
            if uid in vi100_gender:
                gv["vi100"] = {str(k): v for k, v in vi100_gender[uid].items()}
            if uid in vi50_gender:
                gv["vi50"] = {str(k): v for k, v in vi50_gender[uid].items()}
            status = "translated" if v100.strip() else "untranslated"
            en_stripped = en_txt.strip()
            cat = "narrator" if (en_stripped.startswith("*") and en_stripped.endswith("*") and len(en_stripped) > 4) else "general"
            str_rows.append((
                uid,
                max(1, int(ver)),
                "TranslatedString",
                "[]",
                en_txt,
                v100,
                v50,
                json.dumps(gv, ensure_ascii=False) if gv else "{}",
                status,
                cat,
            ))

        conn.executemany(
            """
            INSERT INTO strings(
                handle, version, string_type, fs_args_json, source_en,
                target_vi100, target_vi50, gender_variants_json, status, category_bucket
            ) VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(handle) DO UPDATE SET
                version=excluded.version,
                source_en=excluded.source_en,
                target_vi100=CASE WHEN strings.target_vi100='' THEN excluded.target_vi100 ELSE strings.target_vi100 END,
                target_vi50=CASE WHEN strings.target_vi50='' THEN excluded.target_vi50 ELSE strings.target_vi50 END,
                gender_variants_json=CASE WHEN strings.gender_variants_json='{}' THEN excluded.gender_variants_json ELSE strings.gender_variants_json END
            """,
            str_rows,
        )
        conn.commit()

        # ── STAGE B: Metadata Tables (DC, ApprovalRatings, Races, Origins, Characters, Tags/Flags) ──
        _emit(progress_cb, "stage_b", 32, "Đang đọc DifficultyClasses, Races, Origins & ApprovalRatings...")
        paks = _get_ordered_data_paks(data_dir)
        readers = [LspkReader(p) for p in paks]
        try:
            dc_map: dict[str, tuple[str, int]] = {}
            races: dict[str, str] = {}
            origins_by_uuid: dict[str, dict] = {}
            approval_reactions: dict[str, list[dict]] = {}
            characters: dict[str, dict] = {}

            # 1. DifficultyClasses, Races, Origins
            for r in readers:
                for k in r.entries:
                    kl = k.lower()
                    if kl.endswith("/difficultyclasses/difficultyclasses.lsx"):
                        try:
                            root = ET.fromstring(r.read_bytes(k).decode("utf-8-sig", "replace"))
                            for nd in root.iter("node"):
                                if nd.attrib.get("id") != "DifficultyClass":
                                    continue
                                a = {x.attrib.get("id"): x.attrib.get("value", "") for x in nd.findall("attribute")}
                                u = a.get("UUID", "").lower()
                                nm = a.get("Name", "")
                                diffs = a.get("Difficulties", "").split(",")[0].strip()
                                if u and diffs:
                                    try:
                                        dc_map[u] = (nm, int(float(diffs)))
                                    except ValueError:
                                        pass
                        except Exception:
                            pass
                    elif kl.endswith("/races/races.lsx"):
                        try:
                            root = ET.fromstring(r.read_bytes(k).decode("utf-8-sig", "replace"))
                            for nd in root.iter("node"):
                                if nd.attrib.get("id") != "Race":
                                    continue
                                a = {x.attrib.get("id"): x.attrib.get("value", "") for x in nd.findall("attribute")}
                                u = a.get("UUID", "").lower()
                                nm = a.get("Name", "")
                                if u and nm:
                                    races[u] = nm
                        except Exception:
                            pass
                    elif kl.endswith("/origins/origins.lsx"):
                        try:
                            root = ET.fromstring(r.read_bytes(k).decode("utf-8-sig", "replace"))
                            for nd in root.iter("node"):
                                if nd.attrib.get("id") != "Origin":
                                    continue
                                a = {}
                                dh = ""
                                for x in nd.findall("attribute"):
                                    aid = x.attrib.get("id", "")
                                    if aid == "DisplayName":
                                        dh = x.attrib.get("handle", "")
                                    a[aid] = x.attrib.get("value", "")
                                u = a.get("UUID", "").lower()
                                nm = a.get("Name", "")
                                if u and nm:
                                    origins_by_uuid[u] = {
                                        "uuid": u,
                                        "name": nm,
                                        "global_template": a.get("GlobalTemplate", "").lower(),
                                        "race_uuid": a.get("RaceUUID", "").lower(),
                                        "body_type": a.get("BodyType", "0"),
                                        "display_handle": dh,
                                    }
                        except Exception:
                            pass

            # 2. ApprovalRatings/Reactions/*.lsx
            for r in readers:
                for k in r.entries:
                    kl = k.lower()
                    if "/approvalratings/reactions/" in kl and kl.endswith(".lsx"):
                        try:
                            root = ET.fromstring(r.read_bytes(k).decode("utf-8-sig", "replace"))
                            top_uuid = ""
                            deltas: list[dict] = []
                            for nd in root.iter("node"):
                                if nd.attrib.get("id") != "Reaction":
                                    continue
                                a = {x.attrib.get("id"): x.attrib.get("value", "") for x in nd.findall("attribute")}
                                if "UUID" in a and not top_uuid:
                                    top_uuid = a["UUID"].lower()
                                elif "id" in a and "value" in a:
                                    try:
                                        dv = int(a["value"])
                                    except ValueError:
                                        continue
                                    if dv == 0:
                                        continue
                                    comp_id = a["id"].lower()
                                    orig = origins_by_uuid.get(comp_id)
                                    deltas.append({
                                        "origin_uuid": comp_id,
                                        "companion": orig["name"] if orig else comp_id[:8],
                                        "delta": dv,
                                    })
                            if top_uuid and deltas:
                                deltas.sort(key=lambda x: (-abs(x["delta"]), x["companion"]))
                                approval_reactions[top_uuid] = deltas
                        except Exception:
                            pass

            counts["difficulty_classes"] = len(dc_map)
            counts["approval_reactions"] = len(approval_reactions)
            counts["origins"] = len(origins_by_uuid)

            conn.execute("DELETE FROM difficulty_classes")
            conn.executemany("INSERT INTO difficulty_classes(dc_uuid, name, dc_value) VALUES(?,?,?)", [(u, nm, v) for u, (nm, v) in dc_map.items()])
            conn.execute("DELETE FROM approval_reactions")
            conn.executemany(
                "INSERT INTO approval_reactions(reaction_uuid, name, deltas_json) VALUES(?,?,?)",
                [(u, "", json.dumps(d, ensure_ascii=False)) for u, d in approval_reactions.items()],
            )
            conn.commit()

            # 3. Characters (_merged.lsx from existing read-only cache OR extract & convert via Divine.exe)
            _emit(progress_cb, "stage_b", 40, "Đang trích xuất tọa độ (x,z) & hồ sơ nhân vật...")
            lsx_char_files: list[Path] = []
            for cand in LEGACY_GAME_META_CANDIDATES:
                cp = Path(cand) / "lsx_converted"
                if cp.is_dir():
                    lsx_char_files.extend(cp.rglob("Characters\\_merged.lsx"))
            if not lsx_char_files:
                raw_char_dir = CACHE_DIR / "chars_lsf"
                conv_char_dir = CACHE_DIR / "chars_lsx"
                raw_char_dir.mkdir(parents=True, exist_ok=True)
                extracted_any = False
                for r in readers:
                    for k in r.entries:
                        kl = k.lower()
                        if kl.endswith("/characters/_merged.lsf") and ("/globals/" in kl or any(lv in k for lv in ("TUT_Avernus_C", "WLD_Main_A", "CRE_Main_A", "SCL_Main_A", "CTY_Main_A", "BGO_Main_A"))):
                            out_f = raw_char_dir / k.replace("/", os.sep)
                            if not out_f.is_file():
                                out_f.parent.mkdir(parents=True, exist_ok=True)
                                out_f.write_bytes(r.read_bytes(k))
                                extracted_any = True
                if extracted_any or not any(conv_char_dir.rglob("*.lsx")):
                    convert_resources_batch(raw_char_dir, conv_char_dir, "lsf", "lsx")
                lsx_char_files = list(conv_char_dir.rglob("*.lsx"))

            for cf in lsx_char_files:
                _parse_lsx_characters(cf, en_map, vi100_base, races, characters)

            # Tag Origins onto characters + ensure synthetic Origin entry if absent
            for orig in origins_by_uuid.values():
                gt = orig["global_template"]
                gender = "Female" if orig["body_type"] == "1" else "Male"
                r_en = races.get(orig["race_uuid"], "")
                r_vi = RACE_VI_MAP.get(r_en, r_en)
                if gt in characters:
                    characters[gt]["is_origin"] = 1
                    characters[gt]["display_name_en"] = orig["name"]
                    characters[gt]["display_name_vi"] = orig["name"]
                    characters[gt]["gender"] = gender
                    if r_en:
                        characters[gt]["race_name_en"] = r_en
                        characters[gt]["race_name_vi"] = r_vi
                elif gt:
                    characters[gt] = {
                        "character_uuid": gt,
                        "internal_name": f"S_Player_{orig['name']}",
                        "display_name_handle": orig["display_handle"],
                        "display_name_en": orig["name"],
                        "display_name_vi": orig["name"],
                        "race_uuid": orig["race_uuid"],
                        "race_name_en": r_en,
                        "race_name_vi": r_vi,
                        "gender": gender,
                        "portrait_key": "",
                        "level_name": "WLD_Main_A",
                        "pos_x": None,
                        "pos_y": None,
                        "pos_z": None,
                        "faction_uuid": "",
                        "anubis_config": "",
                        "is_origin": 1,
                    }

            # 4. Collect all .lsj dialogs in load-order (higher pak wins)
            _emit(progress_cb, "stage_c", 48, "Đang lập danh sách cây hội thoại .lsj...")
            dialog_entries: dict[str, tuple[LspkReader, str]] = {}
            for r in readers:
                for k in r.entries:
                    if "/Story/Dialogs/" in k and k.endswith(".lsj"):
                        dialog_entries[k] = (r, k)
            dlg_list = sorted(dialog_entries.items(), key=lambda x: x[0])
            if max_dialogs > 0:
                dlg_list = dlg_list[:max_dialogs]
            counts["dialog_files_found"] = len(dlg_list)

            # 5. Parse Tags/Flags .lsf for fast human-readable flag resolution (cached)
            _emit(progress_cb, "stage_b", 52, "Đang giải mã danh mục Tags & Flags...")
            flags_catalog: dict[str, tuple[str, str]] = {}
            existing_flags = conn.execute("SELECT flag_uuid, name, description FROM flags_catalog").fetchall()
            if len(existing_flags) > 500:
                for ef in existing_flags:
                    flags_catalog[ef["flag_uuid"]] = (ef["name"], ef["description"])
            else:
                tag_lsf_dir = CACHE_DIR / "tags_lsf"
                tag_lsx_dir = CACHE_DIR / "tags_lsx"
                tag_lsf_dir.mkdir(parents=True, exist_ok=True)
                extracted_tags = 0
                for r in readers:
                    for k in r.entries:
                        if "/Tags/" in k and k.endswith(".lsf"):
                            out_f = tag_lsf_dir / Path(k).name
                            if not out_f.is_file():
                                out_f.write_bytes(r.read_bytes(k))
                                extracted_tags += 1
                if extracted_tags > 0 or not any(tag_lsx_dir.glob("*.lsx")):
                    try:
                        convert_resources_batch(tag_lsf_dir, tag_lsx_dir, "lsf", "lsx", timeout=180)
                    except Exception:
                        pass
                for tf in tag_lsx_dir.glob("*.lsx"):
                    try:
                        rt = ET.fromstring(tf.read_bytes().decode("utf-8-sig", "replace"))
                        for nd in rt.iter("node"):
                            if nd.attrib.get("id") != "Tags":
                                continue
                            a = {x.attrib.get("id"): x.attrib.get("value", "") for x in nd.findall("attribute")}
                            u = a.get("UUID", "").lower()
                            nm = a.get("Name", "")
                            desc = a.get("Description", "")
                            if u and nm:
                                flags_catalog[u] = (nm, desc)
                    except Exception:
                        continue

                # Also extract Public/*/Flags/*.lsf via single fast Divine.exe batch
                flag_lsf_dir = CACHE_DIR / "flags_lsf"
                flag_lsx_dir = CACHE_DIR / "flags_lsx"
                flag_lsf_dir.mkdir(parents=True, exist_ok=True)
                need_conv = not any(flag_lsx_dir.glob("*.lsx"))
                if need_conv:
                    for r in readers:
                        for k in r.entries:
                            if "/Flags/" in k and k.endswith(".lsf"):
                                out_f = flag_lsf_dir / Path(k).name
                                if not out_f.is_file():
                                    out_f.write_bytes(r.read_bytes(k))
                    try:
                        convert_resources_batch(flag_lsf_dir, flag_lsx_dir, "lsf", "lsx", timeout=300)
                    except Exception:
                        pass
                for ff in flag_lsx_dir.glob("*.lsx"):
                    try:
                        rt = ET.fromstring(ff.read_bytes().decode("utf-8-sig", "replace"))
                        for nd in rt.iter("node"):
                            if nd.attrib.get("id") != "Flags":
                                continue
                            a = {x.attrib.get("id"): x.attrib.get("value", "") for x in nd.findall("attribute")}
                            u = a.get("UUID", "").lower()
                            nm = a.get("Name", "")
                            desc = a.get("Description", "")
                            if u and nm:
                                flags_catalog[u] = (nm, desc)
                    except Exception:
                        continue

                if flags_catalog:
                    conn.execute("DELETE FROM flags_catalog")
                    conn.executemany(
                        "INSERT OR REPLACE INTO flags_catalog(flag_uuid, name, description, flag_scope) VALUES(?,?,?,?)",
                        [(u, nm, desc, "flag") for u, (nm, desc) in flags_catalog.items()],
                    )
                    conn.commit()
            counts["flags_catalog"] = len(flags_catalog)

            # ── STAGE C: Stream & Parse .lsj Dialog Trees ──
            _emit(progress_cb, "stage_c", 62, f"Đang phân tích {len(dlg_list):,} cây hội thoại (.lsj)...")
            saved_dialog_ctx: dict[str, tuple[str, str, str, str]] = {}
            saved_node_ctx: dict[tuple[str, str], str] = {}
            try:
                for cr in conn.execute(
                    """
                    SELECT dialog_uuid, synopsis_vi, how_to_trigger_vi, context_ai_model, context_ai_at
                    FROM dialogs
                    WHERE synopsis_vi != '' OR how_to_trigger_vi != ''
                    """
                ).fetchall():
                    saved_dialog_ctx[cr["dialog_uuid"]] = (
                        cr["synopsis_vi"] or "",
                        cr["how_to_trigger_vi"] or "",
                        cr["context_ai_model"] or "",
                        cr["context_ai_at"] or "",
                    )
                for nr in conn.execute(
                    "SELECT dialog_uuid, node_uuid, node_context_vi FROM dialog_nodes WHERE node_context_vi != ''"
                ).fetchall():
                    saved_node_ctx[(nr["dialog_uuid"], nr["node_uuid"])] = nr["node_context_vi"] or ""
            except sqlite3.OperationalError:
                pass
            conn.execute("DELETE FROM dialog_edges")
            conn.execute("DELETE FROM dialog_nodes")
            conn.execute("DELETE FROM dialogs")

            # Also build SpeakerGroups index if available
            sg_map: dict[str, str] = {}
            for cand in LEGACY_GAME_META_CANDIDATES:
                cp = Path(cand) / "lsx_converted"
                if cp.is_dir():
                    for sgf in cp.rglob("SpeakerGroups.lsx"):
                        try:
                            rt = ET.fromstring(sgf.read_bytes().decode("utf-8-sig", "replace"))
                            for nd in rt.iter("node"):
                                if nd.attrib.get("id") == "SpeakerGroup":
                                    a = {x.attrib.get("id"): x.attrib.get("value", "") for x in nd.findall("attribute")}
                                    if a.get("UUID") and a.get("Name"):
                                        sg_map[a["UUID"].lower()] = a["Name"]
                        except Exception:
                            pass

            # Build quick portrait lookup
            portrait_idx = build_portrait_index(gd)
            for cu, cobj in characters.items():
                pk = cobj.get("portrait_key", "")
                if not pk and cobj.get("is_origin"):
                    slug = re.sub(r"[^a-z0-9_]", "", (cobj.get("display_name_en") or "").lower())
                    ohit = portrait_idx.get(f"origin:{slug}")
                    if ohit:
                        pk = Path(ohit[1]).stem
                        cobj["portrait_key"] = pk
                if pk and (pk.lower() in portrait_idx or f"uid:{'-'.join(pk.lower().split('-')[:5])}" in portrait_idx):
                    cobj["portrait_url"] = f"/api/assets/portrait/{sanitize_asset_name(pk)}"
                else:
                    cobj["portrait_url"] = ""

            conn.execute("DELETE FROM characters")
            conn.executemany(
                """
                INSERT INTO characters(
                    character_uuid, internal_name, display_name_handle, display_name_en, display_name_vi,
                    race_uuid, race_name_en, race_name_vi, gender, portrait_key, portrait_url,
                    level_name, pos_x, pos_y, pos_z, faction_uuid, anubis_config, is_origin
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        c["character_uuid"], c["internal_name"], c["display_name_handle"], c["display_name_en"],
                        c["display_name_vi"], c["race_uuid"], c["race_name_en"], c["race_name_vi"], c["gender"],
                        c["portrait_key"], c["portrait_url"], c["level_name"], c["pos_x"], c["pos_y"], c["pos_z"],
                        c["faction_uuid"], c["anubis_config"], c["is_origin"],
                    )
                    for c in characters.values()
                ],
            )
            conn.commit()
            counts["characters"] = len(characters)

            dialog_batch = []
            node_batch = []
            edge_batch = []
            string_updates: dict[str, tuple] = {}  # handle -> context metadata
            total_nodes = 0
            total_dialogs = 0
            speaker_freq: dict[str, int] = {}

            for i, (internal_path, (reader, _)) in enumerate(dlg_list):
                if i % 500 == 0 and i > 0:
                    pct = 62 + int(22 * (i / max(1, len(dlg_list))))
                    _emit(progress_cb, "stage_c", pct, f"Đang phân tích hội thoại {i:,}/{len(dlg_list):,}...")
                try:
                    doc = json.loads(reader.read_bytes(internal_path).decode("utf-8-sig"))
                except Exception:
                    continue
                regions = doc.get("save", {}).get("regions", {})
                dlg = regions.get("dialog")
                ed_root = regions.get("editorData") or {}
                if not isinstance(dlg, dict):
                    continue
                dlg_uuid = str(_val(dlg.get("UUID"), "")).lower()
                if not dlg_uuid:
                    continue
                dlg_name = Path(internal_path).stem
                act, map_key, area_vi = _infer_act_map_area(dlg_name, internal_path)
                synopsis = str(_val(ed_root.get("synopsis"), "")).strip()
                how_to_trigger = str(_val(ed_root.get("HowToTrigger"), "")).strip()
                category = str(_val(dlg.get("category"), "")).strip()
                automated = 1 if _val(dlg.get("automated"), False) else 0
                timeline_id = str(_val(dlg.get("TimelineId"), ""))

                # Speaker list
                slot_to_speaker: dict[int, dict] = {}
                speakers_out: list[dict] = []
                for sb in dlg.get("speakerlist") or []:
                    if not isinstance(sb, dict):
                        continue
                    for sp in sb.get("speaker") or []:
                        if not isinstance(sp, dict):
                            continue
                        try:
                            sidx = int(str(_val(sp.get("index"), "0")))
                        except ValueError:
                            continue
                        raw_list = str(_val(sp.get("list"), ""))
                        uuids = [u.strip().lower() for u in raw_list.split(";") if u.strip()]
                        resolved = None
                        for u in uuids:
                            if u in characters:
                                resolved = characters[u]
                                break
                        if resolved:
                            r_en, r_vi = humanize_speaker_label(
                                resolved["display_name_en"] or resolved["internal_name"],
                                resolved["display_name_vi"] or resolved["display_name_en"] or resolved["internal_name"],
                                resolved["internal_name"],
                            )
                            s_info = {
                                "slot": sidx,
                                "uuid": resolved["character_uuid"],
                                "name_en": r_en,
                                "name_vi": r_vi,
                                "race": resolved["race_name_vi"] or resolved["race_name_en"] or "",
                                "gender": resolved["gender"],
                                "portrait_url": resolved["portrait_url"],
                                "portrait_key": resolved["portrait_key"],
                            }
                            if resolved["portrait_key"]:
                                speaker_freq[resolved["portrait_key"]] = speaker_freq.get(resolved["portrait_key"], 0) + 1
                        elif PLAYER_SPEAKER_TAG in uuids:
                            s_info = {"slot": sidx, "uuid": "player", "name_en": "Player (Tav)", "name_vi": "Người chơi (Bạn)", "race": "", "gender": "Neutral", "portrait_url": "", "portrait_key": ""}
                        else:
                            first_u = uuids[0] if uuids else f"slot_{sidx}"
                            fallback_nm = sg_map.get(first_u) or (flags_catalog[first_u][0] if first_u in flags_catalog else f"Nhân vật #{sidx}")
                            f_en, f_vi = humanize_speaker_label(fallback_nm, fallback_nm, fallback_nm)
                            s_info = {"slot": sidx, "uuid": first_u, "name_en": f_en, "name_vi": f_vi, "race": "", "gender": "Neutral", "portrait_url": "", "portrait_key": ""}
                        slot_to_speaker[sidx] = s_info
                        speakers_out.append(s_info)

                # Default addressed listeners
                default_listener: dict[int, int] = {}
                for dab in dlg.get("DefaultAddressedSpeakers") or []:
                    if not isinstance(dab, dict):
                        continue
                    for obj in dab.get("Object") or []:
                        if isinstance(obj, dict):
                            mk = int(_val(obj.get("MapKey"), -1))
                            mv = int(_val(obj.get("MapValue"), -1))
                            default_listener[mk] = mv

                nodes_wrapper = (dlg.get("nodes") or [{}])[0]
                root_nodes = []
                for rn in nodes_wrapper.get("RootNodes") or []:
                    if isinstance(rn, dict):
                        rv = str(_val(rn.get("RootNodes"), "")).lower()
                        if rv:
                            root_nodes.append(rv)
                raw_nodes = nodes_wrapper.get("node") or []

                dlg_handles: set[str] = set()
                dlg_has_approval = 0
                dlg_has_roll = 0
                dlg_approvals: dict[str, int] = {}

                for ord_i, nd in enumerate(raw_nodes):
                    if not isinstance(nd, dict):
                        continue
                    nuuid = str(_val(nd.get("UUID"), "")).lower()
                    if not nuuid:
                        continue
                    ctor = str(_val(nd.get("constructor"), "Unknown"))
                    is_root = 1 if _val(nd.get("Root"), False) else 0
                    is_end = 1 if _val(nd.get("endnode"), False) else 0
                    show_once = 1 if _val(nd.get("ShowOnce"), False) else 0
                    sslot = int(_val(nd.get("speaker"), -1))
                    if sslot == NARRATOR_SPEAKER_SLOT:
                        spk_uuid = "narrator"
                        spk_name = "Người Dẫn Truyện"
                    elif sslot in slot_to_speaker:
                        spk_uuid = slot_to_speaker[sslot]["uuid"]
                        spk_name = slot_to_speaker[sslot]["name_vi"]
                    else:
                        spk_uuid = ""
                        spk_name = "Người Dẫn Truyện" if ctor == "TagAnswer" and sslot == -1 else ""

                    lslot = default_listener.get(sslot, -1)
                    if lslot in slot_to_speaker:
                        lst_uuid = slot_to_speaker[lslot]["uuid"]
                    elif len(speakers_out) == 2 and sslot in (0, 1):
                        lst_uuid = slot_to_speaker.get(1 - sslot, {}).get("uuid", "")
                    else:
                        lst_uuid = "player" if spk_uuid not in ("player", "narrator", "") else ""

                    ed = _parse_editor_data(nd)
                    ctx_parts = [ed.get(k, "").strip() for k in ("NodeContext", "InternalNodeContext", "CinematicNodeContext") if ed.get(k, "").strip()]
                    node_ctx = " | ".join(ctx_parts)

                    jump_target = str(_val(nd.get("jumptarget"), "")).lower() or None
                    jump_pt = int(_val(nd.get("jumptargetpoint"), 0)) if nd.get("jumptargetpoint") is not None else None
                    source_node = str(_val(nd.get("SourceNode"), "")).lower() or None
                    pop_level = int(_val(nd.get("PopLevel"), 0)) if nd.get("PopLevel") is not None else None

                    roll_type = str(_val(nd.get("RollType"), "")) or (ctor if "Roll" in ctor and ctor != "RollResult" else None)
                    roll_ability = str(_val(nd.get("Ability"), "")) or None
                    roll_skill = str(_val(nd.get("Skill"), "")) or None
                    dc_uuid = str(_val(nd.get("DifficultyClassID"), "")).lower() or None
                    dc_val = dc_map[dc_uuid][1] if (dc_uuid and dc_uuid in dc_map) else None
                    roll_adv = int(_val(nd.get("Advantage"), 0)) if nd.get("Advantage") is not None else 0
                    roll_success = (1 if _val(nd.get("Success"), False) else 0) if "Success" in nd else None
                    if roll_type or dc_val is not None:
                        dlg_has_roll = 1

                    appr_uuid = str(_val(nd.get("ApprovalRatingID"), "")).lower() or None
                    appr_deltas = approval_reactions.get(appr_uuid, []) if appr_uuid else []
                    max_abs = 0
                    if appr_deltas:
                        dlg_has_approval = 1
                        for ad in appr_deltas:
                            cn = ad["companion"]
                            dv = ad["delta"]
                            max_abs = max(max_abs, abs(dv))
                            if cn not in dlg_approvals or abs(dv) > abs(dlg_approvals[cn]):
                                dlg_approvals[cn] = dv

                    cflags = _parse_flag_groups(nd.get("checkflags") or [], flags_catalog)
                    sflags = _parse_flag_groups(nd.get("setflags") or [], flags_catalog)
                    consequences = _classify_consequences(sflags, cflags, ctor)

                    # TaggedTexts
                    tt_out: list[dict] = []
                    for ttb in nd.get("TaggedTexts") or []:
                        if not isinstance(ttb, dict):
                            continue
                        for tt in ttb.get("TaggedText") or []:
                            if not isinstance(tt, dict):
                                continue
                            rule_tags: list[str] = []
                            for rg in tt.get("RuleGroup") or []:
                                for rlist in (rg.get("Rules") or []) if isinstance(rg, dict) else []:
                                    for rule in (rlist.get("Rule") or []) if isinstance(rlist, dict) else []:
                                        for tglist in (rule.get("Tags") or []) if isinstance(rule, dict) else []:
                                            for tg in (tglist.get("Tag") or []) if isinstance(tglist, dict) else []:
                                                tu = str(_val(tg.get("Object"), "")).lower()
                                                if tu:
                                                    rule_tags.append(flags_catalog.get(tu, (tu[:8], ""))[0])
                            for txlist in tt.get("TagTexts") or []:
                                for tx in (txlist.get("TagText") or []) if isinstance(txlist, dict) else []:
                                    if not isinstance(tx, dict):
                                        continue
                                    tto = tx.get("TagText")
                                    if not isinstance(tto, dict):
                                        continue
                                    h = str(tto.get("handle", "")).strip()
                                    if not h:
                                        continue
                                    stype = str(tto.get("type", "TranslatedString"))
                                    ver = int(tto.get("version", 1) or 1)
                                    fs_args = _collect_fs_args(tto) if stype == "TranslatedFSString" else []
                                    line_id = str(_val(tx.get("LineId"), ""))
                                    tt_out.append({
                                        "handle": h,
                                        "version": ver,
                                        "type": stype,
                                        "rule_tags": rule_tags,
                                        "line_id": line_id,
                                        "fs_args": fs_args,
                                    })
                                    dlg_handles.add(h)
                                    # Record primary context on string
                                    if h not in string_updates or (not automated and string_updates[h][0]):
                                        cat_b = "narrator" if sslot == NARRATOR_SPEAKER_SLOT else "dialog"
                                        string_updates[h] = (
                                            automated,
                                            stype,
                                            json.dumps(fs_args, ensure_ascii=False) if fs_args else "[]",
                                            cat_b,
                                            dlg_uuid,
                                            nuuid,
                                            spk_uuid,
                                            spk_name,
                                            act,
                                            map_key,
                                            area_vi,
                                            1 if appr_deltas else 0,
                                            max_abs,
                                            1 if (roll_type or dc_val is not None) else 0,
                                        )

                    # Children edges
                    child_ord = 0
                    for cb_obj in nd.get("children") or []:
                        if not isinstance(cb_obj, dict):
                            continue
                        for cnode in cb_obj.get("child") or []:
                            if isinstance(cnode, dict):
                                cu = str(_val(cnode.get("UUID"), "")).lower()
                                if cu:
                                    edge_batch.append((dlg_uuid, nuuid, cu, child_ord))
                                    child_ord += 1

                    node_batch.append((
                        dlg_uuid, nuuid, ord_i, ctor, sslot, spk_uuid, lst_uuid,
                        is_root, is_end, show_once,
                        ed.get("logicalname", ""), ed.get("Emotion", ""), ed.get("Attitude", ""),
                        ed.get("StateChangeTags", ""), node_ctx, ed.get("position", ""),
                        jump_target, jump_pt, source_node, pop_level,
                        roll_type, roll_ability, roll_skill, dc_uuid, dc_val, roll_adv, roll_success,
                        appr_uuid, json.dumps(appr_deltas, ensure_ascii=False),
                        json.dumps(cflags, ensure_ascii=False), json.dumps(sflags, ensure_ascii=False),
                        json.dumps(consequences, ensure_ascii=False), json.dumps(tt_out, ensure_ascii=False),
                    ))
                    total_nodes += 1

                trans_cnt = sum(1 for h in dlg_handles if vi100_base.get(h, "").strip())
                appr_summary = [{"companion": k, "delta": v} for k, v in sorted(dlg_approvals.items())]
                dialog_batch.append((
                    dlg_uuid, dlg_name, internal_path, act, map_key, dlg_name.split("_", 1)[0].upper(),
                    area_vi, category, automated, synopsis, how_to_trigger, timeline_id,
                    json.dumps(speakers_out, ensure_ascii=False), json.dumps(root_nodes, ensure_ascii=False),
                    len(raw_nodes), len(dlg_handles), trans_cnt, dlg_has_approval,
                    json.dumps(appr_summary, ensure_ascii=False), dlg_has_roll,
                ))
                total_dialogs += 1

                _insert_dialogs_sql = """
                    INSERT OR REPLACE INTO dialogs(
                        dialog_uuid, name, internal_path, act, map_key, subregion_key,
                        area_name_vi, category, automated, synopsis, how_to_trigger, timeline_id,
                        speakers_json, root_nodes_json, node_count, line_count, translated_count,
                        has_approval, approval_summary_json, has_roll
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
                _insert_nodes_sql = """
                    INSERT OR REPLACE INTO dialog_nodes(
                        dialog_uuid, node_uuid, ord_index, constructor, speaker_slot, speaker_uuid, listener_uuid,
                        is_root, is_end, show_once, logical_name, emotion, attitude, visual_state, node_context,
                        editor_pos, jump_target_uuid, jump_target_point, source_node_uuid, pop_level,
                        roll_type, roll_ability, roll_skill, roll_dc_uuid, roll_dc_value, roll_advantage, roll_success,
                        approval_rating_uuid, approval_deltas_json, check_flags_json, set_flags_json,
                        consequences_json, tagged_texts_json
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
                _insert_edges_sql = """
                    INSERT OR REPLACE INTO dialog_edges(
                        dialog_uuid, parent_uuid, child_uuid, ord
                    ) VALUES(?,?,?,?)
                """

                if len(node_batch) >= 25000:
                    conn.executemany(_insert_dialogs_sql, dialog_batch)
                    conn.executemany(_insert_nodes_sql, node_batch)
                    conn.executemany(_insert_edges_sql, edge_batch)
                    conn.commit()
                    dialog_batch.clear()
                    node_batch.clear()
                    edge_batch.clear()

            if dialog_batch or node_batch or edge_batch:
                _insert_dialogs_sql = """
                    INSERT OR REPLACE INTO dialogs(
                        dialog_uuid, name, internal_path, act, map_key, subregion_key,
                        area_name_vi, category, automated, synopsis, how_to_trigger, timeline_id,
                        speakers_json, root_nodes_json, node_count, line_count, translated_count,
                        has_approval, approval_summary_json, has_roll
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
                _insert_nodes_sql = """
                    INSERT OR REPLACE INTO dialog_nodes(
                        dialog_uuid, node_uuid, ord_index, constructor, speaker_slot, speaker_uuid, listener_uuid,
                        is_root, is_end, show_once, logical_name, emotion, attitude, visual_state, node_context,
                        editor_pos, jump_target_uuid, jump_target_point, source_node_uuid, pop_level,
                        roll_type, roll_ability, roll_skill, roll_dc_uuid, roll_dc_value, roll_advantage, roll_success,
                        approval_rating_uuid, approval_deltas_json, check_flags_json, set_flags_json,
                        consequences_json, tagged_texts_json
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """
                _insert_edges_sql = """
                    INSERT OR REPLACE INTO dialog_edges(
                        dialog_uuid, parent_uuid, child_uuid, ord
                    ) VALUES(?,?,?,?)
                """
                conn.executemany(_insert_dialogs_sql, dialog_batch)
                conn.executemany(_insert_nodes_sql, node_batch)
                conn.executemany(_insert_edges_sql, edge_batch)
                conn.commit()

            counts["dialogs_indexed"] = total_dialogs
            counts["dialog_nodes_indexed"] = total_nodes

            # Apply context metadata updates back onto strings
            _emit(progress_cb, "stage_c", 86, f"Đang gắn ngữ cảnh lên {len(string_updates):,} dòng thoại...")
            conn.executemany(
                """
                UPDATE strings
                SET string_type = ?, fs_args_json = ?, category_bucket = ?,
                    primary_dialog_uuid = ?, primary_node_uuid = ?, primary_speaker_uuid = ?,
                    speaker_name = ?, act = ?, map_key = ?, area_name = ?,
                    has_approval = ?, max_approval_abs = ?, has_roll = ?
                WHERE handle = ?
                """,
                [
                    (v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11], v[12], v[13], h)
                    for h, v in string_updates.items()
                ],
            )
            conn.commit()
            # Ensure positional-argument strings ([1]..[N]) remain tagged as TranslatedFSString
            conn.execute(
                "UPDATE strings SET string_type = 'TranslatedFSString' WHERE source_en GLOB '*[[][1-9][]]*' AND string_type = 'TranslatedString'"
            )
            conn.commit()

        finally:
            for r in readers:
                r.close()

        # ── STAGE D: Maps, Portraits & Skill Icons ──
        _emit(progress_cb, "stage_d", 90, "Đang giải nén bản đồ thực tế từng Chương, chân dung nhân vật & biểu tượng...")
        try:
            from backend.core.vtex_extractor import extract_act_maps_from_vtex
            extract_act_maps_from_vtex(data_dir, MAPS_DIR)
        except Exception:
            pass
        game_pak = data_dir / "Game.pak"
        if game_pak.is_file():
            try:
                with LspkReader(game_pak) as gr:
                    for rel_dds, out_name in (
                        ("Public/Game/GUI/Assets/Map/BG3_Worldmap_A.DDS", "BG3_Worldmap_A.png"),
                        ("Public/Game/GUI/Assets/Map/worldMap_bg.DDS", "worldMap_bg.png"),
                    ):
                        if rel_dds in gr.entries and not (MAPS_DIR / out_name).is_file():
                            dds_bytes_to_png(gr.read_bytes(rel_dds), MAPS_DIR / out_name, max_size=(2048, 1200))
            except Exception:
                pass

        # Pre-extract Origin portraits + most frequent speakers (others extracted lazily on-demand)
        top_keys = [k for k, _ in sorted(speaker_freq.items(), key=lambda x: -x[1])[:extract_portraits_limit]]
        for r_orig in conn.execute("SELECT portrait_key FROM characters WHERE is_origin = 1 AND portrait_key != ''").fetchall():
            if r_orig["portrait_key"] not in top_keys:
                top_keys.insert(0, r_orig["portrait_key"])
        extracted_portraits = 0
        # Open Gustav_Textures once for batch portrait extraction
        pidx = build_portrait_index(gd)
        by_pak: dict[str, list[tuple[str, str]]] = {}
        for pk in top_keys:
            safe = sanitize_asset_name(pk)
            if (PORTRAITS_DIR / f"{safe}.png").is_file():
                extracted_portraits += 1
                continue
            hit = pidx.get(pk.lower())
            if not hit:
                parts = pk.lower().split("-")
                if len(parts) >= 5:
                    hit = pidx.get("uid:" + "-".join(parts[:5]))
            if hit:
                by_pak.setdefault(hit[0], []).append((pk, hit[1]))
        for pak_path, items in by_pak.items():
            try:
                with LspkReader(pak_path) as pr:
                    for pk, ipath in items:
                        out_png = PORTRAITS_DIR / f"{sanitize_asset_name(pk)}.png"
                        try:
                            dds_bytes_to_png(pr.read_bytes(ipath), out_png, max_size=(152, 152))
                            extracted_portraits += 1
                        except Exception:
                            continue
            except Exception:
                continue
        counts["portraits_cached"] = extracted_portraits

        # Crop a curated set of skill/ability icons from Icons.pak + Shared.pak atlas
        icons_pak = data_dir / "Icons.pak"
        shared_pak = data_dir / "Shared.pak"
        if icons_pak.is_file() and shared_pak.is_file():
            try:
                with LspkReader(shared_pak) as sr, LspkReader(icons_pak) as ir:
                    uv_key = next((k for k in sr.entries if k.endswith("Public/Shared/GUI/Icons_Skills.lsx")), None)
                    dds_key = "Public/Shared/Assets/Textures/Icons/Icons_Skills.dds"
                    if uv_key and dds_key in ir.entries:
                        uvs = parse_icon_atlas_uvs(sr.read_bytes(uv_key))
                        subset = {k for k in uvs if any(t in k for t in ("Action_Attack", "Action_Hide", "Action_Dash", "Action_Help", "Spell_Evocation_Fireball", "Spell_Enchantment_CharmPerson", "PassiveFeature", "Skill_", "Check_", "Roll_"))}
                        if not subset:
                            subset = set(list(uvs.keys())[:40])
                        else:
                            subset = set(list(sorted(subset))[:80])
                        counts["icons_cached"] = crop_atlas_icons(ir.read_bytes(dds_key), uvs, ICONS_DIR, subset)
            except Exception:
                pass

        # Restore cached AI/manual Vietnamese dialog & node context translations if re-extracted
        if "saved_dialog_ctx" in locals() and saved_dialog_ctx:
            conn.executemany(
                """
                UPDATE dialogs
                SET synopsis_vi = ?, how_to_trigger_vi = ?, context_ai_model = ?, context_ai_at = ?
                WHERE dialog_uuid = ?
                """,
                [(sv, tv, cm, ca, du) for du, (sv, tv, cm, ca) in saved_dialog_ctx.items()],
            )
        if "saved_node_ctx" in locals() and saved_node_ctx:
            conn.executemany(
                "UPDATE dialog_nodes SET node_context_vi = ? WHERE dialog_uuid = ? AND node_uuid = ?",
                [(nv, du, nu) for (du, nu), nv in saved_node_ctx.items()],
            )
        seed_pretranslated_dialog_contexts(conn)

        # Populate 2D maps & encounters
        _emit(progress_cb, "stage_d", 94, "Đang liên kết điểm chạm trán Bản đồ 2D với hội thoại thực...")
        m_cnt, e_cnt = populate_maps_and_encounters(conn)
        counts["maps_2d"] = m_cnt
        counts["map_encounters"] = e_cnt

        # Rebuild FTS5 index & restore triggers
        _emit(progress_cb, "stage_d", 97, "Đang xây dựng chỉ mục tìm kiếm toàn văn FTS5...")
        rebuild_fts(conn)
        conn.executescript(CREATE_FTS_TRIGGERS_SQL)

        set_meta(conn, "game_data_dir", gd)
        set_meta(conn, "release_dir", rd)
        set_meta(conn, "extracted_at", utc_now())
        set_meta(conn, "counts_json", json.dumps(counts, ensure_ascii=False))
        conn.commit()

        GLOBAL_MATCHER.reload_from_db(conn)
        elapsed = round(time.perf_counter() - t0, 2)
        counts["elapsed_sec"] = elapsed

        _emit(progress_cb, "done", 100, f"Hoàn tất trích xuất & lập chỉ mục trong {elapsed}s!", counts)
        with _EXTRACT_LOCK:
            EXTRACT_STATE["running"] = False
            EXTRACT_STATE["finished_at"] = utc_now()
        return counts
    except Exception as exc:
        try:
            conn.executescript(CREATE_FTS_TRIGGERS_SQL)
            conn.commit()
        except Exception:
            pass
        with _EXTRACT_LOCK:
            EXTRACT_STATE["running"] = False
            EXTRACT_STATE["phase"] = "error"
            EXTRACT_STATE["error"] = str(exc)
            EXTRACT_STATE["detail"] = f"Lỗi: {exc}"
        raise
    finally:
        conn.close()


def refresh_maps_and_speakers(conn: sqlite3.Connection) -> dict:
    """Fast in-place migration: humanize raw S_*/GROUP_* speaker labels, normalize Lae'zel/Hirelings, seed Vietnamese contexts, and rebuild 2D map encounters."""
    _migrate_columns(conn)
    alias_keys = list(_KNOWN_ALIAS_LOWER.keys())
    alias_ph = ",".join("?" * len(alias_keys))

    chars_updated = 0
    for r in conn.execute(
        f"""
        SELECT character_uuid, internal_name, display_name_en, display_name_vi
        FROM characters
        WHERE display_name_en LIKE 'S\\_%' ESCAPE '\\'
           OR display_name_en LIKE 'GROUP\\_%' ESCAPE '\\'
           OR display_name_vi LIKE 'S\\_%' ESCAPE '\\'
           OR display_name_vi LIKE 'GROUP\\_%' ESCAPE '\\'
           OR display_name_en LIKE 'Hireling\\_%' ESCAPE '\\'
           OR display_name_vi LIKE 'Hireling\\_%' ESCAPE '\\'
           OR LOWER(display_name_en) IN ({alias_ph})
           OR LOWER(display_name_vi) IN ({alias_ph})
           OR LOWER(internal_name) IN ({alias_ph})
        """,
        [*alias_keys, *alias_keys, *alias_keys],
    ).fetchall():
        new_en, new_vi = humanize_speaker_label(r["display_name_en"], r["display_name_vi"], r["internal_name"])
        if new_en != r["display_name_en"] or new_vi != r["display_name_vi"]:
            conn.execute(
                "UPDATE characters SET display_name_en = ?, display_name_vi = ? WHERE character_uuid = ?",
                (new_en, new_vi, r["character_uuid"]),
            )
            chars_updated += 1

    dialogs_updated = 0
    for r in conn.execute(
        """
        SELECT dialog_uuid, speakers_json FROM dialogs
        WHERE speakers_json LIKE '%S\\_%' ESCAPE '\\'
           OR speakers_json LIKE '%GROUP\\_%' ESCAPE '\\'
           OR speakers_json LIKE '%PUZZLE\\_%' ESCAPE '\\'
           OR speakers_json LIKE '%Hireling\\_%' ESCAPE '\\'
           OR speakers_json LIKE '%Laezel%'
        """
    ).fetchall():
        spks = json.loads(r["speakers_json"] or "[]")
        changed = False
        for s in spks:
            raw_en = str(s.get("name_en") or "")
            raw_vi = str(s.get("name_vi") or "")
            needs = (
                is_raw_internal_speaker(raw_en)
                or is_raw_internal_speaker(raw_vi)
                or raw_en.lower() in _KNOWN_ALIAS_LOWER
                or raw_vi.lower() in _KNOWN_ALIAS_LOWER
            )
            if needs:
                n_en, n_vi = humanize_speaker_label(raw_en, raw_vi, raw_en)
                if n_en != raw_en or n_vi != raw_vi:
                    s["name_en"] = n_en
                    s["name_vi"] = n_vi
                    changed = True
        if changed:
            conn.execute(
                "UPDATE dialogs SET speakers_json = ? WHERE dialog_uuid = ?",
                (json.dumps(spks, ensure_ascii=False), r["dialog_uuid"]),
            )
            dialogs_updated += 1

    strings_updated = 0
    for r in conn.execute(
        f"""
        SELECT DISTINCT speaker_name FROM strings
        WHERE speaker_name LIKE 'S\\_%' ESCAPE '\\'
           OR speaker_name LIKE 'GROUP\\_%' ESCAPE '\\'
           OR speaker_name LIKE 'PUZZLE\\_%' ESCAPE '\\'
           OR speaker_name LIKE 'Hireling\\_%' ESCAPE '\\'
           OR LOWER(speaker_name) IN ({alias_ph})
        """,
        alias_keys,
    ).fetchall():
        raw_nm = r["speaker_name"]
        _, n_vi = humanize_speaker_label(raw_nm, raw_nm, raw_nm)
        if n_vi != raw_nm:
            cur = conn.execute("UPDATE strings SET speaker_name = ? WHERE speaker_name = ?", (n_vi, raw_nm))
            strings_updated += cur.rowcount

    conn.execute(
        "UPDATE strings SET string_type = 'TranslatedFSString' WHERE source_en GLOB '*[[][1-9][]]*' AND string_type = 'TranslatedString'"
    )
    seeded = seed_pretranslated_dialog_contexts(conn)
    conn.commit()
    maps_cnt, enc_cnt = populate_maps_and_encounters(conn)
    fs_cnt = conn.execute("SELECT COUNT(*) FROM strings WHERE string_type = 'TranslatedFSString'").fetchone()[0]
    return {
        "characters_updated": chars_updated,
        "dialogs_updated": dialogs_updated,
        "strings_speaker_updated": strings_updated,
        "seeded_contexts": seeded,
        "maps_2d": maps_cnt,
        "map_encounters": enc_cnt,
        "fs_string_count": fs_cnt,
    }
