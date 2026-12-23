"use client";

import { useState } from "react";
import { AlertCircle, Info, Stethoscope, User } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { computeRisk, type ScoreResponse } from "@/lib/api";

// ─── Types ───────────────────────────────────────────────────────────────────

interface Feature {
  name: string;
  label: string;
  median: number;
  coef_per_sd: number;
}

interface Threshold {
  target_sensitivity: number;
  cutoff: number;
  ppv: number;
  flagged_share: number;
  missed: number;
}

interface ModelCard {
  features: Feature[];
  thresholds: Threshold[];
  limitations: string[];
  event_rate: number;
  data_source: string;
  n_total: number;
  cv_auc_mean: number;
  holdout_auc: number;
}

type ViewMode = "clinician" | "patient";

// ─── Constants ───────────────────────────────────────────────────────────────

const CHRONIC_KEYS = [
  "DIABDXY1",
  "HIBPDXY1",
  "ASTHDXY1",
  "CHDDXY1",
  "STRKDXY1",
  "EMPHDXY1",
] as const;

const SEX_OPTIONS = [
  { v: 1, l: "男 (Male)" },
  { v: 2, l: "女 (Female)" },
];

const INSCO_OPTIONS = [
  { v: 1, l: "私人保險 (Any private)" },
  { v: 2, l: "公共保險 (Public only)" },
  { v: 3, l: "無保險 (Uninsured)" },
];

const POVCAT_OPTIONS = [
  { v: 1, l: "貧窮 (≤100% FPL)" },
  { v: 2, l: "接近貧窮 (100–125%)" },
  { v: 3, l: "低收入 (125–200%)" },
  { v: 4, l: "中等收入 (200–400%)" },
  { v: 5, l: "高收入 (>400%)" },
];

const RTHLTH_OPTIONS = [
  { v: 1, l: "極佳 (Excellent)" },
  { v: 2, l: "很好 (Very good)" },
  { v: 3, l: "良好 (Good)" },
  { v: 4, l: "尚可 (Fair)" },
  { v: 5, l: "差 (Poor)" },
];

const SENSITIVITY_OPTIONS = [
  { v: 0.9, l: "90% 敏感度 — 廣網篩查" },
  { v: 0.8, l: "80% 敏感度（預設）" },
  { v: 0.7, l: "70% 敏感度" },
  { v: 0.5, l: "50% 敏感度 — 高精確率" },
];

const CHRONIC_LABELS: Record<string, string> = {
  DIABDXY1: "糖尿病",
  HIBPDXY1: "高血壓",
  ASTHDXY1: "氣喘",
  CHDDXY1: "冠心病",
  STRKDXY1: "中風",
  EMPHDXY1: "肺氣腫",
};

const TIER_LABEL_CLINICAL: Record<string, string> = {
  high: "高風險",
  medium: "中風險",
  low: "低風險",
};
const TIER_LABEL_PATIENT: Record<string, string> = {
  high: "較高",
  medium: "中等",
  low: "較低",
};
const TIER_BG: Record<string, string> = {
  high: "bg-red-50 border-red-200 text-red-800",
  medium: "bg-amber-50 border-amber-200 text-amber-800",
  low: "bg-emerald-50 border-emerald-200 text-emerald-800",
};
const TIER_BADGE: Record<string, "default" | "secondary"> = {
  high: "default",
  medium: "secondary",
  low: "secondary",
};

// ─── Patient-facing prompts ───────────────────────────────────────────────────

