import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Cpu,
  Download,
  FileArchive,
  FileCode2,
  FileDiff,
  FolderOpen,
  Loader2,
  Package,
  RefreshCw,
  Save,
  Undo2,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import type { ImportBatch, ImportDiffItem, ProjectStatus } from '../types/bg3';

interface Props {
  status?: ProjectStatus | null;
  onRefresh?: () => void;
}

export const ImportDiffExportHub: React.FC<Props> = ({ status, onRefresh }) => {
  const [subTab, setSubTab] = useState<'diff' | 'export'>('diff');

  // Import & Diff state
  const [edition, setEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [batches, setBatches] = useState<ImportBatch[]>([]);
  const [activeBatch, setActiveBatch] = useState<string>('');
  const [diffStatus, setDiffStatus] = useState('');
  const [items, setItems] = useState<ImportDiffItem[]>([]);
  const [totalItems, setTotalItems] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [undoId, setUndoId] = useState('');
  const [msg, setMsg] = useState('');

  // Export state
  const [expEdition, setExpEdition] = useState<'vi100' | 'vi50'>('vi100');
  const [modName, setModName] = useState('BG3VietHoaCommunity');
  const [exporting, setExporting] = useState('');
  const [lastExport, setLastExport] = useState<Record<string, unknown> | null>(null);
  const [exportFiles, setExportFiles] = useState<{ filename: string; file_size: number; download_url: string }[]>([]);
  const [customOutputDir, setCustomOutputDir] = useState('');
  const [pickingDir, setPickingDir] = useState(false);
  const [syncingLinked, setSyncingLinked] = useState(false);
  const [syncingCustom, setSyncingCustom] = useState(false);
  const [copyShell, setCopyShell] = useState(true);

  const loadBatches = () => {
    api.listImportBatches().then((r) => {
      setBatches(r.items);
      if (!activeBatch && r.items[0]) setActiveBatch(r.items[0].batch_id);
    }).catch(() => {});
  };

  const loadDiffItems = (bid: string) => {
    if (!bid) return;
    api.getImportItems(bid, { diff_status: diffStatus, only_pending: true, limit: 80 }).then((r) => {
      setItems(r.items);
      setTotalItems(r.total);
    }).catch(() => {});
  };

  const loadExports = () => {
    api.listExports().then((r) => setExportFiles(r.items)).catch(() => {});
  };

  useEffect(() => {
    loadBatches();
    loadExports();
  }, []);

  useEffect(() => {
    if (activeBatch) loadDiffItems(activeBatch);
  }, [activeBatch, diffStatus]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setMsg('');
    try {
      const res = await api.uploadImport(file, edition);
      setActiveBatch(res.batch_id);
      loadBatches();
      loadDiffItems(res.batch_id);
      setMsg(`Đã phân tích ${res.filename}: ${res.new_count} dòng mới, ${res.modified_count} dòng khác biệt, ${res.identical_count} dòng trùng khớp, ${res.warning_count} cảnh báo tag.`);
    } catch (err) {
      setMsg(`Lỗi: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleMergeOne = async (handle: string) => {
    if (!activeBatch) return;
    const res = await api.mergeImport(activeBatch, { handles: [handle], mode: 'selected', skip_unsafe: false });
    setUndoId(res.undo_batch_id);
    loadDiffItems(activeBatch);
  };

  const handleMergeBulk = async (mode: 'all' | 'new_only' | 'modified_only') => {
    if (!activeBatch) return;
    const res = await api.mergeImport(activeBatch, { mode, skip_unsafe: true });
    setUndoId(res.undo_batch_id);
    setMsg(`Đã gộp ${res.merged} dòng an toàn vào bản ${res.edition}!`);
    loadDiffItems(activeBatch);
  };

  const linkedReleaseDir = status?.stats.release_dir || status?.detected.release_dir || '';
  const linkedWritable = status?.active_viethoa?.writable ?? true;

  const handlePickOutputDir = async () => {
    setPickingDir(true);
    setMsg('');
    try {
      const res = await api.pickFolder('Chọn thư mục lưu file xuất / bản Việt hóa', customOutputDir || linkedReleaseDir);
      if (res.error) setMsg(`Lỗi: ${res.error}`);
      else if (!res.cancelled && res.path) setCustomOutputDir(res.path);
    } catch (err) {
      setMsg(`Lỗi chọn thư mục: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setPickingDir(false);
    }
  };

  const handleSyncToFolder = async (target: string, isCustom: boolean) => {
    const clean = target.trim();
    if (!clean) {
      setMsg('Vui lòng chọn hoặc nhập thư mục đích để lưu bản Việt hóa.');
      return;
    }
    if (isCustom) setSyncingCustom(true);
    else setSyncingLinked(true);
    setMsg('');
    try {
      const res = await api.syncViethoa({
        folder: clean,
        direction: 'push',
        sync_glossary: true,
        copy_runtime_shell: copyShell,
        set_as_active: !isCustom,
      });
      setMsg(
        `Đã đồng bộ thành công tới "${res.saved_bg3vh_path}" (${((res.file_size || 0) / (1024 * 1024)).toFixed(2)} MB • CRC32: ${res.crc32_payload})${res.copied_shell_files ? ` • Đã chép thêm ${res.copied_shell_files} tệp khung RAM (không lồng tiếng)` : ''}.`,
      );
      onRefresh?.();
    } catch (err) {
      setMsg(`Lỗi đồng bộ: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setSyncingLinked(false);
      setSyncingCustom(false);
    }
  };

  const handleExport = async (mode: 'bg3vh' | 'pak' | 'xml' | 'loca' | 'project_zip') => {
    setExporting(mode);
    setLastExport(null);
    setMsg('');
    try {
      const res = await api.buildExport({
        mode,
        edition: expEdition,
        mod_name: modName,
        fallback_to_en: true,
        output_dir: customOutputDir.trim() || undefined,
      });
      setLastExport(res);
      loadExports();
    } catch (err) {
      setMsg(`Lỗi xuất file: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setExporting('');
    }
  };

  return (
    <div className="mx-auto max-w-7xl p-5 space-y-4">
      <div className="flex flex-wrap gap-2">
        <button onClick={() => setSubTab('diff')} className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'diff' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F]'}`}>
          <FileDiff className="h-4 w-4" /> Nhập &amp; So sánh 3 cột (Diff / Merge)
        </button>
        <button onClick={() => setSubTab('export')} className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-xs font-semibold ${subTab === 'export' ? 'bg-[#D4AF6A] text-[#141018]' : 'border border-[#362F42] bg-[#18151F]'}`}>
          <Package className="h-4 w-4" /> Xuất bản Việt hóa (RAM .bg3vh / Mod .pak / XML)
        </button>
      </div>

      {msg && (
        <div className="flex items-center justify-between rounded-lg border border-[#D4AF6A]/40 bg-[#1F1A28] px-3 py-2 text-xs text-[#F3EAD8]">
          <span>{msg}</span>
          {undoId && (
            <button onClick={async () => { const r = await api.undoMerge(undoId); setMsg(`Đã hoàn tác ${r.reverted} dòng!`); setUndoId(''); loadDiffItems(activeBatch); }} className="inline-flex items-center gap-1 rounded bg-amber-600 px-2.5 py-1 font-semibold text-white">
              <Undo2 className="h-3.5 w-3.5" /> Hoàn tác gộp
            </button>
          )}
        </div>
      )}

      {subTab === 'diff' ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#322B3F] bg-[#17141E] p-4">
            <select value={edition} onChange={(e) => setEdition(e.target.value as 'vi100' | 'vi50')} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-2 text-xs">
              <option value="vi100">So sánh với Bản 100</option>
              <option value="vi50">So sánh với Bản 50</option>
            </select>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#D4AF6A] px-4 py-2 text-xs font-bold text-[#141018] hover:bg-[#E7C683]">
              <Upload className="h-4 w-4" /> {uploading ? 'Đang phân tích...' : 'Nhập file cộng đồng (.xml, .loca, .pak, .bg3vh, .json)'}
              <input type="file" accept=".xml,.loca,.pak,.bg3vh,.json,.zip" onChange={handleUpload} className="hidden" />
            </label>
            <select value={activeBatch} onChange={(e) => setActiveBatch(e.target.value)} className="ml-auto rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-2 text-xs">
              <option value="">-- Chọn lô đã nhập --</option>
              {batches.map((b) => (
                <option key={b.batch_id} value={b.batch_id}>
                  {b.filename} ({b.edition} • +{b.new_count} mới, ~{b.modified_count} sửa)
                </option>
              ))}
            </select>
          </div>

          {activeBatch && (
            <div className="rounded-xl border border-[#322B3F] bg-[#15121B] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <select value={diffStatus} onChange={(e) => setDiffStatus(e.target.value)} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2 py-1.5">
                    <option value="">Tất cả khác biệt ({totalItems})</option>
                    <option value="new">Chỉ dòng mới</option>
                    <option value="modified">Chỉ dòng sửa đổi</option>
                    <option value="warning">Chỉ cảnh báo lỗi thẻ tag</option>
                  </select>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button onClick={() => handleMergeBulk('new_only')} className="rounded bg-sky-700 px-3 py-1.5 font-semibold text-white hover:bg-sky-600">Gộp tất cả dòng mới</button>
                  <button onClick={() => handleMergeBulk('all')} className="rounded bg-emerald-700 px-3 py-1.5 font-semibold text-white hover:bg-emerald-600">Gộp hàng loạt (bỏ qua lỗi tag)</button>
                </div>
              </div>

              <div className="max-h-[58vh] overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-[#1D1926] text-[10px] uppercase text-[#B6AB96]">
                    <tr>
                      <th className="px-3 py-2 w-[28%]">Tiếng Anh gốc</th>
                      <th className="px-3 py-2 w-[28%]">Bản dịch hiện tại</th>
                      <th className="px-3 py-2 w-[32%]">Bản dịch mới nhập (Diff)</th>
                      <th className="px-3 py-2 text-right">Duyệt</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#231E2C]">
                    {items.map((it) => (
                      <tr key={it.handle} className="align-top">
                        <td className="px-3 py-2">
                          <div className="font-mono text-[9px] text-[#8E8473]">{it.handle} • v{it.version}</div>
                          <div className="mt-0.5 text-[#D5CAB6]">{it.source_en}</div>
                        </td>
                        <td className="px-3 py-2 text-[#CFC4B0]">{it.old_vi || <span className="italic text-[#756B5C]">(Trống)</span>}</td>
                        <td className="px-3 py-2 space-y-1">
                          <div className="leading-relaxed">
                            {it.word_diff.map((op, i) => (
                              <span
                                key={i}
                                className={
                                  op.op === 'insert'
                                    ? 'rounded bg-emerald-900/70 px-0.5 text-emerald-200'
                                    : op.op === 'delete'
                                      ? 'rounded bg-rose-900/60 px-0.5 text-rose-300 line-through'
                                      : 'text-[#F3EAD8]'
                                }
                              >
                                {op.text}{' '}
                              </span>
                            ))}
                          </div>
                          {!it.tag_ok && (
                            <div className="text-[10px] text-rose-400">
                              <AlertTriangle className="inline h-3 w-3 mr-1" />
                              {it.tag_issues.map((x) => x.message).join(' ')}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2 text-right">
                          <button onClick={() => handleMergeOne(it.handle)} className="inline-flex items-center gap-1 rounded bg-emerald-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-600">
                            <Check className="h-3 w-3" /> Gộp
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-5">
          {/* Linked Việt Hóa Sync & Custom Save Folder */}
          <div className="rounded-xl border border-[#D4AF6A]/45 bg-[#1B1724] p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-bold text-[#F0D08A] flex items-center gap-1.5">
                  <RefreshCw className="h-4 w-4 text-emerald-400" /> Đồng bộ Bản Việt Hóa &amp; Tùy chọn Lưu Ở Thư Mục Khác
                </div>
                <div className="mt-0.5 text-[11px] text-[#BFB49F]">
                  Thư mục đang liên kết: <code className="text-[#F3EAD8]">{linkedReleaseDir || '(Chưa liên kết)'}</code>
                  {status?.active_viethoa && !status.active_viethoa.has_voice && ' • Gọn nhẹ (không lồng tiếng)'}
                </div>
              </div>
              <button
                type="button"
                disabled={syncingLinked || !linkedReleaseDir || !linkedWritable}
                onClick={() => handleSyncToFolder(linkedReleaseDir, false)}
                title={!linkedWritable ? status?.active_viethoa?.readonly_reason : 'Cập nhật thẳng bg3_viethoa.bg3vh & từ điển vào thư mục đang liên kết'}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 font-bold text-white hover:bg-emerald-500 disabled:opacity-45"
              >
                {syncingLinked ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                {syncingLinked ? 'Đang đồng bộ...' : 'Đồng bộ ngay vào bản Việt hóa đang liên kết'}
              </button>
            </div>

            <div className="border-t border-[#312A3E] pt-3 space-y-2">
              <label className="block text-[11px] text-[#CFC4B0]">
                Thư mục đích khác (tùy chọn — nếu điền, mọi nút &ldquo;Xuất file ngay&rdquo; bên dưới sẽ lưu thêm trực tiếp vào đây):
              </label>
              <div className="flex flex-wrap gap-2">
                <input
                  value={customOutputDir}
                  onChange={(e) => setCustomOutputDir(e.target.value)}
                  placeholder="Để trống = chỉ lưu mặc định trong data\exports\"
                  className="min-w-[260px] flex-1 rounded-lg border border-[#3E354E] bg-[#0F0D13] px-3 py-1.5 text-xs text-[#F3EAD8] focus:border-[#D4AF6A] focus:outline-none"
                />
                <button
                  type="button"
                  disabled={pickingDir}
                  onClick={handlePickOutputDir}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#423856] bg-[#241E2F] px-3 py-1.5 font-medium text-[#E5DAC5] hover:border-[#D4AF6A]"
                >
                  {pickingDir ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FolderOpen className="h-3.5 w-3.5" />}
                  Chọn thư mục...
                </button>
                {customOutputDir && (
                  <button
                    type="button"
                    onClick={() => setCustomOutputDir('')}
                    className="rounded-lg border border-[#3E354E] px-2.5 py-1.5 text-[11px] text-[#B6AB96] hover:text-white"
                  >
                    Xóa
                  </button>
                )}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="inline-flex items-center gap-2 text-[11px] text-[#C8BEA8] cursor-pointer">
                  <input type="checkbox" checked={copyShell} onChange={(e) => setCopyShell(e.target.checked)} className="accent-[#D4AF6A]" />
                  Khi lưu sang thư mục mới, tự chép kèm khung chạy RAM (<code>version.dll</code>, phông chữ, màn hình chờ, <strong>không</strong> lồng tiếng)
                </label>
                <button
                  type="button"
                  disabled={syncingCustom || !customOutputDir.trim()}
                  onClick={() => handleSyncToFolder(customOutputDir, true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#D4AF6A]/60 bg-[#2C2438] px-3 py-1.5 font-semibold text-[#FFE2A0] hover:bg-[#382E47] disabled:opacity-45"
                >
                  {syncingCustom ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                  {syncingCustom ? 'Đang đóng gói...' : 'Lưu trọn bộ Việt hóa RAM sang thư mục này'}
                </button>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#322B3F] bg-[#17141E] p-4 text-xs">
            <label>Phiên bản xuất (cho .pak/.xml/.loca):</label>
            <select value={expEdition} onChange={(e) => setExpEdition(e.target.value as 'vi100' | 'vi50')} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5">
              <option value="vi100">Bản 100 (Việt hóa 100%)</option>
              <option value="vi50">Bản 50 (Giữ thuật ngữ gốc)</option>
            </select>
            <label className="ml-2">Tên Mod `.pak`:</label>
            <input value={modName} onChange={(e) => setModName(e.target.value)} className="rounded border border-[#3E354E] bg-[#0F0D13] px-2.5 py-1.5" />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            {[
              { mode: 'bg3vh' as const, title: 'Gói RAM (bg3_viethoa.bg3vh)', desc: 'Gộp Bản 100 + Bản 50 + 8 giới tính (Murmur3-128 + CRC32). Chép vào bin\\BG3VietHoa\\ và bấm F11 tải nóng trong game!', icon: Cpu, primary: true },
              { mode: 'pak' as const, title: 'Mod .pak chuẩn LSPK v18', desc: 'Tự tạo meta.lsx Patch 7/8 + Localization/English/english.loca không ghi đè game gốc.', icon: Package, primary: false },
              { mode: 'xml' as const, title: 'File Larian .xml chuẩn', desc: 'Bảo toàn 100% contentuid, version, UTF-8 NFC và escape thẻ <LSTag>.', icon: FileCode2, primary: false },
              { mode: 'project_zip' as const, title: 'Gói chia sẻ cộng đồng (.zip)', desc: 'Nén gọn bản dịch thay đổi + thuvien.json để gửi Discord/GitHub.', icon: FileArchive, primary: false },
            ].map((card) => {
              const Icon = card.icon;
              return (
                <div key={card.mode} className={`flex flex-col rounded-xl border p-4 ${card.primary ? 'border-[#D4AF6A] bg-[#211C2A]' : 'border-[#322B3F] bg-[#17141E]'}`}>
                  <Icon className="h-6 w-6 text-[#D4AF6A]" />
                  <div className="mt-3 font-bold text-[#F3EAD8] text-sm">{card.title}</div>
                  <p className="mt-1 flex-1 text-xs text-[#A89E8B]">{card.desc}</p>
                  <button
                    disabled={Boolean(exporting)}
                    onClick={() => handleExport(card.mode)}
                    className={`mt-4 rounded-lg px-3 py-2 text-xs font-bold ${card.primary ? 'bg-[#D4AF6A] text-[#141018] hover:bg-[#E7C683]' : 'bg-[#2C2538] text-[#F3EAD8] hover:bg-[#3A314A]'} disabled:opacity-45`}
                  >
                    {exporting === card.mode ? 'Đang đóng gói...' : 'Xuất file ngay'}
                  </button>
                </div>
              );
            })}
          </div>

          {lastExport && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/40 bg-emerald-950/40 p-4 text-xs text-emerald-100">
              <div>
                <div className="inline-flex items-center gap-1.5 font-bold text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" /> Xuất thành công: {String(lastExport.filename)}
                </div>
                <div className="mt-1 text-[#D5EBD9]">
                  Dung lượng: {((Number(lastExport.file_size) || 0) / (1024 * 1024)).toFixed(2)} MB • Số chuỗi: {(Number(lastExport.entry_count) || 0).toLocaleString('vi-VN')}
                  {lastExport.crc32_payload ? ` • CRC32: ${String(lastExport.crc32_payload)}` : ''}
                </div>
                {Boolean(lastExport.saved_path) && (
                  <div className="mt-0.5 text-[11px] text-emerald-200">
                    Đã lưu bản sao tới: <code className="text-white">{String(lastExport.saved_path)}</code>
                  </div>
                )}
              </div>
              <a href={String(lastExport.download_url)} className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 font-bold text-white hover:bg-emerald-500">
                <Download className="h-4 w-4" /> Tải về máy
              </a>
            </div>
          )}

          <div className="rounded-xl border border-[#2F283B] bg-[#15121B] p-4">
            <div className="text-xs font-semibold uppercase text-[#F0D08A]">Lịch sử file đã xuất (data/exports/)</div>
            <div className="mt-2 divide-y divide-[#231E2C] text-xs">
              {exportFiles.length === 0 ? (
                <div className="py-3 text-[#8E8473]">Chưa có file nào được xuất.</div>
              ) : (
                exportFiles.map((f) => (
                  <div key={f.filename} className="flex items-center justify-between py-2">
                    <span className="font-mono text-[#E8DEC9]">{f.filename}</span>
                    <div className="flex items-center gap-3">
                      <span className="text-[#9E9482]">{(f.file_size / (1024 * 1024)).toFixed(2)} MB</span>
                      <a href={f.download_url} className="text-[#F0D08A] hover:underline">Tải xuống</a>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
