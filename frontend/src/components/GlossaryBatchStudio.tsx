import React, { useEffect, useState } from 'react';
import { AlertTriangle, BookOpen, CheckCircle2, Download, Plus, Replace, Search, Trash2, Undo2, Upload } from 'lucide-react';
import { api } from '../api/client';
import type { BatchPreviewItem, GlossaryTerm } from '../types/bg3';

export const GlossaryBatchStudio: React.FC = () => {
  const [subTab, setSubTab] = useState<'dict' | 'batch'>('dict');

  // Glossary state
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const [terms, setTerms] = useState<GlossaryTerm[]>([]);
  const [total, setTotal] = useState(0);
  const [categories, setCategories] = useState<{ category: string; count: number }[]>([]);
  const [editing, setEditing] = useState<Partial<GlossaryTerm> & { aliases_str?: string; deps_str?: string } | null>(null);
  const [toast, setToast] = useState('');

  // Batch Replace state
  const [findText, setFindText] = useState('');
  const [replaceText, setReplaceText] = useState('');
  const [edition, setEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [act, setAct] = useState('');
  const [status, setStatus] = useState('');
  const [wholeWord, setWholeWord] = useState(false);
  const [caseSensitive, setCaseSensitive] = useState(false);
  const [useRegex, setUseRegex] = useState(false);
  const [preview, setPreview] = useState<{ total_matches: number; unsafe_count: number; items: BatchPreviewItem[] } | null>(null);
  const [selectedHandles, setSelectedHandles] = useState<Set<string>>(new Set());
  const [lastBatchId, setLastBatchId] = useState('');
  const [batchMsg, setBatchMsg] = useState('');

  const loadTerms = () => {
    api.listGlossary({ q, category, limit: 120 }).then((r) => {
      setTerms(r.items);
      setTotal(r.total);
      setCategories(r.categories);
    }).catch(() => {});
  };

  useEffect(() => {
    const t = setTimeout(loadTerms, 180);
    return () => clearTimeout(t);
  }, [q, category]);

  const handleSaveTerm = async () => {
    if (!editing?.term_en || !editing?.translation_vi) return;
    await api.upsertTerm({
      id: editing.id || '',
      term_en: editing.term_en,
      translation_vi: editing.translation_vi,
      translation_vi50: editing.translation_vi50 || '',
      friendly_vi: editing.friendly_vi || '',
      hostile_vi: editing.hostile_vi || '',
      indifferent_vi: editing.indifferent_vi || '',
      category: editing.category || 'Chung',
      pronoun_rule: editing.pronoun_rule || '',
      description: editing.description || '',
      priority: editing.priority || 'standard',
      aliases_en: (editing.aliases_str || '').split(',').map((s) => s.trim()).filter(Boolean),
      deprecated_vi: (editing.deps_str || '').split(',').map((s) => s.trim()).filter(Boolean),
    });
    setEditing(null);
    loadTerms();
    setToast('Đã lưu & đồng bộ ra thuvien.json!');
    setTimeout(() => setToast(''), 2000);
  };

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const res = await api.importGlossaryFile(file);
    loadTerms();
    setToast(`Đã nhập ${res.imported.toLocaleString('vi-VN')} thuật ngữ vào thuvien.json!`);
    setTimeout(() => setToast(''), 3000);
  };

  const handleBatchPreview = async () => {
    setBatchMsg('');
    const res = await api.batchPreview({
      find_text: findText,
      replace_text: replaceText,
      edition,
      act,
      status,
      whole_word: wholeWord,
      case_sensitive: caseSensitive,
      use_regex: useRegex,
      max_preview: 300,
    });
    setPreview(res);
    setSelectedHandles(new Set(res.items.filter((i) => i.tag_ok).map((i) => i.handle)));
  };

  const handleBatchApply = async () => {
    if (!preview) return;
    const chosen = preview.items
      .filter((i) => selectedHandles.has(i.handle))
      .map((i) => ({ handle: i.handle, after: i.after }));
    const res = await api.batchApply({ edition, replacements: chosen, skip_unsafe: true });
    setLastBatchId(res.batch_id);
    setBatchMsg(`Đã thay thế đồng loạt ${res.applied} dòng (bỏ qua ${res.skipped} dòng). Mã lô: ${res.batch_id}`);
    setPreview(null);
  };

  const handleUndo = async () => {
    if (!lastBatchId) return;
    const res = await api.batchUndo(lastBatchId);
    setBatchMsg(`Đã hoàn tác (Undo) ${res.reverted} dòng về trạng thái trước đó!`);
    setLastBatchId('');
  };

  return (
    <div className="mx-auto max-w-7xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <button
            onClick={() => setSubTab('dict')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'dict' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F] text-[#D8CEBC]'}`}
          >
            <BookOpen className="h-4 w-4" /> Thư viện thuật ngữ (thuvien.json — {total.toLocaleString('vi-VN')})
          </button>
          <button
            onClick={() => setSubTab('batch')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'batch' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F] text-[#D8CEBC]'}`}
          >
            <Replace className="h-4 w-4" /> Tìm &amp; Thay thế hàng loạt (Preview)
          </button>
        </div>
        {toast && <span className="inline-flex items-center gap-1 text-xs text-emerald-300"><CheckCircle2 className="h-4 w-4" /> {toast}</span>}
      </div>

      {subTab === 'dict' ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#322B3F] bg-[#17141E] p-3">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-[#8E8473]" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm thuật ngữ Anh/Việt, biệt danh, xưng hô..." className="w-full rounded-lg border border-[#3B3348] bg-[#0F0D13] py-2 pl-8 pr-3 text-xs" />
            </div>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-[#3B3348] bg-[#0F0D13] px-2.5 py-2 text-xs">
              <option value="">Tất cả danh mục</option>
              {categories.map((c) => <option key={c.category} value={c.category}>{c.category || 'Khác'} ({c.count})</option>)}
            </select>
            <button onClick={() => setEditing({ term_en: '', translation_vi: '', category: 'Chung', priority: 'standard', aliases_str: '', deps_str: '' })} className="inline-flex items-center gap-1 rounded-lg bg-[#D4AF6A] px-3 py-2 text-xs font-bold text-[#141018]">
              <Plus className="h-3.5 w-3.5" /> Thêm thuật ngữ
            </button>
            <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#3B3348] bg-[#221D2B] px-3 py-2 text-xs text-[#E5DAC5] hover:border-[#D4AF6A]">
              <Upload className="h-3.5 w-3.5" /> Nhập JSON
              <input type="file" accept=".json" onChange={handleImportFile} className="hidden" />
            </label>
            <a href="/api/glossary/download" className="inline-flex items-center gap-1 rounded-lg border border-[#3B3348] bg-[#221D2B] px-3 py-2 text-xs text-[#E5DAC5] hover:border-[#D4AF6A]">
              <Download className="h-3.5 w-3.5" /> Tải thuvien.json
            </a>
          </div>

          {editing && (
            <div className="rounded-xl border border-[#D4AF6A]/60 bg-[#1B1724] p-4 space-y-3">
              <div className="text-sm font-bold text-[#F0D08A]">{editing.id ? 'Chỉnh sửa thuật ngữ' : 'Thêm thuật ngữ mới'}</div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3 text-xs">
                <input value={editing.term_en || ''} onChange={(e) => setEditing({ ...editing, term_en: e.target.value })} placeholder="Từ tiếng Anh gốc *" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.translation_vi || ''} onChange={(e) => setEditing({ ...editing, translation_vi: e.target.value })} placeholder="Nghĩa tiếng Việt chuẩn (Bản 100) *" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.category || ''} onChange={(e) => setEditing({ ...editing, category: e.target.value })} placeholder="Danh mục (Nhân vật, Địa danh...)" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.friendly_vi || ''} onChange={(e) => setEditing({ ...editing, friendly_vi: e.target.value })} placeholder="Xưng hô thân thiện" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.hostile_vi || ''} onChange={(e) => setEditing({ ...editing, hostile_vi: e.target.value })} placeholder="Xưng hô thù địch" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.pronoun_rule || ''} onChange={(e) => setEditing({ ...editing, pronoun_rule: e.target.value })} placeholder="Quy tắc xưng hô (vd: tôi - bạn)" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.aliases_str || ''} onChange={(e) => setEditing({ ...editing, aliases_str: e.target.value })} placeholder="Từ đồng nghĩa EN (cách bằng dấu phẩy)" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <input value={editing.deps_str || ''} onChange={(e) => setEditing({ ...editing, deps_str: e.target.value })} placeholder="Từ cũ cần tránh VI (cách bằng dấu phẩy)" className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2" />
                <select value={editing.priority || 'standard'} onChange={(e) => setEditing({ ...editing, priority: e.target.value })} className="rounded border border-[#3D354C] bg-[#0F0D13] px-2.5 py-2">
                  <option value="standard">Mức chuẩn (standard)</option>
                  <option value="core">Khóa cốt lõi (core)</option>
                </select>
              </div>
              <textarea rows={2} value={editing.description || ''} onChange={(e) => setEditing({ ...editing, description: e.target.value })} placeholder="Mô tả ngữ cảnh, vai vế..." className="w-full rounded border border-[#3D354C] bg-[#0F0D13] p-2.5 text-xs" />
              <div className="flex gap-2">
                <button onClick={handleSaveTerm} className="rounded-lg bg-[#D4AF6A] px-4 py-1.5 text-xs font-bold text-[#141018]">Lưu vào thuvien.json</button>
                <button onClick={() => setEditing(null)} className="rounded-lg border border-[#3D354C] px-4 py-1.5 text-xs">Hủy</button>
              </div>
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-[#2F283B] bg-[#15121B]">
            <div className="max-h-[62vh] overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#1D1926] text-[10px] uppercase text-[#B6AB96]">
                  <tr>
                    <th className="px-3 py-2.5">Tiếng Anh</th>
                    <th className="px-3 py-2.5">Tiếng Việt chuẩn</th>
                    <th className="px-3 py-2.5">Danh mục</th>
                    <th className="px-3 py-2.5 w-[40%]">Mô tả / Xưng hô</th>
                    <th className="px-3 py-2.5 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#221D2B]">
                  {terms.map((t) => (
                    <tr key={t.id} className="hover:bg-[#1C1824]">
                      <td className="px-3 py-2 font-semibold text-[#F0D08A]">
                        {t.term_en}
                        {t.priority === 'core' && <span className="ml-1.5 rounded bg-[#D4AF6A]/20 px-1 text-[9px]">CORE</span>}
                      </td>
                      <td className="px-3 py-2 text-emerald-300 font-medium">{t.translation_vi}</td>
                      <td className="px-3 py-2 text-[#B6AB96]">{t.category}</td>
                      <td className="px-3 py-2 text-[#C8BEA8] line-clamp-2">{t.pronoun_rule ? `${t.pronoun_rule} — ` : ''}{t.description}</td>
                      <td className="px-3 py-2 text-right whitespace-nowrap space-x-1">
                        <button onClick={() => setEditing({ ...t, aliases_str: t.aliases_en.join(', '), deps_str: t.deprecated_vi.join(', ') })} className="rounded bg-[#262032] px-2 py-1 text-[11px] hover:bg-[#342C44]">Sửa</button>
                        <button onClick={async () => { await api.deleteTerm(t.id); loadTerms(); }} className="rounded bg-rose-950/60 p-1 text-rose-300 hover:bg-rose-900">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border border-[#322B3F] bg-[#17141E] p-4 space-y-3">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <input value={findText} onChange={(e) => setFindText(e.target.value)} placeholder="Chuỗi cần tìm trong bản dịch (vd: Khối Lăng Kính)..." className="rounded-lg border border-[#3E354E] bg-[#0F0D13] px-3 py-2 text-sm" />
              <input value={replaceText} onChange={(e) => setReplaceText(e.target.value)} placeholder="Chuỗi thay thế mới..." className="rounded-lg border border-[#3E354E] bg-[#0F0D13] px-3 py-2 text-sm" />
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <select value={edition} onChange={(e) => setEdition(e.target.value as 'vi100' | 'vi50')} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                <option value="vi100">Bản 100</option>
                <option value="vi50">Bản 50</option>
              </select>
              <select value={act} onChange={(e) => setAct(e.target.value)} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                <option value="">Tất cả Chương</option>
                <option value="Act 1">Act 1</option>
                <option value="Act 1b">Act 1b</option>
                <option value="Act 2">Act 2</option>
                <option value="Act 3">Act 3</option>
              </select>
              <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
                <option value="">Mọi trạng thái</option>
                <option value="translated">Đã dịch</option>
                <option value="reviewed">Đã duyệt</option>
              </select>
              <label className="flex items-center gap-1"><input type="checkbox" checked={wholeWord} onChange={(e) => setWholeWord(e.target.checked)} className="accent-[#D4AF6A]" /> Nguyên từ</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={caseSensitive} onChange={(e) => setCaseSensitive(e.target.checked)} className="accent-[#D4AF6A]" /> Phân biệt HOA/thường</label>
              <label className="flex items-center gap-1"><input type="checkbox" checked={useRegex} onChange={(e) => setUseRegex(e.target.checked)} className="accent-[#D4AF6A]" /> Regex</label>
              <button onClick={handleBatchPreview} disabled={!findText} className="ml-auto rounded-lg bg-[#D4AF6A] px-4 py-1.5 font-bold text-[#141018] disabled:opacity-45">
                Xem trước (Preview)
              </button>
            </div>
            {batchMsg && (
              <div className="flex items-center justify-between rounded-lg border border-emerald-500/40 bg-emerald-950/50 px-3 py-2 text-xs text-emerald-200">
                <span>{batchMsg}</span>
                {lastBatchId && (
                  <button onClick={handleUndo} className="inline-flex items-center gap-1 rounded bg-amber-600 px-2.5 py-1 font-semibold text-white hover:bg-amber-500">
                    <Undo2 className="h-3.5 w-3.5" /> Hoàn tác (Undo)
                  </button>
                )}
              </div>
            )}
          </div>

          {preview && (
            <div className="rounded-xl border border-[#322B3F] bg-[#15121B] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div>
                  Tìm thấy <strong className="text-[#F0D08A]">{preview.total_matches}</strong> dòng khớp (hiển thị {preview.items.length} dòng đầu)
                  {preview.unsafe_count > 0 && <span className="ml-2 text-rose-300">• ⚠ {preview.unsafe_count} dòng lỗi thẻ tag sẽ bị chặn</span>}
                </div>
                <button
                  onClick={handleBatchApply}
                  disabled={selectedHandles.size === 0}
                  className="rounded-lg bg-emerald-600 px-4 py-1.5 font-bold text-white hover:bg-emerald-500 disabled:opacity-40"
                >
                  Áp dụng thay thế {selectedHandles.size} dòng đã chọn
                </button>
              </div>
              <div className="max-h-[50vh] overflow-auto divide-y divide-[#231E2C]">
                {preview.items.map((it) => (
                  <div key={it.handle} className="flex items-start gap-3 py-2.5 text-xs">
                    <input
                      type="checkbox"
                      disabled={!it.tag_ok}
                      checked={selectedHandles.has(it.handle)}
                      onChange={(e) => {
                        const next = new Set(selectedHandles);
                        if (e.target.checked) next.add(it.handle);
                        else next.delete(it.handle);
                        setSelectedHandles(next);
                      }}
                      className="mt-1 accent-[#D4AF6A]"
                    />
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="text-[10px] text-[#9E9482]">
                        {it.speaker_name || 'Chung'} • {it.act} • <code>{it.handle}</code>
                        {!it.tag_ok && <span className="ml-2 text-rose-400"><AlertTriangle className="inline h-3 w-3" /> Lỗi thẻ/biến!</span>}
                      </div>
                      <div className="rounded bg-rose-950/35 px-2 py-1 text-rose-200 line-through">{it.before}</div>
                      <div className="rounded bg-emerald-950/40 px-2 py-1 text-emerald-200">{it.after}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