function getPatientPrompts(
  drivers: ScoreResponse["drivers"],
  vals: Record<string, number>,
): string[] {
  const prompts: string[] = [];
  for (const d of drivers.slice(0, 6)) {
    if (d.contribution <= 0) continue;
    switch (d.feature) {
      case "ERTOTY1":
        if (vals.ERTOTY1 > 0)
          prompts.push(
            "您去年曾使用急診。建議與主治醫師建立更密切的定期隨訪計畫，以減少緊急就醫的需求。",
          );
        break;
      case "AGEY1X":
        prompts.push(
          "年齡是住院風險的重要因素。請定期回診，維持活躍的生活方式，並注意居家安全與跌倒預防。",
        );
        break;
      case "TOTEXPY1":
        prompts.push(
          "您的醫療需求相對較高。積極參與疾病管理計畫，可能有助於降低醫療負擔並改善健康結果。",
        );
        break;
      case "RXTOTY1":
        prompts.push(
          "您目前服用多種藥物。請定期與醫師確認藥物清單，留意藥物交互作用及副作用。",
        );
        break;
      case "OBTOTVY1":
        prompts.push(
          "保持規律的門診追蹤是預防住院的關鍵。請勿自行中斷回診安排，如有疑問請提前與照護團隊聯繫。",
        );
        break;
      case "HIBPDXY1":
        if (vals.HIBPDXY1)
          prompts.push(
            "高血壓控制對預防心血管事件及住院非常重要。請定期量血壓，並按時服藥。",
          );
        break;
      case "DIABDXY1":
        if (vals.DIABDXY1)
          prompts.push(
            "糖尿病管理是重要的健康指標。定期監測血糖、維持健康飲食，並按時回診追蹤腎功能與眼底。",
          );
        break;
      case "ASTHDXY1":
        if (vals.ASTHDXY1)
          prompts.push(
            "氣喘控制可顯著減少急性發作。請攜帶急救吸入器，辨識並盡量避免誘發因素。",
          );
        break;
      case "CHDDXY1":
        if (vals.CHDDXY1)
          prompts.push(
            "冠心病患者需特別注意心臟症狀。如出現胸痛或呼吸困難，請立即就醫。",
          );
        break;
      case "STRKDXY1":
        if (vals.STRKDXY1)
          prompts.push(
            "預防中風再發非常重要。請定期追蹤神經科或心臟科，並按時服用醫師開立的抗血栓藥物。",
          );
        break;
      case "EMPHDXY1":
        if (vals.EMPHDXY1)
          prompts.push(
            "肺氣腫患者應盡量避免呼吸道感染，定期施打流感疫苗，並追蹤肺功能評估。",
          );
        break;
      case "RTHLTH1":
        if (vals.RTHLTH1 >= 4)
          prompts.push(
            "您認為自身健康狀況欠佳。如持續感覺不適，請盡早與醫師討論，並考慮整合性照護計畫。",
          );
        break;
      case "N_CHRONIC":
        prompts.push(
          "多重慢性病需要整合照護。建議與您的照護團隊討論全面的健康管理計畫。",
        );
        break;
    }
  }
  if (prompts.length === 0) {
    prompts.push("請繼續保持定期回診，維持健康的生活習慣，並與照護團隊保持密切聯繫。");
  }
  return prompts.slice(0, 4);
}

// ─── Sub-components ──────────────────────────────────────────────────────────

