import json
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
import pandas as pd
from PIL import Image
from pydantic import BaseModel, Field
import streamlit as st

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

st.set_page_config(
    page_title="Click Smart Budget",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Аккуратный банковский дизайн без визуального шума
st.markdown(
    """
<style>
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        padding: 18px 20px;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.9rem;
        color: #64748B;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.6rem;
        font-weight: 700;
        color: #0F172A;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        border-bottom: 1px solid #E2E8F0;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: transparent;
        border: none;
        padding: 10px 18px;
        font-weight: 600;
        color: #64748B;
    }
    .stTabs [aria-selected="true"] {
        color: #0088CC !important;
        border-bottom: 2px solid #0088CC !important;
    }
</style>
""",
    unsafe_allow_html=True,
)

if not api_key:
    st.error("API-ключ не найден. Проверьте файл .env (GEMINI_API_KEY).")
    st.stop()

client = genai.Client(api_key=api_key)


class TransactionItem(BaseModel):
    merchant: str
    amount: float
    category: str = Field(
        description=(
            "Одно из: Еда, Вода/базовые необходимости, Запланированные траты,"
            " Незапланированные траты, Форс-мажоры, Другое"
        )
    )
    reason: str = Field(
        description="Краткое объяснение, почему выбрана эта категория"
    )


class AnalysisResult(BaseModel):
    transactions: list[TransactionItem]
    ai_advice: str = Field(
        description="Персональный план экономии на русском языке"
    )


DEFAULT_TRANSACTIONS = [
    {"date": "2026-12-01", "merchant": "Korzinka", "amount": 320000},
    {"date": "2026-12-01", "merchant": "Komissiya P2P", "amount": 5000},
    {"date": "2026-12-02", "merchant": "Ulugbekmotors", "amount": 1200000},
    {"date": "2026-12-02", "merchant": "Suv ta'minoti", "amount": 45000},
    {"date": "2026-12-03", "merchant": "Evos Fastfood", "amount": 85000},
    {"date": "2026-12-04", "merchant": "OOO Alpha Invest", "amount": 150000},
    {"date": "2026-12-05", "merchant": "Havas", "amount": 180000},
    {"date": "2026-12-06", "merchant": "Coffee Boom", "amount": 65000},
    {"date": "2026-12-07", "merchant": "Beeline UZ", "amount": 70000},
]

# Шапка приложения
st.markdown("## Click Smart Budget")
st.caption(
    "Интеллектуальная система контроля расходов и планирования накоплений"
)
st.write("")

# Боковая панель
with st.sidebar:
    st.markdown("### Настройки профиля")
    salary = st.number_input(
        "Ежемесячный доход (сум)", min_value=500000, value=8000000, step=500000
    )
    save_percent = st.radio(
        "Цель накоплений (% от дохода)",
        options=[15, 20, 30],
        index=1,
        horizontal=True,
    )
    st.divider()
    st.markdown("### Детализация по чеку")
    uploaded_receipt = st.file_uploader(
        "Загрузить фото чека (опционально)", type=["jpg", "jpeg", "png"]
    )
    if uploaded_receipt:
        st.image(uploaded_receipt, use_container_width=True)

# Вкладки навигации
tab_input, tab_analytics, tab_savings = st.tabs(
    ["1. Выписка операций", "2. Структура расходов", "3. План накоплений"]
)

with tab_input:
    st.markdown("#### История транзакций")
    st.caption(
        "Вы можете редактировать суммы и названия компаний прямо в таблице"
        " перед расчетом."
    )
    edited_df = st.data_editor(
        pd.DataFrame(DEFAULT_TRANSACTIONS),
        num_rows="dynamic",
        use_container_width=True,
    )

    st.write("")
    if st.button("Сформировать финансовый план", type="primary"):
        if edited_df.empty:
            st.warning("Добавьте хотя бы одну транзакцию.")
        else:
            with st.spinner("Анализируем операции и рассчитываем бюджет..."):
                prompt = f"""
                Ты — финансовый аналитик платежной системы Click в Узбекистане.
                Проанализируй список транзакций:
                {edited_df.to_json(orient='records', force_ascii=False)}

                Правила категоризации:
                1. Известные бренды (Korzinka, Havas, Evos) -> 'Еда' или 'Вода/базовые необходимости'.
                2. Банки, переводы, комиссии, связь, коммуналка -> 'Запланированные траты' или 'Вода/базовые необходимости'.
                3. Частные компании -> определяй по смыслу названия ('Ulugbekmotors' -> авто -> крупная сумма 'Форс-мажоры', мелкая 'Незапланированные траты').
                4. Непонятные названия ('OOO Alpha Invest') -> строго 'Другое'.
                5. Категории СТРОГО из списка: Еда, Вода/базовые необходимости, Запланированные траты, Незапланированные траты, Форс-мажоры, Другое.

                В поле ai_advice напиши 3 конкретных и деловых совета, какие именно траты сократить, чтобы откладывать {save_percent}% от дохода ({salary:,.0f} сум). Без воды и лишних символов.
                """
                contents = [prompt]
                if uploaded_receipt:
                    contents.append(Image.open(uploaded_receipt))
                    contents.append(
                        "Добавь позиции с чека в общий список transactions."
                    )

                try:
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=contents,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=AnalysisResult,
                            temperature=0.2,
                        ),
                    )
                    st.session_state["result_data"] = json.loads(response.text)
                    st.session_state["days_count"] = max(
                        edited_df["date"].nunique(), 1
                    )
                    st.success(
                        "Анализ завершен. Перейдите на вкладки «2. Структура"
                        " расходов» и «3. План накоплений»."
                    )
                except Exception as e:
                    st.error(f"Ошибка при обращении к API: {e}")
