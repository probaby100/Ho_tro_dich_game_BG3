import json
import re
import sys
import time
import zipfile
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import AI_SETTINGS_LOCAL_PATH, DB_PATH, EXPORTS_DIR
from backend.core.ai_settings import delete_ai_profile, load_ai_settings
from backend.core.ai_translator import (
    get_token_stats,
    reset_session_tokens,
    set_custom_transport,
)
from backend.db.schema import get_connection
from backend.main import app


def test_curated_and_auto_map_encounters_audit():
    conn = get_connection(DB_PATH, read_only=True)
    try:
        curated = conn.execute(
            """
            SELECT e.encounter_id, e.map_key, e.portrait_url, e.primary_dialog_uuid, e.approaches_json,
                   d.name AS dlg_name, d.line_count, d.speakers_json
            FROM map_encounters e
            LEFT JOIN dialogs d ON d.dialog_uuid = e.primary_dialog_uuid
            WHERE e.is_curated = 1
            ORDER BY e.encounter_id
            """
        ).fetchall()
        by_id = {r["encounter_id"]: r for r in curated}
        assert len(by_id) == 44, f"Expected 44 curated encounters (30 world + 14 camp), got {len(by_id)}"

        expected_dialogs = {
            "enc_tut_nursery": "TUT_Start_Brinepool",
            "enc_wld_beach_wake": "CRA_AvatarWakesUp",
            "enc_wld_shadowheart": "ShadowHeart_Recruitment_Beach",
            "enc_wld_laezel": "CHA_LaeZelRecruitment_TieflingsScene",
            "enc_wld_wyll": "Wyll_Recruitment_PostEA",
            "enc_wld_karlach": "PLA_KarlachRecruitment_Karlach_PostEA",
            "enc_wld_kagha": "DEN_ShadowDruid_SnakesCourt",
            "enc_wld_nettie": "DEN_Apprentice_Cyanide",
            "enc_wld_grove_gate": "DEN_RaidingParty_Confrontation",
            "enc_wld_ethel": "HAG_HagAmbush_Confrontation",
            "enc_tut_us": "TUT_Lab_TrappedDevourer",
            "enc_tut_laezel": "TUT_LowerDeck_AfterImpFight",
            "enc_tut_shadowheart": "TUT_TransformChamber_ShadowheartFreed",
            "enc_wld_astarion": "Astarion_Recruitment",
            "enc_wld_gale": "Gale_Recruitment2",
            "enc_wld_withers": "CHA_Crypt_Jergal",
            "enc_wld_village_ambush": "FOR_GoblinAmbush",
            "enc_wld_goblin_camp": "GOB_DrowCommander",
            "enc_und_dhourn": "UND_PetrifiedDrow_Wizard",
            "enc_und_myconid": "UND_MyconidSovereign",
            "enc_und_nere": "UND_TheDrowNere_Mutiny",
            "enc_cre_esther": "CRE_Expeditioner",
            "enc_cre_inquisitor": "CRE_ChainOfCommand_Templar",
            "enc_scl_harpers": "SCL_HarperScouts_ShadowCreatures",
            "enc_scl_karniss": "SCL_Drider_CaravanStart",
            "enc_scl_lastlight": "HAV_EnteringHaven_TadpoleCheckpoint",
            "enc_scl_moonrise": "MOO_Execution",
            "enc_cty_gortash": "WYR_KillDirectorGortash_Ceremony",
            "enc_cty_minsc": "Minsc_Recruitment",
            "enc_cty_orin": "LOW_BhaalTemple_Orin",
        }
        waypoint_start_ids = {"enc_tut_nursery", "enc_wld_beach_wake"}
        for eid, exp_dlg in expected_dialogs.items():
            row = by_id[eid]
            assert row["primary_dialog_uuid"], f"{eid} missing primary_dialog_uuid"
            if eid not in waypoint_start_ids:
                assert row["portrait_url"], f"{eid} missing portrait_url"
            assert row["dlg_name"] == exp_dlg, f"{eid}: expected {exp_dlg}, got {row['dlg_name']}"
            assert row["line_count"] > 0

        # Verify Kagha is speaking in enc_wld_kagha (not Nettie!)
        kagha_spks = [s.get("name_en", "") for s in json.loads(by_id["enc_wld_kagha"]["speakers_json"])]
        assert any("Kagha" in s for s in kagha_spks), f"Kagha missing from {kagha_spks}"
        assert not any("Nettie" in s for s in kagha_spks), f"Nettie leaked into Kagha scene: {kagha_spks}"

        # Verify Us uses Intellect Devourer portrait (not Ghustil!)
        assert "Icon_IntDev" in by_id["enc_tut_us"]["portrait_url"]
        # Verify Lae'zel uses Origin portrait
        assert "Icon_Origin_Laezel" in by_id["enc_tut_laezel"]["portrait_url"]
        # Verify Ethel has Teahouse (combat_start) and Mercy (post_combat) approaches, and every approach has a valid 4-phase combat_phase
        ethel_aps = json.loads(by_id["enc_wld_ethel"]["approaches_json"])
        teahouse_ap = next(a for a in ethel_aps if a["id"] == "teahouse")
        th_name = conn.execute("SELECT name FROM dialogs WHERE dialog_uuid = ?", (teahouse_ap["dialog_uuid"],)).fetchone()["name"]
        assert th_name == "HAG_Hagspawn_StartScene" and teahouse_ap["combat_phase"] == "combat_start"
        mercy_ap = next(a for a in ethel_aps if a["id"] == "mercy")
        mercy_name = conn.execute("SELECT name FROM dialogs WHERE dialog_uuid = ?", (mercy_ap["dialog_uuid"],)).fetchone()["name"]
        assert mercy_name == "HAG_HagLair_HagBegsForMercy" and mercy_ap["combat_phase"] == "post_combat"

        valid_combat_phases = {"no_combat", "pre_combat", "combat_start", "post_combat"}
        seen_phases: set[str] = set()
        for ar in conn.execute("SELECT encounter_id, approaches_json FROM map_encounters").fetchall():
            aps = json.loads(ar["approaches_json"] or "[]")
            assert len(aps) >= 1, f"{ar['encounter_id']} has empty approaches"
            for ap in aps:
                ph = ap.get("combat_phase")
                assert ph in valid_combat_phases, f"{ar['encounter_id']} approach {ap.get('id')} invalid combat_phase={ph}"
                seen_phases.add(ph)
        assert seen_phases == valid_combat_phases, f"Missing combat phase coverage: {seen_phases}"

        # Verify false-positive combat consequences (like ResolvedPeacefully / HasMet) were stripped
        bogus_combat = conn.execute(
            "SELECT COUNT(*) FROM dialog_nodes WHERE consequences_json LIKE '%\"combat\"%' AND (consequences_json LIKE '%ResolvedPeacefully%' OR consequences_json LIKE '%_HasMet%' OR consequences_json LIKE '%Knows_MurdersSolved%')"
        ).fetchone()[0]
        assert bogus_combat == 0, f"Found {bogus_combat} false-positive combat consequences"

        # Verify zero polluted auto-discovered NPC pins & 100% Vietnamese pre-translated summaries + normalized Lae'zel
        vn_diacritic_re = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]", re.I)
        for eid, row in by_id.items():
            full_cur = conn.execute("SELECT summary_vi, summary_en FROM map_encounters WHERE encounter_id = ?", (eid,)).fetchone()
            assert full_cur["summary_vi"] and vn_diacritic_re.search(full_cur["summary_vi"]), f"Curated {eid} missing Vietnamese summary_vi"

        auto_rows = conn.execute(
            """
            SELECT e.encounter_id, e.map_key, e.title_en, e.title_vi, e.summary_vi, e.summary_en,
                   c.internal_name, d.name AS dlg_name, d.automated, d.map_key AS dlg_map, d.act AS dlg_act, d.synopsis
            FROM map_encounters e
            LEFT JOIN characters c ON c.character_uuid = e.speaker_uuid
            LEFT JOIN dialogs d ON d.dialog_uuid = e.primary_dialog_uuid
            WHERE e.is_curated = 0
            """
        ).fetchall()
        assert len(auto_rows) >= 130, f"Expected >= 130 in-bounds auto encounters on real Act maps, got {len(auto_rows)}"

        # Verify all 7 maps (6 Acts + CAMP_Main_A) drape real extracted BG3 textures, carry in-bounds official start_point, and have collectible books
        map_rows = conn.execute(
            "SELECT map_key, image_url, world_min_x, world_max_x, world_min_z, world_max_z, waypoints_json FROM maps_2d ORDER BY act, map_key"
        ).fetchall()
        assert len(map_rows) == 7
        for mr in map_rows:
            assert mr["image_url"] == f"/assets/maps/act_{mr['map_key']}.png", f"Map {mr['map_key']} not using real act texture: {mr['image_url']}"
            wp_meta = json.loads(mr["waypoints_json"] or "{}")
            sp = wp_meta.get("start_point") or {}
            assert "x" in sp and "z" in sp and sp.get("label_vi"), f"Map {mr['map_key']} missing official start_point"
            assert mr["world_min_x"] <= sp["x"] <= mr["world_max_x"], f"Map {mr['map_key']} start_point.x out of bounds: {sp['x']}"
            assert mr["world_min_z"] <= sp["z"] <= mr["world_max_z"], f"Map {mr['map_key']} start_point.z out of bounds: {sp['z']}"
            for grp in (sp.get("origin_starts") or {}, sp.get("entry_from") or {}):
                for k, pt in grp.items():
                    assert mr["world_min_x"] <= pt["x"] <= mr["world_max_x"], f"Map {mr['map_key']} {k}.x out of bounds"
                    assert mr["world_min_z"] <= pt["z"] <= mr["world_max_z"], f"Map {mr['map_key']} {k}.z out of bounds"
            b_cnt = conn.execute("SELECT COUNT(*) FROM map_books WHERE map_key = ?", (mr["map_key"],)).fetchone()[0]
            assert b_cnt >= 5, f"Map {mr['map_key']} has too few collectible books: {b_cnt}"
        total_books = conn.execute("SELECT COUNT(*) FROM map_books").fetchone()[0]
        assert total_books == 138, f"Expected 138 collectible books across 6 Acts + Camp, got {total_books}"
        for r in auto_rows:
            dn = (r["dlg_name"] or "").upper()
            assert r["automated"] == 0, f"Auto pin {r['title_en']} linked to automated dialog {r['dlg_name']}"
            assert "POINTNCLICK" not in dn, f"POINTNCLICK leak on {r['title_en']}: {r['dlg_name']}"
            assert "_AD_" not in dn and not dn.endswith("_AD"), f"AD bark leak on {r['title_en']}: {r['dlg_name']}"
            assert not dn.startswith("EPI_"), f"Epilogue leak on {r['title_en']}: {r['dlg_name']}"
            assert not dn.startswith("END_GATHERYOURALLIES"), f"Endgame leak on {r['title_en']}: {r['dlg_name']}"
            assert "debug" not in (r["title_en"] or "").lower()
            assert "debug" not in (r["internal_name"] or "").lower()
            assert not (r["title_en"] or "").startswith(("S_", "PUZZLE_", "Helper_")), f"Raw template title: {r['title_en']}"
            assert r["title_vi"] != "Laezel" and r["title_en"] != "Laezel", f"Unnormalized Laezel in {r['encounter_id']}"
            sv = (r["summary_vi"] or "").strip()
            se = (r["summary_en"] or "").strip()
            assert sv and vn_diacritic_re.search(sv), f"Auto pin {r['encounter_id']} ({r['dlg_name']}) missing Vietnamese summary_vi: {sv[:80]}"
            if (r["synopsis"] or "").strip():
                assert se, f"Auto pin {r['encounter_id']} missing preserved summary_en"
                assert sv != se, f"Auto pin {r['encounter_id']} ({r['dlg_name']}) summary_vi identical to raw English summary_en"
            if r["map_key"] == "UND_Underdark":
                assert r["dlg_map"] == "UND_Underdark" or dn.startswith("UND_"), f"Surface leak into UND: {r['title_en']} -> {r['dlg_name']}"
            if r["map_key"] == "WLD_Main_A":
                assert r["dlg_map"] == "WLD_Main_A" and not dn.startswith("UND_"), f"UND leak into WLD: {r['title_en']} -> {r['dlg_name']}"

        # Verify Lae'zel apostrophe normalization across metadata tables (without altering any .loca text)
        assert conn.execute("SELECT COUNT(*) FROM characters WHERE display_name_en = 'Laezel' OR display_name_vi = 'Laezel'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM strings WHERE speaker_name = 'Laezel'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM dialogs WHERE speakers_json LIKE '%\"Laezel\"%'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM map_encounters WHERE title_vi LIKE \"%Lae'zel%\"").fetchone()[0] >= 3
        assert conn.execute("SELECT COUNT(*) FROM map_encounters WHERE title_vi LIKE '%Laezel%'").fetchone()[0] == 0
    finally:
        conn.close()


