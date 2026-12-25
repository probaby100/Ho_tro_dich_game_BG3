import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Copy,
  CornerDownRight,
  Dices,
  Flag,
  GitBranch,
  Heart,
  HeartCrack,
  Info,
  Languages,
  Loader2,
  MapPin,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  PlayCircle,
  RefreshCw,
  Save,
  Search,
  Settings,
  Sparkles,
  Swords,
  User,
  Wand2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import type {
  AiSuggestResult,
  DialogNode,
  DialogSpeaker,
  DialogSummary,
  DialogTreeResponse,
  QaResult,
  RecognizedTerm,
  StringItem,
} from '../types/bg3';
import {
  analyzeDialogCombatProfile,
  classifyActiveNodeCombatPhase,
  COMBAT_PHASE_META,
  getChoiceCombatTag,
} from '../utils/combatPhase';
import { HighlightedText } from './HighlightedText';

interface Props {
  initialDialogUuid?: string;
  initialNodeUuid?: string;
  onOpenAiSettings?: () => void;
  onTokensChanged?: () => void;
}

const CHOICE_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const GENDER_SLOTS_META: {
  slot: number;
  code: string;
  speakerGender: 'Male' | 'Female' | 'Neutral';
  labelVi: string;
  descVi: string;
}[] = [
  {
    slot: 0,
    code: 'M→F',
    speakerGender: 'Male',
    labelVi: 'Nam nói với Nữ',
    descVi: 'Người nói Nam (hoặc mặc định) → Người nghe Nữ (vd: anh/em, ngài → cô)',
  },
  {
    slot: 1,
    code: 'M→X',
    speakerGender: 'Male',
    labelVi: 'Nam nói với Trung tính',
    descVi: 'Người nói Nam (hoặc mặc định) → Người nghe Trung tính / Phi nhị nguyên',
  },
  {
    slot: 2,
    code: 'F→M',
    speakerGender: 'Female',
    labelVi: 'Nữ nói với Nam',
    descVi: 'Người nói Nữ → Người nghe Nam (vd: em/anh, tôi/ngài)',
  },
  {
    slot: 3,
    code: 'F→F',
    speakerGender: 'Female',
    labelVi: 'Nữ nói với Nữ',
    descVi: 'Người nói Nữ → Người nghe Nữ (vd: em/chị, tôi/cô)',
  },
  {
    slot: 4,
    code: 'F→X',
    speakerGender: 'Female',
    labelVi: 'Nữ nói với Trung tính',
    descVi: 'Người nói Nữ → Người nghe Trung tính / Phi nhị nguyên',
  },
  {
    slot: 5,
    code: 'X→M',
    speakerGender: 'Neutral',
    labelVi: 'Trung tính nói với Nam',
    descVi: 'Người nói Trung tính → Người nghe Nam',
  },
  {
    slot: 6,
    code: 'X→F',
    speakerGender: 'Neutral',
    labelVi: 'Trung tính nói với Nữ',
    descVi: 'Người nói Trung tính → Người nghe Nữ',
  },
  {
    slot: 7,
    code: 'X→X',
    speakerGender: 'Neutral',
    labelVi: 'Trung tính nói với Trung tính',
    descVi: 'Người nói Trung tính → Người nghe Trung tính',
  },
];

const NODE_BADGE: Record<string, string> = {
  TagGreeting: 'bg-emerald-950/70 text-emerald-300 border-emerald-500/40',
  TagAnswer: 'bg-sky-950/70 text-sky-300 border-sky-500/40',
  TagQuestion: 'bg-amber-950/70 text-amber-300 border-amber-500/40',
  ActiveRoll: 'bg-purple-950/70 text-purple-200 border-purple-400/50',
  PassiveRoll: 'bg-indigo-950/70 text-indigo-200 border-indigo-400/50',
  RollResult: 'bg-fuchsia-950/70 text-fuchsia-200 border-fuchsia-400/40',
  Jump: 'bg-zinc-800 text-zinc-300 border-zinc-500/40',
  Alias: 'bg-teal-950/70 text-teal-300 border-teal-500/40',
  Pop: 'bg-orange-950/70 text-orange-300 border-orange-500/40',
};

