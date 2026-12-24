"""
webapp/api/seed_demo.py

Demo data seed. Covers all 12 patients (P0001-P0004 + DEMO-001-008).

Idempotency rules (safe to re-run):
  - If patient_no already exists → skip INSERT, reuse patient_id
  - If patient already has risk scores → skip risk trajectory
  - If patient already has documents  → skip documents
  - If patient already has diagnoses  → skip diagnoses

Run from webapp/api/ with the browser-agent-test .venv:
  cd webapp\\api
  ..\\..\\browser-agent-test\\.venv\\Scripts\\python.exe seed_demo.py
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_LEGACY = (_HERE.parent.parent / "browser-agent-test").resolve()
if str(_LEGACY) not in sys.path:
    sys.path.insert(0, str(_LEGACY))

from dotenv import load_dotenv
load_dotenv(_HERE / ".env")
load_dotenv(_LEGACY / ".env", override=False)

from db import engine          # noqa: E402
from sqlalchemy import text
from risk_api import score as compute_risk  # noqa: E402

TODAY = date.today()


# ── patient catalogue ─────────────────────────────────────────────────────────
# trajectory  : list of (days_ago, feature_overrides)
# diagnoses   : list of ICD-10 entries {icd10_code, icd10_desc, dx_type, onset_date, resolved_date?}
PATIENTS: list[dict] = [
    # ── ORIGINAL PATIENTS (P0001-P0004) ───────────────────────────────────────
    {
        "patient_no": "P0001",
        "name": "王大明",
        "dob": "1958-03-15",
        "phone": "0912345678",
        "base": {
            "AGEY1X": 68, "SEX": 1, "OBTOTVY1": 9,
            "ERTOTY1": 1, "RXTOTY1": 16, "INSCOVY1": 1,
            "POVCATY1": 3, "RTHLTH1": 3, "TOTEXPY1": 8500,
            "N_CHRONIC": 2, "DIABDXY1": 1, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"ERTOTY1": 0, "RXTOTY1": 14, "TOTEXPY1": 6000}),
            (60, {"ERTOTY1": 1, "RXTOTY1": 15, "TOTEXPY1": 7000}),
            (30, {"ERTOTY1": 1, "RXTOTY1": 16, "TOTEXPY1": 8000}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-10 內科門診（糖尿病追蹤）",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-10-20\n"
                    "主訴：定期追蹤，血糖控制尚可，血壓偶爾偏高。\n"
                    "現病史：王先生，68 歲，2 型糖尿病合併高血壓，服藥順從性一般。\n"
                    "血壓：142/88 mmHg，空腹血糖：148 mg/dL，HbA1c：7.8%。\n"
                    "處置：調整 metformin 劑量至 1000 mg bid，加強飲食衛教。\n"
                    "追蹤：3 個月後回診，複查 HbA1c 及腎功能。"
                ),
            },
            {
                "title": "2026-11 血液報告",
                "doc_type": "lab_result",
                "content": (
                    "採檢日期：2026-11-15\n"
                    "HbA1c：7.8%（目標 <7.5%）H\n"
                    "空腹血糖：148 mg/dL H\n"
                    "eGFR：62 mL/min（CKD Stage 2，穩定）\n"
                    "LDL-C：112 mg/dL（建議加入 statin）\n"
                    "Na：139 mEq/L、K：4.2 mEq/L（正常）"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "E11", "icd10_desc": "第2型糖尿病",
             "dx_type": "active", "onset_date": "2015-03-01"},
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2010-06-15"},
        ],
    },
    {
        "patient_no": "P0002",
        "name": "林美玉",
        "dob": "1972-07-22",
        "phone": "0923456789",
        "base": {
            "AGEY1X": 54, "SEX": 2, "OBTOTVY1": 5,
            "ERTOTY1": 0, "RXTOTY1": 8, "INSCOVY1": 2,
            "POVCATY1": 4, "RTHLTH1": 2, "TOTEXPY1": 3000,
            "N_CHRONIC": 1, "DIABDXY1": 0, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"RXTOTY1": 7, "RTHLTH1": 2, "TOTEXPY1": 2500}),
            (60, {"RXTOTY1": 8, "TOTEXPY1": 2800}),
            (30, {"RXTOTY1": 8, "TOTEXPY1": 3000}),
            (0,  {}),
        ],
        "docs": [],
        "diagnoses": [
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2020-08-10"},
        ],
    },
    {
        "patient_no": "P0003",
        "name": "陳志成",
        "dob": "1965-11-08",
        "phone": "0934567890",
        "base": {
            "AGEY1X": 61, "SEX": 1, "OBTOTVY1": 7,
            "ERTOTY1": 1, "RXTOTY1": 12, "INSCOVY1": 1,
            "POVCATY1": 3, "RTHLTH1": 3, "TOTEXPY1": 5500,
            "N_CHRONIC": 2, "DIABDXY1": 1, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"ERTOTY1": 2, "RXTOTY1": 14, "RTHLTH1": 4, "TOTEXPY1": 7000}),
            (60, {"ERTOTY1": 1, "RXTOTY1": 13, "RTHLTH1": 3, "TOTEXPY1": 6000}),
            (30, {"ERTOTY1": 1, "RXTOTY1": 12, "TOTEXPY1": 5500}),
            (0,  {}),
        ],
        "docs": [],
        "diagnoses": [
            {"icd10_code": "E11", "icd10_desc": "第2型糖尿病",
             "dx_type": "active", "onset_date": "2016-05-20"},
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2014-11-30"},
        ],
    },
    {
        "patient_no": "P0004",
        "name": "孫X智",
        "dob": "2002-04-16",
        "phone": "0912312345",
        "base": {
            "AGEY1X": 24, "SEX": 1, "OBTOTVY1": 1,
            "ERTOTY1": 0, "RXTOTY1": 2, "INSCOVY1": 3,
            "POVCATY1": 5, "RTHLTH1": 1, "TOTEXPY1": 500,
            "N_CHRONIC": 1, "DIABDXY1": 0, "HIBPDXY1": 0,
            "ASTHDXY1": 1, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"RXTOTY1": 2, "TOTEXPY1": 450}),
            (60, {"RXTOTY1": 2, "TOTEXPY1": 480}),
            (30, {"RXTOTY1": 2, "TOTEXPY1": 500}),
            (0,  {}),
        ],
        "docs": [],
        "diagnoses": [
            {"icd10_code": "J45", "icd10_desc": "氣喘",
             "dx_type": "active", "onset_date": "2010-09-01"},
        ],
    },
    # ── HIGH RISK ─────────────────────────────────────────────────────────────
    {
        "patient_no": "DEMO-001",
        "name": "林美玲",
        "dob": "1952-03-15",
        "phone": "0912-345-678",
        "base": {
            "AGEY1X": 72, "SEX": 2, "OBTOTVY1": 15,
            "ERTOTY1": 4, "RXTOTY1": 22, "INSCOVY1": 1,
            "POVCATY1": 2, "RTHLTH1": 4, "TOTEXPY1": 18000,
            "N_CHRONIC": 4, "DIABDXY1": 1, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 1, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"ERTOTY1": 2, "RXTOTY1": 18, "TOTEXPY1": 12000}),
            (60, {"ERTOTY1": 3, "RXTOTY1": 20, "TOTEXPY1": 15000}),
            (30, {"ERTOTY1": 3, "RXTOTY1": 22, "TOTEXPY1": 17000}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-10 心臟科門診紀錄",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-10-15\n"
                    "主訴：胸悶、活動後喘、雙腳踝水腫 2 週。\n"
                    "現病史：林女士，72 歲，有 2 型糖尿病、高血壓及冠心病病史。\n"
                    "最近血糖控制不佳（HbA1c 8.2%），血壓 148/92 mmHg。\n"
                    "身體評估：BNP 480 pg/mL（↑），EF 42%，輕度二尖瓣逆流。\n"
                    "處置：調整 furosemide 劑量至 40 mg bid，新增 sacubitril/valsartan。\n"
                    "追蹤：4 週後回診，建議低鹽低糖飲食，每日記錄體重。"
                ),
            },
            {
                "title": "2026-11 出院摘要（急性心衰竭）",
                "doc_type": "discharge_summary",
                "content": (
                    "入院日期：2026-11-03\n"
                    "出院日期：2026-11-09\n"
                    "主要診斷：急性去代償性心臟衰竭（NYHA Class III）\n"
                    "次要診斷：2 型糖尿病、高血壓、冠心病\n"
                    "住院經過：\n"
                    "  - 入院時 BNP 1250 pg/mL，SpO₂ 88%（room air），需 O₂ 4 L/min。\n"
                    "  - 靜脈 furosemide 利尿治療，2 日後液體平衡改善。\n"
                    "  - 血糖以 insulin sliding scale 調控，HbA1c 送驗 8.2%。\n"
                    "出院用藥：furosemide 40 mg bid、sacubitril/valsartan 24/26 mg bid、\n"
                    "          metformin 500 mg bid、amlodipine 5 mg qd。\n"
                    "出院後注意：每日體重監測，若 3 日增加 >2 kg 請立即回診。\n"
                    "下次回診：2026-11-30 心臟科。"
                ),
            },
            {
                "title": "2026-12 血液生化報告",
                "doc_type": "lab_result",
                "content": (
                    "採檢日期：2026-12-10\n"
                    "HbA1c：8.2%（參考值 <7.0%）H\n"
                    "空腹血糖：162 mg/dL H\n"
                    "BNP：385 pg/mL H（前次 1250 pg/mL，趨勢下降中）\n"
                    "eGFR：54 mL/min/1.73m² CKD Stage 3a\n"
                    "Na：138 mEq/L、K：4.1 mEq/L、Cr：1.3 mg/dL\n"
                    "LDL-C：98 mg/dL（目標 <70 mg/dL，尚未達標）\n"
                    "備註：建議內分泌科會診調整胰島素。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "E11", "icd10_desc": "第2型糖尿病",
             "dx_type": "active", "onset_date": "2005-02-14"},
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2003-07-20"},
            {"icd10_code": "I25", "icd10_desc": "慢性缺血性心臟病",
             "dx_type": "active", "onset_date": "2018-11-05"},
            {"icd10_code": "N18", "icd10_desc": "慢性腎臟病（CKD）",
             "dx_type": "active", "onset_date": "2021-04-12"},
        ],
    },
    {
        "patient_no": "DEMO-002",
        "name": "陳建宏",
        "dob": "1958-07-22",
        "phone": "0923-456-789",
        "base": {
            "AGEY1X": 68, "SEX": 1, "OBTOTVY1": 10,
            "ERTOTY1": 2, "RXTOTY1": 18, "INSCOVY1": 1,
            "POVCATY1": 3, "RTHLTH1": 4, "TOTEXPY1": 12000,
            "N_CHRONIC": 3, "DIABDXY1": 0, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 1, "STRKDXY1": 1, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"ERTOTY1": 1, "RXTOTY1": 15, "RTHLTH1": 3, "TOTEXPY1": 8000}),
            (60, {"ERTOTY1": 1, "RXTOTY1": 16, "TOTEXPY1": 9000}),
            (30, {"ERTOTY1": 2, "RXTOTY1": 18, "TOTEXPY1": 11000}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-11 神經內科回診",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-11-20\n"
                    "主訴：左側輕度無力感，偶爾頭暈。\n"
                    "現病史：陳先生，68 歲，2024 年發生缺血性腦中風，高血壓及冠心病。\n"
                    "目前 aspirin 100 mg + clopidogrel 75 mg 雙抗治療。\n"
                    "血壓：156/94 mmHg（偏高），需調整 antihypertensive。\n"
                    "MRI：舊有左側基底核梗塞，無新增病灶。\n"
                    "處置：加入 perindopril 4 mg qd，衛教血壓自我監測。\n"
                    "追蹤：3 個月後神經內科追蹤 MRI。"
                ),
            },
            {
                "title": "2026-12 心臟科醫囑",
                "doc_type": "medical_order",
                "content": (
                    "日期：2026-12-05\n"
                    "診斷：慢性穩定性心絞痛、高血壓 Stage 2\n"
                    "醫囑：\n"
                    "  1. isosorbide mononitrate 30 mg qd（早餐後）\n"
                    "  2. perindopril 4 mg qd（新增）\n"
                    "  3. atorvastatin 40 mg qn（繼續）\n"
                    "  4. aspirin 100 mg qd + clopidogrel 75 mg qd（繼續）\n"
                    "注意：clopidogrel 至 2027-06，屆時由心臟科評估是否停藥。\n"
                    "運動：每日步行 30 分鐘，心跳勿超過 100 bpm。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2010-03-15"},
            {"icd10_code": "I25", "icd10_desc": "慢性缺血性心臟病",
             "dx_type": "active", "onset_date": "2019-06-28"},
            {"icd10_code": "I63", "icd10_desc": "腦梗塞",
             "dx_type": "history", "onset_date": "2024-08-10",
             "resolved_date": "2024-10-05"},
        ],
    },
    {
        "patient_no": "DEMO-003",
        "name": "張偉民",
        "dob": "1948-01-25",
        "phone": "0934-567-890",
        "base": {
            "AGEY1X": 78, "SEX": 1, "OBTOTVY1": 18,
            "ERTOTY1": 5, "RXTOTY1": 25, "INSCOVY1": 1,
            "POVCATY1": 2, "RTHLTH1": 5, "TOTEXPY1": 24000,
            "N_CHRONIC": 5, "DIABDXY1": 1, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 1, "STRKDXY1": 0, "EMPHDXY1": 1,
        },
        "trajectory": [
            (90, {"ERTOTY1": 4, "RXTOTY1": 23, "TOTEXPY1": 20000}),
            (60, {"ERTOTY1": 5, "RXTOTY1": 24, "TOTEXPY1": 22000}),
            (30, {"ERTOTY1": 5, "RXTOTY1": 25, "TOTEXPY1": 23000}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-10 老年科評估",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-10-08\n"
                    "主訴：喘、咳嗽加重、食慾不振、體重下降 3 kg / 2 個月。\n"
                    "現病史：張先生，78 歲，五重慢性病（DM、HTN、IHD、COPD、CKD Stage 3b）。\n"
                    "評估：ADL 部分依賴，MMSE 22/30（輕度認知退化）。\n"
                    "SpO₂：93%（room air），FEV1/FVC 0.58（COPD GOLD III）。\n"
                    "eGFR：38 mL/min（前次 42，持續下降）。\n"
                    "處置：轉介胸腔科調整 inhaler，安排腎臟科會診，社工評估居家照護需求。\n"
                    "家屬衛教：已討論預立醫療決定（ACP）相關事宜。"
                ),
            },
            {
                "title": "2026-11 出院摘要（社區型肺炎）",
                "doc_type": "discharge_summary",
                "content": (
                    "入院日期：2026-11-15\n"
                    "出院日期：2026-11-24\n"
                    "主要診斷：社區型肺炎（CAP）合併 COPD 急性惡化\n"
                    "次要診斷：DM、HTN、IHD、CKD Stage 3b\n"
                    "住院經過：\n"
                    "  - 入院時 WBC 14,800，CRP 128 mg/L，胸部 X 光右下葉浸潤。\n"
                    "  - 靜脈 ceftriaxone + azithromycin 7 日療程。\n"
                    "  - 氧氣需求最高達 6 L/min，住院第 5 日降為 2 日/min。\n"
                    "  - 腎功能惡化（eGFR 一度降至 29），補充水分後恢復至 36。\n"
                    "出院條件：SpO₂ >92%（room air），口服進食正常，發燒已退。\n"
                    "出院用藥調整：加入 tiotropium inhaler，停 NSAID。\n"
                    "下次回診：2026-12-01 胸腔科。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "E11", "icd10_desc": "第2型糖尿病",
             "dx_type": "active", "onset_date": "2002-01-20"},
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2000-08-15"},
            {"icd10_code": "I25", "icd10_desc": "慢性缺血性心臟病",
             "dx_type": "active", "onset_date": "2015-03-10"},
            {"icd10_code": "J43", "icd10_desc": "肺氣腫",
             "dx_type": "active", "onset_date": "2018-09-22"},
            {"icd10_code": "N18", "icd10_desc": "慢性腎臟病（CKD）",
             "dx_type": "active", "onset_date": "2020-05-14"},
        ],
    },
    # ── MEDIUM RISK ───────────────────────────────────────────────────────────
    {
        "patient_no": "DEMO-004",
        "name": "黃淑芬",
        "dob": "1968-11-08",
        "phone": "0945-678-901",
        "base": {
            "AGEY1X": 58, "SEX": 2, "OBTOTVY1": 8,
            "ERTOTY1": 1, "RXTOTY1": 12, "INSCOVY1": 1,
            "POVCATY1": 3, "RTHLTH1": 3, "TOTEXPY1": 6000,
            "N_CHRONIC": 2, "DIABDXY1": 0, "HIBPDXY1": 1,
            "ASTHDXY1": 1, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"ERTOTY1": 2, "RXTOTY1": 14, "RTHLTH1": 4, "TOTEXPY1": 7500}),
            (60, {"ERTOTY1": 1, "RXTOTY1": 13, "RTHLTH1": 3, "TOTEXPY1": 6500}),
            (30, {"ERTOTY1": 1, "RXTOTY1": 12, "TOTEXPY1": 6000}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-11 內科門診（高血壓追蹤）",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-11-28\n"
                    "主訴：血壓控制一般，氣喘用藥順從性改善。\n"
                    "現病史：黃女士，58 歲，高血壓（Stage 1-2）合併過敏性氣喘。\n"
                    "血壓：134/84 mmHg（前次 148/90 mmHg，有改善）。\n"
                    "峰值流速計：PEF 420 L/min（預測值 85%，良好）。\n"
                    "處置：維持 losartan 50 mg qd、fluticasone/salmeterol inhaler。\n"
                    "衛教：戒菸、規律有氧運動每週 150 分鐘。"
                ),
            },
            {
                "title": "2026-12 肺功能報告",
                "doc_type": "lab_result",
                "content": (
                    "採檢日期：2026-12-10\n"
                    "FVC：2.68 L（預測值 85%）\n"
                    "FEV1：2.12 L（預測值 82%）\n"
                    "FEV1/FVC：0.79（正常）\n"
                    "支氣管擴張試驗：FEV1 增加 15%（符合可逆性氣流阻塞）\n"
                    "結論：輕度過敏性氣喘，控制良好。建議維持現有吸入劑治療。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2015-04-18"},
            {"icd10_code": "J45", "icd10_desc": "氣喘",
             "dx_type": "active", "onset_date": "2008-10-05"},
        ],
    },
    {
        "patient_no": "DEMO-005",
        "name": "王志明",
        "dob": "1971-04-30",
        "phone": "0956-789-012",
        "base": {
            "AGEY1X": 55, "SEX": 1, "OBTOTVY1": 6,
            "ERTOTY1": 1, "RXTOTY1": 8, "INSCOVY1": 2,
            "POVCATY1": 4, "RTHLTH1": 3, "TOTEXPY1": 4500,
            "N_CHRONIC": 1, "DIABDXY1": 0, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"ERTOTY1": 0, "RXTOTY1": 6, "RTHLTH1": 2, "TOTEXPY1": 2500}),
            (60, {"ERTOTY1": 1, "RXTOTY1": 7, "RTHLTH1": 3, "TOTEXPY1": 3500}),
            (30, {"ERTOTY1": 0, "RXTOTY1": 8, "TOTEXPY1": 4000}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-12 家醫科門診",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-12-12\n"
                    "主訴：定期高血壓追蹤，無特殊不適。\n"
                    "現病史：王先生，55 歲，高血壓病史 5 年，服藥順從性良好。\n"
                    "血壓：128/82 mmHg，BMI 26.3。\n"
                    "血脂：LDL-C 118 mg/dL（尚未達標 <100 mg/dL）。\n"
                    "處置：維持 amlodipine 5 mg qd，建議增加有氧運動、減少高鈉飲食。\n"
                    "追蹤：半年後回診，複查血脂。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "active", "onset_date": "2019-07-22"},
        ],
    },
    {
        "patient_no": "DEMO-006",
        "name": "吳淑惠",
        "dob": "1965-06-17",
        "phone": "0967-890-123",
        "base": {
            "AGEY1X": 61, "SEX": 2, "OBTOTVY1": 10,
            "ERTOTY1": 0, "RXTOTY1": 14, "INSCOVY1": 1,
            "POVCATY1": 3, "RTHLTH1": 3, "TOTEXPY1": 5500,
            "N_CHRONIC": 2, "DIABDXY1": 1, "HIBPDXY1": 0,
            "ASTHDXY1": 0, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"RXTOTY1": 16, "RTHLTH1": 4, "TOTEXPY1": 7000}),
            (60, {"RXTOTY1": 15, "RTHLTH1": 3, "TOTEXPY1": 6000}),
            (30, {"RXTOTY1": 14, "TOTEXPY1": 5500}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-11 內分泌科（糖尿病追蹤）",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-11-25\n"
                    "主訴：血糖控制較前改善，無低血糖事件。\n"
                    "現病史：吳女士，61 歲，2 型糖尿病 8 年，現以 metformin + SGLT2i 控制。\n"
                    "HbA1c：7.4%（前次 8.1%，顯著改善）。\n"
                    "體重：62 kg（前次 65 kg，SGLT2i 效益顯現）。\n"
                    "eGFR：72 mL/min（穩定）。\n"
                    "處置：維持現有用藥，加強飲食衛教（低GI 飲食）。\n"
                    "追蹤：3 個月後回診，複查 HbA1c。"
                ),
            },
            {
                "title": "2026-12 血糖監測報告",
                "doc_type": "lab_result",
                "content": (
                    "採檢日期：2026-12-08\n"
                    "HbA1c：7.4%（前次 8.1%，改善）\n"
                    "空腹血糖：128 mg/dL（目標 <130 mg/dL）\n"
                    "eGFR：72 mL/min（穩定）\n"
                    "ALT：28 U/L、AST：24 U/L（正常）\n"
                    "尿蛋白/肌酸酐比值（UACR）：38 mg/g（早期微量蛋白尿）\n"
                    "備註：SGLT2i 對 UACR 有保護效果，建議繼續使用。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "E11", "icd10_desc": "第2型糖尿病",
             "dx_type": "active", "onset_date": "2016-03-25"},
            {"icd10_code": "E78", "icd10_desc": "高脂血症",
             "dx_type": "active", "onset_date": "2018-09-10"},
        ],
    },
    # ── LOW RISK ──────────────────────────────────────────────────────────────
    {
        "patient_no": "DEMO-007",
        "name": "李雅婷",
        "dob": "1984-09-14",
        "phone": "0978-901-234",
        "base": {
            "AGEY1X": 42, "SEX": 2, "OBTOTVY1": 3,
            "ERTOTY1": 0, "RXTOTY1": 4, "INSCOVY1": 2,
            "POVCATY1": 4, "RTHLTH1": 2, "TOTEXPY1": 1500,
            "N_CHRONIC": 1, "DIABDXY1": 0, "HIBPDXY1": 1,
            "ASTHDXY1": 0, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"RXTOTY1": 3, "RTHLTH1": 2, "TOTEXPY1": 1200}),
            (60, {"RXTOTY1": 4, "TOTEXPY1": 1400}),
            (30, {"RXTOTY1": 4, "TOTEXPY1": 1500}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-11 健康檢查報告",
                "doc_type": "lab_result",
                "content": (
                    "採檢日期：2026-11-10\n"
                    "血壓：128/80 mmHg（輕度偏高）\n"
                    "空腹血糖：96 mg/dL（正常）\n"
                    "LDL-C：132 mg/dL（輕度偏高，建議飲食控制）\n"
                    "BMI：23.8（正常範圍）\n"
                    "結論：輕度高血壓（Stage 1），建議生活型態改善 3 個月後複查。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "I10", "icd10_desc": "原發性高血壓",
             "dx_type": "suspected", "onset_date": "2026-11-10"},
        ],
    },
    {
        "patient_no": "DEMO-008",
        "name": "劉家豪",
        "dob": "1993-12-03",
        "phone": "0989-012-345",
        "base": {
            "AGEY1X": 33, "SEX": 1, "OBTOTVY1": 2,
            "ERTOTY1": 0, "RXTOTY1": 2, "INSCOVY1": 3,
            "POVCATY1": 5, "RTHLTH1": 1, "TOTEXPY1": 800,
            "N_CHRONIC": 1, "DIABDXY1": 0, "HIBPDXY1": 0,
            "ASTHDXY1": 1, "CHDDXY1": 0, "STRKDXY1": 0, "EMPHDXY1": 0,
        },
        "trajectory": [
            (90, {"RXTOTY1": 2, "TOTEXPY1": 700}),
            (60, {"RXTOTY1": 2, "TOTEXPY1": 750}),
            (30, {"RXTOTY1": 2, "TOTEXPY1": 800}),
            (0,  {}),
        ],
        "docs": [
            {
                "title": "2026-12 胸腔科回診（氣喘）",
                "doc_type": "clinical_note",
                "content": (
                    "日期：2026-12-05\n"
                    "主訴：氣喘症狀穩定，近 3 個月無急性發作。\n"
                    "現病史：劉先生，33 歲，輕度持續性氣喘，使用低劑量 ICS 控制良好。\n"
                    "ACT 評分：22/25（控制良好）。\n"
                    "峰值流速計：PEF 580 L/min（預測值 92%）。\n"
                    "處置：維持 budesonide/formoterol 160/4.5 μg bid，建議繼續規律用藥。\n"
                    "追蹤：半年後回診。"
                ),
            },
        ],
        "diagnoses": [
            {"icd10_code": "J45", "icd10_desc": "氣喘",
             "dx_type": "active", "onset_date": "2012-05-20"},
        ],
    },
]


def _merge(base: dict, overrides: dict) -> dict:
    return {**base, **overrides}


def seed() -> None:
    # ── snapshot of existing patient_no → patient_id ─────────────────────────
    with engine.connect() as conn:
        existing: dict[str, int] = {
            row[0]: row[1]
            for row in conn.execute(
                text("SELECT patient_no, patient_id FROM Patient")
            ).fetchall()
        }

    new_patients = 0
    for p in PATIENTS:
        # ── ensure patient row exists ────────────────────────────────────────
        if p["patient_no"] in existing:
            patient_id = existing[p["patient_no"]]
            print(f"  ~ {p['patient_no']} {p['name']} (id={patient_id})")
        else:
            with engine.begin() as conn:
                row = conn.execute(
                    text(
                        "INSERT INTO Patient (patient_no, name, dob, phone) "
                        "OUTPUT INSERTED.patient_id "
                        "VALUES (:pno, :nm, :dob, :ph)"
                    ),
                    {"pno": p["patient_no"], "nm": p["name"],
                     "dob": p["dob"], "ph": p["phone"]},
                ).fetchone()
            patient_id = row[0]
            print(f"  + {p['patient_no']} {p['name']} (id={patient_id}) — created")
            new_patients += 1

        # ── risk score history ───────────────────────────────────────────────
        with engine.connect() as conn:
            risk_count = conn.execute(
                text("SELECT COUNT(*) FROM PatientRiskScore WHERE patient_id = :pid"),
                {"pid": patient_id},
            ).scalar()

        if risk_count == 0:
            for days_ago, overrides in p["trajectory"]:
                vals = _merge(p["base"], overrides)
                result = compute_risk(vals, sensitivity=0.80)
                ts = (TODAY - timedelta(days=days_ago)).strftime("%Y-%m-%d 09:00:00")
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO PatientRiskScore "
                            "(patient_id, risk_score, tier, sensitivity, "
                            " feature_values, drivers, created_at) "
                            "VALUES (:pid, :rs, :tier, :sens, :fv, :dr, :ts)"
                        ),
                        {
                            "pid": patient_id,
                            "rs": result["risk"],
                            "tier": result["tier"],
                            "sens": 0.80,
                            "fv": json.dumps(vals),
                            "dr": json.dumps(result["drivers"]),
                            "ts": ts,
                        },
                    )
            print(f"      risk:  added {len(p['trajectory'])} entries")
        else:
            print(f"      risk:  skip ({risk_count} exist)")

        # ── documents ────────────────────────────────────────────────────────
        if p.get("docs"):
            with engine.connect() as conn:
                doc_count = conn.execute(
                    text("SELECT COUNT(*) FROM PatientDocument WHERE patient_id = :pid"),
                    {"pid": patient_id},
                ).scalar()

            if doc_count == 0:
                for doc in p["docs"]:
                    with engine.begin() as conn:
                        conn.execute(
                            text(
                                "INSERT INTO PatientDocument "
                                "(patient_id, title, doc_type, content) "
                                "VALUES (:pid, :title, :dtype, :content)"
                            ),
                            {
                                "pid": patient_id,
                                "title": doc["title"],
                                "dtype": doc["doc_type"],
                                "content": doc["content"],
                            },
                        )
                print(f"      docs:  added {len(p['docs'])} entries")
            else:
                print(f"      docs:  skip ({doc_count} exist)")

        # ── ICD-10 diagnoses ─────────────────────────────────────────────────
        if p.get("diagnoses"):
            with engine.connect() as conn:
                dx_count = conn.execute(
                    text("SELECT COUNT(*) FROM PatientDiagnosis WHERE patient_id = :pid"),
                    {"pid": patient_id},
                ).scalar()

            if dx_count == 0:
                for dx in p["diagnoses"]:
                    with engine.begin() as conn:
                        conn.execute(
                            text(
                                "INSERT INTO PatientDiagnosis "
                                "(patient_id, icd10_code, icd10_desc, dx_type, "
                                " onset_date, resolved_date) "
                                "VALUES (:pid, :code, :desc, :dtype, :onset, :resolved)"
                            ),
                            {
                                "pid": patient_id,
                                "code": dx["icd10_code"],
                                "desc": dx["icd10_desc"],
                                "dtype": dx.get("dx_type", "active"),
                                "onset": dx.get("onset_date"),
                                "resolved": dx.get("resolved_date"),
                            },
                        )
                print(f"      dx:    added {len(p['diagnoses'])} diagnoses")
            else:
                print(f"      dx:    skip ({dx_count} exist)")

    print(f"\nDone. {new_patients} new, {len(PATIENTS) - new_patients} already existed.")


if __name__ == "__main__":
    print("Seeding demo patients…")
    seed()
