import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel
import streamlit as st

load_dotenv()


# Схема для Агента №1 (Аудитор)
class Clause(BaseModel):
    text: str
    risk: str  # "Норма", "Стоит посмотреть", "Рискованно", "Опасно"
    is_fine_print: bool
    issues: str


class AuditResult(BaseModel):
    clauses: list[Clause]


# Схема для Агента №2 (Оппонент / Red Team)
class AttackPlan(BaseModel):
    attack_scenario: str
    financial_damage: str
    killer_clause: str


# Функция надежного вызова с автопереключением моделей при 503 ошибке
def generate_with_fallback(client, contents, schema, temp=0.1):
    models_to_try = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
    ]
    last_error = None
    for model_name in models_to_try:
        try:
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=temp,
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except Exception as e:
            last_error = e
            time.sleep(1)
    raise last_error


st.set_page_config(page_title="ContractShield AI", page_icon="⚖️")
st.title("⚖️ ContractShield AI — Двухагентный аудит договоров")

api_key = os.getenv("GEMINI_API_KEY", "")
doc_text = st.text_area("Вставьте текст договора:", height=180)

if (
    st.button("🚀 Запустить Аудитора + Симуляцию Атаки", type="primary")
    and doc_text
):
    start_time = time.perf_counter()
    client = genai.Client(api_key=api_key)

    try:
        # --- АГЕНТ №1: Юрист-аудитор ---
        with st.spinner(
            "🕵️ Агент №1 ищет размытые термины, несостыковки и мелкий шрифт..."
        ):
            prompt_1 = f"""
            Проанализируй договор как строгий юрист по защите прав клиента. Разбей на пункты.
            - risk: строго одно из 4 значений ("Норма", "Стоит посмотреть", "Рискованно", "Опасно").
            - is_fine_print: True, если это примечание со звездочкой (*), сноска или упоминание мелкого шрифта (двойной приоритет!).
            - issues: если есть риск — опиши размытые термины или несостыковки; если это "Норма" — напиши "Стандартное безопасное условие".
            
            Договор:
            {doc_text}
            """
            res_1 = generate_with_fallback(
                client, prompt_1, AuditResult, temp=0.1
            )
            audit = AuditResult.model_validate_json(res_1.text)

        normal_clauses = [c for c in audit.clauses if c.risk == "Норма"]
        risky_clauses = [c for c in audit.clauses if c.risk != "Норма"]

        st.subheader("1️⃣ Разбор пунктов (Агент-Аудитор)")

        for c in risky_clauses:
            badge = (
                " 🔍 **[МЕЛКИЙ ШРИФТ — ПРИОРИТЕТ]**" if c.is_fine_print else ""
            )
            if c.risk == "Стоит посмотреть":
                st.warning(
                    f"🟡 **Стоит посмотреть**{badge}: {c.text}\n\n*Нюансы:* {c.issues}"
                )
            elif c.risk == "Рискованно":
                st.error(
                    f"🔴 **Рискованно**{badge}: {c.text}\n\n*Угроза:* {c.issues}"
                )
            else:
                st.markdown(
                    f"""
                <div style="background:#1f0505; color:#ffcccc; padding:12px; border-left:5px solid #ff0000; border-radius:5px; margin-bottom:10px;">
                ⚫ <b>ОПАСНО</b>{badge}: {c.text}<br><i>Критическая ловушка:</i> {c.issues}
                </div>
                """,
                    unsafe_allow_html=True,
                )

        if normal_clauses:
            with st.expander(
                f"🟢 Безопасные пункты в норме ({len(normal_clauses)} шт.) — нажмите, чтобы посмотреть",
                expanded=False,
            ):
                for c in normal_clauses:
                    st.markdown(f"✅ **{c.text}** — *{c.issues}*")

        # --- АГЕНТ №2: Адвокат Дьявола (Red Team) ---
        with st.spinner(
            "😈 Агент №2 (Оппонент) моделирует нападение на клиента..."
        ):
            vulnerabilities = "\n".join(
                f"- [{c.risk}] (Мелкий шрифт: {c.is_fine_print}) {c.text} -> {c.issues}"
                for c in audit.clauses
                if c.risk != "Норма"
            )
            prompt_2 = f"""
            Ты — безжалостный юрист компании, которая хочет максимально нажиться на клиенте по этому договору.
            Используя ТОЛЬКО найденные уязвимости ниже, опиши конкретный сценарий реальной опасности: как именно компания подловит клиента, в какой момент спишет деньги или выставит штраф и почему клиент не сможет легко вернуть средства.
            
            Найденные уязвимости:
            {vulnerabilities}
            """
            res_2 = generate_with_fallback(
                client, prompt_2, AttackPlan, temp=0.2
            )
            attack = AttackPlan.model_validate_json(res_2.text)

        elapsed = time.perf_counter() - start_time

        st.divider()
        st.subheader("2️⃣ Симуляция атаки на клиента (Агент-Оппонент)")
        st.markdown(
            f"""
        <div style="background:#141414; color:#f5f5f5; padding:16px; border:1px solid #ff3b3b; border-radius:8px;">
        <b>😈 Как вас подловят по этому договору:</b><br>{attack.attack_scenario}<br><br>
        <b>🎯 Главный ударный пункт:</b> {attack.killer_clause}<br>
        <b>💸 Потенциальный ущерб:</b> <span style="color:#ff5252; font-weight:bold;">{attack.financial_damage}</span>
        </div>
        """,
            unsafe_allow_html=True,
        )

        st.caption(
            f"⏱ Время работы связки из 2 агентов: {elapsed:.2f} сек | Валидация: Pydantic Strict JSON | Авто-резервирование моделей: ВКЛ"
        )

    except Exception as e:
        st.error(
            f"Серверы ИИ временно перегружены, попробуйте ещё раз через пару секунд. Детали: {e}"
        )