import os
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = APP_ROOT / "tools"
LSLIB_DIR = TOOLS_DIR / "LSLib"
DIVINE_EXE = LSLIB_DIR / "Divine.exe"

DATA_DIR = APP_ROOT / "data"
DB_PATH = DATA_DIR / "studio.sqlite"
CACHE_DIR = DATA_DIR / "cache"
ASSETS_DIR = DATA_DIR / "assets"
PORTRAITS_DIR = ASSETS_DIR / "portraits"
ICONS_DIR = ASSETS_DIR / "icons"
MAPS_DIR = ASSETS_DIR / "maps"
EXPORTS_DIR = DATA_DIR / "exports"
STATIC_DIR = APP_ROOT / "backend" / "static"

THUVIEN_PATH = APP_ROOT / "thuvien.json"
AI_SETTINGS_LOCAL_PATH = DATA_DIR / "ai_settings.local.json"
LOCAL_ENV_PATH = APP_ROOT / ".env"

BUNDLED_VIETHOA_DIR_NAME = "Baldur's Gate 3 Việt hóa VNT93 _ Bản dịch 16-12-2026"
BUNDLED_VIETHOA_DIR = APP_ROOT / BUNDLED_VIETHOA_DIR_NAME

DEFAULT_GAME_DATA_CANDIDATES = [
    r"D:\Baldur's Gate 3\Data",
    r"C:\Baldur's-Gate-3-AnkerGames\Baldur's Gate 3\Data",
    r"C:\Program Files (x86)\Steam\steamapps\common\Baldurs Gate 3\Data",
    r"D:\SteamLibrary\steamapps\common\Baldurs Gate 3\Data",
    r"E:\Baldur's Gate 3\Data",
    r"C:\GOG Games\Baldur's Gate 3\Data",
]

PROTECTED_READONLY_RELEASE_DIRS = [
    r"e:\Việt hóa\3 Baldur's Gate 3",
    r"E:\Việt hóa\3 Baldur's Gate 3",
    r"C:\Users\tuyen\OneDrive\Desktop\3 Baldur's Gate 3",
    r"c:\Users\tuyen\OneDrive\Desktop\ViethoaBG3 25669 1 2026-10-09T03-54Z CoqglVTUp",
    r"C:\Users\tuyen\.gemini\antigravity\scratch\bg3_ram_mod",
]

DEFAULT_RELEASE_CANDIDATES = [
    str(BUNDLED_VIETHOA_DIR),
    r"e:\Việt hóa\3 Baldur's Gate 3",
    r"E:\Việt hóa\3 Baldur's Gate 3",
    r"C:\Users\tuyen\OneDrive\Desktop\3 Baldur's Gate 3",
]

# Read-only pre-extracted reference cache from prior session (if present, accelerates _merged.lsf reads)
LEGACY_GAME_META_CANDIDATES = [
    r"C:\Users\tuyen\.gemini\antigravity\brain\31a2653e-2e8e-48a5-beca-b8f6ac815152\scratch\v2\game_meta",
]

# Exact 8 gender override slots: slot = 3 * speakerGender + listenerGender - 1
GENDER_SLOTS = [
    (0, "M->F", "vietnamese_to_F.loca", "english_to_F.loca"),
    (1, "M->X", "vietnamese_M_to_X.loca", "english_M_to_X.loca"),
    (2, "F->M", r"Gender\Female\vietnamese.loca", r"Gender\Female\english.loca"),
    (3, "F->F", r"Gender\Female\vietnamese_to_F.loca", r"Gender\Female\english_to_F.loca"),
    (4, "F->X", r"Gender\Female\vietnamese_F_to_X.loca", r"Gender\Female\english_F_to_X.loca"),
    (5, "X->M", r"Gender\Neutral\vietnamese_X_to_M.loca", r"Gender\Neutral\english_X_to_M.loca"),
    (6, "X->F", r"Gender\Neutral\vietnamese_X_to_F.loca", r"Gender\Neutral\english_X_to_F.loca"),
    (7, "X->X", r"Gender\Neutral\vietnamese_X_to_X.loca", r"Gender\Neutral\english_X_to_X.loca"),
]

# Known read-only roots that write operations must NEVER target
READONLY_GUARD_NAMES = {
    "english.pak",
    "gustav.pak",
    "gustavx.pak",
    "shared.pak",
    "icons.pak",
    "game.pak",
    "gustav_textures.pak",
    "virtualtextures.pak",
}

