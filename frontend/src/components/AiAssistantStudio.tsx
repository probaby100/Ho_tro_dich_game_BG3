import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Eye,
  EyeOff,
  FileCode2,
  GitBranch,
  KeyRound,
  Languages,
  Layers,
  Loader2,
  Pause,
  Play,
  PlugZap,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import type {
  AiBatchItem,
  AiBatchJob,
  AiContextStats,
  AiProfile,
  AiSettingsResponse,
  AiTranslateContextBatchResult,
} from '../types/bg3';

interface Props {
  onTokensChanged: () => void;
  onOpenDialog: (dialogUuid: string, nodeUuid?: string) => void;
}

const JOB_STATUS_STYLE: Record<string, string> = {
  running: 'border-sky-500/50 bg-sky-950/60 text-sky-200',
  paused: 'border-amber-500/50 bg-amber-950/60 text-amber-200',
  completed: 'border-emerald-500/50 bg-emerald-950/60 text-emerald-200',
  cancelled: 'border-zinc-500/50 bg-zinc-900 text-zinc-300',
  error: 'border-rose-500/50 bg-rose-950/60 text-rose-200',
};

const JOB_STATUS_VI: Record<string, string> = {
  running: 'Đang chạy',
  paused: 'Tạm dừng (Checkpoint)',
  completed: 'Hoàn tất',
  cancelled: 'Đã hủy',
  error: 'Lỗi',
};