def test_ai_profiles_key_security_and_no_export_leak():
    secret = "sk-vilao-SUPER-SECRET-99999"
    had_file = AI_SETTINGS_LOCAL_PATH.is_file()
    orig_bytes = AI_SETTINGS_LOCAL_PATH.read_bytes() if had_file else None
    created_pid = ""
    exported_files: list[Path] = []

    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/ai/profiles",
                json={
                    "name": "Vilao Test Secret",
                    "preset": "vilao",
                    "base_url": "https://api.vilao.ai/v1/",
                    "api_key": secret,
                    "model": "gpt-4o-mini",
                },
            )
            assert res.status_code == 200
            body = res.json()
            created_pid = body["profile"]["id"]
            assert body["profile"]["base_url"] == "https://api.vilao.ai/v1"
            assert body["profile"]["has_api_key"] is True
            assert secret not in json.dumps(body)

            # GET /api/ai/settings must strictly mask raw key
            st = client.get("/api/ai/settings").json()
            assert secret not in json.dumps(st)
            found = next(p for p in st["profiles"] if p["id"] == created_pid)
            assert found["api_key_masked"] == "sk-vil...9999"

            # Verify project_zip export never contains secret or ai_settings.local.json
            ez = client.post("/api/export/build", json={"mode": "project_zip", "edition": "vi100"}).json()
            zp = Path(ez["path"])
            exported_files.append(zp)
            with zipfile.ZipFile(zp, "r") as zf:
                names = zf.namelist()
                assert not any("ai_settings" in n.lower() or ".env" in n.lower() for n in names)
                for nm in names:
                    assert secret.encode("utf-8") not in zf.read(nm)

            # Verify xml export never contains secret
            ex = client.post("/api/export/build", json={"mode": "xml", "edition": "vi100"}).json()
            xp = Path(ex["path"])
            exported_files.append(xp)
            assert secret.encode("utf-8") not in xp.read_bytes()
    finally:
        for fp in exported_files:
            fp.unlink(missing_ok=True)
        if created_pid:
            try:
                delete_ai_profile(created_pid)
            except Exception:
                pass
        if orig_bytes is not None:
            AI_SETTINGS_LOCAL_PATH.write_bytes(orig_bytes)
        elif AI_SETTINGS_LOCAL_PATH.is_file():
            AI_SETTINGS_LOCAL_PATH.unlink()


