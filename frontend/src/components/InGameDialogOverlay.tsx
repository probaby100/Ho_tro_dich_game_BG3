import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronRight,
  Copy,
  CornerUpLeft,
  Dices,
  Edit3,
  ExternalLink,
  Heart,
  HeartCrack,
  Info,
  Loader2,
  MessageSquare,
  RotateCcw,
  Save,
  User,
  Users,
  Volume2,
  VolumeX,
  Wand2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import {
  ATTITUDE_TIERS,
  findCompanionByUuid,
  GENDER_OPTIONS,
  getAttitudeTierMeta,
  getGenderSymbol,
  getPartyInterjectionCompanion,
  getPlayerPreset,
  isDialogNodeAllowedForPlayer,
  normalizeNpcGender,
  pickTaggedTextForPlayer,
  resolveLocalizedLineForGender,
  scoreCompanionRootGreeting,
  type CompanionAttitudeTier,
  type CompanionId,
  type DialogPartyContext,
  type PlayerGenderCode,
  type PlayerIdentity,
  type PlayerPreset,
} from '../data/playerOrigins';
import type {
  DialogNode,
  DialogSpeaker,
  DialogTreeResponse,
  MapEncounter,
  QaResult,
  StringItem,
} from '../types/bg3';
import {
  analyzeDialogCombatProfile,
  classifyActiveNodeCombatPhase,
  getChoiceCombatTag,
} from '../utils/combatPhase';
import { Dice3DRoller, type Dice3DRollContext } from './Dice3DRoller';

const GENDER_SLOTS_SHORT: { slot: number; code: string; labelVi: string }[] = [
  { slot: 0, code: 'M→F', labelVi: 'Nam nói với Nữ' },
  { slot: 1, code: 'M→X', labelVi: 'Nam nói với Trung tính' },
  { slot: 2, code: 'F→M', labelVi: 'Nữ nói với Nam' },
  { slot: 3, code: 'F→F', labelVi: 'Nữ nói với Nữ' },
  { slot: 4, code: 'F→X', labelVi: 'Nữ nói với Trung tính' },
  { slot: 5, code: 'X→M', labelVi: 'Trung tính nói với Nam' },
  { slot: 6, code: 'X→F', labelVi: 'Trung tính nói với Nữ' },
  { slot: 7, code: 'X→X', labelVi: 'Trung tính nói với Trung tính' },
];

interface Props {
  encounter: MapEncounter;
  dialogUuid: string;
  initialNodeUuid?: string;
  playerIdentity: PlayerIdentity;
  onChangePlayerIdentity: (next: PlayerIdentity) => void;
  partyCompanionIds: CompanionId[];
  companionAttitudes: Record<CompanionId, CompanionAttitudeTier>;
  onChangeCompanionAttitude: (cid: CompanionId, tier: CompanionAttitudeTier) => void;
  voiceEnabled: boolean;
  onToggleVoice: () => void;
  defaultBonus: number;
  defaultRollMode: 'normal' | 'advantage' | 'disadvantage';
  onOpenFullTree: (dialogUuid: string, nodeUuid?: string) => void;
  onTokensChanged?: () => void;
  onClose: () => void;
}

