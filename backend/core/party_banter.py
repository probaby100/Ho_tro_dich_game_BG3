"""BG3 Companion Party Banter (PB_*) Matcher & Attitude-Gated Sequential Line Extractor."""

from __future__ import annotations

import json
import random
import sqlite3

from backend.core.voice_streamer import GLOBAL_VOICE_STREAMER
from backend.db.queries import get_dialog_tree

# Regional keywords inside PB_* dialog names so banters match the Act/Map the party is exploring!
_MAP_BANTER_KEYWORDS: dict[str, tuple[str, ...]] = {
    "TUT_Avernus_C": ("nautiloid", "avernus", "crash", "beach", "tadpole"),
    "WLD_Main_A": ("grove", "goblin", "hag", "illusion", "swamp", "village", "chapel", "beach", "act1", "forest", "gnoll", "tollhouse"),
    "UND_Underdark": ("underdark", "myconid", "grymforge", "duergar", "tower", "arcane", "mushroom", "forge"),
    "CRE_Main_A": ("monastery", "creche", "rosymorn", "gith", "mountain", "zaithisk", "vlaakith"),
    "SCL_Main_A": ("moonrise", "shadow", "curse", "haven", "lastlight", "shar", "gauntlet", "thorm", "reithwin", "act2", "colony"),
    "CTY_Main_A": ("baldursgate", "baldursmouth", "lowercity", "wyrm", "elfsong", "sewer", "foundry", "bhaal", "orin", "gortash", "cazador", "sorcerous", "circus", "act3"),
    "CAMP_Main_A": ("camp", "orb", "bomb", "love", "flirt", "magic", "blood", "gods"),
}

_SHADOWHEART_UUID = "3ed74f06-3c60-42dc-83f6-f034cb47c679"

# Map PB_* companion filename tokens to canonical companion speaker UUIDs
_COMPANION_TOKEN_TO_UUID: dict[str, str] = {
    "shadowheart": _SHADOWHEART_UUID,
    "sh": _SHADOWHEART_UUID,
    "astarion": "c7c13742-bacd-460a-8f65-f864fe41f255",
    "gale": "ad9af97d-75da-406a-ae13-7071c563f604",
    "laezel": "58a69333-40bf-8358-1d17-fff240d7fb12",
    "wyll": "c774d764-4a17-48dc-b470-32ace9ce447d",
    "karlach": "2c76687d-93a2-477b-8b18-8a14b549304c",
    "halsin": "7628bc0e-52b8-42a7-856a-13a6fd413323",
    "minthara": "25721313-0c15-4935-8176-9f134385451b",
    "jaheira": "91b6b200-7d00-4d62-8dc9-99e8339dfa1a",
    "minsc": "0de603c5-42e2-4811-9dad-f652de080eba",
}

# Normalize secondary Origin speaker UUIDs to their canonical companion UUID
_UUID_ALIASES: dict[str, str] = {
    "3ac52eb2-25de-4338-a28e-48e3006729ed": "ad9af97d-75da-406a-ae13-7071c563f604",  # Gale alt
    "7539b969-dccb-45d7-1f34-bee8202dc799": "58a69333-40bf-8358-1d17-fff240d7fb12",  # Lae'zel alt
}

_VALID_ATTITUDES = {"hostile", "cold", "neutral", "friendly", "trusted", "romance"}
_NEGATIVE_ATTITUDES = {"hostile", "cold"}
_POSITIVE_ATTITUDES = {"friendly", "trusted", "romance"}

_ATTITUDE_TAG_LABELS_VI: dict[str, str] = {
    "romance": "💕 Mốc Hẹn hò / Lãng mạn",
    "tension": "💢 Mốc Căng thẳng / Nghi kỵ",
    "friendly": "🤝 Mốc Thân thiện / Hòa hợp",
    "neutral": "⚖️ Mốc Trung lập / Khám phá",
}


