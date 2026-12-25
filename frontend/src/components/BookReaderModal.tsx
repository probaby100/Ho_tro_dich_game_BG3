import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Columns2,
  Edit3,
  FileText,
  Loader2,
  Save,
  ScrollText,
  Sparkles,
  Tablet,
  Wand2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import type { MapBook, QaResult } from '../types/bg3';

interface Props {
  book: MapBook;
  isCollected: boolean;
  onBookUpdated: (updated: MapBook) => void;
  onTokensChanged?: () => void;
  onClose: () => void;
}

const KIND_META: Record<string, { label: string; badge: string }> = {
  book: { label: 'Sách cổ Faerûn', badge: '📖 Sách' },
  journal: { label: 'Nhật ký & Ghi chép', badge: '📓 Nhật ký' },
  letter: { label: 'Thư từ & Công văn', badge: '✉️ Thư tín' },
  scroll: { label: 'Cuộn giấy da', badge: '📜 Cuộn giấy' },
  tablet: { label: 'Phiến Đá Tâm Linh Illithid', badge: '🔮 Cổ ngữ Illithid' },
};

/** Safely render BG3 book markup (<br>, <i>, <b>, <LSTag>) into clean readable paragraphs. */
function renderBg3BookMarkup(raw: string): React.ReactNode[] {
  if (!raw) return [];
  const normalized = raw.replace(/\r\n/g, '\n').replace(/<br\s*\/?>/gi, '\n');
  const lines = normalized.split('\n');
  const tokenRe = /(<i\b[^>]*>[\s\S]*?<\/i>|<b\b[^>]*>[\s\S]*?<\/b>|<LSTag\b[^>]*>[\s\S]*?<\/LSTag>)/gi;

  const parseInline = (line: string, keyPrefix: string): React.ReactNode[] => {
    const parts = line.split(tokenRe);
    return parts.map((part, idx) => {
      if (/^<i\b/i.test(part)) {
        const inner = part.replace(/^<i\b[^>]*>|<\/i>$/gi, '');
        return (
          <em key={`${keyPrefix}-i-${idx}`} className="italic">
            {inner}
          </em>
        );
      }
      if (/^<b\b/i.test(part)) {
        const inner = part.replace(/^<b\b[^>]*>|<\/b>$/gi, '');
        return (
          <strong key={`${keyPrefix}-b-${idx}`} className="font-bold">
            {inner}
          </strong>
        );
      }
      if (/^<LSTag\b/i.test(part)) {
        const inner = part.replace(/^<LSTag\b[^>]*>|<\/LSTag>$/gi, '');
        return (
          <span key={`${keyPrefix}-ls-${idx}`} className="font-semibold underline decoration-dotted">
            {inner}
          </span>
        );
      }
      return <React.Fragment key={`${keyPrefix}-t-${idx}`}>{part}</React.Fragment>;
    });
  };

  return lines.map((line, idx) =>
    line.trim() === '' ? (
      <div key={`sp-${idx}`} className="h-3" />
    ) : (
      <p key={`ln-${idx}`} className="leading-relaxed">
        {parseInline(line, `l${idx}`)}
      </p>
    ),
  );
}

