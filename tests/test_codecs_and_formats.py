import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import assert_safe_write_path, detect_divine_exe
from backend.core.bg3vh_codec import inspect_bg3vh_bytes, read_bg3vh, write_bg3vh
from backend.core.loca_codec import (
    read_larian_xml_bytes,
    read_loca_bytes,
    write_larian_xml_bytes,
    write_loca_bytes,
)
from backend.core.lslib_bridge import convert_loca, list_package
from backend.core.lspk_reader import LspkReader, build_mod_meta_lsx, write_lspk_v18
from backend.core.qa_validator import validate_translation


def test_loca_and_xml_roundtrip_with_divine(tmp_path: Path):
    sample = {
        "h00000001g0000g4000g8000g000000000001": (3, 'Xin chào <LSTag Tooltip="Persuasion">Thuyết phục</LSTag>, [1]!'),
        "h00000002g0000g4000g8000g000000000002": (1, "Dòng 1<br>Dòng 2 — <i>nghiêng</i> &amp; dấu."),
        "h00000003g0000g4000g8000g000000000003": (7, unicodedata.normalize("NFD", "Tiếng Việt chuẩn hóa NFC")),
    }
    loca_raw = write_loca_bytes(sample)
    parsed_loca = read_loca_bytes(loca_raw)
    assert len(parsed_loca) == 3
    for uid, (ver, txt) in sample.items():
        assert parsed_loca[uid][0] == ver
        assert parsed_loca[uid][1] == unicodedata.normalize("NFC", txt)

    xml_raw = write_larian_xml_bytes(sample)
    assert b"&lt;LSTag Tooltip=&quot;Persuasion&quot;&gt;" in xml_raw
    parsed_xml = read_larian_xml_bytes(xml_raw)
    assert parsed_xml == parsed_loca

    if detect_divine_exe():
        loca_file = tmp_path / "test.loca"
        out_xml = tmp_path / "divine_out.xml"
        loca_file.write_bytes(loca_raw)
        convert_loca(loca_file, out_xml)
        div_parsed = read_larian_xml_bytes(out_xml.read_bytes())
        assert div_parsed == parsed_loca


def test_translated_fsstring_and_tag_validation():
    src = 'Deal <LSTag Tooltip="Fire">Fire</LSTag> damage to [1] for [2] turns.'
    ok_vi = 'Gây sát thương <LSTag Tooltip="Fire">Lửa</LSTag> lên [1] trong [2] lượt.'
    bad_arg = 'Gây sát thương <LSTag Tooltip="Fire">Lửa</LSTag> lên [1] trong nhiều lượt.'
    bad_tag = 'Gây sát thương <LSTag Tooltip="Cold">Lửa</LSTag> lên [1] trong [2] lượt.'

    assert validate_translation(src, ok_vi, string_type="TranslatedFSString", version=2)["ok"] is True
    assert validate_translation(src, bad_arg, string_type="TranslatedFSString", version=2)["ok"] is False
    assert validate_translation(src, bad_tag, string_type="TranslatedFSString", version=2)["ok"] is False
    assert validate_translation(src, ok_vi, version=0)["ok"] is False


def test_bg3vh_v1_roundtrip_and_crc32(tmp_path: Path):
    uids = [f"h{i:08x}g1111g4222g8333g000000000001" for i in range(120)]
    d100 = {u: f"Bản 100 dòng {i}" for i, u in enumerate(uids)}
    d50 = {u: f"Bản 50 line {i}" for i, u in enumerate(uids)}
    g100 = {uids[0]: {0: "M->F câu 0", 3: "F->F câu 0"}}
    g50 = {uids[0]: {0: "M->F v50 câu 0"}}

    out_pack = tmp_path / "bg3_viethoa.bg3vh"
    meta = write_bg3vh(out_pack, d100, d50, g100, g50)
    info = inspect_bg3vh_bytes(out_pack.read_bytes())
    assert info["crc_valid"] is True
    assert info["entry_count"] == 120
    assert info["gender_entry_count"] == 1

    loaded = read_bg3vh(out_pack, uids)
    assert loaded["d100_base"] == d100
    assert loaded["d50_base"] == d50
    assert loaded["d100_gender"][uids[0]][0] == "M->F câu 0"
    assert loaded["d100_gender"][uids[0]][3] == "F->F câu 0"
    assert loaded["d50_gender"][uids[0]][0] == "M->F v50 câu 0"
    assert meta["crc32_payload"] == f"0x{info['crc32_stored']:08X}"


def test_lspk_v18_write_read_and_divine_list(tmp_path: Path):
    meta_lsx = build_mod_meta_lsx("TestMod", "Test Mod", "11111111-2222-3333-4444-555555555555").encode("utf-8")
    loca_bytes = write_loca_bytes({"h00000001g0000g4000g8000g000000000001": (2, "Xin chào Faerûn!")})
    pak_path = tmp_path / "test_mod.pak"
    write_lspk_v18(
        {
            "Mods/TestMod/meta.lsx": meta_lsx,
            "Localization/English/english.loca": loca_bytes,
        },
        pak_path,
        compress=True,
    )
    with LspkReader(pak_path) as r:
        assert r.version == 18
        assert set(r.list_files()) == {"Mods/TestMod/meta.lsx", "Localization/English/english.loca"}
        assert r.read_bytes("Mods/TestMod/meta.lsx") == meta_lsx
        assert read_loca_bytes(r.read_bytes("Localization/English/english.loca"))["h00000001g0000g4000g8000g000000000001"] == (2, "Xin chào Faerûn!")

    if detect_divine_exe():
        listed = set(list_package(pak_path))
        assert "Mods/TestMod/meta.lsx" in listed
        assert "Localization/English/english.loca" in listed


def test_readonly_guardrail():
    import pytest
    for bad in (
        Path("D:\\Baldur's Gate 3\\Data\\Localization\\English.pak"),
        Path("e:\\Việt hóa\\3 Baldur's Gate 3\\Thư mục Việt Hóa\\test.txt"),
    ):
        with pytest.raises(PermissionError):
            assert_safe_write_path(bad)