/** Safe inline BG3 rich-text renderer for <i>, <b>, <br>, and <LSTag ...>...</LSTag>. */
function renderBg3RichText(raw: string): React.ReactNode {
  if (!raw) return null;
  const tokenRe = /(<br\s*\/?>|<i>[\s\S]*?<\/i>|<b>[\s\S]*?<\/b>|<LSTag\b[^>]*>[\s\S]*?<\/LSTag>)/gi;
  const parts = raw.split(tokenRe);
  if (parts.length === 1) return raw;
  return parts.map((part, idx) => {
    if (!part) return null;
    if (/^<br\s*\/?>$/i.test(part)) {
      return <br key={idx} />;
    }
    const iMatch = part.match(/^<i>([\s\S]*?)<\/i>$/i);
    if (iMatch) {
      return (
        <em key={idx} className="italic opacity-95">
          {renderBg3RichText(iMatch[1])}
        </em>
      );
    }
    const bMatch = part.match(/^<b>([\s\S]*?)<\/b>$/i);
    if (bMatch) {
      return (
        <strong key={idx} className="font-bold">
          {renderBg3RichText(bMatch[1])}
        </strong>
      );
    }
    const lsMatch = part.match(/^<LSTag\b[^>]*>([\s\S]*?)<\/LSTag>$/i);
    if (lsMatch) {
      return (
        <span key={idx} className="font-semibold text-[#FFE099] underline decoration-[#D4AF6A]/60 underline-offset-2">
          {renderBg3RichText(lsMatch[1])}
        </span>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function stripBg3TagsPlain(raw: string): string {
  return raw
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/<\/?(?:i|b|LSTag)\b[^>]*>/gi, '')
    .trim();
}

function resolveAliasNode(tree: DialogTreeResponse, nd: DialogNode): DialogNode {
  if (nd.constructor === 'Alias' && nd.source_node_uuid && tree.nodes[nd.source_node_uuid]) {
    return tree.nodes[nd.source_node_uuid];
  }
  return nd;
}

function isRollGateNode(nd: DialogNode): boolean {
  return nd.constructor === 'ActiveRoll' || nd.constructor === 'PassiveRoll' || nd.roll_dc_value !== null;
}

function isPlayerOptionNode(nd: DialogNode): boolean {
  return (
    nd.constructor === 'TagQuestion' ||
    nd.speaker_uuid === 'player' ||
    (isRollGateNode(nd) && (nd.speaker_uuid === 'player' || nd.speaker_slot === 1))
  );
}

function hasSpokenText(
  tree: DialogTreeResponse,
  nd: DialogNode,
  preset: PlayerPreset,
  gender: PlayerGenderCode,
): boolean {
  const target = resolveAliasNode(tree, nd);
  const picked = pickTaggedTextForPlayer(target.tagged_texts, preset, gender, isPlayerOptionNode(nd));
  const h = picked?.handle || '';
  return Boolean(h && tree.strings[h]);
}

interface ExpandedOutgoing {
  nodes: DialogNode[];
  popRequested: boolean;
  popLevels: number;
  hasSilentEnd: boolean;
}

/**
 * Expand outgoing transitions from a BG3 dialog node following Larian's Dialog Engine rules,
 * filtered by the active Player Character Preset & Gender:
 *  - Jump (jump_target_point === 1 or null): jump TO target node itself.
 *  - Jump (jump_target_point === 2): jump TO target node's output pin (its children).
 *  - Silent bridge nodes (TagCinematic, Visual State, RollResult, Nested Dialog, etc.): traverse transparently.
 *  - Pop nodes: signal a Question Hub stack pop of pop_level levels.
 */
function expandOutgoingNodes(
  tree: DialogTreeResponse,
  fromNode: DialogNode,
  preset: PlayerPreset,
  gender: PlayerGenderCode,
  partyCtx?: DialogPartyContext,
): ExpandedOutgoing {
  const out: DialogNode[] = [];
  const seenOut = new Set<string>();
  const visited = new Set<string>();
  let popRequested = false;
  let popLevels = 0;
  let hasSilentEnd = false;

  const visitId = (uid: string, depth: number) => {
    if (depth > 14) return;
    const visitKey = `${uid}:${depth === 0 ? 'root' : 'step'}`;
    if (visited.has(visitKey)) return;
    visited.add(visitKey);

    const nd = tree.nodes[uid];
    if (!nd) return;

    if (depth > 0 && !isDialogNodeAllowedForPlayer(nd, preset, gender, partyCtx)) {
      return;
    }

    if (nd.constructor === 'Jump') {
      const targetId = nd.jump_target_uuid;
      if (!targetId || !tree.nodes[targetId]) return;
      if (nd.jump_target_point === 2) {
        const jTarget = tree.nodes[targetId];
        for (const cid of jTarget.children) {
          visitId(cid, depth + 1);
        }
      } else {
        visitId(targetId, depth + 1);
      }
      return;
    }

    if (nd.constructor === 'Pop') {
      popRequested = true;
      popLevels = Math.max(popLevels, nd.pop_level && nd.pop_level > 0 ? nd.pop_level : 1);
      return;
    }

    if (hasSpokenText(tree, nd, preset, gender) || isRollGateNode(nd)) {
      if (!seenOut.has(nd.node_uuid)) {
        seenOut.add(nd.node_uuid);
        out.push(nd);
      }
      return;
    }

    if (nd.children.length > 0) {
      for (const cid of nd.children) {
        visitId(cid, depth + 1);
      }
    } else if (nd.is_end) {
      hasSilentEnd = true;
    } else {
      popRequested = true;
      popLevels = Math.max(popLevels, nd.pop_level || 0);
    }
  };

  if (fromNode.constructor === 'Jump') {
    visitId(fromNode.node_uuid, 0);
  } else {
    for (const cid of fromNode.children) {
      visitId(cid, 1);
    }
  }

  return { nodes: out, popRequested, popLevels, hasSilentEnd };
}

function resolveRollOutcomeChildren(tree: DialogTreeResponse, rollNode: DialogNode): DialogNode[] {
  const res: DialogNode[] = [];
  for (const cid of rollNode.children) {
    const c = tree.nodes[cid];
    if (!c) continue;
    if (c.constructor === 'Jump' && c.jump_target_uuid && tree.nodes[c.jump_target_uuid]) {
      const jt = tree.nodes[c.jump_target_uuid];
      if (c.jump_target_point === 2) {
        for (const jcid of jt.children) {
          if (tree.nodes[jcid]) res.push(tree.nodes[jcid]);
        }
      } else {
        res.push(jt);
      }
    } else {
      res.push(c);
    }
  }
  return res;
}

function pickBestDialogStartNode(
  res: DialogTreeResponse,
  initialNodeUuid: string | undefined,
  preset: PlayerPreset,
  gender: PlayerGenderCode,
  partyCtx: DialogPartyContext,
  preferAttitudeGreeting: boolean,
): string {
  if (initialNodeUuid && res.nodes[initialNodeUuid]) {
    const initNd = res.nodes[initialNodeUuid];
    if (!hasSpokenText(res, initNd, preset, gender) && !isRollGateNode(initNd)) {
      const exp = expandOutgoingNodes(res, initNd, preset, gender, partyCtx);
      if (exp.nodes[0]) return exp.nodes[0].node_uuid;
    }
    return initialNodeUuid;
  }

  const resolveRootToSpoken = (rid: string): DialogNode | null => {
    const rn = res.nodes[rid];
    if (!rn || !isDialogNodeAllowedForPlayer(rn, preset, gender, partyCtx)) return null;
    if (hasSpokenText(res, rn, preset, gender) || isRollGateNode(rn)) return rn;
    const exp = expandOutgoingNodes(res, rn, preset, gender, partyCtx);
    return exp.nodes[0] || null;
  };

  if (preferAttitudeGreeting) {
    let bestSpokenId = '';
    let bestScore = -1;
    for (const rid of res.dialog.root_nodes) {
      const rn = res.nodes[rid];
      if (!rn) continue;
      const sc = scoreCompanionRootGreeting(rn);
      if (sc <= bestScore) continue;
      const spoken = resolveRootToSpoken(rid);
      if (spoken) {
        bestScore = sc;
        bestSpokenId = spoken.node_uuid;
        if (bestScore >= 2) break;
      }
    }
    if (bestSpokenId) return bestSpokenId;
  }

  for (const rid of res.dialog.root_nodes) {
    const spoken = resolveRootToSpoken(rid);
    if (spoken) return spoken.node_uuid;
  }

  return res.dialog.root_nodes.find((u) => res.nodes[u]) || Object.keys(res.nodes)[0] || '';
}

export const InGameDialogOverlay: React.FC<Props> = ({
  encounter,
  dialogUuid,
  initialNodeUuid,
  playerIdentity,
  onChangePlayerIdentity,
  partyCompanionIds,
  companionAttitudes,
  onChangeCompanionAttitude,
  voiceEnabled,
  onToggleVoice,
  defaultBonus,
  defaultRollMode,
  onOpenFullTree,
  onTokensChanged,
  onClose,
}) => {
  const playerPreset = useMemo(() => getPlayerPreset(playerIdentity.presetId), [playerIdentity.presetId]);
  const playerGender = playerPreset.lockedGender || playerIdentity.gender;
  const primaryCompanion = useMemo(() => findCompanionByUuid(encounter.speaker_uuid), [encounter.speaker_uuid]);
  const partyCtx: DialogPartyContext = useMemo(
    () => ({
      partyIds: partyCompanionIds,
      primaryNpcUuid: encounter.speaker_uuid || '',
      allowAllCampCompanions: encounter.encounter_id === 'enc_camp_campfire',
      attitudes: companionAttitudes,
    }),
    [partyCompanionIds, encounter.speaker_uuid, encounter.encounter_id, companionAttitudes],
  );

  // Real-time read-only Voice.pak audio controller
  const voiceAudioRef = useRef<HTMLAudioElement | null>(null);
  const [isPlayingVoice, setIsPlayingVoice] = useState(false);
  const [hasVoiceClip, setHasVoiceClip] = useState(false);
  const [voiceReplayNonce, setVoiceReplayNonce] = useState(0);

  const [tree, setTree] = useState<DialogTreeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeNodeId, setActiveNodeId] = useState('');
  const [history, setHistory] = useState<string[]>([]);
  const [lastSpokenPlayerNodeId, setLastSpokenPlayerNodeId] = useState('');
  const [edition, setEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [showEnSub, setShowEnSub] = useState(true);

  // Inline Live Subtitle Editor state
  const [editing, setEditing] = useState(false);
  const [showGender, setShowGender] = useState(false);
  const [draft100, setDraft100] = useState('');
  const [draft50, setDraft50] = useState('');
  const [draftGender, setDraftGender] = useState<{ vi100: Record<string, string>; vi50: Record<string, string> }>({
    vi100: {},
    vi50: {},
  });
  const [enabledGender, setEnabledGender] = useState<{ vi100: Record<string, boolean>; vi50: Record<string, boolean> }>({
    vi100: {},
    vi50: {},
  });
  const [qa, setQa] = useState<QaResult | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiErr, setAiErr] = useState('');

  // 3D D20 Check Modal inside Dialogue
  const [diceCtx, setDiceCtx] = useState<Dice3DRollContext | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setLastSpokenPlayerNodeId('');
    api
      .getDialogTree(dialogUuid)
      .then((res) => {
        if (!alive) return;
        setTree(res);
        const isInPartyDlg = Boolean(primaryCompanion) || /_inparty/i.test(res.dialog.name || '');
        const start = pickBestDialogStartNode(
          res,
          initialNodeUuid,
          playerPreset,
          playerGender,
          partyCtx,
          isInPartyDlg,
        );
        setActiveNodeId(start);
        setHistory(start ? [start] : []);
      })
      .catch(() => {})
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [dialogUuid, initialNodeUuid]);

  const activeNode: DialogNode | null = tree && activeNodeId ? tree.nodes[activeNodeId] ?? null : null;

  // When adjusting a companion's Attitude milestone right at their opening greeting, live-refresh the greeting root!
  const primaryCompAttitude = primaryCompanion ? companionAttitudes[primaryCompanion.id] || 'neutral' : null;
  useEffect(() => {
    if (!tree || initialNodeUuid || history.length > 1 || !primaryCompanion) return;
    const isInPartyDlg = Boolean(primaryCompanion) || /_inparty/i.test(tree.dialog.name || '');
    const nextStart = pickBestDialogStartNode(
      tree,
      undefined,
      playerPreset,
      playerGender,
      partyCtx,
      isInPartyDlg,
    );
    if (nextStart && nextStart !== activeNodeId) {
      setActiveNodeId(nextStart);
      setHistory([nextStart]);
    }
  }, [primaryCompAttitude]);

  const resolvedNode: DialogNode | null = useMemo(() => {
    if (!tree || !activeNode) return null;
    return resolveAliasNode(tree, activeNode);
  }, [tree, activeNode]);

  const activePickedTagged = useMemo(() => {
    if (!resolvedNode || !activeNode) return undefined;
    return pickTaggedTextForPlayer(
      resolvedNode.tagged_texts,
      playerPreset,
      playerGender,
      isPlayerOptionNode(activeNode),
    );
  }, [resolvedNode, activeNode, playerPreset, playerGender]);

  const activeHandle = activePickedTagged?.handle || '';
  const activeString: StringItem | null = activeHandle && tree ? tree.strings[activeHandle] ?? null : null;

  const resolveSpeaker = (uuid: string | null | undefined, slot: number): DialogSpeaker => {
    if (slot === -666 || uuid === 'narrator') {
      return {
        slot: -666,
        uuid: 'narrator',
        name_en: 'Narrator',
        name_vi: 'Người Dẫn Truyện',
        race: 'Dẫn chuyện',
        gender: 'Female',
        portrait_url: '',
        portrait_key: '',
      };
    }
    const foundSlot = tree?.dialog.speakers.find((s) => (uuid && s.uuid === uuid) || s.slot === slot);
    if (uuid === 'player' || (slot === 1 && (!foundSlot || foundSlot.uuid === 'player'))) {
      return {
        slot,
        uuid: 'player',
        name_en: playerPreset.shortVi,
        name_vi: `Bạn (${playerPreset.shortVi})`,
        race: `${getGenderSymbol(playerGender)} ${playerGender === 'F' ? 'Nữ' : playerGender === 'X' ? 'Trung tính' : 'Nam'}`,
        gender: playerGender === 'F' ? 'Female' : playerGender === 'M' ? 'Male' : 'Neutral',
        portrait_url: playerPreset.portraitUrl,
        portrait_key: '',
      };
    }
    return (
      foundSlot || {
        slot,
        uuid: uuid || '',
        name_en: encounter.title_en,
        name_vi: encounter.title_vi,
        race: encounter.speaker_race_vi || '',
        gender: encounter.speaker_gender || 'Neutral',
        portrait_url: encounter.portrait_url,
        portrait_key: '',
      }
    );
  };

  const speaker = activeNode ? resolveSpeaker(activeNode.speaker_uuid, activeNode.speaker_slot) : null;

  // Compute Speaker -> Listener gender pair for BG3 8-slot gender variant resolution
  const getNodeGenderPair = (nd: DialogNode): { spkG: PlayerGenderCode; lstG: PlayerGenderCode } => {
    const spk = resolveSpeaker(nd.speaker_uuid, nd.speaker_slot);
    const isPly = spk.uuid === 'player' || isPlayerOptionNode(nd);
    const spkG: PlayerGenderCode = isPly ? playerGender : normalizeNpcGender(spk.gender, spk.name_en || spk.name_vi);

    if (isPly) {
      // Player speaking to primary NPC
      const primaryNpc =
        tree?.dialog.speakers.find((s) => s.uuid && s.uuid !== 'player' && s.slot !== -666) || null;
      const lstG = normalizeNpcGender(
        primaryNpc?.gender || encounter.speaker_gender,
        primaryNpc?.name_en || primaryNpc?.name_vi || encounter.title_en,
      );
      return { spkG, lstG };
    }

    // NPC / Narrator speaking: check if listener_uuid points to another non-player NPC, otherwise talking to Player!
    if (nd.listener_uuid && nd.listener_uuid !== 'player') {
      const otherNpc = tree?.dialog.speakers.find((s) => s.uuid === nd.listener_uuid && s.uuid !== 'player');
      if (otherNpc) {
        return { spkG, lstG: normalizeNpcGender(otherNpc.gender, otherNpc.name_en || otherNpc.name_vi) };
      }
    }
    return { spkG, lstG: playerGender };
  };

  useEffect(() => {
    if (!activeString) {
      setDraft100('');
      setDraft50('');
      setDraftGender({ vi100: {}, vi50: {} });
      setEnabledGender({ vi100: {}, vi50: {} });
      setQa(null);
      return;
    }
    setDraft100(activeString.target_vi100 || '');
    setDraft50(activeString.target_vi50 || '');
    const gv100: Record<string, string> = {};
    const gv50: Record<string, string> = {};
    const en100: Record<string, boolean> = {};
    const en50: Record<string, boolean> = {};
    for (const [k, v] of Object.entries(activeString.gender_variants?.vi100 || {})) {
      if (typeof v === 'string' && v.trim() !== '') {
        gv100[k] = v;
        en100[k] = true;
      }
    }
    for (const [k, v] of Object.entries(activeString.gender_variants?.vi50 || {})) {
      if (typeof v === 'string' && v.trim() !== '') {
        gv50[k] = v;
        en50[k] = true;
      }
    }
    setDraftGender({ vi100: gv100, vi50: gv50 });
    setEnabledGender({ vi100: en100, vi50: en50 });
    setAiErr('');
  }, [activeString?.handle, edition]);

  const getNodeText = (nd: DialogNode): { vi: string; en: string; usedSlot: number; pairCode: string } => {
    if (!tree) return { vi: '', en: '', usedSlot: -1, pairCode: 'M→M' };
    const target = resolveAliasNode(tree, nd);
    const picked = pickTaggedTextForPlayer(target.tagged_texts, playerPreset, playerGender, isPlayerOptionNode(nd));
    const h = picked?.handle || '';
    const st = h ? tree.strings[h] : undefined;
    const en = st?.source_en || nd.logical_name || `[${nd.constructor}]`;
    const { spkG, lstG } = getNodeGenderPair(nd);
    const resolved = resolveLocalizedLineForGender(st, edition, spkG, lstG);
    return {
      vi: resolved.textVi || en,
      en,
      usedSlot: resolved.usedSlot,
      pairCode: resolved.pairCode,
    };
  };

  // Compute active Question Hub stack + resolved choices (including Larian is_end=0 Hub Return, PopLevels & Player Origin/Gender gates)
  const choiceState = useMemo(() => {
    if (!tree || !activeNode) {
      return {
        items: [] as { node: DialogNode; isRollGate: boolean; isPlayerChoice: boolean; alreadyAsked: boolean }[],
        fromHubReturn: false,
        isSingleContinue: false,
      };
    }

    const visitedSet = new Set(history);
    const direct = expandOutgoingNodes(tree, activeNode, playerPreset, playerGender, partyCtx);

    let rawNodes = direct.nodes;
    let fromHubReturn = false;

    if (rawNodes.length === 0 && (!activeNode.is_end || direct.popRequested) && !direct.hasSilentEnd) {
      const hubStack: DialogNode[] = [];
      for (const hid of history) {
        const hn = tree.nodes[hid];
        if (!hn) continue;
        const hexp = expandOutgoingNodes(tree, hn, playerPreset, playerGender, partyCtx);
        const hasPlayerOpts = hexp.nodes.some((c) => isPlayerOptionNode(c));
        if (hasPlayerOpts) {
          const existingIdx = hubStack.findIndex((x) => x.node_uuid === hn.node_uuid);
          if (existingIdx >= 0) {
            hubStack.splice(existingIdx + 1);
          } else {
            hubStack.push(hn);
          }
        }
      }

      if (hubStack.length > 0) {
        const popExtra = direct.popRequested
          ? Math.max(0, direct.popLevels)
          : activeNode.pop_level && activeNode.pop_level > 0
            ? activeNode.pop_level
            : 0;
        const hubIdx = Math.max(0, hubStack.length - 1 - popExtra);
        const targetHub = hubStack[hubIdx];
        if (targetHub && targetHub.node_uuid !== activeNode.node_uuid) {
          rawNodes = expandOutgoingNodes(tree, targetHub, playerPreset, playerGender, partyCtx).nodes;
          fromHubReturn = rawNodes.length > 0;
        }
      }
    }

    const items = rawNodes.map((cnode) => {
      const isRollGate = isRollGateNode(cnode);
      const isPlayerChoice = isPlayerOptionNode(cnode);
      const alreadyAsked = Boolean(cnode.show_once) && visitedSet.has(cnode.node_uuid);
      return { node: cnode, isRollGate, isPlayerChoice, alreadyAsked };
    });

    if (fromHubReturn) {
      items.sort((a, b) => Number(a.alreadyAsked) - Number(b.alreadyAsked));
    }

    const isSingleContinue =
      !fromHubReturn && items.length === 1 && !items[0].isPlayerChoice && !items[0].isRollGate;

    return { items, fromHubReturn, isSingleContinue };
  }, [tree, activeNode, history, playerPreset, playerGender, partyCtx]);

  const choices = choiceState.items;

  const advanceAfterRollOutcome = (rollNode: DialogNode, matchedOutcome: DialogNode) => {
    if (!tree) return;
    setLastSpokenPlayerNodeId('');
    if (hasSpokenText(tree, matchedOutcome, playerPreset, playerGender)) {
      setActiveNodeId(matchedOutcome.node_uuid);
      setHistory((prev) => [...prev, rollNode.node_uuid, matchedOutcome.node_uuid]);
      return;
    }
    const afterRoll = expandOutgoingNodes(tree, matchedOutcome, playerPreset, playerGender, partyCtx);
    if (afterRoll.nodes[0]) {
      const spoken = afterRoll.nodes[0];
      setActiveNodeId(spoken.node_uuid);
      setHistory((prev) => [...prev, rollNode.node_uuid, matchedOutcome.node_uuid, spoken.node_uuid]);
    } else {
      setActiveNodeId(matchedOutcome.node_uuid);
      setHistory((prev) => [...prev, rollNode.node_uuid, matchedOutcome.node_uuid]);
    }
  };

  const stepToNode = (target: DialogNode) => {
    if (!tree) return;
    setEditing(false);

    if (isRollGateNode(target) && target.roll_dc_value !== null) {
      const txt = getNodeText(target);
      const skillName = target.roll_skill || target.roll_ability || 'Kiểm tra Kỹ năng';
      setDiceCtx({
        title: `[${skillName}] — DC ${target.roll_dc_value}`,
        subtitle: stripBg3TagsPlain(txt.vi),
        dc: target.roll_dc_value,
        bonus: defaultBonus,
        mode: defaultRollMode,
        rollFn: (dc, b, m) => api.simulateDice(dc, b, m),
        onClose: () => {
          setDiceCtx(null);
          setLastSpokenPlayerNodeId('');
          setActiveNodeId(target.node_uuid);
          setHistory((prev) => [...prev, target.node_uuid]);
        },
        onComplete: (res) => {
          setDiceCtx(null);
          const resultChildren = resolveRollOutcomeChildren(tree, target);
          const matched =
            resultChildren.find((n) => (res.success ? n.roll_success === 1 : n.roll_success === 0)) ||
            resultChildren[0];
          if (matched) {
            advanceAfterRollOutcome(target, matched);
          } else {
            setActiveNodeId(target.node_uuid);
            setHistory((prev) => [...prev, target.node_uuid]);
          }
        },
      });
      return;
    }

    if (isPlayerOptionNode(target) && !isRollGateNode(target) && !target.is_end) {
      const afterQ = expandOutgoingNodes(tree, target, playerPreset, playerGender, partyCtx);
      if (afterQ.nodes.length === 1 && !isPlayerOptionNode(afterQ.nodes[0]) && !isRollGateNode(afterQ.nodes[0])) {
        const npcReply = afterQ.nodes[0];
        setLastSpokenPlayerNodeId(target.node_uuid);
        setActiveNodeId(npcReply.node_uuid);
        setHistory((prev) => [...prev, target.node_uuid, npcReply.node_uuid]);
        return;
      }
    }

    setLastSpokenPlayerNodeId('');
    setActiveNodeId(target.node_uuid);
    setHistory((prev) => [...prev, target.node_uuid]);
  };

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const tag = document.activeElement?.tagName.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || diceCtx) return;
      if ((ev.key === ' ' || ev.key === 'Enter') && choiceState.isSingleContinue && choices[0]) {
        ev.preventDefault();
        stepToNode(choices[0].node);
      } else if (ev.key >= '1' && ev.key <= '9') {
        const idx = Number(ev.key) - 1;
        if (choices[idx]) {
          ev.preventDefault();
          stepToNode(choices[idx].node);
        }
      } else if (ev.key.toLowerCase() === 'e' && activeString) {
        ev.preventDefault();
        setEditing((v) => !v);
      } else if (ev.key === 'Escape') {
        if (editing) setEditing(false);
        else onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [choices, choiceState.isSingleContinue, editing, activeString, diceCtx]);

  const curDraft = edition === 'vi50' ? draft50 : draft100;
  const activeGenderCount = GENDER_SLOTS_SHORT.filter(
    (g) => Boolean(enabledGender[edition]?.[String(g.slot)]) && Boolean((draftGender[edition]?.[String(g.slot)] || '').trim()),
  ).length;

  const handleDraftChange = (val: string) => {
    if (edition === 'vi50') setDraft50(val);
    else setDraft100(val);
    if (activeString) {
      api
        .validateString({
          handle: activeString.handle,
          source_en: activeString.source_en,
          target_vi: val,
          string_type: activeString.string_type,
          version: activeString.version,
        })
        .then((r) => setQa(r.qa))
        .catch(() => {});
    }
  };

  const handleToggleSlot = (slotIdx: number, checked: boolean) => {
    const key = String(slotIdx);
    const baseText = edition === 'vi50' ? draft50 : draft100;
    setEnabledGender((prev) => ({ ...prev, [edition]: { ...prev[edition], [key]: checked } }));
    setDraftGender((prev) => {
      const nextEd = { ...(prev[edition] || {}) };
      if (checked) {
        if (!nextEd[key] && baseText) nextEd[key] = baseText;
      } else {
        delete nextEd[key];
      }
      return { ...prev, [edition]: nextEd };
    });
  };

  const handleSaveLive = async () => {
    if (!activeString || !tree) return;
    setSaving(true);
    try {
      const cleanGender: { vi100: Record<string, string>; vi50: Record<string, string> } = { vi100: {}, vi50: {} };
      for (const ed of ['vi100', 'vi50'] as const) {
        for (const [k, v] of Object.entries(draftGender[ed] || {})) {
          if (enabledGender[ed]?.[k] && v.trim() !== '') cleanGender[ed][k] = v;
        }
      }
      const updated = await api.updateString(activeString.handle, {
        target_vi100: draft100,
        target_vi50: draft50,
        gender_variants: cleanGender,
        review_state: 'human_reviewed',
        status: 'reviewed',
        clear_ai_suggest_edition: edition,
        action_type: 'edit',
      });
      setTree((prev) => (prev ? { ...prev, strings: { ...prev.strings, [updated.handle]: updated } } : prev));
      setQa(edition === 'vi50' ? updated.qa_vi50 ?? null : updated.qa_vi100 ?? null);
      setToast('Đã lưu bản dịch!');
      setTimeout(() => setToast(''), 2000);
    } finally {
      setSaving(false);
    }
  };

  const handleAiSuggestLive = async () => {
    if (!activeString || !tree) return;
    setAiLoading(true);
    setAiErr('');
    try {
      const res = await api.aiSuggest({
        handle: activeString.handle,
        edition,
        dialog_uuid: tree.dialog.dialog_uuid,
        node_uuid: activeNodeId,
        history_node_ids: history,
      });
      if (res.suggested_text) {
        handleDraftChange(res.suggested_text);
        setEditing(true);
      }
      onTokensChanged?.();
    } catch (e) {
      setAiErr(e instanceof Error ? e.message : String(e));
    } finally {
      setAiLoading(false);
    }
  };

  const goBack = () => {
    if (history.length <= 1) return;
    setLastSpokenPlayerNodeId('');
    setEditing(false);
    const next = history.slice(0, -1);
    setHistory(next);
    setActiveNodeId(next[next.length - 1]);
  };

  const focusEditPlayerLine = () => {
    if (!lastSpokenPlayerNodeId || !tree?.nodes[lastSpokenPlayerNodeId]) return;
    const idx = history.lastIndexOf(lastSpokenPlayerNodeId);
    if (idx >= 0) {
      setHistory(history.slice(0, idx + 1));
    }
    setActiveNodeId(lastSpokenPlayerNodeId);
    setLastSpokenPlayerNodeId('');
    setEditing(true);
  };

  const lastPlayerNode =
    lastSpokenPlayerNodeId && tree?.nodes[lastSpokenPlayerNodeId] ? tree.nodes[lastSpokenPlayerNodeId] : null;
  const lastPlayerTxt = lastPlayerNode ? getNodeText(lastPlayerNode) : null;

  // Resolve live subtitle with gender variant slot awareness
  const activeSubtitleInfo = useMemo(() => {
    if (!activeNode) return { text: '', usedSlot: -1, pairCode: 'M→M' };
    if (!activeString) {
      return {
        text: `[${activeNode.constructor}${activeNode.logical_name ? `: ${activeNode.logical_name}` : ''}]`,
        usedSlot: -1,
        pairCode: 'M→M',
      };
    }
    const { spkG, lstG } = getNodeGenderPair(activeNode);
    const activeSlots = Object.fromEntries(
      Object.entries(draftGender[edition] || {}).filter(([k, v]) => enabledGender[edition]?.[k] && v.trim() !== ''),
    );
    const baseDraft = (edition === 'vi50' ? draft50 || draft100 : draft100) || activeString.source_en;
    const resolved = resolveLocalizedLineForGender(activeString, edition, spkG, lstG, baseDraft, activeSlots);
    return {
      text: resolved.textVi,
      usedSlot: resolved.usedSlot,
      pairCode: resolved.pairCode,
    };
  }, [activeNode, activeString, edition, draft100, draft50, draftGender, enabledGender, playerGender, playerPreset]);

  const portraitSrc =
    speaker?.uuid === 'narrator'
      ? ''
      : speaker?.uuid === 'player'
        ? playerPreset.portraitUrl
        : speaker?.portrait_url || encounter.portrait_url;

  const activePartyCompanion = useMemo(
    () => (activeNode ? getPartyInterjectionCompanion(activeNode, partyCtx) : null),
    [activeNode, partyCtx],
  );

  const combatProfile = useMemo(() => analyzeDialogCombatProfile(tree), [tree]);
  const activeCombatInfo = useMemo(
    () => classifyActiveNodeCombatPhase(combatProfile, activeNode, history),
    [combatProfile, activeNode, history],
  );

  // Play real-time NPC / Narrator / Companion voice clip directly from Voice.pak whenever active spoken line changes
  useEffect(() => {
    const stopAudio = () => {
      if (voiceAudioRef.current) {
        try {
          voiceAudioRef.current.onplaying = null;
          voiceAudioRef.current.onended = null;
          voiceAudioRef.current.onerror = null;
          voiceAudioRef.current.pause();
          voiceAudioRef.current.src = '';
        } catch {
          // ignore
        }
        voiceAudioRef.current = null;
      }
      setIsPlayingVoice(false);
    };

    stopAudio();
    if (!activeHandle || !activeNode) {
      setHasVoiceClip(false);
      return;
    }

    // Silent player menu questions have no recorded NPC voice clip in Voice.pak
    const isSilentPlayerMenuOption =
      activeNode.constructor === 'TagQuestion' &&
      (!activeNode.speaker_uuid || activeNode.speaker_uuid === 'player');
    if (isSilentPlayerMenuOption) {
      setHasVoiceClip(false);
      return;
    }

    if (!voiceEnabled) {
      return;
    }

    const voiceSpkUuid =
      activeNode.speaker_slot === -666 || speaker?.uuid === 'narrator'
        ? 'narrator'
        : activeNode.speaker_uuid === 'player' && playerPreset.isOriginCompanion
          ? playerPreset.uuid
          : activeNode.speaker_uuid || '';

    const audio = new Audio(api.getVoiceLineUrl(activeHandle, voiceSpkUuid, activeSubtitleInfo.usedSlot));
    voiceAudioRef.current = audio;
    audio.onplaying = () => {
      setIsPlayingVoice(true);
      setHasVoiceClip(true);
    };
    audio.onended = () => {
      setIsPlayingVoice(false);
    };
    audio.onerror = () => {
      setIsPlayingVoice(false);
      setHasVoiceClip(false);
    };
    audio.play().catch(() => {
      setIsPlayingVoice(false);
    });

    return () => {
      stopAudio();
    };
  }, [activeNodeId, activeHandle, voiceEnabled, voiceReplayNonce]);

  return (
    <div className="absolute inset-0 z-50 flex flex-col justify-end overflow-y-auto bg-gradient-to-t from-[#08060C] via-[#0D0A14]/82 to-[#0B0912]/40 p-4 backdrop-blur-[2px]">
      <div className="mx-auto w-full max-w-3xl space-y-2.5">
        {/* Full-text "Bạn vừa nói" strip when player choice auto-stepped to NPC reply */}
        {lastPlayerNode && lastPlayerTxt && (
          <div className="flex items-start justify-between gap-3 rounded-xl border border-[#D4AF6A]/35 bg-[#171222]/92 px-3.5 py-2 text-xs text-[#DFD3BE] shadow">
            <div className="min-w-0 flex-1 flex items-start gap-1.5 leading-relaxed whitespace-pre-wrap break-words">
              {playerPreset.portraitUrl && (
                <img
                  src={playerPreset.portraitUrl}
                  alt={playerPreset.shortVi}
                  className="mt-0.5 h-4 w-4 shrink-0 rounded-full object-cover border border-[#D4AF6A]/60"
                />
              )}
              <div>
                <span className="font-bold text-[#F0D08A]">
                  {playerPreset.shortVi} ({getGenderSymbol(playerGender)}) vừa chọn:{' '}
                </span>
                <span className="text-[#FFF6E5]">{renderBg3RichText(lastPlayerTxt.vi)}</span>
              </div>
            </div>
            <button
              type="button"
              onClick={focusEditPlayerLine}
              className="shrink-0 inline-flex items-center gap-1 rounded-lg border border-[#D4AF6A]/50 bg-[#261F34] px-2 py-0.5 text-[10px] font-semibold text-[#FFE4A8] hover:bg-[#342A47]"
            >
              <Edit3 className="h-3 w-3" /> Sửa câu người chơi
            </button>
          </div>
        )}

        {/* Clean Speaker Card + Top Actions (including live Player Gender Switcher & Real-Time Voice Controls) */}
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div className="flex items-center gap-3 rounded-2xl border border-[#D4AF6A]/55 bg-[#15111F]/95 px-3.5 py-2.5 shadow-xl">
            <div
              className={`h-14 w-14 shrink-0 overflow-hidden rounded-xl border-2 bg-[#1F192D] flex items-center justify-center transition ${
                isPlayingVoice
                  ? 'border-emerald-300 ring-2 ring-emerald-400/50 shadow-[0_0_16px_rgba(52,211,153,0.55)]'
                  : 'border-[#D4AF6A]'
              }`}
            >
              {portraitSrc ? (
                <img src={portraitSrc} alt={speaker?.name_vi || encounter.title_vi} className="h-full w-full object-cover" />
              ) : (
                <User className="h-7 w-7 text-[#D4AF6A]" />
              )}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-display text-base font-extrabold text-[#FFE4A8]">
                  {speaker?.name_vi || encounter.title_vi}
                </span>
                {speaker?.race && <span className="text-xs text-[#B5A995]">• {speaker.race}</span>}
                {isPlayingVoice && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-950/90 border border-emerald-400/50 px-2 py-0.5 text-[10px] font-bold text-emerald-200">
                    <Volume2 className="h-3 w-3 animate-pulse text-emerald-300" /> Đang nói
                  </span>
                )}
                {activePartyCompanion && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-950/90 border border-amber-400/50 px-2 py-0.5 text-[10px] font-bold text-amber-200">
                    <Users className="h-3 w-3 text-amber-300" /> Đồng đội trong nhóm
                  </span>
                )}
                {activeNode?.emotion && activeNode.emotion !== 'Default' && (
                  <span className="rounded-md bg-amber-950/80 border border-amber-500/40 px-2 py-0.5 text-[10px] font-semibold text-amber-200">
                    {activeNode.emotion}
                  </span>
                )}
              </div>
              {activeNode && activeNode.approval_deltas.length > 0 ? (
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {activeNode.approval_deltas.map((ad, i) => (
                    <span
                      key={i}
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        ad.delta > 0 ? 'bg-emerald-950/90 text-emerald-300' : 'bg-rose-950/90 text-rose-300'
                      }`}
                    >
                      {ad.delta > 0 ? <Heart className="h-3 w-3" /> : <HeartCrack className="h-3 w-3" />}
                      {ad.companion} {ad.delta > 0 ? `+${ad.delta}` : ad.delta}
                    </span>
                  ))}
                </div>
              ) : (
                <div className="mt-0.5 text-[11px] text-[#8E8473]">
                  Vai người chơi: <strong className="text-[#DFD3BE]">{playerPreset.shortVi}</strong> ({getGenderSymbol(playerGender)} • Cặp xưng hô: {activeSubtitleInfo.pairCode})
                </div>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {/* Live Companion Attitude Switcher right inside Companion Dialogue! */}
            {(primaryCompanion || activePartyCompanion) && (() => {
              const targetComp = activePartyCompanion || primaryCompanion!;
              const curTier = companionAttitudes[targetComp.id] || 'neutral';
              const tierMeta = getAttitudeTierMeta(curTier);
              return (
                <label
                  className={`inline-flex items-center gap-1 rounded-xl border px-2 py-1 text-[11px] font-bold ${tierMeta.pillClass}`}
                  title={`Chỉnh mốc thái độ / thiện cảm hiện tại với ${targetComp.shortVi} để mở khóa lời chào & nhánh thoại tương ứng`}
                >
                  <span>Thái độ {targetComp.shortVi}:</span>
                  <select
                    value={curTier}
                    onChange={(e) => onChangeCompanionAttitude(targetComp.id, e.target.value as CompanionAttitudeTier)}
                    className="rounded bg-black/35 px-1.5 py-0.5 text-[11px] font-extrabold text-[#FFF6E5] focus:outline-none cursor-pointer"
                  >
                    {ATTITUDE_TIERS.map((t) => (
                      <option key={t.id} value={t.id} className="bg-[#15111F] text-[#FFF6E5]">
                        {t.labelVi}
                      </option>
                    ))}
                  </select>
                </label>
              );
            })()}

            {/* Quick Player Gender Toggle right inside dialogue for live Slot testing */}
            {!playerPreset.lockedGender && (
              <div
                className="inline-flex items-center rounded-xl border border-[#3B3348] bg-[#181422]/95 p-0.5 text-[11px]"
                title="Đổi giới tính người chơi để kiểm tra trực tiếp biến thể xưng hô (Slot 0..7)"
              >
                {GENDER_OPTIONS.map((g) => (
                  <button
                    key={g.code}
                    type="button"
                    onClick={() => onChangePlayerIdentity({ presetId: playerPreset.id, gender: g.code })}
                    className={`rounded-lg px-2 py-1 font-bold transition ${
                      playerGender === g.code
                        ? 'bg-[#D4AF6A] text-[#141018]'
                        : 'text-[#BFB4A0] hover:text-[#FFE4A8]'
                    }`}
                  >
                    {g.symbol} {g.shortVi}
                  </button>
                ))}
              </div>
            )}

            <button
              type="button"
              onClick={onToggleVoice}
              title={
                voiceEnabled
                  ? 'Đang bật giọng nói NPC thời gian thực từ Voice.pak (bấm để tắt tiếng)'
                  : 'Đang tắt giọng nói NPC (bấm để bật nghe giọng thật từ Voice.pak)'
              }
              className={`inline-flex items-center gap-1 rounded-xl border px-2.5 py-1.5 text-xs font-semibold transition ${
                voiceEnabled
                  ? 'border-emerald-400/60 bg-emerald-950/75 text-emerald-200 hover:border-emerald-300'
                  : 'border-[#3B3348] bg-[#181422]/95 text-[#9E9482] hover:border-[#D4AF6A]'
              }`}
            >
              {voiceEnabled ? <Volume2 className="h-3.5 w-3.5 text-emerald-300" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span>{voiceEnabled ? 'Giọng NPC' : 'Tắt tiếng'}</span>
            </button>

            {voiceEnabled && hasVoiceClip && (
              <button
                type="button"
                onClick={() => setVoiceReplayNonce((n) => n + 1)}
                title="Phát lại giọng nói của câu thoại hiện tại"
                className="inline-flex items-center gap-1 rounded-xl border border-[#3B3348] bg-[#181422]/95 px-2.5 py-1.5 text-xs text-[#DFD3BE] hover:border-[#D4AF6A] hover:text-[#FFE4A8]"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Nghe lại
              </button>
            )}

            <button
              onClick={goBack}
              disabled={history.length <= 1}
              className="inline-flex items-center gap-1 rounded-xl border border-[#3B3348] bg-[#181422]/95 px-3 py-1.5 text-xs text-[#D8CCB6] hover:border-[#D4AF6A] disabled:opacity-40"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Lùi lại
            </button>
            <button
              onClick={() => setEdition(edition === 'vi100' ? 'vi50' : 'vi100')}
              className="rounded-xl border border-[#D4AF6A]/60 bg-[#251E32]/95 px-3 py-1.5 text-xs font-semibold text-[#F5D999]"
            >
              {edition === 'vi100' ? 'Bản 100' : 'Bản 50'}
            </button>
            <button
              onClick={() => setShowEnSub((v) => !v)}
              className={`rounded-xl border px-2.5 py-1.5 text-xs ${
                showEnSub ? 'border-sky-400/50 bg-sky-950/60 text-sky-200' : 'border-[#3B3348] bg-[#181422]/95 text-[#9E9482]'
              }`}
            >
              Câu gốc EN
            </button>
            {activeString && (
              <button
                onClick={() => setEditing((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                  editing
                    ? 'border-[#D4AF6A] bg-[#D4AF6A] text-[#141018]'
                    : 'border-[#D4AF6A]/70 bg-[#2A2218]/95 text-[#FFE4A8] hover:bg-[#3A2E1E]'
                }`}
              >
                <Edit3 className="h-3.5 w-3.5" /> {editing ? 'Ẩn khung sửa' : 'Sửa câu này (E)'}
              </button>
            )}
            <button
              onClick={() => onOpenFullTree(dialogUuid, activeNodeId)}
              title="Mở trong tab Cây Hội Thoại đầy đủ"
              className="rounded-xl border border-[#3B3348] bg-[#181422]/95 p-2 text-[#CFC4B0] hover:border-[#D4AF6A]"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={onClose}
              title="Đóng hội thoại quay về bản đồ (Esc)"
              className="inline-flex items-center gap-1 rounded-xl border border-[#463B58] bg-[#181422]/95 px-2.5 py-1.5 text-xs font-semibold text-[#E3D8C3] hover:border-rose-400 hover:text-rose-200"
            >
              <X className="h-3.5 w-3.5" /> Đóng
            </button>
          </div>
        </div>

        {/* Clean Spoken Subtitle Box */}
        {loading ? (
          <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#342C44] bg-[#130F1B]/95 p-6 text-xs text-[#CFC4B0]">
            <Loader2 className="h-4 w-4 animate-spin text-[#D4AF6A]" /> Đang mở hội thoại...
          </div>
        ) : (
          <div className="rounded-2xl border border-[#D4AF6A]/50 bg-[#130F1C]/95 px-5 py-4 shadow-2xl">
            {/* Intuitive 4-Phase Combat Context Banner (No Combat / Pre-Combat / Combat Start / Post-Combat) */}
            <div
              className={`mb-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 py-1.5 text-[11px] ${activeCombatInfo.meta.bannerClass}`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10.5px] font-extrabold ${activeCombatInfo.meta.pillClass}`}
                >
                  {activeCombatInfo.resolvedPeacefullyFromStandoff
                    ? '🕊️ Đã hóa giải — Không giao tranh'
                    : activeCombatInfo.meta.badgeVi}
                </span>
                <span className="font-semibold">
                  {activeCombatInfo.resolvedPeacefullyFromStandoff
                    ? 'Nhánh hòa bình sau đối đầu'
                    : activeCombatInfo.meta.fullTitleVi}
                </span>
              </div>
              {activeCombatInfo.phase === 'pre_combat' && activeCombatInfo.combatBranchesCount > 0 && (
                <span className="rounded bg-black/30 px-2 py-0.5 text-[10px] font-semibold opacity-90">
                  {activeCombatInfo.combatBranchesCount} nhánh có thể châm ngòi đánh nhau
                </span>
              )}
            </div>
            <div className="mb-2 text-[11px] leading-snug text-[#BFB4A0]">
              {activeCombatInfo.customSubtitleVi || activeCombatInfo.meta.guideVi}
            </div>

            {activeSubtitleInfo.usedSlot >= 0 && (
              <div className="mb-1.5 inline-flex items-center gap-1.5 rounded-full border border-amber-400/45 bg-amber-950/60 px-2.5 py-0.5 text-[10px] font-bold text-amber-200">
                <span>Đang hiển thị biến thể xưng hô theo giới tính: {activeSubtitleInfo.pairCode} (Slot {activeSubtitleInfo.usedSlot})</span>
              </div>
            )}
            <div className="text-[15px] font-medium leading-relaxed whitespace-pre-wrap break-words text-[#FFF7E8]">
              {renderBg3RichText(activeSubtitleInfo.text)}
            </div>
            {showEnSub && activeString && activeString.source_en !== activeSubtitleInfo.text && (
              <div className="mt-1.5 text-xs italic leading-relaxed whitespace-pre-wrap break-words text-[#A39885]">
                {renderBg3RichText(activeString.source_en)}
              </div>
            )}

            {activeNode?.roll_dc_value !== null && activeNode && (
              <div className="mt-3">
                <button
                  onClick={() => stepToNode(activeNode)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-purple-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-purple-600"
                >
                  <Dices className="h-4 w-4" /> Đổ xúc xắc D20 ({activeNode.roll_skill || activeNode.roll_ability || 'Kiểm tra'} DC{' '}
                  {activeNode.roll_dc_value})
                </button>
              </div>
            )}

            {/* Inline Live Translation Drawer */}
            {editing && activeString && (
              <div className="mt-3.5 space-y-2 border-t border-[#2E273D] pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-[#F0D08A]">
                      Sửa trực tiếp ({edition === 'vi100' ? 'Bản 100' : 'Bản 50'})
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowGender((v) => !v)}
                      className={`rounded border px-2 py-0.5 text-[10px] ${
                        showGender || activeGenderCount > 0
                          ? 'border-[#D4AF6A]/70 bg-[#2A2218] text-[#F5D999]'
                          : 'border-[#3B3348] bg-[#1C1726] text-[#C8BEA8]'
                      }`}
                    >
                      Biến thể giới tính ({activeGenderCount}/8)
                    </button>
                    <button
                      type="button"
                      onClick={handleAiSuggestLive}
                      disabled={aiLoading}
                      className="inline-flex items-center gap-1 rounded border border-purple-400/60 bg-purple-950/60 px-2 py-0.5 text-[10px] font-semibold text-purple-200 hover:bg-purple-900/70 disabled:opacity-50"
                    >
                      {aiLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
                      Gợi ý AI
                    </button>
                  </div>
                  <div className="flex items-center gap-2">
                    {qa && (
                      <span className={`text-[10px] font-semibold ${qa.ok ? 'text-emerald-300' : 'text-rose-300'}`}>
                        {qa.ok ? '✓ Tag chuẩn' : '⚠ Lỗi thẻ XML'} • {qa.ratio.toFixed(2)}×
                      </span>
                    )}
                    {toast && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-300">
                        <CheckCircle2 className="h-3.5 w-3.5" /> {toast}
                      </span>
                    )}
                  </div>
                </div>

                <textarea
                  rows={2}
                  value={curDraft}
                  onChange={(e) => handleDraftChange(e.target.value)}
                  onKeyDown={(e) => {
                    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
                      e.preventDefault();
                      handleSaveLive();
                    }
                  }}
                  placeholder="Nhập bản dịch Mặc định (M→M) tiếng Việt tại đây (Ctrl+S để lưu ngay)..."
                  className="w-full rounded-xl border border-[#4D4163] bg-[#0B0910] px-3 py-2 text-xs leading-relaxed text-[#FFF6E5] focus:border-[#D4AF6A] focus:outline-none"
                />

                {showGender && (
                  <div className="max-h-40 overflow-y-auto rounded-xl border border-[#382F49] bg-[#0E0B14] p-2.5 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-[10px] text-[#BFB4A0]">
                      <Info className="h-3 w-3 text-[#F0D08A] shrink-0" />
                      <span>
                        Ô trên là <strong>Mặc định (Nam → Nam)</strong>. Hiện tại cặp xưng hô đang là{' '}
                        <strong className="text-[#FFE4A8]">{activeSubtitleInfo.pairCode}</strong>.
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                      {GENDER_SLOTS_SHORT.map((g) => {
                        const k = String(g.slot);
                        const on = Boolean(enabledGender[edition]?.[k]);
                        const isCurrentPair = g.code === activeSubtitleInfo.pairCode;
                        return (
                          <div
                            key={g.slot}
                            className={`rounded border p-1.5 ${
                              isCurrentPair
                                ? 'border-[#D4AF6A]/80 bg-[#221A2E]'
                                : 'border-[#2C253A] bg-[#14101C]'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1">
                              <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#EFE4CF] cursor-pointer">
                                <input
                                  type="checkbox"
                                  checked={on}
                                  onChange={(e) => handleToggleSlot(g.slot, e.target.checked)}
                                  className="accent-[#D4AF6A]"
                                />
                                {g.labelVi} <span className="font-mono text-[9px] text-[#9E9482]">({g.code})</span>
                              </label>
                              {on && curDraft && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setDraftGender((prev) => ({
                                      ...prev,
                                      [edition]: { ...(prev[edition] || {}), [k]: curDraft },
                                    }))
                                  }
                                  className="inline-flex items-center gap-0.5 text-[9px] text-[#D4AF6A] hover:underline"
                                >
                                  <Copy className="h-2.5 w-2.5" /> Chép
                                </button>
                              )}
                            </div>
                            {on && (
                              <input
                                value={draftGender[edition]?.[k] || ''}
                                onChange={(e) =>
                                  setDraftGender((prev) => ({
                                    ...prev,
                                    [edition]: { ...(prev[edition] || {}), [k]: e.target.value },
                                  }))
                                }
                                className="mt-1 w-full rounded border border-[#3E3550] bg-[#0B0910] px-2 py-1 text-[11px] text-[#FFF6E5]"
                              />
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {aiErr && (
                  <div className="flex items-center gap-1.5 rounded bg-rose-950/60 px-2.5 py-1 text-[11px] text-rose-200">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" /> {aiErr}
                  </div>
                )}

                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={handleSaveLive}
                    disabled={saving}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#D4AF6A] px-4 py-1.5 text-xs font-extrabold text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
                  >
                    <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu...' : 'Lưu & Duyệt (Ctrl+S)'}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Dialogue Continuation / Numbered Player Choices — Full unwrapped text, zero ellipsis truncation! */}
        {!loading && (
          <div className="max-h-64 overflow-y-auto rounded-2xl border border-[#342C44] bg-[#100D18]/95 p-2.5 space-y-1 shadow-xl">
            {choiceState.fromHubReturn && (
              <div className="flex items-center gap-1.5 px-3 pt-0.5 pb-1 text-[11px] font-semibold text-[#D4AF6A]">
                <CornerUpLeft className="h-3.5 w-3.5" />
                <span>Tiếp tục cuộc trò chuyện (chọn hành động / câu hỏi tiếp theo):</span>
              </div>
            )}

            {choices.length === 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 text-xs text-[#DFD3BE]">
                <span className="font-semibold">{activeCombatInfo.meta.exitMessageVi}</span>
                <div className="flex items-center gap-2">
                  {history.length > 1 && (
                    <button onClick={goBack} className="text-[#F0D08A] hover:underline">
                      ← Thử lựa chọn khác
                    </button>
                  )}
                  <button
                    onClick={onClose}
                    className="rounded-xl bg-[#D4AF6A] px-3.5 py-1.5 text-xs font-bold text-[#141018] hover:bg-[#E7C683]"
                  >
                    Quay lại bản đồ
                  </button>
                </div>
              </div>
            ) : choiceState.isSingleContinue ? (
              (() => {
                const cnode = choices[0].node;
                const txt = getNodeText(cnode);
                const nextSpk = resolveSpeaker(cnode.speaker_uuid, cnode.speaker_slot);
                const nextPartyComp = getPartyInterjectionCompanion(cnode, partyCtx);
                const nextCombatTag = getChoiceCombatTag(combatProfile, activeCombatInfo.phase, cnode);
                return (
                  <button
                    onClick={() => stepToNode(cnode)}
                    className="group flex w-full items-start justify-between gap-3 rounded-xl border border-[#D4AF6A]/45 bg-[#1B1528] px-3.5 py-2.5 text-left text-[13px] transition hover:border-[#D4AF6A] hover:bg-[#261E37]"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold text-[#F0D08A]">
                        <MessageSquare className="h-3.5 w-3.5 shrink-0" />
                        <span>Tiếp tục — {nextSpk.name_vi}:</span>
                        {nextCombatTag && (
                          <span className={`inline-flex items-center rounded-full border px-2 py-0.2 text-[10px] ${nextCombatTag.className}`}>
                            {nextCombatTag.labelVi}
                          </span>
                        )}
                        {nextPartyComp && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-950/90 border border-amber-400/50 px-2 py-0.2 text-[10px] font-bold text-amber-200">
                            <Users className="h-2.5 w-2.5 text-amber-300" /> Đồng đội trong nhóm
                          </span>
                        )}
                      </div>
                      <div className="mt-1 leading-relaxed whitespace-pre-wrap break-words text-[#F5ECD9] group-hover:text-white">
                        {renderBg3RichText(txt.vi)}
                      </div>
                      {showEnSub && txt.en && txt.en !== txt.vi && (
                        <div className="mt-1 text-[11px] italic leading-relaxed whitespace-pre-wrap break-words text-[#9A8F7D]">
                          {renderBg3RichText(txt.en)}
                        </div>
                      )}
                    </div>
                    <span className="mt-0.5 shrink-0 inline-flex items-center gap-1 rounded-lg bg-[#D4AF6A] px-2.5 py-1 text-xs font-extrabold text-[#141018]">
                      Tiếp tục (Space) <ChevronRight className="h-3.5 w-3.5" />
                    </span>
                  </button>
                );
              })()
            ) : (
              choices.map(({ node: cnode, isRollGate, isPlayerChoice, alreadyAsked }, idx) => {
                const txt = getNodeText(cnode);
                const partyComp = !isPlayerChoice ? getPartyInterjectionCompanion(cnode, partyCtx) : null;
                const choiceCombatTag = getChoiceCombatTag(combatProfile, activeCombatInfo.phase, cnode);
                const spkBadge = !isPlayerChoice
                  ? resolveSpeaker(cnode.speaker_uuid, cnode.speaker_slot).name_vi
                  : '';
                const rollTag =
                  cnode.roll_skill || cnode.roll_ability
                    ? `[${cnode.roll_skill || cnode.roll_ability}${cnode.roll_dc_value !== null ? ` DC ${cnode.roll_dc_value}` : ''}]`
                    : cnode.roll_success === 1
                      ? '[✓ Thắng xúc xắc]'
                      : cnode.roll_success === 0
                        ? '[✗ Thua xúc xắc]'
                        : '';
                return (
                  <button
                    key={`${cnode.node_uuid}-${idx}`}
                    onClick={() => stepToNode(cnode)}
                    className={`group flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left text-[13px] transition hover:bg-[#251E34] ${
                      alreadyAsked ? 'opacity-55 hover:opacity-95' : ''
                    }`}
                  >
                    <span className="font-mono font-extrabold text-[#D4AF6A] group-hover:text-[#FFE4A8]">
                      {idx + 1}.
                    </span>
                    <div className="min-w-0 flex-1 leading-relaxed whitespace-pre-wrap break-words">
                      {choiceCombatTag && (
                        <span
                          className={`mr-1.5 inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] ${choiceCombatTag.className}`}
                        >
                          {choiceCombatTag.labelVi}
                        </span>
                      )}
                      {rollTag && (
                        <span className="mr-1.5 inline-flex items-center gap-1 rounded bg-purple-950/85 border border-purple-400/40 px-1.5 py-0.5 text-[10px] font-bold text-purple-200">
                          {isRollGate && <Dices className="h-3 w-3" />}
                          {rollTag}
                        </span>
                      )}
                      {partyComp ? (
                        <span className="mr-1.5 inline-flex items-center gap-1 rounded bg-amber-950/90 border border-amber-400/50 px-1.5 py-0.5 text-[10px] font-bold text-amber-200">
                          <Users className="h-2.5 w-2.5 text-amber-300" /> Đồng đội: {partyComp.shortVi}
                        </span>
                      ) : (
                        spkBadge && (
                          <span className="mr-1.5 inline-flex items-center rounded bg-sky-950/80 border border-sky-400/35 px-1.5 py-0.5 text-[10px] font-semibold text-sky-200">
                            {spkBadge}
                          </span>
                        )
                      )}
                      {alreadyAsked && (
                        <span className="mr-1.5 inline-flex items-center rounded bg-[#262033] border border-[#473C5C] px-1.5 py-0.5 text-[10px] text-[#B5A995]">
                          Đã hỏi
                        </span>
                      )}
                      <span className="text-[#F5ECD9] group-hover:text-white">{renderBg3RichText(txt.vi)}</span>
                      {showEnSub && txt.en && txt.en !== txt.vi && (
                        <div className="mt-0.5 text-[11px] italic leading-relaxed whitespace-pre-wrap break-words text-[#8D8372]">
                          {renderBg3RichText(txt.en)}
                        </div>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        )}
      </div>

      {diceCtx && <Dice3DRoller ctx={diceCtx} />}
    </div>
  );
};