def _canon_uuid(raw: str) -> str:
    low = (raw or "").strip().lower()
    return _UUID_ALIASES.get(low, low)


def classify_banter_attitude(name: str, synopsis: str) -> tuple[str, str | None, bool]:
    """
    Classify a PB_* dialogue into ('romance' | 'tension' | 'friendly' | 'neutral', romanced_target_uuid, is_prefight).
    In Larian's PB_<Speaker1>_<RomancedPartner>_ROM_* naming convention, the companion token immediately preceding
    'ROM' is the companion who is romantically partnered/dating the Player Avatar!
    """
    raw_tokens = [t.strip().lower() for t in (name or "").split("_") if t.strip()]
    token_set = set(raw_tokens)
    is_prefight = "prefight" in token_set

    if "rom" in token_set:
        rom_idx = raw_tokens.index("rom")
        comp_before_rom = [
            _COMPANION_TOKEN_TO_UUID[t]
            for t in raw_tokens[:rom_idx]
            if t in _COMPANION_TOKEN_TO_UUID
        ]
        rom_target = comp_before_rom[-1] if comp_before_rom else None
        return "romance", rom_target, False

    syn_low = (synopsis or "").lower()

    # Friendly / Reconciled / Warm banters (check before tension so "peacefully resolved a feud" is classified friendly!)
    if (
        token_set & {"peace", "flirt", "love"}
        or "peacefully resolved" in syn_low
        or "compliment" in syn_low
        or "tries to flirt" in syn_low
        or "accepted by the" in syn_low
        or "holding together pretty well" in syn_low
    ):
        return "friendly", None, False

    # Tension / Antagonistic / Suspicious / Rivalry banters
    if (
        token_set & {"prefight", "hunting", "dialect", "feud", "bicker"}
        or ("vampire" in token_set and "accepted" not in syn_low)
        or ("bomb" in token_set and "scores he'd like to settle" in syn_low)
        or any(
            phrase in syn_low
            for phrase in (
                "suspicion",
                "wary about",
                "spoiling for a fight",
                "mocks ",
                "insult",
                "hunting him",
                "fangs off",
                "feud",
            )
        )
    ):
        return "tension", None, is_prefight

    return "neutral", None, False


def _is_banter_node_allowed(nd: dict, att_map: dict[str, str]) -> bool:
    """Evaluate internal check_flags inside PB_* banter nodes so dark/hostile vs friendly branches stay coherent."""
    sh_att = att_map.get(_SHADOWHEART_UUID, "neutral")
    sh_is_dark = sh_att in _NEGATIVE_ATTITUDES
    for fl in nd.get("check_flags") or []:
        fname = (fl.get("name") or "").strip().upper()
        fval = bool(fl.get("value"))
        if fname in ("IMPOSSIBLE", "DEBUG", "COVERAGE", "DEPRECATED"):
            if fval:
                return False
        elif fname == "SHADOWHEART_SHARPATH":
            if sh_is_dark != fval:
                return False
        elif fname == "SHADOWHEART_ENEMYOFSHARPATH":
            if (not sh_is_dark) != fval:
                return False
    return True


