import { AlertTriangle } from "lucide-react";

export function DisclaimerBanner() {
  return (
    <div className="flex items-start gap-3 rounded-xl border-l-4 border-gold-600 bg-gradient-to-r from-gold-100 to-gold-200 px-5 py-3 text-sm text-amber-900">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-gold-600" />
      <p className="leading-relaxed">
        <strong className="font-semibold text-amber-900">使用聲明</strong>
        　本系統為資訊彙整工具，提供之內容不構成醫療診斷、治療或處方建議。
        重要臨床決策請諮詢執業醫師。
      </p>
    </div>
  );
}