PROTECTED_LOADSCREEN_DDS = {
    "loadscreen_bg.dds",
    "loadscreen_bgartwork_14.dds",
    "loadscreen_bgartwork_15.dds",
}


def ensure_dirs() -> None:
    for p in (DATA_DIR, CACHE_DIR, ASSETS_DIR, PORTRAITS_DIR, ICONS_DIR, MAPS_DIR, EXPORTS_DIR, STATIC_DIR):
        p.mkdir(parents=True, exist_ok=True)


def detect_game_data_dir() -> str:
    env_val = os.environ.get("BG3_DATA_DIR", "").strip()
    if env_val and Path(env_val).is_dir():
        return env_val
    for cand in DEFAULT_GAME_DATA_CANDIDATES:
        if Path(cand).is_dir() and (Path(cand) / "Localization" / "English.pak").is_file():
            return cand
    return ""


def _same_path(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except Exception:
        return os.path.normcase(str(a)) == os.path.normcase(str(b))


def resolve_viethoa_paths(folder: str | Path) -> dict:
    """Resolve bg3_viethoa.bg3vh and glossary JSON across any BG3 Việt hóa folder layout."""
    raw = Path(folder) if str(folder or "").strip() else BUNDLED_VIETHOA_DIR
    root = raw
    exists = root.is_dir()

    # Detect layout: full release root | Thư mục Việt Hóa | bin\BG3VietHoa | bare folder
    bg3vh_candidates = [
        root / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh",
        root / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh",
        root / "bg3_viethoa.bg3vh",
    ]
    bg3vh_path = next((p for p in bg3vh_candidates if p.is_file()), bg3vh_candidates[0])
    has_bg3vh = bg3vh_path.is_file()

    # If user picked Thư mục Việt Hóa or bin\BG3VietHoa, infer canonical release root when sibling Hướng dẫn/bin exist
    inferred_root = root
    if exists:
        if (root / "Thư mục Việt Hóa").is_dir() or (root / "Hướng dẫn").is_dir():
            inferred_root = root
        elif (root / "bin" / "BG3VietHoa").is_dir() and root.parent.is_dir() and (
            (root.parent / "Hướng dẫn").is_dir() or root.name.lower() == "thư mục việt hóa"
        ):
            inferred_root = root.parent
        elif root.name.lower() == "bg3viethoa" and root.parent.name.lower() == "bin":
            gp = root.parent.parent
            if gp.parent.is_dir() and ((gp.parent / "Hướng dẫn").is_dir() or gp.name.lower() == "thư mục việt hóa"):
                inferred_root = gp.parent
            else:
                inferred_root = gp

    glossary_candidates = [
        inferred_root / "Hướng dẫn" / "BG3_Glossary_ThuVienChuan.json",
        root / "Hướng dẫn" / "BG3_Glossary_ThuVienChuan.json",
        inferred_root / "BG3_Glossary_ThuVienChuan.json",
        root / "BG3_Glossary_ThuVienChuan.json",
        inferred_root / "thuvien.json",
        root / "thuvien.json",
    ]
    glossary_path = next((p for p in glossary_candidates if p.is_file()), glossary_candidates[0])
    has_glossary = glossary_path.is_file()

    dll_candidates = [
        inferred_root / "Thư mục Việt Hóa" / "bin" / "version.dll",
        root / "bin" / "version.dll",
        root.parent / "version.dll",
    ]
    has_version_dll = any(p.is_file() for p in dll_candidates)

    voice_candidates = [
        inferred_root / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "vfs_voice",
        root / "bin" / "BG3VietHoa" / "vfs_voice",
        root / "vfs_voice",
    ]
    has_voice = any(p.is_dir() and any(p.rglob("*.wem")) for p in voice_candidates)

    return {
        "input_path": str(raw),
        "root_dir": inferred_root,
        "bg3vh_path": bg3vh_path,
        "glossary_json_path": glossary_path,
        "has_bg3vh": has_bg3vh,
        "has_glossary": has_glossary,
        "has_version_dll": has_version_dll,
        "has_voice": has_voice,
        "exists": exists,
    }


def detect_release_dir() -> str:
    env_val = os.environ.get("BG3_VIETHOA_RELEASE_DIR", "").strip()
    if env_val and Path(env_val).is_dir():
        return env_val
    if (BUNDLED_VIETHOA_DIR / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh").is_file():
        return str(BUNDLED_VIETHOA_DIR)
    try:
        for child in sorted(APP_ROOT.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir() and (child / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh").is_file():
                return str(child)
    except OSError:
        pass
    for cand in DEFAULT_RELEASE_CANDIDATES:
        if Path(cand).is_dir():
            return cand
    return ""


def is_protected_readonly_path(target: Path, game_data_dir: str = "", release_dir: str = "") -> tuple[bool, str]:
    """Return (True, reason) if target lies inside a protected read-only base game/release folder or targets protected files."""
    if target.name.lower() in PROTECTED_LOADSCREEN_DDS:
        return True, f"Tệp màn hình chờ được bảo vệ ({target.name}) — không được phép ghi đè."
    if target.name.lower() in READONLY_GUARD_NAMES:
        return True, f"Tệp .pak gốc của game ({target.name}) — không được phép ghi đè."

    resolved = target.resolve()
    forbidden: list[Path] = []
    if game_data_dir:
        gd = Path(game_data_dir).resolve()
        forbidden.append(gd)
        if gd.name.lower() == "data":
            forbidden.append(gd.parent)
    if release_dir:
        forbidden.append(Path(release_dir).resolve())

    for base in DEFAULT_GAME_DATA_CANDIDATES:
        bp = Path(base)
        try:
            rp = bp.resolve()
        except Exception:
            continue
        forbidden.append(rp)
        if rp.name.lower() == "data":
            forbidden.append(rp.parent)
    for base in PROTECTED_READONLY_RELEASE_DIRS:
        try:
            forbidden.append(Path(base).resolve())
        except Exception:
            continue

    for fb in forbidden:
        try:
            resolved.relative_to(fb)
        except ValueError:
            continue
        return True, f"Thư mục gốc/tham chiếu chỉ đọc được bảo vệ: {fb}"

    # Also guard against writing inside ANY base game Data install containing English.pak or Gustav.pak
    check_dirs = [resolved if resolved.is_dir() else resolved.parent]
    check_dirs.extend(check_dirs[0].parents)
    for anc in check_dirs:
        if anc.name.lower() == "data" and ((anc / "Localization" / "English.pak").is_file() or (anc / "Gustav.pak").is_file()):
            return True, f"Phát hiện thư mục Data game gốc ({anc}) — không được phép ghi đè."

    return False, ""


def list_detected_viethoa_dirs() -> list[dict]:
    """List detected Việt hóa folders (bundled local Studio build first, then read-only reference folders)."""
    seen: list[Path] = []
    out: list[dict] = []

    def _add(p: Path, label: str, is_bundled: bool) -> None:
        if not p.is_dir():
            return
        if any(_same_path(p, s) for s in seen):
            return
        seen.append(p)
        info = resolve_viethoa_paths(p)
        if not info["has_bg3vh"]:
            return
        blocked, reason = is_protected_readonly_path(info["bg3vh_path"])
        out.append({
            "path": str(info["root_dir"]),
            "label": label,
            "is_bundled": is_bundled,
            "writable": not blocked,
            "readonly_reason": reason,
            "has_bg3vh": info["has_bg3vh"],
            "has_glossary": info["has_glossary"],
            "has_version_dll": info["has_version_dll"],
            "has_voice": info["has_voice"],
        })

    _add(BUNDLED_VIETHOA_DIR, f"Đi kèm Studio: {BUNDLED_VIETHOA_DIR_NAME}", True)
    try:
        for child in sorted(APP_ROOT.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir() and not _same_path(child, BUNDLED_VIETHOA_DIR):
                if (child / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh").is_file():
                    _add(child, f"Trong Studio: {child.name}", True)
    except OSError:
        pass
    for cand in PROTECTED_READONLY_RELEASE_DIRS[:3]:
        _add(Path(cand), f"Bản gốc tham chiếu: {cand}", False)
    return out


def detect_divine_exe() -> str:
    if DIVINE_EXE.is_file():
        return str(DIVINE_EXE)
    fallback = Path(r"D:\Dich game\Divinity Original Sin 2 Definitive Edition\ExportTool-v1.20.4\Packed\Tools\Divine.exe")
    if fallback.is_file():
        return str(fallback)
    return ""


def assert_safe_write_path(target: Path, game_data_dir: str = "", release_dir: str = "") -> None:
    """Hard guardrail: forbid writing inside protected read-only base game Data, reference release folders, or protected files."""
    blocked, reason = is_protected_readonly_path(target, game_data_dir=game_data_dir, release_dir=release_dir)
    if blocked:
        raise PermissionError(f"Từ chối ghi vào vị trí được bảo vệ: {reason} (target={target.resolve()})")
