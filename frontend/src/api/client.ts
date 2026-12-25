import type {
  AiBatchItem,
  AiBatchJob,
  AiContextStats,
  AiProfile,
  AiSettingsResponse,
  AiSuggestBranchResult,
  AiSuggestResult,
  AiTokenStats,
  AiTokenUsage,
  AiTranslateContextBatchResult,
  AiTranslateContextResult,
  BatchPreviewItem,
  CampStorylineResponse,
  CompanionAttitudeTier,
  DialogSummary,
  DialogTreeResponse,
  DiceResult,
  GlossaryTerm,
  ImportBatch,
  ImportDiffItem,
  MapBook,
  MapEncounter,
  MapRegion,
  PartyBanterPayload,
  ProjectStatus,
  QaResult,
  RecognizedTerm,
  StringItem,
  ViethoaDirInfo,
  ViethoaSyncResult,
  VoiceStatusResponse,
} from '../types/bg3';

async function apiFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {
      msg = (await res.text()) || msg;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getProjectStatus: () => apiFetch<ProjectStatus>('/api/project/status'),

  startExtract: (payload: {
    game_data_dir: string;
    release_dir: string;
    seed_viethoa: boolean;
    max_dialogs?: number;
  }) =>
    apiFetch<{ started: boolean; message: string }>('/api/project/extract', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  pickFolder: (title = 'Chọn thư mục', initial_dir = '') =>
    apiFetch<{ cancelled: boolean; path: string; error: string }>('/api/project/pick-folder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, initial_dir }),
    }),

  inspectViethoa: (path: string) =>
    apiFetch<ViethoaDirInfo>('/api/project/inspect-viethoa', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path }),
    }),

  syncViethoa: (payload: {
    folder: string;
    direction: 'pull' | 'push';
    overwrite_existing?: boolean;
    sync_glossary?: boolean;
    copy_runtime_shell?: boolean;
    set_as_active?: boolean;
  }) =>
    apiFetch<ViethoaSyncResult>('/api/project/sync-viethoa', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listDialogs: (params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== false) sp.set(k, String(v));
    });
    return apiFetch<{ total: number; items: DialogSummary[] }>(`/api/dialogs?${sp.toString()}`);
  },

  getDialogFacets: () =>
    apiFetch<{
      acts: { act: string; count: number }[];
      maps: { map_key: string; act: string; count: number }[];
      origins: { character_uuid: string; display_name_en: string; display_name_vi: string; portrait_url: string }[];
      top_speakers: { uuid: string; name: string; lines: number }[];
    }>('/api/dialogs/facets'),

  getDialogTree: (dialogUuid: string) => apiFetch<DialogTreeResponse>(`/api/dialogs/${encodeURIComponent(dialogUuid)}`),

  listStrings: (params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== false) sp.set(k, String(v));
    });
    return apiFetch<{ total: number; items: StringItem[] }>(`/api/strings?${sp.toString()}`);
  },

  getString: (handle: string) => apiFetch<StringItem>(`/api/strings/${encodeURIComponent(handle)}`),

  updateString: (
    handle: string,
    payload: {
      target_vi100?: string;
      target_vi50?: string;
      gender_variants?: { vi100?: Record<string, string>; vi50?: Record<string, string> };
      status?: string;
      review_state?: string;
      clear_ai_suggest_edition?: string;
      translator_note?: string;
      author?: string;
      action_type?: string;
    },
  ) =>
    apiFetch<StringItem>(`/api/strings/${encodeURIComponent(handle)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  validateString: (payload: { handle?: string; source_en: string; target_vi: string; string_type?: string; version?: number }) =>
    apiFetch<{ qa: QaResult; recognized_terms: RecognizedTerm[] }>('/api/strings/validate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listGlossary: (params: Record<string, string | number | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') sp.set(k, String(v));
    });
    return apiFetch<{ total: number; items: GlossaryTerm[]; categories: { category: string; count: number }[] }>(
      `/api/glossary?${sp.toString()}`,
    );
  },

  upsertTerm: (payload: Partial<GlossaryTerm> & { term_en: string; translation_vi: string }) =>
    apiFetch<{ id: string; saved: boolean }>('/api/glossary/term', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteTerm: (id: string) =>
    apiFetch<{ deleted: boolean }>(`/api/glossary/term/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  recognizeTerms: (source_en: string, target_vi = '') =>
    apiFetch<{ matches: RecognizedTerm[] }>('/api/glossary/recognize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_en, target_vi }),
    }),

  autocompleteTerms: (q: string) =>
    apiFetch<{ items: { id: string; term_en: string; translation_vi: string; category: string; description: string }[] }>(
      `/api/glossary/autocomplete?q=${encodeURIComponent(q)}`,
    ),

  importGlossaryFile: async (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiFetch<{ imported: number; filename: string }>('/api/glossary/import', { method: 'POST', body: fd });
  },

  batchPreview: (payload: Record<string, unknown>) =>
    apiFetch<{ total_matches: number; unsafe_count: number; items: BatchPreviewItem[] }>('/api/glossary/batch-preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  batchApply: (payload: { edition: string; replacements: { handle: string; after: string }[]; author?: string; skip_unsafe?: boolean }) =>
    apiFetch<{ batch_id: string; applied: number; skipped: number; edition: string }>('/api/glossary/batch-apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  batchUndo: (batchId: string) =>
    apiFetch<{ batch_id: string; reverted: number }>(`/api/glossary/batch-undo/${encodeURIComponent(batchId)}`, {
      method: 'POST',
    }),

  uploadImport: async (file: File, edition: string) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('edition', edition);
    return apiFetch<ImportBatch & { diff_total: number }>('/api/import/upload', { method: 'POST', body: fd });
  },

  listImportBatches: () => apiFetch<{ items: ImportBatch[] }>('/api/import/batches'),

  getImportItems: (batchId: string, params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') sp.set(k, String(v));
    });
    return apiFetch<{ total: number; items: ImportDiffItem[] }>(`/api/import/batches/${encodeURIComponent(batchId)}/items?${sp.toString()}`);
  },

  mergeImport: (
    batchId: string,
    payload: { handles?: string[]; mode: string; skip_unsafe?: boolean; custom_texts?: Record<string, string> },
  ) =>
    apiFetch<{ merged: number; undo_batch_id: string; edition: string }>(
      `/api/import/batches/${encodeURIComponent(batchId)}/merge`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) },
    ),

  undoMerge: (undoBatchId: string) =>
    apiFetch<{ reverted: number }>(`/api/import/undo/${encodeURIComponent(undoBatchId)}`, { method: 'POST' }),

  buildExport: (payload: { mode: string; edition: string; mod_name?: string; mod_author?: string; fallback_to_en?: boolean; output_dir?: string }) =>
    apiFetch<Record<string, unknown>>('/api/export/build', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listExports: () => apiFetch<{ items: { filename: string; file_size: number; download_url: string }[] }>('/api/export/files'),

  listMaps: () => apiFetch<{ items: MapRegion[] }>('/api/maps'),

  getMapDetail: (mapKey: string) =>
    apiFetch<{ map: MapRegion; encounters: MapEncounter[]; books?: MapBook[] }>(`/api/maps/${encodeURIComponent(mapKey)}`),

  getCampStoryline: (q = '', limit = 80) => {
    const sp = new URLSearchParams();
    if (q) sp.set('q', q);
    if (limit) sp.set('limit', String(limit));
    return apiFetch<CampStorylineResponse>(`/api/maps/camp/storyline?${sp.toString()}`);
  },

  getPartyBanter: (payload: {
    party_uuids: string[];
    map_key: string;
    exclude_dialog_uuids?: string[];
    party_attitudes?: Record<string, CompanionAttitudeTier>;
  }) =>
    apiFetch<{ banter: PartyBanterPayload | null }>('/api/maps/party/banter', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  getVoiceStatus: () => apiFetch<VoiceStatusResponse>('/api/voice/status'),

  getVoiceLineUrl: (handle: string, speakerUuid = '', genderSlot = -1) => {
    const sp = new URLSearchParams();
    if (speakerUuid) sp.set('speaker_uuid', speakerUuid);
    if (genderSlot >= 0) sp.set('gender_slot', String(genderSlot));
    const qs = sp.toString();
    return `/api/voice/line/${encodeURIComponent(handle)}${qs ? `?${qs}` : ''}`;
  },

  uploadMapBg: async (mapKey: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return apiFetch<{ image_url: string }>(`/api/maps/${encodeURIComponent(mapKey)}/background`, { method: 'POST', body: fd });
  },

  simulateDice: (dc: number, bonus: number, mode: string) =>
    apiFetch<DiceResult>(`/api/maps/dice/simulate?dc=${dc}&bonus=${bonus}&mode=${encodeURIComponent(mode)}`),

  // ── External OpenAI-Compatible AI Assistant ──
  aiGetSettings: () => apiFetch<AiSettingsResponse>('/api/ai/settings'),

  aiUpdateSettings: (payload: { active_profile_id?: string; system_prompt?: string }) =>
    apiFetch<AiSettingsResponse>('/api/ai/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiResetPrompt: () => apiFetch<AiSettingsResponse>('/api/ai/settings/reset-prompt', { method: 'POST' }),

  aiUpsertProfile: (payload: Partial<AiProfile> & { api_key?: string; clear_api_key?: boolean; set_active?: boolean }) =>
    apiFetch<{ profile: AiProfile; settings: AiSettingsResponse }>('/api/ai/profiles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiDeleteProfile: (profileId: string) =>
    apiFetch<AiSettingsResponse>(`/api/ai/profiles/${encodeURIComponent(profileId)}`, { method: 'DELETE' }),

  aiFetchModels: (payload: { profile_id?: string; base_url?: string; api_key?: string }) =>
    apiFetch<{ ok: boolean; models: string[]; count: number; error: string }>('/api/ai/models', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiTestConnection: (payload: { profile_id?: string; base_url?: string; api_key?: string; model?: string }) =>
    apiFetch<{
      ok: boolean;
      latency_ms: number;
      model_returned: string;
      sample_reply: string;
      usage: AiTokenUsage;
      error: string;
    }>('/api/ai/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiGetTokens: () => apiFetch<AiTokenStats>('/api/ai/tokens'),

  aiResetSessionTokens: () => apiFetch<AiTokenStats>('/api/ai/tokens/reset-session', { method: 'POST' }),

  aiSuggest: (payload: {
    handle: string;
    edition: 'vi100' | 'vi50';
    dialog_uuid?: string;
    node_uuid?: string;
    history_node_ids?: string[];
    profile_id?: string;
  }) =>
    apiFetch<AiSuggestResult>('/api/ai/suggest', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiSuggestBranch: (payload: {
    dialog_uuid: string;
    active_node_uuid: string;
    node_uuids?: string[];
    history_node_ids?: string[];
    edition: 'vi100' | 'vi50';
    max_nodes?: number;
    profile_id?: string;
  }) =>
    apiFetch<AiSuggestBranchResult>('/api/ai/suggest-branch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiApplySuggestion: (payload: {
    handle: string;
    edition: 'vi100' | 'vi50';
    text?: string;
    approve_as_human?: boolean;
    author?: string;
  }) =>
    apiFetch<StringItem>('/api/ai/apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiDismissSuggestion: (payload: { handle: string; edition: 'vi100' | 'vi50' }) =>
    apiFetch<StringItem>('/api/ai/dismiss', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiBatchPreview: (payload: Record<string, unknown>) =>
    apiFetch<{ total_matched: number; planned_count: number; sample: Record<string, string>[] }>('/api/ai/batch/preview-count', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiBatchStart: (payload: Record<string, unknown>) =>
    apiFetch<{ job: AiBatchJob; total_matched: number }>('/api/ai/batch/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiBatchJobs: () => apiFetch<{ items: AiBatchJob[] }>('/api/ai/batch/jobs'),

  aiBatchDetail: (jobId: string, itemStatus = '') =>
    apiFetch<{ job: AiBatchJob; items: AiBatchItem[] }>(
      `/api/ai/batch/${encodeURIComponent(jobId)}${itemStatus ? `?item_status=${encodeURIComponent(itemStatus)}` : ''}`,
    ),

  aiBatchPause: (jobId: string) =>
    apiFetch<AiBatchJob>(`/api/ai/batch/${encodeURIComponent(jobId)}/pause`, { method: 'POST' }),

  aiBatchResume: (jobId: string, payload?: { concurrency?: number; retry_errors?: boolean; profile_id?: string }) =>
    apiFetch<AiBatchJob>(`/api/ai/batch/${encodeURIComponent(jobId)}/resume`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    }),

  aiBatchCancel: (jobId: string) =>
    apiFetch<AiBatchJob>(`/api/ai/batch/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' }),

  aiBatchApplyAll: (jobId: string, payload?: { handles?: string[]; overwrite_existing?: boolean }) =>
    apiFetch<{ applied: number; skipped: number; undo_batch_id: string; edition: string }>(
      `/api/ai/batch/${encodeURIComponent(jobId)}/apply-all`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload || {}),
      },
    ),

  aiGetContextStats: () => apiFetch<AiContextStats>('/api/ai/context-stats'),

  aiTranslateContext: (payload: {
    dialog_uuid: string;
    active_node_uuid?: string | null;
    include_nodes?: boolean;
    node_only?: boolean;
    max_nodes?: number;
    force?: boolean;
    profile_id?: string;
  }) =>
    apiFetch<AiTranslateContextResult>('/api/ai/translate-context', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  aiTranslateContextBatch: (payload: {
    act?: string;
    map_key?: string;
    q?: string;
    limit?: number;
    concurrency?: number;
    include_nodes?: boolean;
    force?: boolean;
    profile_id?: string;
  }) =>
    apiFetch<AiTranslateContextBatchResult>('/api/ai/translate-context-batch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
};
