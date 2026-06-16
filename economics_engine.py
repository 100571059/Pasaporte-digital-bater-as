import os
from datetime import datetime
from openpyxl import load_workbook
from database import get_connection

ASSUMPTIONS_FILE = "data/economic_assumptions.xlsx"


def get_battery_useful_capacity(battery_id: int) -> float:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT useful_capacity_kwh, nominal_capacity_kwh FROM batteries WHERE id = ?", (battery_id,))
    row = cursor.fetchone()
    conn.close()
    if row is None:
        raise ValueError("Battery not found")
    return float(row[0] if row[0] is not None else row[1])


def load_economic_assumptions() -> list:
    if not os.path.exists(ASSUMPTIONS_FILE):
        raise FileNotFoundError(f"No se ha encontrado el archivo económico: {ASSUMPTIONS_FILE}")

    workbook = load_workbook(ASSUMPTIONS_FILE, data_only=True)
    sheet = workbook["economic_routes"]
    headers = [cell.value for cell in sheet[1]]
    rows = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        item = dict(zip(headers, values))
        if str(item.get("active", "yes")).lower() == "yes":
            rows.append(item)
    return rows


def latest_soh_from_db(battery_id: int) -> float:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT soh_percent FROM soh_results
        WHERE battery_id = ?
        ORDER BY calculation_date DESC, result_id DESC
        LIMIT 1
    """, (battery_id,))
    row = cursor.fetchone()
    if row is None:
        cursor.execute("""
            SELECT soh_percent FROM events
            WHERE battery_id = ? AND soh_percent IS NOT NULL
            ORDER BY event_date DESC, event_id DESC
            LIMIT 1
        """, (battery_id,))
        row = cursor.fetchone()
    conn.close()
    return float(row[0]) if row else 0.0


def calculate_route_values(battery_id: int, soh_percent: float | None = None) -> list:
    """Calcula ingresos, costes y beneficio neto para todas las rutas económicas definidas en Excel."""
    soh = latest_soh_from_db(battery_id) if soh_percent is None else float(soh_percent)
    useful_capacity = get_battery_useful_capacity(battery_id)
    assumptions = load_economic_assumptions()
    results = []

    for item in assumptions:
        route = str(item["route"])
        target_soh = item.get("target_soh_percent")
        unit_value = float(item.get("unit_value_eur_per_kwh") or 0)
        material_value = float(item.get("material_value_eur") or 0)

        review_cost = float(item.get("review_cost_eur") or 0)
        repair_cost = float(item.get("repair_cost_eur") or 0)
        reconditioning_cost = float(item.get("reconditioning_cost_eur") or 0)
        bms_cost = float(item.get("bms_adaptation_cost_eur") or 0)
        balancing_cost = float(item.get("balancing_cost_eur") or 0)
        recycling_cost = float(item.get("recycling_cost_eur") or 0)
        disposal_cost = float(item.get("disposal_cost_eur") or 0)
        transport_cost = float(item.get("transport_cost_eur") or 0)

        applied_soh = float(target_soh) if target_soh not in (None, "") else soh
        capacity_remaining = useful_capacity * applied_soh / 100 if unit_value > 0 else 0
        income_total = capacity_remaining * unit_value + material_value
        cost_total = (
            review_cost + repair_cost + reconditioning_cost + bms_cost + balancing_cost
            + recycling_cost + disposal_cost + transport_cost
        )
        net_benefit = income_total - cost_total

        results.append({
            "route": route,
            "soh_used": round(applied_soh, 2),
            "capacity_remaining_kwh": round(capacity_remaining, 2),
            "income_total_eur": round(income_total, 2),
            "cost_total_eur": round(cost_total, 2),
            "net_benefit_eur": round(net_benefit, 2),
            "notes": item.get("notes") or ""
        })

    return results


def save_economic_evaluation(battery_id: int, results: list):
    conn = get_connection()
    cursor = conn.cursor()
    evaluation_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for row in results:
        cursor.execute("""
            INSERT INTO economic_evaluations (
                battery_id, evaluation_date, route, soh_used, capacity_remaining_kwh,
                income_total_eur, cost_total_eur, net_benefit_eur, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            battery_id,
            evaluation_date,
            row["route"],
            row["soh_used"],
            row["capacity_remaining_kwh"],
            row["income_total_eur"],
            row["cost_total_eur"],
            row["net_benefit_eur"],
            row.get("notes", "")
        ))
    conn.commit()
    conn.close()


def get_technically_viable_routes(technical_decision: str) -> list:
    """
    Traduce la decisión técnica en las rutas económicas que todavía son técnicamente posibles.

    Principio usado:
    - Una batería apta para una ruta exigente también puede ir a rutas menos exigentes.
    - La evaluación económica solo puede escoger dentro de esa lista.
    - La economía nunca puede rescatar una batería bloqueada por seguridad hacia segunda vida.
    """
    hierarchy = {
        "second_life_direct": [
            "second_life_direct",
            "ev_reconditioning",
            "stationary_storage_reconditioning",
            "recycling",
            "direct_disposal",
        ],
        "ev_reconditioning": [
            "ev_reconditioning",
            "stationary_storage_reconditioning",
            "recycling",
            "direct_disposal",
        ],
        "stationary_storage_reconditioning": [
            "stationary_storage_reconditioning",
            "recycling",
            "direct_disposal",
        ],
        "recycling": [
            "recycling",
            "direct_disposal",
        ],
        "direct_disposal": [
            "direct_disposal",
        ],
        "not_safe_special_treatment": [
            "direct_disposal",
        ],
    }
    return hierarchy.get(technical_decision, [])


def select_best_economic_route(technical_decision: str, economic_results: list) -> dict:
    """
    Elige la ruta con mayor beneficio neto entre las rutas técnicamente viables.
    No aplica optimización económica cuando la decisión técnica es revisión técnica requerida,
    porque todavía no hay una ruta final cerrada.
    """
    if technical_decision == "technical_review_required":
        return {
            "final_route": technical_decision,
            "economic_filter_applied": False,
            "technical_decision": technical_decision,
            "best_net_benefit_eur": None,
            "technically_viable_routes": [],
            "economic_comparison": [],
            "reason": "No se aplica la verificación económica porque antes se requiere revisión técnica o completar datos."
        }

    viable_routes = get_technically_viable_routes(technical_decision)
    viable_results = [row for row in economic_results if row.get("route") in viable_routes]

    if not viable_results:
        return {
            "final_route": technical_decision,
            "economic_filter_applied": False,
            "technical_decision": technical_decision,
            "best_net_benefit_eur": None,
            "technically_viable_routes": viable_routes,
            "economic_comparison": [],
            "reason": "No se han encontrado rutas económicas compatibles con la decisión técnica."
        }

    best = max(viable_results, key=lambda item: float(item.get("net_benefit_eur", 0)))
    return {
        "final_route": best.get("route"),
        "economic_filter_applied": True,
        "technical_decision": technical_decision,
        "economic_decision": best.get("route"),
        "best_net_benefit_eur": best.get("net_benefit_eur"),
        "technically_viable_routes": viable_routes,
        "economic_comparison": viable_results,
        "reason": "Se ha seleccionado la ruta técnicamente viable con mayor beneficio económico neto."
    }


def best_economic_route(results: list) -> dict:
    """Compatibilidad con versiones anteriores: mejor ruta sin filtro técnico."""
    if not results:
        return {"route": "direct_disposal", "net_benefit_eur": 0}
    return max(results, key=lambda item: item["net_benefit_eur"])
