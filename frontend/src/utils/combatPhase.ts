import type { CombatPhaseKind, DialogNode, DialogTreeResponse, EncounterApproach } from '../types/bg3';

export interface CombatPhaseMeta {
  kind: CombatPhaseKind;
  badgeVi: string;
  shortVi: string;
  fullTitleVi: string;
  guideVi: string;
  exitMessageVi: string;
  pillClass: string;
  bannerClass: string;
  dotClass: string;
}

export const COMBAT_PHASE_META: Record<CombatPhaseKind, CombatPhaseMeta> = {
  no_combat: {
    kind: 'no_combat',
    badgeVi: '🕊️ Không có trận chiến',
    shortVi: 'Không giao tranh',
    fullTitleVi: 'Không có trận chiến nào diễn ra',
    guideVi:
      'Hội thoại phi chiến đấu (trò chuyện, khám phá, trại dã ngoại hoặc đã hóa giải êm đẹp) — giữ nhịp xưng hô tự nhiên theo quan hệ nhân vật.',
    exitMessageVi: '🕊️ Hội thoại kết thúc êm đẹp — Không có trận chiến nào diễn ra.',
    pillClass: 'border-emerald-400/50 bg-emerald-950/80 text-emerald-200',
    bannerClass: 'border-emerald-500/40 bg-emerald-950/35 text-emerald-100',
    dotClass: 'bg-emerald-400',
  },
  pre_combat: {
    kind: 'pre_combat',
    badgeVi: '⏳ Trước trận chiến',
    shortVi: 'Trước trận chiến',
    fullTitleVi: 'Câu thoại trước trận chiến (Đang đối đầu / Thương thuyết)',
    guideVi:
      'Diễn ra trước khi đánh nhau — có nhánh châm ngòi giao tranh và có thể có nhánh hóa giải. Giữ sắc thái thăm dò / căng thẳng trước khi thật sự trở mặt.',
    exitMessageVi: '⏳ Kết thúc nhánh đối thoại trước trận chiến.',
    pillClass: 'border-amber-400/55 bg-amber-950/85 text-amber-200',
    bannerClass: 'border-amber-500/45 bg-amber-950/40 text-amber-100',
    dotClass: 'bg-amber-400',
  },
  combat_start: {
    kind: 'combat_start',
    badgeVi: '⚔️ Mở đầu trận chiến',
    shortVi: 'Mở đầu trận chiến',
    fullTitleVi: 'Câu nói mở đầu trận chiến (Tuyên chiến — Vào giao tranh ngay!)',
    guideVi:
      'Câu chốt kích hoạt đánh nhau — ngay sau câu này hội thoại khép lại và vào trận chiến! Hợp lệ để chuyển sang xưng hô thù địch (mày–tao / ta–ngươi) hoặc tiếng hô xung trận.',
    exitMessageVi: '⚔️ Hội thoại kết thúc — Bắt đầu bước vào trận chiến!',
    pillClass: 'border-rose-400/80 bg-rose-950/90 text-rose-100 shadow-[0_0_12px_rgba(244,63,94,0.3)]',
    bannerClass: 'border-rose-500/65 bg-rose-950/55 text-rose-100',
    dotClass: 'bg-rose-400',
  },
  post_combat: {
    kind: 'post_combat',
    badgeVi: '🏆 Sau trận chiến',
    shortVi: 'Sau trận chiến',
    fullTitleVi: 'Câu thoại sau trận chiến (Hậu chiến / Sau khi ngả ngũ)',
    guideVi:
      'Diễn ra sau khi trận chiến đã kết thúc — chú ý sắc thái vừa dứt giao tranh, thương tích, cảm ơn giải cứu hoặc định đoạt số phận kẻ bại trận.',
    exitMessageVi: '🏆 Kết thúc cuộc trò chuyện sau trận chiến.',
    pillClass: 'border-sky-400/55 bg-sky-950/85 text-sky-200',
    bannerClass: 'border-sky-500/45 bg-sky-950/40 text-sky-100',
    dotClass: 'bg-sky-400',
  },
};