export const DialogTreeWorkspace: React.FC<Props> = ({
  initialDialogUuid,
  initialNodeUuid,
  onOpenAiSettings,
  onTokensChanged,
}) => {
  const [dialogs, setDialogs] = useState<DialogSummary[]>([]);
  const [totalDialogs, setTotalDialogs] = useState(0);
  const [facets, setFacets] = useState<{
    acts: { act: string; count: number }[];
    maps: { map_key: string; act: string; count: number }[];
    origins: { character_uuid: string; display_name_en: string; display_name_vi: string; portrait_url: string }[];
  }>({ acts: [], maps: [], origins: [] });

  const [q, setQ] = useState('');
  const [act, setAct] = useState('');
  const [mapKey, setMapKey] = useState('');
  const [companion, setCompanion] = useState('');
  const [onlyApproval, setOnlyApproval] = useState(false);
  const [onlyRoll, setOnlyRoll] = useState(false);
  const [progress, setProgress] = useState('');
  const [includeAuto, setIncludeAuto] = useState(false);

  const [tree, setTree] = useState<DialogTreeResponse | null>(null);
  const [loadingTree, setLoadingTree] = useState(false);
  const [activeNodeId, setActiveNodeId] = useState('');
  const [history, setHistory] = useState<{ nodeId: string; choiceLabel?: string }[]>([]);
  const [viewMode, setViewMode] = useState<'play' | 'graph'>('play');
  const [showLeftSidebar, setShowLeftSidebar] = useState(true);
  const [showRightSidebar, setShowRightSidebar] = useState(true);

  const [activeTextIdx, setActiveTextIdx] = useState(0);
  const [edition, setEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [draft100, setDraft100] = useState('');
  const [draft50, setDraft50] = useState('');
  const [draftNote, setDraftNote] = useState('');
  const [showGender, setShowGender] = useState(false);
  const [draftGender, setDraftGender] = useState<{ vi100: Record<string, string>; vi50: Record<string, string> }>({ vi100: {}, vi50: {} });
  const [enabledGender, setEnabledGender] = useState<{ vi100: Record<string, boolean>; vi50: Record<string, boolean> }>({ vi100: {}, vi50: {} });
  const [terms, setTerms] = useState<RecognizedTerm[]>([]);
  const [qa, setQa] = useState<QaResult | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveToast, setSaveToast] = useState('');
  const [acItems, setAcItems] = useState<{ id: string; term_en: string; translation_vi: string }[]>([]);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiBranchLoading, setAiBranchLoading] = useState(false);
  const [aiError, setAiError] = useState('');
  const [aiMeta, setAiMeta] = useState<AiSuggestResult | null>(null);
  const [aiSavedQa, setAiSavedQa] = useState<QaResult | null>(null);
  const [showAiCtx, setShowAiCtx] = useState(false);
  const [showOrigContextEn, setShowOrigContextEn] = useState(false);
  const [ctxAiLoading, setCtxAiLoading] = useState(false);
  const [ctxNodeLoading, setCtxNodeLoading] = useState(false);
  const [ctxAiError, setCtxAiError] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    api.getDialogFacets().then(setFacets).catch(() => {});
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      api
        .listDialogs({
          q,
          act,
          map_key: mapKey,
          companion_approval: companion,
          has_approval: onlyApproval,
          has_roll: onlyRoll,
          progress,
          include_automated: includeAuto,
          limit: 100,
        })
        .then((res) => {
          setDialogs(res.items);
          setTotalDialogs(res.total);
        })
        .catch(() => {});
    }, 180);
    return () => clearTimeout(timer);
  }, [q, act, mapKey, companion, onlyApproval, onlyRoll, progress, includeAuto]);

  const openDialog = async (dlgUuid: string, targetNode?: string) => {
    setLoadingTree(true);
    try {
      const data = await api.getDialogTree(dlgUuid);
      setTree(data);
      const start = targetNode && data.nodes[targetNode] ? targetNode : data.dialog.root_nodes[0] || Object.keys(data.nodes)[0] || '';
      setActiveNodeId(start);
      setHistory(start ? [{ nodeId: start, choiceLabel: 'Gốc' }] : []);
      setActiveTextIdx(0);
      setShowOrigContextEn(false);
      setCtxAiError('');
    } finally {
      setLoadingTree(false);
    }
  };

  useEffect(() => {
    if (initialDialogUuid) {
      openDialog(initialDialogUuid, initialNodeUuid);
    }
  }, [initialDialogUuid, initialNodeUuid]);

  useEffect(() => {
    if (!tree && !initialDialogUuid && dialogs.length > 0) {
      openDialog(dialogs[0].dialog_uuid);
    }
  }, [dialogs, tree, initialDialogUuid]);

  const activeNode: DialogNode | null = tree && activeNodeId ? tree.nodes[activeNodeId] ?? null : null;

  // Resolve Alias transparently when viewing text
  const resolvedTextNode: DialogNode | null = useMemo(() => {
    if (!tree || !activeNode) return null;
    if (activeNode.constructor === 'Alias' && activeNode.source_node_uuid && tree.nodes[activeNode.source_node_uuid]) {
      return tree.nodes[activeNode.source_node_uuid];
    }
    return activeNode;
  }, [tree, activeNode]);

  const activeTagged = resolvedTextNode?.tagged_texts?.[activeTextIdx] ?? resolvedTextNode?.tagged_texts?.[0] ?? null;
  const activeString: StringItem | null = activeTagged && tree ? tree.strings[activeTagged.handle] ?? null : null;

  useEffect(() => {
    setActiveTextIdx(0);
  }, [activeNodeId]);

  useEffect(() => {
    if (!activeString) {
      setDraft100('');
      setDraft50('');
      setDraftNote('');
      setDraftGender({ vi100: {}, vi50: {} });
      setEnabledGender({ vi100: {}, vi50: {} });
      setTerms([]);
      setQa(null);
      setAiMeta(null);
      setAiSavedQa(null);
      setAiError('');
      return;
    }
    setDraft100(activeString.target_vi100 || '');
    setDraft50(activeString.target_vi50 || '');
    setDraftNote(activeString.translator_note || '');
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
    setAiMeta(null);
    setAiError('');
    setShowAiCtx(false);
    const curTarget = edition === 'vi50' ? activeString.target_vi50 || '' : activeString.target_vi100 || '';
    api
      .validateString({
        handle: activeString.handle,
        source_en: activeString.source_en,
        target_vi: curTarget,
        string_type: activeString.string_type,
        version: activeString.version,
      })
      .then((res) => {
        setQa(res.qa);
        setTerms(res.recognized_terms);
      })
      .catch(() => {});
    const savedAi = edition === 'vi50' ? activeString.ai_suggest_vi50 || '' : activeString.ai_suggest_vi100 || '';
    if (savedAi) {
      api
        .validateString({
          handle: activeString.handle,
          source_en: activeString.source_en,
          target_vi: savedAi,
          string_type: activeString.string_type,
          version: activeString.version,
        })
        .then((res) => setAiSavedQa(res.qa))
        .catch(() => setAiSavedQa(null));
    } else {
      setAiSavedQa(null);
    }
  }, [activeString?.handle, tree?.dialog.dialog_uuid, edition]);

  const resolveSpeaker = (uuid: string | null | undefined, slot: number): DialogSpeaker => {
    if (slot === -666 || uuid === 'narrator') {
      return { slot: -666, uuid: 'narrator', name_en: 'Narrator', name_vi: 'Người Dẫn Truyện', race: 'Dẫn chuyện', gender: 'Female', portrait_url: '', portrait_key: '' };
    }
    if (uuid === 'player') {
      return { slot, uuid: 'player', name_en: 'Player', name_vi: 'Người chơi (Bạn)', race: 'Tav / Origin', gender: 'Neutral', portrait_url: '', portrait_key: '' };
    }
    const sp = tree?.dialog.speakers.find((s) => (uuid && s.uuid === uuid) || s.slot === slot);
    return (
      sp || {
        slot,
        uuid: uuid || '',
        name_en: `Speaker #${slot}`,
        name_vi: slot >= 0 ? `Nhân vật #${slot}` : 'Hệ thống',
        race: '',
        gender: 'Neutral',
        portrait_url: '',
        portrait_key: '',
      }
    );
  };

  const getNodePreviewText = (nd: DialogNode): { en: string; vi: string; handle: string } => {
    if (!tree) return { en: '', vi: '', handle: '' };
    let target = nd;
    if (nd.constructor === 'Alias' && nd.source_node_uuid && tree.nodes[nd.source_node_uuid]) {
      target = tree.nodes[nd.source_node_uuid];
    }
    const h = target.tagged_texts?.[0]?.handle || '';
    const st = h ? tree.strings[h] : undefined;
    return {
      en: st?.source_en || nd.logical_name || `[${nd.constructor}]`,
      vi: edition === 'vi50' ? st?.target_vi50 || st?.target_vi100 || '' : st?.target_vi100 || '',
      handle: h,
    };
  };

  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const navigateTo = (nodeId: string, label?: string) => {
    if (!tree || !tree.nodes[nodeId]) return;
    setActiveNodeId(nodeId);
    setHistory((prev) => [...prev, { nodeId, choiceLabel: label }]);
    scrollContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const goBack = () => {
    if (history.length <= 1) return;
    const next = history.slice(0, -1);
    setHistory(next);
    setActiveNodeId(next[next.length - 1].nodeId);
  };

  const jumpToBreadcrumb = (idx: number) => {
    const next = history.slice(0, idx + 1);
    setHistory(next);
    setActiveNodeId(next[next.length - 1].nodeId);
  };

  const handleSave = async () => {
    if (!activeString || !tree) return;
    setSaving(true);
    try {
      const cleanGender: { vi100: Record<string, string>; vi50: Record<string, string> } = { vi100: {}, vi50: {} };
      for (const ed of ['vi100', 'vi50'] as const) {
        for (const [k, v] of Object.entries(draftGender[ed] || {})) {
          if (enabledGender[ed]?.[k] && v.trim() !== '') {
            cleanGender[ed][k] = v;
          }
        }
      }
      const updated = await api.updateString(activeString.handle, {
        target_vi100: draft100,
        target_vi50: draft50,
        gender_variants: cleanGender,
        translator_note: draftNote,
        review_state: 'human_reviewed',
        status: 'reviewed',
        clear_ai_suggest_edition: edition,
        action_type: 'edit',
      });
      setTree((prev) =>
        prev
          ? {
              ...prev,
              strings: { ...prev.strings, [updated.handle]: updated },
            }
          : prev,
      );
      setDraftGender(cleanGender);
      setEnabledGender({
        vi100: Object.fromEntries(Object.keys(cleanGender.vi100).map((k) => [k, true])),
        vi50: Object.fromEntries(Object.keys(cleanGender.vi50).map((k) => [k, true])),
      });
      setAiMeta(null);
      setAiSavedQa(null);
      setQa(edition === 'vi50' ? updated.qa_vi50 ?? null : updated.qa_vi100 ?? null);
      setSaveToast('Đã lưu & duyệt (Người dịch)!');
      setTimeout(() => setSaveToast(''), 2000);
    } finally {
      setSaving(false);
    }
  };

  const handleToggleGenderSlot = (slotIdx: number, checked: boolean) => {
    const key = String(slotIdx);
    const defaultText = edition === 'vi50' ? draft50 : draft100;
    setEnabledGender((prev) => ({
      ...prev,
      [edition]: { ...prev[edition], [key]: checked },
    }));
    setDraftGender((prev) => {
      const nextEd = { ...(prev[edition] || {}) };
      if (checked) {
        if (!nextEd[key] && defaultText) {
          nextEd[key] = defaultText;
        }
      } else {
        delete nextEd[key];
      }
      return { ...prev, [edition]: nextEd };
    });
  };

  const handleCopyDefaultToSlot = (slotIdx: number) => {
    const key = String(slotIdx);
    const defaultText = edition === 'vi50' ? draft50 : draft100;
    setEnabledGender((prev) => ({
      ...prev,
      [edition]: { ...prev[edition], [key]: true },
    }));
    setDraftGender((prev) => ({
      ...prev,
      [edition]: { ...(prev[edition] || {}), [key]: defaultText },
    }));
  };

  const handleTranslateContext = async (opts?: { nodeOnly?: boolean; force?: boolean }) => {
    if (!tree) return;
    const nodeOnly = Boolean(opts?.nodeOnly);
    if (nodeOnly) {
      setCtxNodeLoading(true);
    } else {
      setCtxAiLoading(true);
    }
    setCtxAiError('');
    try {
      const res = await api.aiTranslateContext({
        dialog_uuid: tree.dialog.dialog_uuid,
        active_node_uuid: activeNodeId || undefined,
        include_nodes: !nodeOnly,
        node_only: nodeOnly,
        force: Boolean(opts?.force),
      });
      setTree((prev) => {
        if (!prev) return prev;
        const nextNodes = { ...prev.nodes };
        for (const [nid, viTxt] of Object.entries(res.node_contexts_vi || {})) {
          if (nextNodes[nid]) {
            nextNodes[nid] = { ...nextNodes[nid], node_context_vi: viTxt };
          }
        }
        return {
          ...prev,
          dialog: {
            ...prev.dialog,
            synopsis_vi: res.synopsis_vi || prev.dialog.synopsis_vi,
            how_to_trigger_vi: res.how_to_trigger_vi || prev.dialog.how_to_trigger_vi,
            context_ai_model: res.context_ai_model || prev.dialog.context_ai_model,
            context_ai_at: res.context_ai_at || prev.dialog.context_ai_at,
          },
          nodes: nextNodes,
        };
      });
      if (res.synopsis_vi || res.how_to_trigger_vi) {
        setDialogs((prev) =>
          prev.map((d) =>
            d.dialog_uuid === tree.dialog.dialog_uuid
              ? {
                  ...d,
                  synopsis_vi: res.synopsis_vi || d.synopsis_vi,
                  how_to_trigger_vi: res.how_to_trigger_vi || d.how_to_trigger_vi,
                }
              : d,
          ),
        );
      }
      setShowOrigContextEn(false);
      if (!res.cached) {
        setSaveToast(
          nodeOnly
            ? 'Đã dịch ghi chú đạo diễn & lưu cache!'
            : `Đã dịch ngữ cảnh cảnh thoại (${res.translated_nodes_count} nút) & lưu cache!`,
        );
        setTimeout(() => setSaveToast(''), 2600);
        onTokensChanged?.();
      } else {
        setSaveToast('Ngữ cảnh đã có sẵn bản dịch trong cache SQLite.');
        setTimeout(() => setSaveToast(''), 2000);
      }
    } catch (e) {
      setCtxAiError(e instanceof Error ? e.message : String(e));
    } finally {
      setCtxAiLoading(false);
      setCtxNodeLoading(false);
    }
  };

  const handleAiSuggestSingle = async () => {
    if (!activeString || !tree) return;
    setAiLoading(true);
    setAiError('');
    try {
      const res = await api.aiSuggest({
        handle: activeString.handle,
        edition,
        dialog_uuid: tree.dialog.dialog_uuid,
        node_uuid: activeNodeId,
        history_node_ids: history.map((h) => h.nodeId),
      });
      setAiMeta(res);
      setAiSavedQa(res.qa);
      if (res.string_item) {
        setTree((prev) => (prev ? { ...prev, strings: { ...prev.strings, [res.string_item!.handle]: res.string_item! } } : prev));
      }
      onTokensChanged?.();
    } catch (e) {
      setAiError(e instanceof Error ? e.message : String(e));
    } finally {
      setAiLoading(false);
    }
  };

  const handleAiSuggestBranch = async () => {
    if (!tree || !activeNodeId) return;
    setAiBranchLoading(true);
    setAiError('');
    try {
      const nodeUuids = nextChoices.slice(0, 12).map((c) => c.node.node_uuid);
      const res = await api.aiSuggestBranch({
        dialog_uuid: tree.dialog.dialog_uuid,
        active_node_uuid: activeNodeId,
        node_uuids: nodeUuids,
        history_node_ids: history.map((h) => h.nodeId),
        edition,
        max_nodes: 12,
      });
      if (res.updated_strings && Object.keys(res.updated_strings).length > 0) {
        setTree((prev) => (prev ? { ...prev, strings: { ...prev.strings, ...res.updated_strings } } : prev));
        if (activeString && res.updated_strings[activeString.handle]) {
          const it = res.updated_strings[activeString.handle];
          setAiSavedQa(edition === 'vi50' ? it.qa_ai_vi50 ?? null : it.qa_ai_vi100 ?? null);
        }
      }
      setSaveToast(`Đã gợi ý AI ${res.succeeded}/${res.total} câu trong nhánh!`);
      setTimeout(() => setSaveToast(''), 2800);
      onTokensChanged?.();
    } catch (e) {
      setAiError(e instanceof Error ? e.message : String(e));
    } finally {
      setAiBranchLoading(false);
    }
  };

  const activeAiText = activeString
    ? (aiMeta && aiMeta.handle === activeString.handle && aiMeta.edition === edition
        ? aiMeta.suggested_text
        : edition === 'vi50'
          ? activeString.ai_suggest_vi50 || ''
          : activeString.ai_suggest_vi100 || '')
    : '';
  const activeAiQa =
    aiMeta && activeString && aiMeta.handle === activeString.handle && aiMeta.edition === edition
      ? aiMeta.qa
      : edition === 'vi50'
        ? activeString?.qa_ai_vi50 ?? aiSavedQa
        : activeString?.qa_ai_vi100 ?? aiSavedQa;

  const handleAiApply = async (approveAsHuman: boolean) => {
    if (!activeString || !activeAiText) return;
    try {
      const upd = await api.aiApplySuggestion({
        handle: activeString.handle,
        edition,
        text: activeAiText,
        approve_as_human: approveAsHuman,
      });
      setTree((prev) => (prev ? { ...prev, strings: { ...prev.strings, [upd.handle]: upd } } : prev));
      setDraft100(upd.target_vi100 || '');
      setDraft50(upd.target_vi50 || '');
      setQa(edition === 'vi50' ? upd.qa_vi50 ?? null : upd.qa_vi100 ?? null);
      if (approveAsHuman) {
        setAiMeta(null);
        setAiSavedQa(null);
      }
      setSaveToast(approveAsHuman ? 'Đã áp dụng & duyệt (Người dịch)!' : 'Đã áp dụng nháp (Gợi ý AI — Chờ duyệt)!');
      setTimeout(() => setSaveToast(''), 2200);
    } catch (e) {
      setAiError(e instanceof Error ? e.message : String(e));
    }
  };

  const handleAiDismiss = async () => {
    if (!activeString) return;
    const upd = await api.aiDismissSuggestion({ handle: activeString.handle, edition });
    setTree((prev) => (prev ? { ...prev, strings: { ...prev.strings, [upd.handle]: upd } } : prev));
    setAiMeta(null);
    setAiSavedQa(null);
  };

  const handleEditorChange = (val: string) => {
    if (edition === 'vi50') setDraft50(val);
    else setDraft100(val);
    const lastWord = val.split(/[\s,.;:!?()]+/).pop() || '';
    if (lastWord.length >= 2) {
      api.autocompleteTerms(lastWord).then((r) => setAcItems(r.items.slice(0, 6))).catch(() => {});
    } else {
      setAcItems([]);
    }
    if (activeString) {
      api
        .validateString({
          handle: activeString.handle,
          source_en: activeString.source_en,
          target_vi: val,
          string_type: activeString.string_type,
          version: activeString.version,
        })
        .then((res) => setQa(res.qa))
        .catch(() => {});
    }
  };

  const insertTermAtCursor = (viTerm: string) => {
    const el = textareaRef.current;
    const cur = edition === 'vi50' ? draft50 : draft100;
    if (!el) {
      handleEditorChange(cur ? `${cur} ${viTerm}` : viTerm);
      return;
    }
    const start = el.selectionStart ?? cur.length;
    const end = el.selectionEnd ?? cur.length;
    const next = cur.slice(0, start) + viTerm + cur.slice(end);
    handleEditorChange(next);
    setAcItems([]);
    setTimeout(() => {
      el.focus();
      el.setSelectionRange(start + viTerm.length, start + viTerm.length);
    }, 10);
  };

  // Compute interactive next choices (A, B, C, D...)
  const nextChoices: { node: DialogNode; label: string; isJump?: boolean; jumpFrom?: string }[] = useMemo(() => {
    if (!tree || !activeNode) return [];
    const list: { node: DialogNode; label: string; isJump?: boolean; jumpFrom?: string }[] = [];
    if (activeNode.constructor === 'Jump' && activeNode.jump_target_uuid && tree.nodes[activeNode.jump_target_uuid]) {
      list.push({ node: tree.nodes[activeNode.jump_target_uuid], label: '↪', isJump: true, jumpFrom: activeNode.node_uuid });
      return list;
    }
    activeNode.children.forEach((cid, idx) => {
      const cnode = tree.nodes[cid];
      if (!cnode) return;
      if (cnode.constructor === 'Jump' && cnode.jump_target_uuid && tree.nodes[cnode.jump_target_uuid]) {
        list.push({ node: tree.nodes[cnode.jump_target_uuid], label: CHOICE_LETTERS[idx] || String(idx + 1), isJump: true, jumpFrom: cid });
      } else {
        list.push({ node: cnode, label: CHOICE_LETTERS[idx] || String(idx + 1) });
      }
    });
    return list;
  }, [tree, activeNode]);

  // Build BFS depth layers for visual DAG graph mode
  const graphLayers = useMemo(() => {
    if (!tree || viewMode !== 'graph') return [];
    const visited = new Set<string>();
    const layers: { depth: number; nodes: DialogNode[] }[] = [];
    let frontier = tree.dialog.root_nodes.filter((u) => tree.nodes[u]);
    if (frontier.length === 0) frontier = Object.keys(tree.nodes).slice(0, 1);
    let depth = 0;
    while (frontier.length > 0 && depth < 14 && visited.size < 180) {
      const layerNodes: DialogNode[] = [];
      const nextFrontier: string[] = [];
      for (const u of frontier) {
        if (visited.has(u)) continue;
        visited.add(u);
        const nd = tree.nodes[u];
        if (!nd) continue;
        layerNodes.push(nd);
        for (const ch of nd.children) {
          if (!visited.has(ch)) nextFrontier.push(ch);
        }
      }
      if (layerNodes.length > 0) layers.push({ depth, nodes: layerNodes });
      frontier = nextFrontier;
      depth++;
    }
    return layers;
  }, [tree, viewMode]);

  const speaker = activeNode ? resolveSpeaker(activeNode.speaker_uuid, activeNode.speaker_slot) : null;
  const listener = activeNode ? resolveSpeaker(activeNode.listener_uuid, -1) : null;
  const curDraft = edition === 'vi50' ? draft50 : draft100;
  const activeGenderCount = GENDER_SLOTS_META.filter(
    (g) => Boolean(enabledGender[edition]?.[String(g.slot)]) && Boolean((draftGender[edition]?.[String(g.slot)] || '').trim()),
  ).length;
  const fixedSpeakerGender: 'Male' | 'Female' | null =
    speaker && speaker.uuid !== 'player' && speaker.uuid !== 'narrator' && (speaker.gender === 'Male' || speaker.gender === 'Female')
      ? speaker.gender
      : null;
  const rollLabel = activeNode && (activeNode.roll_skill || activeNode.roll_ability)
    ? `${activeNode.roll_skill || activeNode.roll_ability}${activeNode.roll_dc_value !== null ? ` DC ${activeNode.roll_dc_value}` : ''}`
    : null;
  const combatProfile = useMemo(() => analyzeDialogCombatProfile(tree), [tree]);
  const activeCombatInfo = useMemo(
    () =>
      classifyActiveNodeCombatPhase(
        combatProfile,
        activeNode,
        history.map((h) => h.nodeId),
      ),
    [combatProfile, activeNode, history],
  );

  return (
    <div className="flex h-[calc(100vh-56px)] w-full overflow-hidden">
      {/* LEFT: Collapsible Smart Dialog Explorer */}
      {showLeftSidebar && (
        <aside className="w-[305px] xl:w-[340px] shrink-0 flex flex-col border-r border-[#2E2738] bg-[#141219] overflow-hidden">
          <div className="space-y-2 border-b border-[#2E2738] p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#F0D08A]">Danh sách hội thoại</span>
              <button
                type="button"
                onClick={() => setShowLeftSidebar(false)}
                className="inline-flex items-center gap-1 rounded border border-[#383046] bg-[#1C1726] px-1.5 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-[#D4AF6A]"
              >
                <PanelLeftClose className="h-3 w-3" /> Ẩn
              </button>
            </div>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-[#8E8473]" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Tìm tên cảnh, nhân vật, tóm tắt..."
              className="w-full rounded-lg border border-[#383046] bg-[#0F0D13] py-2 pl-8 pr-3 text-xs text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
            />
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            <select value={act} onChange={(e) => setAct(e.target.value)} className="rounded border border-[#383046] bg-[#0F0D13] px-2 py-1 text-xs text-[#E3D8C3]">
              <option value="">Tất cả Chương</option>
              {facets.acts.map((a) => (
                <option key={a.act} value={a.act}>{a.act} ({a.count})</option>
              ))}
            </select>
            <select value={mapKey} onChange={(e) => setMapKey(e.target.value)} className="rounded border border-[#383046] bg-[#0F0D13] px-2 py-1 text-xs text-[#E3D8C3]">
              <option value="">Tất cả Bản đồ</option>
              {facets.maps.map((m) => (
                <option key={`${m.act}-${m.map_key}`} value={m.map_key}>{m.map_key} — {m.act} ({m.count})</option>
              ))}
            </select>
            <select value={companion} onChange={(e) => setCompanion(e.target.value)} className="rounded border border-[#383046] bg-[#0F0D13] px-2 py-1 text-xs text-[#E3D8C3]">
              <option value="">Tình cảm đồng đội</option>
              {['Astarion', 'Shadowheart', 'Lae\'zel', 'Gale', 'Wyll', 'Karlach', 'Halsin', 'Minthara', 'Jaheira', 'Minsc'].map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <select value={progress} onChange={(e) => setProgress(e.target.value)} className="rounded border border-[#383046] bg-[#0F0D13] px-2 py-1 text-xs text-[#E3D8C3]">
              <option value="">Mọi tiến độ</option>
              <option value="untranslated">Chưa dịch</option>
              <option value="in_progress">Đang dịch</option>
              <option value="done">Hoàn thành</option>
            </select>
          </div>
          <div className="flex flex-wrap gap-2 text-[11px] text-[#BFB4A0]">
            <label className="flex items-center gap-1 cursor-pointer">
              <input type="checkbox" checked={onlyApproval} onChange={(e) => setOnlyApproval(e.target.checked)} className="accent-[#D4AF6A]" /> Có Approval
            </label>
            <label className="flex items-center gap-1 cursor-pointer">
              <input type="checkbox" checked={onlyRoll} onChange={(e) => setOnlyRoll(e.target.checked)} className="accent-[#D4AF6A]" /> Có Roll DC
            </label>
            <label className="flex items-center gap-1 cursor-pointer">
              <input type="checkbox" checked={includeAuto} onChange={(e) => setIncludeAuto(e.target.checked)} className="accent-[#D4AF6A]" /> Gồm AD/Tự động
            </label>
          </div>
          <div className="text-[11px] text-[#8E8473]">Hiển thị {dialogs.length} / {totalDialogs.toLocaleString('vi-VN')} hội thoại</div>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-[#231E2C]">
          {dialogs.map((d) => {
            const selected = tree?.dialog.dialog_uuid === d.dialog_uuid;
            return (
              <button
                key={d.dialog_uuid}
                onClick={() => openDialog(d.dialog_uuid)}
                className={`w-full p-3 text-left transition ${selected ? 'bg-[#262033] border-l-2 border-[#D4AF6A]' : 'hover:bg-[#1B1722]'}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="truncate text-xs font-semibold text-[#F0D08A]" title={d.name}>{d.name}</div>
                  <span className="shrink-0 rounded bg-[#2A2434] px-1.5 py-0.5 text-[10px] text-[#CFC4B0]">{d.progress_pct}%</span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-[#9E9482]">
                  <span>{d.act}</span> • <span>{d.area_name_vi || d.map_key}</span> • <span>{d.line_count} câu</span>
                </div>
                {(d.synopsis_vi || d.synopsis) && (
                  <p className="mt-1 line-clamp-2 text-[11px] text-[#C4B9A5]">{d.synopsis_vi || d.synopsis}</p>
                )}
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {d.has_approval === 1 && <span className="rounded bg-rose-950/60 px-1.5 py-0.5 text-[10px] text-rose-300">♥ Approval</span>}
                  {d.has_roll === 1 && <span className="rounded bg-purple-950/60 px-1.5 py-0.5 text-[10px] text-purple-300">🎲 Dice Roll</span>}
                  {d.speakers.slice(0, 3).map((s) => (
                    <span key={s.slot} className="rounded bg-[#221D2B] px-1.5 py-0.5 text-[10px] text-[#D8CEBC]">{s.name_vi}</span>
                  ))}
                </div>
              </button>
            );
          })}
        </div>
        </aside>
      )}

      {/* CENTER: Interactive Playable Dialog Simulator / DAG Graph */}
      <main className="flex-1 min-w-0 flex flex-col overflow-hidden bg-[#100E14]">
        {loadingTree && <div className="p-8 text-center text-sm text-[#D4AF6A]">Đang tải cây hội thoại...</div>}
        {!loadingTree && !tree && (
          <div className="p-8 text-center text-sm text-[#8E8473]">
            {!showLeftSidebar && (
              <button
                type="button"
                onClick={() => setShowLeftSidebar(true)}
                className="mb-3 inline-flex items-center gap-1.5 rounded-lg border border-[#D4AF6A]/60 bg-[#221C30] px-3 py-1.5 text-xs font-bold text-[#FFE4A8]"
              >
                <PanelLeftOpen className="h-3.5 w-3.5" /> Hiện danh sách hội thoại
              </button>
            )}
            <div>Chọn một hội thoại bên trái để bắt đầu dịch theo ngữ cảnh.</div>
          </div>
        )}

        {!loadingTree && tree && (
          <>
            {/* Dialog Header */}
            <div className="border-b border-[#2E2738] bg-[#16131C] px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-start gap-2">
                  <button
                    type="button"
                    onClick={() => setShowLeftSidebar((v) => !v)}
                    title={showLeftSidebar ? 'Ẩn danh sách hội thoại bên trái' : 'Hiện danh sách hội thoại bên trái'}
                    className={`mt-0.5 inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-bold ${
                      showLeftSidebar
                        ? 'border-[#383046] bg-[#211C2B] text-[#CFC4B0] hover:border-[#D4AF6A]'
                        : 'border-[#D4AF6A]/70 bg-[#2A223B] text-[#FFE4A8]'
                    }`}
                  >
                    {showLeftSidebar ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
                  </button>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-display text-sm font-bold text-[#F0D08A]">{tree.dialog.name}</h2>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-extrabold ${COMBAT_PHASE_META[combatProfile.overallPhase].pillClass}`}
                      >
                        {COMBAT_PHASE_META[combatProfile.overallPhase].badgeVi}
                        {combatProfile.combatStartIds.size > 0 && ` (${combatProfile.combatStartIds.size} câu mở giao tranh)`}
                      </span>
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-[#A69C8A]">
                      <span className="inline-flex items-center gap-1"><MapPin className="h-3 w-3 text-[#D4AF6A]" /> {tree.dialog.act} • {tree.dialog.map_key} • {tree.dialog.area_name_vi}</span>
                      <span>• {tree.dialog.node_count} nút</span>
                      <span>• {tree.dialog.translated_count}/{tree.dialog.line_count} câu ({tree.dialog.progress_pct}%)</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setViewMode('play')}
                    className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-xs font-medium ${viewMode === 'play' ? 'bg-[#D4AF6A] text-[#141018]' : 'bg-[#25202E] text-[#D6CCB8]'}`}
                  >
                    <PlayCircle className="h-3.5 w-3.5" /> Chơi hội thoại
                  </button>
                  <button
                    onClick={() => setViewMode('graph')}
                    className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-xs font-medium ${viewMode === 'graph' ? 'bg-[#D4AF6A] text-[#141018]' : 'bg-[#25202E] text-[#D6CCB8]'}`}
                  >
                    <Network className="h-3.5 w-3.5" /> Sơ đồ nhánh ({tree.dialog.node_count})
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowRightSidebar((v) => !v)}
                    title={showRightSidebar ? 'Ẩn thanh hông Hệ quả & Cờ bên phải' : 'Hiện thanh hông Hệ quả & Cờ bên phải'}
                    className={`inline-flex items-center gap-1 rounded border px-2 py-1 text-[11px] font-bold ${
                      showRightSidebar
                        ? 'border-[#383046] bg-[#211C2B] text-[#CFC4B0] hover:border-[#D4AF6A]'
                        : 'border-[#D4AF6A]/70 bg-[#2A223B] text-[#FFE4A8]'
                    }`}
                  >
                    {showRightSidebar ? <PanelRightClose className="h-3.5 w-3.5" /> : <PanelRightOpen className="h-3.5 w-3.5" />}
                  </button>
                </div>
              </div>
              {(tree.dialog.synopsis || tree.dialog.how_to_trigger || Boolean(activeNode?.node_context)) && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <button
                    onClick={() =>
                      handleTranslateContext({
                        force: Boolean(tree.dialog.synopsis_vi || tree.dialog.how_to_trigger_vi),
                      })
                    }
                    disabled={ctxAiLoading}
                    className="inline-flex whitespace-nowrap items-center gap-1 rounded border border-purple-400/55 bg-purple-950/55 px-2 py-0.5 text-[10px] font-semibold text-purple-200 hover:bg-purple-900/65 disabled:opacity-50"
                  >
                    {ctxAiLoading ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : tree.dialog.synopsis_vi || tree.dialog.how_to_trigger_vi ? (
                      <RefreshCw className="h-3 w-3" />
                    ) : (
                      <Sparkles className="h-3 w-3" />
                    )}
                    {ctxAiLoading
                      ? 'Đang dịch ngữ cảnh...'
                      : tree.dialog.synopsis_vi || tree.dialog.how_to_trigger_vi
                        ? 'Dịch lại ngữ cảnh (AI)'
                        : 'Dịch ngữ cảnh sang tiếng Việt (AI)'}
                  </button>
                  {(tree.dialog.synopsis_vi || tree.dialog.how_to_trigger_vi || activeNode?.node_context_vi) && (
                    <button
                      onClick={() => setShowOrigContextEn((v) => !v)}
                      className="inline-flex whitespace-nowrap items-center gap-1 rounded border border-[#3D354C] bg-[#211C2A] px-2 py-0.5 text-[10px] text-[#CFC4B0] hover:border-[#D4AF6A] hover:text-[#F0D08A]"
                    >
                      <Languages className="h-3 w-3" />
                      {showOrigContextEn ? 'Xem bản dịch Tiếng Việt' : 'Xem bản gốc Larian (EN)'}
                    </button>
                  )}
                  {tree.dialog.context_ai_model && (tree.dialog.synopsis_vi || tree.dialog.how_to_trigger_vi) && (
                    <span className="text-[10px] text-emerald-300/80">
                      • Nguồn ngữ cảnh VI: {tree.dialog.context_ai_model}
                    </span>
                  )}
                </div>
              )}
              {ctxAiError && (
                <div className="mt-1.5 rounded border border-rose-500/45 bg-rose-950/40 px-2.5 py-1 text-[11px] text-rose-200">
                  {ctxAiError}{' '}
                  {onOpenAiSettings && (
                    <button onClick={onOpenAiSettings} className="ml-1 underline text-[#F0D08A]">
                      Cài đặt AI
                    </button>
                  )}
                </div>
              )}
              {tree.dialog.synopsis && (
                <div className="mt-1.5 rounded border border-[#342C40] bg-[#110E16] px-3 py-1.5 text-[11px] text-[#D3C8B4] whitespace-pre-line line-clamp-3 hover:line-clamp-none cursor-pointer" title="Di chuột để đọc toàn bộ tóm tắt">
                  <strong className="text-[#F0D08A]">Tóm tắt cảnh (Synopsis):</strong>{' '}
                  {!showOrigContextEn && tree.dialog.synopsis_vi ? tree.dialog.synopsis_vi : tree.dialog.synopsis}
                </div>
              )}
              {tree.dialog.how_to_trigger && (
                <div className="mt-1 text-[11px] text-[#A89E8B] whitespace-pre-line line-clamp-2 hover:line-clamp-none">
                  <strong className="text-amber-300">Cách kích hoạt (HowToTrigger):</strong>{' '}
                  {!showOrigContextEn && tree.dialog.how_to_trigger_vi
                    ? tree.dialog.how_to_trigger_vi
                    : tree.dialog.how_to_trigger}
                </div>
              )}
            </div>

            {/* Breadcrumb History + Back button */}
            <div className="flex items-center gap-2 border-b border-[#262030] bg-[#131018] px-4 py-2 overflow-x-auto">
              <button
                onClick={goBack}
                disabled={history.length <= 1}
                className="inline-flex shrink-0 items-center gap-1 rounded border border-[#D4AF6A]/40 bg-[#221D2B] px-2.5 py-1 text-xs text-[#F0D08A] hover:bg-[#2C2637] disabled:opacity-35"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Lùi lại (Back)
              </button>
              <div className="flex items-center gap-1 text-[11px] text-[#A69C8A]">
                {history.map((h, i) => (
                  <React.Fragment key={`${h.nodeId}-${i}`}>
                    {i > 0 && <ArrowRight className="h-3 w-3 shrink-0 text-[#665C4E]" />}
                    <button
                      onClick={() => jumpToBreadcrumb(i)}
                      className={`shrink-0 rounded px-1.5 py-0.5 ${i === history.length - 1 ? 'bg-[#D4AF6A]/20 text-[#FFE2A0] font-semibold' : 'hover:bg-[#231E2C]'}`}
                    >
                      {h.choiceLabel || `#${i + 1}`}
                    </button>
                  </React.Fragment>
                ))}
              </div>
            </div>

            {viewMode === 'graph' ? (
              <div className="flex-1 overflow-auto p-4 space-y-4">
                <div className="text-xs text-[#A69C8A]">
                  Nhấp vào bất kỳ nút nào trong sơ đồ để nhảy thẳng tới nút đó trong chế độ mô phỏng hội thoại (hiển thị tối đa 180 nút từ gốc theo từng tầng nhánh).
                </div>
                {graphLayers.map((layer) => (
                  <div key={layer.depth} className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8C8170]">Tầng {layer.depth}</div>
                    <div className="flex flex-wrap gap-2">
                      {layer.nodes.map((nd) => {
                        const prev = getNodePreviewText(nd);
                        const isCur = nd.node_uuid === activeNodeId;
                        const isDone = Boolean(prev.vi.trim());
                        return (
                          <button
                            key={nd.node_uuid}
                            onClick={() => {
                              navigateTo(nd.node_uuid, nd.logical_name || nd.constructor);
                              setViewMode('play');
                            }}
                            className={`max-w-[230px] rounded-lg border p-2 text-left text-[11px] transition ${
                              isCur
                                ? 'border-[#D4AF6A] bg-[#2D253B] ring-1 ring-[#D4AF6A]'
                                : isDone
                                  ? 'border-emerald-600/40 bg-[#16201B] hover:border-emerald-400'
                                  : 'border-[#332B3E] bg-[#18151F] hover:border-[#D4AF6A]/60'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1">
                              <span className="truncate font-semibold text-[#F0D08A]">{nd.constructor}</span>
                              <div className="flex items-center gap-1">
                                {combatProfile.combatStartIds.has(nd.node_uuid) && (
                                  <span className="rounded bg-rose-950 px-1 text-[9px] font-extrabold text-rose-200" title="Câu mở đầu trận chiến">
                                    ⚔️
                                  </span>
                                )}
                                {combatProfile.postCombatCheckIds.has(nd.node_uuid) && (
                                  <span className="rounded bg-sky-950 px-1 text-[9px] font-extrabold text-sky-200" title="Nhánh sau trận chiến">
                                    🏆
                                  </span>
                                )}
                                {nd.approval_deltas.length > 0 && <span className="text-rose-400">♥</span>}
                                {nd.roll_dc_value !== null && <span className="text-purple-300">DC{nd.roll_dc_value}</span>}
                              </div>
                            </div>
                            <div className="mt-1 line-clamp-2 text-[#D5CAB6]">{prev.vi || prev.en}</div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div ref={scrollContainerRef} className="flex-1 overflow-y-auto p-4 space-y-4">
                {activeNode && speaker && (
                  <>
                    {/* Speaker Stage Card */}
                    <div className="rounded-xl border border-[#D4AF6A]/35 bg-[#17141E] p-4 shadow-xl">
                      {/* 4-Phase Combat Context Banner */}
                      <div
                        className={`mb-3 rounded-xl border px-3 py-2 text-xs ${activeCombatInfo.meta.bannerClass}`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10.5px] font-extrabold ${activeCombatInfo.meta.pillClass}`}
                            >
                              {activeCombatInfo.resolvedPeacefullyFromStandoff
                                ? '🕊️ Đã hóa giải — Không giao tranh'
                                : activeCombatInfo.meta.badgeVi}
                            </span>
                            <strong className="text-xs">
                              {activeCombatInfo.resolvedPeacefullyFromStandoff
                                ? 'Nhánh hòa bình sau đối đầu'
                                : activeCombatInfo.meta.fullTitleVi}
                            </strong>
                          </div>
                          {activeCombatInfo.phase === 'pre_combat' && activeCombatInfo.combatBranchesCount > 0 && (
                            <span className="rounded bg-black/30 px-2 py-0.5 text-[10px] font-semibold">
                              {activeCombatInfo.combatBranchesCount} nhánh có thể châm ngòi giao tranh
                            </span>
                          )}
                        </div>
                        <div className="mt-1 text-[11px] opacity-90">
                          {activeCombatInfo.customSubtitleVi || activeCombatInfo.meta.guideVi}
                        </div>
                      </div>

                      <div className="flex items-start gap-4">
                        <div className="h-20 w-20 shrink-0 overflow-hidden rounded-xl border border-[#D4AF6A]/60 bg-[#0F0D13] flex items-center justify-center">
                          {speaker.portrait_url ? (
                            <img
                              src={speaker.portrait_url}
                              alt={speaker.name_vi}
                              className="h-full w-full object-cover"
                              onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
                            />
                          ) : (
                            <User className="h-9 w-9 text-[#8E7A52]" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-base font-bold text-[#F0D08A]">{speaker.name_vi}</span>
                            {listener && listener.uuid && (
                              <span className="text-xs text-[#A69C8A]">→ nói với <strong className="text-[#E6DAC6]">{listener.name_vi}</strong></span>
                            )}
                            <span className={`rounded border px-2 py-0.5 text-[10px] font-medium ${NODE_BADGE[activeNode.constructor] || 'bg-zinc-800 text-zinc-200 border-zinc-600'}`}>
                              {activeNode.constructor}
                            </span>
                            {activeString?.string_type === 'TranslatedFSString' && (
                              <span className="rounded border border-cyan-500/50 bg-cyan-950/60 px-2 py-0.5 text-[10px] text-cyan-200">
                                TranslatedFSString [1..N]
                              </span>
                            )}
                            {rollLabel && (
                              <span className="inline-flex items-center gap-1 rounded border border-purple-400/60 bg-purple-950/70 px-2 py-0.5 text-[10px] font-semibold text-purple-200">
                                <Dices className="h-3 w-3" /> [{rollLabel}]
                              </span>
                            )}
                            {activeNode.roll_success === 1 && (
                              <span className="rounded bg-emerald-900/70 px-2 py-0.5 text-[10px] font-semibold text-emerald-200">✓ KẾT QUẢ THẮNG ROLL</span>
                            )}
                            {activeNode.roll_success === 0 && (
                              <span className="rounded bg-red-900/70 px-2 py-0.5 text-[10px] font-semibold text-red-200">✗ KẾT QUẢ THUA ROLL</span>
                            )}
                            {activeString && (activeString.review_state === 'human_reviewed' || activeString.status === 'reviewed') && (
                              <span className="rounded border border-emerald-500/50 bg-emerald-950/70 px-2 py-0.5 text-[10px] font-semibold text-emerald-200">
                                ✓ Người dịch đã duyệt
                              </span>
                            )}
                            {activeString && (activeString.review_state === 'ai_pending' || Boolean(activeAiText)) && (
                              <span className="rounded border border-purple-400/60 bg-purple-950/70 px-2 py-0.5 text-[10px] font-semibold text-purple-200">
                                ✨ Gợi ý AI (Chờ duyệt)
                              </span>
                            )}
                          </div>
                          <div className="mt-1 flex flex-wrap gap-2 text-[11px] text-[#B4A995]">
                            {speaker.race && <span>Chủng tộc: <strong>{speaker.race}</strong></span>}
                            <span>Giới tính: <strong>{speaker.gender === 'Male' ? 'Nam' : speaker.gender === 'Female' ? 'Nữ' : 'Trung tính'}</strong></span>
                            {activeNode.emotion && activeNode.emotion !== 'Default' && <span>Cảm xúc: <strong className="text-amber-300">{activeNode.emotion}</strong></span>}
                            {activeNode.attitude && activeNode.attitude !== 'Default' && <span>Thái độ: <strong>{activeNode.attitude}</strong></span>}
                          </div>
                          {activeNode.node_context && (
                            <div
                              className="mt-2 rounded bg-amber-950/35 border border-amber-500/30 px-2.5 py-1.5 text-[11px] text-amber-200"
                              title={activeNode.node_context_vi ? `Bản gốc EN: ${activeNode.node_context}` : undefined}
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <span>
                                  <Sparkles className="mr-1 inline h-3 w-3" />{' '}
                                  <strong>Ghi chú đạo diễn Larian:</strong>{' '}
                                  {!showOrigContextEn && activeNode.node_context_vi
                                    ? activeNode.node_context_vi
                                    : activeNode.node_context}
                                </span>
                                {!activeNode.node_context_vi ? (
                                  <button
                                    onClick={() => handleTranslateContext({ nodeOnly: true, force: false })}
                                    disabled={ctxNodeLoading}
                                    className="inline-flex shrink-0 items-center gap-1 rounded border border-purple-400/50 bg-purple-950/60 px-2 py-0.5 text-[10px] font-semibold text-purple-200 hover:bg-purple-900/70 disabled:opacity-50"
                                  >
                                    {ctxNodeLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                                    Dịch ghi chú này (AI)
                                  </button>
                                ) : (
                                  <span className="shrink-0 rounded bg-emerald-950/60 px-1.5 py-0.5 text-[9px] text-emerald-300">
                                    {showOrigContextEn ? 'Gốc EN' : 'Đã dịch VI'}
                                  </span>
                                )}
                              </div>
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Variant selector if node has multiple TaggedTexts (e.g. [PALADIN] / [DROW] variant) */}
                      {resolvedTextNode && resolvedTextNode.tagged_texts.length > 1 && (
                        <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[#2A2435] pt-2">
                          {resolvedTextNode.tagged_texts.map((tt, idx) => (
                            <button
                              key={`${tt.handle}-${idx}`}
                              onClick={() => setActiveTextIdx(idx)}
                              className={`rounded px-2 py-0.5 text-[11px] ${idx === activeTextIdx ? 'bg-[#D4AF6A] text-[#141018] font-semibold' : 'bg-[#252030] text-[#CFC4B0]'}`}
                            >
                              Biến thể #{idx + 1} {tt.rule_tags.length > 0 ? `[${tt.rule_tags.slice(0, 2).join(', ')}]` : ''}
                            </button>
                          ))}
                        </div>
                      )}

                      {/* Source EN with glossary highlight */}
                      {activeString ? (
                        <div className="mt-4 space-y-3">
                          <div className="rounded-lg border border-[#2F283A] bg-[#100D14] p-3">
                            <div className="mb-1 flex items-center justify-between text-[10px] text-[#8E8473]">
                              <span>TIẾNG ANH GỐC • Handle: <code className="text-[#CFC4B0]">{activeString.handle}</code> • v{activeString.version}</span>
                              {activeTagged && activeTagged.rule_tags.length > 0 && (
                                <span className="text-amber-300">Tag: {activeTagged.rule_tags.join(', ')}</span>
                              )}
                            </div>
                            <HighlightedText text={activeString.source_en} terms={terms} onInsertTerm={insertTermAtCursor} />
                            {activeString.string_type === 'TranslatedFSString' && activeString.fs_args.length > 0 && (
                              <div className="mt-2 rounded bg-cyan-950/40 px-2 py-1 text-[11px] text-cyan-200">
                                Tham số <code>TranslatedFSString</code>: {activeString.fs_args.map((a, i) => `[${i + 1}]=${a.handle || a.value || a.key}`).join(' • ')}
                              </div>
                            )}
                          </div>

                          {/* Edition Switch + Editor */}
                          <div>
                            <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <button
                                  onClick={() => setEdition('vi100')}
                                  className={`whitespace-nowrap rounded px-2.5 py-1 text-xs font-semibold ${edition === 'vi100' ? 'bg-[#D4AF6A] text-[#131018]' : 'bg-[#231E2C] text-[#CFC4B0]'}`}
                                >
                                  Bản 100
                                </button>
                                <button
                                  onClick={() => setEdition('vi50')}
                                  className={`whitespace-nowrap rounded px-2.5 py-1 text-xs font-semibold ${edition === 'vi50' ? 'bg-[#D4AF6A] text-[#131018]' : 'bg-[#231E2C] text-[#CFC4B0]'}`}
                                >
                                  Bản 50
                                </button>
                                <button
                                  onClick={() => setShowGender((s) => !s)}
                                  title="Tùy chọn: chỉ dùng khi cần đổi xưng hô theo giới tính Người nói → Người nghe (ô chính là mặc định Nam → Nam)"
                                  className={`whitespace-nowrap rounded border px-2 py-1 text-[11px] transition ${
                                    showGender || activeGenderCount > 0
                                      ? 'border-[#D4AF6A]/70 bg-[#2A2218] text-[#F5D999] font-medium'
                                      : 'border-[#3B3348] bg-[#1E1A26] text-[#C8BEA8] hover:border-[#D4AF6A]'
                                  }`}
                                >
                                  Biến thể giới tính ({activeGenderCount}/8)
                                </button>
                                <button
                                  onClick={handleAiSuggestSingle}
                                  disabled={aiLoading}
                                  className="inline-flex whitespace-nowrap items-center gap-1 rounded border border-purple-400/60 bg-purple-950/60 px-2.5 py-1 text-xs font-semibold text-purple-200 hover:bg-purple-900/70 disabled:opacity-50"
                                >
                                  {aiLoading ? <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" /> : <Wand2 className="h-3.5 w-3.5 shrink-0" />}
                                  {aiLoading ? 'Đang hỏi AI...' : 'Gợi ý dịch AI'}
                                </button>
                              </div>
                              {qa && (
                                <span className={`text-[11px] font-medium ${qa.ok ? 'text-emerald-300' : 'text-red-400'}`}>
                                  {qa.ok ? '✓ Tag & biến chuẩn' : '✗ Lỗi thẻ/biến'} • {qa.ratio.toFixed(2)}× ({qa.vi_len}/{qa.en_len})
                                </span>
                              )}
                            </div>

                            <textarea
                              ref={textareaRef}
                              rows={3}
                              value={curDraft}
                              onChange={(e) => handleEditorChange(e.target.value)}
                              onKeyDown={(e) => {
                                if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
                                  e.preventDefault();
                                  handleSave();
                                }
                              }}
                              placeholder={`Nhập bản dịch tiếng Việt (${edition === 'vi100' ? 'Bản 100' : 'Bản 50'})... Nhấn Ctrl+S để lưu`}
                              className="w-full rounded-lg border border-[#443A54] bg-[#0D0B11] p-3 text-sm leading-relaxed text-[#FFF6E5] focus:border-[#D4AF6A] focus:outline-none"
                            />

                            {acItems.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                <span className="text-[10px] text-[#9E9482] self-center mr-1">Gợi ý từ điển:</span>
                                {acItems.map((it) => (
                                  <button
                                    key={it.id}
                                    onClick={() => insertTermAtCursor(it.translation_vi)}
                                    className="rounded border border-[#D4AF6A]/40 bg-[#221D2B] px-2 py-0.5 text-[11px] text-[#F0D08A] hover:bg-[#2F283B]"
                                  >
                                    {it.translation_vi} <span className="text-[#9E9482]">({it.term_en})</span>
                                  </button>
                                ))}
                              </div>
                            )}

                            {showGender && (
                              <div className="mt-2 space-y-2.5 rounded-lg border border-[#3A3148] bg-[#120F17] p-3">
                                <div className="rounded-md border border-[#443955] bg-[#1A1524] px-3 py-2 text-[11px] leading-relaxed text-[#CFC4B0]">
                                  <div className="flex flex-wrap items-center justify-between gap-2 font-semibold text-[#F0D08A]">
                                    <span className="inline-flex items-center gap-1.5">
                                      <Info className="h-3.5 w-3.5 shrink-0" />
                                      Biến thể xưng hô theo giới tính — {edition === 'vi100' ? 'Bản 100' : 'Bản 50'} (Tùy chọn)
                                    </span>
                                    <span className="text-[10px] font-normal text-[#B4A995]">
                                      Đang bật {activeGenderCount}/8 biến thể
                                    </span>
                                  </div>
                                  <p className="mt-1 text-[11px] text-[#BFB4A0]">
                                    Quy ước: <strong className="text-[#F3EAD8]">Người nói → Người nghe</strong> (
                                    <code>M</code> = Nam, <code>F</code> = Nữ, <code>X</code> = Trung tính / Phi nhị nguyên). Ô dịch lớn phía trên là{' '}
                                    <strong className="text-[#F3EAD8]">bản mặc định (Nam → Nam)</strong>. Không bắt buộc điền: chỉ cần{' '}
                                    <strong className="text-[#F0D08A]">tích chọn</strong> vào trường hợp cần đổi đại từ (vd: <em>tôi/bạn → anh/em</em>,{' '}
                                    <em>ngài → cô</em>) — khi tích, hệ thống tự chép sẵn câu mặc định xuống để sửa nhanh; ô nào bỏ tích game sẽ tự dùng câu mặc định phía trên.
                                  </p>
                                </div>

                                <div className="grid grid-cols-1 gap-2 xl:grid-cols-2">
                                  {GENDER_SLOTS_META.map((g) => {
                                    const key = String(g.slot);
                                    const isEnabled = Boolean(enabledGender[edition]?.[key]);
                                    const val = draftGender[edition]?.[key] || '';
                                    const matchesSpeaker = fixedSpeakerGender === g.speakerGender;
                                    return (
                                      <div
                                        key={g.slot}
                                        className={`rounded-md border p-2 transition ${
                                          isEnabled
                                            ? 'border-[#D4AF6A]/60 bg-[#191421]'
                                            : matchesSpeaker
                                              ? 'border-[#3E3550] bg-[#14101B]'
                                              : 'border-[#2A2434] bg-[#0F0C14]/80'
                                        }`}
                                      >
                                        <div className="flex flex-wrap items-center justify-between gap-1.5">
                                          <label className="inline-flex cursor-pointer items-center gap-2 select-none">
                                            <input
                                              type="checkbox"
                                              checked={isEnabled}
                                              onChange={(e) => handleToggleGenderSlot(g.slot, e.target.checked)}
                                              className="h-3.5 w-3.5 rounded border-[#5A4D6D] accent-[#D4AF6A] cursor-pointer"
                                            />
                                            <span className={`text-xs font-semibold ${isEnabled ? 'text-[#FFF4DC]' : 'text-[#C8BEA8]'}`}>
                                              {g.labelVi}
                                            </span>
                                            <span className="rounded bg-[#241E2F] px-1.5 py-0.5 font-mono text-[10px] text-[#A89E8B]">
                                              {g.code} • Slot {g.slot}
                                            </span>
                                          </label>
                                          <div className="flex items-center gap-1.5">
                                            {matchesSpeaker && (
                                              <span className="rounded border border-amber-500/40 bg-amber-950/50 px-1.5 py-0.5 text-[9px] font-medium text-amber-200">
                                                Khớp người nói
                                              </span>
                                            )}
                                            {isEnabled && curDraft && (
                                              <button
                                                type="button"
                                                onClick={() => handleCopyDefaultToSlot(g.slot)}
                                                title="Chép lại nội dung từ ô dịch mặc định phía trên"
                                                className="inline-flex items-center gap-1 rounded border border-[#453B56] bg-[#221C2D] px-1.5 py-0.5 text-[10px] text-[#D8CCB6] hover:border-[#D4AF6A] hover:text-[#FFF4DC]"
                                              >
                                                <Copy className="h-2.5 w-2.5" /> Chép ô chính
                                              </button>
                                            )}
                                          </div>
                                        </div>

                                        <div className="mt-0.5 pl-5 text-[10px] text-[#8E8473]">{g.descVi}</div>

                                        {isEnabled ? (
                                          <textarea
                                            rows={2}
                                            value={val}
                                            onChange={(e) =>
                                              setDraftGender((prev) => ({
                                                ...prev,
                                                [edition]: { ...prev[edition], [key]: e.target.value },
                                              }))
                                            }
                                            onKeyDown={(e) => {
                                              if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
                                                e.preventDefault();
                                                handleSave();
                                              }
                                            }}
                                            placeholder={`Nhập bản dịch riêng cho trường hợp "${g.labelVi}"...`}
                                            className="mt-1.5 w-full rounded border border-[#4B405E] bg-[#0B090F] px-2.5 py-1.5 text-xs leading-relaxed text-[#FFF6E5] focus:border-[#D4AF6A] focus:outline-none"
                                          />
                                        ) : (
                                          <button
                                            type="button"
                                            onClick={() => handleToggleGenderSlot(g.slot, true)}
                                            className="mt-1.5 w-full rounded border border-dashed border-[#2E273B] bg-[#0C0A10] px-2.5 py-1 text-left text-[11px] italic text-[#7B7263] transition hover:border-[#D4AF6A]/50 hover:text-[#C8BEA8]"
                                          >
                                            Đang dùng câu mặc định phía trên — bấm hoặc tích để tùy chỉnh xưng hô riêng...
                                          </button>
                                        )}
                                      </div>
                                    );
                                  })}
                                </div>
                              </div>
                            )}

                            {qa && (qa.errors.length > 0 || qa.warnings.length > 0) && (
                              <div className="mt-2 space-y-1">
                                {qa.errors.map((er, i) => (
                                  <div key={`e-${i}`} className="flex items-center gap-1.5 rounded bg-red-950/60 px-2.5 py-1 text-[11px] text-red-200">
                                    <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-red-400" /> {er.message}
                                  </div>
                                ))}
                                {qa.warnings.map((wa, i) => (
                                  <div key={`w-${i}`} className="rounded bg-amber-950/40 px-2.5 py-1 text-[11px] text-amber-200">
                                    • {wa.message}
                                  </div>
                                ))}
                              </div>
                            )}

                            {aiError && (
                              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-[11px] text-rose-200">
                                <span className="inline-flex items-center gap-1.5">
                                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" /> {aiError}
                                </span>
                                {onOpenAiSettings && (
                                  <button onClick={onOpenAiSettings} className="inline-flex items-center gap-1 rounded bg-rose-800/80 px-2 py-0.5 text-[10px] font-semibold text-white hover:bg-rose-700">
                                    <Settings className="h-3 w-3" /> Mở Cài đặt AI
                                  </button>
                                )}
                              </div>
                            )}

                            {/* Non-destructive AI Suggestion Box */}
                            {activeAiText && (
                              <div className="mt-2.5 rounded-xl border border-purple-400/50 bg-[#1B1427] p-3 space-y-2">
                                <div className="flex flex-wrap items-center justify-between gap-2 text-[10px]">
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="inline-flex items-center gap-1 font-bold text-purple-200">
                                      <Sparkles className="h-3.5 w-3.5 text-purple-300" /> KHUNG GỢI Ý AI ({edition.toUpperCase()})
                                    </span>
                                    <span className="rounded bg-purple-900/70 px-1.5 py-0.5 text-purple-200">
                                      Gợi ý AI (Chờ duyệt)
                                    </span>
                                    {(aiMeta?.model || activeString.ai_suggest_model) && (
                                      <span className="font-mono text-[#B7AC9A]">{aiMeta?.model || activeString.ai_suggest_model}</span>
                                    )}
                                    {aiMeta?.usage && (
                                      <span className="text-[#A89DB8]">{aiMeta.usage.total_tokens} tok</span>
                                    )}
                                  </div>
                                  <div className="flex items-center gap-2">
                                    {activeAiQa && (
                                      <span className={`font-semibold ${activeAiQa.ok ? 'text-emerald-300' : 'text-rose-300'}`}>
                                        {activeAiQa.ok ? '✓ Bảo toàn đủ thẻ/biến' : '⚠ Thiếu/sai thẻ XML!'}
                                      </span>
                                    )}
                                    {aiMeta && (
                                      <button onClick={() => setShowAiCtx((s) => !s)} className="text-purple-300 hover:underline">
                                        {showAiCtx ? 'Ẩn ngữ cảnh' : `Ngữ cảnh (${aiMeta.context_preview.glossary_count} từ điển)`}
                                      </button>
                                    )}
                                    <button onClick={handleAiDismiss} title="Bỏ qua gợi ý AI" className="text-[#A69C8A] hover:text-rose-300">
                                      <X className="h-3.5 w-3.5" />
                                    </button>
                                  </div>
                                </div>

                                <div className="rounded-lg border border-purple-500/25 bg-[#120D1A] p-2.5 text-sm leading-relaxed text-purple-50 whitespace-pre-wrap">
                                  {activeAiText}
                                </div>

                                {activeAiQa && !activeAiQa.ok && (
                                  <div className="space-y-1">
                                    {activeAiQa.errors.map((er, i) => (
                                      <div key={`aie-${i}`} className="flex items-center gap-1.5 rounded bg-rose-950/70 px-2 py-1 text-[11px] text-rose-200">
                                        <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" /> {er.message}
                                      </div>
                                    ))}
                                  </div>
                                )}

                                {showAiCtx && aiMeta && (
                                  <div className="rounded bg-[#110C18] p-2 text-[10px] text-[#C8BFD6] space-y-1">
                                    <div>
                                      <strong>Speaker → Listener:</strong> {aiMeta.context_preview.speaker.name} → {aiMeta.context_preview.listener.name} •{' '}
                                      <strong>Câu liền trước/sau:</strong> {aiMeta.context_preview.prev_count} / {aiMeta.context_preview.next_count}
                                      {aiMeta.context_preview.emotion ? ` • Cảm xúc: ${aiMeta.context_preview.emotion}` : ''}
                                    </div>
                                    {aiMeta.matched_terms.length > 0 && (
                                      <div>
                                        <strong>Thuật ngữ thuvien.json ép buộc:</strong>{' '}
                                        {aiMeta.matched_terms.slice(0, 12).map((t) => `${t.term_en} → ${t.translation_vi}`).join(' • ')}
                                      </div>
                                    )}
                                  </div>
                                )}

                                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                                  <button onClick={() => handleAiApply(false)} className="rounded bg-purple-700 px-2.5 py-1 font-semibold text-white hover:bg-purple-600">
                                    Áp dụng (Chờ duyệt)
                                  </button>
                                  <button onClick={() => handleAiApply(true)} className="rounded bg-emerald-700 px-2.5 py-1 font-semibold text-white hover:bg-emerald-600">
                                    Áp dụng &amp; Duyệt ngay
                                  </button>
                                  <button onClick={() => handleEditorChange(activeAiText)} className="rounded border border-purple-400/40 bg-[#251C36] px-2.5 py-1 text-purple-200 hover:bg-[#312548]">
                                    Đưa vào ô soạn thảo để sửa
                                  </button>
                                </div>
                              </div>
                            )}

                            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                              <input
                                value={draftNote}
                                onChange={(e) => setDraftNote(e.target.value)}
                                placeholder="Ghi chú cho nhóm dịch / kiểm duyệt..."
                                className="flex-1 rounded border border-[#322B3E] bg-[#110E16] px-2.5 py-1.5 text-xs text-[#E3D8C3] focus:border-[#D4AF6A] focus:outline-none"
                              />
                              <button
                                onClick={handleSave}
                                disabled={saving}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-4 py-1.5 text-xs font-semibold text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
                              >
                                <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu...' : 'Lưu & Duyệt (Ctrl+S)'}
                              </button>
                              {saveToast && <span className="inline-flex items-center gap-1 text-xs text-emerald-300"><CheckCircle2 className="h-3.5 w-3.5" /> {saveToast}</span>}
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="mt-3 rounded bg-[#120F17] p-3 text-xs italic text-[#9E9482]">
                          Nút điều khiển luồng ({activeNode.constructor}{activeNode.logical_name ? `: ${activeNode.logical_name}` : ''}) — không chứa văn bản thoại. Chọn nhánh bên dưới để đi tiếp.
                        </div>
                      )}
                    </div>

                    {/* Interactive Player Choices (A, B, C, D...) */}
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold uppercase tracking-wider text-[#D4AF6A]">
                        <span>Lựa chọn / Nhánh tiếp theo ({nextChoices.length})</span>
                        <div className="flex items-center gap-2">
                          <button
                            onClick={handleAiSuggestBranch}
                            disabled={aiBranchLoading}
                            className="inline-flex items-center gap-1 rounded border border-purple-400/50 bg-purple-950/60 px-2.5 py-1 text-[10px] font-semibold normal-case tracking-normal text-purple-200 hover:bg-purple-900/70 disabled:opacity-50"
                          >
                            {aiBranchLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                            {aiBranchLoading ? 'Đang gợi ý cụm nhánh...' : 'Gợi ý AI cụm nhánh này'}
                          </button>
                          {activeNode.is_end === 1 && <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-300">KẾT THÚC HỘI THOẠI</span>}
                        </div>
                      </div>

                      {nextChoices.length === 0 ? (
                        <div className="rounded-lg border border-dashed border-[#342D40] p-4 text-center text-xs text-[#8E8473]">
                          Đã tới điểm cuối nhánh. Bấm <strong>Lùi lại (Back)</strong> để thử lựa chọn khác.
                        </div>
                      ) : (
                        nextChoices.map(({ node: cnode, label, isJump }, idx) => {
                          const prev = getNodePreviewText(cnode);
                          const cStr = prev.handle ? tree.strings[prev.handle] : undefined;
                          const cAiText = cStr ? (edition === 'vi50' ? cStr.ai_suggest_vi50 || '' : cStr.ai_suggest_vi100 || '') : '';
                          const cSpk = resolveSpeaker(cnode.speaker_uuid, cnode.speaker_slot);
                          const cCombatTag = getChoiceCombatTag(combatProfile, activeCombatInfo.phase, cnode);
                          const cRoll = cnode.roll_skill || cnode.roll_ability
                            ? `[${cnode.roll_skill || cnode.roll_ability}${cnode.roll_dc_value !== null ? ` DC ${cnode.roll_dc_value}` : ''}]`
                            : cnode.roll_success === 1
                              ? '[✓ THẮNG ROLL]'
                              : cnode.roll_success === 0
                                ? '[✗ THUA ROLL]'
                                : '';
                          return (
                            <button
                              key={`${cnode.node_uuid}-${idx}`}
                              onClick={() => navigateTo(cnode.node_uuid, `Chọn ${label}`)}
                              className="group flex w-full items-start gap-3 rounded-xl border border-[#352E42] bg-[#17141E] p-3 text-left transition hover:border-[#D4AF6A] hover:bg-[#221D2D]"
                            >
                              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#D4AF6A]/60 bg-[#261F31] text-xs font-bold text-[#F0D08A] group-hover:bg-[#D4AF6A] group-hover:text-[#141018]">
                                {label}
                              </div>
                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                                  <span className="font-semibold text-[#D9CBB2]">{cSpk.name_vi}</span>
                                  <span className="text-[#8E8473]">({cnode.constructor})</span>
                                  {cCombatTag && (
                                    <span className={`rounded border px-1.5 py-0.5 text-[10px] ${cCombatTag.className}`}>
                                      {cCombatTag.labelVi}
                                    </span>
                                  )}
                                  {isJump && <span className="inline-flex items-center gap-0.5 text-teal-300"><CornerDownRight className="h-3 w-3" /> Jump</span>}
                                  {cRoll && <span className="rounded bg-purple-950/70 px-1.5 py-0.5 text-[10px] font-semibold text-purple-200">{cRoll}</span>}
                                  {cnode.approval_deltas.map((ad, ai) => (
                                    <span key={ai} className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${ad.delta > 0 ? 'bg-emerald-950/70 text-emerald-300' : 'bg-rose-950/70 text-rose-300'}`}>
                                      {ad.companion} {ad.delta > 0 ? `+${ad.delta}` : ad.delta}
                                    </span>
                                  ))}
                                </div>
                                <div className="mt-1 text-sm text-[#F5ECD9]">{prev.vi || prev.en}</div>
                                {prev.vi && prev.en && prev.vi !== prev.en && (
                                  <div className="mt-0.5 text-[11px] text-[#948977]">{prev.en}</div>
                                )}
                                {cAiText && cAiText !== prev.vi && (
                                  <div className="mt-1 rounded bg-purple-950/50 border border-purple-500/30 px-2 py-0.5 text-[11px] text-purple-200">
                                    ✨ Gợi ý AI: {cAiText}
                                  </div>
                                )}
                              </div>
                              <ArrowRight className="h-4 w-4 shrink-0 self-center text-[#6F6452] group-hover:text-[#D4AF6A]" />
                            </button>
                          );
                        })
                      )}
                    </div>
                  </>
                )}
              </div>
            )}
          </>
        )}
      </main>

      {/* RIGHT: Collapsible Consequences, Approval, Flags & Participants */}
      {showRightSidebar && (
        <aside className="w-[305px] xl:w-[340px] shrink-0 flex flex-col overflow-y-auto border-l border-[#2E2738] bg-[#141219] p-3 space-y-4">
          <div className="flex items-center justify-between border-b border-[#2A2336] pb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#F0D08A]">Hệ quả &amp; Cờ cốt truyện</span>
            <button
              type="button"
              onClick={() => setShowRightSidebar(false)}
              className="inline-flex items-center gap-1 rounded border border-[#383046] bg-[#1C1726] px-1.5 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-[#D4AF6A]"
            >
              Ẩn <PanelRightClose className="h-3 w-3" />
            </button>
          </div>
        {tree && activeNode ? (
          <>
            {/* Approval Rating */}
            <section className="rounded-xl border border-[#2E2738] bg-[#18151F] p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
                <Heart className="h-3.5 w-3.5 text-rose-400" /> Biến động Tình cảm (Approval)
              </div>
              {activeNode.approval_deltas.length === 0 ? (
                <div className="mt-2 text-xs text-[#857B6B]">Nút này không thay đổi điểm tình cảm.</div>
              ) : (
                <div className="mt-2 space-y-1.5">
                  {activeNode.approval_deltas.map((ad, i) => (
                    <div key={i} className={`flex items-center justify-between rounded-lg px-2.5 py-1.5 text-xs ${ad.delta > 0 ? 'bg-emerald-950/50 text-emerald-200 border border-emerald-500/30' : 'bg-rose-950/50 text-rose-200 border border-rose-500/30'}`}>
                      <span className="inline-flex items-center gap-1.5 font-medium">
                        {ad.delta > 0 ? <Heart className="h-3.5 w-3.5 text-emerald-400" /> : <HeartCrack className="h-3.5 w-3.5 text-rose-400" />}
                        {ad.companion}
                      </span>
                      <span className="font-bold">{ad.delta > 0 ? `+${ad.delta}` : ad.delta}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Action Consequences */}
            <section className="rounded-xl border border-[#2E2738] bg-[#18151F] p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
                <Swords className="h-3.5 w-3.5 text-amber-400" /> Hệ quả hành động
              </div>
              {activeNode.consequences.length === 0 ? (
                <div className="mt-2 text-xs text-[#857B6B]">Không phát hiện hệ quả đặc biệt (giao tranh/nhiệm vụ/vật phẩm).</div>
              ) : (
                <ul className="mt-2 space-y-1.5 text-xs">
                  {activeNode.consequences.map((c, i) => (
                    <li key={i} className={`rounded px-2 py-1.5 ${
                      c.kind === 'combat' ? 'bg-red-950/60 text-red-200' :
                      c.kind === 'quest' ? 'bg-amber-950/50 text-amber-200' :
                      c.kind === 'item' ? 'bg-emerald-950/50 text-emerald-200' :
                      'bg-purple-950/50 text-purple-200'
                    }`}>
                      {c.label}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* CheckFlags & SetFlags */}
            <section className="rounded-xl border border-[#2E2738] bg-[#18151F] p-3 space-y-2.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
                <Flag className="h-3.5 w-3.5 text-sky-400" /> Cờ cốt truyện (Flags)
              </div>
              <div>
                <div className="text-[11px] font-semibold text-sky-300">Điều kiện (CheckFlags: {activeNode.check_flags.length})</div>
                {activeNode.check_flags.length === 0 ? (
                  <div className="text-[11px] text-[#7E7464]">Không có</div>
                ) : (
                  <div className="mt-1 space-y-1">
                    {activeNode.check_flags.map((f, i) => (
                      <div key={i} className="rounded bg-[#110E16] px-2 py-1 text-[10px] break-all">
                        <span className={f.value ? 'text-emerald-300' : 'text-rose-300'}>{f.value ? 'TRUE' : 'FALSE'}</span>{' '}
                        <span className="text-[#E0D5C0]">{f.name}</span>{' '}
                        <span className="text-[#7E7464]">[{f.type}]</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <div className="text-[11px] font-semibold text-amber-300">Thiết lập sau nhánh (SetFlags: {activeNode.set_flags.length})</div>
                {activeNode.set_flags.length === 0 ? (
                  <div className="text-[11px] text-[#7E7464]">Không có</div>
                ) : (
                  <div className="mt-1 space-y-1">
                    {activeNode.set_flags.map((f, i) => (
                      <div key={i} className="rounded bg-[#110E16] px-2 py-1 text-[10px] break-all">
                        <span className={f.value ? 'text-emerald-300' : 'text-rose-300'}>SET {f.value ? 'TRUE' : 'FALSE'}</span>{' '}
                        <span className="text-[#E0D5C0]">{f.name}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>

            {/* Scene Participants */}
            <section className="rounded-xl border border-[#2E2738] bg-[#18151F] p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
                <GitBranch className="h-3.5 w-3.5" /> Nhân vật trong cảnh ({tree.dialog.speakers.length})
              </div>
              <div className="mt-2 space-y-1.5">
                {tree.dialog.speakers.map((s) => (
                  <div key={s.slot} className="flex items-center gap-2 rounded bg-[#110E16] p-1.5 text-xs">
                    <div className="h-7 w-7 shrink-0 overflow-hidden rounded border border-[#493E59] bg-[#1E1A26] flex items-center justify-center">
                      {s.portrait_url ? (
                        <img src={s.portrait_url} alt={s.name_vi} className="h-full w-full object-cover" onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }} />
                      ) : (
                        <User className="h-3.5 w-3.5 text-[#8E7A52]" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <div className="truncate font-medium text-[#EFE4CF]">#{s.slot} {s.name_vi}</div>
                      <div className="truncate text-[10px] text-[#958B79]">{s.race || 'Không rõ'} • {s.gender === 'Male' ? 'Nam' : s.gender === 'Female' ? 'Nữ' : 'Trung tính'}</div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </>
        ) : (
          <div className="text-xs text-[#7E7464]">Chưa chọn nút hội thoại.</div>
        )}
        </aside>
      )}
    </div>
  );
};
