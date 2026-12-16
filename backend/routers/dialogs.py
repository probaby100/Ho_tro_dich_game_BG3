import json
from fastapi import APIRouter, HTTPException, Query

from backend.db.queries import get_dialog_tree, list_dialogs
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/dialogs", tags=["dialogs"])


@router.get("")
def list_dialogs_api(
    q: str = "",
    act: str = "",
    map_key: str = "",
    speaker: str = "",
    companion_approval: str = "",
    has_approval: bool = False,
    has_roll: bool = False,
    progress: str = "",
    include_automated: bool = False,
    limit: int = Query(80, ge=1, le=300),
    offset: int = Query(0, ge=0),
):
    conn = get_connection()
    try:
        return list_dialogs(
            conn,
            q=q,
            act=act,
            map_key=map_key,
            speaker=speaker,
            companion_approval=companion_approval,
            has_approval=has_approval,
            has_roll=has_roll,
            progress=progress,
            include_automated=include_automated,
            limit=limit,
            offset=offset,
        )
    finally:
        conn.close()


@router.get("/facets")
def dialog_facets_api():
    conn = get_connection()
    try:
        acts = [
            dict(r)
            for r in conn.execute(
                "SELECT act, COUNT(*) AS count FROM dialogs WHERE line_count > 0 GROUP BY act ORDER BY count DESC"
            ).fetchall()
        ]
        maps = [
            dict(r)
            for r in conn.execute(
                "SELECT map_key, act, COUNT(*) AS count FROM dialogs WHERE line_count > 0 AND map_key != '' GROUP BY map_key, act ORDER BY count DESC"
            ).fetchall()
        ]
        origins = [
            dict(r)
            for r in conn.execute(
                "SELECT character_uuid, display_name_en, display_name_vi, portrait_url, race_name_vi, gender FROM characters WHERE is_origin = 1 ORDER BY display_name_en"
            ).fetchall()
        ]
        top_speakers = [
            dict(r)
            for r in conn.execute(
                """
                SELECT primary_speaker_uuid AS uuid, speaker_name AS name, COUNT(*) AS lines
                FROM strings
                WHERE primary_speaker_uuid IS NOT NULL AND primary_speaker_uuid != '' AND speaker_name != ''
                GROUP BY primary_speaker_uuid, speaker_name
                ORDER BY lines DESC
                LIMIT 40
                """
            ).fetchall()
        ]
    finally:
        conn.close()
    return {"acts": acts, "maps": maps, "origins": origins, "top_speakers": top_speakers}


@router.get("/{dialog_uuid}")
def get_dialog_tree_api(dialog_uuid: str):
    conn = get_connection()
    try:
        tree = get_dialog_tree(conn, dialog_uuid.lower())
    finally:
        conn.close()
    if not tree:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy hội thoại {dialog_uuid}")
    return tree
