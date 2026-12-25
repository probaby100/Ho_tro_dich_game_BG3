import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Backpack,
  BookOpen,
  Box,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Compass,
  Dices,
  DoorOpen,
  ExternalLink,
  EyeOff,
  FastForward,
  Flag,
  Flame,
  Footprints,
  Languages,
  Loader2,
  Lock,
  Map as MapIcon,
  Maximize2,
  MessageCircle,
  MessageSquare,
  Minimize2,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Play,
  RotateCcw,
  RotateCw,
  Search,
  ShieldAlert,
  Sparkles,
  Sun,
  Swords,
  Tent,
  Upload,
  User,
  UserCheck,
  Users,
  Volume2,
  VolumeX,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api } from '../api/client';
import {
  ATTITUDE_TIERS,
  buildDefaultCompanionAttitudes,
  buildPartyAttitudesByUuid,
  COMPANION_ROSTER,
  GENDER_OPTIONS,
  getActivePartyUuids,
  getAttitudeTierMeta,
  getEncounterExclusionReason,
  getGenderSymbol,
  getPlayerPreset,
  getStandardPartyCompanions,
  loadCompanionAttitudes,
  loadPartyCompanions,
  loadPlayerIdentity,
  PLAYER_PRESETS,
  resolveActStartPoint,
  sanitizePartyCompanions,
  saveCompanionAttitudes,
  savePartyCompanions,
  savePlayerIdentity,
  type CompanionAttitudeTier,
  type CompanionId,
  type PlayerGenderCode,
  type PlayerIdentity,
  type PlayerPresetId,
} from '../data/playerOrigins';
import type {
  CampCatalogDialog,
  CampEveningReaction,
  CampStoryNight,
  CombatPhaseKind,
  DiceResult,
  MapBook,
  MapEncounter,
  MapRegion,
  VoiceStatusResponse,
} from '../types/bg3';
import { COMBAT_PHASE_META, summarizeEncounterCombatPhases } from '../utils/combatPhase';
import { buildMapPinClusters, computeMapStageDimensions } from '../utils/mapClustering';
import { BookReaderModal } from './BookReaderModal';
import { Dice3DRoller, type Dice3DRollContext } from './Dice3DRoller';
import { InGameDialogOverlay } from './InGameDialogOverlay';
import { MapPinClusterPopover } from './MapPinClusterPopover';
import { PartyBanterOverlay, type BanterHudStatus } from './PartyBanterOverlay';
import { TacticalArena3D, type WalkRequest } from './TacticalArena3D';

interface Props {
  onOpenDialog: (dialogUuid: string, nodeUuid?: string) => void;
  onOpenAiSettings?: () => void;
  onTokensChanged?: () => void;
}

const PIN_STYLE: Record<string, { bg: string; label: string; emoji: string }> = {
  npc: { bg: 'bg-sky-600 border-sky-200', label: 'NPC / Đồng đội', emoji: '💬' },
  monster: { bg: 'bg-red-700 border-red-200', label: 'Đối đầu cốt truyện', emoji: '⚔️' },
  ambush: { bg: 'bg-amber-600 border-amber-200', label: 'Phục kích', emoji: '⚠️' },
  trap: { bg: 'bg-orange-700 border-orange-200', label: 'Bẫy / Nguy hiểm', emoji: '⚙️' },
  secret_event: { bg: 'bg-purple-700 border-purple-200', label: 'Sự kiện ẩn', emoji: '✨' },
  waypoint: { bg: 'bg-teal-600 border-teal-200', label: 'Cổng dịch chuyển', emoji: '🔷' },
};

const CANVAS_W = 1500;
const CANVAS_H = 1100;
const SATCHEL_STORAGE_KEY = 'bg3_vh_collected_books_v1';
const VOICE_ENABLED_STORAGE_KEY = 'bg3_vh_voice_enabled_v1';
const AUTO_BANTER_STORAGE_KEY = 'bg3_vh_auto_banter_v1';
const MAP_SIDEBARS_STORAGE_KEY = 'bg3_vh_map_sidebars_v1';

function computeClampedPopoverPos(btnEl: HTMLElement | null, popoverWidth: number): { top: number; left: number } {
  if (!btnEl || typeof window === 'undefined') {
    return { top: 84, left: 24 };
  }
  const rect = btnEl.getBoundingClientRect();
  const maxLeft = Math.max(12, window.innerWidth - popoverWidth - 12);
  const left = Math.max(12, Math.min(rect.left, maxLeft));
  const top = Math.min(rect.bottom + 8, Math.max(52, window.innerHeight - 540));
  return { top, left };
}

function loadCollectedSet(): Set<string> {
  try {
    const raw = localStorage.getItem(SATCHEL_STORAGE_KEY);
    if (!raw) return new Set();
    const arr = JSON.parse(raw);
    return Array.isArray(arr) ? new Set(arr.map(String)) : new Set();
  } catch {
    return new Set();
  }
}

function saveCollectedSet(s: Set<string>) {
  try {
    localStorage.setItem(SATCHEL_STORAGE_KEY, JSON.stringify(Array.from(s)));
  } catch {
    // ignore storage quota errors
  }
}

function getCloseStandPos(map: MapRegion, targetX: number, targetZ: number): { x: number; z: number } {
  const spanX = Math.max(1, map.world_max_x - map.world_min_x);
  const spanZ = Math.max(1, map.world_max_z - map.world_min_z);
  const dxWorld = (-1.35 / 116) * spanX;
  const dzWorld = (-0.45 / 116) * spanZ;
  return {
    x: Math.max(map.world_min_x + spanX * 0.01, Math.min(map.world_max_x - spanX * 0.01, targetX + dxWorld)),
    z: Math.max(map.world_min_z + spanZ * 0.01, Math.min(map.world_max_z - spanZ * 0.01, targetZ + dzWorld)),
  };
}

