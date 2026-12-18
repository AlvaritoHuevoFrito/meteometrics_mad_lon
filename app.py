import pandas as pd
import requests


url_mad = "https://meteometrics.rlopez.org/clean-historical-data/MAD"
url_lon = "https://meteometrics.rlopez.org/clean-historical-data/LON"

try:
    response_madrid = requests.get(url_mad)
    response_madrid.raise_for_status()
    raw_data_madrid = response_madrid.json()

    response_londres = requests.get(url_lon)
    response_londres.raise_for_status()
    raw_data_londres = response_londres.json()

    df_madrid = pd.json_normalize(raw_data_madrid)
    df_madrid["city"] = "Madrid"

    df_londres = pd.json_normalize(raw_data_londres)
    df_londres["city"] = "Londres"

    df_total = pd.concat([df_madrid, df_londres], ignore_index=True)

    temperature_columns = [
        "metrics.temperature.max",
        "metrics.temperature.avg",
        "metrics.temperature.min",
    ]
    # La máscara evita recalcular filas que ya están en Celsius.
    fahrenheit_rows = df_total["metrics.temperature.unit"].eq("F")
    # Conversión vectorizada: °C = (°F - 32) × 5/9.
    df_total.loc[fahrenheit_rows, temperature_columns] = (
        df_total.loc[fahrenheit_rows, temperature_columns] - 32
    ) * 5 / 9
    df_total.loc[fahrenheit_rows, "metrics.temperature.unit"] = "C"

    # 1 pulgada equivale a 25,4 mm; solo se convierten filas en inches.
    inches_rows = df_total["metrics.precipitation.unit"].eq("inches")
    df_total.loc[inches_rows, "metrics.precipitation.avg"] = (
        df_total.loc[inches_rows, "metrics.precipitation.avg"] * 25.4
    )
    df_total.loc[inches_rows, "metrics.precipitation.unit"] = "mm"

    # Ordenamos por mes para que la suma acumulada siga el orden cronológico.
    df_total = df_total.sort_values(
        ["city", "year", "month"], ignore_index=True
    )

    temperature_max = df_total["metrics.temperature.max"]
    temperature_min = df_total["metrics.temperature.min"]
    temperature_avg = df_total["metrics.temperature.avg"]
    monthly_rain = df_total["metrics.precipitation.avg"]

    # Oscilación entre las temperaturas máxima y mínima del mes.
    df_total["thermal_range"] = temperature_max - temperature_min

    # Acumula la lluvia mes a mes, reiniciando en cada ciudad y año.
    df_total["cumulative_rain_year"] = (
        df_total.groupby(["city", "year"])["metrics.precipitation.avg"].cumsum()
    )

    # Sin lluvia, el cociente no está definido; esos casos quedan como NaN.
    df_total["kpi.heat_stress_index"] = temperature_max.div(
        monthly_rain.where(monthly_rain.ne(0))
    )

    # Estandariza la temperatura media usando la historia de cada ciudad.
    city_temperature = df_total.groupby("city")["metrics.temperature.avg"]
    historical_mean = city_temperature.transform("mean")
    historical_std = city_temperature.transform("std", ddof=0)
    df_total["kpi.temp_zscore"] = (
        temperature_avg - historical_mean
    ) / historical_std

    print(df_total)

except requests.exceptions.RequestException as e:
    print(f"Error en la petición: {e}")
