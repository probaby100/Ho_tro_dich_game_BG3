import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import EXPORTS_DIR, detect_divine_exe
from backend.core.bg3vh_codec import inspect_bg3vh_bytes
from backend.core.lslib_bridge import list_package
from backend.main import app


def test_end_to_end_api_workflows(tmp_path: Path):
    with TestClient(app) as client:
        # 1. Health & status
        r = client.get("/api/health")
        assert r.status_code == 200
        st = client.get("/api/project/status").json()
        assert st["stats"]["total_strings"] == 232878

        # 2. Glossary recognition
        rec = client.post("/api/glossary/recognize", json={"source_en": "Astarion and Shadowheart seek the Moonrise Towers."}).json()
        matched_en = {m["term_en"] for m in rec["matches"]}
        assert "Astarion" in matched_en or "Shadowheart" in matched_en

        # 3. Dialog list, tree, portrait & update
        dlgs = client.get("/api/dialogs", params={"has_approval": True, "has_roll": True, "limit": 5}).json()
        assert len(dlgs["items"]) > 0
        dlg_uuid = dlgs["items"][0]["dialog_uuid"]
        tree = client.get(f"/api/dialogs/{dlg_uuid}").json()
        assert len(tree["nodes"]) > 0

        # 4. 3D/2D Maps (6 Acts + Camp) & Dice simulator & dialog link
        maps = client.get("/api/maps").json()
        assert len(maps["items"]) == 7
        camp_story = client.get("/api/maps/camp/storyline").json()
        assert len(camp_story["nights"]) == 10
        assert camp_story["total_camp_dialogs"] >= 450
        wld = client.get("/api/maps/WLD_Main_A").json()
        assert len(wld["encounters"]) >= 8
        curated = [e for e in wld["encounters"] if e["is_curated"] == 1]
        assert any(e["primary_dialog_uuid"] for e in curated)
        dice = client.get("/api/maps/dice/simulate", params={"dc": 15, "bonus": 5, "mode": "advantage"}).json()
        assert 79.0 < dice["success_pct"] < 81.0

        # 5. Batch Find/Replace preview -> apply -> undo (zero net mutation on production DB!)
        sample_row = client.get("/api/strings", params={"limit": 1}).json()["items"][0]
        h = sample_row["handle"]
        orig_v100 = sample_row["target_vi100"]
        marker = "[[BG3_STUDIO_BATCH_TEST_TOKEN]]"
        # First temporarily set marker via updateString
        client.put(f"/api/strings/{h}", json={"target_vi100": f"{orig_v100} {marker}"})
        try:
            prev = client.post("/api/glossary/batch-preview", json={"find_text": marker, "replace_text": "[[REPLACED_OK]]", "edition": "vi100"}).json()
            assert prev["total_matches"] == 1
            applied = client.post("/api/glossary/batch-apply", json={"edition": "vi100", "replacements": [{"handle": h, "after": prev["items"][0]["after"]}]}).json()
            assert applied["applied"] == 1
            after_get = client.get(f"/api/strings/{h}").json()
            assert "[[REPLACED_OK]]" in after_get["target_vi100"]
            undone = client.post(f"/api/glossary/batch-undo/{applied['batch_id']}").json()
            assert undone["reverted"] == 1
        finally:
            client.put(f"/api/strings/{h}", json={"target_vi100": orig_v100})

        # 6. 3-way Import/Diff/Merge -> Undo (zero net mutation!)
        incoming = json.dumps({h: f"{orig_v100} (bản cộng đồng test)"}).encode("utf-8")
        up = client.post(
            "/api/import/upload",
            files={"file": ("community_patch.json", incoming, "application/json")},
            data={"edition": "vi100"},
        ).json()
        assert up["diff_total"] == 1
        diff_items = client.get(f"/api/import/batches/{up['batch_id']}/items").json()
        assert diff_items["total"] == 1
        assert any(op["op"] == "insert" for op in diff_items["items"][0]["word_diff"])
        merged = client.post(f"/api/import/batches/{up['batch_id']}/merge", json={"handles": [h], "mode": "selected"}).json()
        assert merged["merged"] == 1
        client.post(f"/api/import/undo/{merged['undo_batch_id']}")
        assert client.get(f"/api/strings/{h}").json()["target_vi100"] == orig_v100

        # 7. Real RAM (.bg3vh) & Mod (.pak) exports
        exp_vh = client.post("/api/export/build", json={"mode": "bg3vh", "edition": "vi100"}).json()
        vh_path = Path(exp_vh["path"])
        assert vh_path.is_file()
        vh_info = inspect_bg3vh_bytes(vh_path.read_bytes())
        assert vh_info["crc_valid"] is True
        assert vh_info["entry_count"] == 232878

        exp_pak = client.post("/api/export/build", json={"mode": "pak", "edition": "vi100", "mod_name": "BG3VietHoaSmoke"}).json()
        pak_path = Path(exp_pak["path"])
        assert pak_path.is_file()
        if detect_divine_exe():
            listed = set(list_package(pak_path))
            assert "Mods/BG3VietHoaSmoke/meta.lsx" in listed
            assert "Localization/English/english.loca" in listed

        # Clean up test export pak (keep bg3_viethoa.bg3vh or clean temporary smoke pak)
        pak_path.unlink(missing_ok=True)