const NON_COMBAT_SUFFIX_RE =
  /(?:resolvedpeacefully|peaceful|nonhostile|clearhostile|stopcombat|endcombat|postcombat|aftercombat|afterfight|afterbattle|hasmet|knows_|questcompleted|questaccepted|accepted|completed|solved|agreedto|warning|going|talked|learned|visited|wolfdreampoint|inparty|recruited|reward|paid|survived|defeated|permadefeated|spidersleave|spokeof)/i;

const TRUE_COMBAT_SET_FLAG_RE =
  /^(?:FactionHostile.*|TemporaryHostile.*|GLO_Companion_Combat|GLO_State_Attacked.*|.*_(?:Hostile|StartCombat|StartFight|StartFistFight|CombatStarts|SleepersFight)$|.*_(?:Event|State)_(?:.*(?:Hostile|StartFight|StartFistFight|StartCombat|CombatStarts|EnterCombat|InitiateCombat|FightStart|AttackPlayer|PlayersAttack|Attacked|AttemptedAttack|PersuadedKill|TurnHostile|GoHostile|Aggro|Fight$|Fight_(?!Resolved)|FightJaheiraMinsc|SleepersFight).*))$/i;

const POST_COMBAT_DIALOG_NAME_RE =
  /(?:postcombat|aftercombat|afterfight|afterbattle|postbattle|postfight|_victory|defeated|afterambush|thanksafterambush|afterko|raidingparty_confrontation|wolfpens_halsinsbear_aftercombat|_followup)/i;

const POST_COMBAT_SYNOPSIS_RE =
  /(?:\bafter (?:the |their )?(?:fight|combat|battle|ambush|defeating|fighting off)\b|\bpost[- ]combat\b|\bonce .* is defeated\b)/i;

const POST_COMBAT_CHECK_FLAG_RE =
  /(?:defeated|permadefeated|postcombat|aftercombat|afterfight|afterbattle|wonfight|battlewon|combatended|combatsolved|_victory\b|astariondied|_dead\b)/i;

const COMBAT_START_CONTEXT_RE =
  /\b(?:triggers? combat|starts? (?:a )?(?:combat|fight|battle)|turns? hostile|initiates? combat|attacks? the player|enters? combat)\b/i;

const EXPLICIT_ATTACK_CHOICE_EN_RE = /^(?:<i>|\*)*\s*(?:\[Attack\]|Attack\b|Draw your weapon and attack|Strike (?:him|her|them) down)/i;

export function isTrueCombatTriggerFlag(flagName: string): boolean {
  const s = (flagName || '').trim();
  if (!s) return false;
  const parts = s.split(/_(?:Event|State)_/i);
  const suffix = parts.length > 1 ? parts[1] : s;
  if (NON_COMBAT_SUFFIX_RE.test(suffix)) return false;
  return TRUE_COMBAT_SET_FLAG_RE.test(s);
}

export interface DialogCombatProfile {
  overallPhase: CombatPhaseKind;
  isWholeDialogPostCombat: boolean;
  combatStartIds: Set<string>;
  immediateLeadToCombatIds: Set<string>;
  canReachCombatIds: Set<string>;
  postCombatCheckIds: Set<string>;
}

function getNextTargetIds(tree: DialogTreeResponse, nd: DialogNode): string[] {
  const next: string[] = [];
  if (nd.constructor === 'Jump' && nd.jump_target_uuid && tree.nodes[nd.jump_target_uuid]) {
    if (nd.jump_target_point === 2) {
      next.push(...tree.nodes[nd.jump_target_uuid].children);
    } else {
      next.push(nd.jump_target_uuid);
    }
  }
  for (const cid of nd.children) {
    if (tree.nodes[cid]) next.push(cid);
  }
  return next;
}

