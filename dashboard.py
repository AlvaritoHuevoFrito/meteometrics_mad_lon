import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from plotly.subplots import make_subplots


CITY_URLS = {
    "Madrid": "https://meteometrics.rlopez.org/clean-historical-data/MAD",
    "Londres": "https://meteometrics.rlopez.org/clean-historical-data/LON",
}
CITY_COLORS = {"Madrid": "#d62728", "Londres": "#1f77b4"}
MONTH_NAMES = [
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
]


@st.cache_data(ttl=3600)
def load_data():
    city_frames = []
    for city, url in CITY_URLS.items():
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        records = response.json()
        if not isinstance(records, list) or not records:
            raise ValueError(f"La API no devolvió registros válidos para {city}.")

        city_df = pd.json_normalize(records)
        city_df["city"] = city
        city_frames.append(city_df)

    df_total = pd.concat(city_frames, ignore_index=True)
    required_columns = [
        "year",
        "month",
        "metrics.temperature.max",
        "metrics.temperature.avg",
        "metrics.temperature.min",
        "metrics.temperature.unit",
        "metrics.precipitation.avg",
        "metrics.precipitation.unit",
    ]
    missing_columns = [column for column in required_columns if column not in df_total]
    if missing_columns:
        raise ValueError(f"Faltan columnas en los datos: {missing_columns}")

    numeric_columns = [
        "year",
        "month",
        "metrics.temperature.max",
        "metrics.temperature.avg",
        "metrics.temperature.min",
        "metrics.precipitation.avg",
    ]
    for column in numeric_columns:
        df_total[column] = pd.to_numeric(df_total[column], errors="coerce")

    temperature_columns = [
        "metrics.temperature.max",
        "metrics.temperature.avg",
        "metrics.temperature.min",
    ]
    fahrenheit_rows = df_total["metrics.temperature.unit"].eq("F")
    df_total.loc[fahrenheit_rows, temperature_columns] = (
        df_total.loc[fahrenheit_rows, temperature_columns] - 32
    ) * 5 / 9
    df_total.loc[fahrenheit_rows, "metrics.temperature.unit"] = "C"

    inches_rows = df_total["metrics.precipitation.unit"].eq("inches")
    df_total.loc[inches_rows, "metrics.precipitation.avg"] = (
        df_total.loc[inches_rows, "metrics.precipitation.avg"] * 25.4
    )
    df_total.loc[inches_rows, "metrics.precipitation.unit"] = "mm"

    df_total = df_total.dropna(subset=["year", "month"]).copy()
    df_total["year"] = df_total["year"].astype(int)
    df_total["month"] = df_total["month"].astype(int)
    df_total = df_total[df_total["month"].between(1, 12)].copy()
    df_total["date"] = pd.to_datetime(
        dict(year=df_total["year"], month=df_total["month"], day=1)
    )
    return df_total.sort_values(["date", "city"], ignore_index=True)


def display_value(value, unit):
    return "Sin dato" if pd.isna(value) else f"{value:.1f} {unit}"


def build_evolution_chart(df_total):
    fig = go.Figure()
    for city, color in CITY_COLORS.items():
        city_data = df_total[df_total["city"] == city].sort_values("date")
        if city_data.empty:
            continue

        fig.add_trace(
            go.Scatter(
                x=city_data["date"],
                y=city_data["metrics.temperature.min"],
                mode="lines",
                line=dict(color=color, width=0),
                hoverinfo="skip",
                showlegend=False,
                legendgroup=city,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=city_data["date"],
                y=city_data["metrics.temperature.max"],
                mode="lines",
                line=dict(color=color, width=1),
                fill="tonexty",
                fillcolor=(
                    "rgba(214, 39, 40, 0.18)"
                    if city == "Madrid"
                    else "rgba(31, 119, 180, 0.18)"
                ),
                name=f"{city} — rango mín.-máx.",
                legendgroup=city,
                hovertemplate="%{x|%b %Y}<br>Máxima: %{y:.1f} °C<extra>%{fullData.name}</extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=city_data["date"],
                y=city_data["metrics.temperature.avg"],
                mode="lines",
                line=dict(color=color, width=2),
                name=f"{city} — media",
                legendgroup=city,
                hovertemplate="%{x|%b %Y}<br>Media: %{y:.1f} °C<extra>%{fullData.name}</extra>",
            )
        )

    fig.update_layout(
        title="Evolución mensual de la temperatura",
        xaxis_title="Fecha",
        yaxis_title="Temperatura (°C)",
        hovermode="x unified",
        legend_title="Ciudad y serie",
        height=520,
        margin=dict(t=70, b=30),
    )
    return fig


