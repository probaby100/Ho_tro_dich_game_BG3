import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import DB_PATH, THUVIEN_PATH
from backend.core.bg3vh_codec import inspect_bg3vh_bytes
from backend.db.queries import get_dialog_tree, get_project_stats, search_strings
from backend.db.schema import get_connection


def test_indexed_database_completeness():
    assert DB_PATH.is_file(), "studio.sqlite must exist after extraction"
    conn = get_connection(DB_PATH, read_only=True)
    try:
        stats = get_project_stats(conn)
        assert stats["total_strings"] == 232878
        assert stats["vi100_translated"] > 200000
        assert stats["vi50_translated"] > 200000
        assert stats["dialogs"] > 5000
        assert stats["dialog_nodes"] > 100000
        assert stats["characters"] > 1000
        assert stats["glossary_terms"] >= 8000
        assert stats["approval_reactions"] > 1000
        assert stats["difficulty_classes"] >= 20
        assert stats["maps"] == 6
        assert stats["encounters"] >= 18

        bad_ver = conn.execute("SELECT COUNT(*) FROM strings WHERE version < 1").fetchone()[0]
        assert bad_ver == 0

        # Sample UTF-8 NFC check
        sample = conn.execute("SELECT target_vi100 FROM strings WHERE target_vi100 != '' LIMIT 2000").fetchall()
        for r in sample:
            assert unicodedata.is_normalized("NFC", r["target_vi100"])
    finally:
        conn.close()
    assert THUVIEN_PATH.is_file()


def test_sqlite_fts5_and_dialog_tree_speed():
    conn = get_connection(DB_PATH, read_only=True)
    try:
        # Warmup
        search_strings(conn, q="Astarion", limit=20)
        t0 = time.perf_counter()
        res = search_strings(conn, q="Shadowheart", limit=50)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        assert res["total"] > 10
        assert elapsed_ms < 50.0, f"FTS5 query too slow: {elapsed_ms:.1f}ms"

        # Vietnamese diacritic FTS5 search
        res_vi = search_strings(conn, q="Thuyết phục", limit=20)
        assert res_vi["total"] >= 1

        # Dialog tree fetch speed
        dlg_row = conn.execute(
            "SELECT dialog_uuid FROM dialogs WHERE has_approval = 1 AND has_roll = 1 AND line_count BETWEEN 20 AND 200 LIMIT 1"
        ).fetchone()
        assert dlg_row is not None
        get_dialog_tree(conn, dlg_row["dialog_uuid"])
        t1 = time.perf_counter()
        tree = get_dialog_tree(conn, dlg_row["dialog_uuid"])
        tree_ms = (time.perf_counter() - t1) * 1000
        assert tree is not None
        assert len(tree["nodes"]) >= 10
        assert tree_ms < 25.0, f"Dialog tree fetch too slow: {tree_ms:.1f}ms"
    finally:
        conn.close()


def test_readonly_directories_intact():
    rel = Path("e:\\Việt hóa\\3 Baldur's Gate 3")
    if rel.is_dir():
        top = sorted(p.name for p in rel.iterdir())
        assert top == ["Hướng dẫn", "Thư mục Việt Hóa"], f"Release dir polluted: {top}"
        bg3vh = rel / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh"
        info = inspect_bg3vh_bytes(bg3vh.read_bytes())
        assert info["crc_valid"] is True


def test_bundled_viethoa_sync_and_custom_save_dir(tmp_path: Path):
    import hashlib
    from fastapi.testclient import TestClient
    from backend.config import BUNDLED_VIETHOA_DIR, assert_safe_write_path
    from backend.main import app
    import pytest

    assert BUNDLED_VIETHOA_DIR.is_dir()
    top = sorted(p.name for p in BUNDLED_VIETHOA_DIR.iterdir())
    assert top == ["Hướng dẫn", "Thư mục Việt Hóa"]
    # Zero voice files in lightweight bundled copy
    assert not list(p for p in BUNDLED_VIETHOA_DIR.rglob("*") if p.name.lower() == "vfs_voice" or p.suffix.lower() in (".wem", ".bnk"))
    bg3vh = BUNDLED_VIETHOA_DIR / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh"
    assert inspect_bg3vh_bytes(bg3vh.read_bytes())["crc_valid"] is True

    # Verify 3 protected LoadingScreen DDS SHA-256 intact and write-protected
    exp_sha = "13236005F71E0D311F7D75EA7D01BF2D47E86C2F13E28BABC1E4CB658A0B2368"
    for dds_name in ("loadScreen_BG.dds", "loadScreen_BGartwork_14.dds", "loadScreen_BGartwork_15.dds"):
        dp = BUNDLED_VIETHOA_DIR / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "vfs" / "Public" / "Game" / "GUI" / "Assets" / "LoadingScreen" / dds_name
        assert dp.stat().st_size == 4147328
        assert hashlib.sha256(dp.read_bytes()).hexdigest().upper() == exp_sha
        with pytest.raises(PermissionError):
            assert_safe_write_path(dp)

    with TestClient(app) as client:
        st = client.get("/api/project/status").json()
        assert Path(st["active_viethoa"]["resolved_root"]).resolve() == BUNDLED_VIETHOA_DIR.resolve()
        assert st["active_viethoa"]["writable"] is True
        assert st["active_viethoa"]["has_bg3vh"] is True
        assert st["active_viethoa"]["has_voice"] is False

        # Refusal when attempting push to read-only reference directory
        r_ro = client.post(
            "/api/project/sync-viethoa",
            json={"folder": "e:\\Việt hóa\\3 Baldur's Gate 3", "direction": "push"},
        )
        assert r_ro.status_code == 403

        # Push full lightweight package to a custom folder (without switching active_viethoa)
        custom_dir = tmp_path / "CustomOut"
        r_push = client.post(
            "/api/project/sync-viethoa",
            json={
                "folder": str(custom_dir),
                "direction": "push",
                "sync_glossary": True,
                "copy_runtime_shell": True,
                "set_as_active": False,
            },
        )
        assert r_push.status_code == 200, r_push.text
        pb = r_push.json()
        assert Path(pb["saved_bg3vh_path"]).is_file()
        assert inspect_bg3vh_bytes(Path(pb["saved_bg3vh_path"]).read_bytes())["crc_valid"] is True
        assert (custom_dir / "Thư mục Việt Hóa" / "bin" / "version.dll").is_file()
        assert (custom_dir / "Hướng dẫn" / "BG3_Glossary_ThuVienChuan.json").is_file()
        assert not (custom_dir / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "vfs_voice").exists()

        # Export XML directly to a custom output_dir
        exp_dir = tmp_path / "ExportOut"
        r_exp = client.post(
            "/api/export/build",
            json={"mode": "xml", "edition": "vi100", "output_dir": str(exp_dir)},
        )
        assert r_exp.status_code == 200, r_exp.text
        eb = r_exp.json()
        assert Path(eb["saved_path"]).is_file()
        assert Path(eb["saved_to_dir"]).resolve() == exp_dir.resolve()
        # Clean up duplicate artifact created in data/exports/
        Path(eb["path"]).unlink(missing_ok=True)

        # Export refusal to protected directory
        r_exp_ro = client.post(
            "/api/export/build",
            json={"mode": "xml", "edition": "vi100", "output_dir": "e:\\Việt hóa\\3 Baldur's Gate 3"},
        )
        assert r_exp_ro.status_code == 403
