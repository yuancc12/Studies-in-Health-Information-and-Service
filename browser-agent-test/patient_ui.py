"""Streamlit 病患管理頁面。

Called from app.py when user picks "👤 病患管理" in sidebar nav.
"""
from __future__ import annotations

from datetime import date, datetime

import streamlit as st
from sqlalchemy import or_

from db import LineBinding, Patient, audit, session_scope


# ─── CSS (sidebar-dark-theme friendly patient cards) ──────────────────────
PATIENT_CSS = """
<style>
.patient-row {
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 10px;
    display: flex; align-items: center; gap: 16px;
    transition: background .15s;
}
.patient-row:hover { background: rgba(255,255,255,0.06); }
.patient-row.inactive { opacity: .55; }
.pr-no {
    font-family: ui-monospace, "Cascadia Mono", Consolas, monospace;
    font-size: 14px; color: #93c5fd; min-width: 70px;
}
.pr-name { font-weight: 600; min-width: 90px; }
.pr-meta { color: #94a3b8; font-size: 13px; }
.pr-badge {
    margin-left: auto;
    padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
}
.pr-badge.active   { background: rgba(74,222,128,.15); color: #4ade80; }
.pr-badge.inactive { background: rgba(248,113,113,.15); color: #f87171; }

.patient-metric {
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    border: 1px solid rgba(255,255,255,.08);
    border-radius: 12px;
    padding: 16px 20px;
}
.patient-metric .v { font-size: 28px; font-weight: 700; color: #f8fafc; }
.patient-metric .l { font-size: 12px; color: #94a3b8; text-transform: uppercase; letter-spacing: .08em; }
</style>
"""


def _validate_patient_no(no: str) -> tuple[bool, str]:
    no = no.strip()
    if not no:
        return False, "病號不可空白"
    if len(no) > 50:
        return False, "病號最長 50 字"
    return True, ""


def _render_metrics(total: int, active: int) -> None:
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            f'<div class="patient-metric"><div class="v">{total}</div>'
            f'<div class="l">總病患</div></div>',
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f'<div class="patient-metric"><div class="v">{active}</div>'
            f'<div class="l">啟用中</div></div>',
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f'<div class="patient-metric"><div class="v">{total - active}</div>'
            f'<div class="l">已停用</div></div>',
            unsafe_allow_html=True,
        )


def _render_add_form() -> None:
    with st.form("add_patient_form", clear_on_submit=True):
        st.markdown("#### 新增病患")
        c1, c2 = st.columns(2)
        with c1:
            patient_no = st.text_input("病號 *", placeholder="P0004")
            name = st.text_input("姓名 *", placeholder="陳小芳")
            dob = st.date_input(
                "生日",
                value=None,
                min_value=date(1900, 1, 1),
                max_value=date.today(),
                format="YYYY-MM-DD",
            )
        with c2:
            id_last4 = st.text_input(
                "身分證後 4 碼", placeholder="9527", max_chars=4,
                help="綁定 LINE 時用來驗證身分",
            )
            phone = st.text_input("聯絡電話", placeholder="0912345678", max_chars=20)
        submitted = st.form_submit_button("💾 建立", width="stretch")

        if not submitted:
            return

        ok, err = _validate_patient_no(patient_no)
        if not ok:
            st.error(err)
            return
        if not name.strip():
            st.error("姓名不可空白")
            return
        if id_last4 and (not id_last4.isdigit() or len(id_last4) != 4):
            st.error("身分證後 4 碼必須是 4 位數字")
            return

        try:
            with session_scope() as s:
                exists = s.query(Patient).filter(Patient.patient_no == patient_no.strip()).first()
                if exists:
                    st.error(f"病號 {patient_no} 已存在（#{exists.patient_id} {exists.name}）")
                    return
                p = Patient(
                    patient_no=patient_no.strip(),
                    name=name.strip(),
                    dob=dob if dob else None,
                    id_last4=id_last4.strip() or None,
                    phone=phone.strip() or None,
                )
                s.add(p)
                s.flush()
                new_id = p.patient_id
            audit("patient_create", patient_id=new_id, actor="ui",
                  payload=f"{{'patient_no':'{patient_no.strip()}','name':'{name.strip()}'}}")
            st.success(f"✅ 已建立病患 #{new_id} {name}（{patient_no}）")
            st.rerun()
        except Exception as e:
            st.error(f"資料庫錯誤：{type(e).__name__}: {e}")


