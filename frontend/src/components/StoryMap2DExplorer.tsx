import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Compass,
  Dices,
  ExternalLink,
  EyeOff,
  Footprints,
  Languages,
  Loader2,
  Maximize2,
  MessageSquare,
  ShieldAlert,
  Sparkles,
  Swords,
  Upload,
  User,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api } from '../api/client';
import type { DiceResult, MapEncounter, MapRegion } from '../types/bg3';

interface Props {
  onOpenDialog: (dialogUuid: string, nodeUuid?: string) => void;
  onOpenAiSettings?: () => void;
  onTokensChanged?: () => void;
}

const PIN_STYLE: Record<string, { bg: string; label: string; emoji: string }> = {
  npc: { bg: 'bg-sky-600 border-sky-200', label: 'NPC / Đồng đội', emoji: '💬' },
  monster: { bg: 'bg-red-700 border-red-200', label: 'Quái vật / Giao tranh', emoji: '⚔️' },
  ambush: { bg: 'bg-amber-600 border-amber-200', label: 'Phục kích', emoji: '⚠️' },
  trap: { bg: 'bg-orange-700 border-orange-200', label: 'Bẫy / Nguy hiểm', emoji: '⚙️' },
  secret_event: { bg: 'bg-purple-700 border-purple-200', label: 'Sự kiện ẩn', emoji: '✨' },
  waypoint: { bg: 'bg-teal-600 border-teal-200', label: 'Cổng dịch chuyển', emoji: '🔷' },
};

const CANVAS_W = 1600;
const CANVAS_H = 1000;

