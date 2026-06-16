import os
from datetime import datetime
from openpyxl import load_workbook
from database import get_connection
from economics_engine import calculate_route_values, select_best_economic_route

RULES_FILE = "data/decision_rules.xlsx"


def get_latest_battery_state(battery_id: int) -> dict:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name, manufacturer, model, chemistry, useful_capacity_kwh
        FROM batteries WHERE id = ?
    """, (battery_id,))
    battery = cursor.fetchone()
    if battery is None:
        conn.close()
        raise ValueError("Battery not found")

    cursor.execute("""
        SELECT soh_percent FROM soh_results
        WHERE battery_id = ?
        ORDER BY calculation_date DESC, result_id DESC
        LIMIT 1
    """, (battery_id,))
    soh_row = cursor.fetchone()
    soh_percentage = soh_row[0] if soh_row else None

    if soh_percentage is None:
        cursor.execute("""
            SELECT soh_percent FROM events
            WHERE battery_id = ? AND soh_percent IS NOT NULL
            ORDER BY event_date DESC, event_id DESC
            LIMIT 1
        """, (battery_id,))
        event_soh = cursor.fetchone()
        soh_percentage = event_soh[0] if event_soh else None

    cursor.execute("""
        SELECT cycle_count FROM events
        WHERE battery_id = ? AND cycle_count IS NOT NULL
        ORDER BY event_date DESC, event_id DESC
        LIMIT 1
    """, (battery_id,))
    cycle_row = cursor.fetchone()
    cycle_count = cycle_row[0] if cycle_row else None

    def count_incidents(incident_type: str) -> int:
        cursor.execute("""
            SELECT COUNT(*) FROM incidents
            WHERE battery_id = ? AND incident_type = ?
        """, (battery_id, incident_type))
        return int(cursor.fetchone()[0])

    critical_safety_incidents = count_incidents("critical_safety")
    overheating_events = count_incidents("overheating")
    deep_discharge_events = count_incidents("deep_discharge")
    repair_events = count_incidents("repair")
    component_replacement_events = count_incidents("component_replacement")
    accident_events = count_incidents("accident")
    bms_error_events = count_incidents("bms_error")

    conn.close()

    completeness_points = 0
    if soh_percentage is not None:
        completeness_points += 40
    if cycle_count is not None:
        completeness_points += 25
    if battery[0] and battery[1] and battery[2] and battery[3]:
        completeness_points += 20
    if battery[4] is not None:
        completeness_points += 15

    return {
        "soh_percentage": float(soh_percentage) if soh_percentage is not None else 0.0,
        "cycle_count": int(cycle_count) if cycle_count is not None else 0,
        "critical_safety_incidents": critical_safety_incidents,
        "overheating_events": overheating_events,
        "deep_discharge_events": deep_discharge_events,
        "repair_events": repair_events,
        "component_replacement_events": component_replacement_events,
        "accident_events": accident_events,
        "bms_error_events": bms_error_events,
        "data_completeness": completeness_points
    }


def load_rules() -> list:
    if not os.path.exists(RULES_FILE):
        raise FileNotFoundError(f"No se ha encontrado el archivo de reglas: {RULES_FILE}")

    workbook = load_workbook(RULES_FILE, data_only=True)
    sheet = workbook["decision_rules"]
    headers = [cell.value for cell in sheet[1]]
    rules = []

    for row in sheet.iter_rows(min_row=2, values_only=True):
        rule = dict(zip(headers, row))
        if str(rule.get("active", "yes")).lower() == "yes":
            rules.append(rule)

    return sorted(rules, key=lambda rule: int(rule["priority"]))


def evaluate_simple_condition(simple_condition: str, state: dict) -> bool:
    simple_condition = simple_condition.strip()
    operators = [">=", "<=", ">", "<", "="]

    for operator in operators:
        if operator in simple_condition:
            left, right = simple_condition.split(operator, 1)
            variable = left.strip()
            expected = right.strip().strip("'").strip('"')

            if variable not in state:
                return False

            current = state[variable]

            try:
                expected_number = float(expected)
                current_number = float(current)
                if operator == ">=":
                    return current_number >= expected_number
                if operator == "<=":
                    return current_number <= expected_number
                if operator == ">":
                    return current_number > expected_number
                if operator == "<":
                    return current_number < expected_number
                if operator == "=":
                    return current_number == expected_number
            except ValueError:
                if operator == "=":
                    return str(current) == expected
                return False

    return False


def evaluate_condition(condition_expression: str, state: dict) -> bool:
    expression = str(condition_expression).strip()
    if expression.upper() == "TRUE":
        return True

    for condition in expression.split(" AND "):
        if not evaluate_simple_condition(condition, state):
            return False
    return True


def apply_economic_verification(technical_decision: str, battery_id: int, state: dict) -> tuple[str, str, list, dict]:
    """
    Aplica la verificación económica después del filtro técnico.
    La decisión económica solo puede escoger entre rutas técnicamente viables.
    """
    economic_results = calculate_route_values(battery_id, state["soh_percentage"])
    economic_selection = select_best_economic_route(
        technical_decision=technical_decision,
        economic_results=economic_results
    )
    final_decision = economic_selection["final_route"]
    return final_decision, economic_selection["reason"], economic_results, economic_selection


def apply_decision_rules(battery_id: int) -> dict:
    state = get_latest_battery_state(battery_id)
    rules = load_rules()

    for rule in rules:
        if evaluate_condition(rule["condition_expression"], state):
            technical_decision = str(rule["decision"])
            final_decision, economic_check, economic_routes, economic_selection = apply_economic_verification(
                technical_decision, battery_id, state
            )
            return {
                "battery_id": battery_id,
                "technical_decision": technical_decision,
                "decision": final_decision,
                "risk_level": rule["risk_level"],
                "reason": rule["reason"],
                "matched_rule": rule["rule_id"],
                "economic_check": economic_check,
                "economic_routes": economic_routes,
                "economic_selection": economic_selection,
                "state": state
            }

    return {
        "battery_id": battery_id,
        "technical_decision": "technical_review_required",
        "decision": "technical_review_required",
        "risk_level": "medium",
        "reason": "No se ha encontrado ninguna regla aplicable.",
        "matched_rule": "none",
        "economic_check": "No aplica.",
        "economic_routes": [],
        "economic_selection": {},
        "state": state
    }


def save_decision(result: dict):
    conn = get_connection()
    cursor = conn.cursor()
    state = result["state"]

    cursor.execute("""
        INSERT INTO decisions (
            battery_id, decision_date, decision, risk_level, reason, rule_applied,
            economic_check, soh_used, cycle_count_used
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        result["battery_id"],
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        result["decision"],
        result["risk_level"],
        result["reason"],
        result["matched_rule"],
        result["economic_check"],
        state["soh_percentage"],
        state["cycle_count"]
    ))

    conn.commit()
    conn.close()
