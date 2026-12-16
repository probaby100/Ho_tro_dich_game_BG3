import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Compass,
  Database,
  Download,
  FileDiff,
  FolderOpen,
  GitBranch,
  Loader2,
  Lock,
  Play,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  Table2,
  Users,
} from 'lucide-react';
import { api } from '../api/client';
import type { ActiveTab, ExtractState, ProjectStatus, ViethoaDirInfo } from '../types/bg3';

interface Props {
  status: ProjectStatus | null;
  onRefresh: () => void;
  onNavigate: (tab: ActiveTab) => void;
}

export const DashboardExtractor: React.FC<Props> = ({ status, onRefresh, onNavigate }) => {
  const [gameDir, setGameDir] = useState('');
  const [releaseDir, setReleaseDir] = useState('');
  const [seedViethoa, setSeedViethoa] = useState(true);
  const [extract, setExtract] = useState<ExtractState | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [relInfo, setRelInfo] = useState<ViethoaDirInfo | null>(null);
  const [overwritePull, setOverwritePull] = useState(true);
  const [syncBusy, setSyncBusy] = useState<'' | 'pull' | 'push'>('');
  const [syncMsg, setSyncMsg] = useState('');
  const [pickingFor, setPickingFor] = useState<'' | 'game' | 'release' | 'saveAs'>('');

  useEffect(() => {
    if (!status) return;
    if (!gameDir) setGameDir(status.stats.game_data_dir || status.detected.game_data_dir || '');
    if (!releaseDir) {
      const defRel = status.stats.release_dir || status.detected.release_dir || '';
      setReleaseDir(defRel);
    }
    if (status.active_viethoa && !relInfo) {
      setRelInfo(status.active_viethoa);
    }
    setExtract(status.extract);
  }, [status]);

  useEffect(() => {
    if (!releaseDir.trim()) {
      setRelInfo(null);
      return;
    }
    const timer = setTimeout(() => {
      api.inspectViethoa(releaseDir.trim()).then(setRelInfo).catch(() => {});
    }, 250);
    return () => clearTimeout(timer);
  }, [releaseDir]);

  const handlePickFolder = async (kind: 'game' | 'release' | 'saveAs') => {
    setPickingFor(kind);
    setErr('');
    try {
      const title =
        kind === 'game'
          ? "Chọn thư mục Data game gốc (Baldur's Gate 3\\Data)"
          : kind === 'release'
            ? 'Chọn thư mục bản Việt hóa Baldur’s Gate 3'
            : 'Chọn thư mục đích để lưu bản Việt hóa (không kèm lồng tiếng)';
      const initial = kind === 'game' ? gameDir : releaseDir;
      const res = await api.pickFolder(title, initial);
      if (res.error) {
        setErr(res.error);
        return;
      }
      if (!res.cancelled && res.path) {
        if (kind === 'game') setGameDir(res.path);
        else if (kind === 'release') setReleaseDir(res.path);
        else {
          await handleSyncViethoa('push', res.path);
        }
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setPickingFor('');
    }
  };

  const handleSyncViethoa = async (direction: 'pull' | 'push', customTarget?: string) => {
    const target = (customTarget ?? releaseDir).trim();
    if (!target) {
      setErr('Vui lòng chọn hoặc nhập đường dẫn thư mục bản Việt hóa.');
      return;
    }
    setSyncBusy(direction);
    setErr('');
    setSyncMsg('');
    try {
      const res = await api.syncViethoa({
        folder: target,
        direction,
        overwrite_existing: overwritePull,
        sync_glossary: true,
        copy_runtime_shell: true,
        set_as_active: !customTarget,
      });
      if (direction === 'pull') {
        setSyncMsg(
          `Đã đồng bộ nạp từ "${res.release_dir}": cập nhật ${res.updated_total ?? 0} dòng thoại (${res.updated_vi100 ?? 0} Bản 100, ${res.updated_vi50 ?? 0} Bản 50, ${res.updated_gender ?? 0} giới tính), từ điển ${res.glossary_count ?? 0} thuật ngữ (CRC32: ${res.crc32}).`,
        );
      } else {
        setSyncMsg(
          `Đã lưu đồng bộ ra "${res.saved_bg3vh_path}" (${((res.file_size || 0) / (1024 * 1024)).toFixed(2)} MB • ${(res.entry_count || 0).toLocaleString('vi-VN')} chuỗi • CRC32: ${res.crc32_payload})${res.copied_shell_files ? ` + chép ${res.copied_shell_files} tệp khung RAM (không lồng tiếng)` : ''}.`,
        );
      }
      onRefresh();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setSyncBusy('');
    }
  };

  useEffect(() => {
    if (!extract?.running) return;
    const es = new EventSource('/api/project/extract/stream');
    es.onmessage = (ev) => {
      try {
        const next = JSON.parse(ev.data) as ExtractState;
        setExtract(next);
        if (!next.running) {
          es.close();
          setBusy(false);
          onRefresh();
        }
      } catch {
        // ignore parse glitch
      }
    };
    es.onerror = () => {
      es.close();
      setBusy(false);
    };
    return () => es.close();
  }, [extract?.running]);

  const handleStartExtract = async () => {
    setErr('');
    setBusy(true);
    try {
      await api.startExtract({
        game_data_dir: gameDir,
        release_dir: releaseDir,
        seed_viethoa: seedViethoa,
        max_dialogs: 0,
      });
      setExtract({
        running: true,
        phase: 'starting',
        percent: 2,
        detail: 'Đang khởi chạy tiến trình trích xuất chỉ đọc...',
        error: '',
        counts: {},
        started_at: new Date().toISOString(),
        finished_at: '',
      });
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  const stats = status?.stats;
  const pct100 = stats && stats.total_strings > 0 ? ((stats.vi100_translated / stats.total_strings) * 100).toFixed(1) : '0.0';
  const pct50 = stats && stats.total_strings > 0 ? ((stats.vi50_translated / stats.total_strings) * 100).toFixed(1) : '0.0';

  const cards = [
    { label: 'Tổng dòng thoại / UI', value: stats?.total_strings?.toLocaleString('vi-VN') ?? '—', sub: `${stats?.fs_string_count ?? 0} TranslatedFSString`, icon: Database, color: 'text-[#F0D08A]' },
    { label: 'Đã dịch Bản 100', value: `${pct100}%`, sub: `${stats?.vi100_translated?.toLocaleString('vi-VN') ?? 0} dòng • ${stats?.ai_pending_count ?? 0} AI chờ duyệt`, icon: ShieldCheck, color: 'text-emerald-400' },
    { label: 'Đã dịch Bản 50', value: `${pct50}%`, sub: `${stats?.vi50_translated?.toLocaleString('vi-VN') ?? 0} dòng`, icon: ShieldCheck, color: 'text-sky-400' },
    { label: 'Cây hội thoại (.lsj)', value: stats?.dialogs?.toLocaleString('vi-VN') ?? '—', sub: `${stats?.dialog_nodes?.toLocaleString('vi-VN') ?? 0} nút phân nhánh`, icon: GitBranch, color: 'text-purple-300' },
    { label: 'Nhân vật & Tọa độ', value: stats?.characters?.toLocaleString('vi-VN') ?? '—', sub: `${stats?.approval_reactions?.toLocaleString('vi-VN') ?? 0} phản ứng tình cảm`, icon: Users, color: 'text-amber-300' },
    { label: 'Thuật ngữ (thuvien.json)', value: stats?.glossary_terms?.toLocaleString('vi-VN') ?? '—', sub: `${stats?.flags?.toLocaleString('vi-VN') ?? 0} cờ & tag cốt truyện`, icon: BookOpen, color: 'text-rose-300' },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      {/* Hero Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-[#D4AF6A]/40 bg-gradient-to-br from-[#1C1824] via-[#15121B] to-[#1D1614] p-6 shadow-2xl">
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/40 bg-emerald-950/50 px-3 py-1 text-xs text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" /> Chế độ Chỉ đọc (Read-Only) — Tuyệt đối không ghi đè game gốc
            </div>
            <h1 className="font-display mt-3 text-2xl font-bold tracking-wide text-[#F0D08A] md:text-3xl">
              Baldur&apos;s Gate 3 — Việt Hóa Studio Cộng Đồng
            </h1>
            <p className="mt-1.5 max-w-3xl text-sm text-[#C9BFA9]">
              Dịch thuật trực quan theo cây hội thoại phân nhánh, bản đồ 2D tọa độ thực <code className="text-[#F0D08A]">(x, z)</code>, tự động nhận diện từ điển{' '}
              <code className="text-[#F0D08A]">thuvien.json</code>, so sánh 3 cột (Diff) và xuất gói chạy trên RAM (<code className="text-[#F0D08A]">bg3_viethoa.bg3vh</code>) hoặc Mod{' '}
              <code className="text-[#F0D08A]">.pak</code> LSPK v18 không làm hỏng tệp game gốc.
            </p>
          </div>
          <button
            onClick={onRefresh}
            className="inline-flex items-center gap-2 self-start rounded-lg border border-[#D4AF6A]/40 bg-[#231E2C] px-4 py-2 text-sm text-[#F3EAD8] hover:border-[#D4AF6A] hover:bg-[#2C2636]"
          >
            <RefreshCw className="h-4 w-4" /> Làm mới
          </button>
        </div>
      </div>

      {/* Stat Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="rounded-xl border border-[#322B3D] bg-[#17151C] p-4 shadow-lg">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-[#A69C8A]">{c.label}</span>
                <Icon className={`h-5 w-5 ${c.color}`} />
              </div>
              <div className={`mt-2 text-2xl font-bold ${c.color}`}>{c.value}</div>
              <div className="mt-0.5 text-xs text-[#8E8473]">{c.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Quick Launch Workspaces */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3 lg:grid-cols-6">
        {[
          { tab: 'dialogs' as ActiveTab, title: 'Cây Hội Thoại', desc: 'Mô phỏng A/B/C/D, Lùi lại, Approval & Flags', icon: GitBranch },
          { tab: 'map2d' as ActiveTab, title: 'Bản Đồ 2D (x,z)', desc: 'Di chuyển avatar A→B→C, đổ xúc xắc DC', icon: Compass },
          { tab: 'strings' as ActiveTab, title: 'Bảng Chuỗi 233K', desc: 'Tìm FTS5 siêu tốc cho UI, sách, phép, đồ', icon: Table2 },
          { tab: 'glossary' as ActiveTab, title: 'Từ Điển & Sửa Lô', desc: 'Quản lý thuvien.json & Find/Replace preview', icon: BookOpen },
          { tab: 'diff' as ActiveTab, title: 'Nhập Diff & Xuất', desc: 'So sánh 3 cột, xuất .bg3vh RAM & .pak mod', icon: FileDiff },
          { tab: 'ai' as ActiveTab, title: 'Trợ Lý AI', desc: 'Vilao AI / OpenAI / DeepSeek, gợi ý & batch', icon: Sparkles },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.tab}
              onClick={() => onNavigate(item.tab)}
              className="group flex flex-col items-start rounded-xl border border-[#342D40] bg-[#191620] p-4 text-left transition hover:border-[#D4AF6A] hover:bg-[#221D2B]"
            >
              <Icon className="h-6 w-6 text-[#D4AF6A] transition group-hover:scale-110" />
              <div className="mt-3 font-semibold text-[#F3EAD8]">{item.title}</div>
              <div className="mt-1 text-xs text-[#9F9584]">{item.desc}</div>
            </button>
          );
        })}
      </div>

      {/* Extractor & Progress */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-[#342D40] bg-[#17151C] p-5 lg:col-span-2">
          <div className="flex items-center gap-2 text-base font-semibold text-[#F0D08A]">
            <FolderOpen className="h-5 w-5" /> Trích xuất & Lập chỉ mục Dữ liệu Game Gốc (Chỉ đọc)
          </div>
          <p className="mt-1 text-xs text-[#A69C8A]">
            Hỗ trợ LSPK v18 (Patch 7/8): tự động quét <code>English.pak</code>, <code>Shared.pak</code>, <code>Gustav.pak</code>, <code>GustavX.pak</code>, <code>Patch*.pak</code>,{' '}
            <code>Icons.pak</code>, <code>Game.pak</code> và <code>Gustav_Textures.pak</code> mà không giải nén ồ ạt ra ổ cứng.
          </p>

          <div className="mt-4 space-y-3">
            <div>
              <label className="mb-1 block text-xs text-[#CFC4B0]">Thư mục Data game gốc (Baldur&apos;s Gate 3\Data)</label>
              <div className="flex gap-2">
                <input
                  value={gameDir}
                  onChange={(e) => setGameDir(e.target.value)}
                  placeholder="D:\Baldur's Gate 3\Data"
                  className="w-full rounded-lg border border-[#3A3248] bg-[#100E14] px-3 py-2 text-sm text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                />
                <button
                  type="button"
                  disabled={Boolean(pickingFor)}
                  onClick={() => handlePickFolder('game')}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#3F3750] bg-[#211C2A] px-3 py-2 text-xs font-medium text-[#E5DAC5] hover:border-[#D4AF6A] hover:text-[#F0D08A] disabled:opacity-50"
                >
                  {pickingFor === 'game' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FolderOpen className="h-3.5 w-3.5" />}
                  Chọn...
                </button>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-[#CFC4B0]">
                Thư mục bản Việt hóa liên kết / đồng bộ (mặc định đi kèm Studio — có thể chọn thư mục khác)
              </label>
              <div className="flex gap-2">
                <input
                  value={releaseDir}
                  onChange={(e) => setReleaseDir(e.target.value)}
                  placeholder="Baldur's Gate 3 Việt hóa VNT93 _ Bản dịch 16-12-2026"
                  className="w-full rounded-lg border border-[#3A3248] bg-[#100E14] px-3 py-2 text-sm text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                />
                <button
                  type="button"
                  disabled={Boolean(pickingFor)}
                  onClick={() => handlePickFolder('release')}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#3F3750] bg-[#211C2A] px-3 py-2 text-xs font-medium text-[#E5DAC5] hover:border-[#D4AF6A] hover:text-[#F0D08A] disabled:opacity-50"
                >
                  {pickingFor === 'release' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FolderOpen className="h-3.5 w-3.5" />}
                  Tìm thư mục...
                </button>
              </div>

              {(status?.detected.viethoa_candidates?.length || 0) > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {status!.detected.viethoa_candidates!.map((cand) => {
                    const isSel = cand.path.toLowerCase() === (relInfo?.resolved_root || releaseDir).trim().toLowerCase();
                    return (
                      <button
                        key={cand.path}
                        type="button"
                        onClick={() => setReleaseDir(cand.path)}
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] transition ${
                          isSel
                            ? 'border-[#D4AF6A] bg-[#2C2438] text-[#FFE2A0] font-semibold'
                            : 'border-[#383047] bg-[#14111B] text-[#BEB39F] hover:border-[#D4AF6A]/60'
                        }`}
                      >
                        {cand.writable ? <CheckCircle2 className="h-3 w-3 text-emerald-400" /> : <Lock className="h-3 w-3 text-amber-300" />}
                        {cand.is_bundled ? 'Bản đi kèm Studio (Không lồng tiếng)' : cand.label}
                      </button>
                    );
                  })}
                </div>
              )}

              {relInfo && (
                <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg border border-[#2F283B] bg-[#120F18] px-3 py-2 text-[11px] text-[#CFC4B0]">
                  <span>
                    {relInfo.has_bg3vh ? (
                      <strong className="text-emerald-300">✓ Có bg3_viethoa.bg3vh ({(relInfo.bg3vh_size / (1024 * 1024)).toFixed(1)} MB)</strong>
                    ) : (
                      <strong className="text-amber-300">⚠ Chưa thấy bg3_viethoa.bg3vh</strong>
                    )}
                  </span>
                  <span>• {relInfo.has_glossary ? 'Có từ điển JSON' : 'Chưa có từ điển JSON'}</span>
                  <span>• {relInfo.has_voice ? 'Có lồng tiếng vfs_voice' : 'Gọn nhẹ (không lồng tiếng)'}</span>
                  <span>
                    •{' '}
                    {relInfo.writable ? (
                      <span className="text-emerald-300">Cho phép đồng bộ ghi</span>
                    ) : (
                      <span className="text-amber-300">Chỉ đọc (bảo vệ bản gốc)</span>
                    )}
                  </span>
                </div>
              )}

              <div className="mt-2.5 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={Boolean(syncBusy) || !relInfo?.has_bg3vh}
                  onClick={() => handleSyncViethoa('pull')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/50 bg-sky-950/60 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-900/70 disabled:opacity-45"
                >
                  {syncBusy === 'pull' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                  {syncBusy === 'pull' ? 'Đang nạp...' : 'Nạp đồng bộ vào Studio'}
                </button>
                <button
                  type="button"
                  disabled={Boolean(syncBusy) || !relInfo?.writable}
                  onClick={() => handleSyncViethoa('push')}
                  title={relInfo && !relInfo.writable ? relInfo.readonly_reason : 'Đóng gói lại bg3_viethoa.bg3vh & từ điển từ Studio vào thư mục này'}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/50 bg-emerald-950/60 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-900/70 disabled:opacity-45"
                >
                  {syncBusy === 'push' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                  {syncBusy === 'push' ? 'Đang lưu...' : 'Lưu đồng bộ ra thư mục này'}
                </button>
                <button
                  type="button"
                  disabled={Boolean(syncBusy) || Boolean(pickingFor)}
                  onClick={() => handlePickFolder('saveAs')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#443A57] bg-[#211C2A] px-3 py-1.5 text-xs font-medium text-[#F0D08A] hover:border-[#D4AF6A] disabled:opacity-45"
                >
                  <FolderOpen className="h-3.5 w-3.5" /> Lưu sang thư mục khác...
                </button>
                <label className="ml-1 inline-flex items-center gap-1.5 text-[11px] text-[#B8AD99] cursor-pointer">
                  <input type="checkbox" checked={overwritePull} onChange={(e) => setOverwritePull(e.target.checked)} className="accent-[#D4AF6A]" />
                  Ghi đè dòng khác biệt khi nạp
                </label>
              </div>
              {syncMsg && (
                <div className="mt-2 rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-xs text-emerald-200">
                  {syncMsg}
                </div>
              )}
            </div>
            <label className="flex items-center gap-2 text-xs text-[#CFC4B0]">
              <input type="checkbox" checked={seedViethoa} onChange={(e) => setSeedViethoa(e.target.checked)} className="accent-[#D4AF6A]" />
              Nạp sẵn bản dịch <code>bg3_viethoa.bg3vh</code> (Bản 100, Bản 50, 8 giới tính) và <code>BG3_Glossary_ThuVienChuan.json</code> (chỉ điền dòng còn trống, không ghi đè chỉnh sửa mới)
            </label>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              disabled={busy || extract?.running}
              onClick={handleStartExtract}
              className="inline-flex items-center gap-2 rounded-lg bg-[#D4AF6A] px-5 py-2.5 text-sm font-semibold text-[#131018] transition hover:bg-[#E7C683] disabled:opacity-50"
            >
              <Play className="h-4 w-4" /> {extract?.running ? 'Đang trích xuất...' : 'Bắt đầu trích xuất / Cập nhật chỉ mục'}
            </button>
            <span className="text-xs text-[#8E8473]">
              LSLib Divine.exe: {status?.detected.divine_exe ? '✅ Đã tích hợp sẵn' : '⚠ Chưa thấy'}
            </span>
          </div>

          {err && <div className="mt-3 rounded-lg border border-red-500/40 bg-red-950/50 p-3 text-xs text-red-200">{err}</div>}

          {extract && (extract.running || extract.percent > 0) && (
            <div className="mt-4 rounded-lg border border-[#362F42] bg-[#110F15] p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-[#F0D08A]">{extract.detail}</span>
                <span className="font-mono text-[#CFC4B0]">{extract.percent}%</span>
              </div>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#262130]">
                <div
                  className={`h-full transition-all duration-300 ${extract.phase === 'error' ? 'bg-red-500' : 'bg-gradient-to-r from-[#B89049] to-[#F0D08A]'}`}
                  style={{ width: `${Math.min(100, Math.max(0, extract.percent))}%` }}
                />
              </div>
              {extract.error && <div className="mt-2 text-xs text-red-300">{extract.error}</div>}
            </div>
          )}
        </div>

        {/* Progress by Act */}
        <div className="rounded-xl border border-[#342D40] bg-[#17151C] p-5">
          <div className="text-base font-semibold text-[#F0D08A]">Tiến độ theo Chương (Act)</div>
          <div className="mt-4 space-y-3">
            {(stats?.by_act || []).map((row) => {
              const p = row.total > 0 ? (100 * row.translated_vi100) / row.total : 0;
              return (
                <div key={row.act}>
                  <div className="flex justify-between text-xs">
                    <span className="font-medium text-[#E5DAC5]">{row.act}</span>
                    <span className="text-[#A69C8A]">
                      {row.translated_vi100.toLocaleString('vi-VN')} / {row.total.toLocaleString('vi-VN')} ({p.toFixed(0)}%)
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#272230]">
                    <div className="h-full bg-[#D4AF6A]" style={{ width: `${p}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
          {(stats?.extracted_at || stats?.viethoa_synced_at) && (
            <div className="mt-5 border-t border-[#2A2433] pt-3 space-y-1 text-[11px] text-[#8E8473]">
              {stats?.viethoa_synced_at && <div>Đồng bộ Việt hóa: {stats.viethoa_synced_at}</div>}
              {stats?.extracted_at && <div>Lập chỉ mục game gốc: {stats.extracted_at}</div>}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