def _render_edit_expander(p: Patient, binding: LineBinding | None = None) -> None:
    label_active = "🟢" if p.is_active else "🔴"
    line_badge = "🔗" if binding else "⚪"
    header = f"{label_active} {line_badge} #{p.patient_id} · {p.patient_no} · {p.name}"
    with st.expander(header, expanded=False):
        if binding:
            masked = binding.line_user_id[:7] + "…" + binding.line_user_id[-4:]
            bound_at = binding.bound_at.strftime("%Y-%m-%d %H:%M") if binding.bound_at else "-"
            st.info(
                f"🔗 **LINE 已綁定**  \n"
                f"LINE ID: `{masked}`  \n"
                f"暱稱: {binding.display_name or '-'}  \n"
                f"綁定時間: {bound_at}"
            )
            if st.button("🔓 解除綁定", key=f"unbind_{p.patient_id}"):
                try:
                    with session_scope() as s:
                        b = s.query(LineBinding).filter(
                            LineBinding.binding_id == binding.binding_id
                        ).first()
                        if b:
                            s.delete(b)
                    audit("staff_unbind", patient_id=p.patient_id, actor="ui")
                    st.success("已解除綁定")
                    st.rerun()
                except Exception as e:
                    st.error(f"解綁失敗：{type(e).__name__}: {e}")
        else:
            st.caption("⚪ 尚未綁定 LINE — 患者可用 LINE 加官方帳號後輸入「登入賬號」啟動綁定。")
        with st.form(f"edit_patient_{p.patient_id}"):
            c1, c2 = st.columns(2)
            with c1:
                new_name = st.text_input("姓名", value=p.name or "")
                new_dob = st.date_input(
                    "生日",
                    value=p.dob if p.dob else None,
                    min_value=date(1900, 1, 1),
                    max_value=date.today(),
                    format="YYYY-MM-DD",
                )
            with c2:
                new_id4 = st.text_input(
                    "身分證後 4 碼", value=p.id_last4 or "", max_chars=4,
                )
                new_phone = st.text_input("聯絡電話", value=p.phone or "", max_chars=20)
                new_active = st.checkbox("啟用中", value=bool(p.is_active))

            cc1, cc2 = st.columns([1, 1])
            with cc1:
                save = st.form_submit_button("💾 儲存變更", width="stretch")
            with cc2:
                toggle = st.form_submit_button(
                    "🔴 停用" if p.is_active else "🟢 啟用",
                    width="stretch",
                )

        if save:
            if new_id4 and (not new_id4.isdigit() or len(new_id4) != 4):
                st.error("身分證後 4 碼必須是 4 位數字")
                return
            try:
                with session_scope() as s:
                    target = s.get(Patient, p.patient_id)
                    target.name = new_name.strip() or target.name
                    target.dob = new_dob if new_dob else None
                    target.id_last4 = new_id4.strip() or None
                    target.phone = new_phone.strip() or None
                    target.is_active = bool(new_active)
                    target.updated_at = datetime.now()
                audit("patient_update", patient_id=p.patient_id, actor="ui")
                st.success("已儲存")
                st.rerun()
            except Exception as e:
                st.error(f"資料庫錯誤：{type(e).__name__}: {e}")

        if toggle:
            try:
                with session_scope() as s:
                    target = s.get(Patient, p.patient_id)
                    target.is_active = not target.is_active
                    target.updated_at = datetime.now()
                audit(
                    "patient_toggle_active",
                    patient_id=p.patient_id,
                    actor="ui",
                    payload=f"is_active={target.is_active}",
                )
                st.rerun()
            except Exception as e:
                st.error(f"資料庫錯誤：{type(e).__name__}: {e}")


def render_patient_page() -> None:
    """Entry point from app.py."""
    st.markdown(PATIENT_CSS, unsafe_allow_html=True)
    st.markdown("## 👤 病患管理")
    st.caption("建立、編輯、停用病患主檔。身分證後 4 碼與生日之後會用於 LINE 綁定身分驗證。")

    # — filter bar —
    c1, c2 = st.columns([3, 1])
    with c1:
        q = st.text_input(
            "🔍 搜尋（病號 / 姓名 / 電話）",
            placeholder="留空顯示全部",
            label_visibility="collapsed",
        )
    with c2:
        status_filter = st.selectbox(
            "狀態",
            options=["全部", "啟用中", "已停用"],
            index=0,
            label_visibility="collapsed",
        )

    # — fetch —
    try:
        with session_scope() as s:
            query = s.query(Patient)
            if q.strip():
                like = f"%{q.strip()}%"
                query = query.filter(or_(
                    Patient.patient_no.like(like),
                    Patient.name.like(like),
                    Patient.phone.like(like),
                ))
            if status_filter == "啟用中":
                query = query.filter(Patient.is_active == True)  # noqa: E712
            elif status_filter == "已停用":
                query = query.filter(Patient.is_active == False)  # noqa: E712
            patients = query.order_by(Patient.patient_id).all()

            # Preload all bindings in one query — avoid N+1
            binding_map: dict[int, LineBinding] = {}
            for b in s.query(LineBinding).all():
                binding_map[b.patient_id] = b
                s.expunge(b)
            for p in patients:
                s.expunge(p)

            # Metrics (always show overall, not filtered)
            total = s.query(Patient).count()
            active = s.query(Patient).filter(Patient.is_active == True).count()  # noqa: E712
    except Exception as e:
        st.error(f"❌ 資料庫連線失敗：{type(e).__name__}: {e}")
        st.info(
            "請確認：\n"
            "1. SQL Server (SQLEXPRESS) 服務正在跑\n"
            "2. 已執行過 `schema.sql` 建好 `HealthAgent` database\n"
            "3. `.env` 的 `DATABASE_URL` 或 `DATABASE_ODBC` 設定正確（都留空會用預設 Windows 驗證）"
        )
        return

    _render_metrics(total, active)
    st.markdown("---")

    # — list —
    if not patients:
        st.info(
            "沒有符合條件的病患。" if q or status_filter != "全部"
            else "還沒有病患資料，用下方表單新增一筆。"
        )
    else:
        bound_count = sum(1 for p in patients if p.patient_id in binding_map)
        st.markdown(f"**共 {len(patients)} 筆 · 🔗 LINE 已綁定 {bound_count} 位**")
        for p in patients:
            _render_edit_expander(p, binding_map.get(p.patient_id))

    st.markdown("---")
    _render_add_form()