export function analyzeDialogCombatProfile(tree: DialogTreeResponse | null): DialogCombatProfile {
  const empty: DialogCombatProfile = {
    overallPhase: 'no_combat',
    isWholeDialogPostCombat: false,
    combatStartIds: new Set(),
    immediateLeadToCombatIds: new Set(),
    canReachCombatIds: new Set(),
    postCombatCheckIds: new Set(),
  };
  if (!tree) return empty;

  const isWholeDialogPostCombat =
    POST_COMBAT_DIALOG_NAME_RE.test(tree.dialog.name || '') ||
    POST_COMBAT_SYNOPSIS_RE.test(tree.dialog.synopsis || '');

  const combatStartIds = new Set<string>();
  const postCombatCheckIds = new Set<string>();
  const reverseAdj = new Map<string, string[]>();

  const allNodes = Object.values(tree.nodes);
  for (const nd of allNodes) {
    const nextIds = getNextTargetIds(tree, nd);
    for (const tid of nextIds) {
      const arr = reverseAdj.get(tid);
      if (arr) arr.push(nd.node_uuid);
      else reverseAdj.set(tid, [nd.node_uuid]);
    }

    // Check if this node directly triggers combat
    let triggersCombat = false;
    for (const c of nd.consequences || []) {
      if (c.kind === 'combat') {
        const flagPart = (c.label || '').replace(/^Kích hoạt giao tranh:\s*/i, '').trim();
        if (!flagPart || isTrueCombatTriggerFlag(flagPart)) {
          triggersCombat = true;
          break;
        }
      }
    }
    if (!triggersCombat) {
      for (const sf of nd.set_flags || []) {
        if (sf.value && isTrueCombatTriggerFlag(sf.name)) {
          triggersCombat = true;
          break;
        }
      }
    }
    if (!triggersCombat && nd.node_context && COMBAT_START_CONTEXT_RE.test(nd.node_context)) {
      triggersCombat = true;
    }
    if (!triggersCombat && (nd.constructor === 'TagQuestion' || nd.speaker_uuid === 'player')) {
      const h = nd.tagged_texts?.[0]?.handle;
      const en = h ? tree.strings[h]?.source_en || '' : '';
      if (en && EXPLICIT_ATTACK_CHOICE_EN_RE.test(en)) {
        triggersCombat = true;
      }
    }
    if (triggersCombat) {
      combatStartIds.add(nd.node_uuid);
    }

    // Check if this node gates a post-combat branch inside a multi-stage dialogue
    for (const cf of nd.check_flags || []) {
      if (cf.value && POST_COMBAT_CHECK_FLAG_RE.test(cf.name || '')) {
        postCombatCheckIds.add(nd.node_uuid);
        break;
      }
    }
  }

  // Backward BFS from all combatStartIds to find every node that can still escalate into combat
  const canReachCombatIds = new Set<string>(combatStartIds);
  const queue = Array.from(combatStartIds);
  while (queue.length > 0) {
    const cur = queue.shift()!;
    const parents = reverseAdj.get(cur) || [];
    for (const pid of parents) {
      if (!canReachCombatIds.has(pid)) {
        canReachCombatIds.add(pid);
        queue.push(pid);
      }
    }
  }

  // Nodes whose immediate 1-step deterministic reply (e.g. Player choice -> NPC battle cry) is a combat_start node
  const immediateLeadToCombatIds = new Set<string>();
  for (const nd of allNodes) {
    if (combatStartIds.has(nd.node_uuid)) continue;
    const nextIds = getNextTargetIds(tree, nd);
    if (nextIds.length === 0) continue;
    // Follow up to 2 deterministic single-child steps (e.g. TagQuestion -> Jump -> TagAnswer[Hostile])
    let curIds = nextIds;
    for (let step = 0; step < 2; step++) {
      if (curIds.some((id) => combatStartIds.has(id))) {
        immediateLeadToCombatIds.add(nd.node_uuid);
        break;
      }
      if (curIds.length === 1 && tree.nodes[curIds[0]]) {
        curIds = getNextTargetIds(tree, tree.nodes[curIds[0]]);
      } else {
        break;
      }
    }
  }

  let overallPhase: CombatPhaseKind = 'no_combat';
  if (isWholeDialogPostCombat) {
    overallPhase = 'post_combat';
  } else if (combatStartIds.size > 0) {
    // Check if every root immediately starts combat (pure battle-cry dialogue) vs pre-combat conversation
    const roots = tree.dialog.root_nodes.filter((r) => tree.nodes[r]);
    const allRootsImmediateCombat =
      roots.length > 0 && roots.every((r) => combatStartIds.has(r) || immediateLeadToCombatIds.has(r));
    overallPhase = allRootsImmediateCombat ? 'combat_start' : 'pre_combat';
  }

  return {
    overallPhase,
    isWholeDialogPostCombat,
    combatStartIds,
    immediateLeadToCombatIds,
    canReachCombatIds,
    postCombatCheckIds,
  };
}