def test_ai_models_test_suggest_tag_guard_and_batch_checkpoint():
    captured_requests: list[dict] = []
    mode_state = {"break_tag": False, "delay": 0.0}

    async def _mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models") and request.method == "GET":
            return httpx.Response(
                200,
                json={"data": [{"id": "gpt-4o-mini"}, {"id": "deepseek-chat"}, {"id": "gemini-2.5-flash"}]},
            )
        if request.url.path.endswith("/chat/completions") and request.method == "POST":
            payload = json.loads(request.content.decode("utf-8"))
            captured_requests.append(payload)
            if mode_state["delay"] > 0:
                import asyncio
                await asyncio.sleep(mode_state["delay"])
            if mode_state["break_tag"]:
                reply = "<think>reasoning hidden</think>Cẩn thận với phép thuật này!"
            else:
                user_msg = payload["messages"][-1]["content"]
                if "Praise the Absolute" in user_msg:
                    reply = "Ngợi ca Kẻ Tuyệt Đối!"
                elif "<LSTag" in user_msg:
                    reply = 'Hãy nhận lấy <LSTag Type="Spell" Tooltip="Fireball">Cầu Lửa</LSTag> [1] ngay!'
                else:
                    reply = "<think>checking tone</think>Chào mừng tới Rừng Ngọc Lục Bảo, đừng gây chuyện."
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-mock",
                    "model": payload.get("model", "gpt-4o-mini"),
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    had_file = AI_SETTINGS_LOCAL_PATH.is_file()
    orig_bytes = AI_SETTINGS_LOCAL_PATH.read_bytes() if had_file else None
    reset_session_tokens()

    # Save baseline DB rows to restore cleanly
    conn = get_connection(DB_PATH, read_only=True)
    try:
        orig_meta = {
            r["key"]: r["value"]
            for r in conn.execute("SELECT key, value FROM project_meta WHERE key LIKE 'ai_cum_%'").fetchall()
        }
        dlg_str_row = conn.execute(
            """
            SELECT s.handle, s.target_vi100, s.target_vi50, s.status, s.review_state,
                   s.ai_suggest_vi100, s.ai_suggest_vi50, s.ai_suggest_model, s.ai_suggest_at,
                   s.updated_by, s.updated_at, s.primary_dialog_uuid, s.primary_node_uuid
            FROM strings s
            JOIN dialogs d ON d.dialog_uuid = s.primary_dialog_uuid
            WHERE d.name = 'DEN_ShadowDruid_SnakesCourt'
              AND LENGTH(s.source_en) > 25
              AND s.source_en NOT LIKE '%<LSTag%'
            LIMIT 1
            """
        ).fetchone()
        tag_str_row = conn.execute(
            """
            SELECT handle, target_vi100, target_vi50, status, review_state,
                   ai_suggest_vi100, ai_suggest_vi50, ai_suggest_model, ai_suggest_at,
                   updated_by, updated_at
            FROM strings
            WHERE source_en LIKE '%<LSTag%' AND source_en NOT LIKE '%[1]%'
            LIMIT 1
            """
        ).fetchone()
        batch_rows = conn.execute(
            """
            SELECT handle, target_vi100, target_vi50, status, review_state,
                   ai_suggest_vi100, ai_suggest_vi50, ai_suggest_model, ai_suggest_at,
                   updated_by, updated_at
            FROM strings
            WHERE primary_dialog_uuid = ? AND LENGTH(source_en) > 10 AND handle != ?
            LIMIT 4
            """,
            (dlg_str_row["primary_dialog_uuid"], dlg_str_row["handle"]),
        ).fetchall()
    finally:
        conn.close()

    all_saved_rows = {r["handle"]: dict(r) for r in [dlg_str_row, tag_str_row, *batch_rows]}
    extra_branch_handles: set[str] = set()
    created_job_id = ""
    set_custom_transport(httpx.MockTransport(_mock_handler))

    try:
        with TestClient(app) as client:
            # 1. Configure Vilao AI preset profile
            prof_res = client.post(
                "/api/ai/profiles",
                json={
                    "name": "Vilao Mock",
                    "preset": "vilao",
                    "base_url": "https://api.vilao.ai/v1",
                    "api_key": "sk-vilao-mock-key-1234",
                    "model": "gpt-4o-mini",
                    "set_active": True,
                },
            ).json()
            pid = prof_res["profile"]["id"]

            # 2. Fetch /models
            mres = client.post("/api/ai/models", json={"profile_id": pid}).json()
            assert mres["ok"] is True
            assert "gpt-4o-mini" in mres["models"] and "deepseek-chat" in mres["models"]

            # 3. Test Connection
            tres = client.post("/api/ai/test", json={"profile_id": pid}).json()
            assert tres["ok"] is True
            assert "Ngợi ca" in tres["sample_reply"]
            assert tres["usage"]["total_tokens"] == 150

            # 4. Context-aware suggest on DEN_ShadowDruid_SnakesCourt line (must NOT overwrite target_vi100)
            captured_requests.clear()
            h_dlg = dlg_str_row["handle"]
            sres = client.post(
                "/api/ai/suggest",
                json={"handle": h_dlg, "edition": "vi100", "profile_id": pid},
            )
            assert sres.status_code == 200, sres.text
            sb = sres.json()
            assert "<think>" not in sb["suggested_text"]
            assert sb["suggested_text"].startswith("Chào mừng")
            # Confirm outgoing prompt contains scene context (Speaker, Listener, Synopsis, dialog name)
            sent_user = captured_requests[-1]["messages"][-1]["content"]
            sent_sys = captured_requests[-1]["messages"][0]["content"]
            assert "DEN_ShadowDruid_SnakesCourt" in sent_user
            assert "Người nói (Speaker):" in sent_user
            assert "Người nghe (Listener):" in sent_user
            assert "Tóm tắt cảnh (Synopsis):" in sent_user
            assert "THUVIEN.JSON" in sent_sys or "RÀNG BUỘC KỸ THUẬT" in sent_sys
            # Existing human translation untouched!
            check_str = client.get(f"/api/strings/{h_dlg}").json()
            assert check_str["target_vi100"] == dlg_str_row["target_vi100"]
            assert check_str["ai_suggest_vi100"] == sb["suggested_text"]
            assert check_str["review_state"] == "ai_pending"

            # 5. Apply as draft -> ai_pending; apply with approve_as_human -> human_reviewed
            ap_draft = client.post(
                "/api/ai/apply",
                json={"handle": h_dlg, "edition": "vi100", "approve_as_human": False},
            ).json()
            assert ap_draft["review_state"] == "ai_pending"
            assert ap_draft["target_vi100"] == sb["suggested_text"]

            ap_human = client.post(
                "/api/ai/apply",
                json={"handle": h_dlg, "edition": "vi100", "approve_as_human": True},
            ).json()
            assert ap_human["review_state"] == "human_reviewed"
            assert ap_human["status"] == "reviewed"

            # 6. Broken <LSTag> detection warning
            mode_state["break_tag"] = True
            t_res = client.post(
                "/api/ai/suggest",
                json={"handle": tag_str_row["handle"], "edition": "vi100", "profile_id": pid},
            ).json()
            assert t_res["qa"]["ok"] is False
            assert any(e["code"] == "TAG_MISMATCH" for e in t_res["qa"]["errors"])
            mode_state["break_tag"] = False

            # 7. Branch suggest on active dialog node
            br_res = client.post(
                "/api/ai/suggest-branch",
                json={
                    "dialog_uuid": dlg_str_row["primary_dialog_uuid"],
                    "active_node_uuid": dlg_str_row["primary_node_uuid"],
                    "edition": "vi100",
                    "max_nodes": 3,
                    "profile_id": pid,
                },
            )
            assert br_res.status_code == 200, br_res.text
            assert br_res.json()["total"] >= 1
            for h_upd in br_res.json().get("updated_strings", {}).keys():
                if h_upd not in all_saved_rows:
                    # Will be cleared in finally
                    extra_branch_handles.add(h_upd)

            # 8. Batch Suggest start -> pause -> resume -> completion + SQLite checkpoint + token ledger
            mode_state["delay"] = 0.08
            b_handles = [r["handle"] for r in batch_rows]
            b_start = client.post(
                "/api/ai/batch/start",
                json={
                    "handles": b_handles,
                    "edition": "vi100",
                    "concurrency": 1,
                    "apply_to_empty": False,
                    "profile_id": pid,
                },
            ).json()
            created_job_id = b_start["job"]["job_id"]
            assert b_start["job"]["total_items"] == len(b_handles)

            time.sleep(0.05)
            p_res = client.post(f"/api/ai/batch/{created_job_id}/pause").json()
            assert p_res["status"] in ("paused", "completed")
            if p_res["status"] == "paused":
                time.sleep(0.15)
                mode_state["delay"] = 0.0
                r_res = client.post(f"/api/ai/batch/{created_job_id}/resume", json={"concurrency": 2}).json()
                assert r_res["status"] in ("running", "completed")

            deadline = time.time() + 10.0
            final_job = b_start["job"]
            while time.time() < deadline:
                det = client.get(f"/api/ai/batch/{created_job_id}").json()
                final_job = det["job"]
                if final_job["status"] in ("completed", "error", "cancelled"):
                    break
                time.sleep(0.1)
            assert final_job["status"] == "completed", final_job
            assert final_job["completed_items"] == len(b_handles)
            assert final_job["total_tokens"] == 150 * len(b_handles)

            # Confirm batch did NOT overwrite non-empty existing target_vi100
            for br in batch_rows:
                cur = client.get(f"/api/strings/{br['handle']}").json()
                assert cur["target_vi100"] == br["target_vi100"]

            # Confirm token stats updated
            tk = client.get("/api/ai/tokens").json()
            assert tk["session"]["total_tokens"] >= 150 * (3 + len(b_handles))
    finally:
        set_custom_transport(None)
        # Restore studio.sqlite completely to zero test pollution
        c_fix = get_connection(DB_PATH, read_only=False)
        try:
            for h, r in all_saved_rows.items():
                c_fix.execute(
                    """
                    UPDATE strings
                    SET target_vi100 = ?, target_vi50 = ?, status = ?, review_state = ?,
                        ai_suggest_vi100 = ?, ai_suggest_vi50 = ?, ai_suggest_model = ?,
                        ai_suggest_at = ?, updated_by = ?, updated_at = ?
                    WHERE handle = ?
                    """,
                    (
                        r["target_vi100"], r["target_vi50"], r["status"], r["review_state"],
                        r["ai_suggest_vi100"], r["ai_suggest_vi50"], r["ai_suggest_model"],
                        r["ai_suggest_at"], r["updated_by"], r["updated_at"], h,
                    ),
                )
                c_fix.execute("DELETE FROM string_history WHERE handle = ?", (h,))
            for h_ex in extra_branch_handles:
                c_fix.execute(
                    "UPDATE strings SET ai_suggest_vi100 = '', ai_suggest_vi50 = '', ai_suggest_model = '', ai_suggest_at = '', review_state = 'none' WHERE handle = ?",
                    (h_ex,),
                )
            if created_job_id:
                c_fix.execute("DELETE FROM ai_batch_items WHERE job_id = ?", (created_job_id,))
                c_fix.execute("DELETE FROM ai_batch_jobs WHERE job_id = ?", (created_job_id,))
            c_fix.execute("DELETE FROM project_meta WHERE key LIKE 'ai_cum_%'")
            for k, v in orig_meta.items():
                c_fix.execute("INSERT INTO project_meta(key, value) VALUES(?, ?)", (k, v))
            c_fix.commit()
        finally:
            c_fix.close()
        reset_session_tokens()
        if orig_bytes is not None:
            AI_SETTINGS_LOCAL_PATH.write_bytes(orig_bytes)
        elif AI_SETTINGS_LOCAL_PATH.is_file():
            AI_SETTINGS_LOCAL_PATH.unlink()


