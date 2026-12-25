import React, { useEffect, useRef, useState } from 'react';
import {
  ExternalLink,
  Loader2,
  MessageCircle,
  Pause,
  RotateCcw,
  SkipForward,
  User,
  Volume2,
} from 'lucide-react';
import { api } from '../api/client';
import type { CompanionAttitudeTier, PartyBanterPayload } from '../types/bg3';

export interface BanterHudStatus {
  phase: 'countdown' | 'loading' | 'playing';
  countdownSec: number;
  speakerName: string;
}

interface Props {
  partyUuids: string[];
  partyAttitudesByUuid?: Record<string, CompanionAttitudeTier>;
  mapKey: string;
  paused: boolean;
  autoEnabled: boolean;
  voiceEnabled: boolean;
  manualTriggerTick: number;
  edition?: 'vi100' | 'vi50';
  showEnSub?: boolean;
  onStatusChange?: (status: BanterHudStatus) => void;
  onOpenFullDialog: (dialogUuid: string, nodeUuid?: string) => void;
}

const BANTER_INTERVAL_SEC = 30;
const INTER_LINE_GAP_MS = 650;

/** Safe inline BG3 rich-text renderer for <i>, <b>, <br>, and <LSTag>. */
function renderBanterRichText(raw: string): React.ReactNode {
  if (!raw) return null;
  const tokenRe = /(<br\s*\/?>|<i>[\s\S]*?<\/i>|<b>[\s\S]*?<\/b>|<LSTag\b[^>]*>[\s\S]*?<\/LSTag>)/gi;
  const parts = raw.split(tokenRe);
  if (parts.length === 1) return raw;
  return parts.map((part, idx) => {
    if (!part) return null;
    if (/^<br\s*\/?>$/i.test(part)) return <br key={idx} />;
    const iMatch = part.match(/^<i>([\s\S]*?)<\/i>$/i);
    if (iMatch) {
      return (
        <em key={idx} className="italic opacity-95">
          {renderBanterRichText(iMatch[1])}
        </em>
      );
    }
    const bMatch = part.match(/^<b>([\s\S]*?)<\/b>$/i);
    if (bMatch) {
      return (
        <strong key={idx} className="font-bold">
          {renderBanterRichText(bMatch[1])}
        </strong>
      );
    }
    const lsMatch = part.match(/^<LSTag\b[^>]*>([\s\S]*?)<\/LSTag>$/i);
    if (lsMatch) {
      return (
        <span key={idx} className="font-semibold text-[#FFE099] underline decoration-[#D4AF6A]/60 underline-offset-2">
          {renderBanterRichText(lsMatch[1])}
        </span>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const PartyBanterOverlay: React.FC<Props> = ({
  partyUuids,
  partyAttitudesByUuid,
  mapKey,
  paused,
  autoEnabled,
  voiceEnabled,
  manualTriggerTick,
  edition = 'vi100',
  showEnSub = true,
  onStatusChange,
  onOpenFullDialog,
}) => {
  const [phase, setPhase] = useState<'countdown' | 'loading' | 'playing'>('countdown');
  const [countdownSec, setCountdownSec] = useState<number>(BANTER_INTERVAL_SEC);
  const [banter, setBanter] = useState<PartyBanterPayload | null>(null);
  const [lineIdx, setLineIdx] = useState<number>(0);
  const [isAudioSpeaking, setIsAudioSpeaking] = useState<boolean>(false);
  const [replayNonce, setReplayNonce] = useState<number>(0);

  const seenDialogIdsRef = useRef<string[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const timerRef = useRef<number | null>(null);
  const lineStartedRef = useRef<string>('');
  const wasPausedMidLineRef = useRef<boolean>(false);
  const prevManualTickRef = useRef<number>(manualTriggerTick);
  const fetchSeqRef = useRef<number>(0);

  const partyKey = partyUuids.slice().sort().join(',');
  const attitudesKey = JSON.stringify(partyAttitudesByUuid || {});
  const canBanter = partyUuids.length >= 2;

  const stopPlaybackHandles = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (audioRef.current) {
      try {
        audioRef.current.onended = null;
        audioRef.current.onerror = null;
        audioRef.current.onplaying = null;
        audioRef.current.pause();
        audioRef.current.src = '';
      } catch {
        // ignore
      }
      audioRef.current = null;
    }
    setIsAudioSpeaking(false);
  };

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopPlaybackHandles();
    };
  }, []);

  // Report live status to Top HUD pill
  useEffect(() => {
    const curLine = banter?.lines[lineIdx];
    onStatusChange?.({
      phase,
      countdownSec,
      speakerName: curLine?.speaker_name_vi || '',
    });
  }, [phase, countdownSec, banter, lineIdx]);

  // If party composition drops below 2 or active bantering speaker was removed from party, reset cleanly
  useEffect(() => {
    if (!canBanter) {
      stopPlaybackHandles();
      setBanter(null);
      setPhase('countdown');
      setCountdownSec(BANTER_INTERVAL_SEC);
      return;
    }
    if (banter) {
      const activeLower = new Set(partyUuids.map((u) => u.toLowerCase()));
      const allStillInParty = banter.lines.every((ln) => activeLower.has(ln.speaker_uuid.toLowerCase()));
      if (!allStillInParty) {
        stopPlaybackHandles();
        setBanter(null);
        setPhase('countdown');
        setCountdownSec(BANTER_INTERVAL_SEC);
      }
    }
  }, [partyKey, canBanter]);

  // When companion attitudes change, clear seen-banter history so the next banter immediately reflects the new attitude milestone!
  useEffect(() => {
    seenDialogIdsRef.current = [];
  }, [attitudesKey]);

  const finishBanterAndPrepareNext30s = () => {
    stopPlaybackHandles();
    lineStartedRef.current = '';
    wasPausedMidLineRef.current = false;
    setBanter(null);
    setLineIdx(0);
    setCountdownSec(BANTER_INTERVAL_SEC);
    setPhase('countdown');
  };

  const triggerFetchBanter = async () => {
    if (!canBanter || paused) return;
    const seq = ++fetchSeqRef.current;
    stopPlaybackHandles();
    lineStartedRef.current = '';
    wasPausedMidLineRef.current = false;
    setPhase('loading');
    try {
      const res = await api.getPartyBanter({
        party_uuids: partyUuids,
        map_key: mapKey || 'WLD_Main_A',
        exclude_dialog_uuids: seenDialogIdsRef.current,
        party_attitudes: partyAttitudesByUuid,
      });
      if (seq !== fetchSeqRef.current) return;
      if (!res.banter || res.banter.lines.length === 0) {
        // Reset seen cache if exhausted, otherwise wait next 30s cycle
        seenDialogIdsRef.current = [];
        setCountdownSec(BANTER_INTERVAL_SEC);
        setPhase('countdown');
        return;
      }
      seenDialogIdsRef.current = [...seenDialogIdsRef.current.slice(-60), res.banter.dialog_uuid];
      setBanter(res.banter);
      setLineIdx(0);
      setPhase('playing');
    } catch {
      if (seq !== fetchSeqRef.current) return;
      setCountdownSec(BANTER_INTERVAL_SEC);
      setPhase('countdown');
    }
  };

  // Manual trigger button ("Tán chuyện ngay")
  useEffect(() => {
    if (manualTriggerTick !== prevManualTickRef.current) {
      prevManualTickRef.current = manualTriggerTick;
      if (canBanter && !paused) {
        void triggerFetchBanter();
      }
    }
  }, [manualTriggerTick, canBanter, paused]);

  // 1-second countdown timer — ONLY ticks when phase === 'countdown', autoEnabled === true, !paused, and >= 2 companions!
  useEffect(() => {
    if (phase !== 'countdown' || !autoEnabled || paused || !canBanter) return;
    if (countdownSec <= 0) {
      void triggerFetchBanter();
      return;
    }
    const id = window.setTimeout(() => {
      setCountdownSec((s) => Math.max(0, s - 1));
    }, 1000);
    return () => window.clearTimeout(id);
  }, [phase, countdownSec, autoEnabled, paused, canBanter]);

  // Strict Pause / Resume effect while a banter is actively playing!
  useEffect(() => {
    if (phase !== 'playing' || !banter) return;
    const curLine = banter.lines[lineIdx];
    if (!curLine) {
      finishBanterAndPrepareNext30s();
      return;
    }

    const advanceToNextOrFinish = () => {
      if (lineIdx + 1 < banter.lines.length) {
        lineStartedRef.current = '';
        wasPausedMidLineRef.current = false;
        setLineIdx((i) => i + 1);
      } else {
        // Current banter conversation completely finished -> NOW start the next 30-second countdown!
        finishBanterAndPrepareNext30s();
      }
    };

    // If Player opened an NPC dialogue / Book / Dice roll -> IMMEDIATELY pause banter audio & freeze progression!
    if (paused) {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      if (audioRef.current && !audioRef.current.paused) {
        audioRef.current.pause();
      }
      setIsAudioSpeaking(false);
      wasPausedMidLineRef.current = true;
      return;
    }

    const lineKey = `${banter.dialog_uuid}:${lineIdx}:${voiceEnabled ? 'v1' : 'v0'}:${replayNonce}`;

    // Resuming the exact paused audio element after closing NPC dialogue
    if (wasPausedMidLineRef.current && lineStartedRef.current === lineKey && audioRef.current) {
      wasPausedMidLineRef.current = false;
      if (!audioRef.current.ended) {
        audioRef.current
          .play()
          .then(() => setIsAudioSpeaking(true))
          .catch(() => {
            timerRef.current = window.setTimeout(advanceToNextOrFinish, 1800);
          });
        return;
      }
    }

    wasPausedMidLineRef.current = false;
    lineStartedRef.current = lineKey;
    stopPlaybackHandles();

    const textLen = (curLine.text_vi100 || curLine.text_en || '').length;
    const fallbackReadMs = Math.max(3800, Math.min(8200, textLen * 62));

    if (voiceEnabled && curLine.has_voice && curLine.voice_url) {
      const audio = new Audio(curLine.voice_url);
      audioRef.current = audio;
      audio.onplaying = () => setIsAudioSpeaking(true);
      audio.onended = () => {
        setIsAudioSpeaking(false);
        timerRef.current = window.setTimeout(advanceToNextOrFinish, INTER_LINE_GAP_MS);
      };
      audio.onerror = () => {
        setIsAudioSpeaking(false);
        timerRef.current = window.setTimeout(advanceToNextOrFinish, fallbackReadMs);
      };
      audio.play().catch(() => {
        setIsAudioSpeaking(false);
        timerRef.current = window.setTimeout(advanceToNextOrFinish, fallbackReadMs);
      });
    } else {
      timerRef.current = window.setTimeout(advanceToNextOrFinish, fallbackReadMs);
    }
  }, [phase, banter, lineIdx, paused, voiceEnabled, replayNonce]);

  // Hide floating banter card while paused inside an NPC conversation / Book modal so UI never overlaps
  if (paused || (phase !== 'playing' && phase !== 'loading')) {
    return null;
  }

  if (phase === 'loading') {
    return (
      <div className="pointer-events-auto absolute bottom-16 left-3 z-30 flex items-center gap-2 rounded-2xl border border-[#D4AF6A]/55 bg-[#15111F]/95 px-3.5 py-2 text-xs text-[#FFE4A8] shadow-2xl backdrop-blur">
        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#D4AF6A]" />
        <span>Đồng đội trong nhóm đang bắt chuyện...</span>
      </div>
    );
  }

  const curLine = banter?.lines[lineIdx];
  if (!banter || !curLine) return null;

  const lineVi = edition === 'vi50' ? curLine.text_vi50 || curLine.text_vi100 : curLine.text_vi100;

  return (
    <div className="pointer-events-auto absolute bottom-16 left-3 z-30 w-[min(470px,calc(100%-24px))] rounded-2xl border border-[#D4AF6A]/70 bg-[#14101E]/96 p-3 shadow-[0_18px_48px_rgba(0,0,0,0.9)] backdrop-blur">
      {/* Header Bar */}
      <div className="flex items-center justify-between gap-2 border-b border-[#2D253E] pb-1.5 text-[10.5px]">
        <div className="flex flex-wrap items-center gap-1.5 font-extrabold text-[#F0D08A]">
          <MessageCircle className="h-3.5 w-3.5 text-amber-300" />
          <span>Tán chuyện nhóm</span>
          <span className="rounded-full bg-[#261E35] border border-[#D4AF6A]/40 px-2 py-0.2 text-[10px] text-[#FFE4A8]">
            Câu {lineIdx + 1}/{banter.lines.length}
          </span>
          {banter.attitude_label_vi && (
            <span
              className={`rounded-full border px-2 py-0.2 text-[9.5px] font-bold ${
                banter.attitude_tag === 'romance'
                  ? 'border-pink-400/65 bg-pink-950/85 text-pink-200'
                  : banter.attitude_tag === 'tension'
                    ? 'border-rose-400/65 bg-rose-950/85 text-rose-200'
                    : banter.attitude_tag === 'friendly'
                      ? 'border-emerald-400/60 bg-emerald-950/85 text-emerald-200'
                      : 'border-[#4D4068] bg-[#211A30] text-[#E6DAC3]'
              }`}
              title="Mốc thái độ / quan hệ kích hoạt cuộc tán chuyện này"
            >
              {banter.attitude_label_vi}
            </span>
          )}
          {isAudioSpeaking && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-950/90 border border-emerald-400/50 px-2 py-0.2 text-[9.5px] font-bold text-emerald-200">
              <Volume2 className="h-2.5 w-2.5 animate-pulse text-emerald-300" /> Đang nói
            </span>
          )}
          {paused && (
            <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-950 px-1.5 py-0.2 text-[9.5px] text-amber-200">
              <Pause className="h-2.5 w-2.5" /> Tạm dừng
            </span>
          )}
        </div>

        <div className="flex items-center gap-1">
          {voiceEnabled && curLine.has_voice && (
            <button
              type="button"
              onClick={() => setReplayNonce((n) => n + 1)}
              title="Nghe lại câu tán chuyện này"
              className="rounded-md border border-[#3B314E] bg-[#1E182B] p-1 text-[#D8CCB6] hover:border-[#D4AF6A] hover:text-[#FFE4A8]"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
          )}
          <button
            type="button"
            onClick={() => onOpenFullDialog(banter.dialog_uuid, curLine.node_uuid)}
            title="Mở đoạn tán chuyện này trong Cây Hội Thoại đầy đủ để chỉnh sửa bản dịch"
            className="inline-flex items-center gap-1 rounded-md border border-[#3B314E] bg-[#1E182B] px-1.5 py-0.5 text-[10px] font-semibold text-[#DFD3BE] hover:border-[#D4AF6A] hover:text-[#FFE4A8]"
          >
            <ExternalLink className="h-2.5 w-2.5" /> Dịch
          </button>
          <button
            type="button"
            onClick={finishBanterAndPrepareNext30s}
            title="Kết thúc đợt tán chuyện này và bắt đầu đếm 30 giây cho đợt tiếp theo"
            className="inline-flex items-center gap-0.5 rounded-md border border-[#453A5B] bg-[#1E182B] px-1.5 py-0.5 text-[10px] font-bold text-[#CFC4B0] hover:border-amber-400 hover:text-amber-200"
          >
            <SkipForward className="h-2.5 w-2.5" /> Bỏ qua
          </button>
        </div>
      </div>

      {/* Active Speaking Companion & Full Unwrapped Banter Line */}
      <div className="mt-2.5 flex items-start gap-2.5">
        <div
          className={`h-11 w-11 shrink-0 overflow-hidden rounded-full border-2 bg-[#211A2E] flex items-center justify-center transition ${
            isAudioSpeaking
              ? 'border-emerald-300 ring-2 ring-emerald-400/50 shadow-[0_0_14px_rgba(52,211,153,0.6)]'
              : 'border-[#D4AF6A]'
          }`}
        >
          {curLine.portrait_url ? (
            <img src={curLine.portrait_url} alt={curLine.speaker_name_vi} className="h-full w-full object-cover" />
          ) : (
            <User className="h-5 w-5 text-[#D4AF6A]" />
          )}
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span className="font-display text-xs font-extrabold text-[#FFE4A8]">{curLine.speaker_name_vi}</span>
            <div className="flex items-center gap-1">
              {banter.lines.map((ln, idx) => (
                <span
                  key={ln.node_uuid || idx}
                  className={`h-1.5 rounded-full transition-all ${
                    idx === lineIdx
                      ? 'w-4 bg-[#D4AF6A]'
                      : idx < lineIdx
                        ? 'w-1.5 bg-emerald-400/75'
                        : 'w-1.5 bg-[#3A314C]'
                  }`}
                />
              ))}
            </div>
          </div>

          <div className="mt-1 text-[13px] font-medium leading-relaxed whitespace-pre-wrap break-words text-[#FFF7E8]">
            {renderBanterRichText(lineVi)}
          </div>
          {showEnSub && curLine.text_en && curLine.text_en !== lineVi && (
            <div className="mt-1 text-[11px] italic leading-relaxed whitespace-pre-wrap break-words text-[#9E9381]">
              {renderBanterRichText(curLine.text_en)}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