export interface NodeCombatAnalysis {
  phase: CombatPhaseKind;
  meta: CombatPhaseMeta;
  resolvedPeacefullyFromStandoff: boolean;
  combatBranchesCount: number;
  customSubtitleVi?: string;
}

export function classifyActiveNodeCombatPhase(
  profile: DialogCombatProfile,
  node: DialogNode | null,
  historyNodeIds: readonly string[] = [],
): NodeCombatAnalysis {
  if (!node) {
    return {
      phase: profile.overallPhase,
      meta: COMBAT_PHASE_META[profile.overallPhase],
      resolvedPeacefullyFromStandoff: false,
      combatBranchesCount: profile.combatStartIds.size,
    };
  }

  // 1. Direct combat-initiating line ("Câu nói mở đầu trận chiến")
  if (profile.combatStartIds.has(node.node_uuid)) {
    return {
      phase: 'combat_start',
      meta: COMBAT_PHASE_META.combat_start,
      resolvedPeacefullyFromStandoff: false,
      combatBranchesCount: profile.combatStartIds.size,
    };
  }

  // 2. Post-combat dialogue OR post-combat branch inside a multi-stage dialogue (when no new combat is triggered here)
  const inPostCombatBranch =
    profile.isWholeDialogPostCombat ||
    profile.postCombatCheckIds.has(node.node_uuid) ||
    historyNodeIds.some((hid) => profile.postCombatCheckIds.has(hid));

  if (inPostCombatBranch && !profile.canReachCombatIds.has(node.node_uuid)) {
    return {
      phase: 'post_combat',
      meta: COMBAT_PHASE_META.post_combat,
      resolvedPeacefullyFromStandoff: false,
      combatBranchesCount: profile.combatStartIds.size,
    };
  }

  // 3. Dialogue has zero combat nodes anywhere -> strictly No Combat ("Không có trận chiến nào diễn ra")
  if (profile.combatStartIds.size === 0) {
    return {
      phase: 'no_combat',
      meta: COMBAT_PHASE_META.no_combat,
      resolvedPeacefullyFromStandoff: false,
      combatBranchesCount: 0,
    };
  }

  // 4. Dialogue HAS combat triggers, check if combat is still reachable from this node!
  if (profile.canReachCombatIds.has(node.node_uuid)) {
    const isNextStepCombat = profile.immediateLeadToCombatIds.has(node.node_uuid);
    return {
      phase: 'pre_combat',
      meta: COMBAT_PHASE_META.pre_combat,
      resolvedPeacefullyFromStandoff: false,
      combatBranchesCount: profile.combatStartIds.size,
      customSubtitleVi: isNextStepCombat
        ? 'Sát thời điểm bùng nổ xung đột — câu đáp tiếp theo sẽ mở đầu trận chiến!'
        : undefined,
    };
  }

  // 5. Dialogue had combat triggers earlier, but this branch successfully defused/bypassed all combat!
  return {
    phase: 'no_combat',
    meta: COMBAT_PHASE_META.no_combat,
    resolvedPeacefullyFromStandoff: true,
    combatBranchesCount: profile.combatStartIds.size,
    customSubtitleVi:
      'Đã hóa giải xung đột — Nhánh thoại này không còn dẫn tới giao tranh và kết thúc trong hòa bình.',
  };
}

export interface ChoiceCombatTag {
  kind: 'combat_start' | 'leads_to_combat' | 'peaceful_branch' | 'post_combat' | null;
  labelVi: string;
  className: string;
}