def test_ai_translate_dialog_context_and_batch_cache():
    call_count = {"n": 0}

    async def _mock_ctx_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions") and request.method == "POST":
            call_count["n"] += 1
            payload = json.loads(request.content.decode("utf-8"))
            user_msg = payload["messages"][-1]["content"]
            marker = "DỮ LIỆU GỐC (JSON):\n"
            raw_json = user_msg.split(marker, 1)[1] if marker in user_msg else "{}"
            inp = json.loads(raw_json)
            out: dict = {}
            if "synopsis" in inp:
                out["synopsis_vi"] = "Tóm tắt thử nghiệm bằng tiếng Việt đã dịch."
            if "how_to_trigger" in inp:
                out["how_to_trigger_vi"] = "Cách kích hoạt thử nghiệm: giữ nguyên lệnh goto."
            if "nodes" in inp:
                out["nodes_vi"] = {k: f"Ghi chú đạo diễn tiếng Việt #{k}" for k in inp["nodes"].keys()}
            reply = "```json\n" + json.dumps(out, ensure_ascii=False) + "\n```"
            return httpx.Response(
                200,
                json={
                    "id": f"chatcmpl-ctx-{call_count['n']}",
                    "model": payload.get("model", "gpt-4o-mini"),
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 200, "completion_tokens": 50, "total_tokens": 250},
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    had_file = AI_SETTINGS_LOCAL_PATH.is_file()
    orig_bytes = AI_SETTINGS_LOCAL_PATH.read_bytes() if had_file else None
    reset_session_tokens()

    conn = get_connection(DB_PATH, read_only=True)
    try:
        orig_meta = {
            r["key"]: r["value"]
            for r in conn.execute("SELECT key, value FROM project_meta WHERE key LIKE 'ai_cum_%'").fetchall()
        }
        target_dlgs = conn.execute(
            """
            SELECT d.dialog_uuid, d.name, d.synopsis, d.how_to_trigger,
                   d.synopsis_vi, d.how_to_trigger_vi, d.context_ai_model, d.context_ai_at
            FROM dialogs d
            WHERE d.line_count > 0
              AND trim(coalesce(d.synopsis, '')) != ''
              AND trim(coalesce(d.how_to_trigger, '')) != ''
              AND trim(coalesce(d.synopsis_vi, '')) = ''
              AND EXISTS (
                  SELECT 1 FROM dialog_nodes n
                  WHERE n.dialog_uuid = d.dialog_uuid AND trim(coalesce(n.node_context, '')) != ''
              )
            ORDER BY d.line_count ASC
            LIMIT 2
            """
        ).fetchall()
        assert len(target_dlgs) == 2
        d1 = dict(target_dlgs[0])
        d2 = dict(target_dlgs[1])
        d1_nodes = [
            dict(r)
            for r in conn.execute(
                "SELECT node_uuid, node_context, node_context_vi FROM dialog_nodes WHERE dialog_uuid = ? AND trim(coalesce(node_context, '')) != ''",
                (d1["dialog_uuid"],),
            ).fetchall()
        ]
        d2_nodes = [
            dict(r)
            for r in conn.execute(
                "SELECT node_uuid, node_context, node_context_vi FROM dialog_nodes WHERE dialog_uuid = ? AND trim(coalesce(node_context, '')) != ''",
                (d2["dialog_uuid"],),
            ).fetchall()
        ]
    finally:
        conn.close()

    set_custom_transport(httpx.MockTransport(_mock_ctx_handler))
    try:
        with TestClient(app) as client:
            prof = client.post(
                "/api/ai/profiles",
                json={
                    "name": "Ctx Mock",
                    "preset": "vilao",
                    "base_url": "https://api.vilao.ai/v1",
                    "api_key": "sk-ctx-mock-9999",
                    "model": "gpt-4o-mini",
                    "set_active": True,
                },
            ).json()["profile"]
            pid = prof["id"]

            st0 = client.get("/api/ai/context-stats").json()
            assert st0["dialogs_synopsis_total"] > 0
            assert st0["dialogs_synopsis_vi"] >= 148

            # 1. Translate single node_only first
            n0 = d1_nodes[0]["node_uuid"]
            rn = client.post(
                "/api/ai/translate-context",
                json={"dialog_uuid": d1["dialog_uuid"], "active_node_uuid": n0, "node_only": True, "profile_id": pid},
            )
            assert rn.status_code == 200, rn.text
            rnb = rn.json()
            assert rnb["cached"] is False
            assert rnb["node_contexts_vi"].get(n0, "").startswith("Ghi chú đạo diễn tiếng Việt")
            assert call_count["n"] == 1

            # 2. Translate full dialog synopsis + how_to_trigger + remaining nodes
            rd = client.post(
                "/api/ai/translate-context",
                json={"dialog_uuid": d1["dialog_uuid"], "active_node_uuid": n0, "include_nodes": True, "profile_id": pid},
            )
            assert rd.status_code == 200, rd.text
            rdb = rd.json()
            assert rdb["cached"] is False
            assert rdb["synopsis_vi"] == "Tóm tắt thử nghiệm bằng tiếng Việt đã dịch."
            assert rdb["how_to_trigger_vi"] == "Cách kích hoạt thử nghiệm: giữ nguyên lệnh goto."
            calls_after_full = call_count["n"]
            assert calls_after_full == 2

            # 3. Second call with force=False hits SQLite cache (0 API calls)
            rc = client.post(
                "/api/ai/translate-context",
                json={"dialog_uuid": d1["dialog_uuid"], "include_nodes": False, "force": False, "profile_id": pid},
            ).json()
            assert rc["cached"] is True
            assert call_count["n"] == calls_after_full

            # 4. Batch translate d2 by exact dialog name
            rb = client.post(
                "/api/ai/translate-context-batch",
                json={"q": d2["name"], "limit": 1, "concurrency": 1, "include_nodes": False, "profile_id": pid},
            )
            assert rb.status_code == 200, rb.text
            rbb = rb.json()
            assert rbb["total_targeted"] == 1
            assert rbb["succeeded"] == 1
            assert rbb["stats"]["dialogs_synopsis_vi"] >= st0["dialogs_synopsis_vi"] + 2
    finally:
        set_custom_transport(None)
        c_fix = get_connection(DB_PATH, read_only=False)
        try:
            for d in (d1, d2):
                c_fix.execute(
                    """
                    UPDATE dialogs
                    SET synopsis_vi = ?, how_to_trigger_vi = ?, context_ai_model = ?, context_ai_at = ?
                    WHERE dialog_uuid = ?
                    """,
                    (d["synopsis_vi"], d["how_to_trigger_vi"], d["context_ai_model"], d["context_ai_at"], d["dialog_uuid"]),
                )
            for nr in d1_nodes:
                c_fix.execute(
                    "UPDATE dialog_nodes SET node_context_vi = ? WHERE dialog_uuid = ? AND node_uuid = ?",
                    (nr["node_context_vi"], d1["dialog_uuid"], nr["node_uuid"]),
                )
            for nr in d2_nodes:
                c_fix.execute(
                    "UPDATE dialog_nodes SET node_context_vi = ? WHERE dialog_uuid = ? AND node_uuid = ?",
                    (nr["node_context_vi"], d2["dialog_uuid"], nr["node_uuid"]),
                )
            c_fix.execute("DELETE FROM project_meta WHERE key LIKE 'ai_cum_%'")
            for k, v in orig_meta.items():
                c_fix.execute("INSERT INTO project_meta(key, value) VALUES(?, ?)", (k, v))
            c_fix.commit()
        finally:
            c_fix.close()
        reset_session_tokens()
        if orig_bytes is not None:
            AI_SETTINGS_LOCAL_PATH.write_bytes(orig_bytes)
        elif AI_SETTINGS_LOCAL_PATH.is_file():
            AI_SETTINGS_LOCAL_PATH.unlink()


def test_realtime_voice_streaming_and_party_banter():
    with TestClient(app) as client:
        vst = client.get("/api/voice/status")
        assert vst.status_code == 200
        vbody = vst.json()
        assert vbody["decoder_ready"] is True

        # Fewer than 2 party members -> no banter
        solo = client.post(
            "/api/maps/party/banter",
            json={"party_uuids": ["3ed74f06-3c60-42dc-83f6-f034cb47c679"], "map_key": "WLD_Main_A"},
        )
        assert solo.status_code == 200
        assert solo.json()["banter"] is None

        # Shadowheart + Gale + Astarion party -> valid multi-line PB_* banter whose speakers are strictly in the party
        party = [
            "3ed74f06-3c60-42dc-83f6-f034cb47c679",
            "ad9af97d-75da-406a-ae13-7071c563f604",
            "c7c13742-bacd-460a-8f65-f864fe41f255",
        ]
        party_set = set(party)
        pb_res = client.post(
            "/api/maps/party/banter",
            json={"party_uuids": party, "map_key": "WLD_Main_A", "exclude_dialog_uuids": []},
        )
        assert pb_res.status_code == 200
        banter = pb_res.json()["banter"]
        assert banter is not None
        assert banter["total_matching_pool"] >= 20
        assert len(banter["lines"]) >= 2
        for ln in banter["lines"]:
            assert ln["speaker_uuid"] in party_set
            assert ln["text_vi100"] or ln["text_en"]

        # Exclude first banter -> next banter must return a different PB_* dialogue
        pb_res2 = client.post(
            "/api/maps/party/banter",
            json={"party_uuids": party, "map_key": "WLD_Main_A", "exclude_dialog_uuids": [banter["dialog_uuid"]]},
        )
        assert pb_res2.status_code == 200
        banter2 = pb_res2.json()["banter"]
        assert banter2 is not None
        assert banter2["dialog_uuid"] != banter["dialog_uuid"]

        # Attitude Milestone Gating Verification (Shadowheart + Lae'zel pair)
        sh_uid = "3ed74f06-3c60-42dc-83f6-f034cb47c679"
        lz_uid = "58a69333-40bf-8358-1d17-fff240d7fb12"
        duo = [sh_uid, lz_uid]

        # 1) Neutral attitude: _ROM_ romance banters MUST NEVER fire
        seen_neutral: list[str] = []
        for _ in range(6):
            r_neu = client.post(
                "/api/maps/party/banter",
                json={
                    "party_uuids": duo,
                    "map_key": "WLD_Main_A",
                    "exclude_dialog_uuids": seen_neutral,
                    "party_attitudes": {sh_uid: "neutral", lz_uid: "neutral"},
                },
            ).json()["banter"]
            assert r_neu is not None
            assert r_neu["attitude_tag"] != "romance"
            assert "_rom_" not in r_neu["name"].lower()
            seen_neutral.append(r_neu["dialog_uuid"])

        # 2) Hostile attitude: prioritizes tension / PreFight banters and blocks Peace / ROM banters
        r_hos = client.post(
            "/api/maps/party/banter",
            json={
                "party_uuids": duo,
                "map_key": "WLD_Main_A",
                "exclude_dialog_uuids": [],
                "party_attitudes": {sh_uid: "hostile", lz_uid: "hostile"},
            },
        ).json()["banter"]
        assert r_hos is not None
        assert r_hos["attitude_tag"] == "tension", f"Expected tension banter under hostile attitude, got {r_hos['name']} ({r_hos['attitude_tag']})"
        assert "Căng thẳng" in r_hos["attitude_label_vi"]
        assert "peace" not in r_hos["name"].lower() and "_rom_" not in r_hos["name"].lower()

        # 3) Friendly attitude: prioritizes Peace / friendly banters and blocks PreFight & ROM banters
        r_fri = client.post(
            "/api/maps/party/banter",
            json={
                "party_uuids": duo,
                "map_key": "WLD_Main_A",
                "exclude_dialog_uuids": [],
                "party_attitudes": {sh_uid: "friendly", lz_uid: "friendly"},
            },
        ).json()["banter"]
        assert r_fri is not None
        assert r_fri["attitude_tag"] == "friendly", f"Expected friendly banter under friendly attitude, got {r_fri['name']} ({r_fri['attitude_tag']})"
        assert "Thân thiện" in r_fri["attitude_label_vi"]
        assert "prefight" not in r_fri["name"].lower() and "_rom_" not in r_fri["name"].lower()

        # 4) Romance attitude on Lae'zel: unlocks & prioritizes PB_Shadowheart_Laezel_ROM_* banters!
        r_rom = client.post(
            "/api/maps/party/banter",
            json={
                "party_uuids": duo,
                "map_key": "SCL_Main_A",
                "exclude_dialog_uuids": [],
                "party_attitudes": {sh_uid: "friendly", lz_uid: "romance"},
            },
        ).json()["banter"]
        assert r_rom is not None
        assert r_rom["attitude_tag"] == "romance", f"Expected romance banter when Lae'zel is romanced, got {r_rom['name']}"
        assert "_rom_" in r_rom["name"].lower()
        assert "Hẹn hò" in r_rom["attitude_label_vi"]

        # If Voice.pak is present on this machine, verify real-time RFC-3533 Ogg Vorbis / WAV audio decoding
        if vbody["available"]:
            assert vbody["total_handles"] > 100000
            for ln in banter["lines"]:
                assert ln["has_voice"] is True and ln["voice_url"]
                aud = client.get(ln["voice_url"])
                assert aud.status_code == 200
                assert aud.headers["content-type"] in ("audio/ogg", "audio/wav")
                assert len(aud.content) > 1024
                assert aud.content[:4] in (b"OggS", b"RIFF")