export const StoryMap2DExplorer: React.FC<Props> = ({ onOpenDialog, onOpenAiSettings, onTokensChanged }) => {
  const [maps, setMaps] = useState<MapRegion[]>([]);
  const [activeMap, setActiveMap] = useState<MapRegion | null>(null);
  const [encounters, setEncounters] = useState<MapEncounter[]>([]);
  const [selectedEnc, setSelectedEnc] = useState<MapEncounter | null>(null);
  const [showAutoNpcs, setShowAutoNpcs] = useState(true);
  const [showOrigEn, setShowOrigEn] = useState(false);
  const [translatingCtx, setTranslatingCtx] = useState(false);
  const [ctxErr, setCtxErr] = useState('');

  const [zoom, setZoom] = useState(0.55);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ dragging: boolean; sx: number; sy: number; px: number; py: number }>({ dragging: false, sx: 0, sy: 0, px: 0, py: 0 });
  const viewportRef = useRef<HTMLDivElement | null>(null);

  // Interactive Player Avatar position in world (x, z)
  const [avatarPos, setAvatarPos] = useState<{ x: number; z: number } | null>(null);
  const [trail, setTrail] = useState<{ x: number; z: number; label: string }[]>([]);

  // D20 Dice Roll Simulator
  const [bonus, setBonus] = useState(3);
  const [rollMode, setRollMode] = useState<'normal' | 'advantage' | 'disadvantage'>('normal');
  const [diceResults, setDiceResults] = useState<Record<string, DiceResult>>({});

  useEffect(() => {
    api.listMaps().then((r) => {
      setMaps(r.items);
      const wld = r.items.find((m) => m.map_key === 'WLD_Main_A') || r.items[0];
      if (wld) loadMap(wld.map_key);
    }).catch(() => {});
  }, []);

  const loadMap = async (mapKey: string) => {
    const res = await api.getMapDetail(mapKey);
    setActiveMap(res.map);
    setEncounters(res.encounters);
    setZoom(0.55);
    setPan({ x: 0, y: 0 });
    setDiceResults({});
    const first = res.encounters.find((e) => e.is_curated === 1) || res.encounters[0] || null;
    setSelectedEnc(first);
    if (first) {
      setAvatarPos({ x: first.world_x, z: first.world_z });
      setTrail([{ x: first.world_x, z: first.world_z, label: first.title_vi }]);
    } else {
      setAvatarPos(null);
      setTrail([]);
    }
  };

  const project = (wx: number, wz: number) => {
    if (!activeMap) return { px: CANVAS_W / 2, py: CANVAS_H / 2 };
    const u = (wx - activeMap.world_min_x) / Math.max(1, activeMap.world_max_x - activeMap.world_min_x);
    const v = 1 - (wz - activeMap.world_min_z) / Math.max(1, activeMap.world_max_z - activeMap.world_min_z);
    return { px: Math.max(40, Math.min(CANVAS_W - 40, u * CANVAS_W)), py: Math.max(40, Math.min(CANVAS_H - 40, v * CANVAS_H)) };
  };

  const moveAvatarTo = (wx: number, wz: number, label: string, enc?: MapEncounter) => {
    setAvatarPos({ x: wx, z: wz });
    setTrail((prev) => [...prev.slice(-14), { x: wx, z: wz, label }]);
    if (enc) {
      setSelectedEnc(enc);
      setDiceResults({});
      setShowOrigEn(false);
      setCtxErr('');
    }
  };

  const handleRetranslateEncounter = async () => {
    if (!selectedEnc?.primary_dialog_uuid) return;
    setTranslatingCtx(true);
    setCtxErr('');
    try {
      const res = await api.aiTranslateContext({
        dialog_uuid: selectedEnc.primary_dialog_uuid,
        include_nodes: false,
        force: true,
      });
      if (res.synopsis_vi) {
        setEncounters((prev) =>
          prev.map((e) =>
            e.encounter_id === selectedEnc.encounter_id ? { ...e, summary_vi: res.synopsis_vi } : e,
          ),
        );
        setSelectedEnc((prev) => (prev ? { ...prev, summary_vi: res.synopsis_vi } : prev));
        setShowOrigEn(false);
      }
      onTokensChanged?.();
    } catch (e) {
      setCtxErr(e instanceof Error ? e.message : String(e));
    } finally {
      setTranslatingCtx(false);
    }
  };

  const handleRoll = async (approachId: string, dc: number) => {
    const res = await api.simulateDice(dc, bonus, rollMode);
    setDiceResults((prev) => ({ ...prev, [approachId]: res }));
  };

  const calcChanceText = (dc: number) => {
    let wins = 0;
    for (let r = 1; r <= 20; r++) {
      if (r === 20 || (r !== 1 && r + bonus >= dc)) wins++;
    }
    const p1 = wins / 20;
    const p = rollMode === 'advantage' ? 1 - (1 - p1) ** 2 : rollMode === 'disadvantage' ? p1 ** 2 : p1;
    return `${(p * 100).toFixed(0)}%`;
  };

  const visibleEncounters = useMemo(
    () => encounters.filter((e) => showAutoNpcs || e.is_curated === 1),
    [encounters, showAutoNpcs],
  );

  const handleUploadBg = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !activeMap) return;
    const res = await api.uploadMapBg(activeMap.map_key, file);
    setActiveMap((prev) => (prev ? { ...prev, image_url: `${res.image_url}?t=${Date.now()}` } : prev));
  };

  const avatarScreen = avatarPos ? project(avatarPos.x, avatarPos.z) : null;

  return (
    <div className="grid h-[calc(100vh-56px)] grid-cols-12 overflow-hidden">
      {/* LEFT: Map Selector & Journey Log */}
      <aside className="col-span-3 flex flex-col border-r border-[#2E2738] bg-[#141219] overflow-hidden">
        <div className="border-b border-[#2E2738] p-3">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
            <Compass className="h-4 w-4" /> Khu vực bản đồ (BG3)
          </div>
          <div className="mt-2 space-y-1.5">
            {maps.map((m) => (
              <button
                key={m.map_key}
                onClick={() => loadMap(m.map_key)}
                className={`w-full rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                  activeMap?.map_key === m.map_key
                    ? 'border-[#D4AF6A] bg-[#262033] text-[#FFE4A8]'
                    : 'border-[#2D2638] bg-[#191620] text-[#D2C7B3] hover:border-[#6F5A34]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{m.act} • {m.map_key}</span>
                  <span className="text-[10px] text-[#9E9482]">{m.encounter_count} điểm</span>
                </div>
                <div className="mt-0.5 text-[11px] opacity-85 line-clamp-1">{m.display_name_vi}</div>
              </button>
            ))}
          </div>
          <div className="mt-2.5 flex items-center justify-between text-[11px] text-[#BFB4A0]">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input type="checkbox" checked={showAutoNpcs} onChange={(e) => setShowAutoNpcs(e.target.checked)} className="accent-[#D4AF6A]" />
              Hiện NPC tọa độ thực ({encounters.filter((e) => !e.is_curated).length})
            </label>
          </div>
        </div>

        {/* Encounter List */}
        <div className="flex-1 overflow-y-auto p-3 space-y-1.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[#9E9482]">Điểm chạm trán (Nhấn để di chuyển)</div>
          {visibleEncounters.map((enc) => {
            const st = PIN_STYLE[enc.encounter_type] || PIN_STYLE.npc;
            const active = selectedEnc?.encounter_id === enc.encounter_id;
            return (
              <button
                key={enc.encounter_id}
                onClick={() => moveAvatarTo(enc.world_x, enc.world_z, enc.title_vi, enc)}
                className={`flex w-full items-center gap-2 rounded-lg border px-2 py-1.5 text-left text-xs transition ${
                  active ? 'border-[#D4AF6A] bg-[#282136]' : 'border-[#262030] bg-[#17141E] hover:bg-[#201B29]'
                }`}
              >
                <span>{st.emoji}</span>
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium text-[#EFE4CF]">{enc.title_vi}</div>
                  <div className="text-[10px] text-[#8E8473]">({enc.world_x.toFixed(0)}, {enc.world_z.toFixed(0)}) • {enc.progress_pct}%</div>
                </div>
              </button>
            );
          })}
        </div>

        {/* Journey Trail */}
        <div className="border-t border-[#2E2738] bg-[#110E16] p-3">
          <div className="flex items-center gap-1 text-[11px] font-semibold text-[#F0D08A]">
            <Footprints className="h-3.5 w-3.5" /> Nhật ký hành trình (A → B → C)
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1 max-h-20 overflow-y-auto text-[10px]">
            {trail.map((pt, i) => (
              <span key={i} className="rounded bg-[#221D2B] px-1.5 py-0.5 text-[#D5CAB6]">
                {i + 1}. {pt.label.slice(0, 22)}
              </span>
            ))}
          </div>
        </div>
      </aside>

      {/* CENTER: Zoomable 2D Interactive Map Canvas */}
      <main className="col-span-6 relative overflow-hidden bg-[#0B090E] select-none">
        {/* Toolbar */}
        <div className="absolute left-3 top-3 z-20 flex flex-wrap items-center gap-1.5 rounded-xl border border-[#D4AF6A]/40 bg-[#14111A]/90 px-2.5 py-1.5 backdrop-blur">
          <button onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))} className="rounded p-1 hover:bg-[#2A2436]" title="Phóng to">
            <ZoomIn className="h-4 w-4 text-[#F0D08A]" />
          </button>
          <span className="w-12 text-center font-mono text-xs text-[#F3EAD8]">{Math.round(zoom * 100)}%</span>
          <button onClick={() => setZoom((z) => Math.max(0.45, +(z - 0.25).toFixed(2)))} className="rounded p-1 hover:bg-[#2A2436]" title="Thu nhỏ">
            <ZoomOut className="h-4 w-4 text-[#F0D08A]" />
          </button>
          <button onClick={() => { setZoom(0.55); setPan({ x: 0, y: 0 }); }} className="rounded p-1 hover:bg-[#2A2436]" title="Đặt lại góc nhìn">
            <Maximize2 className="h-4 w-4 text-[#F0D08A]" />
          </button>
          <label className="ml-1 inline-flex cursor-pointer items-center gap-1 rounded border border-[#3E354E] bg-[#211C2A] px-2 py-1 text-[11px] text-[#E3D8C3] hover:border-[#D4AF6A]">
            <Upload className="h-3 w-3" /> Đổi ảnh nền PNG
            <input type="file" accept="image/*" onChange={handleUploadBg} className="hidden" />
          </label>
        </div>

        {activeMap && (
          <div className="absolute bottom-3 left-3 z-20 rounded-xl border border-[#362F42] bg-[#14111A]/90 px-3 py-1.5 text-left backdrop-blur">
            <div className="font-display text-xs font-bold text-[#F0D08A]">{activeMap.display_name_vi}</div>
            <div className="text-[10px] text-[#A69C8A]">Kéo để cuộn • Lăn chuột để zoom • Nhấn điểm ghim để di chuyển avatar</div>
          </div>
        )}

        <div
          ref={viewportRef}
          className="h-full w-full cursor-grab active:cursor-grabbing flex items-center justify-center"
          onWheel={(e) => {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 0.15 : -0.15;
            setZoom((z) => Math.max(0.45, Math.min(4.2, +(z + delta).toFixed(2))));
          }}
          onMouseDown={(e) => {
            dragRef.current = { dragging: true, sx: e.clientX, sy: e.clientY, px: pan.x, py: pan.y };
          }}
          onMouseMove={(e) => {
            if (!dragRef.current.dragging) return;
            setPan({ x: dragRef.current.px + (e.clientX - dragRef.current.sx), y: dragRef.current.py + (e.clientY - dragRef.current.sy) });
          }}
          onMouseUp={() => { dragRef.current.dragging = false; }}
          onMouseLeave={() => { dragRef.current.dragging = false; }}
        >
          {activeMap && (
            <div
              style={{
                width: CANVAS_W,
                height: CANVAS_H,
                transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                transformOrigin: 'center center',
              }}
              className="relative shrink-0 overflow-hidden rounded-2xl border-2 border-[#D4AF6A]/45 bg-[#19151E] shadow-2xl"
            >
              {/* Extracted BG3 Map Texture */}
              {activeMap.image_url && (
                <img
                  src={activeMap.image_url}
                  alt={activeMap.display_name_vi}
                  draggable={false}
                  className="pointer-events-none absolute inset-0 h-full w-full object-cover opacity-55 mix-blend-luminosity"
                />
              )}
              <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(212,175,106,0.08),rgba(10,8,14,0.72))]" />

              {/* SVG Subregions, Roads & Avatar Journey Trail */}
              <svg viewBox={`0 0 ${CANVAS_W} ${CANVAS_H}`} className="pointer-events-none absolute inset-0 h-full w-full">
                {/* Coordinate grid */}
                {Array.from({ length: 16 }).map((_, i) => (
                  <line key={`gx-${i}`} x1={i * 100} y1={0} x2={i * 100} y2={CANVAS_H} stroke="rgba(212,175,106,0.08)" strokeWidth={1} />
                ))}
                {Array.from({ length: 10 }).map((_, i) => (
                  <line key={`gy-${i}`} x1={0} y1={i * 100} x2={CANVAS_W} y2={i * 100} stroke="rgba(212,175,106,0.08)" strokeWidth={1} />
                ))}

                {/* Subregion zones */}
                {activeMap.subregions.map((sr) => {
                  const p = project(sr.x, sr.z);
                  const rad = Math.max(70, Math.min(200, sr.r * 1.45));
                  return (
                    <g key={sr.id}>
                      <circle cx={p.px} cy={p.py} r={rad} fill={sr.color} fillOpacity={0.28} stroke="#D4AF6A" strokeOpacity={0.35} strokeDasharray="6 6" />
                      <text x={p.px} y={p.py - rad + 22} textAnchor="middle" fill="#F0D08A" fontSize="14" fontWeight="700" opacity={0.9}>
                        {sr.name_vi}
                      </text>
                    </g>
                  );
                })}

                {/* Curated roads */}
                {activeMap.routes.map((rt, ri) => {
                  const pts = rt.map(([x, z]) => {
                    const p = project(x, z);
                    return `${p.px},${p.py}`;
                  }).join(' ');
                  return <polyline key={`rt-${ri}`} points={pts} fill="none" stroke="#D4AF6A" strokeOpacity={0.4} strokeWidth={4} strokeDasharray="10 8" />;
                })}

                {/* Player walked trail */}
                {trail.length > 1 && (
                  <polyline
                    points={trail.map((t) => { const p = project(t.x, t.z); return `${p.px},${p.py}`; }).join(' ')}
                    fill="none"
                    stroke="#34D399"
                    strokeWidth={4.5}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                )}
              </svg>

              {/* Encounter Pins */}
              {visibleEncounters.map((enc) => {
                const p = project(enc.world_x, enc.world_z);
                const st = PIN_STYLE[enc.encounter_type] || PIN_STYLE.npc;
                const isSel = selectedEnc?.encounter_id === enc.encounter_id;
                return (
                  <button
                    key={enc.encounter_id}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      moveAvatarTo(enc.world_x, enc.world_z, enc.title_vi, enc);
                    }}
                    style={{ left: p.px, top: p.py }}
                    title={`${enc.title_vi} (${enc.world_x.toFixed(0)}, ${enc.world_z.toFixed(0)})`}
                    className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full border-2 shadow-lg transition-transform ${st.bg} ${
                      enc.is_curated ? 'h-10 w-10 text-base' : 'h-6 w-6 text-[11px] opacity-85'
                    } ${isSel ? 'scale-125 ring-4 ring-[#F0D08A]/70 z-20' : 'hover:scale-115 z-10'}`}
                  >
                    {st.emoji}
                  </button>
                );
              })}

              {/* Animated Player Avatar Token */}
              {avatarScreen && (
                <div
                  style={{ left: avatarScreen.px, top: avatarScreen.py - 28 }}
                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 z-30 transition-all duration-700 ease-in-out"
                >
                  <div className="flex h-10 w-10 items-center justify-center rounded-full border-2 border-emerald-200 bg-emerald-500 text-xs font-extrabold text-[#0B120F] shadow-[0_0_20px_rgba(52,211,153,0.9)]">
                    TAV
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </main>

      {/* RIGHT: Encounter Drawer + Action Forks + D20 Simulator */}
      <aside className="col-span-3 flex flex-col overflow-y-auto border-l border-[#2E2738] bg-[#141219] p-3 space-y-3">
        {selectedEnc ? (
          <>
            <div className="rounded-xl border border-[#D4AF6A]/45 bg-[#181520] p-3">
              <div className="flex items-start gap-3">
                <div className="h-16 w-16 shrink-0 overflow-hidden rounded-lg border border-[#D4AF6A]/60 bg-[#0E0C12] flex items-center justify-center">
                  {selectedEnc.portrait_url ? (
                    <img src={selectedEnc.portrait_url} alt={selectedEnc.title_vi} className="h-full w-full object-cover" onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }} />
                  ) : (
                    <User className="h-8 w-8 text-[#8E7A52]" />
                  )}
                </div>
                <div className="min-w-0">
                  <span className="rounded bg-[#2A2336] px-1.5 py-0.5 text-[10px] text-[#F0D08A]">
                    {(PIN_STYLE[selectedEnc.encounter_type] || PIN_STYLE.npc).label}
                  </span>
                  <h3 className="mt-1 text-sm font-bold text-[#FFF3DC]">{selectedEnc.title_vi}</h3>
                  <div className="text-[10px] text-[#9E9482]">
                    Tọa độ: ({selectedEnc.world_x.toFixed(1)}, {selectedEnc.world_z.toFixed(1)}) • Dịch: {selectedEnc.progress_pct}%
                  </div>
                </div>
              </div>
              <p className="mt-2.5 whitespace-pre-line text-xs leading-relaxed text-[#D0C5B0]">
                {showOrigEn && selectedEnc.summary_en ? selectedEnc.summary_en : selectedEnc.summary_vi}
              </p>
              {selectedEnc.summary_en && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <button
                    onClick={() => setShowOrigEn((v) => !v)}
                    className="inline-flex items-center gap-1 rounded border border-[#3C344A] bg-[#211C2A] px-2 py-0.5 text-[10px] text-[#CFC4B0] hover:border-[#D4AF6A] hover:text-[#F0D08A]"
                  >
                    <Languages className="h-3 w-3" />
                    {showOrigEn ? 'Xem bản dịch Tiếng Việt' : 'Xem ghi chú gốc Larian (EN)'}
                  </button>
                  {selectedEnc.is_curated === 0 && selectedEnc.primary_dialog_uuid && (
                    <button
                      onClick={handleRetranslateEncounter}
                      disabled={translatingCtx}
                      className="inline-flex items-center gap-1 rounded border border-purple-400/50 bg-purple-950/50 px-2 py-0.5 text-[10px] text-purple-200 hover:bg-purple-900/60 disabled:opacity-50"
                    >
                      {translatingCtx ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                      {translatingCtx ? 'Đang dịch...' : 'Dịch lại bằng AI'}
                    </button>
                  )}
                </div>
              )}
              {ctxErr && (
                <div className="mt-1.5 rounded border border-rose-500/40 bg-rose-950/40 px-2 py-1 text-[10px] text-rose-200">
                  {ctxErr}{' '}
                  {onOpenAiSettings && (
                    <button onClick={onOpenAiSettings} className="underline text-[#F0D08A] ml-1">
                      Mở Cài đặt AI
                    </button>
                  )}
                </div>
              )}
              {selectedEnc.primary_dialog_uuid && (
                <button
                  onClick={() => onOpenDialog(selectedEnc.primary_dialog_uuid, selectedEnc.approaches[0]?.entry_node_uuid)}
                  className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg bg-[#D4AF6A] px-3 py-2 text-xs font-bold text-[#141018] hover:bg-[#E7C683]"
                >
                  <ExternalLink className="h-3.5 w-3.5" /> Mở Cây Hội Thoại Tại Đây
                </button>
              )}
            </div>

            {/* Dice Config */}
            <div className="rounded-xl border border-[#2E2738] bg-[#18151F] p-3 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#F0D08A]">
                <Dices className="h-4 w-4 text-purple-300" /> Giả lập Xúc xắc D20 (Tỉ lệ BG3)
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <label className="text-[10px] text-[#A69C8A]">Điểm cộng kỹ năng: <strong>{bonus >= 0 ? `+${bonus}` : bonus}</strong></label>
                  <input type="range" min={-2} max={14} value={bonus} onChange={(e) => setBonus(Number(e.target.value))} className="w-full accent-[#D4AF6A]" />
                </div>
                <div>
                  <label className="text-[10px] text-[#A69C8A]">Trạng thái đổ</label>
                  <select value={rollMode} onChange={(e) => setRollMode(e.target.value as 'normal' | 'advantage' | 'disadvantage')} className="mt-0.5 w-full rounded border border-[#3B3348] bg-[#0F0D13] px-1.5 py-1 text-[11px]">
                    <option value="normal">Bình thường</option>
                    <option value="advantage">Lợi thế (2d20 cao)</option>
                    <option value="disadvantage">Bất lợi (2d20 thấp)</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Action Forks */}
            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#D4AF6A]">Ngã rẽ hành động ({selectedEnc.approaches.length})</div>
              {selectedEnc.approaches.map((ap) => {
                const res = diceResults[ap.id];
                const Icon =
                  ap.kind === 'combat' ? Swords :
                  ap.kind === 'stealth' ? EyeOff :
                  ap.kind === 'ambush' || ap.kind === 'trap' ? ShieldAlert :
                  ap.kind === 'secret' ? Sparkles : MessageSquare;
                return (
                  <div key={ap.id} className="rounded-xl border border-[#322B3F] bg-[#17141E] p-3 text-xs space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#F3EAD8]">
                        <Icon className="h-3.5 w-3.5 shrink-0 text-[#D4AF6A]" /> {ap.label}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="rounded bg-purple-950/60 border border-purple-400/40 px-2 py-0.5 text-[10px] font-semibold text-purple-200">
                        {ap.check_label}
                      </span>
                      {ap.dc !== null && (
                        <button
                          onClick={() => handleRoll(ap.id, ap.dc!)}
                          className="inline-flex items-center gap-1 rounded bg-purple-700 px-2 py-0.5 text-[10px] font-bold text-white hover:bg-purple-600"
                        >
                          <Dices className="h-3 w-3" /> Đổ D20 ({calcChanceText(ap.dc)})
                        </button>
                      )}
                    </div>
                    {res && (
                      <div className={`rounded px-2 py-1 text-[11px] font-semibold ${res.success ? 'bg-emerald-950/70 text-emerald-200 border border-emerald-500/40' : 'bg-red-950/70 text-red-200 border border-red-500/40'}`}>
                        🎲 [{res.rolls.join(', ')}] {bonus >= 0 ? `+ ${bonus}` : `- ${Math.abs(bonus)}`} = {res.total} → {res.label}
                      </div>
                    )}
                    <div className="text-[11px] text-emerald-300/90"><strong>Thắng:</strong> {ap.win}</div>
                    {ap.lose && ap.lose !== '—' && <div className="text-[11px] text-rose-300/90"><strong>Thua:</strong> {ap.lose}</div>}
                    {ap.dialog_uuid && (
                      <button
                        onClick={() => onOpenDialog(ap.dialog_uuid, ap.entry_node_uuid)}
                        className="mt-1 inline-flex items-center gap-1 text-[11px] text-[#F0D08A] hover:underline"
                      >
                        Mở nhánh thoại này →
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <div className="text-xs text-[#8E8473]">Chọn một điểm chạm trán trên bản đồ 2D để xem các ngã rẽ hành động và đổ xúc xắc.</div>
        )}
      </aside>
    </div>
  );
};