export function getChoiceCombatTag(
  profile: DialogCombatProfile,
  parentPhase: CombatPhaseKind,
  choiceNode: DialogNode,
): ChoiceCombatTag | null {
  if (profile.combatStartIds.has(choiceNode.node_uuid)) {
    return {
      kind: 'combat_start',
      labelVi: '⚔️ Mở đầu trận chiến',
      className: 'border-rose-400/80 bg-rose-950/90 text-rose-100 font-extrabold',
    };
  }
  if (profile.immediateLeadToCombatIds.has(choiceNode.node_uuid)) {
    return {
      kind: 'leads_to_combat',
      labelVi: '⚔️ Châm ngòi giao tranh',
      className: 'border-orange-400/70 bg-orange-950/85 text-orange-200 font-bold',
    };
  }
  if (
    parentPhase === 'pre_combat' &&
    profile.combatStartIds.size > 0 &&
    !profile.canReachCombatIds.has(choiceNode.node_uuid)
  ) {
    return {
      kind: 'peaceful_branch',
      labelVi: '🕊️ Không giao tranh (Hóa giải)',
      className: 'border-emerald-400/55 bg-emerald-950/80 text-emerald-200 font-bold',
    };
  }
  if (parentPhase !== 'post_combat' && profile.postCombatCheckIds.has(choiceNode.node_uuid)) {
    return {
      kind: 'post_combat',
      labelVi: '🏆 Sau trận chiến',
      className: 'border-sky-400/55 bg-sky-950/80 text-sky-200 font-bold',
    };
  }
  return null;
}

export function summarizeEncounterCombatPhases(approaches: readonly EncounterApproach[]): {
  phases: CombatPhaseKind[];
  headlineVi: string;
  descVi: string;
  badgeVi: string;
  pillClass: string;
} {
  const set = new Set<CombatPhaseKind>();
  for (const ap of approaches) {
    const p = (ap.combat_phase as CombatPhaseKind) || (ap.kind === 'combat' ? 'combat_start' : 'no_combat');
    set.add(p);
  }
  if (set.size === 0 || (set.size === 1 && set.has('no_combat'))) {
    return {
      phases: ['no_combat'],
      headlineVi: '🕊️ Không có trận chiến nào diễn ra',
      descVi: 'Tình huống giao tiếp / khám phá hòa bình, không có nhánh đánh nhau.',
      badgeVi: '🕊️ Không giao tranh',
      pillClass: COMBAT_PHASE_META.no_combat.pillClass,
    };
  }
  const ordered: CombatPhaseKind[] = (['pre_combat', 'combat_start', 'post_combat', 'no_combat'] as const).filter((p) =>
    set.has(p),
  );
  const hasPreOrStart = set.has('pre_combat') || set.has('combat_start');
  const hasPost = set.has('post_combat');
  if (hasPreOrStart && hasPost) {
    return {
      phases: ordered,
      headlineVi: '⏳ ➔ ⚔️ ➔ 🏆 Có tách mạch Trước & Sau trận chiến',
      descVi: 'Tình huống này được chia rõ các đoạn thoại trước khi đánh, câu mở đầu giao tranh và thoại sau khi trận chiến kết thúc.',
      badgeVi: '⚔️/🏆 Trước & Sau trận',
      pillClass: 'border-amber-400/60 bg-gradient-to-r from-amber-950/85 to-sky-950/85 text-amber-100',
    };
  }
  if (hasPost && !hasPreOrStart) {
    return {
      phases: ordered,
      headlineVi: '🏆 Hội thoại diễn ra Sau trận chiến',
      descVi: 'Cuộc trò chuyện này diễn ra sau khi trận đánh tại khu vực đã ngả ngũ.',
      badgeVi: '🏆 Sau trận chiến',
      pillClass: COMBAT_PHASE_META.post_combat.pillClass,
    };
  }
  if (set.has('combat_start') && !set.has('pre_combat')) {
    return {
      phases: ordered,
      headlineVi: '⚔️ Hội thoại Mở đầu trận chiến',
      descVi: 'Đoạn thoại chạm mặt trực diện dẫn thẳng vào trận chiến.',
      badgeVi: '⚔️ Mở đầu trận',
      pillClass: COMBAT_PHASE_META.combat_start.pillClass,
    };
  }
  return {
    phases: ordered,
    headlineVi: '⏳ Thoại Trước trận chiến (Có thể Hóa giải hoặc Đánh nhau)',
    descVi: 'Đang đối đầu trước nguy cơ giao tranh: tùy lựa chọn của người chơi sẽ không đánh nhau hoặc kích hoạt câu mở đầu trận chiến.',
    badgeVi: '⏳ Trước trận chiến',
    pillClass: COMBAT_PHASE_META.pre_combat.pillClass,
  };
}