export const AiAssistantStudio: React.FC<Props> = ({ onTokensChanged, onOpenDialog }) => {
  const [subTab, setSubTab] = useState<'settings' | 'batch' | 'prompt'>('settings');
  const [settings, setSettings] = useState<AiSettingsResponse | null>(null);
  const [toast, setToast] = useState('');
  const [errMsg, setErrMsg] = useState('');

  // Profile editor state
  const [selectedId, setSelectedId] = useState('');
  const [pName, setPName] = useState('');
  const [pPreset, setPPreset] = useState('vilao');
  const [pBaseUrl, setPBaseUrl] = useState('https://api.vilao.ai/v1');
  const [pApiKey, setPApiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [pModel, setPModel] = useState('gpt-4o-mini');
  const [pTemp, setPTemp] = useState(0.3);
  const [pTimeout, setPTimeout] = useState(60);
  const [pConc, setPConc] = useState(4);
  const [savingProf, setSavingProf] = useState(false);

  // Remote models & test connection
  const [remoteModels, setRemoteModels] = useState<string[]>([]);
  const [loadingModels, setLoadingModels] = useState(false);
  const [modelsNote, setModelsNote] = useState('');
  const [testingConn, setTestingConn] = useState(false);
  const [testResult, setTestResult] = useState<{
    ok: boolean;
    latency_ms: number;
    model_returned: string;
    sample_reply: string;
    error: string;
    usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
  } | null>(null);

  // System prompt state
  const [promptDraft, setPromptDraft] = useState('');
  const [savingPrompt, setSavingPrompt] = useState(false);

  // Batch Suggest state
  const [bScope, setBScope] = useState<'untranslated' | 'no_ai_suggest' | 'filtered'>('untranslated');
  const [bEdition, setBEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [bAct, setBAct] = useState('');
  const [bMapKey, setBMapKey] = useState('');
  const [bSpeaker, setBSpeaker] = useState('');
  const [bCategory, setBCategory] = useState('');
  const [bDialogQ, setBDialogQ] = useState('');
  const [bLimit, setBLimit] = useState(100);
  const [bConc, setBConc] = useState(4);
  const [bApplyEmpty, setBApplyEmpty] = useState(false);
  const [bPreview, setBPreview] = useState<{ total_matched: number; planned_count: number; sample: Record<string, string>[] } | null>(null);
  const [jobs, setJobs] = useState<AiBatchJob[]>([]);
  const [activeJobId, setActiveJobId] = useState('');
  const [jobDetail, setJobDetail] = useState<{ job: AiBatchJob; items: AiBatchItem[] } | null>(null);
  const [startingBatch, setStartingBatch] = useState(false);

  // Batch Larian Context (Synopsis / HowToTrigger / NodeContext) state
  const [ctxStats, setCtxStats] = useState<AiContextStats | null>(null);
  const [cAct, setCAct] = useState('');
  const [cMapKey, setCMapKey] = useState('');
  const [cQuery, setCQuery] = useState('');
  const [cLimit, setCLimit] = useState(20);
  const [cIncludeNodes, setCIncludeNodes] = useState(false);
  const [cRunning, setCRunning] = useState(false);
  const [cResult, setCResult] = useState<AiTranslateContextBatchResult | null>(null);

  const flash = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(''), 2800);
  };

  const hydrateForm = (prof: AiProfile) => {
    setSelectedId(prof.id);
    setPName(prof.name);
    setPPreset(prof.preset);
    setPBaseUrl(prof.base_url);
    setPApiKey('');
    setShowKey(false);
    setPModel(prof.model);
    setPTemp(prof.temperature);
    setPTimeout(prof.timeout_sec);
    setPConc(prof.concurrency_default);
    setTestResult(null);
    setModelsNote('');
  };

  const loadSettings = async (keepSelection = false) => {
    try {
      const res = await api.aiGetSettings();
      setSettings(res);
      setPromptDraft(res.system_prompt);
      const targetId = keepSelection && selectedId ? selectedId : res.active_profile_id;
      const found = res.profiles.find((p) => p.id === targetId) || res.profiles[0];
      if (found) hydrateForm(found);
      onTokensChanged();
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const loadJobs = async () => {
    try {
      const res = await api.aiBatchJobs();
      setJobs(res.items);
      if (!activeJobId && res.items.length > 0) {
        setActiveJobId(res.items[0].job_id);
      }
    } catch {
      // ignore
    }
  };

  const loadContextStats = async () => {
    try {
      const st = await api.aiGetContextStats();
      setCtxStats(st);
    } catch {
      // ignore
    }
  };

  const handleRunContextBatch = async () => {
    setCRunning(true);
    setErrMsg('');
    setCResult(null);
    try {
      const res = await api.aiTranslateContextBatch({
        act: cAct,
        map_key: cMapKey,
        q: cQuery,
        limit: cLimit,
        concurrency: Math.min(8, Math.max(1, bConc || 3)),
        include_nodes: cIncludeNodes,
      });
      setCResult(res);
      setCtxStats(res.stats);
      onTokensChanged();
      flash(`Đã dịch ${res.succeeded}/${res.total_targeted} ngữ cảnh hội thoại và lưu cache SQLite.`);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setCRunning(false);
    }
  };

  useEffect(() => {
    loadSettings(false);
    loadJobs();
    loadContextStats();
  }, []);

  // Poll active batch job while running
  const hasRunningJob = jobs.some((j) => j.status === 'running') || jobDetail?.job.status === 'running';
  useEffect(() => {
    if (!activeJobId) {
      setJobDetail(null);
      return;
    }
    const fetchOne = () => {
      api.aiBatchDetail(activeJobId).then((d) => {
        setJobDetail(d);
        setJobs((prev) => prev.map((j) => (j.job_id === d.job.job_id ? d.job : j)));
      }).catch(() => {});
    };
    fetchOne();
    if (!hasRunningJob) return;
    const iv = setInterval(() => {
      fetchOne();
      onTokensChanged();
      api.aiGetTokens().then((tk) => setSettings((prev) => (prev ? { ...prev, tokens: tk } : prev))).catch(() => {});
    }, 1000);
    return () => clearInterval(iv);
  }, [activeJobId, hasRunningJob]);

  const currentProfile = settings?.profiles.find((p) => p.id === selectedId) || null;

  const handleSelectPresetNew = (presetId: string) => {
    const preset = settings?.presets.find((x) => x.id === presetId);
    setSelectedId('');
    setPName(preset ? `${preset.label.split(' (')[0]} mới` : 'Gateway mới');
    setPPreset(presetId);
    setPBaseUrl(preset?.base_url || '');
    setPApiKey('');
    setPModel(preset?.default_model || '');
    setPTemp(0.3);
    setPTimeout(60);
    setPConc(4);
    setTestResult(null);
    setRemoteModels([]);
    setModelsNote('');
  };

  const handleSaveProfile = async (setActive = false) => {
    setErrMsg('');
    setSavingProf(true);
    try {
      const res = await api.aiUpsertProfile({
        id: selectedId,
        name: pName.trim() || 'Profile AI',
        preset: pPreset,
        base_url: pBaseUrl.trim(),
        api_key: pApiKey.trim() ? pApiKey.trim() : '__KEEP__',
        model: pModel.trim(),
        temperature: pTemp,
        timeout_sec: pTimeout,
        concurrency_default: pConc,
        set_active: setActive || !selectedId,
      });
      setSettings(res.settings);
      if (res.profile) hydrateForm(res.profile);
      flash('Đã lưu Profile cục bộ (data/ai_settings.local.json)!');
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingProf(false);
    }
  };

  const handleClearKey = async () => {
    if (!selectedId) {
      setPApiKey('');
      return;
    }
    const res = await api.aiUpsertProfile({ id: selectedId, clear_api_key: true });
    setSettings(res.settings);
    if (res.profile) hydrateForm(res.profile);
    flash('Đã xóa API Key khỏi Profile này.');
  };

  const handleSetActive = async (pid: string) => {
    const res = await api.aiUpdateSettings({ active_profile_id: pid });
    setSettings(res);
    flash('Đã chuyển Profile AI mặc định!');
  };

  const handleDeleteProfile = async (pid: string) => {
    try {
      const res = await api.aiDeleteProfile(pid);
      setSettings(res);
      if (selectedId === pid && res.profiles[0]) hydrateForm(res.profiles[0]);
      flash('Đã xóa Profile.');
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleFetchModels = async () => {
    setLoadingModels(true);
    setModelsNote('');
    setErrMsg('');
    try {
      const res = await api.aiFetchModels({
        profile_id: selectedId,
        base_url: pBaseUrl.trim(),
        api_key: pApiKey.trim() ? pApiKey.trim() : '__KEEP__',
      });
      if (res.ok) {
        setRemoteModels(res.models);
        setModelsNote(`Đã tải ${res.count} model từ GET /models.`);
        if (!pModel && res.models[0]) setPModel(res.models[0]);
      } else {
        setModelsNote(res.error || 'Không tải được danh sách model — bạn vẫn có thể nhập tay tên model.');
      }
    } catch (e) {
      setModelsNote(e instanceof Error ? e.message : String(e));
    } finally {
      setLoadingModels(false);
    }
  };

  const handleTestConnection = async () => {
    setTestingConn(true);
    setTestResult(null);
    setErrMsg('');
    try {
      const res = await api.aiTestConnection({
        profile_id: selectedId,
        base_url: pBaseUrl.trim(),
        api_key: pApiKey.trim() ? pApiKey.trim() : '__KEEP__',
        model: pModel.trim(),
      });
      setTestResult(res);
      onTokensChanged();
      api.aiGetTokens().then((tk) => setSettings((prev) => (prev ? { ...prev, tokens: tk } : prev))).catch(() => {});
    } catch (e) {
      setTestResult({ ok: false, latency_ms: 0, model_returned: pModel, sample_reply: '', error: String(e) });
    } finally {
      setTestingConn(false);
    }
  };

  const handleSavePrompt = async () => {
    setSavingPrompt(true);
    try {
      const res = await api.aiUpdateSettings({ system_prompt: promptDraft });
      setSettings(res);
      flash('Đã lưu System Prompt văn phong!');
    } finally {
      setSavingPrompt(false);
    }
  };

  const handleResetPrompt = async () => {
    const res = await api.aiResetPrompt();
    setSettings(res);
    setPromptDraft(res.system_prompt);
    flash('Đã khôi phục System Prompt mặc định (Dark Fantasy phương Tây).');
  };

  const handleResetTokens = async () => {
    const tk = await api.aiResetSessionTokens();
    setSettings((prev) => (prev ? { ...prev, tokens: tk } : prev));
    onTokensChanged();
    flash('Đã đặt lại bộ đếm token của phiên hiện tại.');
  };

  const handleBatchPreview = async () => {
    setErrMsg('');
    try {
      const res = await api.aiBatchPreview({
        scope: bScope,
        edition: bEdition,
        act: bAct,
        map_key: bMapKey,
        speaker_name: bSpeaker,
        category: bCategory,
        dialog_query: bDialogQ,
        limit: bLimit,
      });
      setBPreview(res);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleBatchStart = async () => {
    setErrMsg('');
    setStartingBatch(true);
    try {
      const res = await api.aiBatchStart({
        scope: bScope,
        edition: bEdition,
        act: bAct,
        map_key: bMapKey,
        speaker_name: bSpeaker,
        category: bCategory,
        dialog_query: bDialogQ,
        limit: bLimit,
        concurrency: bConc,
        apply_to_empty: bApplyEmpty,
        profile_id: settings?.active_profile_id || selectedId,
      });
      setJobs((prev) => [res.job, ...prev]);
      setActiveJobId(res.job.job_id);
      flash(`Đã bắt đầu dịch gợi ý ${res.job.total_items} dòng (${res.job.concurrency} luồng)!`);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setStartingBatch(false);
    }
  };

  const handleBatchPause = async (jid: string) => {
    const j = await api.aiBatchPause(jid);
    setJobs((prev) => prev.map((x) => (x.job_id === jid ? j : x)));
    flash('Đã tạm dừng & lưu checkpoint trong SQLite.');
  };

  const handleBatchResume = async (jid: string) => {
    setErrMsg('');
    try {
      const j = await api.aiBatchResume(jid, { concurrency: bConc, retry_errors: true });
      setJobs((prev) => prev.map((x) => (x.job_id === jid ? j : x)));
      setActiveJobId(jid);
      flash('Đã tiếp tục từ checkpoint!');
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleBatchCancel = async (jid: string) => {
    const j = await api.aiBatchCancel(jid);
    setJobs((prev) => prev.map((x) => (x.job_id === jid ? j : x)));
    flash('Đã hủy lô dịch gợi ý.');
  };

  const handleBatchApplyAll = async (jid: string) => {
    const res = await api.aiBatchApplyAll(jid, { overwrite_existing: false });
    flash(`Đã áp dụng ${res.applied} gợi ý hợp lệ vào ô trống (nhãn Gợi ý AI — Chờ duyệt), bỏ qua ${res.skipped} dòng đã có bản dịch/đã duyệt.`);
  };

  const sessTok = settings?.tokens.session;
  const cumTok = settings?.tokens.cumulative;

  return (
    <div className="mx-auto max-w-7xl space-y-4 p-5">
      {/* Top Sub-tabs + Session Token Summary */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setSubTab('settings')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'settings' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F] text-[#D8CEBC]'}`}
          >
            <KeyRound className="h-4 w-4" /> Cài đặt AI &amp; API Key (Profiles)
          </button>
          <button
            onClick={() => { setSubTab('batch'); loadJobs(); }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'batch' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F] text-[#D8CEBC]'}`}
          >
            <Layers className="h-4 w-4" /> Dịch Gợi Ý Hàng Loạt (Batch)
          </button>
          <button
            onClick={() => { setSubTab('prompt'); loadSettings(true); }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'prompt' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F] text-[#D8CEBC]'}`}
          >
            <FileCode2 className="h-4 w-4" /> System Prompt &amp; Thống kê Token
          </button>
        </div>

        <div className="flex items-center gap-2 text-xs">
          {toast && <span className="inline-flex items-center gap-1 text-emerald-300"><CheckCircle2 className="h-4 w-4" /> {toast}</span>}
          <span className="inline-flex items-center gap-1.5 rounded-full border border-purple-500/40 bg-purple-950/40 px-3 py-1 text-[11px] text-purple-200">
            <Activity className="h-3.5 w-3.5" /> Phiên: <strong>{(sessTok?.total_tokens ?? 0).toLocaleString('vi-VN')}</strong> tok
          </span>
        </div>
      </div>

      {errMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-xs text-rose-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" /> {errMsg}
        </div>
      )}

      {/* SUB-TAB 1: PROFILES & API KEYS */}
      {subTab === 'settings' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left: Profile List & Presets */}
          <div className="space-y-3 lg:col-span-4">
            <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-3.5 space-y-2.5">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">Tạo nhanh từ Preset</div>
              <div className="grid grid-cols-2 gap-1.5">
                {(settings?.presets || []).map((pr) => (
                  <button
                    key={pr.id}
                    onClick={() => handleSelectPresetNew(pr.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#3B3348] bg-[#211C2A] px-2.5 py-2 text-left text-[11px] text-[#EFE4CF] hover:border-[#D4AF6A]"
                  >
                    <Plus className="h-3 w-3 shrink-0 text-[#D4AF6A]" />
                    <span className="truncate">{pr.label.split(' (')[0]}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-3.5 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">
                Danh sách Profile ({settings?.profiles.length ?? 0})
              </div>
              <div className="space-y-1.5">
                {(settings?.profiles || []).map((p) => {
                  const isActive = settings?.active_profile_id === p.id;
                  const isSel = selectedId === p.id;
                  return (
                    <div
                      key={p.id}
                      onClick={() => hydrateForm(p)}
                      className={`cursor-pointer rounded-lg border p-2.5 text-xs transition ${
                        isSel ? 'border-[#D4AF6A] bg-[#262033]' : 'border-[#2D2638] bg-[#120F17] hover:border-[#6F5A34]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-semibold text-[#FFF3DC]">{p.name}</span>
                        {isActive ? (
                          <span className="shrink-0 rounded bg-emerald-900/70 px-1.5 py-0.5 text-[9px] font-bold text-emerald-200">ĐANG DÙNG</span>
                        ) : (
                          <button
                            onClick={(e) => { e.stopPropagation(); handleSetActive(p.id); }}
                            className="shrink-0 rounded bg-[#2B2438] px-1.5 py-0.5 text-[9px] text-[#D8CEBC] hover:bg-[#D4AF6A] hover:text-[#141018]"
                          >
                            Chọn dùng
                          </button>
                        )}
                      </div>
                      <div className="mt-1 truncate font-mono text-[10px] text-[#9E9482]">{p.base_url || '(Chưa nhập URL)'}</div>
                      <div className="mt-1 flex items-center justify-between text-[10px]">
                        <span className="truncate text-[#C9BFA9]">{p.model || '(Chưa chọn model)'}</span>
                        <span className={p.has_api_key ? 'text-emerald-300' : 'text-amber-300'}>
                          {p.has_api_key ? `🔑 ${p.api_key_masked}` : 'Chưa nhập key'}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-xl border border-emerald-500/35 bg-emerald-950/30 p-3 text-[11px] text-emerald-200 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold">
                <ShieldCheck className="h-4 w-4 text-emerald-400" /> Bảo mật API Key cục bộ
              </div>
              <p className="opacity-90">
                API Key chỉ được lưu cục bộ trên máy bạn tại <code>data/ai_settings.local.json</code> (hoặc đọc từ tệp <code>.env</code>). Tuyệt đối không đóng gói vào <code>.bg3vh</code>, <code>.pak</code>, <code>.xml</code> hay gói chia sẻ <code>.bg3proj.zip</code>.
              </p>
            </div>
          </div>

          {/* Right: Profile Editor */}
          <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-5 space-y-4 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#2A2435] pb-3">
              <div>
                <h2 className="font-display text-sm font-bold text-[#F0D08A]">
                  {selectedId ? 'Chỉnh sửa Profile kết nối AI' : 'Tạo Profile kết nối AI mới'}
                </h2>
                <p className="text-[11px] text-[#9E9482]">Hỗ trợ chuẩn OpenAI-compatible (<code>/models</code> &amp; <code>/chat/completions</code>), tương thích Vilao AI, OpenAI, DeepSeek và gateway tự triển khai.</p>
              </div>
              {selectedId && (settings?.profiles.length || 0) > 1 && (
                <button
                  onClick={() => handleDeleteProfile(selectedId)}
                  className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-950/40 px-2.5 py-1.5 text-xs text-rose-200 hover:bg-rose-900/60"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Xóa Profile
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
              <div>
                <label htmlFor="ai-prof-name" className="mb-1 block text-[#CFC4B0]">Tên Profile</label>
                <input
                  id="ai-prof-name"
                  name="profile_name"
                  value={pName}
                  onChange={(e) => setPName(e.target.value)}
                  placeholder="vd: Vilao AI (Chính)"
                  className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] px-3 py-2 text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="ai-prof-preset" className="mb-1 block text-[#CFC4B0]">Nhà cung cấp / Preset</label>
                <select
                  id="ai-prof-preset"
                  name="preset"
                  value={pPreset}
                  onChange={(e) => {
                    const v = e.target.value;
                    setPPreset(v);
                    const pr = settings?.presets.find((x) => x.id === v);
                    if (pr && pr.base_url) setPBaseUrl(pr.base_url);
                    if (pr && pr.default_model) setPModel(pr.default_model);
                  }}
                  className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] px-3 py-2 text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                >
                  {(settings?.presets || []).map((pr) => (
                    <option key={pr.id} value={pr.id}>{pr.label}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="text-xs">
              <label htmlFor="ai-base-url" className="mb-1 block text-[#CFC4B0]">Base URL (chuẩn OpenAI /v1)</label>
              <input
                id="ai-base-url"
                name="base_url"
                value={pBaseUrl}
                onChange={(e) => setPBaseUrl(e.target.value)}
                placeholder="https://api.vilao.ai/v1"
                className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] px-3 py-2 font-mono text-xs text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
              />
            </div>

            <div className="text-xs">
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor="ai-api-key" className="text-[#CFC4B0]">
                  API Key {currentProfile?.has_api_key ? <span className="ml-1 text-emerald-300">(Đã lưu cục bộ: {currentProfile.api_key_masked})</span> : <span className="ml-1 text-amber-300">(Chưa lưu)</span>}
                </label>
                {currentProfile?.has_api_key && (
                  <button onClick={handleClearKey} className="text-[10px] text-rose-300 hover:underline">Xóa key đã lưu</button>
                )}
              </div>
              <div className="relative">
                <input
                  id="ai-api-key"
                  name="api_key"
                  type={showKey ? 'text' : 'password'}
                  autoComplete="off"
                  value={pApiKey}
                  onChange={(e) => setPApiKey(e.target.value)}
                  placeholder={currentProfile?.has_api_key ? 'Để trống nếu giữ nguyên API Key đã lưu...' : 'sk-...'}
                  className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] py-2 pl-3 pr-10 font-mono text-xs text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowKey((s) => !s)}
                  aria-label="Hiện/ẩn API Key"
                  className="absolute right-2.5 top-2 text-[#9E9482] hover:text-[#F0D08A]"
                >
                  {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div className="space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label htmlFor="ai-model-input" className="text-[#CFC4B0]">Model (nhập tay hoặc chọn từ danh sách)</label>
                <button
                  onClick={handleFetchModels}
                  disabled={loadingModels || !pBaseUrl.trim()}
                  className="inline-flex items-center gap-1 rounded border border-[#D4AF6A]/50 bg-[#231D2D] px-2.5 py-1 text-[11px] font-semibold text-[#F0D08A] hover:bg-[#2F273C] disabled:opacity-45"
                >
                  {loadingModels ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />} Tải danh sách Model
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                <input
                  id="ai-model-input"
                  name="model"
                  value={pModel}
                  onChange={(e) => setPModel(e.target.value)}
                  placeholder="vd: gpt-4o-mini, deepseek-chat, gemini-2.5-flash..."
                  className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] px-3 py-2 font-mono text-xs text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                />
                <select
                  aria-label="Chọn model từ gateway"
                  name="model_select"
                  value={remoteModels.includes(pModel) ? pModel : ''}
                  onChange={(e) => { if (e.target.value) setPModel(e.target.value); }}
                  className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] px-3 py-2 text-xs text-[#E3D8C3]"
                >
                  <option value="">
                    {remoteModels.length > 0 ? `-- Chọn từ ${remoteModels.length} model đã tải --` : '-- Bấm "Tải danh sách Model" để nạp --'}
                  </option>
                  {remoteModels.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
              {modelsNote && <div className="text-[11px] text-[#BFB4A0]">{modelsNote}</div>}
            </div>

            <div className="grid grid-cols-3 gap-3 text-xs">
              <div>
                <label htmlFor="ai-temp" className="mb-1 block text-[#CFC4B0]">Temperature ({pTemp})</label>
                <input id="ai-temp" name="temperature" type="number" step="0.1" min="0" max="1.5" value={pTemp} onChange={(e) => setPTemp(Number(e.target.value))} className="w-full rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
              <div>
                <label htmlFor="ai-timeout" className="mb-1 block text-[#CFC4B0]">Timeout (giây)</label>
                <input id="ai-timeout" name="timeout_sec" type="number" min="10" max="300" value={pTimeout} onChange={(e) => setPTimeout(Number(e.target.value))} className="w-full rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
              <div>
                <label htmlFor="ai-conc" className="mb-1 block text-[#CFC4B0]">Luồng mặc định (1–16)</label>
                <input id="ai-conc" name="concurrency_default" type="number" min="1" max="16" value={pConc} onChange={(e) => setPConc(Number(e.target.value))} className="w-full rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-2">
              <button
                onClick={() => handleSaveProfile(false)}
                disabled={savingProf}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-4 py-2 text-xs font-bold text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" /> {savingProf ? 'Đang lưu...' : 'Lưu Profile'}
              </button>
              <button
                onClick={() => handleSaveProfile(true)}
                disabled={savingProf}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/50 bg-emerald-950/50 px-4 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-900/60"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Lưu &amp; Đặt làm mặc định
              </button>
              <button
                onClick={handleTestConnection}
                disabled={testingConn || !pBaseUrl.trim() || !pModel.trim()}
                className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-purple-400/50 bg-purple-950/60 px-4 py-2 text-xs font-semibold text-purple-200 hover:bg-purple-900/70 disabled:opacity-45"
              >
                {testingConn ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PlugZap className="h-3.5 w-3.5" />} Kiểm tra kết nối (Test)
              </button>
            </div>

            {testResult && (
              <div className={`rounded-xl border p-3 text-xs ${testResult.ok ? 'border-emerald-500/50 bg-emerald-950/40 text-emerald-100' : 'border-rose-500/50 bg-rose-950/40 text-rose-100'}`}>
                {testResult.ok ? (
                  <div className="space-y-1">
                    <div className="font-bold text-emerald-300">
                      ✓ Kết nối thành công ({testResult.latency_ms} ms) — Model: {testResult.model_returned}
                    </div>
                    <div>Dịch thử <em>&ldquo;Praise the Absolute!&rdquo;</em>: <strong>{testResult.sample_reply}</strong></div>
                    {testResult.usage && (
                      <div className="text-[10px] text-emerald-300/80">
                        Token: prompt {testResult.usage.prompt_tokens} + completion {testResult.usage.completion_tokens} = {testResult.usage.total_tokens}
                      </div>
                    )}
                  </div>
                ) : (
                  <div>
                    <strong className="text-rose-300">✗ Kết nối thất bại:</strong> {testResult.error}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* SUB-TAB 2: BATCH SUGGEST WITH CHECKPOINT */}
      {subTab === 'batch' && (
        <div className="space-y-4">
          <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-[#F0D08A] flex items-center gap-1.5">
                <Sparkles className="h-4 w-4 text-purple-300" /> Cấu hình Dịch Gợi Ý Hàng Loạt (Lưu Checkpoint SQLite)
              </div>
              <span className="text-[11px] text-[#9E9482]">
                Profile đang dùng: <strong className="text-[#F0D08A]">{settings?.profiles.find((p) => p.id === settings.active_profile_id)?.name || '—'}</strong> ({settings?.profiles.find((p) => p.id === settings.active_profile_id)?.model || '—'})
              </span>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label htmlFor="b-scope" className="mb-1 block text-[10px] text-[#A69C8A]">Phạm vi dòng</label>
                <select id="b-scope" name="batch_scope" value={bScope} onChange={(e) => setBScope(e.target.value as 'untranslated' | 'no_ai_suggest' | 'filtered')} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="untranslated">Chỉ dòng chưa dịch (Chưa dịch)</option>
                  <option value="no_ai_suggest">Dòng chưa có gợi ý AI</option>
                  <option value="filtered">Tất cả dòng khớp bộ lọc (không ghi đè)</option>
                </select>
              </div>
              <div>
                <label htmlFor="b-edition" className="mb-1 block text-[10px] text-[#A69C8A]">Phiên bản đích</label>
                <select id="b-edition" name="batch_edition" value={bEdition} onChange={(e) => setBEdition(e.target.value as 'vi100' | 'vi50')} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="vi100">Bản 100 (Việt hóa 100%)</option>
                  <option value="vi50">Bản 50 (Giữ thuật ngữ gốc)</option>
                </select>
              </div>
              <div>
                <label htmlFor="b-act" className="mb-1 block text-[10px] text-[#A69C8A]">Chương (Act)</label>
                <select id="b-act" name="batch_act" value={bAct} onChange={(e) => setBAct(e.target.value)} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="">Tất cả Chương</option>
                  <option value="Act 1">Act 1</option>
                  <option value="Act 1b">Act 1b</option>
                  <option value="Act 2">Act 2</option>
                  <option value="Act 3">Act 3</option>
                  <option value="Camp">Camp</option>
                  <option value="System/Global">System/Global</option>
                </select>
              </div>
              <div>
                <label htmlFor="b-map" className="mb-1 block text-[10px] text-[#A69C8A]">Bản đồ (Map)</label>
                <select id="b-map" name="batch_map" value={bMapKey} onChange={(e) => setBMapKey(e.target.value)} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="">Tất cả Bản đồ</option>
                  <option value="TUT_Avernus_C">TUT_Avernus_C</option>
                  <option value="WLD_Main_A">WLD_Main_A</option>
                  <option value="UND_Underdark">UND_Underdark</option>
                  <option value="CRE_Main_A">CRE_Main_A</option>
                  <option value="SCL_Main_A">SCL_Main_A</option>
                  <option value="CTY_Main_A">CTY_Main_A</option>
                </select>
              </div>
              <div>
                <label htmlFor="b-speaker" className="mb-1 block text-[10px] text-[#A69C8A]">Lọc theo nhân vật (Speaker)</label>
                <input id="b-speaker" name="batch_speaker" value={bSpeaker} onChange={(e) => setBSpeaker(e.target.value)} placeholder="vd: Astarion, Kagha..." className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
              <div>
                <label htmlFor="b-cat" className="mb-1 block text-[10px] text-[#A69C8A]">Nhóm dữ liệu</label>
                <select id="b-cat" name="batch_category" value={bCategory} onChange={(e) => setBCategory(e.target.value)} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="">Mọi loại</option>
                  <option value="dialog">Hội thoại</option>
                  <option value="narrator">Người Dẫn Truyện</option>
                  <option value="general">UI / Vật phẩm / Sách</option>
                </select>
              </div>
              <div>
                <label htmlFor="b-dlg" className="mb-1 block text-[10px] text-[#A69C8A]">Lọc tên cảnh / file hội thoại</label>
                <input id="b-dlg" name="batch_dialog" value={bDialogQ} onChange={(e) => setBDialogQ(e.target.value)} placeholder="vd: DEN_ShadowDruid..." className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="b-limit" className="mb-1 block text-[10px] text-[#A69C8A]">Tối đa (dòng)</label>
                  <input id="b-limit" name="batch_limit" type="number" min="1" max="10000" value={bLimit} onChange={(e) => setBLimit(Number(e.target.value))} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2 py-1.5" />
                </div>
                <div>
                  <label htmlFor="b-conc" className="mb-1 block text-[10px] text-[#A69C8A]">Luồng (1–16)</label>
                  <input id="b-conc" name="batch_concurrency" type="number" min="1" max="16" value={bConc} onChange={(e) => setBConc(Number(e.target.value))} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2 py-1.5" />
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <label className="flex items-center gap-2 text-[11px] text-[#D8CEBC] cursor-pointer">
                <input type="checkbox" checked={bApplyEmpty} onChange={(e) => setBApplyEmpty(e.target.checked)} className="accent-[#D4AF6A]" />
                Tự điền vào ô <strong>đang trống</strong> (gắn nhãn <code>Gợi ý AI (Chờ duyệt)</code> — tuyệt đối không ghi đè dòng đã có người dịch)
              </label>
              <div className="flex items-center gap-2">
                <button onClick={handleBatchPreview} className="rounded-lg border border-[#D4AF6A]/50 bg-[#231D2D] px-3 py-1.5 font-semibold text-[#F0D08A] hover:bg-[#2F273C]">
                  Xem trước số dòng khớp
                </button>
                <button
                  onClick={handleBatchStart}
                  disabled={startingBatch}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-4 py-1.5 font-bold text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" /> {startingBatch ? 'Đang khởi chạy...' : 'Bắt đầu dịch gợi ý'}
                </button>
              </div>
            </div>

            {bPreview && (
              <div className="rounded-lg border border-[#342C40] bg-[#110E16] px-3 py-2 text-[11px] text-[#D8CEBC]">
                Tìm thấy <strong className="text-[#F0D08A]">{bPreview.total_matched.toLocaleString('vi-VN')}</strong> dòng khớp bộ lọc — lô này sẽ xử lý{' '}
                <strong>{bPreview.planned_count.toLocaleString('vi-VN')}</strong> dòng (mẫu đầu: {bPreview.sample.slice(0, 3).map((s) => s.handle).join(', ') || 'không có'}).
              </div>
            )}
          </div>

          {/* Batch Larian Context Translation Card */}
          <div className="rounded-xl border border-purple-500/35 bg-[#171420] p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-[#F0D08A] flex items-center gap-1.5">
                <Languages className="h-4 w-4 text-purple-300" /> Dịch Hàng Loạt Ngữ Cảnh Kịch Bản Larian (Synopsis / HowToTrigger / NodeContext)
              </div>
              {ctxStats && (
                <div className="text-[11px] text-[#CFC4B0]">
                  Synopsis: <strong className="text-emerald-300">{ctxStats.dialogs_synopsis_vi.toLocaleString('vi-VN')}</strong> / {ctxStats.dialogs_synopsis_total.toLocaleString('vi-VN')}
                  {' • '}Cách kích hoạt: <strong className="text-emerald-300">{ctxStats.dialogs_trigger_vi.toLocaleString('vi-VN')}</strong> / {ctxStats.dialogs_trigger_total.toLocaleString('vi-VN')}
                  {' • '}Ghi chú nút: <strong className="text-emerald-300">{ctxStats.nodes_context_vi.toLocaleString('vi-VN')}</strong> / {ctxStats.nodes_context_total.toLocaleString('vi-VN')}
                </div>
              )}
            </div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label htmlFor="c-act" className="mb-1 block text-[10px] text-[#A69C8A]">Chương (Act)</label>
                <select id="c-act" value={cAct} onChange={(e) => setCAct(e.target.value)} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="">Tất cả Chương</option>
                  <option value="Act 1">Act 1</option>
                  <option value="Act 1b">Act 1b</option>
                  <option value="Act 2">Act 2</option>
                  <option value="Act 3">Act 3</option>
                  <option value="Camp">Camp</option>
                  <option value="System/Global">System/Global</option>
                </select>
              </div>
              <div>
                <label htmlFor="c-map" className="mb-1 block text-[10px] text-[#A69C8A]">Bản đồ (Map)</label>
                <select id="c-map" value={cMapKey} onChange={(e) => setCMapKey(e.target.value)} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                  <option value="">Tất cả Bản đồ</option>
                  <option value="TUT_Avernus_C">TUT_Avernus_C</option>
                  <option value="WLD_Main_A">WLD_Main_A</option>
                  <option value="UND_Underdark">UND_Underdark</option>
                  <option value="CRE_Main_A">CRE_Main_A</option>
                  <option value="SCL_Main_A">SCL_Main_A</option>
                  <option value="CTY_Main_A">CTY_Main_A</option>
                </select>
              </div>
              <div>
                <label htmlFor="c-query" className="mb-1 block text-[10px] text-[#A69C8A]">Từ khóa tên cảnh / nhân vật</label>
                <input id="c-query" value={cQuery} onChange={(e) => setCQuery(e.target.value)} placeholder="vd: ShadowHeart, DEN_..." className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
              <div>
                <label htmlFor="c-limit" className="mb-1 block text-[10px] text-[#A69C8A]">Số hội thoại mỗi lô (1–100)</label>
                <input id="c-limit" type="number" min={1} max={100} value={cLimit} onChange={(e) => setCLimit(Math.max(1, Math.min(100, Number(e.target.value) || 20)))} className="w-full rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5" />
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-[11px] text-[#D8CEBC] cursor-pointer">
                <input type="checkbox" checked={cIncludeNodes} onChange={(e) => setCIncludeNodes(e.target.checked)} className="accent-purple-400" />
                Dịch kèm Ghi chú đạo diễn từng nút (NodeContext — tối đa 12 ghi chú/cảnh, tốn thêm token)
              </label>
              <button
                onClick={handleRunContextBatch}
                disabled={cRunning}
                className="inline-flex items-center gap-1.5 rounded-lg border border-purple-400/60 bg-purple-700 px-3.5 py-1.5 font-bold text-white hover:bg-purple-600 disabled:opacity-50"
              >
                {cRunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                {cRunning ? 'Đang dịch ngữ cảnh...' : 'Dịch lô ngữ cảnh (AI)'}
              </button>
            </div>
            {cResult && (
              <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/30 px-3 py-2 text-[11px] text-emerald-100">
                Hoàn tất: <strong>{cResult.succeeded}/{cResult.total_targeted}</strong> hội thoại (lỗi: {cResult.failed}) — Token: {cResult.usage_sum.total_tokens.toLocaleString('vi-VN')}.
                {cResult.errors.length > 0 && (
                  <div className="mt-1 text-rose-300">Lỗi đầu: {cResult.errors[0].name}: {cResult.errors[0].error}</div>
                )}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Checkpoint Jobs List */}
            <div className="rounded-xl border border-[#322B3F] bg-[#15121B] p-3.5 space-y-2 lg:col-span-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-[#F0D08A]">Lịch sử lô &amp; Checkpoint ({jobs.length})</span>
                <button onClick={loadJobs} aria-label="Làm mới danh sách lô" className="text-[#9E9482] hover:text-[#F0D08A]"><RefreshCw className="h-3.5 w-3.5" /></button>
              </div>
              {jobs.length === 0 ? (
                <div className="text-xs text-[#8E8473] py-4 text-center">Chưa có lô dịch gợi ý AI nào.</div>
              ) : (
                <div className="space-y-1.5 max-h-[55vh] overflow-y-auto">
                  {jobs.map((j) => (
                    <button
                      key={j.job_id}
                      onClick={() => setActiveJobId(j.job_id)}
                      className={`w-full rounded-lg border p-2.5 text-left text-xs transition ${activeJobId === j.job_id ? 'border-[#D4AF6A] bg-[#262033]' : 'border-[#2A2435] bg-[#110E16] hover:border-[#6F5A34]'}`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-mono text-[10px] text-[#F0D08A] truncate">{j.job_id}</span>
                        <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[9px] font-semibold ${JOB_STATUS_STYLE[j.status] || JOB_STATUS_STYLE.paused}`}>
                          {JOB_STATUS_VI[j.status] || j.status}
                        </span>
                      </div>
                      <div className="mt-1 flex justify-between text-[10px] text-[#B6AB96]">
                        <span>{j.completed_items}/{j.total_items} ({j.percent}%)</span>
                        <span>{j.total_tokens.toLocaleString('vi-VN')} tok</span>
                      </div>
                      <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[#241F2E]">
                        <div className="h-full bg-[#D4AF6A]" style={{ width: `${j.percent}%` }} />
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Active Job Progress & Results */}
            <div className="rounded-xl border border-[#322B3F] bg-[#15121B] p-4 space-y-3 lg:col-span-8">
              {jobDetail ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold text-[#F0D08A]">{jobDetail.job.job_id} ({jobDetail.job.edition.toUpperCase()})</div>
                      <div className="text-[11px] text-[#A69C8A]">
                        {jobDetail.job.profile_name} • Model: <code>{jobDetail.job.model}</code> • {jobDetail.job.concurrency} luồng
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5 text-xs">
                      {jobDetail.job.status === 'running' && (
                        <button onClick={() => handleBatchPause(jobDetail.job.job_id)} className="inline-flex items-center gap-1 rounded bg-amber-600 px-3 py-1 font-semibold text-white hover:bg-amber-500">
                          <Pause className="h-3.5 w-3.5" /> Tạm dừng
                        </button>
                      )}
                      {(jobDetail.job.status === 'paused' || jobDetail.job.status === 'error') && (
                        <button onClick={() => handleBatchResume(jobDetail.job.job_id)} className="inline-flex items-center gap-1 rounded bg-emerald-600 px-3 py-1 font-semibold text-white hover:bg-emerald-500">
                          <Play className="h-3.5 w-3.5" /> Tiếp tục (Checkpoint)
                        </button>
                      )}
                      {(jobDetail.job.status === 'running' || jobDetail.job.status === 'paused') && (
                        <button onClick={() => handleBatchCancel(jobDetail.job.job_id)} className="inline-flex items-center gap-1 rounded bg-rose-700 px-2.5 py-1 font-semibold text-white hover:bg-rose-600">
                          <Square className="h-3 w-3" /> Hủy
                        </button>
                      )}
                      {jobDetail.job.succeeded_items > 0 && (
                        <button onClick={() => handleBatchApplyAll(jobDetail.job.job_id)} className="inline-flex items-center gap-1 rounded border border-[#D4AF6A]/60 bg-[#262033] px-3 py-1 font-semibold text-[#F0D08A] hover:bg-[#342C44]">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Áp dụng gợi ý hợp lệ vào ô trống
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#241F2E]">
                      <div className="h-full bg-gradient-to-r from-[#B89049] to-[#F0D08A] transition-all" style={{ width: `${jobDetail.job.percent}%` }} />
                    </div>
                    <div className="flex flex-wrap gap-4 text-[11px] text-[#CFC4B0]">
                      <span>Tiến độ: <strong>{jobDetail.job.completed_items}/{jobDetail.job.total_items}</strong> ({jobDetail.job.percent}%)</span>
                      <span className="text-emerald-300">Hợp lệ thẻ: <strong>{jobDetail.job.succeeded_items}</strong></span>
                      <span className="text-amber-300">Cảnh báo thẻ: <strong>{jobDetail.job.tag_warning_items}</strong></span>
                      <span className="text-rose-300">Lỗi: <strong>{jobDetail.job.failed_items}</strong></span>
                      <span className="text-purple-200">Token: <strong>{jobDetail.job.total_tokens.toLocaleString('vi-VN')}</strong></span>
                    </div>
                  </div>

                  <div className="max-h-[42vh] overflow-y-auto divide-y divide-[#231E2C] text-xs">
                    {jobDetail.items.map((it) => (
                      <div key={it.handle} className="py-2 space-y-1">
                        <div className="flex items-center justify-between gap-2 text-[10px]">
                          <span className="text-[#9E9482]">
                            <code className="text-[#F0D08A]">{it.handle}</code> • {it.speaker_name || it.act || 'Chung'}
                            {it.item_status === 'done' && <span className="ml-2 text-emerald-300">✓ Hợp lệ</span>}
                            {it.item_status === 'warning' && <span className="ml-2 text-amber-300">⚠ Lệch thẻ XML/biến</span>}
                            {it.item_status === 'error' && <span className="ml-2 text-rose-300">✗ Lỗi: {it.error_msg}</span>}
                          </span>
                          {it.primary_dialog_uuid && (
                            <button onClick={() => onOpenDialog(it.primary_dialog_uuid!, it.primary_node_uuid || undefined)} className="inline-flex items-center gap-0.5 text-[#F0D08A] hover:underline">
                              <GitBranch className="h-3 w-3" /> Mở cảnh
                            </button>
                          )}
                        </div>
                        <div className="text-[#B8AD99] line-clamp-2">{it.source_en}</div>
                        {it.suggested_text && <div className="rounded bg-purple-950/35 border border-purple-500/30 px-2 py-1 text-purple-100">{it.suggested_text}</div>}
                      </div>
                    ))}
                    {jobDetail.items.length === 0 && (
                      <div className="py-6 text-center text-[#8E8473]">Chưa có dòng hoàn tất nào trong lô này.</div>
                    )}
                  </div>
                </>
              ) : (
                <div className="py-12 text-center text-xs text-[#8E8473]">Chọn một lô bên trái hoặc bấm &ldquo;Bắt đầu dịch gợi ý&rdquo; để theo dõi tiến trình &amp; checkpoint.</div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* SUB-TAB 3: SYSTEM PROMPT & TOKEN STATS */}
      {subTab === 'prompt' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-5 space-y-3 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="ai-sys-prompt" className="font-display text-sm font-bold text-[#F0D08A]">Tùy chỉnh System Prompt (Văn phong dịch)</label>
              <button onClick={handleResetPrompt} className="inline-flex items-center gap-1 rounded border border-[#3D354C] bg-[#211C2A] px-2.5 py-1 text-[11px] text-[#E3D8C3] hover:border-[#D4AF6A]">
                <RotateCcw className="h-3 w-3" /> Khôi phục mặc định
              </button>
            </div>
            <p className="text-[11px] text-[#9E9482]">
              Hệ thống sẽ <strong>tự động</strong> nối thêm bảng thuật ngữ <code>thuvien.json</code> khớp với câu gốc và quy tắc bảo toàn thẻ <code>&lt;LSTag&gt;</code>, <code>[1]</code>, <code>%s</code>, xuống dòng ở phía dưới prompt này để đảm bảo an toàn định dạng game.
            </p>
            <textarea
              id="ai-sys-prompt"
              name="system_prompt"
              rows={13}
              value={promptDraft}
              onChange={(e) => setPromptDraft(e.target.value)}
              className="w-full rounded-lg border border-[#3D354C] bg-[#0F0D13] p-3 text-xs leading-relaxed text-[#FFF5E2] focus:border-[#D4AF6A] focus:outline-none"
            />
            <button
              onClick={handleSavePrompt}
              disabled={savingPrompt}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-4 py-2 text-xs font-bold text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> {savingPrompt ? 'Đang lưu...' : 'Lưu System Prompt'}
            </button>
          </div>

          <div className="space-y-4 lg:col-span-5">
            <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div className="font-display text-sm font-bold text-[#F0D08A] flex items-center gap-1.5">
                  <Activity className="h-4 w-4 text-purple-300" /> Thống kê Token phiên hiện tại
                </div>
                <button onClick={handleResetTokens} className="rounded border border-[#3D354C] bg-[#211C2A] px-2 py-1 text-[10px] text-[#D8CEBC] hover:border-[#D4AF6A]">
                  Đặt lại phiên
                </button>
              </div>
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="rounded-lg border border-[#2D2638] bg-[#110E16] p-3">
                  <div className="text-[10px] text-[#9E9482]">Prompt Tokens</div>
                  <div className="mt-1 text-lg font-bold text-sky-300">{(sessTok?.prompt_tokens ?? 0).toLocaleString('vi-VN')}</div>
                </div>
                <div className="rounded-lg border border-[#2D2638] bg-[#110E16] p-3">
                  <div className="text-[10px] text-[#9E9482]">Completion Tokens</div>
                  <div className="mt-1 text-lg font-bold text-emerald-300">{(sessTok?.completion_tokens ?? 0).toLocaleString('vi-VN')}</div>
                </div>
                <div className="rounded-lg border border-purple-500/35 bg-purple-950/30 p-3">
                  <div className="text-[10px] text-purple-200">Tổng Token (Phiên)</div>
                  <div className="mt-1 text-lg font-bold text-[#F0D08A]">{(sessTok?.total_tokens ?? 0).toLocaleString('vi-VN')}</div>
                </div>
                <div className="rounded-lg border border-[#2D2638] bg-[#110E16] p-3">
                  <div className="text-[10px] text-[#9E9482]">Số lượt gọi API</div>
                  <div className="mt-1 text-lg font-bold text-[#F3EAD8]">{(sessTok?.request_count ?? 0).toLocaleString('vi-VN')}</div>
                </div>
              </div>

              {(sessTok?.by_model.length || 0) > 0 && (
                <div className="space-y-1 pt-2 border-t border-[#2A2435] text-[11px]">
                  <div className="font-semibold text-[#CFC4B0]">Chi tiết theo Model:</div>
                  {sessTok!.by_model.map((m) => (
                    <div key={m.model} className="flex justify-between rounded bg-[#110E16] px-2.5 py-1">
                      <span className="font-mono text-[#F0D08A]">{m.model} ({m.requests})</span>
                      <span className="text-[#D8CEBC]">{m.total_tokens.toLocaleString('vi-VN')} tok</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#2D2638] bg-[#14111A] p-4 text-xs space-y-1">
              <div className="font-semibold text-[#CFC4B0]">Tổng tích lũy toàn dự án (SQLite)</div>
              <div className="text-[11px] text-[#9E9482]">
                Prompt: <strong>{(cumTok?.prompt_tokens ?? 0).toLocaleString('vi-VN')}</strong> • Completion: <strong>{(cumTok?.completion_tokens ?? 0).toLocaleString('vi-VN')}</strong> • Tổng: <strong className="text-[#F0D08A]">{(cumTok?.total_tokens ?? 0).toLocaleString('vi-VN')}</strong> ({(cumTok?.request_count ?? 0).toLocaleString('vi-VN')} lượt)
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