def build_radar_chart(monthly_profile):
    fig = make_subplots(
        rows=1,
        cols=2,
        specs=[[{"type": "polar"}, {"type": "polar"}]],
        subplot_titles=(
            "Temperatura media (°C)",
            "Precipitación media (mm)",
        ),
        horizontal_spacing=0.12,
    )
    month_labels = MONTH_NAMES + [MONTH_NAMES[0]]
    metrics = [
        ("metrics.temperature.avg", 1),
        ("metrics.precipitation.avg", 2),
    ]

    for city, color in CITY_COLORS.items():
        city_profile = (
            monthly_profile[monthly_profile["city"] == city]
            .set_index("month")
            .reindex(range(1, 13))
        )
        for column, subplot_column in metrics:
            values = city_profile[column].tolist()
            fig.add_trace(
                go.Scatterpolar(
                    r=values + [values[0]],
                    theta=month_labels,
                    fill="toself",
                    fillcolor=(
                        "rgba(214, 39, 40, 0.12)"
                        if city == "Madrid"
                        else "rgba(31, 119, 180, 0.12)"
                    ),
                    line=dict(color=color, width=2),
                    name=city,
                    legendgroup=city,
                    showlegend=subplot_column == 1,
                    connectgaps=False,
                ),
                row=1,
                col=subplot_column,
            )

    fig.update_layout(
        title="Perfil climático mensual medio",
        height=650,
        legend_title="Ciudad",
        margin=dict(t=100, b=30),
    )
    return fig


def evolution_interpretation(df_total):
    interpretations = []
    for city in CITY_COLORS:
        city_data = df_total[df_total["city"] == city].sort_values("date")
        if city_data.empty:
            continue
        first = city_data.iloc[0]
        latest = city_data.iloc[-1]
        change = (
            latest["metrics.temperature.avg"] - first["metrics.temperature.avg"]
        )
        direction = "subió" if change >= 0 else "bajó"
        average_range = (
            city_data["metrics.temperature.max"]
            - city_data["metrics.temperature.min"]
        ).mean()
        interpretations.append(
            f"**{city}:** la temperatura media {direction} "
            f"{abs(change):.1f} °C entre el primer registro "
            f"({MONTH_NAMES[first['month'] - 1]} {first['year']}) y el último "
            f"({MONTH_NAMES[latest['month'] - 1]} {latest['year']}). "
            f"La amplitud media entre máximas y mínimas fue de "
            f"{average_range:.1f} °C."
        )
    return "  \n".join(interpretations)


def radar_interpretation(monthly_profile):
    interpretations = []
    for city in CITY_COLORS:
        city_profile = monthly_profile[monthly_profile["city"] == city]
        if city_profile.empty:
            continue
        warmest = city_profile.loc[city_profile["metrics.temperature.avg"].idxmax()]
        wettest = city_profile.loc[city_profile["metrics.precipitation.avg"].idxmax()]
        interpretations.append(
            f"**{city}:** el mes más cálido es "
            f"{MONTH_NAMES[int(warmest['month']) - 1]} "
            f"({warmest['metrics.temperature.avg']:.1f} °C de media), y el más "
            f"lluvioso es {MONTH_NAMES[int(wettest['month']) - 1]} "
            f"({wettest['metrics.precipitation.avg']:.1f} mm de media)."
        )
    return "  \n".join(interpretations)


st.set_page_config(page_title="Dashboard climático", layout="wide")
st.title("Dashboard climático: Madrid y Londres")
st.caption("Temperaturas en °C y precipitaciones en mm.")

try:
    df_total = load_data()
except (requests.exceptions.RequestException, ValueError) as error:
    st.error(f"No se pudieron cargar los datos: {error}")
    st.stop()

if df_total.empty:
    st.error("No hay registros con fechas válidas para mostrar.")
    st.stop()

latest_records = (
    df_total.sort_values("date").groupby("city", as_index=False).tail(1)
)
st.header("1. Resumen instantáneo")
summary_columns = st.columns(2)
for column, city in zip(summary_columns, CITY_COLORS):
    with column:
        st.subheader(city)
        city_latest = latest_records[latest_records["city"] == city]
        if city_latest.empty:
            st.info("No hay datos disponibles para esta ciudad.")
            continue
        latest = city_latest.iloc[0]
        metric_columns = st.columns(2)
        metric_columns[0].metric(
            "Temperatura media",
            display_value(latest["metrics.temperature.avg"], "°C"),
        )
        metric_columns[1].metric(
            "Precipitación media",
            display_value(latest["metrics.precipitation.avg"], "mm"),
        )
        st.caption(
            f"Último registro: {MONTH_NAMES[latest['month'] - 1]} {latest['year']}"
        )

st.header("2. Evolución: banda del rango térmico")
st.plotly_chart(build_evolution_chart(df_total), width="stretch")
st.markdown("#### Interpretación")
st.markdown(evolution_interpretation(df_total))
st.caption(
    "La banda representa las temperaturas mínima y máxima de cada mes; "
    "la línea muestra la media. La comparación entre extremos es descriptiva."
)

monthly_profile = (
    df_total.groupby(["city", "month"], as_index=False)[
        ["metrics.temperature.avg", "metrics.precipitation.avg"]
    ]
    .mean()
)
st.header("3. Radar: perfil climático de los 12 meses")
st.plotly_chart(build_radar_chart(monthly_profile), width="stretch")
st.markdown("#### Interpretación")
st.markdown(radar_interpretation(monthly_profile))
st.caption(
    "Cada punto resume el promedio histórico disponible para ese mes. "
    "Los paneles separan temperatura y precipitación para conservar sus unidades."
)
