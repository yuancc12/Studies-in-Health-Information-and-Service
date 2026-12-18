"use client";

import { Rocket, Send, Globe } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

export function ChatInput({
  value,
  onChange,
  onSubmit,
  busy,
  deepQuery,
  onDeepQueryChange,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  busy: boolean;
  deepQuery: boolean;
  onDeepQueryChange: (v: boolean) => void;
}) {
  return (
    <div className="space-y-3">
      <div>
        <div className="flex items-center gap-2 font-display text-lg font-bold text-foreground">
          {deepQuery ? "🔍" : "💬"}
          {deepQuery ? "深度查詢 — 開啟瀏覽器搜尋" : "AI 助手 — 輸入您的問題"}
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          {deepQuery
            ? "描述健康議題、照護資源、醫療政策或衛教內容，AI 代理團隊將為您搜尋並彙整專業報告。"
            : "直接用繁體中文輸入問題；需要查閱外部資料時勾選下方「深度查詢」。"}
        </p>
      </div>

      <div className="flex flex-col gap-3 md:flex-row md:items-end">
        <Textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={
            deepQuery
              ? "例如：查詢最新「長期照顧2.0」的服務申請流程與補助項目，並整理成給家屬的說明摘要"
              : "例如：75 歲糖尿病個案剛剛通報頭暈，應該立即建議什麼？"
          }
          disabled={busy}
          className="flex-1"
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
              e.preventDefault();
              if (!busy && value.trim()) onSubmit();
            }
          }}
        />
        <Button
          size="lg"
          disabled={busy || !value.trim()}
          onClick={onSubmit}
          className="h-[88px] w-full px-8 md:w-48"
        >
          {deepQuery ? (
            <>
              <Rocket className="h-4 w-4" />
              啟動研究
            </>
          ) : (
            <>
              <Send className="h-4 w-4" />
              送出問題
            </>
          )}
        </Button>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <label
          className={cn(
            "inline-flex cursor-pointer items-center gap-2 rounded-xl border bg-white px-3 py-1.5 text-xs transition-colors",
            deepQuery
              ? "border-navy-500 bg-navy-600/5 text-navy-700"
              : "border-border text-muted-foreground hover:text-foreground"
          )}
        >
          <input
            type="checkbox"
            className="h-3.5 w-3.5 accent-navy-600"
            checked={deepQuery}
            onChange={(e) => onDeepQueryChange(e.target.checked)}
            disabled={busy}
          />
          <Globe className="h-3.5 w-3.5" />
          <span className="font-semibold">深度查詢（開瀏覽器）</span>
        </label>
        <span className="text-[11px] text-muted-foreground">
          提示：Ctrl / ⌘ + Enter 快速送出
        </span>
      </div>
    </div>
  );
}