if "result_data" in st.session_state:
    result = st.session_state["result_data"]
    days_count = st.session_state["days_count"]
    df_res = pd.DataFrame(result["transactions"])

    with tab_analytics:
        col_left, col_right = st.columns([1, 1.3], gap="large")
        with col_left:
            st.markdown("#### Доли категорий (%)")
            cat_sum = df_res.groupby("category")["amount"].sum()
            cat_percent = (cat_sum / cat_sum.sum() * 100).round(1)
            st.bar_chart(cat_percent, color="#0088CC")

        with col_right:
            st.markdown("#### Классификация компаний")
            st.dataframe(
                df_res[["merchant", "amount", "category", "reason"]],
                use_container_width=True,
                hide_index=True,
            )

    with tab_savings:
        regular_df = df_res[df_res["category"] != "Форс-мажоры"]
        force_majeure_sum = df_res[df_res["category"] == "Форс-мажоры"][
            "amount"
        ].sum()

        avg_daily_spend = regular_df["amount"].sum() / days_count
        essential_df = regular_df[
            regular_df["category"].isin(["Еда", "Вода/базовые необходимости"])
        ]
        min_daily_spend = essential_df["amount"].sum() / days_count

        old_free_income = salary - (avg_daily_spend * 30)
        target_savings = salary * (save_percent / 100)
        recommended_daily_limit = (salary - target_savings) / 30

        if old_free_income > 0:
            growth_pct = (
                (target_savings - old_free_income) / old_free_income
            ) * 100
            growth_str = f"+{growth_pct:.1f}%"
            delta_str = f"+{target_savings - old_free_income:,.0f} сум"
        else:
            growth_pct = (target_savings / salary) * 100
            growth_str = f"+{growth_pct:.1f}% от дохода"
            delta_str = "Выход в плюс"

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Текущий расход в день", f"{avg_daily_spend:,.0f} сум")
        m2.metric("Базовый минимум в день", f"{min_daily_spend:,.0f} сум")
        m3.metric(
            "Целевой лимит в день",
            f"{recommended_daily_limit:,.0f} сум",
            delta=f"{recommended_daily_limit - avg_daily_spend:,.0f} сум",
        )
        m4.metric("Рост свободного дохода", growth_str, delta=delta_str)

        st.write("")
        c_chart, c_advice = st.columns([1, 1.3], gap="large")
        with c_chart:
            st.markdown("#### Свободный остаток за месяц")
            comp_df = pd.DataFrame({
                "Сценарий": [
                    "Текущий темп",
                    f"С планом Click ({save_percent}%)",
                ],
                "Сумма (сум)": [max(old_free_income, 0), target_savings],
            }).set_index("Сценарий")
            st.bar_chart(comp_df, color="#0088CC")

        with c_advice:
            st.markdown("#### Рекомендации по оптимизации")
            if force_majeure_sum > 0:
                st.info(
                    f"Форс-мажоры на сумму {force_majeure_sum:,.0f} сум"
                    " исключены из расчета ежедневной нормы."
                )
            with st.container(border=True):
                st.markdown(result["ai_advice"])

else:
    placeholder_msg = (
        "Нажмите «Сформировать финансовый план» на первой вкладке, чтобы"
        " увидеть аналитику."
    )
    with tab_analytics:
        st.info(placeholder_msg)
    with tab_savings:
        st.info(placeholder_msg)
