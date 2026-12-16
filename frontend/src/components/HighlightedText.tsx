import React, { useState } from 'react';
import type { RecognizedTerm } from '../types/bg3';

interface Props {
  text: string;
  terms: RecognizedTerm[];
  onInsertTerm?: (vi: string) => void;
}

export const HighlightedText: React.FC<Props> = ({ text, terms, onInsertTerm }) => {
  const [hovered, setHovered] = useState<RecognizedTerm | null>(null);

  if (!text) return <span className="italic text-[#7c7366]">(Chuỗi trống)</span>;

  const sorted = [...terms].sort((a, b) => a.start - b.start);
  const parts: React.ReactNode[] = [];
  let cursor = 0;

  sorted.forEach((t, idx) => {
    if (t.start < cursor || t.end > text.length) return;
    if (t.start > cursor) {
      parts.push(<span key={`p-${idx}`}>{text.slice(cursor, t.start)}</span>);
    }
    const isWarn = Boolean(t.deprecated_found_in_vi);
    parts.push(
      <span
        key={`t-${idx}`}
        onMouseEnter={() => setHovered(t)}
        onMouseLeave={() => setHovered((cur) => (cur?.term_id === t.term_id && cur?.start === t.start ? null : cur))}
        onClick={() => onInsertTerm?.(t.translation_vi)}
        title={`Nhấn để chèn: ${t.translation_vi}`}
        className={`cursor-pointer rounded px-0.5 border-b transition-colors ${
          isWarn
            ? 'bg-red-500/20 border-red-400 text-red-200 hover:bg-red-500/35'
            : t.priority === 'core'
              ? 'bg-[#D4AF6A]/20 border-[#D4AF6A] text-[#FFE5A8] hover:bg-[#D4AF6A]/35'
              : 'bg-sky-500/15 border-sky-400/70 text-sky-200 hover:bg-sky-500/30'
        }`}
      >
        {text.slice(t.start, t.end)}
      </span>,
    );
    cursor = t.end;
  });

  if (cursor < text.length) {
    parts.push(<span key="tail">{text.slice(cursor)}</span>);
  }

  return (
    <div className="relative leading-relaxed">
      <div className="whitespace-pre-wrap break-words text-[15px] text-[#F3EAD8]">{parts}</div>
      {hovered && (
        <div className="mt-2 rounded-lg border border-[#D4AF6A]/60 bg-[#141219]/95 p-3 text-xs shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-[#F0D08A]">
              {hovered.term_en} → <span className="text-emerald-300">{hovered.translation_vi}</span>
            </span>
            <span className="rounded bg-[#272230] px-2 py-0.5 text-[10px] text-[#CFC4B0]">
              {hovered.category || 'Thuật ngữ'} {hovered.priority === 'core' ? '• CỐT LÕI' : ''}
            </span>
          </div>
          {hovered.deprecated_found_in_vi && (
            <div className="mt-1 rounded bg-red-950/70 px-2 py-1 text-red-300">
              ⚠ Bản dịch đang chứa từ cũ cần tránh: <strong>{hovered.deprecated_found_in_vi}</strong>
            </div>
          )}
          {(hovered.friendly_vi || hovered.hostile_vi || hovered.indifferent_vi) && (
            <div className="mt-1.5 flex flex-wrap gap-2 text-[11px]">
              {hovered.friendly_vi && <span className="rounded bg-emerald-950/60 px-1.5 py-0.5 text-emerald-300">Thân thiện: {hovered.friendly_vi}</span>}
              {hovered.indifferent_vi && <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-200">Trung lập: {hovered.indifferent_vi}</span>}
              {hovered.hostile_vi && <span className="rounded bg-rose-950/60 px-1.5 py-0.5 text-rose-300">Thù địch: {hovered.hostile_vi}</span>}
            </div>
          )}
          {hovered.pronoun_rule && (
            <div className="mt-1 text-amber-200/90">
              <strong>Xưng hô:</strong> {hovered.pronoun_rule}
            </div>
          )}
          {hovered.description && <p className="mt-1 text-[#BDB29E] line-clamp-3">{hovered.description}</p>}
        </div>
      )}
    </div>
  );
};