export const StoryMap2DExplorer: React.FC<Props> = ({ onOpenDialog, onOpenAiSettings, onTokensChanged }) => {
  const [maps, setMaps] = useState<MapRegion[]>([]);
  const [activeMap, setActiveMap] = useState<MapRegion | null>(null);
  const [encounters, setEncounters] = useState<MapEncounter[]>([]);
  const [books, setBooks] = useState<MapBook[]>([]);
  const [selectedEnc, setSelectedEnc] = useState<MapEncounter | null>(null);
  const [selectedBook, setSelectedBook] = useState<MapBook | null>(null);
  const [leftTab, setLeftTab] = useState<'npcs' | 'books' | 'satchel'>('npcs');
  const [showAutoNpcs, setShowAutoNpcs] = useState(false);
  const [showBooksOnMap, setShowBooksOnMap] = useState(true);
  const [showOrigEn, setShowOrigEn] = useState(false);
  const [translatingCtx, setTranslatingCtx] = useState(false);
  const [ctxErr, setCtxErr] = useState('');

  // Collapsible Left & Right Sidebars + Viewport-Clamped Fixed Popover Anchors (prevents left/right clipping!)
  const [showLeftPanel, setShowLeftPanel] = useState<boolean>(() => {
    try {
      const raw = localStorage.getItem(MAP_SIDEBARS_STORAGE_KEY);
      return raw ? JSON.parse(raw).left !== false : true;
    } catch {
      return true;
    }
  });
  const [showRightPanel, setShowRightPanel] = useState<boolean>(() => {
    try {
      const raw = localStorage.getItem(MAP_SIDEBARS_STORAGE_KEY);
      return raw ? JSON.parse(raw).right !== false : true;
    } catch {
      return true;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(MAP_SIDEBARS_STORAGE_KEY, JSON.stringify({ left: showLeftPanel, right: showRightPanel }));
    } catch {
      // ignore
    }
  }, [showLeftPanel, showRightPanel]);

  const toggleBothSidebars = () => {
    if (showLeftPanel || showRightPanel) {
      setShowLeftPanel(false);
      setShowRightPanel(false);
    } else {
      setShowLeftPanel(true);
      setShowRightPanel(true);
    }
  };

  const playerBtnRef = useRef<HTMLButtonElement | null>(null);
  const partyBtnRef = useRef<HTMLButtonElement | null>(null);
  const [popoverCoords, setPopoverCoords] = useState<{ top: number; left: number }>({ top: 96, left: 24 });

  // Player Character Preset (Tav / Dark Urge / 6 Origins) & Player Gender (M / F / X)
  const [playerIdentity, setPlayerIdentity] = useState<PlayerIdentity>(() => loadPlayerIdentity());
  const [showPlayerModal, setShowPlayerModal] = useState(false);
  const playerPreset = useMemo(() => getPlayerPreset(playerIdentity.presetId), [playerIdentity.presetId]);
  const playerGender: PlayerGenderCode = playerPreset.lockedGender || playerIdentity.gender;

  // Active Party Companion Roster + Companion Attitude Milestones + Real-Time Voice.pak Audio + 30s Party Banter Controls
  const [partyCompanionIds, setPartyCompanionIds] = useState<CompanionId[]>(() =>
    loadPartyCompanions(loadPlayerIdentity().presetId),
  );
  const [companionAttitudes, setCompanionAttitudes] = useState<Record<CompanionId, CompanionAttitudeTier>>(() =>
    loadCompanionAttitudes(),
  );
  const [showPartyModal, setShowPartyModal] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState<boolean>(() => {
    try {
      return localStorage.getItem(VOICE_ENABLED_STORAGE_KEY) !== '0';
    } catch {
      return true;
    }
  });
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatusResponse | null>(null);
  const [autoBanterEnabled, setAutoBanterEnabled] = useState<boolean>(() => {
    try {
      return localStorage.getItem(AUTO_BANTER_STORAGE_KEY) !== '0';
    } catch {
      return true;
    }
  });
  const [manualBanterTick, setManualBanterTick] = useState(0);
  const [banterHud, setBanterHud] = useState<BanterHudStatus>({
    phase: 'countdown',
    countdownSec: 30,
    speakerName: '',
  });

  const updatePartyCompanions = (nextIds: CompanionId[], forPresetId: PlayerPresetId = playerPreset.id) => {
    const clean = sanitizePartyCompanions(nextIds, forPresetId);
    setPartyCompanionIds(clean);
    savePartyCompanions(clean);
  };

  const toggleCompanionInParty = (cid: CompanionId) => {
    if (cid === playerPreset.id) return;
    if (partyCompanionIds.includes(cid)) {
      updatePartyCompanions(partyCompanionIds.filter((x) => x !== cid));
    } else {
      updatePartyCompanions([...partyCompanionIds, cid]);
    }
  };

  const handleSetCompanionAttitude = (cid: CompanionId, tier: CompanionAttitudeTier) => {
    setCompanionAttitudes((prev) => {
      const next = { ...prev, [cid]: tier };
      saveCompanionAttitudes(next);
      return next;
    });
  };

  const handleSetAllAttitudes = (tier: CompanionAttitudeTier) => {
    const next = buildDefaultCompanionAttitudes(tier);
    setCompanionAttitudes(next);
    saveCompanionAttitudes(next);
  };

  const toggleVoiceEnabled = () => {
    setVoiceEnabled((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(VOICE_ENABLED_STORAGE_KEY, next ? '1' : '0');
      } catch {
        // ignore
      }
      return next;
    });
  };

  const toggleAutoBanter = () => {
    setAutoBanterEnabled((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(AUTO_BANTER_STORAGE_KEY, next ? '1' : '0');
      } catch {
        // ignore
      }
      return next;
    });
  };

  const activePartyRosterItems = useMemo(
    () => COMPANION_ROSTER.filter((c) => partyCompanionIds.includes(c.id)),
    [partyCompanionIds],
  );
  const activePartyUuids = useMemo(
    () => getActivePartyUuids(playerPreset, partyCompanionIds),
    [playerPreset, partyCompanionIds],
  );
  const partyAttitudesByUuid = useMemo(
    () => buildPartyAttitudesByUuid(companionAttitudes),
    [companionAttitudes],
  );

  const updatePlayerIdentity = (next: PlayerIdentity) => {
    const preset = getPlayerPreset(next.presetId);
    const resolved: PlayerIdentity = {
      presetId: preset.id,
      gender: preset.lockedGender || next.gender,
    };
    setPlayerIdentity(resolved);
    savePlayerIdentity(resolved);
    // Ensure player's own Origin character is never duplicated inside NPC party companions.
    // If the user previously had a standard 4-person squad (1 Player + 3 Companions), backfill 1 replacement companion so it remains 4!
    if (partyCompanionIds.includes(preset.id as CompanionId)) {
      const remaining = sanitizePartyCompanions(partyCompanionIds, preset.id);
      if (partyCompanionIds.length === 3 && remaining.length === 2) {
        const replacement = getStandardPartyCompanions(preset.id).find((cid) => !remaining.includes(cid));
        updatePartyCompanions(replacement ? [...remaining, replacement] : remaining, preset.id);
      } else {
        updatePartyCompanions(remaining, preset.id);
      }
    }
  };

  const handleSelectPreset = (presetId: PlayerPresetId) => {
    const prevPreset = playerPreset;
    const preset = getPlayerPreset(presetId);
    updatePlayerIdentity({
      presetId,
      gender: preset.lockedGender || playerIdentity.gender || preset.defaultGender,
    });
    // If standing at the previous preset's Act start point (e.g. Origin-specific Nautiloid pod/ledge), relocate to the new Origin's exact start trigger!
    if (activeMap && avatarPos) {
      const prevStart = resolveActStartPoint(activeMap, prevPreset, null);
      const nextStart = resolveActStartPoint(activeMap, preset, null);
      if (
        prevStart &&
        nextStart &&
        (prevStart.x !== nextStart.x || prevStart.z !== nextStart.z) &&
        Math.hypot(avatarPos.x - prevStart.x, avatarPos.z - prevStart.z) <= 22.0
      ) {
        setAvatarPos({ x: nextStart.x, z: nextStart.z });
        setTrail([{ x: nextStart.x, z: nextStart.z, label: `🚩 ${nextStart.label_vi}` }]);
        setWalkRequest({
          id: Date.now(),
          destWx: nextStart.x,
          destWz: nextStart.z,
          purpose: 'move',
          label: nextStart.label_vi,
          instant: true,
        });
      }
    }
  };

  // Collected Books Satchel + Active Open Book Reader
  const [collectedBookIds, setCollectedBookIds] = useState<Set<string>>(() => loadCollectedSet());
  const [readingBook, setReadingBook] = useState<MapBook | null>(null);
  const [pickupToast, setPickupToast] = useState('');

  // 3D World vs Classic 2D + Ground Road Walking State
  const [viewDim, setViewDim] = useState<'3d' | '2d'>('3d');
  const [walkSpeedMult, setWalkSpeedMult] = useState<1 | 2>(1);
  const [walkRequest, setWalkRequest] = useState<WalkRequest | null>(null);
  const [skipWalkTick, setSkipWalkTick] = useState(0);
  const [isWalking, setIsWalking] = useState(false);
  const [remainingMeters, setRemainingMeters] = useState(0);
  const [avatarPos, setAvatarPos] = useState<{ x: number; z: number } | null>(null);
  const [trail, setTrail] = useState<{ x: number; z: number; label: string }[]>([]);

  const [dialogSession, setDialogSession] = useState<{ dialogUuid: string; nodeUuid?: string } | null>(null);
  const [cameraPresetTick, setCameraPresetTick] = useState<{
    kind: 'reset' | 'top' | 'rotateL' | 'rotateR';
    n: number;
  }>({ kind: 'reset', n: 0 });

  // 2D Canvas state & 2D Cluster Popover
  const [zoom, setZoom] = useState(0.55);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const mapViewportRef = useRef<HTMLDivElement | null>(null);
  const [openCluster2D, setOpenCluster2D] = useState<{
    clusterId: string;
    x: number;
    y: number;
    w: number;
    h: number;
  } | null>(null);
  const dragRef = useRef<{ dragging: boolean; sx: number; sy: number; px: number; py: number }>({
    dragging: false,
    sx: 0,
    sy: 0,
    px: 0,
    py: 0,
  });

  // D20 Dice Roll Simulator + 3D D20 Modal
  const [bonus, setBonus] = useState(3);
  const [rollMode, setRollMode] = useState<'normal' | 'advantage' | 'disadvantage'>('normal');
  const [diceResults, setDiceResults] = useState<Record<string, DiceResult>>({});
  const [dice3dCtx, setDice3dCtx] = useState<Dice3DRollContext | null>(null);

  // Interactive Camp & Long-Rest Nighttime Storyline State
  const [campReturn, setCampReturn] = useState<{ mapKey: string; pos: { x: number; z: number } | null } | null>(null);
  const [campNights, setCampNights] = useState<CampStoryNight[]>([]);
  const [campNightIdx, setCampNightIdx] = useState(0);
  const [campNightMode, setCampNightMode] = useState(false);
  const [showSleepModal, setShowSleepModal] = useState(false);
  const [campCatalog, setCampCatalog] = useState<CampCatalogDialog[]>([]);
  const [campTotalDialogs, setCampTotalDialogs] = useState(0);
  const [campSearchQ, setCampSearchQ] = useState('');
  const [showCampBrowser, setShowCampBrowser] = useState(false);

  const isInCamp = activeMap?.map_key === 'CAMP_Main_A';
  const currentCampNight: CampStoryNight | null = campNights[campNightIdx] || null;
  // Strictly pause 30s Party Banter (both countdown & audio) whenever conversing with an NPC, reading a book, rolling D20, or viewing bedtime queue!
  const isBanterPaused = Boolean(dialogSession || readingBook || dice3dCtx || showSleepModal);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const tag = document.activeElement?.tagName.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || dialogSession || readingBook || dice3dCtx) return;
      if (ev.key === '[') {
        ev.preventDefault();
        setShowLeftPanel((v) => !v);
      } else if (ev.key === ']') {
        ev.preventDefault();
        setShowRightPanel((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [dialogSession, readingBook, dice3dCtx]);

  useEffect(() => {
    api
      .getVoiceStatus()
      .then((st) => setVoiceStatus(st))
      .catch(() => {});
    api
      .listMaps()
      .then((r) => {
        setMaps(r.items);
        const wld = r.items.find((m) => m.map_key === 'WLD_Main_A') || r.items[0];
        if (wld) loadMap(wld.map_key);
      })
      .catch(() => {});
    api
      .getCampStoryline('', 60)
      .then((res) => {
        setCampNights(res.nights || []);
        setCampCatalog(res.catalog || []);
        setCampTotalDialogs(res.total_camp_dialogs || 0);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!showCampBrowser) return;
    const t = setTimeout(() => {
      api
        .getCampStoryline(campSearchQ, 80)
        .then((res) => setCampCatalog(res.catalog || []))
        .catch(() => {});
    }, 220);
    return () => clearTimeout(t);
  }, [campSearchQ, showCampBrowser]);

  const loadMap = async (mapKey: string, restorePos?: { x: number; z: number } | null) => {
    const prevMapKey = activeMap?.map_key || null;
    const res = await api.getMapDetail(mapKey);
    setActiveMap(res.map);
    setEncounters(res.encounters);
    setBooks(res.books || []);
    setDialogSession(null);
    setReadingBook(null);
    setSelectedBook(null);
    setShowSleepModal(false);
    if (mapKey !== 'CAMP_Main_A') {
      setCampNightMode(false);
    }
    setIsWalking(false);
    setRemainingMeters(0);
    setZoom(0.55);
    setPan({ x: 0, y: 0 });
    setDiceResults({});
    const validEncs = res.encounters.filter(
      (e) => !getEncounterExclusionReason(e, playerPreset, partyCompanionIds, mapKey).excluded,
    );
    const actStart = resolveActStartPoint(res.map, playerPreset, prevMapKey);
    const campfire = mapKey === 'CAMP_Main_A' ? validEncs.find((e) => e.encounter_id === 'enc_camp_campfire') : null;
    const curatedEncs = validEncs.filter((e) => e.is_curated === 1);
    const nearestToStart =
      actStart && curatedEncs.length > 0
        ? curatedEncs.reduce((best, cur) =>
            Math.hypot(cur.world_x - actStart.x, cur.world_z - actStart.z) <
            Math.hypot(best.world_x - actStart.x, best.world_z - actStart.z)
              ? cur
              : best,
          )
        : null;
    const first = campfire || nearestToStart || curatedEncs[0] || validEncs[0] || null;
    setSelectedEnc(first);
    if (restorePos) {
      setAvatarPos(restorePos);
      setTrail([{ x: restorePos.x, z: restorePos.z, label: 'Quay lại từ Trại' }]);
      setWalkRequest({
        id: Date.now(),
        destWx: restorePos.x,
        destWz: restorePos.z,
        purpose: 'move',
        label: 'Quay lại từ Trại',
        instant: true,
      });
    } else if (actStart) {
      setAvatarPos({ x: actStart.x, z: actStart.z });
      setTrail([{ x: actStart.x, z: actStart.z, label: `🚩 ${actStart.label_vi}` }]);
      setWalkRequest({
        id: Date.now(),
        destWx: actStart.x,
        destWz: actStart.z,
        purpose: 'move',
        label: actStart.label_vi,
        instant: true,
      });
    } else if (first) {
      const startPos = getCloseStandPos(res.map, first.world_x, first.world_z);
      setAvatarPos(startPos);
      setTrail([{ x: first.world_x, z: first.world_z, label: first.title_vi }]);
      setWalkRequest({
        id: Date.now(),
        destWx: startPos.x,
        destWz: startPos.z,
        purpose: 'move',
        label: first.title_vi,
        instant: true,
      });
    } else {
      setAvatarPos(null);
      setTrail([]);
    }
  };

  const handleReturnToActStart = () => {
    if (!activeMap) return;
    const sp = resolveActStartPoint(activeMap, playerPreset, null);
    if (!sp) return;
    setDialogSession(null);
    setAvatarPos({ x: sp.x, z: sp.z });
    setTrail((prev) => [...prev.slice(-11), { x: sp.x, z: sp.z, label: `🚩 ${sp.label_vi}` }]);
    setWalkRequest({
      id: Date.now(),
      destWx: sp.x,
      destWz: sp.z,
      purpose: 'move',
      label: sp.label_vi,
      instant: true,
    });
    const validCurated = activeWorldEncounters.filter((e) => e.is_curated === 1);
    if (validCurated.length > 0) {
      const closest = validCurated.reduce((best, cur) =>
        Math.hypot(cur.world_x - sp.x, cur.world_z - sp.z) < Math.hypot(best.world_x - sp.x, best.world_z - sp.z)
          ? cur
          : best,
      );
      setSelectedEnc(closest);
    }
  };

  const handleEnterCamp = () => {
    if (activeMap && activeMap.map_key !== 'CAMP_Main_A') {
      setCampReturn({ mapKey: activeMap.map_key, pos: avatarPos });
      // Auto-pick thematic Story Night when arriving from Act 2 / Act 3 / Dark Urge
      if (playerPreset.id === 'dark_urge' && activeMap.act.startsWith('Act 1') && campNightIdx === 0) {
        const durgeIdx = campNights.findIndex((n) => n.night_id === 'night_07_dark_urge_alfira');
        if (durgeIdx >= 0) setCampNightIdx(durgeIdx);
      } else if (activeMap.map_key === 'SCL_Main_A' && campNightIdx < 7) {
        setCampNightIdx(7);
      } else if (activeMap.map_key === 'CTY_Main_A' && campNightIdx < 9) {
        setCampNightIdx(9);
      }
    }
    setCampNightMode(false);
    loadMap('CAMP_Main_A');
  };

  const handleLeaveCamp = () => {
    setCampNightMode(false);
    setShowSleepModal(false);
    if (campReturn) {
      const ret = campReturn;
      loadMap(ret.mapKey, ret.pos);
    } else {
      loadMap('WLD_Main_A');
    }
  };

  const triggerLongRestAtCampfire = () => {
    if (!activeMap || activeMap.map_key !== 'CAMP_Main_A') return;
    setDialogSession(null);
    const fireEnc = encounters.find((e) => e.encounter_id === 'enc_camp_campfire');
    if (!fireEnc) {
      setCampNightMode(true);
      setShowSleepModal(true);
      return;
    }
    setSelectedEnc(fireEnc);
    setSelectedBook(null);
    const stand = getCloseStandPos(activeMap, fireEnc.world_x, fireEnc.world_z);
    const alreadyClose =
      avatarPos && Math.hypot(avatarPos.x - stand.x, avatarPos.z - stand.z) < 4.5;
    if (viewDim === '2d' || alreadyClose) {
      setAvatarPos(stand);
      setCampNightMode(true);
      setShowSleepModal(true);
      return;
    }
    setWalkRequest({
      id: Date.now(),
      destWx: stand.x,
      destWz: stand.z,
      purpose: 'npc',
      label: 'Đống lửa Trại (Nghỉ dài)',
      enc: fireEnc,
    });
  };

  const handleWakeUpNextMorning = () => {
    setDialogSession(null);
    setShowSleepModal(false);
    setCampNightMode(false);
    if (campNights.length > 0) {
      setCampNightIdx((idx) => (idx + 1) % campNights.length);
    }
    setPickupToast('☀️ Bình minh mới tại trại — Các đồng đội có phản ứng mới (!)');
    setTimeout(() => setPickupToast(''), 3400);
  };

  const collectAndOpenBook = (bk: MapBook) => {
    const wasNew = !collectedBookIds.has(bk.book_id);
    if (wasNew) {
      const next = new Set(collectedBookIds);
      next.add(bk.book_id);
      setCollectedBookIds(next);
      saveCollectedSet(next);
      setPickupToast(`📖 Đã nhặt vào Túi Sách: "${bk.title_vi100}"`);
      setTimeout(() => setPickupToast(''), 3200);
    }
    setSelectedBook(bk);
    setReadingBook(bk);
  };

  // Issue ground-road A* walk to free ground, NPC, or Book
  const walkToGround = (wx: number, wz: number) => {
    setAvatarPos({ x: wx, z: wz });
    setWalkRequest({
      id: Date.now(),
      destWx: wx,
      destWz: wz,
      purpose: 'move',
      label: 'Điểm đánh dấu trên đường',
      instant: viewDim === '2d',
    });
  };

  const walkToEncounter = (enc: MapEncounter, openDialogOnArrive: boolean, customDlg?: string, customNode?: string) => {
    setSelectedEnc(enc);
    setSelectedBook(null);
    setDiceResults({});
    setShowOrigEn(false);
    setCtxErr('');
    if (!activeMap) return;

    // Interacting directly with the Central Campfire & Bedrolls triggers the Long-Rest Bedtime Event Flow!
    if (openDialogOnArrive && !customDlg && enc.encounter_id === 'enc_camp_campfire') {
      triggerLongRestAtCampfire();
      return;
    }

    // If in Camp Evening phase and companion has an active "!" story beat tonight, default double-click to tonight's story reaction!
    const eveningBeat =
      !customDlg && isInCamp && !campNightMode
        ? currentCampNight?.evening_reactions.find((r) => r.encounter_id === enc.encounter_id)
        : undefined;
    const effectiveDlg = customDlg || eveningBeat?.dialog_uuid;

    const stand = getCloseStandPos(activeMap, enc.world_x, enc.world_z);
    const alreadyClose =
      avatarPos &&
      Math.hypot(avatarPos.x - stand.x, avatarPos.z - stand.z) <
        Math.max(4.5, (activeMap.world_max_x - activeMap.world_min_x) * 0.025);

    if (viewDim === '2d' || alreadyClose) {
      setAvatarPos(stand);
      setTrail((prev) =>
        prev.length > 0 && prev[prev.length - 1].label === enc.title_vi
          ? prev
          : [...prev.slice(-11), { x: enc.world_x, z: enc.world_z, label: enc.title_vi }],
      );
      if (openDialogOnArrive) {
        const dlg = effectiveDlg || enc.primary_dialog_uuid || enc.approaches[0]?.dialog_uuid;
        if (dlg) {
          setShowSleepModal(false);
          setDialogSession({ dialogUuid: dlg, nodeUuid: customNode || (effectiveDlg ? undefined : enc.approaches[0]?.entry_node_uuid) });
        }
      }
      return;
    }

    setWalkRequest({
      id: Date.now(),
      destWx: stand.x,
      destWz: stand.z,
      purpose: openDialogOnArrive ? 'npc' : 'move',
      label: enc.title_vi,
      enc: openDialogOnArrive
        ? {
            ...enc,
            primary_dialog_uuid: effectiveDlg || enc.primary_dialog_uuid,
            approaches: customNode
              ? [{ ...(enc.approaches[0] || ({} as any)), entry_node_uuid: customNode }, ...enc.approaches.slice(1)]
              : effectiveDlg
                ? []
                : enc.approaches,
          }
        : enc,
    });
  };

  const walkToAndPickupBook = (bk: MapBook, openImmediately: boolean) => {
    setSelectedBook(bk);
    if (!activeMap) return;

    const stand = getCloseStandPos(activeMap, bk.world_x, bk.world_z);
    const alreadyClose =
      avatarPos &&
      Math.hypot(avatarPos.x - stand.x, avatarPos.z - stand.z) <
        Math.max(4.5, (activeMap.world_max_x - activeMap.world_min_x) * 0.025);

    if (openImmediately || viewDim === '2d' || alreadyClose) {
      setAvatarPos(stand);
      setTrail((prev) => [...prev.slice(-11), { x: bk.world_x, z: bk.world_z, label: `📖 ${bk.title_vi100}` }]);
      collectAndOpenBook(bk);
      return;
    }

    // Walk naturally along ground roads to reach & pick up the book!
    setWalkRequest({
      id: Date.now(),
      destWx: stand.x,
      destWz: stand.z,
      purpose: 'book',
      label: `📖 ${bk.title_vi100}`,
      book: bk,
    });
  };

  const handleWalkArrived = (req: WalkRequest, finalWx: number, finalWz: number) => {
    setAvatarPos({ x: finalWx, z: finalWz });
    if (req.label) {
      setTrail((prev) =>
        prev.length > 0 && prev[prev.length - 1].label === req.label
          ? prev
          : [...prev.slice(-11), { x: finalWx, z: finalWz, label: req.label }],
      );
    }
    if (req.purpose === 'book' && req.book) {
      collectAndOpenBook(req.book);
    } else if (req.purpose === 'npc' && req.enc) {
      if (req.enc.encounter_id === 'enc_camp_campfire') {
        setCampNightMode(true);
        setShowSleepModal(true);
        return;
      }
      const dlg = req.enc.primary_dialog_uuid || req.enc.approaches[0]?.dialog_uuid;
      if (dlg) {
        setShowSleepModal(false);
        setDialogSession({ dialogUuid: dlg, nodeUuid: req.enc.approaches[0]?.entry_node_uuid });
      }
    }
  };

  const project2D = (wx: number, wz: number) => {
    if (!activeMap) return { px: CANVAS_W / 2, py: CANVAS_H / 2 };
    const u = (wx - activeMap.world_min_x) / Math.max(1, activeMap.world_max_x - activeMap.world_min_x);
    const v = 1 - (wz - activeMap.world_min_z) / Math.max(1, activeMap.world_max_z - activeMap.world_min_z);
    return {
      px: Math.max(30, Math.min(CANVAS_W - 30, u * CANVAS_W)),
      py: Math.max(30, Math.min(CANVAS_H - 30, v * CANVAS_H)),
    };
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
          prev.map((e) => (e.encounter_id === selectedEnc.encounter_id ? { ...e, summary_vi: res.synopsis_vi } : e)),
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

  const open3dApproachRoll = (approachId: string, label: string, checkLabel: string, dc: number) => {
    setDice3dCtx({
      title: label,
      subtitle: checkLabel,
      dc,
      bonus,
      mode: rollMode,
      rollFn: (d, b, m) => api.simulateDice(d, b, m),
      onClose: () => setDice3dCtx(null),
      onComplete: (res) => {
        setDiceResults((prev) => ({ ...prev, [approachId]: res }));
        setDice3dCtx(null);
      },
    });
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

  const worldExclusionAnalysis = useMemo(() => {
    const mapKey = activeMap?.map_key || '';
    const allowed: MapEncounter[] = [];
    let selfCount = 0;
    let inPartyPinCount = 0;
    const inPartyNames: string[] = [];
    for (const e of encounters) {
      const ex = getEncounterExclusionReason(e, playerPreset, partyCompanionIds, mapKey);
      if (!ex.excluded) {
        allowed.push(e);
      } else if (ex.reason === 'self_origin') {
        selfCount++;
      } else if (ex.reason === 'in_party') {
        inPartyPinCount++;
        if (ex.companionNameVi && !inPartyNames.includes(ex.companionNameVi)) {
          inPartyNames.push(ex.companionNameVi);
        }
      }
    }
    return { allowed, selfCount, inPartyPinCount, inPartyNames };
  }, [encounters, playerPreset, partyCompanionIds, activeMap?.map_key]);

  const activeWorldEncounters = worldExclusionAnalysis.allowed;
  const excludedSelfEncountersCount = worldExclusionAnalysis.selfCount;
  const excludedInPartyPinCount = worldExclusionAnalysis.inPartyPinCount;
  const excludedInPartyNames = worldExclusionAnalysis.inPartyNames;

  const visibleEncounters = useMemo(
    () => activeWorldEncounters.filter((e) => showAutoNpcs || e.is_curated === 1),
    [activeWorldEncounters, showAutoNpcs],
  );

  // Zoom-aware 2D Map Pin Clustering (mirrors 3D ×2 / ×3 / ×4 clustering in 2D mode!)
  const clusters2D = useMemo(() => {
    if (!activeMap || viewDim !== '2d') return [];
    const { stageW } = computeMapStageDimensions(activeMap);
    const radiusStage2D = Math.max(1.4, (46 / Math.max(0.45, zoom)) * (stageW / CANVAS_W));
    return buildMapPinClusters({
      map: activeMap,
      encounters: visibleEncounters,
      books,
      showBooks: showBooksOnMap,
      radiusStage: radiusStage2D,
      zWeight: 1.0,
    });
  }, [activeMap, viewDim, zoom, visibleEncounters, books, showBooksOnMap]);

  const activeOpenCluster2D = useMemo(() => {
    if (!openCluster2D || viewDim !== '2d' || dialogSession || readingBook) return null;
    const exact = clusters2D.find((c) => c.clusterId === openCluster2D.clusterId && c.items.length >= 2);
    if (exact) return exact;
    return (
      clusters2D.find(
        (c) => c.items.length >= 2 && c.items.some((it) => `cluster:${it.key}` === openCluster2D.clusterId),
      ) || null
    );
  }, [openCluster2D, clusters2D, viewDim, dialogSession, readingBook]);

  useEffect(() => {
    setOpenCluster2D(null);
  }, [activeMap?.map_key, viewDim, dialogSession, readingBook]);

  const totalPartyHeadcount = 1 + activePartyRosterItems.length;
  const maxAvailableCompanions = useMemo(
    () => COMPANION_ROSTER.filter((c) => c.id !== playerPreset.id).length,
    [playerPreset.id],
  );
  const isStandard4Party = activePartyRosterItems.length === 3;
  const isAllCompanionsParty = activePartyRosterItems.length >= maxAvailableCompanions;
  const isSoloParty = activePartyRosterItems.length === 0;

  // Active evening "!" companion markers on the 3D Camp map (excluding player's own Origin clone)
  const campExclamationMap = useMemo(() => {
    const m = new Map<string, CampEveningReaction>();
    if (!isInCamp || !currentCampNight) return m;
    const validIds = new Set(visibleEncounters.map((e) => e.encounter_id));
    for (const r of currentCampNight.evening_reactions) {
      if (validIds.has(r.encounter_id)) {
        m.set(r.encounter_id, r);
      }
    }
    return m;
  }, [isInCamp, currentCampNight, visibleEncounters]);

  const campExclamationIds = useMemo(() => new Set(campExclamationMap.keys()), [campExclamationMap]);

  // If player switches Origin OR adds a companion into Active Party while currently selecting/talking to their unrecruited world pin
  // (e.g. checking Lae'zel into Đội ngũ while viewing "Lae'zel bị nhốt trong lồng gỗ"), auto-close and move selection cleanly!
  useEffect(() => {
    if (
      selectedEnc &&
      getEncounterExclusionReason(selectedEnc, playerPreset, partyCompanionIds, activeMap?.map_key || '').excluded
    ) {
      setDialogSession(null);
      const fallback = activeWorldEncounters.find((e) => e.is_curated === 1) || activeWorldEncounters[0] || null;
      setSelectedEnc(fallback);
    }
  }, [playerPreset, partyCompanionIds, activeMap?.map_key, selectedEnc, activeWorldEncounters]);

  const collectedBooksInRegion = useMemo(
    () => books.filter((b) => collectedBookIds.has(b.book_id)),
    [books, collectedBookIds],
  );

  const handleUploadBg = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !activeMap) return;
    const res = await api.uploadMapBg(activeMap.map_key, file);
    setActiveMap((prev) => (prev ? { ...prev, image_url: `${res.image_url}?t=${Date.now()}` } : null));
  };

  const avatarScreen2D = avatarPos ? project2D(avatarPos.x, avatarPos.z) : null;
  const activeStartCoord = useMemo(
    () => (activeMap ? resolveActStartPoint(activeMap, playerPreset, null) : null),
    [activeMap, playerPreset],
  );
  const startScreen2D = activeStartCoord ? project2D(activeStartCoord.x, activeStartCoord.z) : null;
  const selectedEncCombatSummary = useMemo(
    () => (selectedEnc ? summarizeEncounterCombatPhases(selectedEnc.approaches) : null),
    [selectedEnc],
  );

  useEffect(() => {
    if (!showPlayerModal && !showPartyModal) return;
    const syncPos = () => {
      if (showPlayerModal) {
        setPopoverCoords(computeClampedPopoverPos(playerBtnRef.current, 328));
      } else if (showPartyModal) {
        setPopoverCoords(computeClampedPopoverPos(partyBtnRef.current, 412));
      }
    };
    syncPos();
    window.addEventListener('resize', syncPos);
    return () => window.removeEventListener('resize', syncPos);
  }, [showPlayerModal, showPartyModal, showLeftPanel, showRightPanel]);

  return (
    <div className="flex h-[calc(100vh-56px)] w-full overflow-hidden bg-[#0E0B14]">
      {/* LEFT: Collapsible Act Map Selector + NPCs / In-World Books / Collected Satchel */}
      {showLeftPanel && (
        <aside className="relative z-10 w-[305px] xl:w-[335px] shrink-0 flex flex-col border-r border-[#2E2738] bg-[#141219] overflow-hidden">
          <div className="border-b border-[#2E2738] p-3 space-y-2">
            <div className="flex items-center justify-between gap-1.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
                <Compass className="h-4 w-4 shrink-0" /> Bản đồ từng Chương (BG3)
              </div>
              <button
                type="button"
                onClick={() => setShowLeftPanel(false)}
                title="Ẩn thanh hông bên trái (Phím tắt: [)"
                className="inline-flex items-center gap-1 rounded-md border border-[#382F47] bg-[#1C1726] px-1.5 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-[#D4AF6A] hover:text-[#FFE4A8]"
              >
                <PanelLeftClose className="h-3 w-3" /> Ẩn
              </button>
            </div>
          <div className="space-y-1 max-h-48 overflow-y-auto pr-0.5">
            {maps.map((m) => {
              const isCampRow = m.map_key === 'CAMP_Main_A';
              const isActiveRow = activeMap?.map_key === m.map_key;
              return (
                <button
                  key={m.map_key}
                  onClick={() => (isCampRow ? handleEnterCamp() : loadMap(m.map_key))}
                  className={`w-full rounded-lg border px-2.5 py-1.5 text-left text-xs transition ${
                    isActiveRow
                      ? isCampRow
                        ? 'border-amber-400 bg-[#2C1F14] text-[#FFE8B8]'
                        : 'border-[#D4AF6A] bg-[#262033] text-[#FFE4A8]'
                      : isCampRow
                        ? 'border-amber-500/40 bg-[#1F1712] text-[#F5D7A1] hover:border-amber-400'
                        : 'border-[#2D2638] bg-[#191620] text-[#D2C7B3] hover:border-[#6F5A34]'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold inline-flex items-center gap-1">
                      {isCampRow && <Flame className="h-3.5 w-3.5 text-amber-400" />}
                      {isCampRow ? '🏕️ Trại Dã Ngoại & Nghỉ Dài' : `${m.act} • ${m.map_key}`}
                    </span>
                    <span className="text-[10px] text-[#9E9482]">
                      {isActiveRow ? activeWorldEncounters.length : m.encounter_count} NPC • {m.book_count ?? 0} sách
                    </span>
                  </div>
                  <div className="mt-0.5 text-[11px] opacity-85 line-clamp-1">{m.display_name_vi}</div>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px] text-[#BFB4A0]">
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={showBooksOnMap}
                onChange={(e) => setShowBooksOnMap(e.target.checked)}
                className="accent-[#D4AF6A]"
              />
              Hiện Sách trên bản đồ ({books.length})
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={showAutoNpcs}
                onChange={(e) => setShowAutoNpcs(e.target.checked)}
                className="accent-[#D4AF6A]"
              />
              NPC phụ ({activeWorldEncounters.filter((e) => !e.is_curated).length})
            </label>
          </div>
          {excludedSelfEncountersCount > 0 && (
            <div className="rounded-lg border border-amber-400/35 bg-[#231B14] px-2.5 py-1 text-[10px] text-amber-200">
              Đang nhập vai <strong>{playerPreset.shortVi}</strong> — đã ẩn {excludedSelfEncountersCount} điểm chạm trán {playerPreset.shortVi} trên bản đồ theo đúng logic game.
            </div>
          )}
          {excludedInPartyPinCount > 0 && (
            <div className="rounded-lg border border-emerald-400/35 bg-[#12211C] px-2.5 py-1 text-[10px] leading-snug text-emerald-200">
              Đã có <strong>{excludedInPartyNames.join(', ')}</strong> trong Đội ngũ — tự ẩn{' '}
              <strong>{excludedInPartyPinCount}</strong> cảnh bị nhốt / thu phục ban đầu trên bản đồ (bỏ tích trong{' '}
              <strong>Đội</strong> để gặp lại).
            </div>
          )}
        </div>

        {/* Switch between NPCs, Books on Map, and Picked-Up Book Satchel */}
        <div className="grid grid-cols-3 border-b border-[#2E2738] bg-[#100D15] p-1 text-[11px] font-bold">
          <button
            onClick={() => setLeftTab('npcs')}
            className={`rounded-md py-1.5 transition ${
              leftTab === 'npcs' ? 'bg-[#282036] text-[#FFE4A8]' : 'text-[#9E9482] hover:text-[#EFE4CF]'
            }`}
          >
            NPC ({visibleEncounters.length})
          </button>
          <button
            onClick={() => setLeftTab('books')}
            className={`inline-flex items-center justify-center gap-1 rounded-md py-1.5 transition ${
              leftTab === 'books' ? 'bg-[#282036] text-[#FFE4A8]' : 'text-[#9E9482] hover:text-[#EFE4CF]'
            }`}
          >
            <BookOpen className="h-3 w-3" /> Sách ({books.length})
          </button>
          <button
            onClick={() => setLeftTab('satchel')}
            className={`inline-flex items-center justify-center gap-1 rounded-md py-1.5 transition ${
              leftTab === 'satchel' ? 'bg-[#282036] text-emerald-300' : 'text-[#9E9482] hover:text-[#EFE4CF]'
            }`}
          >
            <Backpack className="h-3 w-3" /> Đã nhặt ({collectedBooksInRegion.length})
          </button>
        </div>

        {/* List Content */}
        <div className="flex-1 overflow-y-auto p-3 space-y-1.5">
          {leftTab === 'npcs' &&
            visibleEncounters.map((enc) => {
              const st = PIN_STYLE[enc.encounter_type] || PIN_STYLE.npc;
              const active = selectedEnc?.encounter_id === enc.encounter_id && !selectedBook;
              const storyBeat = campExclamationMap.get(enc.encounter_id);
              const combatSum = summarizeEncounterCombatPhases(enc.approaches);
              return (
                <div
                  key={enc.encounter_id}
                  onClick={() => {
                    setDialogSession(null);
                    walkToEncounter(enc, false);
                  }}
                  onDoubleClick={() => walkToEncounter(enc, true)}
                  className={`flex w-full cursor-pointer items-center gap-2 rounded-lg border px-2 py-1.5 text-left text-xs transition ${
                    active
                      ? 'border-[#D4AF6A] bg-[#282136]'
                      : storyBeat
                        ? 'border-amber-400/55 bg-[#231B15] hover:bg-[#2C221A]'
                        : 'border-[#262030] bg-[#17141E] hover:bg-[#201B29]'
                  }`}
                >
                  <div className="relative shrink-0">
                    {enc.portrait_url ? (
                      <img
                        src={enc.portrait_url}
                        alt={enc.title_vi}
                        className="h-7 w-7 rounded-full object-cover border border-[#D4AF6A]/50"
                      />
                    ) : (
                      <span>{st.emoji}</span>
                    )}
                    {storyBeat && (
                      <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amber-400 text-[10px] font-black text-[#181006] shadow">
                        !
                      </span>
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-[#EFE4CF]">{enc.title_vi}</div>
                    <div className="flex items-center gap-1.5 truncate text-[10px] text-[#8E8473]">
                      {storyBeat ? (
                        <span className="font-semibold text-amber-300">! {storyBeat.title_vi}</span>
                      ) : (
                        <>
                          <span>{enc.progress_pct}%</span>
                          <span>•</span>
                          <span className="truncate text-[#C7BBA6]">{combatSum.badgeVi}</span>
                        </>
                      )}
                    </div>
                  </div>
                  {enc.primary_dialog_uuid && (active || storyBeat) && (
                    <button
                      onClick={(ev) => {
                        ev.stopPropagation();
                        walkToEncounter(enc, true);
                      }}
                      className="shrink-0 rounded-md bg-[#D4AF6A] px-2 py-1 text-[10px] font-extrabold text-[#141018] hover:bg-[#E7C683]"
                    >
                      {enc.encounter_id === 'enc_camp_campfire' ? 'Ngủ' : 'Thoại'}
                    </button>
                  )}
                </div>
              );
            })}

          {leftTab === 'books' &&
            books.map((bk) => {
              const isPicked = collectedBookIds.has(bk.book_id);
              const active = selectedBook?.book_id === bk.book_id;
              return (
                <div
                  key={bk.book_id}
                  onClick={() => walkToAndPickupBook(bk, false)}
                  onDoubleClick={() => walkToAndPickupBook(bk, true)}
                  className={`flex w-full cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1.5 text-left text-xs transition ${
                    active
                      ? 'border-amber-400 bg-[#2A2016]'
                      : isPicked
                        ? 'border-emerald-500/35 bg-[#131F1B] hover:bg-[#192A24]'
                        : 'border-[#2A2336] bg-[#17141E] hover:bg-[#221D2D]'
                  }`}
                >
                  <BookOpen className={`h-4 w-4 shrink-0 ${isPicked ? 'text-emerald-300' : 'text-amber-300'}`} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-[#FFF2D9]">{bk.title_vi100}</div>
                    <div className="text-[10px] text-[#9E9482]">
                      {isPicked ? '✓ Đã nhặt • ' : 'Nhấn để đi bộ tới nhặt • '}({bk.world_x.toFixed(0)}, {bk.world_z.toFixed(0)})
                    </div>
                  </div>
                  <button
                    onClick={(ev) => {
                      ev.stopPropagation();
                      walkToAndPickupBook(bk, true);
                    }}
                    className="shrink-0 rounded bg-[#2F253E] px-2 py-0.5 text-[10px] font-bold text-[#F0D08A] hover:bg-[#D4AF6A] hover:text-[#141018]"
                  >
                    Đọc
                  </button>
                </div>
              );
            })}

          {leftTab === 'satchel' &&
            (collectedBooksInRegion.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#362E45] p-4 text-center text-xs text-[#9E9482]">
                Chưa nhặt cuốn sách nào ở Chương này. Hãy nhấn vào biểu tượng <strong>📖 Sách</strong> phát sáng trên bản đồ 3D để đi bộ tới nhặt &amp; đọc!
              </div>
            ) : (
              collectedBooksInRegion.map((bk) => (
                <div
                  key={bk.book_id}
                  onClick={() => setReadingBook(bk)}
                  className="flex w-full cursor-pointer items-center gap-2 rounded-lg border border-emerald-500/40 bg-[#12211C] px-2.5 py-2 text-left text-xs hover:border-emerald-300"
                >
                  <Check className="h-4 w-4 shrink-0 text-emerald-300" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-semibold text-emerald-100">{bk.title_vi100}</div>
                    <div className="truncate text-[10px] text-emerald-300/75">{bk.title_en}</div>
                  </div>
                  <span className="rounded bg-emerald-900/80 px-2 py-0.5 text-[10px] font-bold text-emerald-100">
                    Mở đọc
                  </span>
                </div>
              ))
            ))}
        </div>

        {/* Compact Journey Log */}
        <div className="border-t border-[#2E2738] bg-[#110E16] p-2.5">
          <div className="flex items-center gap-1 text-[11px] font-semibold text-[#F0D08A]">
            <Footprints className="h-3.5 w-3.5" /> Hành trình đường bộ ({trail.length})
          </div>
          <div className="mt-1 flex flex-wrap gap-1 max-h-14 overflow-y-auto text-[10px]">
            {trail.map((pt, i) => (
              <span key={i} className="rounded bg-[#221D2B] px-1.5 py-0.5 text-[#D5CAB6]">
                {i + 1}. {pt.label.slice(0, 22)}
              </span>
            ))}
          </div>
        </div>
        </aside>
      )}

      {/* CENTER: Docked Top HUD Bar (z-40, never clipped!) + Isolated 3D/2D Map Viewport (z-0) */}
      <main className="relative z-20 flex-1 min-w-0 flex flex-col bg-[#0E0B14] select-none">
        {/* DOCKED TOP HUD CONTROL BAR — Sits cleanly above the map canvas, zero collision, zero pin bleed-through! */}
        {!dialogSession && (
          <div className="relative z-40 shrink-0 flex flex-wrap items-center justify-between gap-1.5 border-b border-[#2E2738] bg-[#14111C] px-2.5 py-1.5">
            {/* Left Group: Left Sidebar Toggle + 3D/2D Mode + Speed & Camera Controls */}
            <div className="flex flex-wrap items-center gap-1">
              <button
                type="button"
                onClick={() => setShowLeftPanel((v) => !v)}
                title={showLeftPanel ? 'Ẩn thanh hông bên trái (Phím tắt: [)' : 'Hiện thanh hông bên trái — Bản đồ & NPC (Phím tắt: [)'}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-bold transition ${
                  showLeftPanel
                    ? 'border-[#382F47] bg-[#1A1625] text-[#CFC4B0] hover:border-[#D4AF6A]'
                    : 'border-[#D4AF6A]/70 bg-[#261E35] text-[#FFE4A8]'
                }`}
              >
                {showLeftPanel ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
                {!showLeftPanel && <span>Bản đồ &amp; NPC</span>}
              </button>

              <div className="inline-flex items-center rounded-lg border border-[#382F47] bg-[#0F0C15] p-0.5">
                <button
                  onClick={() => setViewDim('3d')}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-bold transition ${
                    viewDim === '3d' ? 'bg-[#D4AF6A] text-[#141018]' : 'text-[#CFC4B0] hover:text-[#FFE4A8]'
                  }`}
                >
                  <Box className="h-3.5 w-3.5" /> 3D
                </button>
                <button
                  onClick={() => setViewDim('2d')}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-bold transition ${
                    viewDim === '2d' ? 'bg-[#D4AF6A] text-[#141018]' : 'text-[#CFC4B0] hover:text-[#FFE4A8]'
                  }`}
                >
                  <MapIcon className="h-3.5 w-3.5" /> 2D
                </button>
              </div>

              {viewDim === '3d' ? (
                <>
                  <button
                    onClick={() => setWalkSpeedMult((s) => (s === 1 ? 2 : 1))}
                    className={`rounded-lg border px-2 py-1 text-[11px] font-semibold transition ${
                      walkSpeedMult === 1
                        ? 'border-emerald-400/50 bg-emerald-950/60 text-emerald-200'
                        : 'border-amber-400/60 bg-amber-950/60 text-amber-200'
                    }`}
                    title="Chuyển tốc độ đi bộ thực tế (1×) hoặc chạy nhanh (2×) dọc theo đường bộ"
                  >
                    {walkSpeedMult === 1 ? '🚶 1×' : '🏃 2×'}
                  </button>
                  <button
                    onClick={() => setCameraPresetTick((p) => ({ kind: 'rotateL', n: p.n + 1 }))}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] p-1 text-[#CFC4B0] hover:border-[#D4AF6A]/60 hover:text-[#F0D08A]"
                    title="Xoay trái 45°"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => setCameraPresetTick((p) => ({ kind: 'rotateR', n: p.n + 1 }))}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] p-1 text-[#CFC4B0] hover:border-[#D4AF6A]/60 hover:text-[#F0D08A]"
                    title="Xoay phải 45°"
                  >
                    <RotateCw className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => setCameraPresetTick((p) => ({ kind: 'top', n: p.n + 1 }))}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] px-2 py-1 text-[11px] text-[#CFC4B0] hover:border-[#D4AF6A]/60"
                  >
                    Trên cao
                  </button>
                  <button
                    onClick={() => setCameraPresetTick((p) => ({ kind: 'reset', n: p.n + 1 }))}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] px-2 py-1 text-[11px] font-semibold text-[#F0D08A] hover:border-[#D4AF6A]/60"
                  >
                    Góc 3D
                  </button>
                  {activeStartCoord && (
                    <button
                      type="button"
                      onClick={handleReturnToActStart}
                      title={`Đưa nhân vật về đúng điểm khởi đầu chuẩn trong game: ${activeStartCoord.label_vi}`}
                      className="inline-flex items-center gap-1 rounded-lg border border-teal-400/50 bg-teal-950/60 px-2 py-1 text-[11px] font-bold text-teal-200 hover:border-teal-300"
                    >
                      <Flag className="h-3 w-3 text-teal-300" /> Điểm đầu
                    </button>
                  )}
                </>
              ) : (
                <>
                  <button
                    onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] p-1 hover:border-[#D4AF6A]/60"
                  >
                    <ZoomIn className="h-3.5 w-3.5 text-[#F0D08A]" />
                  </button>
                  <span className="w-10 text-center font-mono text-[11px] text-[#F3EAD8]">{Math.round(zoom * 100)}%</span>
                  <button
                    onClick={() => setZoom((z) => Math.max(0.45, +(z - 0.25).toFixed(2)))}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] p-1 hover:border-[#D4AF6A]/60"
                  >
                    <ZoomOut className="h-3.5 w-3.5 text-[#F0D08A]" />
                  </button>
                  <button
                    onClick={() => {
                      setZoom(0.55);
                      setPan({ x: 0, y: 0 });
                    }}
                    className="rounded-lg border border-[#2E273D] bg-[#1A1625] p-1 hover:border-[#D4AF6A]/60"
                  >
                    <Maximize2 className="h-3.5 w-3.5 text-[#F0D08A]" />
                  </button>
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#3E354E] bg-[#211C2A] px-2 py-1 text-[11px] text-[#E3D8C3] hover:border-[#D4AF6A]">
                    <Upload className="h-3 w-3" /> Ảnh nền
                    <input type="file" accept="image/*" onChange={handleUploadBg} className="hidden" />
                  </label>
                </>
              )}
            </div>

            {/* Right Group: Player Character & Gender + Active Party Companions + 30s Banter + Voice + Book Satchel + Sidebar Toggles */}
            <div className="flex flex-wrap items-center gap-1.5">
              <div className="relative flex items-center gap-1 rounded-lg border border-[#D4AF6A]/60 bg-[#1A1526] px-1.5 py-0.5">
                <button
                  ref={playerBtnRef}
                  type="button"
                  onClick={() => {
                    setShowPartyModal(false);
                    setPopoverCoords(computeClampedPopoverPos(playerBtnRef.current, 328));
                    setShowPlayerModal((v) => !v);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-[11px] font-bold text-[#FFE4A8] hover:bg-[#2A213B] transition"
                  title="Chọn mẫu nhân vật người chơi (Tav / Dark Urge / 6 Đồng đội gốc) và Giới tính"
                >
                  {playerPreset.portraitUrl ? (
                    <img
                      src={playerPreset.portraitUrl}
                      alt={playerPreset.shortVi}
                      className="h-4 w-4 rounded-full object-cover border border-[#D4AF6A]"
                    />
                  ) : (
                    <UserCheck className="h-3.5 w-3.5 text-[#D4AF6A]" />
                  )}
                  <span>{playerPreset.shortVi}</span>
                  <ChevronDown className="h-3 w-3 text-[#CFC4B0]" />
                </button>

                <span className="h-3.5 w-px bg-[#382F47]" />

                {playerPreset.lockedGender ? (
                  <span
                    className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10.5px] font-semibold text-[#DFD3BE]"
                    title={`Nhân vật gốc ${playerPreset.shortVi} có giới tính cố định trong Baldur's Gate 3`}
                  >
                    <Lock className="h-2.5 w-2.5 text-[#D4AF6A]" />
                    {getGenderSymbol(playerGender)}
                  </span>
                ) : (
                  <div className="inline-flex items-center gap-0.5" title="Đổi nhanh giới tính người chơi (Nam / Nữ / Trung tính)">
                    {GENDER_OPTIONS.map((g) => (
                      <button
                        key={g.code}
                        type="button"
                        onClick={() => updatePlayerIdentity({ presetId: playerPreset.id, gender: g.code })}
                        title={g.labelVi}
                        className={`rounded px-1.5 py-0.5 text-[11px] font-extrabold transition ${
                          playerGender === g.code
                            ? 'bg-[#D4AF6A] text-[#141018]'
                            : 'text-[#BFB4A0] hover:bg-[#2A213B] hover:text-[#FFE4A8]'
                        }`}
                      >
                        {g.symbol}
                      </button>
                    ))}
                  </div>
                )}

                {/* Click-outside backdrop + Viewport-Clamped Fixed Popover (z-70 -> NEVER clipped on left or right!) */}
                {showPlayerModal && (
                  <>
                    <div
                      className="fixed inset-0 z-[65]"
                      onClick={() => setShowPlayerModal(false)}
                    />
                    <div
                      style={{ top: popoverCoords.top, left: popoverCoords.left }}
                      className="fixed w-[328px] max-w-[calc(100vw-24px)] rounded-2xl border border-[#D4AF6A]/80 bg-[#15111F] p-3 shadow-[0_24px_64px_rgba(0,0,0,0.95)] z-[70] space-y-2.5"
                    >
                      <div className="flex items-center justify-between border-b border-[#2E263D] pb-2">
                        <div>
                          <div className="text-xs font-extrabold text-[#FFE4A8]">Mẫu Nhân Vật &amp; Giới Tính Người Chơi</div>
                          <div className="text-[10px] text-[#9E9482]">
                            Chọn nhân vật gốc sẽ tự ẩn bản sao NPC của chính họ trên bản đồ
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => setShowPlayerModal(false)}
                          className="rounded-lg border border-[#3B324B] px-2 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-[#D4AF6A]"
                        >
                          Đóng
                        </button>
                      </div>

                      <div className="space-y-1">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-[#D4AF6A]">
                          Giới tính xưng hô ({playerPreset.lockedGender ? `Cố định theo ${playerPreset.shortVi}` : 'Tùy chỉnh tự do'})
                        </div>
                        <div className="grid grid-cols-3 gap-1.5">
                          {GENDER_OPTIONS.map((g) => {
                            const lockedOut = Boolean(playerPreset.lockedGender && playerPreset.lockedGender !== g.code);
                            const active = playerGender === g.code;
                            return (
                              <button
                                key={g.code}
                                type="button"
                                disabled={lockedOut}
                                onClick={() => updatePlayerIdentity({ presetId: playerPreset.id, gender: g.code })}
                                className={`rounded-xl border px-2 py-1.5 text-center text-[11px] font-bold transition ${
                                  active
                                    ? 'border-[#D4AF6A] bg-[#D4AF6A] text-[#141018]'
                                    : lockedOut
                                      ? 'border-[#272033] bg-[#110D18] text-[#5C5468] cursor-not-allowed'
                                      : 'border-[#382F4B] bg-[#1C1628] text-[#E6DAC3] hover:border-[#D4AF6A]'
                                }`}
                              >
                                {g.symbol} {g.shortVi}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      <div className="space-y-1">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-[#D4AF6A]">
                          Mẫu nhân vật (8 Origin &amp; Tự tạo chuẩn BG3)
                        </div>
                        <div className="max-h-64 overflow-y-auto space-y-1 pr-0.5">
                          {PLAYER_PRESETS.map((p) => {
                            const isChosen = p.id === playerPreset.id;
                            return (
                              <button
                                key={p.id}
                                type="button"
                                onClick={() => {
                                  handleSelectPreset(p.id);
                                  if (p.isOriginCompanion) setShowPlayerModal(false);
                                }}
                                className={`flex w-full items-center gap-2.5 rounded-xl border px-2.5 py-1.5 text-left transition ${
                                  isChosen
                                    ? 'border-[#D4AF6A] bg-[#282038] text-[#FFF4DC]'
                                    : 'border-[#2A2338] bg-[#181422] text-[#D7CBB7] hover:border-[#6F5A34]'
                                }`}
                              >
                                <div className="h-9 w-9 shrink-0 overflow-hidden rounded-full border border-[#D4AF6A]/65 bg-[#221B30] flex items-center justify-center">
                                  {p.portraitUrl ? (
                                    <img src={p.portraitUrl} alt={p.nameVi} className="h-full w-full object-cover" />
                                  ) : (
                                    <User className="h-4 w-4 text-[#D4AF6A]" />
                                  )}
                                </div>
                                <div className="min-w-0 flex-1">
                                  <div className="flex items-center justify-between gap-1">
                                    <span className="truncate text-xs font-extrabold">{p.nameVi}</span>
                                    {isChosen && (
                                      <span className="rounded bg-[#D4AF6A] px-1.5 py-0.2 text-[9px] font-extrabold text-[#141018]">
                                        Đang chọn
                                      </span>
                                    )}
                                  </div>
                                  <div className="truncate text-[10px] text-[#9E9482]">{p.subtitleVi}</div>
                                </div>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    </div>
                  </>
                )}
              </div>

              {/* ACTIVE PARTY COMPANION ROSTER & ATTITUDE MILESTONE POPOVER */}
              <div className="relative">
                <button
                  ref={partyBtnRef}
                  type="button"
                  onClick={() => {
                    setShowPlayerModal(false);
                    setPopoverCoords(computeClampedPopoverPos(partyBtnRef.current, 412));
                    setShowPartyModal((v) => !v);
                  }}
                  title={`Nhóm hiện tại: ${totalPartyHeadcount} người (Bạn: ${playerPreset.shortVi} + ${activePartyRosterItems.length} đồng đội). Nhấn để chọn đồng đội và chỉnh Mốc thái độ.`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#D4AF6A]/60 bg-[#1A1526] px-2 py-1 text-[11px] font-bold text-[#FFE4A8] hover:bg-[#28203A] transition"
                >
                  <Users className="h-3.5 w-3.5 text-amber-300" />
                  <div className="flex -space-x-1.5">
                    {activePartyRosterItems.slice(0, 3).map((c) => (
                      <img
                        key={c.id}
                        src={c.portraitUrl}
                        alt={c.shortVi}
                        className="h-4 w-4 rounded-full border border-[#D4AF6A] object-cover"
                      />
                    ))}
                  </div>
                  <span>Nhóm ({totalPartyHeadcount})</span>
                  <ChevronDown className="h-3 w-3 text-[#CFC4B0]" />
                </button>

                {showPartyModal && (
                  <>
                    <div className="fixed inset-0 z-[65]" onClick={() => setShowPartyModal(false)} />
                    <div
                      style={{ top: popoverCoords.top, left: popoverCoords.left }}
                      className="fixed w-[412px] max-w-[calc(100vw-24px)] max-h-[calc(100vh-68px)] overflow-y-auto rounded-2xl border border-[#D4AF6A]/80 bg-[#15111F] p-3 shadow-[0_24px_64px_rgba(0,0,0,0.95)] z-[70] space-y-2.5"
                    >
                      <div className="flex items-start justify-between gap-2 border-b border-[#2E263D] pb-2">
                        <div>
                          <div className="text-xs font-extrabold text-[#FFE4A8]">
                            Đội Ngũ &amp; Mốc Thái Độ — Nhóm {totalPartyHeadcount} người (Bạn + {activePartyRosterItems.length} đồng đội)
                          </div>
                          <div className="mt-0.5 text-[10px] leading-snug text-[#A69B88]">
                            Đồng đội trong Nhóm sẽ tự ẩn cảnh bị nhốt / thu phục ban đầu ngoài bản đồ (vẫn đứng ở lều trong Trại). Chỉnh <strong>Mốc thái độ</strong> để kích hoạt đúng nhánh tán chuyện &amp; lời chào tương ứng.
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => setShowPartyModal(false)}
                          className="shrink-0 rounded-lg border border-[#3B324B] px-2 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-[#D4AF6A]"
                        >
                          Đóng
                        </button>
                      </div>

                      <div className="flex flex-wrap items-center gap-1">
                        <button
                          type="button"
                          onClick={() => updatePartyCompanions(getStandardPartyCompanions(playerPreset.id))}
                          title={`Nhóm chuẩn 4 người trong Baldur's Gate 3: 1 nhân vật người chơi (${playerPreset.shortVi}) + 3 đồng đội đi cùng`}
                          className={`rounded-lg border px-2 py-1 text-[10px] font-bold transition ${
                            isStandard4Party
                              ? 'border-[#D4AF6A] bg-[#D4AF6A] text-[#141018] shadow'
                              : 'border-[#473B5C] bg-[#211A30] text-[#FFE4A8] hover:border-[#D4AF6A]'
                          }`}
                        >
                          Chuẩn 4 người
                        </button>
                        <button
                          type="button"
                          onClick={() => updatePartyCompanions(COMPANION_ROSTER.map((c) => c.id))}
                          className={`rounded-lg border px-2 py-1 text-[10px] font-bold transition ${
                            isAllCompanionsParty
                              ? 'border-emerald-300 bg-emerald-600/90 text-[#07150F] shadow'
                              : 'border-[#473B5C] bg-[#211A30] text-emerald-200 hover:border-emerald-300'
                          }`}
                          title="Chọn đủ toàn bộ đồng đội để kiểm thử & dịch mọi lời thoại xen ngang trong một lần"
                        >
                          Đủ cả nhóm ({1 + maxAvailableCompanions})
                        </button>
                        <button
                          type="button"
                          onClick={() => updatePartyCompanions([])}
                          title={`Đi độc hành 1 mình (${playerPreset.shortVi}, không dẫn theo đồng đội)`}
                          className={`rounded-lg border px-2 py-1 text-[10px] font-semibold transition ${
                            isSoloParty
                              ? 'border-rose-300 bg-rose-950/90 text-rose-100 shadow'
                              : 'border-[#3A314A] bg-[#171320] text-[#B5A995] hover:border-rose-400/60 hover:text-rose-200'
                          }`}
                        >
                          Đi một mình (1)
                        </button>
                      </div>

                      {/* Quick Bulk Attitude Preset Bar */}
                      <div className="rounded-xl border border-[#2F2740] bg-[#100D18] px-2.5 py-1.5 space-y-1">
                        <div className="text-[9.5px] font-bold uppercase tracking-wider text-[#D4AF6A]">
                          Đặt nhanh mốc thái độ toàn nhóm:
                        </div>
                        <div className="flex flex-wrap items-center gap-1">
                          {ATTITUDE_TIERS.map((tier) => (
                            <button
                              key={tier.id}
                              type="button"
                              onClick={() => handleSetAllAttitudes(tier.id)}
                              title={tier.descVi}
                              className={`rounded-lg border px-1.5 py-0.5 text-[10px] font-bold transition hover:brightness-115 ${tier.pillClass}`}
                            >
                              {tier.emoji} {tier.shortVi}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="max-h-68 overflow-y-auto space-y-1 pr-0.5">
                        {COMPANION_ROSTER.map((comp) => {
                          const isSelfOrigin = playerPreset.id === comp.id;
                          const checked = !isSelfOrigin && partyCompanionIds.includes(comp.id);
                          const curTier = companionAttitudes[comp.id] || 'neutral';
                          const tierMeta = getAttitudeTierMeta(curTier);
                          return (
                            <div
                              key={comp.id}
                              onClick={() => {
                                if (!isSelfOrigin) toggleCompanionInParty(comp.id);
                              }}
                              className={`flex w-full items-center gap-2 rounded-xl border px-2.5 py-1.5 text-left transition ${
                                isSelfOrigin
                                  ? 'border-amber-400/40 bg-[#221B15] text-amber-200/80 cursor-default'
                                  : checked
                                    ? 'border-[#D4AF6A] bg-[#282038] text-[#FFF4DC] cursor-pointer'
                                    : 'border-[#2A2338] bg-[#181422] text-[#C8BCA8] hover:border-[#6F5A34] cursor-pointer'
                              }`}
                            >
                              <img
                                src={comp.portraitUrl}
                                alt={comp.nameVi}
                                className="h-8 w-8 shrink-0 rounded-full border border-[#D4AF6A]/65 object-cover"
                              />
                              <div className="min-w-0 flex-1">
                                <div className="truncate text-xs font-extrabold">{comp.nameVi}</div>
                                <div className="truncate text-[10px] text-[#9E9482]">{comp.subtitleVi}</div>
                              </div>

                              {isSelfOrigin ? (
                                <span className="shrink-0 rounded bg-amber-500/20 border border-amber-400/40 px-1.5 py-0.5 text-[9px] font-extrabold text-amber-200">
                                  ★ Bạn
                                </span>
                              ) : (
                                <>
                                  <select
                                    value={curTier}
                                    onClick={(ev) => ev.stopPropagation()}
                                    onChange={(ev) => {
                                      ev.stopPropagation();
                                      handleSetCompanionAttitude(comp.id, ev.target.value as CompanionAttitudeTier);
                                    }}
                                    title={tierMeta.descVi}
                                    className={`shrink-0 rounded-lg border px-1.5 py-0.5 text-[10px] font-bold focus:outline-none cursor-pointer ${tierMeta.pillClass}`}
                                  >
                                    {ATTITUDE_TIERS.map((t) => (
                                      <option key={t.id} value={t.id} className="bg-[#15111F] text-[#FFF6E5]">
                                        {t.labelVi}
                                      </option>
                                    ))}
                                  </select>
                                  <span
                                    className={`flex h-4.5 w-4.5 shrink-0 items-center justify-center rounded border text-[10px] font-black ${
                                      checked
                                        ? 'border-[#D4AF6A] bg-[#D4AF6A] text-[#141018]'
                                        : 'border-[#4B4060] bg-[#100D16] text-transparent'
                                    }`}
                                  >
                                    ✓
                                  </span>
                                </>
                              )}
                            </div>
                          );
                        })}
                      </div>

                      {activePartyUuids.length < 2 && (
                        <div className="rounded-lg border border-amber-400/35 bg-[#241B12] px-2.5 py-1.5 text-[10px] text-amber-200">
                          Hãy chọn ít nhất <strong>{playerPreset.isOriginCompanion ? '1' : '2'} đồng đội</strong> để kích hoạt tán chuyện dọc đường trong nhóm.
                        </div>
                      )}
                    </div>
                  </>
                )}
              </div>

              {/* 30-SECOND PARTY BANTER AUTO TOGGLE + MANUAL TRIGGER + REAL-TIME VOICE TOGGLE */}
              <div className="inline-flex items-center rounded-lg border border-[#3B314E] bg-[#161221] p-0.5 gap-0.5">
                <button
                  type="button"
                  onClick={toggleAutoBanter}
                  title={
                    autoBanterEnabled
                      ? 'Tự động tán chuyện trong nhóm mỗi 30 giây sau khi kết thúc câu trước (Tự tạm dừng khi hội thoại với NPC). Bấm để tắt.'
                      : 'Tán chuyện tự động mỗi 30 giây đang Tắt. Bấm để bật lại.'
                  }
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[10.5px] font-bold transition ${
                    autoBanterEnabled
                      ? banterHud.phase === 'playing'
                        ? 'bg-emerald-800/90 text-emerald-100'
                        : 'bg-[#2B223D] text-[#FFE4A8]'
                      : 'text-[#8E8473] hover:text-[#DFD3BE]'
                  }`}
                >
                  <MessageCircle className="h-3 w-3 text-amber-300" />
                  <span>
                    {!autoBanterEnabled
                      ? 'Tán: Tắt'
                      : activePartyUuids.length < 2
                        ? 'Tán (≥2)'
                        : banterHud.phase === 'playing'
                          ? 'Đang tán'
                          : isBanterPaused
                            ? `⏸ ${banterHud.countdownSec}s`
                            : `${banterHud.countdownSec}s`}
                  </span>
                </button>

                <button
                  type="button"
                  disabled={activePartyUuids.length < 2 || isBanterPaused}
                  onClick={() => setManualBanterTick((t) => t + 1)}
                  title={
                    activePartyUuids.length < 2
                      ? 'Cần ít nhất 2 thành viên trong nhóm để tán chuyện'
                      : isBanterPaused
                        ? 'Đang tạm dừng vì bạn đang mở hội thoại khác'
                        : 'Kích hoạt thủ công một đợt tán chuyện trong nhóm ngay lập tức!'
                  }
                  className="inline-flex items-center gap-0.5 rounded-md bg-[#D4AF6A]/20 px-1.5 py-0.5 text-[10.5px] font-extrabold text-[#FFE4A8] hover:bg-[#D4AF6A] hover:text-[#141018] disabled:opacity-35 disabled:pointer-events-none transition"
                >
                  <Play className="h-2.5 w-2.5 fill-current" /> Tán ngay
                </button>

                <button
                  type="button"
                  onClick={toggleVoiceEnabled}
                  title={
                    voiceStatus?.available
                      ? `${voiceEnabled ? 'Đang bật' : 'Đang tắt'} âm thanh giọng nói NPC & Đồng đội trích xuất thời gian thực từ Voice.pak (${voiceStatus.total_handles.toLocaleString()} câu thoại)`
                      : 'Bật / Tắt phát giọng nói NPC'
                  }
                  className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] font-bold transition ${
                    voiceEnabled
                      ? 'bg-emerald-950/90 text-emerald-200 hover:bg-emerald-900'
                      : 'text-[#8E8473] hover:text-[#DFD3BE]'
                  }`}
                >
                  {voiceEnabled ? (
                    <Volume2 className="h-3.5 w-3.5 text-emerald-300" />
                  ) : (
                    <VolumeX className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>

              <button
                onClick={() => {
                  setShowLeftPanel(true);
                  setLeftTab('satchel');
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/50 bg-[#12221D] px-2 py-1 text-[11px] font-bold text-emerald-200 hover:border-emerald-300"
                title="Mở Túi Sách đã nhặt trên bản đồ"
              >
                <Backpack className="h-3.5 w-3.5 text-emerald-300" />
                <span>
                  {collectedBooksInRegion.length}/{books.length}
                </span>
              </button>

              {/* Prominent One-Click CAMP / LEAVE CAMP Button */}
              {isInCamp ? (
                <button
                  type="button"
                  onClick={handleLeaveCamp}
                  className="inline-flex items-center gap-1 rounded-lg border border-sky-400/70 bg-sky-950/90 px-2.5 py-1 text-[11px] font-extrabold text-sky-100 shadow hover:bg-sky-900"
                  title="Rời Trại Dã Ngoại và quay trở lại đúng vị trí trên bản đồ phiêu lưu"
                >
                  <DoorOpen className="h-3.5 w-3.5 text-sky-300" /> Rời trại
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleEnterCamp}
                  className="inline-flex items-center gap-1 rounded-lg border border-amber-300/80 bg-gradient-to-r from-amber-600 to-orange-600 px-2.5 py-1 text-[11px] font-extrabold text-white shadow hover:from-amber-500 hover:to-orange-500"
                  title="Dựng trại nghỉ ngơi: đi dạo nói chuyện với đồng đội quanh lửa trại và ngủ qua đêm để mở cắt cảnh cốt truyện!"
                >
                  <Tent className="h-3.5 w-3.5" /> Cắm trại
                </button>
              )}

              {/* One-Click Full-Map Toggle (Hide/Show BOTH sidebars) + Right Sidebar Toggle */}
              <button
                type="button"
                onClick={toggleBothSidebars}
                title={
                  showLeftPanel || showRightPanel
                    ? 'Ẩn cả 2 thanh hông để mở rộng bản đồ toàn màn hình'
                    : 'Hiện lại cả 2 thanh hông trái và phải'
                }
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-bold transition ${
                  !showLeftPanel && !showRightPanel
                    ? 'border-[#D4AF6A] bg-[#D4AF6A] text-[#141018]'
                    : 'border-[#382F47] bg-[#1A1625] text-[#CFC4B0] hover:border-[#D4AF6A]'
                }`}
              >
                {showLeftPanel || showRightPanel ? (
                  <Maximize2 className="h-3.5 w-3.5" />
                ) : (
                  <Minimize2 className="h-3.5 w-3.5" />
                )}
              </button>

              <button
                type="button"
                onClick={() => setShowRightPanel((v) => !v)}
                title={showRightPanel ? 'Ẩn thanh hông bên phải (Phím tắt: ])' : 'Hiện thanh hông bên phải — Chi tiết & Mạch chiến đấu (Phím tắt: ])'}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-bold transition ${
                  showRightPanel
                    ? 'border-[#382F47] bg-[#1A1625] text-[#CFC4B0] hover:border-[#D4AF6A]'
                    : 'border-[#D4AF6A]/70 bg-[#261E35] text-[#FFE4A8]'
                }`}
              >
                {!showRightPanel && <span>Chi tiết</span>}
                {showRightPanel ? <PanelRightClose className="h-3.5 w-3.5" /> : <PanelRightOpen className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>
        )}

        {/* DOCKED CAMP & LONG-REST STORY PROGRESSION BAR (only in Camp, never overlaps map!) */}
        {isInCamp && !dialogSession && currentCampNight && (
          <div
            className={`relative z-30 shrink-0 flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2 text-xs transition ${
              campNightMode
                ? 'border-indigo-400/45 bg-gradient-to-r from-[#0C1024] via-[#131836] to-[#1A132B]'
                : 'border-amber-500/40 bg-gradient-to-r from-[#211710] via-[#281B13] to-[#1D1522]'
            }`}
          >
            {/* Night Timeline Picker */}
            <div className="flex items-center gap-1.5 min-w-0">
              <button
                type="button"
                onClick={() => {
                  setCampNightMode(false);
                  setShowSleepModal(false);
                  setCampNightIdx((i) => (i - 1 + campNights.length) % campNights.length);
                }}
                className="rounded-md border border-[#473A54] bg-[#161220] p-1 text-[#E5DAC5] hover:border-[#D4AF6A]"
                title="Đêm cốt truyện trước"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>

              <select
                value={campNightIdx}
                onChange={(e) => {
                  setCampNightIdx(Number(e.target.value));
                  setCampNightMode(false);
                  setShowSleepModal(false);
                }}
                className="max-w-[290px] rounded-lg border border-[#D4AF6A]/60 bg-[#130F1B] px-2 py-1 text-[11px] font-bold text-[#FFE4A8] focus:outline-none"
              >
                {campNights.map((n, idx) => (
                  <option key={n.night_id} value={idx}>
                    {n.act_label}: {n.title_vi}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={() => {
                  setCampNightMode(false);
                  setShowSleepModal(false);
                  setCampNightIdx((i) => (i + 1) % campNights.length);
                }}
                className="rounded-md border border-[#473A54] bg-[#161220] p-1 text-[#E5DAC5] hover:border-[#D4AF6A]"
                title="Đêm cốt truyện tiếp theo"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Clear 2-Phase Action Buttons: Evening Stroll -> Go To Sleep -> Before-Sleep Cutscene -> Wake Up */}
            <div className="flex flex-wrap items-center gap-1.5">
              {!campNightMode ? (
                <>
                  <span className="hidden xl:inline-flex items-center gap-1 rounded-full bg-amber-950/80 border border-amber-400/40 px-2.5 py-0.5 text-[10.5px] font-semibold text-amber-200">
                    <Flame className="h-3 w-3 text-amber-400" />
                    Buổi tối: {campExclamationIds.size} đồng đội có dấu (!)
                  </span>
                  <button
                    type="button"
                    onClick={triggerLongRestAtCampfire}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-indigo-600 to-purple-600 border border-indigo-300/60 px-3 py-1 text-[11px] font-extrabold text-white shadow hover:from-indigo-500 hover:to-purple-500"
                    title="Đi tới túi ngủ bên đống lửa để nghỉ ngơi và kích hoạt mạch hội thoại trước khi ngủ / giấc mơ!"
                  >
                    <Moon className="h-3.5 w-3.5 text-amber-200" /> Đi ngủ (Nghỉ dài)
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => setShowSleepModal(true)}
                    className="inline-flex items-center gap-1 rounded-lg border border-indigo-300/60 bg-indigo-950/90 px-2.5 py-1 text-[11px] font-bold text-indigo-100 hover:bg-indigo-900"
                  >
                    <Moon className="h-3.5 w-3.5 text-amber-300" /> Sự kiện trước khi ngủ ({currentCampNight.sleep_events.length})
                  </button>
                  <button
                    type="button"
                    onClick={handleWakeUpNextMorning}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-3 py-1 text-[11px] font-extrabold text-[#141018] shadow hover:bg-[#FFE099]"
                    title="Kết thúc giấc ngủ, thức dậy vào sáng hôm sau và chuyển sang mạch đêm tiếp theo"
                  >
                    <Sun className="h-3.5 w-3.5" /> Thức dậy sáng hôm sau →
                  </button>
                </>
              )}
            </div>
          </div>
        )}

        {/* ISOLATED MAP VIEWPORT CONTAINER (z-0 -> map pins can NEVER float over top controls, popovers, or modals!) */}
        <div ref={mapViewportRef} className="relative isolate z-0 flex-1 min-h-0 overflow-hidden">
          {/* Live Road-Walking Status Banner + "Tới ngay" Skip */}
          {isWalking && walkRequest && !dialogSession && (
            <div className="absolute left-1/2 top-3 z-30 -translate-x-1/2 flex items-center gap-2.5 rounded-full border border-amber-400/65 bg-[#191324]/95 px-4 py-1.5 text-xs text-[#FFF3DA] shadow-2xl backdrop-blur whitespace-nowrap">
              <Footprints className="h-3.5 w-3.5 animate-pulse text-amber-300" />
              <span>
                Đang đi bộ theo đường mòn tới <strong>{walkRequest.label}</strong> ({remainingMeters}m)...
              </span>
              <button
                onClick={() => setSkipWalkTick((t) => t + 1)}
                className="inline-flex items-center gap-1 rounded-full bg-[#D4AF6A] px-2.5 py-0.5 text-[10px] font-extrabold text-[#141018] hover:bg-[#FFE19C]"
              >
                <FastForward className="h-3 w-3" /> Tới ngay
              </button>
            </div>
          )}

          {/* Book Pickup Toast */}
          {pickupToast && (
            <div className="pointer-events-none absolute left-1/2 top-3 z-30 -translate-x-1/2 rounded-full border border-emerald-300/70 bg-emerald-950/95 px-4 py-1.5 text-xs font-extrabold text-emerald-100 shadow-2xl">
              {pickupToast}
            </div>
          )}

          {viewDim === '3d' && activeMap ? (
            <TacticalArena3D
              map={activeMap}
              playerPreset={playerPreset}
              playerGender={playerGender}
              encounters={visibleEncounters}
              books={books}
              showBooks={showBooksOnMap}
              collectedBookIds={collectedBookIds}
              exclamationIds={campExclamationIds}
              campNightMode={isInCamp && campNightMode}
              startCoord={activeStartCoord}
              selectedEnc={selectedEnc}
              selectedBook={selectedBook}
              walkRequest={walkRequest}
              skipWalkTick={skipWalkTick}
              walkSpeedMult={walkSpeedMult}
              inDialog={Boolean(dialogSession)}
              inBookReader={Boolean(readingBook)}
              cameraPresetTick={cameraPresetTick}
              onGroundClick={(wx, wz) => walkToGround(wx, wz)}
              onSelectEncounter={(enc, dbl) => walkToEncounter(enc, dbl)}
              onTalkEncounter={(enc) => walkToEncounter(enc, true)}
              onSelectBook={(bk, dbl) => walkToAndPickupBook(bk, dbl)}
              onWalkProgress={(w, m) => {
                setIsWalking(w);
                setRemainingMeters(m);
              }}
              onWalkArrived={handleWalkArrived}
            />
          ) : (
            <div
              className="h-full w-full cursor-grab active:cursor-grabbing flex items-center justify-center"
              onWheel={(e) => {
                e.preventDefault();
                setOpenCluster2D(null);
                const delta = e.deltaY < 0 ? 0.15 : -0.15;
                setZoom((z) => Math.max(0.45, Math.min(4.2, +(z + delta).toFixed(2))));
              }}
              onMouseDown={(e) => {
                dragRef.current = { dragging: true, sx: e.clientX, sy: e.clientY, px: pan.x, py: pan.y };
              }}
              onMouseMove={(e) => {
                if (!dragRef.current.dragging) return;
                if (Math.hypot(e.clientX - dragRef.current.sx, e.clientY - dragRef.current.sy) > 4) {
                  setOpenCluster2D(null);
                }
                setPan({
                  x: dragRef.current.px + (e.clientX - dragRef.current.sx),
                  y: dragRef.current.py + (e.clientY - dragRef.current.sy),
                });
              }}
              onMouseUp={() => {
                dragRef.current.dragging = false;
              }}
              onMouseLeave={() => {
                dragRef.current.dragging = false;
              }}
            >
            {activeMap && (
              <div
                style={{
                  width: CANVAS_W,
                  height: CANVAS_H,
                  transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                  transformOrigin: 'center center',
                }}
                className="relative shrink-0 overflow-hidden rounded-2xl border-2 border-[#D4AF6A]/45 bg-[#15111C] shadow-2xl"
              >
                {activeMap.image_url && (
                  <img
                    src={activeMap.image_url}
                    alt={activeMap.display_name_vi}
                    draggable={false}
                    className="pointer-events-none absolute inset-0 h-full w-full object-fill"
                  />
                )}

                <svg viewBox={`0 0 ${CANVAS_W} ${CANVAS_H}`} className="pointer-events-none absolute inset-0 h-full w-full">
                  {activeMap.subregions.map((sr) => {
                    const p = project2D(sr.x, sr.z);
                    return (
                      <text
                        key={sr.id}
                        x={p.px}
                        y={p.py - 28}
                        textAnchor="middle"
                        fill="#FFE4A8"
                        stroke="#0D0A12"
                        strokeWidth={4}
                        paintOrder="stroke"
                        fontSize="15"
                        fontWeight="800"
                      >
                        {sr.name_vi}
                      </text>
                    );
                  })}

                  {trail.length > 1 && (
                    <polyline
                      points={trail
                        .map((t) => {
                          const p = project2D(t.x, t.z);
                          return `${p.px},${p.py}`;
                        })
                        .join(' ')}
                      fill="none"
                      stroke="#34D399"
                      strokeWidth={4}
                      strokeDasharray="8 6"
                    />
                  )}
                </svg>

                {clusters2D.map((cl) => {
                  const p = project2D(cl.worldX, cl.worldZ);

                  // Single standalone Book pin
                  if (cl.items.length === 1 && cl.items[0].kind === 'book') {
                    const bk = cl.items[0].book;
                    const picked = collectedBookIds.has(bk.book_id);
                    return (
                      <button
                        key={cl.clusterId}
                        onMouseDown={(ev) => ev.stopPropagation()}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          setOpenCluster2D(null);
                          walkToAndPickupBook(bk, true);
                        }}
                        style={{ left: p.px, top: p.py }}
                        title={`📖 ${bk.title_vi100} — Nhấn để nhặt & đọc`}
                        className={`absolute -translate-x-1/2 -translate-y-1/2 flex h-8 w-8 items-center justify-center rounded-full border-2 text-sm shadow-lg transition hover:scale-125 z-10 ${
                          picked
                            ? 'border-emerald-300 bg-emerald-900/90 text-emerald-100'
                            : 'border-amber-200 bg-amber-700/95 text-white'
                        }`}
                      >
                        📖
                      </button>
                    );
                  }

                  // Single standalone NPC pin
                  if (cl.items.length === 1 && cl.items[0].kind === 'enc') {
                    const enc = cl.items[0].enc;
                    const st = PIN_STYLE[enc.encounter_type] || PIN_STYLE.npc;
                    const isSel = selectedEnc?.encounter_id === enc.encounter_id;
                    return (
                      <button
                        key={cl.clusterId}
                        onMouseDown={(ev) => ev.stopPropagation()}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          setOpenCluster2D(null);
                          walkToEncounter(enc, false);
                        }}
                        onDoubleClick={(ev) => {
                          ev.stopPropagation();
                          setOpenCluster2D(null);
                          walkToEncounter(enc, true);
                        }}
                        style={{ left: p.px, top: p.py }}
                        title={`${enc.title_vi} — Nhấp đúp để trò chuyện`}
                        className={`absolute -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-full border-2 shadow-lg transition-transform ${st.bg} ${
                          enc.is_curated ? 'h-11 w-11 text-base' : 'h-7 w-7 text-xs opacity-90'
                        } ${isSel ? 'scale-125 ring-4 ring-[#F0D08A]/70 z-20' : 'hover:scale-110 z-10'}`}
                      >
                        {enc.portrait_url ? (
                          <img src={enc.portrait_url} alt={enc.title_vi} className="h-full w-full object-cover" />
                        ) : (
                          st.emoji
                        )}
                      </button>
                    );
                  }

                  // Multi-item 2D Cluster Pin (×2, ×3, ×4...)
                  const leadEnc = cl.leadEnc;
                  const isBookOnly = !leadEnc;
                  const hasSel =
                    (selectedEnc && cl.encItems.some((e) => e.encounter_id === selectedEnc.encounter_id)) ||
                    (selectedBook && cl.bookItems.some((b) => b.book_id === selectedBook.book_id));
                  const isOpen = activeOpenCluster2D?.clusterId === cl.clusterId;
                  return (
                    <button
                      key={cl.clusterId}
                      type="button"
                      onMouseDown={(ev) => ev.stopPropagation()}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        const vpRect = mapViewportRef.current?.getBoundingClientRect();
                        const btnRect = ev.currentTarget.getBoundingClientRect();
                        const x = vpRect ? btnRect.left - vpRect.left + btnRect.width / 2 : 240;
                        const y = vpRect ? btnRect.top - vpRect.top + btnRect.height / 2 : 200;
                        const w = vpRect ? vpRect.width : 800;
                        const h = vpRect ? vpRect.height : 600;
                        setOpenCluster2D((prev) =>
                          prev?.clusterId === cl.clusterId ? null : { clusterId: cl.clusterId, x, y, w, h },
                        );
                      }}
                      style={{ left: p.px, top: p.py }}
                      title={`Cụm ${cl.items.length} mục gần nhau — Nhấn để mở danh sách chọn`}
                      className={`absolute -translate-x-1/2 -translate-y-1/2 flex h-12 w-12 items-center justify-center rounded-full border-2 shadow-xl transition-transform ${
                        isBookOnly
                          ? 'border-amber-200 bg-amber-800/95 text-white'
                          : 'border-amber-300 bg-[#1B152A] text-[#FFE4A8]'
                      } ${isOpen || hasSel ? 'scale-120 ring-4 ring-[#F0D08A]/75 z-25' : 'hover:scale-110 z-20'}`}
                    >
                      <div className="h-full w-full overflow-hidden rounded-full flex items-center justify-center">
                        {leadEnc ? (
                          leadEnc.portrait_url ? (
                            <img src={leadEnc.portrait_url} alt={leadEnc.title_vi} className="h-full w-full object-cover" />
                          ) : (
                            (PIN_STYLE[leadEnc.encounter_type] || PIN_STYLE.npc).emoji
                          )
                        ) : (
                          <span className="text-lg">📖</span>
                        )}
                      </div>
                      <span className="pointer-events-none absolute -right-2 -top-2 inline-flex min-w-[26px] items-center justify-center rounded-full border-2 border-[#FFF8E7] bg-gradient-to-b from-amber-300 to-amber-500 px-1.5 py-0.2 text-xs font-black text-[#140E04] shadow-lg">
                        ×{cl.items.length}
                      </span>
                    </button>
                  );
                })}

                {startScreen2D && activeStartCoord && (
                  <div
                    style={{ left: startScreen2D.px, top: startScreen2D.py }}
                    title={activeStartCoord.label_vi}
                    className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 z-15 flex flex-col items-center"
                  >
                    <div className="rounded-full border border-teal-300/80 bg-teal-950/90 px-2 py-0.5 text-[10px] font-extrabold text-teal-200 shadow">
                      🚩 Xuất phát
                    </div>
                  </div>
                )}

                {avatarScreen2D && (
                  <div
                    style={{ left: avatarScreen2D.px, top: avatarScreen2D.py }}
                    className="pointer-events-none absolute -translate-x-1/2 -translate-y-full z-30 flex flex-col items-center"
                  >
                    <div className="rounded-full border-2 border-emerald-200 bg-emerald-500 px-2.5 py-0.5 text-xs font-extrabold text-[#0B120F] shadow-[0_0_16px_rgba(52,211,153,0.9)] whitespace-nowrap">
                      ★ Bạn: {playerPreset.shortVi} ({getGenderSymbol(playerGender)})
                    </div>
                    <div className="h-2 w-0.5 bg-emerald-300" />
                  </div>
                )}
              </div>
            )}
          </div>
        )}

          {/* Floating Cluster Picker Popover for 2D Map Mode */}
          {viewDim === '2d' && activeOpenCluster2D && openCluster2D && (
            <MapPinClusterPopover
              cluster={activeOpenCluster2D}
              anchorX={openCluster2D.x}
              anchorY={openCluster2D.y}
              containerW={openCluster2D.w}
              containerH={openCluster2D.h}
              collectedBookIds={collectedBookIds}
              exclamationIds={campExclamationIds}
              selectedEncId={selectedEnc?.encounter_id}
              selectedBookId={selectedBook?.book_id}
              onSelectEncounter={(enc, dbl) => walkToEncounter(enc, dbl)}
              onTalkEncounter={(enc) => walkToEncounter(enc, true)}
              onSelectBook={(bk, imm) => walkToAndPickupBook(bk, imm)}
              onClose={() => setOpenCluster2D(null)}
            />
          )}

          {/* BEFORE-SLEEP / NIGHTTIME DREAM CUTSCENE QUEUE OVERLAY (triggered when resting at Campfire!) */}
          {isInCamp && showSleepModal && !dialogSession && currentCampNight && (
            <div className="absolute inset-0 z-40 flex items-center justify-center bg-[#060712]/75 p-4 backdrop-blur-[2px]">
              <div className="w-full max-w-xl rounded-2xl border border-indigo-300/55 bg-[#121328]/98 p-4 shadow-[0_24px_60px_rgba(0,0,0,0.92)] space-y-3">
                <div className="flex items-start justify-between gap-3 border-b border-indigo-400/25 pb-2.5">
                  <div className="flex items-start gap-2.5">
                    <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-950 border border-indigo-400/50 text-amber-300">
                      <Moon className="h-5 w-5" />
                    </div>
                    <div>
                      <div className="text-[10.5px] font-extrabold uppercase tracking-wider text-indigo-300">
                        {currentCampNight.act_label} • Mạch Sự Kiện Trước Khi Ngủ &amp; Giấc Mơ
                      </div>
                      <h3 className="text-sm font-extrabold text-[#FFF4DC]">{currentCampNight.title_vi}</h3>
                      <p className="mt-0.5 text-xs text-[#C7BFE0]">{currentCampNight.subtitle_vi}</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowSleepModal(false)}
                    className="rounded-lg border border-indigo-400/35 p-1 text-indigo-200 hover:border-[#D4AF6A]"
                    title="Đóng bảng để nhìn lửa trại ban đêm"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="max-h-72 overflow-y-auto space-y-2 pr-0.5">
                  {currentCampNight.sleep_events.map((ev) => {
                    const isOriginSpecial = Boolean(ev.origin_hint && ev.origin_hint === playerPreset.id);
                    return (
                      <div
                        key={ev.id}
                        className={`rounded-xl border p-3 space-y-1.5 transition ${
                          isOriginSpecial || ev.is_primary
                            ? 'border-[#D4AF6A]/75 bg-[#1C1A36]'
                            : 'border-indigo-400/30 bg-[#16162D]'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-1.5">
                          <span className="inline-flex items-center gap-1 rounded-full bg-indigo-950 border border-indigo-400/45 px-2 py-0.5 text-[10px] font-bold text-indigo-200">
                            <Sparkles className="h-3 w-3 text-amber-300" /> {ev.kind_label} • {ev.speaker_hint}
                          </span>
                          <span className="text-[10px] text-[#A8A0C2]">
                            {ev.line_count} câu • Đã dịch {ev.progress_pct}%
                          </span>
                        </div>
                        <div className="text-xs font-extrabold text-[#FFE9BE]">{ev.title_vi}</div>
                        <p className="text-[11.5px] leading-relaxed text-[#D7D1EC]">{ev.summary_vi}</p>
                        <div className="pt-1 flex items-center justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => onOpenDialog(ev.dialog_uuid)}
                            className="inline-flex items-center gap-1 rounded-lg border border-indigo-400/40 px-2.5 py-1 text-[10.5px] font-semibold text-indigo-200 hover:border-[#D4AF6A]"
                          >
                            <ExternalLink className="h-3 w-3" /> Cây đầy đủ
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setShowSleepModal(false);
                              const fireEnc =
                                encounters.find((e) => e.encounter_id === 'enc_camp_campfire') || selectedEnc;
                              if (fireEnc) setSelectedEnc(fireEnc);
                              setDialogSession({ dialogUuid: ev.dialog_uuid });
                            }}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-3 py-1.5 text-[11px] font-extrabold text-[#141018] shadow hover:bg-[#FFE099]"
                          >
                            <MessageSquare className="h-3.5 w-3.5" /> Trải nghiệm &amp; Dịch cảnh đêm này
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-indigo-400/25 pt-2.5">
                  <button
                    type="button"
                    onClick={() => {
                      setShowSleepModal(false);
                      setCampNightMode(false);
                    }}
                    className="rounded-xl border border-indigo-400/35 bg-[#191A33] px-3 py-1.5 text-xs font-semibold text-indigo-200 hover:border-[#D4AF6A]"
                  >
                    ← Quay lại đi dạo buổi tối
                  </button>
                  <button
                    type="button"
                    onClick={handleWakeUpNextMorning}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 px-3.5 py-1.5 text-xs font-extrabold text-[#161008] shadow hover:from-amber-400 hover:to-orange-400"
                  >
                    <Sun className="h-3.5 w-3.5" /> Ngủ ngon &amp; Thức dậy sáng hôm sau →
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* 30-Second Voiced Companion Party Banter Overlay (auto-pauses whenever conversing with an NPC!) */}
          <PartyBanterOverlay
            partyUuids={activePartyUuids}
            partyAttitudesByUuid={partyAttitudesByUuid}
            mapKey={activeMap?.map_key || 'WLD_Main_A'}
            paused={isBanterPaused}
            autoEnabled={autoBanterEnabled}
            voiceEnabled={voiceEnabled}
            manualTriggerTick={manualBanterTick}
            onStatusChange={setBanterHud}
            onOpenFullDialog={onOpenDialog}
          />

          {/* Bottom Help Bar */}
          {!dialogSession && activeMap && (
            <div className="pointer-events-none absolute bottom-3 left-3 z-30 rounded-xl border border-[#362F42] bg-[#14111A]/90 px-3 py-1.5 backdrop-blur">
              <div className="font-display text-xs font-bold text-[#F0D08A]">{activeMap.display_name_vi}</div>
              <div className="text-[10px] text-[#B5A995]">
                {viewDim === '3d'
                  ? 'Nhấp đất / 📖 Sách / NPC: Đi bộ theo đường mòn • Kéo chuột trái: Trượt • Kéo chuột phải: Xoay 3D • Lăn chuột: Zoom'
                  : 'Kéo chuột để trượt • Lăn chuột để thu phóng • Nhấn 📖 Sách để đọc hoặc nhấp đúp NPC để trò chuyện'}
              </div>
            </div>
          )}
        </div>

        {/* In-Game Conversation Overlay (z-50 -> always sits cleanly above the z-0 map!) */}
        {dialogSession && selectedEnc && (
          <InGameDialogOverlay
            encounter={selectedEnc}
            dialogUuid={dialogSession.dialogUuid}
            initialNodeUuid={dialogSession.nodeUuid}
            playerIdentity={{ presetId: playerPreset.id, gender: playerGender }}
            onChangePlayerIdentity={updatePlayerIdentity}
            partyCompanionIds={partyCompanionIds}
            companionAttitudes={companionAttitudes}
            onChangeCompanionAttitude={handleSetCompanionAttitude}
            voiceEnabled={voiceEnabled}
            onToggleVoice={toggleVoiceEnabled}
            defaultBonus={bonus}
            defaultRollMode={rollMode}
            onOpenFullTree={onOpenDialog}
            onTokensChanged={onTokensChanged}
            onClose={() => setDialogSession(null)}
          />
        )}
      </main>

      {/* RIGHT: Collapsible Selected Book Preview OR Selected NPC Context, Combat Timeline & D20 Skill Checks */}
      {showRightPanel && (
        <aside className="relative z-10 w-[320px] xl:w-[355px] shrink-0 flex flex-col overflow-y-auto border-l border-[#2E2738] bg-[#141219] p-3 space-y-3">
          <div className="flex items-center justify-between border-b border-[#2A2336] pb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#F0D08A]">
              Chi tiết &amp; Mạch chiến đấu
            </span>
            <button
              type="button"
              onClick={() => setShowRightPanel(false)}
              title="Ẩn thanh hông bên phải (Phím tắt: ])"
              className="inline-flex items-center gap-1 rounded-md border border-[#382F47] bg-[#1C1726] px-1.5 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-[#D4AF6A] hover:text-[#FFE4A8]"
            >
              Ẩn <PanelRightClose className="h-3 w-3" />
            </button>
          </div>
        {/* CAMP NIGHT ACTIVE COMPANION "!" REACTION BANNER + 500-DIALOG CAMP ARCHIVE SEARCH */}
        {isInCamp && currentCampNight && (
          <div className="rounded-xl border border-amber-400/55 bg-gradient-to-b from-[#231913] to-[#191420] p-3 space-y-2">
            <div className="flex items-center justify-between gap-1">
              <span className="inline-flex items-center gap-1 text-[10.5px] font-extrabold uppercase tracking-wider text-amber-300">
                <Flame className="h-3.5 w-3.5 text-amber-400" /> {currentCampNight.act_label}
              </span>
              <button
                type="button"
                onClick={() => setShowCampBrowser((v) => !v)}
                className="inline-flex items-center gap-1 rounded border border-[#493B5A] bg-[#1D1729] px-2 py-0.5 text-[10px] font-bold text-[#F0D08A] hover:border-[#D4AF6A]"
              >
                <Search className="h-2.5 w-2.5" /> Kho {campTotalDialogs || 500} thoại Trại
              </button>
            </div>
            <div className="text-xs font-bold text-[#FFF3DC]">{currentCampNight.title_vi}</div>
            <p className="text-[11px] leading-relaxed text-[#D7CBB8]">
              {!campNightMode
                ? 'Bước 1: Đi dạo quanh trại nói chuyện với đồng đội có dấu (!) vàng. Bước 2: Bấm "Đi ngủ (Nghỉ dài)" để mở cắt cảnh trước khi ngủ!'
                : 'Đang ở ban đêm bên lửa trại: Hãy xem cắt cảnh trước khi ngủ / giấc mơ rồi bấm "Thức dậy sáng hôm sau".'}
            </p>

            {selectedEnc && campExclamationMap.has(selectedEnc.encounter_id) && (
              <div className="rounded-lg border border-amber-300/70 bg-[#2C1F12] p-2.5 space-y-1.5">
                <div className="text-[10.5px] font-extrabold text-amber-300">
                  ! Mạch phản ứng tối nay của {selectedEnc.title_vi.split(' — ')[0]}:
                </div>
                <div className="text-xs font-bold text-[#FFF6E5]">
                  {campExclamationMap.get(selectedEnc.encounter_id)!.title_vi}
                </div>
                <p className="text-[11px] text-[#DFD2BC]">
                  {campExclamationMap.get(selectedEnc.encounter_id)!.summary_vi}
                </p>
                <button
                  type="button"
                  onClick={() =>
                    walkToEncounter(
                      selectedEnc,
                      true,
                      campExclamationMap.get(selectedEnc.encounter_id)!.dialog_uuid,
                    )
                  }
                  className="w-full rounded-lg bg-amber-400 px-2.5 py-1.5 text-[11px] font-extrabold text-[#181006] hover:bg-amber-300"
                >
                  ! Đi tới nói chuyện mạch tối nay
                </button>
              </div>
            )}

            {showCampBrowser && (
              <div className="space-y-1.5 border-t border-[#392E47] pt-2">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[#9E9482]" />
                  <input
                    value={campSearchQ}
                    onChange={(e) => setCampSearchQ(e.target.value)}
                    placeholder="Tìm sự kiện trại (Alfira, Mizora, Romance, Vlaakith...)"
                    className="w-full rounded-lg border border-[#433754] bg-[#0F0C16] pl-8 pr-2.5 py-1.5 text-[11px] text-[#FFF6E5] focus:border-[#D4AF6A] focus:outline-none"
                  />
                </div>
                <div className="max-h-48 overflow-y-auto space-y-1 pr-0.5">
                  {campCatalog.map((cd) => (
                    <button
                      key={cd.dialog_uuid}
                      type="button"
                      onClick={() => {
                        setShowSleepModal(false);
                        if (!selectedEnc && visibleEncounters[0]) setSelectedEnc(visibleEncounters[0]);
                        setDialogSession({ dialogUuid: cd.dialog_uuid });
                      }}
                      className="w-full rounded-lg border border-[#2F273E] bg-[#15111E] px-2.5 py-1.5 text-left hover:border-[#D4AF6A]"
                    >
                      <div className="flex items-center justify-between gap-1 text-[10px]">
                        <span className="font-semibold text-amber-300">{cd.phase_tag}</span>
                        <span className="text-[#9E9482]">{cd.line_count} câu</span>
                      </div>
                      <div className="truncate text-[11px] font-bold text-[#F3EAD8]">{cd.name}</div>
                      {cd.summary_vi && (
                        <div className="line-clamp-2 text-[10px] text-[#B5A995]">{cd.summary_vi}</div>
                      )}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {selectedBook && (
          <div className="rounded-xl border border-amber-400/60 bg-[#1E1722] p-3 space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2">
                <BookOpen className="h-5 w-5 shrink-0 text-amber-300" />
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-wider text-amber-300">
                    {collectedBookIds.has(selectedBook.book_id) ? '✓ Sách đã nhặt' : 'Sách nằm trên bản đồ'}
                  </div>
                  <h3 className="text-sm font-extrabold text-[#FFF3DC]">{selectedBook.title_vi100}</h3>
                </div>
              </div>
            </div>
            <p className="line-clamp-4 rounded-lg border border-[#352A3D] bg-[#120E17] p-2.5 font-serif text-xs leading-relaxed text-[#E6DAC3]">
              {(selectedBook.content_vi100 || selectedBook.content_en).replace(/<br\s*\/?>/gi, ' ').replace(/<[^>]+>/g, '')}
            </p>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                onClick={() => walkToAndPickupBook(selectedBook, false)}
                className="inline-flex items-center justify-center gap-1 rounded-lg border border-[#D4AF6A]/60 bg-[#271F33] px-2.5 py-1.5 text-[11px] font-bold text-[#FFE4A8] hover:bg-[#332844]"
              >
                <Footprints className="h-3.5 w-3.5" /> Đi bộ tới nhặt
              </button>
              <button
                onClick={() => collectAndOpenBook(selectedBook)}
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-[#D4AF6A] px-2.5 py-1.5 text-[11px] font-extrabold text-[#141018] hover:bg-[#E7C683]"
              >
                <BookOpen className="h-3.5 w-3.5" /> Mở đọc &amp; Dịch
              </button>
            </div>
          </div>
        )}

        {selectedEnc ? (
          <>
            <div className="rounded-xl border border-[#D4AF6A]/45 bg-[#181520] p-3">
              <div className="flex items-start gap-3">
                <div className="h-16 w-16 shrink-0 overflow-hidden rounded-xl border border-[#D4AF6A]/60 bg-[#0E0C12] flex items-center justify-center">
                  {selectedEnc.portrait_url ? (
                    <img src={selectedEnc.portrait_url} alt={selectedEnc.title_vi} className="h-full w-full object-cover" />
                  ) : (
                    <User className="h-8 w-8 text-[#8E7A52]" />
                  )}
                </div>
                <div className="min-w-0">
                  <span className="rounded bg-[#2A2336] px-1.5 py-0.5 text-[10px] text-[#F0D08A]">
                    {(PIN_STYLE[selectedEnc.encounter_type] || PIN_STYLE.npc).label}
                  </span>
                  <h3 className="mt-1 text-sm font-bold text-[#FFF3DC]">{selectedEnc.title_vi}</h3>
                  <div className="text-[10px] text-[#9E9482]">Tiến độ dịch hội thoại: {selectedEnc.progress_pct}%</div>
                </div>
              </div>

              {selectedEncCombatSummary && (
                <div className="mt-2.5 rounded-xl border border-[#382F4C] bg-[#120E1A] p-2.5 space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#D4AF6A]">
                      Phân loại mạch chiến đấu
                    </span>
                    <span
                      className={`inline-flex items-center rounded-full border px-2 py-0.2 text-[10px] font-extrabold ${selectedEncCombatSummary.pillClass}`}
                    >
                      {selectedEncCombatSummary.badgeVi}
                    </span>
                  </div>
                  <div className="text-[11.5px] font-bold text-[#FFF4DC]">{selectedEncCombatSummary.headlineVi}</div>
                  <p className="text-[11px] leading-snug text-[#B8AD99]">{selectedEncCombatSummary.descVi}</p>
                </div>
              )}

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
                    {showOrigEn ? 'Xem tiếng Việt' : 'Xem ghi chú gốc (EN)'}
                  </button>
                  {selectedEnc.is_curated === 0 && selectedEnc.primary_dialog_uuid && (
                    <button
                      onClick={handleRetranslateEncounter}
                      disabled={translatingCtx}
                      className="inline-flex items-center gap-1 rounded border border-purple-400/50 bg-purple-950/50 px-2 py-0.5 text-[10px] text-purple-200 hover:bg-purple-900/60 disabled:opacity-50"
                    >
                      {translatingCtx ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                      Dịch lại bằng AI
                    </button>
                  )}
                </div>
              )}

              {ctxErr && (
                <div className="mt-1.5 rounded border border-rose-500/40 bg-rose-950/40 px-2 py-1 text-[10px] text-rose-200">
                  {ctxErr}{' '}
                  {onOpenAiSettings && (
                    <button onClick={onOpenAiSettings} className="underline text-[#F0D08A] ml-1">
                      Cài đặt AI
                    </button>
                  )}
                </div>
              )}

              {selectedEnc.primary_dialog_uuid && (
                <div className="mt-3 space-y-1.5">
                  <button
                    onClick={() => walkToEncounter(selectedEnc, true)}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#D4AF6A] px-3 py-2 text-xs font-extrabold text-[#141018] hover:bg-[#E7C683]"
                  >
                    {selectedEnc.encounter_id === 'enc_camp_campfire' ? (
                      <>
                        <Moon className="h-3.5 w-3.5" /> Nghỉ dài tại Đống lửa (Mở sự kiện Đêm)
                      </>
                    ) : (
                      <>
                        <MessageSquare className="h-3.5 w-3.5" /> Đi tới Trò chuyện &amp; Dịch trực tiếp
                      </>
                    )}
                  </button>
                  <button
                    onClick={() => onOpenDialog(selectedEnc.primary_dialog_uuid, selectedEnc.approaches[0]?.entry_node_uuid)}
                    className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-[#3E354E] bg-[#1F1A29] px-3 py-1.5 text-[11px] font-semibold text-[#E5DAC5] hover:border-[#D4AF6A]"
                  >
                    <ExternalLink className="h-3 w-3" /> Mở sang tab Cây Hội Thoại đầy đủ
                  </button>
                </div>
              )}
            </div>

            {/* Clean D20 Settings */}
            <div className="rounded-xl border border-[#2E2738] bg-[#18151F] p-3 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#F0D08A]">
                <Dices className="h-4 w-4 text-purple-300" /> Xúc xắc D20 3D (Kiểm tra kỹ năng)
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <label className="text-[10px] text-[#A69C8A]">
                    Điểm cộng: <strong>{bonus >= 0 ? `+${bonus}` : bonus}</strong>
                  </label>
                  <input
                    type="range"
                    min={-2}
                    max={14}
                    value={bonus}
                    onChange={(e) => setBonus(Number(e.target.value))}
                    className="w-full accent-[#D4AF6A]"
                  />
                </div>
                <div>
                  <label className="text-[10px] text-[#A69C8A]">Trạng thái đổ</label>
                  <select
                    value={rollMode}
                    onChange={(e) => setRollMode(e.target.value as 'normal' | 'advantage' | 'disadvantage')}
                    className="mt-0.5 w-full rounded border border-[#3B3348] bg-[#0F0D13] px-1.5 py-1 text-[11px]"
                  >
                    <option value="normal">Bình thường</option>
                    <option value="advantage">Lợi thế (2d20 cao)</option>
                    <option value="disadvantage">Bất lợi (2d20 thấp)</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Story Approaches Separated Visually by Combat Phase (No Combat / Pre-Combat / Combat Start / Post-Combat) */}
            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#D4AF6A]">
                Mạch thoại trước / mở đầu / sau trận chiến ({selectedEnc.approaches.length})
              </div>
              {selectedEnc.approaches.map((ap) => {
                const res = diceResults[ap.id];
                const phaseKey: CombatPhaseKind =
                  (ap.combat_phase as CombatPhaseKind) || (ap.kind === 'combat' ? 'combat_start' : 'no_combat');
                const phaseMeta = COMBAT_PHASE_META[phaseKey] || COMBAT_PHASE_META.no_combat;
                const Icon =
                  ap.kind === 'combat'
                    ? Swords
                    : ap.kind === 'stealth'
                      ? EyeOff
                      : ap.kind === 'ambush' || ap.kind === 'trap'
                        ? ShieldAlert
                        : ap.kind === 'secret'
                          ? Sparkles
                          : MessageSquare;
                return (
                  <div key={ap.id} className="rounded-xl border border-[#322B3F] bg-[#17141E] p-3 text-xs space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-extrabold ${phaseMeta.pillClass}`}
                      >
                        {phaseMeta.badgeVi}
                      </span>
                      <span className="text-[10px] text-[#9E9482]">{phaseMeta.shortVi}</span>
                    </div>
                    <div className="font-semibold text-[#F3EAD8] inline-flex items-start gap-1.5">
                      <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D4AF6A]" />
                      <span>{ap.label}</span>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="rounded bg-purple-950/60 border border-purple-400/40 px-2 py-0.5 text-[10px] font-semibold text-purple-200">
                        {ap.check_label}
                      </span>
                      {ap.dc !== null && (
                        <button
                          onClick={() => open3dApproachRoll(ap.id, ap.label, ap.check_label, ap.dc!)}
                          className="inline-flex items-center gap-1 rounded bg-purple-700 px-2 py-0.5 text-[10px] font-bold text-white hover:bg-purple-600"
                        >
                          <Dices className="h-3 w-3" /> Đổ D20 ({calcChanceText(ap.dc)})
                        </button>
                      )}
                    </div>
                    {res && (
                      <div
                        className={`rounded px-2 py-1 text-[11px] font-semibold ${
                          res.success
                            ? 'bg-emerald-950/70 text-emerald-200 border border-emerald-500/40'
                            : 'bg-red-950/70 text-red-200 border border-red-500/40'
                        }`}
                      >
                        🎲 [{res.rolls.join(', ')}] {bonus >= 0 ? `+ ${bonus}` : `- ${Math.abs(bonus)}`} = {res.total} → {res.label}
                      </div>
                    )}
                    <div className="text-[11px] text-emerald-300/90">
                      <strong>Thành công:</strong> {ap.win}
                    </div>
                    {ap.lose && ap.lose !== '—' && (
                      <div className="text-[11px] text-rose-300/90">
                        <strong>Thất bại:</strong> {ap.lose}
                      </div>
                    )}
                    {ap.dialog_uuid && (
                      <button
                        onClick={() => walkToEncounter(selectedEnc, true, ap.dialog_uuid, ap.entry_node_uuid)}
                        className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-bold text-[#F0D08A] hover:underline"
                      >
                        Mở thoại giai đoạn này ({phaseMeta.shortVi}) →
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <div className="text-xs text-[#8E8473]">
            Chọn một cuốn sách hoặc nhân vật trên bản đồ 3D để đi bộ tới tương tác.
          </div>
        )}
        </aside>
      )}

      {/* Open Parchment Book Reader & Live Book Translator */}
      {readingBook && (
        <BookReaderModal
          book={readingBook}
          isCollected={collectedBookIds.has(readingBook.book_id)}
          onBookUpdated={(upd) => {
            setBooks((prev) => prev.map((b) => (b.book_id === upd.book_id ? upd : b)));
            setReadingBook(upd);
            if (selectedBook?.book_id === upd.book_id) setSelectedBook(upd);
          }}
          onTokensChanged={onTokensChanged}
          onClose={() => setReadingBook(null)}
        />
      )}

      {dice3dCtx && <Dice3DRoller ctx={dice3dCtx} />}
    </div>
  );
};
