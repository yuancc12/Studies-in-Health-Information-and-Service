"use client";

import { Send, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export function ChatInput({
  value,
  onChange,
  onSubmit,
  busy,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  busy: boolean;
}) {
  return (
    <div className="space-y-3">
      <div>
        <div className="flex items-center gap-2 font-display text-lg font-bold text-foreground">
          <Sparkles className="h-5 w-5 text-navy-600" />
          問 AI 助手
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          用繁體中文輸入您的問題。AI 會自行判斷能直接回答，或是需要上網搜尋權威資料；你不必手動選擇。
        </p>
      </div>

      <div className="flex flex-col gap-3 md:flex-row md:items-end">
        <Textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="例如：75 歲糖尿病個案剛剛通報頭暈，應該立即建議什麼？或：長照 2.0 補助最新申請流程是什麼？"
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
          <Send className="h-4 w-4" />
          {busy ? "AI 思考中…" : "詢問 AI"}
        </Button>
      </div>

      <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
        <span className="text-[11px] text-muted-foreground">
          提示：Ctrl / ⌘ + Enter 快速送出
        </span>
      </div>
    </div>
  );
}