def pick_party_banter(
    conn: sqlite3.Connection,
    party_uuids: list[str],
    map_key: str = "WLD_Main_A",
    exclude_dialog_uuids: list[str] | None = None,
    party_attitudes: dict[str, str] | None = None,
) -> dict | None:
    """
    Pick a real BG3 Companion Party Banter (PB_*) where ALL participating companions are currently in party_uuids,
    filtered & prioritized by each companion's configured Attitude / Approval tier!
    """
    active_set = {
        _canon_uuid(u)
        for u in party_uuids
        if u and u.strip() and u.strip().lower() != "player"
    }
    if len(active_set) < 2:
        return None

    att_map: dict[str, str] = {}
    for raw_u, raw_tier in (party_attitudes or {}).items():
        cu = _canon_uuid(raw_u)
        tier = (raw_tier or "").strip().lower()
        if cu and tier in _VALID_ATTITUDES:
            att_map[cu] = tier

    def get_att(uid: str) -> str:
        return att_map.get(_canon_uuid(uid), "neutral")

    excluded = {u.strip().lower() for u in (exclude_dialog_uuids or []) if u}
    reg_keywords = _MAP_BANTER_KEYWORDS.get(map_key, ())

    rows = conn.execute(
        """
        SELECT dialog_uuid, name, line_count, speakers_json, synopsis_vi, synopsis
        FROM dialogs
        WHERE line_count BETWEEN 2 AND 12
          AND (internal_path LIKE '%/Party_Banter/%' OR name LIKE 'PB\\_%' ESCAPE '\\')
        """
    ).fetchall()

    matched_fresh: list[tuple[int, sqlite3.Row, dict[str, dict], str]] = []
    matched_seen: list[tuple[int, sqlite3.Row, dict[str, dict], str]] = []

    for r in rows:
        spks_raw = json.loads(r["speakers_json"] or "[]")
        comp_spks = [
            s for s in spks_raw
            if s.get("uuid") and str(s.get("uuid")).lower() != "player"
        ]
        if len(comp_spks) < 2:
            continue
        spk_uuids = {_canon_uuid(str(s["uuid"])) for s in comp_spks}
        if not spk_uuids.issubset(active_set):
            continue

        att_tag, rom_target_uuid, is_prefight = classify_banter_attitude(
            r["name"] or "",
            r["synopsis"] or "",
        )
        spk_atts = [get_att(u) for u in spk_uuids]
        any_neg = any(a in _NEGATIVE_ATTITUDES for a in spk_atts)
        all_pos = all(a in _POSITIVE_ATTITUDES for a in spk_atts)
        any_pos = any(a in _POSITIVE_ATTITUDES for a in spk_atts)

        # 1. Hard Gate: _ROM_ romance banters ONLY trigger when the romanced companion's attitude is 'romance'!
        if att_tag == "romance":
            if rom_target_uuid:
                if get_att(rom_target_uuid) != "romance":
                    continue
            elif not any(a == "romance" for a in spk_atts):
                continue

        # 2. Hard Gate: PreFight feud banters are blocked once all participating companions have positive friendly/trusted/romance attitudes
        if is_prefight and all_pos:
            continue

        # 3. Hard Gate: Warm / Peace / Flirt banters are blocked when any participating companion has hostile/cold attitude
        if att_tag == "friendly" and any_neg:
            continue

        nm_low = (r["name"] or "").lower().replace("_", "")
        is_regional = any(kw in nm_low for kw in reg_keywords)
        is_late_spoiler = map_key in ("TUT_Avernus_C", "WLD_Main_A") and any(
            kw in nm_low for kw in ("act3", "colony", "moonrise", "ascendant", "baldursgate", "bhaal", "gortash", "orin")
        )

        score = 3 if is_regional else (0 if is_late_spoiler else 1)
        if att_tag == "romance":
            score += 5
        elif att_tag == "tension" and any_neg:
            score += 5
        elif att_tag == "friendly" and any_pos and not any_neg:
            score += 4

        spk_map: dict[str, dict] = {}
        for s in comp_spks:
            raw_id = str(s["uuid"]).lower()
            spk_map[raw_id] = s
            spk_map[_canon_uuid(raw_id)] = s

        if r["dialog_uuid"].lower() in excluded:
            matched_seen.append((score, r, spk_map, att_tag))
        else:
            matched_fresh.append((score, r, spk_map, att_tag))

    pool = matched_fresh if matched_fresh else matched_seen
    if not pool:
        return None

    # Order priority tiers descending, shuffled within each score bucket
    distinct_scores = sorted({p[0] for p in pool}, reverse=True)
    ordered_candidates: list[tuple[int, sqlite3.Row, dict[str, dict], str]] = []
    for sc in distinct_scores:
        bucket = [p for p in pool if p[0] == sc]
        random.shuffle(bucket)
        ordered_candidates.extend(bucket)

    voice_ready = GLOBAL_VOICE_STREAMER.ensure_indexed()
    fallback_result: dict | None = None

    for _score, chosen_row, spk_map, att_tag in ordered_candidates:
        tree = get_dialog_tree(conn, chosen_row["dialog_uuid"])
        if not tree or not tree["dialog"]["root_nodes"]:
            continue

        nodes = tree["nodes"]
        strings = tree["strings"]

        roots = [
            rid for rid in tree["dialog"]["root_nodes"]
            if rid in nodes and _is_banter_node_allowed(nodes[rid], att_map)
        ]
        if not roots:
            roots = list(tree["dialog"]["root_nodes"])
        random.shuffle(roots)

        for root_id in roots:
            lines: list[dict] = []
            cur_id: str | None = root_id
            visited: set[str] = set()
            while cur_id and cur_id in nodes and cur_id not in visited and len(visited) < 30 and len(lines) < 10:
                visited.add(cur_id)
                nd = nodes[cur_id]
                if nd.get("constructor") == "Jump" and nd.get("jump_target_uuid") in nodes:
                    cur_id = nd["jump_target_uuid"]
                    continue
                target_nd = (
                    nodes[nd["source_node_uuid"]]
                    if nd.get("constructor") == "Alias" and nd.get("source_node_uuid") in nodes
                    else nd
                )
                tt = target_nd.get("tagged_texts") or []
                handle = tt[0].get("handle", "") if tt else ""
                st = strings.get(handle) if handle else None
                spk_uid = str(nd.get("speaker_uuid") or target_nd.get("speaker_uuid") or "").lower()
                spk_info = spk_map.get(spk_uid) or spk_map.get(_canon_uuid(spk_uid)) or next(iter(spk_map.values()))
                if st and (st.get("target_vi100") or st.get("source_en")):
                    has_audio = GLOBAL_VOICE_STREAMER.has_voice(handle)
                    lines.append({
                        "node_uuid": nd["node_uuid"],
                        "handle": handle,
                        "speaker_uuid": _canon_uuid(spk_uid),
                        "speaker_name_vi": spk_info.get("name_vi") or spk_info.get("name_en") or "Đồng đội",
                        "portrait_url": spk_info.get("portrait_url") or "",
                        "text_vi100": st.get("target_vi100") or st.get("source_en") or "",
                        "text_vi50": st.get("target_vi50") or st.get("target_vi100") or st.get("source_en") or "",
                        "text_en": st.get("source_en") or "",
                        "has_voice": has_audio,
                        "voice_url": f"/api/voice/line/{handle}?speaker_uuid={spk_uid}" if has_audio else "",
                    })
                children = nd.get("children") or []
                allowed_children = [
                    cid for cid in children
                    if cid in nodes and _is_banter_node_allowed(nodes[cid], att_map)
                ]
                cur_id = allowed_children[0] if allowed_children else (children[0] if children else None)

            if len(lines) >= 2:
                cand_payload = {
                    "dialog_uuid": chosen_row["dialog_uuid"],
                    "name": chosen_row["name"],
                    "summary_vi": (chosen_row["synopsis_vi"] or chosen_row["synopsis"] or "").strip(),
                    "attitude_tag": att_tag,
                    "attitude_label_vi": _ATTITUDE_TAG_LABELS_VI.get(att_tag, _ATTITUDE_TAG_LABELS_VI["neutral"]),
                    "total_matching_pool": len(matched_fresh) + len(matched_seen),
                    "remaining_unheard": max(0, len(matched_fresh) - 1),
                    "lines": lines,
                }
                if not voice_ready or all(ln["has_voice"] for ln in lines):
                    return cand_payload
                if fallback_result is None:
                    fallback_result = cand_payload

    return fallback_result
