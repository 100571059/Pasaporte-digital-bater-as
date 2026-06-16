from math import exp

NMC_COEFFICIENTS = {
    "a": 1.2787e-7,
    "b": -7.6845e-5,
    "c": 0.0116,
    "d": -0.0065,
    "e": -1.3745,
    "f": 1.1363e12,
    "g": 4.6996,
    "h": -1.0772e4,
    "z": 0.5,
}


def calculate_soh_najera_nmc(
    temperature_c: float,
    soc_mean: float,
    c_rate_mean: float,
    ah_throughput: float,
    time_days: float,
) -> dict:
    """Estimador semiempírico simplificado a partir de Nájera et al. para NMC.

    Entradas esperadas:
    - temperature_c: temperatura media en grados Celsius.
    - soc_mean: estado de carga medio entre 0 y 1.
    - c_rate_mean: C-rate medio.
    - ah_throughput: throughput acumulado en Ah.
    - time_days: tiempo considerado en días.
    """
    c = NMC_COEFFICIENTS
    temperature_k = temperature_c + 273.15

    cycle_degradation = (
        (c["a"] * temperature_k**2 + c["b"] * temperature_k + c["c"])
        * exp((c["d"] * temperature_k + c["e"]) * c_rate_mean)
        * ah_throughput
    )

    calendar_degradation = (
        c["f"]
        * exp(c["g"] * soc_mean)
        * exp(c["h"] / temperature_k)
        * (time_days ** c["z"])
    )

    q_loss = cycle_degradation + calendar_degradation
    soh = max(0, min(100, 100 - q_loss))

    return {
        "soh_percent": round(soh, 4),
        "q_loss_percent": round(q_loss, 4),
        "cycle_degradation_percent": round(cycle_degradation, 4),
        "calendar_degradation_percent": round(calendar_degradation, 4),
        "temperature_k": round(temperature_k, 2),
        "coefficients": c,
    }
