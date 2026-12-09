import { FolderOpen, Plus, Monitor, Moon, Radio, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { ThemePref } from "@/hooks/useTheme";
import { t } from "@/lib/strings";
import { cn } from "@/lib/utils";

export function Sidebar({
  files,
  selected,
  onSelect,
  onNew,
  creating,
  themePref,
  onCycleTheme,
}: {
  files: string[] | undefined;
  selected: string | null;
  onSelect: (p: string) => void;
  onNew: () => void;
  creating: boolean;
  themePref: ThemePref;
  onCycleTheme: () => void;
}) {
  return (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-line bg-surface">
      <div className="flex items-center gap-2.5 px-5 pt-5 pb-4">
        <div className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-accent text-accent-ink">
          <Radio size={17} strokeWidth={2.4} />
        </div>
        <div>
          <div className="text-[15px] leading-tight font-semibold tracking-tight">{t.appName}</div>
          <div className="text-xs leading-tight text-ink-2">{t.tagline}</div>
        </div>
      </div>

      <div className="px-3 pb-1">
        <Button
          variant={creating ? "primary" : "secondary"}
          className="w-full"
          onClick={onNew}
          aria-current={creating ? "page" : undefined}
        >
          <Plus size={16} />
          {t.newCampaign.button}
        </Button>
      </div>

      <div className="px-5 pt-3 pb-2 text-xs font-medium tracking-wide text-ink-3 uppercase">
        {t.campaigns}
      </div>
      <nav className="flex-1 overflow-auto px-3 pb-3" aria-label={t.campaigns}>
        {files === undefined ? null : files.length === 0 ? (
          <p className="px-2 py-3 text-[12.5px] leading-relaxed text-ink-2">{t.noCampaignsShort}</p>
        ) : (
          <ul className="space-y-0.5">
            {files.map((f) => {
              const parts = f.split("/");
              const name = parts.length > 1 ? (parts[parts.length - 2] ?? f) : f;
              const active = f === selected;
              return (
                <li key={f}>
                  <button
                    onClick={() => onSelect(f)}
                    aria-current={active ? "page" : undefined}
                    title={f}
                    className={cn(
                      "flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors",
                      active
                        ? "bg-accent-wash font-medium text-accent-text"
                        : "text-ink-2 hover:bg-surface-2 hover:text-ink",
                    )}
                  >
                    <FolderOpen size={16} className="shrink-0" />
                    <span className="truncate">{name}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </nav>

      <div className="flex items-center justify-between border-t border-line px-4 py-3">
        <span className="text-xs text-ink-3">v0.1 · local</span>
        <Button
          variant="ghost"
          size="sm"
          onClick={onCycleTheme}
          aria-label={`${t.theme.label}: ${t.theme[themePref]}`}
          title={t.theme.hint}
        >
          {themePref === "system" ? <Monitor size={16} /> : themePref === "light" ? <Sun size={16} /> : <Moon size={16} />}
          {t.theme[themePref]}
        </Button>
      </div>
    </aside>
  );
}
