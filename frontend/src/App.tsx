import React, { useEffect, useState } from 'react';
import { BookOpen, Compass, FileDiff, GitBranch, LayoutDashboard, ShieldCheck, Sparkles, Table2 } from 'lucide-react';
import { api } from './api/client';
import { AiAssistantStudio } from './components/AiAssistantStudio';
import { DashboardExtractor } from './components/DashboardExtractor';
import { DialogTreeWorkspace } from './components/DialogTreeWorkspace';
import { GlossaryBatchStudio } from './components/GlossaryBatchStudio';
import { ImportDiffExportHub } from './components/ImportDiffExportHub';
import { StoryMap2DExplorer } from './components/StoryMap2DExplorer';
import { StringTableWorkspace } from './components/StringTableWorkspace';
import type { ActiveTab, ProjectStatus } from './types/bg3';

export function App() {
  const [tab, setTab] = useState<ActiveTab>('dashboard');
  const [status, setStatus] = useState<ProjectStatus | null>(null);
  const [sessionTokens, setSessionTokens] = useState(0);
  const [jumpTarget, setJumpTarget] = useState<{ dialogUuid: string; nodeUuid?: string }>({ dialogUuid: '' });

  const refreshStatus = () => {
    api.getProjectStatus().then(setStatus).catch(() => {});
  };

  const refreshTokens = () => {
    api.aiGetTokens().then((tk) => setSessionTokens(tk.session.total_tokens || 0)).catch(() => {});
  };

  useEffect(() => {
    refreshStatus();
    refreshTokens();
  }, []);

  const openDialog = (dialogUuid: string, nodeUuid?: string) => {
    setJumpTarget({ dialogUuid, nodeUuid });
    setTab('dialogs');
  };

  const navItems: { id: ActiveTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'dashboard', label: 'Tổng quan', icon: LayoutDashboard },
    { id: 'dialogs', label: 'Cây Hội Thoại', icon: GitBranch },
    { id: 'map2d', label: 'Thế Giới 3D', icon: Compass },
    { id: 'strings', label: 'Bảng 233K Chuỗi', icon: Table2 },
    { id: 'glossary', label: 'Từ Điển & Sửa Lô', icon: BookOpen },
    { id: 'diff', label: 'Diff & Xuất', icon: FileDiff },
    { id: 'ai', label: 'Trợ Lý AI', icon: Sparkles },
  ];

  return (
    <div className="flex min-h-screen flex-col bg-[#0E0D11] text-[#F3EAD8]">
      <header className="sticky top-0 z-40 flex h-14 items-center justify-between border-b border-[#D4AF6A]/35 bg-[#131018]/95 px-4 backdrop-blur">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#D4AF6A] bg-gradient-to-br from-[#2B2238] to-[#15111B] font-display text-sm font-extrabold text-[#F0D08A]">
            BG3
          </div>
          <div className="hidden sm:block">
            <div className="font-display text-xs font-bold tracking-wider text-[#F0D08A]">VIỆT HÓA STUDIO</div>
            <div className="text-[10px] text-[#9E9482]">Cộng đồng dịch thuật tiếng Việt</div>
          </div>
        </div>

        <nav className="flex items-center gap-1 overflow-x-auto">
          {navItems.map((n) => {
            const Icon = n.icon;
            const active = tab === n.id;
            return (
              <button
                key={n.id}
                onClick={() => setTab(n.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? 'border border-[#D4AF6A]/70 bg-[#272034] text-[#FFE4A8] shadow'
                    : 'text-[#C2B7A3] hover:bg-[#1C1824] hover:text-[#F3EAD8]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {n.label}
              </button>
            );
          })}
        </nav>

        <div className="hidden lg:flex items-center gap-1.5">
          <button
            onClick={() => setTab('ai')}
            title="Thống kê Token AI phiên hiện tại — Nhấn để mở Trợ Lý AI"
            className="inline-flex items-center gap-1 rounded-full border border-purple-500/40 bg-purple-950/45 px-2.5 py-1 text-[10px] text-purple-200 hover:border-purple-300"
          >
            <Sparkles className="h-3 w-3 text-purple-300" /> {sessionTokens.toLocaleString('vi-VN')} tok
          </button>
          <div className="hidden xl:flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-950/40 px-2.5 py-1 text-[10px] text-emerald-300">
            <ShieldCheck className="h-3 w-3" /> Read-Only
          </div>
        </div>
      </header>

      <div className="flex-1">
        {tab === 'dashboard' && <DashboardExtractor status={status} onRefresh={refreshStatus} onNavigate={setTab} />}
        {tab === 'dialogs' && (
          <DialogTreeWorkspace
            initialDialogUuid={jumpTarget.dialogUuid}
            initialNodeUuid={jumpTarget.nodeUuid}
            onOpenAiSettings={() => setTab('ai')}
            onTokensChanged={refreshTokens}
          />
        )}
        {tab === 'map2d' && (
          <StoryMap2DExplorer
            onOpenDialog={openDialog}
            onOpenAiSettings={() => setTab('ai')}
            onTokensChanged={refreshTokens}
          />
        )}
        {tab === 'strings' && (
          <StringTableWorkspace
            onOpenDialog={openDialog}
            onOpenAiSettings={() => setTab('ai')}
            onTokensChanged={refreshTokens}
          />
        )}
        {tab === 'glossary' && <GlossaryBatchStudio />}
        {tab === 'diff' && <ImportDiffExportHub status={status} onRefresh={refreshStatus} />}
        {tab === 'ai' && <AiAssistantStudio onTokensChanged={refreshTokens} onOpenDialog={openDialog} />}
      </div>
    </div>
  );
}

export default App;
