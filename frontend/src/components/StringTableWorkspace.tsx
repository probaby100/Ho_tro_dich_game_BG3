import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronLeft, ChevronRight, GitBranch, Loader2, Save, Search, Settings, Sparkles, Wand2, X } from 'lucide-react';
import { api } from '../api/client';
import type { AiSuggestResult, RecognizedTerm, StringItem } from '../types/bg3';
import { HighlightedText } from './HighlightedText';

interface Props {
  onOpenDialog: (dialogUuid: string, nodeUuid?: string) => void;
  onOpenAiSettings?: () => void;
  onTokensChanged?: () => void;
}

export const StringTableWorkspace: React.FC<Props> = ({ onOpenDialog, onOpenAiSettings, onTokensChanged }) => {
  const [q, setQ] = useState('');
  const [act, setAct] = useState('');
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [stringType, setStringType] = useState('');
  const [page, setPage] = useState(0);
  const pageSize = 40;

  const [items, setItems] = useState<StringItem[]>([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<StringItem | null>(null);
  const [terms, setTerms] = useState<RecognizedTerm[]>([]);
  const [d100, setD100] = useState('');
  const [d50, setD50] = useState('');
  const [note, setNote] = useState('');
  const [savedMsg, setSavedMsg] = useState('');
  const [queryMs, setQueryMs] = useState(0);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiEd, setAiEd] = useState<'vi100' | 'vi50'>('vi100');
  const [aiRes, setAiRes] = useState<AiSuggestResult | null>(null);
  const [aiErr, setAiErr] = useState('');

  useEffect(() => {
    const t = setTimeout(async () => {
      const t0 = performance.now();
      try {
        const res = await api.listStrings({
          q,
          act,
          category,
          status,
          string_type: stringType,
          limit: pageSize,
          offset: page * pageSize,
        });
        setItems(res.items);
        setTotal(res.total);
        setQueryMs(Math.round(performance.now() - t0));
      } catch {
        // ignore
      }
    }, 180);
    return () => clearTimeout(t);
  }, [q, act, category, status, stringType, page]);

  const selectRow = async (row: StringItem) => {
    const detail = await api.getString(row.handle);
    setSelected(detail);
    setD100(detail.target_vi100 || '');
    setD50(detail.target_vi50 || '');
    setNote(detail.translator_note || '');
    setTerms(detail.recognized_terms || []);
    setAiRes(null);
    setAiErr('');
  };

  const syncRowState = (upd: StringItem) => {
    setSelected(upd);
    setD100(upd.target_vi100 || '');
    setD50(upd.target_vi50 || '');
    setItems((prev) =>
      prev.map((it) =>
        it.handle === upd.handle
          ? {
              ...it,
              target_vi100: upd.target_vi100,
              target_vi50: upd.target_vi50,
              status: upd.status,
              review_state: upd.review_state,
              ai_suggest_vi100: upd.ai_suggest_vi100,
              ai_suggest_vi50: upd.ai_suggest_vi50,
            }
          : it,
      ),
    );
  };

  const saveRow = async () => {
    if (!selected) return;
    const upd = await api.updateString(selected.handle, {
      target_vi100: d100,
      target_vi50: d50,
      translator_note: note,
      review_state: 'human_reviewed',
      status: 'reviewed',
      clear_ai_suggest_edition: 'both',
      action_type: 'edit',
    });
    syncRowState(upd);
    setAiRes(null);
    setSavedMsg('Đã lưu & duyệt!');
    setTimeout(() => setSavedMsg(''), 1800);
  };

  const handleRowAiSuggest = async (ed: 'vi100' | 'vi50') => {
    if (!selected) return;
    setAiBusy(true);
    setAiEd(ed);
    setAiErr('');
    try {
      const res = await api.aiSuggest({ handle: selected.handle, edition: ed });
      setAiRes(res);
      if (res.string_item) syncRowState(res.string_item);
      onTokensChanged?.();
    } catch (e) {
      setAiErr(e instanceof Error ? e.message : String(e));
    } finally {
      setAiBusy(false);
    }
  };

  const handleRowAiApply = async (approve: boolean) => {
    if (!selected) return;
    const txt = aiRes?.suggested_text || (aiEd === 'vi50' ? selected.ai_suggest_vi50 : selected.ai_suggest_vi100) || '';
    if (!txt) return;
    const upd = await api.aiApplySuggestion({ handle: selected.handle, edition: aiEd, text: txt, approve_as_human: approve });
    syncRowState(upd);
    if (approve) setAiRes(null);
    setSavedMsg(approve ? 'Đã áp dụng & duyệt!' : 'Đã áp dụng nháp AI (Chờ duyệt)!');
    setTimeout(() => setSavedMsg(''), 1800);
  };

  const handleRowAiDismiss = async () => {
    if (!selected) return;
    const upd = await api.aiDismissSuggestion({ handle: selected.handle, edition: aiEd });
    syncRowState(upd);
    setAiRes(null);
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="grid h-[calc(100vh-56px)] grid-cols-12 overflow-hidden">
      {/* Table */}
      <div className="col-span-8 flex flex-col border-r border-[#2E2738] bg-[#121017] overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-[#2E2738] bg-[#16131C] p-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-[#8E8473]" />
            <input
              value={q}
              onChange={(e) => { setQ(e.target.value); setPage(0); }}
              placeholder="Tìm FTS5 trong 232.878 chuỗi (Anh, Việt, Handle h...)..."
              className="w-full rounded-lg border border-[#3B3348] bg-[#0E0C12] py-2 pl-8 pr-3 text-xs text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
            />
          </div>
          <select value={act} onChange={(e) => { setAct(e.target.value); setPage(0); }} className="rounded border border-[#3B3348] bg-[#0E0C12] px-2 py-2 text-xs">
            <option value="">Mọi Chương</option>
            <option value="Act 1">Act 1</option>
            <option value="Act 1b">Act 1b</option>
            <option value="Act 2">Act 2</option>
            <option value="Act 3">Act 3</option>
            <option value="Camp">Camp</option>
          </select>
          <select value={category} onChange={(e) => { setCategory(e.target.value); setPage(0); }} className="rounded border border-[#3B3348] bg-[#0E0C12] px-2 py-2 text-xs">
            <option value="">Mọi loại</option>
            <option value="dialog">Hội thoại</option>
            <option value="narrator">Người Dẫn Truyện</option>
            <option value="general">UI / Vật phẩm / Sách</option>
          </select>
          <select value={stringType} onChange={(e) => { setStringType(e.target.value); setPage(0); }} className="rounded border border-[#3B3348] bg-[#0E0C12] px-2 py-2 text-xs">
            <option value="">Mọi kiểu</option>
            <option value="TranslatedString">TranslatedString</option>
            <option value="TranslatedFSString">TranslatedFSString</option>
          </select>
          <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }} className="rounded border border-[#3B3348] bg-[#0E0C12] px-2 py-2 text-xs">
            <option value="">Mọi trạng thái</option>
            <option value="untranslated">Chưa dịch</option>
            <option value="translated">Đã dịch</option>
            <option value="ai_pending">✨ Gợi ý AI (Chờ duyệt)</option>
            <option value="human_reviewed">✓ Người dịch đã duyệt</option>
          </select>
          <span className="text-[11px] text-[#9E9482]">{total.toLocaleString('vi-VN')} dòng ({queryMs}ms)</span>
        </div>

        <div className="flex-1 overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-[#1B1723] text-[10px] uppercase tracking-wider text-[#B6AB96]">
              <tr>
                <th className="px-3 py-2 w-40">Ngữ cảnh / Handle</th>
                <th className="px-3 py-2 w-[38%]">Tiếng Anh gốc</th>
                <th className="px-3 py-2">Tiếng Việt (Bản 100)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#221D2B]">
              {items.map((it) => (
                <tr
                  key={it.handle}
                  onClick={() => selectRow(it)}
                  className={`cursor-pointer align-top transition ${selected?.handle === it.handle ? 'bg-[#282136]' : 'hover:bg-[#191620]'}`}
                >
                  <td className="px-3 py-2">
                    <div className="truncate font-semibold text-[#F0D08A] max-w-[150px]">{it.speaker_name || it.category_bucket}</div>
                    <div className="text-[10px] text-[#8E8473]">{it.act || 'Chung'} • v{it.version}</div>
                    <div className="font-mono text-[9px] text-[#6E6557]">{it.handle.slice(0, 14)}…</div>
                    {(it.review_state === 'human_reviewed' || it.status === 'reviewed') && (
                      <span className="mt-0.5 inline-block rounded bg-emerald-950/70 px-1 py-0.2 text-[9px] text-emerald-300">✓ Đã duyệt</span>
                    )}
                    {(it.review_state === 'ai_pending' || Boolean(it.ai_suggest_vi100) || Boolean(it.ai_suggest_vi50)) && (
                      <span className="mt-0.5 inline-block rounded bg-purple-950/70 px-1 py-0.2 text-[9px] text-purple-200">✨ AI chờ duyệt</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-[#D5CAB6] line-clamp-3">{it.source_en}</td>
                  <td className="px-3 py-2 text-[#FFF4DE]">{it.target_vi100 || <span className="italic text-[#6E6557]">(Chưa dịch)</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-[#2E2738] bg-[#16131C] px-4 py-2 text-xs">
          <span className="text-[#9E9482]">Trang {page + 1} / {totalPages.toLocaleString('vi-VN')}</span>
          <div className="flex gap-1.5">
            <button disabled={page === 0} onClick={() => setPage((p) => p - 1)} className="rounded border border-[#383046] px-2 py-1 disabled:opacity-35">
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button disabled={page + 1 >= totalPages} onClick={() => setPage((p) => p + 1)} className="rounded border border-[#383046] px-2 py-1 disabled:opacity-35">
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Right Detail Editor */}
      <aside className="col-span-4 flex flex-col overflow-y-auto bg-[#15121B] p-4 space-y-3">
        {selected ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="font-mono text-[11px] text-[#F0D08A]">{selected.handle} (v{selected.version})</span>
              <div className="flex items-center gap-1">
                {(selected.review_state === 'human_reviewed' || selected.status === 'reviewed') && (
                  <span className="rounded bg-emerald-950/70 border border-emerald-500/40 px-1.5 py-0.5 text-[9px] text-emerald-200">✓ Người dịch đã duyệt</span>
                )}
                {(selected.review_state === 'ai_pending' || Boolean(selected.ai_suggest_vi100) || Boolean(selected.ai_suggest_vi50)) && (
                  <span className="rounded bg-purple-950/70 border border-purple-400/50 px-1.5 py-0.5 text-[9px] text-purple-200">✨ Gợi ý AI (Chờ duyệt)</span>
                )}
                <span className="rounded bg-[#262032] px-2 py-0.5 text-[10px] text-[#D8CEBC]">{selected.string_type}</span>
              </div>
            </div>
            {selected.primary_dialog_uuid && (
              <button
                onClick={() => onOpenDialog(selected.primary_dialog_uuid!, selected.primary_node_uuid || undefined)}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#D4AF6A]/50 bg-[#231D2D] px-3 py-1.5 text-xs font-semibold text-[#F0D08A] hover:bg-[#2F273C]"
              >
                <GitBranch className="h-3.5 w-3.5" /> Mở trực tiếp trong Cây Hội Thoại
              </button>
            )}
            <div className="rounded-lg border border-[#2F283B] bg-[#0F0D13] p-3">
              <div className="mb-1 text-[10px] text-[#8E8473]">TIẾNG ANH GỐC</div>
              <HighlightedText text={selected.source_en} terms={terms} onInsertTerm={(vi) => setD100((cur) => `${cur}${cur ? ' ' : ''}${vi}`)} />
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button onClick={() => handleRowAiSuggest('vi100')} disabled={aiBusy} className="inline-flex items-center gap-1 rounded border border-purple-400/50 bg-purple-950/60 px-2.5 py-1 text-[11px] font-semibold text-purple-200 hover:bg-purple-900/70 disabled:opacity-50">
                {aiBusy && aiEd === 'vi100' ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />} Gợi ý dịch AI (Bản 100)
              </button>
              <button onClick={() => handleRowAiSuggest('vi50')} disabled={aiBusy} className="inline-flex items-center gap-1 rounded border border-sky-400/40 bg-sky-950/40 px-2.5 py-1 text-[11px] font-semibold text-sky-200 hover:bg-sky-900/50 disabled:opacity-50">
                {aiBusy && aiEd === 'vi50' ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />} Gợi ý AI (Bản 50)
              </button>
            </div>
            {aiErr && (
              <div className="flex items-center justify-between gap-2 rounded bg-rose-950/60 px-2.5 py-1.5 text-[11px] text-rose-200">
                <span><AlertTriangle className="inline h-3.5 w-3.5 mr-1" />{aiErr}</span>
                {onOpenAiSettings && <button onClick={onOpenAiSettings} className="underline text-[10px] shrink-0"><Settings className="inline h-3 w-3" /> Cài đặt AI</button>}
              </div>
            )}
            {(() => {
              const txt = aiRes?.suggested_text || (aiEd === 'vi50' ? selected.ai_suggest_vi50 : selected.ai_suggest_vi100) || '';
              const qaAi = aiRes?.qa || (aiEd === 'vi50' ? selected.qa_ai_vi50 : selected.qa_ai_vi100);
              if (!txt) return null;
              return (
                <div className="rounded-lg border border-purple-400/50 bg-[#1B1427] p-2.5 space-y-2 text-xs">
                  <div className="flex items-center justify-between text-[10px]">
                    <span className="font-bold text-purple-200"><Sparkles className="inline h-3 w-3 mr-1" />Gợi ý AI ({aiEd.toUpperCase()})</span>
                    <div className="flex items-center gap-1.5">
                      {qaAi && <span className={qaAi.ok ? 'text-emerald-300' : 'text-rose-300'}>{qaAi.ok ? '✓ Thẻ chuẩn' : '⚠ Lỗi thẻ!'}</span>}
                      <button onClick={handleRowAiDismiss} className="text-[#A69C8A] hover:text-rose-300"><X className="h-3 w-3" /></button>
                    </div>
                  </div>
                  <div className="rounded bg-[#120D1A] p-2 text-purple-50 whitespace-pre-wrap">{txt}</div>
                  {qaAi && !qaAi.ok && qaAi.errors.map((er, i) => <div key={i} className="text-[10px] text-rose-300">⚠ {er.message}</div>)}
                  <div className="flex flex-wrap gap-1.5 text-[10px]">
                    <button onClick={() => handleRowAiApply(false)} className="rounded bg-purple-700 px-2 py-1 font-semibold text-white">Áp dụng (Chờ duyệt)</button>
                    <button onClick={() => handleRowAiApply(true)} className="rounded bg-emerald-700 px-2 py-1 font-semibold text-white">Áp dụng &amp; Duyệt</button>
                  </div>
                </div>
              );
            })()}
            <div>
              <label className="text-[11px] font-semibold text-[#F0D08A]">Bản 100 (Việt hóa 100%)</label>
              <textarea rows={4} value={d100} onChange={(e) => setD100(e.target.value)} className="mt-1 w-full rounded-lg border border-[#3E354E] bg-[#0E0C12] p-2.5 text-sm text-[#FFF5E2] focus:border-[#D4AF6A] focus:outline-none" />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-sky-300">Bản 50 (Giữ thuật ngữ D&amp;D gốc)</label>
              <textarea rows={4} value={d50} onChange={(e) => setD50(e.target.value)} className="mt-1 w-full rounded-lg border border-[#3E354E] bg-[#0E0C12] p-2.5 text-sm text-[#E5F2FF] focus:border-sky-400 focus:outline-none" />
            </div>
            <div>
              <label className="text-[11px] text-[#A69C8A]">Ghi chú dịch giả</label>
              <input value={note} onChange={(e) => setNote(e.target.value)} className="mt-1 w-full rounded border border-[#362F42] bg-[#0E0C12] px-2.5 py-1.5 text-xs" />
            </div>
            <div className="flex items-center gap-2">
              <button onClick={saveRow} className="inline-flex items-center gap-1.5 rounded-lg bg-[#D4AF6A] px-4 py-2 text-xs font-bold text-[#141018] hover:bg-[#E7C683]">
                <Save className="h-3.5 w-3.5" /> Lưu &amp; Duyệt
              </button>
              {savedMsg && <span className="inline-flex items-center gap-1 text-xs text-emerald-300"><CheckCircle2 className="h-3.5 w-3.5" /> {savedMsg}</span>}
            </div>
          </>
        ) : (
          <div className="text-xs text-[#8E8473]">Chọn một dòng bên trái để xem thuật ngữ nhận diện và chỉnh sửa.</div>
        )}
      </aside>
    </div>
  );
};