export const BookReaderModal: React.FC<Props> = ({
  book,
  isCollected,
  onBookUpdated,
  onTokensChanged,
  onClose,
}) => {
  const [edition, setEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [bilingual, setBilingual] = useState(true);
  const [editing, setEditing] = useState(false);

  const [titleDraft100, setTitleDraft100] = useState(book.title_vi100 || book.title_en);
  const [titleDraft50, setTitleDraft50] = useState(book.title_vi50 || book.title_vi100 || book.title_en);
  const [bodyDraft100, setBodyDraft100] = useState(book.content_vi100 || '');
  const [bodyDraft50, setBodyDraft50] = useState(book.content_vi50 || book.content_vi100 || '');

  const [qa, setQa] = useState<QaResult | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiErr, setAiErr] = useState('');

  useEffect(() => {
    setTitleDraft100(book.title_vi100 || book.title_en);
    setTitleDraft50(book.title_vi50 || book.title_vi100 || book.title_en);
    setBodyDraft100(book.content_vi100 || '');
    setBodyDraft50(book.content_vi50 || book.content_vi100 || '');
    setAiErr('');
    setQa(null);
  }, [book.book_id]);

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const tag = document.activeElement?.tagName.toLowerCase();
      const inInput = tag === 'input' || tag === 'textarea' || tag === 'select';
      if (ev.key === 'Escape') {
        if (editing) setEditing(false);
        else onClose();
      } else if (!inInput && ev.key.toLowerCase() === 'e') {
        ev.preventDefault();
        setEditing((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [editing, onClose]);

  const isTablet = book.book_kind === 'tablet';
  const meta = KIND_META[book.book_kind] || KIND_META.book;

  const activeTitle = edition === 'vi50' ? titleDraft50 || titleDraft100 : titleDraft100;
  const activeBody = edition === 'vi50' ? bodyDraft50 || bodyDraft100 : bodyDraft100;

  const formattedVi = useMemo(() => renderBg3BookMarkup(activeBody || book.content_en), [activeBody, book.content_en]);
  const formattedEn = useMemo(() => renderBg3BookMarkup(book.content_en), [book.content_en]);

  const handleBodyChange = (val: string) => {
    if (edition === 'vi50') setBodyDraft50(val);
    else setBodyDraft100(val);
    api
      .validateString({
        handle: book.content_handle,
        source_en: book.content_en,
        target_vi: val,
        string_type: book.content_string_type,
        version: book.content_version,
      })
      .then((r) => setQa(r.qa))
      .catch(() => {});
  };

  const handleAiSuggestBook = async () => {
    setAiLoading(true);
    setAiErr('');
    try {
      const res = await api.aiSuggest({
        handle: book.content_handle,
        edition,
      });
      if (res.suggested_text) {
        handleBodyChange(res.suggested_text);
        setEditing(true);
      }
      onTokensChanged?.();
    } catch (e) {
      setAiErr(e instanceof Error ? e.message : String(e));
    } finally {
      setAiLoading(false);
    }
  };

  const handleSaveBook = async () => {
    setSaving(true);
    try {
      let nextTitle100 = titleDraft100;
      let nextTitle50 = titleDraft50;
      if (book.title_handle) {
        const updTitle = await api.updateString(book.title_handle, {
          target_vi100: titleDraft100,
          target_vi50: titleDraft50,
          review_state: 'human_reviewed',
          status: 'reviewed',
          action_type: 'edit',
        });
        nextTitle100 = updTitle.target_vi100 || titleDraft100;
        nextTitle50 = updTitle.target_vi50 || nextTitle100;
      }

      const updBody = await api.updateString(book.content_handle, {
        target_vi100: bodyDraft100,
        target_vi50: bodyDraft50,
        review_state: 'human_reviewed',
        status: 'reviewed',
        clear_ai_suggest_edition: edition,
        action_type: 'edit',
      });

      setQa(edition === 'vi50' ? updBody.qa_vi50 ?? null : updBody.qa_vi100 ?? null);
      onBookUpdated({
        ...book,
        title_vi100: nextTitle100,
        title_vi50: nextTitle50,
        content_vi100: updBody.target_vi100,
        content_vi50: updBody.target_vi50 || updBody.target_vi100,
        status: updBody.status,
        review_state: updBody.review_state || 'human_reviewed',
      });
      setToast('Đã lưu bản dịch cuốn sách vào SQLite!');
      setTimeout(() => setToast(''), 2400);
    } finally {
      setSaving(false);
    }
  };

  const KindIcon =
    book.book_kind === 'tablet' ? Tablet : book.book_kind === 'scroll' ? ScrollText : book.book_kind === 'letter' ? FileText : BookOpen;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
      <div className="relative flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border-2 border-[#D4AF6A]/80 bg-[#171220] shadow-[0_0_70px_rgba(212,175,106,0.28)]">
        {/* Top Leather & Gold Book Header Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D4AF6A]/40 bg-gradient-to-r from-[#1F172B] via-[#281E35] to-[#1A1424] px-5 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#D4AF6A]/70 bg-[#120E1A] text-[#F0D08A] shadow">
              <KindIcon className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-[#D4AF6A]/20 border border-[#D4AF6A]/50 px-2 py-0.5 text-[10px] font-bold text-[#F5D999]">
                  {meta.badge}
                </span>
                {isCollected && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-950/80 border border-emerald-400/50 px-2 py-0.5 text-[10px] font-bold text-emerald-200">
                    <Sparkles className="h-2.5 w-2.5" /> Đã cất vào Túi Sách
                  </span>
                )}
                <span className="text-[10px] text-[#A89E8B]">
                  Tọa độ: ({book.world_x.toFixed(1)}, {book.world_z.toFixed(1)}) • Handle: <code>{book.content_handle}</code>
                </span>
              </div>
              <h2 className="mt-0.5 font-display text-base font-extrabold text-[#FFF5E1]">{activeTitle}</h2>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              onClick={() => setEdition(edition === 'vi100' ? 'vi50' : 'vi100')}
              className="rounded-lg border border-[#D4AF6A]/60 bg-[#251E32] px-2.5 py-1 text-xs font-semibold text-[#F5D999]"
            >
              {edition === 'vi100' ? 'Bản 100' : 'Bản 50'}
            </button>
            <button
              onClick={() => setBilingual((v) => !v)}
              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-medium ${
                bilingual
                  ? 'border-sky-400/55 bg-sky-950/60 text-sky-200'
                  : 'border-[#3B3348] bg-[#181422] text-[#B4A995]'
              }`}
            >
              <Columns2 className="h-3.5 w-3.5" /> Song ngữ
            </button>
            <button
              onClick={() => setEditing((v) => !v)}
              className={`inline-flex items-center gap-1 rounded-lg border px-3 py-1 text-xs font-extrabold transition ${
                editing
                  ? 'border-[#D4AF6A] bg-[#D4AF6A] text-[#141018]'
                  : 'border-[#D4AF6A]/70 bg-[#2A2218] text-[#FFE4A8] hover:bg-[#3A2E1E]'
              }`}
            >
              <Edit3 className="h-3.5 w-3.5" /> {editing ? 'Đóng khung sửa' : 'Sửa dịch sách (E)'}
            </button>
            <button
              onClick={onClose}
              className="rounded-lg border border-[#463B58] bg-[#181422] p-1.5 text-[#E3D8C3] hover:border-rose-400 hover:text-rose-200"
              title="Đóng sách (Esc)"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Authentic BG3 Open Parchment Pages (or Arcane Illithid Slate) */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-[#120E19]">
          <div className={`grid gap-4 ${bilingual ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1 max-w-2xl mx-auto'}`}>
            {/* Vietnamese Page */}
            <div
              className={`rounded-xl border-2 p-6 shadow-inner ${
                isTablet
                  ? 'border-purple-400/50 bg-gradient-to-b from-[#1D132E] via-[#161024] to-[#120C1E] text-purple-100'
                  : 'border-[#C29B59] bg-gradient-to-b from-[#F5E8CC] via-[#EFE0BE] to-[#E5D1A7] text-[#261B10]'
              }`}
            >
              <div
                className={`mb-3 border-b pb-2 text-center ${
                  isTablet ? 'border-purple-400/30' : 'border-[#B08A48]/50'
                }`}
              >
                <div
                  className={`text-[10px] font-bold uppercase tracking-widest ${
                    isTablet ? 'text-purple-300' : 'text-[#7C5A26]'
                  }`}
                >
                  {meta.label} • Tiếng Việt ({edition === 'vi100' ? 'Bản 100' : 'Bản 50'})
                </div>
                <div
                  className={`mt-1 font-display text-lg font-extrabold ${
                    isTablet ? 'text-[#F3E8FF]' : 'text-[#3A2410]'
                  }`}
                >
                  {activeTitle}
                </div>
              </div>
              <div className="font-serif text-[14.5px] space-y-1.5">{formattedVi}</div>
            </div>

            {/* Original English Page (Side-by-Side Open Spread!) */}
            {bilingual && (
              <div
                className={`rounded-xl border-2 p-6 shadow-inner ${
                  isTablet
                    ? 'border-purple-500/30 bg-[#140E20] text-purple-200/85'
                    : 'border-[#A6844A]/75 bg-gradient-to-b from-[#EAE0C8] via-[#E3D6B8] to-[#D8C7A3] text-[#352718]'
                }`}
              >
                <div
                  className={`mb-3 border-b pb-2 text-center ${
                    isTablet ? 'border-purple-400/25' : 'border-[#9E7B42]/45'
                  }`}
                >
                  <div
                    className={`text-[10px] font-bold uppercase tracking-widest ${
                      isTablet ? 'text-purple-300/80' : 'text-[#6E5227]'
                    }`}
                  >
                    Bản Gốc Tiếng Anh (Larian Original)
                  </div>
                  <div
                    className={`mt-1 font-display text-lg font-bold ${
                      isTablet ? 'text-purple-100' : 'text-[#422B14]'
                    }`}
                  >
                    {book.title_en}
                  </div>
                </div>
                <div className="font-serif text-[14px] space-y-1.5 opacity-95">{formattedEn}</div>
              </div>
            )}
          </div>

          {/* Inline Book Translation Editor */}
          {editing && (
            <div className="rounded-xl border border-[#D4AF6A]/60 bg-[#181324] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-bold text-[#F0D08A]">
                    Chỉnh sửa bản dịch cuốn sách ({edition === 'vi100' ? 'Bản 100' : 'Bản 50'})
                  </span>
                  <button
                    type="button"
                    onClick={handleAiSuggestBook}
                    disabled={aiLoading}
                    className="inline-flex items-center gap-1 rounded-lg border border-purple-400/60 bg-purple-950/60 px-2.5 py-1 text-[11px] font-semibold text-purple-200 hover:bg-purple-900/70 disabled:opacity-50"
                  >
                    {aiLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
                    {aiLoading ? 'AI đang dịch sách...' : 'Gợi ý dịch AI'}
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  {qa && (
                    <span className={`text-[11px] font-semibold ${qa.ok ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {qa.ok ? '✓ Đủ thẻ <br>/<i>' : '⚠ Thiếu/sai thẻ XML'} • {qa.ratio.toFixed(2)}×
                    </span>
                  )}
                  {toast && (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" /> {toast}
                    </span>
                  )}
                </div>
              </div>

              {book.title_handle && (
                <div>
                  <label className="text-[11px] font-semibold text-[#C8BEA8]">
                    Tiêu đề sách (Handle: <code>{book.title_handle}</code>)
                  </label>
                  <input
                    value={edition === 'vi50' ? titleDraft50 : titleDraft100}
                    onChange={(e) =>
                      edition === 'vi50' ? setTitleDraft50(e.target.value) : setTitleDraft100(e.target.value)
                    }
                    className="mt-1 w-full rounded-lg border border-[#493E5C] bg-[#0D0A13] px-3 py-1.5 text-xs font-semibold text-[#FFF6E5] focus:border-[#D4AF6A] focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label className="text-[11px] font-semibold text-[#C8BEA8]">
                  Nội dung trang sách (Giữ thẻ xuống dòng <code>&lt;br&gt;</code> và in nghiêng <code>&lt;i&gt;...&lt;/i&gt;</code> nếu có)
                </label>
                <textarea
                  rows={6}
                  value={edition === 'vi50' ? bodyDraft50 : bodyDraft100}
                  onChange={(e) => handleBodyChange(e.target.value)}
                  onKeyDown={(e) => {
                    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
                      e.preventDefault();
                      handleSaveBook();
                    }
                  }}
                  className="mt-1 w-full rounded-xl border border-[#493E5C] bg-[#0D0A13] p-3 font-mono text-xs leading-relaxed text-[#FFF6E5] focus:border-[#D4AF6A] focus:outline-none"
                />
              </div>

              {aiErr && (
                <div className="flex items-center gap-1.5 rounded-lg bg-rose-950/60 px-3 py-1.5 text-xs text-rose-200">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-400" /> {aiErr}
                </div>
              )}

              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={handleSaveBook}
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#D4AF6A] px-4 py-2 text-xs font-extrabold text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu...' : 'Lưu & Duyệt cuốn sách (Ctrl+S)'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