function Limitations({ items, source }: { items: string[]; source: string }) {
  return (
    <div className="rounded-lg border border-blue-100 bg-blue-50 p-4 text-sm text-blue-800">
      <div className="mb-2 flex items-center gap-1.5 font-semibold">
        <Info className="h-4 w-4 shrink-0" />
        模型限制與聲明
      </div>
      <ul className="ml-5 list-disc space-y-1 text-blue-700">
        {items.map((l, i) => (
          <li key={i}>{l}</li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-blue-600">資料來源：{source}</p>
    </div>
  );
}

function ClinicianResult({
  result,
  mc,
}: {
  result: ScoreResponse;
  mc: ModelCard;
}) {
  const multiplier = (result.risk / mc.event_rate).toFixed(1);
  const threshold = mc.thresholds.find(
    (t) => Math.abs(t.target_sensitivity - result.target_sensitivity) < 0.001,
  );

  return (
    <div className="space-y-4">
      {/* Risk score headline */}
      <div
        className={`flex flex-wrap items-center gap-4 rounded-xl border p-5 ${TIER_BG[result.tier]}`}
      >
        <div className="text-5xl font-extrabold tabular-nums">
          {(result.risk * 100).toFixed(1)}%
        </div>
        <div className="flex flex-col gap-1">
          <span className="text-lg font-bold">{TIER_LABEL_CLINICAL[result.tier]}</span>
          <span className="text-sm opacity-80">
            基礎率的 {multiplier} 倍（隊列基礎率：
            {(mc.event_rate * 100).toFixed(1)}%）
          </span>
        </div>
      </div>

      {/* Threshold performance */}
      {threshold && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-muted-foreground">
              閾值績效（目標敏感度 {(result.target_sensitivity * 100).toFixed(0)}%）
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Metric
                label="截斷值"
                value={(result.threshold_used * 100).toFixed(1) + "%"}
              />
              <Metric
                label="陽性預測值 (PPV)"
                value={(result.expected_ppv_at_threshold * 100).toFixed(1) + "%"}
              />
              <Metric
                label="標記比例"
                value={(threshold.flagged_share * 100).toFixed(1) + "%"}
              />
              <Metric
                label="漏網病例（估計）"
                value={threshold.missed.toString()}
              />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Drivers */}
      {result.drivers.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-muted-foreground">
              貢獻因子（前 {result.drivers.length} 名）
            </CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                  <th className="px-4 py-2">特徵</th>
                  <th className="px-4 py-2 text-right">貢獻值</th>
                  <th className="px-4 py-2 text-right">方向</th>
                </tr>
              </thead>
              <tbody>
                {result.drivers.map((d) => (
                  <tr key={d.feature} className="border-b last:border-0">
                    <td className="px-4 py-2 font-medium">{d.label}</td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {d.contribution.toFixed(3)}
                    </td>
                    <td className="px-4 py-2 text-right">
                      <span
                        className={
                          d.contribution > 0
                            ? "text-red-600 font-semibold"
                            : "text-emerald-600 font-semibold"
                        }
                      >
                        {d.contribution > 0 ? "▲ 升高" : "▼ 降低"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      <Limitations items={mc.limitations} source={mc.data_source} />
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border bg-background p-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-lg font-bold tabular-nums">{value}</div>
    </div>
  );
}

function PatientResult({
  result,
  mc,
  vals,
}: {
  result: ScoreResponse;
  mc: ModelCard;
  vals: Record<string, number>;
}) {
  const prompts = getPatientPrompts(result.drivers, vals);

  return (
    <div className="space-y-4">
      {/* Disclaimer */}
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
        <strong>重要聲明：</strong>
        此工具為統計輔助參考，依據美國 MEPS 人口調查資料建立，不能取代您的醫師或照護團隊的臨床判斷。如有任何健康疑慮，請直接諮詢您的照護提供者。
      </div>

      {/* Tier display — no probability shown */}
      <div
        className={`flex flex-col items-center gap-2 rounded-xl border p-8 text-center ${TIER_BG[result.tier]}`}
      >
        <span className="text-sm font-semibold uppercase tracking-wider opacity-70">
          12 個月住院風險分層
        </span>
        <span className="text-5xl font-extrabold">
          {TIER_LABEL_PATIENT[result.tier]}
        </span>
        <span className="text-sm opacity-70">
          相較於相似慢性病患者群體
        </span>
      </div>

      {/* Care coordination prompts */}
      {prompts.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold text-muted-foreground">
              與您的照護團隊討論
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {prompts.map((p, i) => (
                <li key={i} className="flex gap-2 text-sm">
                  <span className="mt-0.5 shrink-0 text-navy-500">•</span>
                  <span>{p}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Limitations items={mc.limitations} source={mc.data_source} />
    </div>
  );
}

// ─── Main component ───────────────────────────────────────────────────────────

export function RiskClient({
  modelCard,
}: {
  modelCard: Record<string, unknown> | null;
}) {
  const mc = modelCard as ModelCard | null;

  const [num, setNum] = useState<Record<string, string>>({
    AGEY1X: "",
    OBTOTVY1: "",
    ERTOTY1: "0",
    RXTOTY1: "",
    TOTEXPY1: "",
  });
  const [sel, setSel] = useState<Record<string, number>>({
    SEX: 2,
    INSCOVY1: 1,
    POVCATY1: 4,
    RTHLTH1: 3,
  });
  const [chronic, setChronic] = useState<Record<string, number>>({
    DIABDXY1: 0,
    HIBPDXY1: 1,
    ASTHDXY1: 0,
    CHDDXY1: 0,
    STRKDXY1: 0,
    EMPHDXY1: 0,
  });
  const [sensitivity, setSensitivity] = useState(0.8);
  const [viewMode, setViewMode] = useState<ViewMode>("clinician");
  const [result, setResult] = useState<ScoreResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!mc) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-muted-foreground">
          <AlertCircle className="mx-auto mb-3 h-8 w-8 text-amber-500" />
          <p>
            風險模型未載入。請確認{" "}
            <code>train_and_export.py</code> 已執行並產生{" "}
            <code>model/</code> 資料夾。
          </p>
        </CardContent>
      </Card>
    );
  }

  function buildValues(): Record<string, number> {
    const featureMedian = (name: string) =>
      mc!.features.find((f) => f.name === name)?.median ?? 0;

    const vals: Record<string, number> = { ...sel, ...chronic };
    for (const [k, v] of Object.entries(num)) {
      vals[k] = v === "" ? featureMedian(k) : Number(v);
    }
    vals["N_CHRONIC"] = CHRONIC_KEYS.reduce(
      (s, k) => s + (chronic[k] ?? 0),
      0,
    );
    return vals;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const vals = buildValues();
      const r = await computeRisk(vals, sensitivity);
      setResult(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "計算失敗，請稍後再試");
    } finally {
      setLoading(false);
    }
  }

  function handleReset() {
    setNum({ AGEY1X: "", OBTOTVY1: "", ERTOTY1: "0", RXTOTY1: "", TOTEXPY1: "" });
    setSel({ SEX: 2, INSCOVY1: 1, POVCATY1: 4, RTHLTH1: 3 });
    setChronic({ DIABDXY1: 0, HIBPDXY1: 1, ASTHDXY1: 0, CHDDXY1: 0, STRKDXY1: 0, EMPHDXY1: 0 });
    setSensitivity(0.8);
    setResult(null);
    setError(null);
  }

  const computedVals = buildValues();

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_420px]">
      {/* ── Form ── */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">患者資料輸入</CardTitle>
          <p className="text-xs text-muted-foreground">
            未填欄位將使用訓練集中位數（MEPS Panel 27 慢性病成人）
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-5">
            {/* Basic info */}
            <Section title="基本資訊">
              <Field label="年齡">
                <input
                  type="number"
                  min={18}
                  max={95}
                  placeholder={`中位數 ${mc.features.find((f) => f.name === "AGEY1X")?.median ?? 61}`}
                  value={num.AGEY1X}
                  onChange={(e) =>
                    setNum((p) => ({ ...p, AGEY1X: e.target.value }))
                  }
                  className="input-base"
                />
              </Field>
              <Field label="性別">
                <SelectInput
                  value={sel.SEX}
                  options={SEX_OPTIONS}
                  onChange={(v) => setSel((p) => ({ ...p, SEX: v }))}
                />
              </Field>
              <Field label="自評健康狀況">
                <SelectInput
                  value={sel.RTHLTH1}
                  options={RTHLTH_OPTIONS}
                  onChange={(v) => setSel((p) => ({ ...p, RTHLTH1: v }))}
                />
              </Field>
            </Section>

            {/* Utilization */}
            <Section title="就醫紀錄（過去 12 個月）">
              <Field label="門診次數">
                <input
                  type="number"
                  min={0}
                  max={99}
                  placeholder={`中位數 ${mc.features.find((f) => f.name === "OBTOTVY1")?.median ?? 5}`}
                  value={num.OBTOTVY1}
                  onChange={(e) =>
                    setNum((p) => ({ ...p, OBTOTVY1: e.target.value }))
                  }
                  className="input-base"
                />
              </Field>
              <Field label="急診次數">
                <input
                  type="number"
                  min={0}
                  max={20}
                  value={num.ERTOTY1}
                  onChange={(e) =>
                    setNum((p) => ({ ...p, ERTOTY1: e.target.value }))
                  }
                  className="input-base"
                />
              </Field>
              <Field label="處方藥數量">
                <input
                  type="number"
                  min={0}
                  max={200}
                  placeholder={`中位數 ${mc.features.find((f) => f.name === "RXTOTY1")?.median ?? 12}`}
                  value={num.RXTOTY1}
                  onChange={(e) =>
                    setNum((p) => ({ ...p, RXTOTY1: e.target.value }))
                  }
                  className="input-base"
                />
              </Field>
              <Field label="醫療總支出（美元）">
                <input
                  type="number"
                  min={0}
                  placeholder={`中位數 ${mc.features.find((f) => f.name === "TOTEXPY1")?.median ?? 4138}`}
                  value={num.TOTEXPY1}
                  onChange={(e) =>
                    setNum((p) => ({ ...p, TOTEXPY1: e.target.value }))
                  }
                  className="input-base"
                />
              </Field>
            </Section>

            {/* Insurance & income */}
            <Section title="保險與收入">
              <Field label="保險類型">
                <SelectInput
                  value={sel.INSCOVY1}
                  options={INSCO_OPTIONS}
                  onChange={(v) => setSel((p) => ({ ...p, INSCOVY1: v }))}
                />
              </Field>
              <Field label="收入分類（聯邦貧窮線）">
                <SelectInput
                  value={sel.POVCATY1}
                  options={POVCAT_OPTIONS}
                  onChange={(v) => setSel((p) => ({ ...p, POVCATY1: v }))}
                />
              </Field>
            </Section>

            {/* Chronic diagnoses */}
            <Section title={`慢性病診斷（已選 ${computedVals.N_CHRONIC} 項）`}>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {CHRONIC_KEYS.map((k) => (
                  <label
                    key={k}
                    className="flex cursor-pointer items-center gap-2 rounded-lg border p-2.5 text-sm transition-colors hover:bg-muted/40 has-[:checked]:border-navy-400 has-[:checked]:bg-navy-50"
                  >
                    <input
                      type="checkbox"
                      checked={chronic[k] === 1}
                      onChange={(e) =>
                        setChronic((p) => ({
                          ...p,
                          [k]: e.target.checked ? 1 : 0,
                        }))
                      }
                      className="h-4 w-4 rounded border-gray-300 accent-navy-600"
                    />
                    <span>{CHRONIC_LABELS[k]}</span>
                  </label>
                ))}
              </div>
            </Section>

            {/* Sensitivity */}
            <Section title="分析設定">
              <Field label="目標敏感度">
                <SelectInput
                  value={sensitivity}
                  options={SENSITIVITY_OPTIONS.map((o) => ({
                    v: o.v,
                    l: o.l,
                  }))}
                  onChange={(v) => setSensitivity(v)}
                />
              </Field>
            </Section>

            <div className="flex gap-3 pt-1">
              <Button type="submit" disabled={loading} className="flex-1">
                {loading ? "計算中…" : "計算風險"}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={handleReset}
                disabled={loading}
              >
                重設
              </Button>
            </div>

            {error && (
              <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                <AlertCircle className="h-4 w-4 shrink-0" />
                {error}
              </div>
            )}
          </form>
        </CardContent>
      </Card>

      {/* ── Results ── */}
      <div className="space-y-4">
        {/* Model metadata */}
        <Card>
          <CardContent className="pt-4">
            <div className="grid grid-cols-2 gap-3 text-xs text-muted-foreground sm:grid-cols-3">
              <div>
                <div className="font-semibold text-foreground">AUC（訓練集 CV）</div>
                <div>{(mc.cv_auc_mean * 100).toFixed(1)}%</div>
              </div>
              <div>
                <div className="font-semibold text-foreground">AUC（保留測試集）</div>
                <div>{(mc.holdout_auc * 100).toFixed(1)}%</div>
              </div>
              <div>
                <div className="font-semibold text-foreground">基礎住院率</div>
                <div>{(mc.event_rate * 100).toFixed(1)}%</div>
              </div>
            </div>
          </CardContent>
        </Card>

        {result ? (
          <>
            {/* View mode toggle */}
            <div className="flex gap-1 rounded-xl border bg-muted p-1">
              <ViewBtn
                active={viewMode === "clinician"}
                icon={<Stethoscope className="h-3.5 w-3.5" />}
                label="照護人員檢視"
                onClick={() => setViewMode("clinician")}
              />
              <ViewBtn
                active={viewMode === "patient"}
                icon={<User className="h-3.5 w-3.5" />}
                label="患者檢視"
                onClick={() => setViewMode("patient")}
              />
            </div>

            {viewMode === "clinician" ? (
              <ClinicianResult result={result} mc={mc} />
            ) : (
              <PatientResult result={result} mc={mc} vals={computedVals} />
            )}
          </>
        ) : (
          <Card>
            <CardContent className="py-16 text-center text-sm text-muted-foreground">
              填寫左側表單並點擊「計算風險」以查看結果
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-3">
      <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
        {title}
      </div>
      {children}
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-xs font-medium text-foreground">{label}</label>
      {children}
    </div>
  );
}

function SelectInput({
  value,
  options,
  onChange,
}: {
  value: number;
  options: { v: number; l: string }[];
  onChange: (v: number) => void;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      className="input-base"
    >
      {options.map((o) => (
        <option key={o.v} value={o.v}>
          {o.l}
        </option>
      ))}
    </select>
  );
}

function ViewBtn({
  active,
  icon,
  label,
  onClick,
}: {
  active: boolean;
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-colors ${
        active
          ? "bg-background shadow-sm text-foreground"
          : "text-muted-foreground hover:text-foreground"
      }`}
    >
      {icon}
      {label}
    </button>
  );
}
