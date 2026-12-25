import React, { useEffect } from 'react';
import { BookOpen, Check, Compass, MapPin, MessageSquare, Moon, User, X } from 'lucide-react';
import type { MapBook, MapEncounter } from '../types/bg3';
import type { MapPinCluster } from '../utils/mapClustering';

interface Props {
  cluster: MapPinCluster;
  anchorX: number;
  anchorY: number;
  containerW: number;
  containerH: number;
  collectedBookIds: Set<string>;
  exclamationIds?: Set<string>;
  selectedEncId?: string;
  selectedBookId?: string;
  onSelectEncounter: (enc: MapEncounter, doubleClicked: boolean) => void;
  onTalkEncounter: (enc: MapEncounter) => void;
  onSelectBook: (book: MapBook, readImmediately: boolean) => void;
  onClose: () => void;
}

export const MapPinClusterPopover: React.FC<Props> = ({
  cluster,
  anchorX,
  anchorY,
  containerW,
  containerH,
  collectedBookIds,
  exclamationIds,
  selectedEncId,
  selectedBookId,
  onSelectEncounter,
  onTalkEncounter,
  onSelectBook,
  onClose,
}) => {
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') {
        ev.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const cardW = Math.min(316, Math.max(240, containerW - 20));
  const estCardH = Math.min(326, 62 + cluster.items.length * 56);
  const left = Math.max(10, Math.min(anchorX - cardW / 2, Math.max(10, containerW - cardW - 10)));
  const placeAbove = anchorY > estCardH + 26;
  const top = placeAbove
    ? Math.max(10, anchorY - estCardH - 18)
    : Math.max(10, Math.min(containerH - estCardH - 10, anchorY + 18));

  const encCount = cluster.encItems.length;
  const bookCount = cluster.bookItems.length;
  const countSummary = [
    encCount > 0 ? `${encCount} NPC` : '',
    bookCount > 0 ? `${bookCount} sách` : '',
  ]
    .filter(Boolean)
    .join(' • ');

  return (
    <>
      {/* Click-outside backdrop confined to map viewport; stops propagation so WebGL ground-walk never triggers */}
      <div
        className="pointer-events-auto absolute inset-0 z-30"
        onMouseDown={(ev) => ev.stopPropagation()}
        onClick={(ev) => {
          ev.stopPropagation();
          onClose();
        }}
      />

      <div
        style={{ left, top, width: cardW }}
        onMouseDown={(ev) => ev.stopPropagation()}
        onClick={(ev) => ev.stopPropagation()}
        onWheel={(ev) => ev.stopPropagation()}
        className="pointer-events-auto absolute z-40 rounded-2xl border border-[#D4AF6A]/85 bg-[#15111F]/98 p-2.5 shadow-[0_20px_56px_rgba(0,0,0,0.95)] backdrop-blur space-y-2"
      >
        <div className="flex items-center justify-between gap-2 border-b border-[#2F2740] pb-1.5">
          <div className="min-w-0 flex items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-amber-300" />
            <span className="truncate text-xs font-extrabold text-[#FFE4A8]">
              Cụm gần nhau (×{cluster.items.length} mục)
            </span>
            {countSummary && (
              <span className="shrink-0 rounded-full border border-[#473B5E] bg-[#211A30] px-1.5 py-0.2 text-[9.5px] font-bold text-[#CFC4B0]">
                {countSummary}
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={(ev) => {
              ev.stopPropagation();
              onClose();
            }}
            title="Đóng danh sách cụm (Esc)"
            className="shrink-0 rounded-md border border-[#3B324B] p-0.5 text-[#CFC4B0] hover:border-[#D4AF6A] hover:text-[#FFE4A8]"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="max-h-64 overflow-y-auto space-y-1.5 pr-0.5">
          {cluster.items.map((item, idx) => {
            if (item.kind === 'enc') {
              const enc = item.enc;
              const isSel = selectedEncId === enc.encounter_id;
              const hasBang = Boolean(exclamationIds?.has(enc.encounter_id));
              const isCampfire = enc.encounter_id === 'enc_camp_campfire';
              return (
                <div
                  key={item.key}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onSelectEncounter(enc, false);
                    onClose();
                  }}
                  className={`flex cursor-pointer items-center gap-2 rounded-xl border px-2 py-1.5 transition ${
                    isSel
                      ? 'border-[#D4AF6A] bg-[#282038]'
                      : hasBang
                        ? 'border-amber-400/60 bg-[#241B14] hover:bg-[#2F231A]'
                        : 'border-[#2D263C] bg-[#191524] hover:border-[#7B653B] hover:bg-[#221C30]'
                  }`}
                >
                  <div className="relative shrink-0">
                    <div className="h-9 w-9 overflow-hidden rounded-full border border-[#D4AF6A]/75 bg-[#120E1A] flex items-center justify-center">
                      {enc.portrait_url ? (
                        <img
                          src={enc.portrait_url}
                          alt={enc.title_vi}
                          draggable={false}
                          className="h-full w-full object-cover"
                        />
                      ) : enc.encounter_type === 'waypoint' ? (
                        <Compass className="h-4 w-4 text-teal-300" />
                      ) : (
                        <User className="h-4 w-4 text-[#D4AF6A]" />
                      )}
                    </div>
                    {hasBang && (
                      <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amber-400 text-[10px] font-black text-[#181006] shadow">
                        !
                      </span>
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="line-clamp-2 text-[11.5px] font-bold leading-snug text-[#FFF4DC]">
                      <span className="mr-1 font-mono text-[10px] text-[#D4AF6A]">{idx + 1}.</span>
                      {enc.title_vi}
                    </div>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-[#9E9482]">
                      <span>{hasBang ? '! Mạch tối nay' : '💬 NPC / Sự kiện'}</span>
                      <span>•</span>
                      <span className={enc.progress_pct >= 99 ? 'text-emerald-300 font-semibold' : 'text-amber-300'}>
                        {enc.progress_pct}%
                      </span>
                    </div>
                  </div>

                  {enc.primary_dialog_uuid && (
                    <button
                      type="button"
                      onClick={(ev) => {
                        ev.stopPropagation();
                        onTalkEncounter(enc);
                        onClose();
                      }}
                      className="shrink-0 inline-flex items-center gap-1 rounded-lg bg-[#D4AF6A] px-2 py-1 text-[10.5px] font-extrabold text-[#141018] hover:bg-[#FFE099]"
                    >
                      {isCampfire ? <Moon className="h-3 w-3" /> : <MessageSquare className="h-3 w-3" />}
                      {isCampfire ? 'Ngủ' : 'Thoại'}
                    </button>
                  )}
                </div>
              );
            }

            const bk = item.book;
            const isPicked = collectedBookIds.has(bk.book_id);
            const isSel = selectedBookId === bk.book_id;
            return (
              <div
                key={item.key}
                onClick={(ev) => {
                  ev.stopPropagation();
                  onSelectBook(bk, false);
                  onClose();
                }}
                className={`flex cursor-pointer items-center gap-2 rounded-xl border px-2 py-1.5 transition ${
                  isSel
                    ? 'border-amber-400 bg-[#2C2014]'
                    : isPicked
                      ? 'border-emerald-500/40 bg-[#12211C] hover:border-emerald-300'
                      : 'border-[#332940] bg-[#191524] hover:border-amber-400/70 hover:bg-[#231C2E]'
                }`}
              >
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border ${
                    isPicked
                      ? 'border-emerald-400/70 bg-emerald-950/90 text-emerald-300'
                      : 'border-amber-400/75 bg-amber-950/90 text-amber-300'
                  }`}
                >
                  {isPicked ? <Check className="h-4 w-4" /> : <BookOpen className="h-4 w-4" />}
                </div>

                <div className="min-w-0 flex-1">
                  <div className="line-clamp-2 text-[11.5px] font-bold leading-snug text-[#FFF2D9]">
                    <span className="mr-1 font-mono text-[10px] text-amber-300">{idx + 1}.</span>
                    {bk.title_vi100}
                  </div>
                  <div className="mt-0.5 text-[10px] text-[#A89D8B]">
                    {isPicked ? '✓ Đã nhặt vào Túi Sách' : '📖 Sách trên bản đồ • Bấm để đi tới nhặt'}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onSelectBook(bk, true);
                    onClose();
                  }}
                  className="shrink-0 inline-flex items-center gap-1 rounded-lg border border-amber-400/60 bg-[#2A2014] px-2 py-1 text-[10.5px] font-extrabold text-[#FFE4A8] hover:bg-[#D4AF6A] hover:text-[#141018]"
                >
                  <BookOpen className="h-3 w-3" /> Đọc
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </>
  );
};
