from datetime import datetime
import os
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import Optional

from database import create_tables, get_connection
from decision_engine import apply_decision_rules, save_decision
from economics_engine import calculate_route_values, save_economic_evaluation
from soh_engine import calculate_soh_najera_nmc

app = FastAPI(
    title="Herramienta de trazabilidad digital de baterías",
    description="""
Sistema prototipo para registrar baterías de vehículo eléctrico, almacenar información de primera vida,
calcular SoH, aplicar reglas de decisión desde Excel, comparar rutas económicas y generar un pasaporte digital.
""",
    version="1.0.0",
    swagger_ui_parameters={
        "defaultModelsExpandDepth": -1,
        "docExpansion": "none",
        "displayRequestDuration": False,
        "tryItOutEnabled": True,
        "filter": False,
        "syntaxHighlight": False,
    },
)

# Ruta base usada para generar enlaces públicos y QR.
# En local usa http://127.0.0.1:8000. En Render define BASE_URL en variables de entorno.
BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")

os.makedirs("static/qr", exist_ok=True)
os.makedirs("templates", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

create_tables()


@app.get("/app", response_class=HTMLResponse, include_in_schema=False)
def user_app(request: Request):
    return templates.TemplateResponse(request, "index.html")


class BatteryCreate(BaseModel):
    name: str = Field(..., example="Nissan LEAF e+ Battery Pack")
    manufacturer: str = Field("Nissan", example="Nissan")
    model: str = Field("LEAF e+ 62 kWh", example="LEAF e+ 62 kWh")
    chemistry: str = Field("NMC", example="NMC")
    nominal_capacity_kwh: float = Field(62.0, example=62.0)
    useful_capacity_kwh: float = Field(59.0, example=59.0)
    nominal_voltage_v: Optional[float] = Field(350.0, example=350.0)
    weight_kg: Optional[float] = Field(430.0, example=430.0)
    manufacture_date: Optional[str] = Field("2020-01-01", example="2020-01-01")
    manufacturing_country: Optional[str] = Field("Japan", example="Japan")
    status: str = Field("registered", example="registered")


class MaterialCreate(BaseModel):
    battery_id: int = Field(..., example=1)
    material_name: str = Field(..., example="Nickel")
    material_percentage: Optional[float] = Field(None, example=12.5)
    recycled_content_percentage: Optional[float] = Field(None, example=0.0)
    origin_country: Optional[str] = Field(None, example="Indonesia")
    notes: Optional[str] = Field(None, example="Material crítico asociado a química NMC")


class SupplyChainStepCreate(BaseModel):
    battery_id: int = Field(..., example=1)
    step_type: str = Field(..., example="cell_manufacturing")
    country: Optional[str] = Field(None, example="Japan")
    plant_or_location: Optional[str] = Field(None, example="AESC / Envision AESC")
    step_date: Optional[str] = Field(None, example="2020-01-01")
    notes: Optional[str] = Field(None, example="Dato de trazabilidad del caso de estudio")


class SustainabilityCreate(BaseModel):
    battery_id: int = Field(..., example=1)
    carbon_footprint_kgco2eq_per_kwh: Optional[float] = Field(None, example=75.0)
    recycled_content_total_percentage: Optional[float] = Field(None, example=0.0)
    due_diligence_report_url: Optional[str] = Field(None, example="https://www.nissan-global.com/")
    data_source: Optional[str] = Field(None, example="Fuente pública / fabricante")
    last_updated: Optional[str] = Field(None, example="2026-06-15")


class EventCreate(BaseModel):
    battery_id: int = Field(..., example=1)
    event_date: str = Field(..., example="2025-01-01")
    cycle_count: Optional[int] = Field(None, example=1200)
    soh_percent: Optional[float] = Field(None, example=86.0)
    dod_percent: Optional[float] = Field(None, example=70.0)
    temperature_c: Optional[float] = Field(None, example=25.0)
    energy_throughput_kwh: Optional[float] = Field(None, example=50000.0)
    soc_mean: Optional[float] = Field(None, example=0.55)
    c_rate_mean: Optional[float] = Field(None, example=0.5)
    ah_throughput: Optional[float] = Field(None, example=200000.0)
    notes: Optional[str] = Field(None, example="Registro operativo inicial")


class IncidentCreate(BaseModel):
    battery_id: int = Field(..., example=1)
    incident_date: str = Field(..., example="2025-02-01")
    incident_type: str = Field(..., example="overheating")
    severity: str = Field("medium", example="medium")
    resolved: int = Field(0, example=1)
    description: Optional[str] = Field(None, example="Evento térmico puntual registrado por BMS")


class SohCreate(BaseModel):
    battery_id: int = Field(..., example=1)
    calculation_date: str = Field(..., example="2025-03-01")
    soh_percent: float = Field(..., example=86.0)
    method: str = Field("manual", example="manual")
    algorithm_version: str = Field("v0", example="v0")
    notes: Optional[str] = Field(None, example="SoH introducido manualmente")


class SohNajeraInput(BaseModel):
    battery_id: int = Field(..., example=1)
    calculation_date: str = Field(..., example="2025-03-01")
    temperature_c: float = Field(..., example=25.0)
    soc_mean: float = Field(..., example=0.55)
    c_rate_mean: float = Field(..., example=0.5)
    ah_throughput: float = Field(..., example=200000.0)
    time_days: float = Field(..., example=1500.0)
    notes: Optional[str] = Field(None, example="Cálculo NMC con coeficientes de Nájera et al.")


def battery_exists(battery_id: int) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM batteries WHERE id = ?", (battery_id,))
    row = cursor.fetchone()
    conn.close()
    return row is not None


def require_battery(battery_id: int):
    if not battery_exists(battery_id):
        raise HTTPException(status_code=404, detail="Battery not found")


@app.get("/", tags=["Estado del sistema"], summary="Comprobar funcionamiento")
def root():
    return {"message": "API funcionando correctamente", "version": "1.0.0"}


@app.post("/battery", tags=["Baterías"], summary="Registrar batería")
def create_battery(battery: BatteryCreate):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO batteries (
            name, manufacturer, model, chemistry, nominal_capacity_kwh, useful_capacity_kwh,
            nominal_voltage_v, weight_kg, manufacture_date, manufacturing_country, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        battery.name, battery.manufacturer, battery.model, battery.chemistry,
        battery.nominal_capacity_kwh, battery.useful_capacity_kwh, battery.nominal_voltage_v,
        battery.weight_kg, battery.manufacture_date, battery.manufacturing_country, battery.status
    ))
    conn.commit()
    battery_id = cursor.lastrowid
    conn.close()
    return {"message": "Batería registrada correctamente", "id": battery_id, **battery.model_dump()}


@app.get("/battery/{battery_id}", tags=["Baterías"], summary="Consultar batería")
def get_battery(battery_id: int):
    require_battery(battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, manufacturer, model, chemistry, nominal_capacity_kwh, useful_capacity_kwh,
               nominal_voltage_v, weight_kg, manufacture_date, manufacturing_country, status, created_at
        FROM batteries WHERE id = ?
    """, (battery_id,))
    row = cursor.fetchone()
    conn.close()
    return {
        "id": row[0], "name": row[1], "manufacturer": row[2], "model": row[3],
        "chemistry": row[4], "nominal_capacity_kwh": row[5], "useful_capacity_kwh": row[6],
        "nominal_voltage_v": row[7], "weight_kg": row[8], "manufacture_date": row[9],
        "manufacturing_country": row[10], "status": row[11], "created_at": row[12]
    }


@app.get("/batteries", tags=["Baterías"], summary="Consultar baterías registradas")
def get_all_batteries():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, manufacturer, model, chemistry, nominal_capacity_kwh, useful_capacity_kwh, status FROM batteries ORDER BY id")
    rows = cursor.fetchall()
    conn.close()
    batteries = [
        {"id": r[0], "name": r[1], "manufacturer": r[2], "model": r[3], "chemistry": r[4], "nominal_capacity_kwh": r[5], "useful_capacity_kwh": r[6], "status": r[7]}
        for r in rows
    ]
    return {"total_batteries": len(batteries), "batteries": batteries}


@app.post("/material", tags=["Trazabilidad y sostenibilidad"], summary="Registrar material crítico")
def create_material(material: MaterialCreate):
    require_battery(material.battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO battery_materials (battery_id, material_name, material_percentage, recycled_content_percentage, origin_country, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (material.battery_id, material.material_name, material.material_percentage, material.recycled_content_percentage, material.origin_country, material.notes))
    conn.commit()
    material_id = cursor.lastrowid
    conn.close()
    return {"message": "Material registrado correctamente", "material_id": material_id, **material.model_dump()}


@app.get("/materials/{battery_id}", tags=["Trazabilidad y sostenibilidad"], summary="Consultar materiales")
def get_materials(battery_id: int):
    require_battery(battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT material_id, material_name, material_percentage, recycled_content_percentage, origin_country, notes FROM battery_materials WHERE battery_id = ?", (battery_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"battery_id": battery_id, "materials": [
        {"material_id": r[0], "material_name": r[1], "material_percentage": r[2], "recycled_content_percentage": r[3], "origin_country": r[4], "notes": r[5]} for r in rows
    ]}


@app.post("/supply-chain", tags=["Trazabilidad y sostenibilidad"], summary="Registrar etapa de cadena de suministro")
def create_supply_chain_step(step: SupplyChainStepCreate):
    require_battery(step.battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO supply_chain_steps (battery_id, step_type, country, plant_or_location, step_date, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (step.battery_id, step.step_type, step.country, step.plant_or_location, step.step_date, step.notes))
    conn.commit()
    step_id = cursor.lastrowid
    conn.close()
    return {"message": "Etapa registrada correctamente", "step_id": step_id, **step.model_dump()}


@app.get("/supply-chain/{battery_id}", tags=["Trazabilidad y sostenibilidad"], summary="Consultar cadena de suministro")
def get_supply_chain(battery_id: int):
    require_battery(battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT step_id, step_type, country, plant_or_location, step_date, notes FROM supply_chain_steps WHERE battery_id = ? ORDER BY step_id", (battery_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"battery_id": battery_id, "supply_chain": [
        {"step_id": r[0], "step_type": r[1], "country": r[2], "plant_or_location": r[3], "step_date": r[4], "notes": r[5]} for r in rows
    ]}


@app.post("/sustainability", tags=["Trazabilidad y sostenibilidad"], summary="Registrar sostenibilidad")
def create_sustainability(data: SustainabilityCreate):
    require_battery(data.battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO sustainability_data (battery_id, carbon_footprint_kgco2eq_per_kwh, recycled_content_total_percentage, due_diligence_report_url, data_source, last_updated)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (data.battery_id, data.carbon_footprint_kgco2eq_per_kwh, data.recycled_content_total_percentage, data.due_diligence_report_url, data.data_source, data.last_updated))
    conn.commit()
    sustainability_id = cursor.lastrowid
    conn.close()
    return {"message": "Datos de sostenibilidad registrados correctamente", "sustainability_id": sustainability_id, **data.model_dump()}


@app.post("/event", tags=["Primera vida"], summary="Registrar datos de uso")
def create_event(event: EventCreate):
    require_battery(event.battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO events (battery_id, event_date, cycle_count, soh_percent, dod_percent, temperature_c, energy_throughput_kwh, soc_mean, c_rate_mean, ah_throughput, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (event.battery_id, event.event_date, event.cycle_count, event.soh_percent, event.dod_percent, event.temperature_c, event.energy_throughput_kwh, event.soc_mean, event.c_rate_mean, event.ah_throughput, event.notes))
    conn.commit()
    event_id = cursor.lastrowid
    conn.close()
    return {"message": "Datos de uso registrados correctamente", "event_id": event_id, **event.model_dump()}


@app.get("/events/{battery_id}", tags=["Primera vida"], summary="Consultar historial de uso")
def get_events(battery_id: int):
    require_battery(battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT event_id, event_date, cycle_count, soh_percent, dod_percent, temperature_c, energy_throughput_kwh, soc_mean, c_rate_mean, ah_throughput, notes FROM events WHERE battery_id = ? ORDER BY event_date", (battery_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"battery_id": battery_id, "events": [
        {"event_id": r[0], "event_date": r[1], "cycle_count": r[2], "soh_percent": r[3], "dod_percent": r[4], "temperature_c": r[5], "energy_throughput_kwh": r[6], "soc_mean": r[7], "c_rate_mean": r[8], "ah_throughput": r[9], "notes": r[10]} for r in rows
    ]}


@app.post("/incident", tags=["Incidencias"], summary="Registrar incidencia")
def create_incident(incident: IncidentCreate):
    require_battery(incident.battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO incidents (battery_id, incident_date, incident_type, severity, resolved, description)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (incident.battery_id, incident.incident_date, incident.incident_type, incident.severity, incident.resolved, incident.description))
    conn.commit()
    incident_id = cursor.lastrowid
    conn.close()
    return {"message": "Incidencia registrada correctamente", "incident_id": incident_id, **incident.model_dump()}


@app.get("/incidents/{battery_id}", tags=["Incidencias"], summary="Consultar incidencias")
def get_incidents(battery_id: int):
    require_battery(battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT incident_id, incident_date, incident_type, severity, resolved, description FROM incidents WHERE battery_id = ? ORDER BY incident_date", (battery_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"battery_id": battery_id, "incidents": [
        {"incident_id": r[0], "incident_date": r[1], "incident_type": r[2], "severity": r[3], "resolved": r[4], "description": r[5]} for r in rows
    ]}


@app.post("/soh", tags=["Estado de salud"], summary="Registrar SoH manual")
def create_soh_result(soh: SohCreate):
    require_battery(soh.battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO soh_results (battery_id, calculation_date, soh_percent, method, algorithm_version, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (soh.battery_id, soh.calculation_date, soh.soh_percent, soh.method, soh.algorithm_version, soh.notes))
    conn.commit()
    result_id = cursor.lastrowid
    conn.close()
    return {"message": "SoH registrado correctamente", "result_id": result_id, **soh.model_dump()}


@app.post("/soh/najera-nmc", tags=["Estado de salud"], summary="Calcular SoH NMC")
def calculate_soh_nmc(data: SohNajeraInput):
    require_battery(data.battery_id)
    result = calculate_soh_najera_nmc(data.temperature_c, data.soc_mean, data.c_rate_mean, data.ah_throughput, data.time_days)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO soh_results (battery_id, calculation_date, soh_percent, method, algorithm_version, q_loss_percent, cycle_degradation_percent, calendar_degradation_percent, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (data.battery_id, data.calculation_date, result["soh_percent"], "najera_nmc", "v1", result["q_loss_percent"], result["cycle_degradation_percent"], result["calendar_degradation_percent"], data.notes))
    conn.commit()
    result_id = cursor.lastrowid
    conn.close()
    return {"message": "SoH calculado y guardado correctamente", "result_id": result_id, **result}


@app.get("/soh/{battery_id}", tags=["Estado de salud"], summary="Consultar SoH")
def get_soh_results(battery_id: int):
    require_battery(battery_id)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT result_id, calculation_date, soh_percent, method, algorithm_version, q_loss_percent, cycle_degradation_percent, calendar_degradation_percent, notes FROM soh_results WHERE battery_id = ? ORDER BY calculation_date", (battery_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"battery_id": battery_id, "soh_results": [
        {"result_id": r[0], "calculation_date": r[1], "soh_percent": r[2], "method": r[3], "algorithm_version": r[4], "q_loss_percent": r[5], "cycle_degradation_percent": r[6], "calendar_degradation_percent": r[7], "notes": r[8]} for r in rows
    ]}


@app.post("/battery/{battery_id}/economics", tags=["Estimación económica"], summary="Calcular rutas económicas")
def calculate_economics(battery_id: int):
    require_battery(battery_id)
    try:
        results = calculate_route_values(battery_id)
        save_economic_evaluation(battery_id, results)
    except FileNotFoundError as error:
        raise HTTPException(status_code=500, detail=str(error))
    return {"battery_id": battery_id, "routes": results}


@app.post("/battery/{battery_id}/decision", tags=["Motor de decisión"], summary="Calcular destino recomendado")
def create_decision(battery_id: int):
    require_battery(battery_id)
    try:
        result = apply_decision_rules(battery_id)
        if result.get("economic_routes"):
            save_economic_evaluation(battery_id, result["economic_routes"])
        save_decision(result)
    except FileNotFoundError as error:
        raise HTTPException(status_code=500, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Error al aplicar el motor de decisión: {str(error)}")
    return {"message": "Decisión calculada correctamente", **result}




def get_latest_passport_record(battery_id: int) -> dict | None:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT public_token, qr_code_path, generated_at
        FROM passport_records
        WHERE battery_id = ? AND status = 'active'
        ORDER BY generated_at DESC, passport_id DESC
        LIMIT 1
    """, (battery_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    return {
        "public_token": row[0],
        "qr_code_path": row[1],
        "generated_at": row[2],
        "passport_url": f"{BASE_URL}/passport/{row[0]}",
    }


def get_battery_public_summary(battery_id: int) -> dict:
    battery = get_battery(battery_id)

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT soh_percent, calculation_date, method
        FROM soh_results
        WHERE battery_id = ?
        ORDER BY calculation_date DESC, result_id DESC
        LIMIT 1
    """, (battery_id,))
    soh_row = cursor.fetchone()

    if soh_row is None:
        cursor.execute("""
            SELECT soh_percent, event_date, 'event'
            FROM events
            WHERE battery_id = ? AND soh_percent IS NOT NULL
            ORDER BY event_date DESC, event_id DESC
            LIMIT 1
        """, (battery_id,))
        soh_row = cursor.fetchone()

    cursor.execute("""
        SELECT cycle_count
        FROM events
        WHERE battery_id = ? AND cycle_count IS NOT NULL
        ORDER BY event_date DESC, event_id DESC
        LIMIT 1
    """, (battery_id,))
    cycle_row = cursor.fetchone()

    cursor.execute("""
        SELECT decision, risk_level, reason, decision_date
        FROM decisions
        WHERE battery_id = ?
        ORDER BY decision_date DESC, decision_id DESC
        LIMIT 1
    """, (battery_id,))
    decision_row = cursor.fetchone()

    cursor.execute("""
        SELECT public_token, generated_at
        FROM passport_records
        WHERE battery_id = ? AND status = 'active'
        ORDER BY generated_at DESC, passport_id DESC
        LIMIT 1
    """, (battery_id,))
    passport_row = cursor.fetchone()

    conn.close()

    passport_url = f"{BASE_URL}/passport/{passport_row[0]}" if passport_row else None
    return {
        "id": battery["id"],
        "name": battery["name"],
        "manufacturer": battery["manufacturer"],
        "model": battery["model"],
        "chemistry": battery["chemistry"],
        "nominal_capacity_kwh": battery["nominal_capacity_kwh"],
        "useful_capacity_kwh": battery["useful_capacity_kwh"],
        "manufacturing_country": battery["manufacturing_country"],
        "latest_soh_percent": round(float(soh_row[0]), 2) if soh_row and soh_row[0] is not None else None,
        "latest_soh_date": soh_row[1] if soh_row else None,
        "latest_cycle_count": cycle_row[0] if cycle_row else None,
        "final_decision": decision_row[0] if decision_row else None,
        "risk_level": decision_row[1] if decision_row else None,
        "decision_reason": decision_row[2] if decision_row else None,
        "decision_date": decision_row[3] if decision_row else None,
        "passport_url": passport_url,
        "passport_token": passport_row[0] if passport_row else None,
        "passport_generated_at": passport_row[1] if passport_row else None,
    }


@app.get("/app/batteries-summary", include_in_schema=False)
def get_batteries_summary_for_app():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM batteries ORDER BY id")
    rows = cursor.fetchall()
    conn.close()
    batteries = [get_battery_public_summary(row[0]) for row in rows]
    return {"total_batteries": len(batteries), "batteries": batteries}


DECISION_LABELS = {
    "ev_second_life_direct": "Segunda vida directa en vehículo eléctrico",
    "second_life_direct": "Segunda vida directa",
    "ev_reconditioning": "Reacondicionamiento para vehículo eléctrico",
    "stationary_storage_reconditioning": "Reacondicionamiento para almacenamiento energético",
    "technical_review_required": "Revisión técnica requerida",
    "recycling": "Reciclaje",
    "direct_disposal": "Disposición final autorizada",
    "final_disposal": "Disposición final autorizada",
    "not_safe_special_treatment": "Gestión especial por seguridad",
}


def pretty_decision(value: str | None) -> str:
    if not value:
        return "Pendiente"
    return DECISION_LABELS.get(value, value)


def latest_economic_selection_from_db(battery_id: int) -> dict | None:
    """Devuelve la fila económica asociada a la última decisión final, si existe."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT decision
        FROM decisions
        WHERE battery_id = ?
        ORDER BY decision_date DESC, decision_id DESC
        LIMIT 1
    """, (battery_id,))
    decision_row = cursor.fetchone()
    if not decision_row:
        conn.close()
        return None

    final_route = decision_row[0]
    cursor.execute("""
        SELECT route, soh_used, capacity_remaining_kwh, income_total_eur, cost_total_eur, net_benefit_eur, evaluation_date
        FROM economic_evaluations
        WHERE battery_id = ? AND route = ?
        ORDER BY evaluation_date DESC, evaluation_id DESC
        LIMIT 1
    """, (battery_id, final_route))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    return {
        "route": row[0],
        "route_label": pretty_decision(row[0]),
        "soh_used": row[1],
        "capacity_remaining_kwh": row[2],
        "income_total_eur": row[3],
        "cost_total_eur": row[4],
        "net_benefit_eur": row[5],
        "evaluation_date": row[6],
    }


@app.post("/battery/{battery_id}/passport/generate", tags=["Pasaporte digital"], summary="Generar pasaporte y QR")
def generate_passport_record(battery_id: int):
    require_battery(battery_id)
    token = str(uuid.uuid4())
    passport_url = f"{BASE_URL}/passport/{token}"
    qr_path = None

    try:
        import qrcode
        os.makedirs("static/qr", exist_ok=True)
        qr_path = f"static/qr/passport_{battery_id}_{token[:8]}.png"
        img = qrcode.make(passport_url)
        img.save(qr_path)
    except Exception:
        qr_path = None

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO passport_records (battery_id, public_token, qr_code_path) VALUES (?, ?, ?)", (battery_id, token, qr_path))
    conn.commit()
    conn.close()
    return {
        "message": "Pasaporte generado correctamente",
        "battery_id": battery_id,
        "public_token": token,
        "passport_url": passport_url,
        "qr_code_path": qr_path,
        "qr_public_path": f"/{qr_path}" if qr_path else None
    }


def build_passport(battery_id: int) -> dict:
    battery = get_battery(battery_id)
    materials = get_materials(battery_id)["materials"]
    supply_chain = get_supply_chain(battery_id)["supply_chain"]
    events = get_events(battery_id)["events"]
    incidents = get_incidents(battery_id)["incidents"]
    soh = get_soh_results(battery_id)["soh_results"]

    latest_decision = None
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT decision, risk_level, reason, rule_applied, economic_check, soh_used, cycle_count_used, decision_date
        FROM decisions WHERE battery_id = ? ORDER BY decision_date DESC, decision_id DESC LIMIT 1
    """, (battery_id,))
    row = cursor.fetchone()
    if row:
        latest_decision = {
            "decision": row[0], "risk_level": row[1], "reason": row[2], "rule_applied": row[3],
            "economic_check": row[4], "soh_used": row[5], "cycle_count_used": row[6], "decision_date": row[7]
        }

    cursor.execute("""
        SELECT carbon_footprint_kgco2eq_per_kwh, recycled_content_total_percentage, due_diligence_report_url, data_source, last_updated
        FROM sustainability_data WHERE battery_id = ? ORDER BY sustainability_id DESC LIMIT 1
    """, (battery_id,))
    srow = cursor.fetchone()
    sustainability = None
    if srow:
        sustainability = {
            "carbon_footprint_kgco2eq_per_kwh": srow[0], "recycled_content_total_percentage": srow[1],
            "due_diligence_report_url": srow[2], "data_source": srow[3], "last_updated": srow[4]
        }
    conn.close()

    latest_event = events[-1] if events else None
    latest_soh = soh[-1] if soh else None
    economic_selection = latest_economic_selection_from_db(battery_id)
    passport_record = get_latest_passport_record(battery_id)

    return {
        "passport_type": "digital_battery_passport_prototype",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "passport_record": passport_record,
        "battery": battery,
        "materials": materials,
        "supply_chain": supply_chain,
        "sustainability": sustainability,
        "first_life_summary": {
            "total_events": len(events),
            "latest_event": latest_event,
            "latest_soh": latest_soh,
            "latest_cycle_count": latest_event.get("cycle_count") if latest_event else None,
            "incidents": incidents,
            "soh_results": soh,
        },
        "decision": latest_decision,
        "decision_label": pretty_decision(latest_decision.get("decision") if latest_decision else None),
        "economic_selection": economic_selection,
        "economic_route_label": pretty_decision(economic_selection.get("route") if economic_selection else None),
    }


@app.get("/battery/{battery_id}/passport", tags=["Pasaporte digital"], summary="Consultar pasaporte por ID")
def get_passport_by_id(battery_id: int):
    require_battery(battery_id)
    return build_passport(battery_id)


def get_battery_id_from_public_token(public_token: str) -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT battery_id FROM passport_records WHERE public_token = ? AND status = 'active'", (public_token,))
    row = cursor.fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Passport not found")
    return int(row[0])


@app.get("/passport/{public_token}", response_class=HTMLResponse, tags=["Pasaporte digital"], summary="Consultar pasaporte público en HTML")
def get_passport_by_token(public_token: str, request: Request):
    battery_id = get_battery_id_from_public_token(public_token)
    passport = build_passport(battery_id)
    return templates.TemplateResponse(request, "passport.html", {"passport": passport})


@app.get("/passport/{public_token}/json", tags=["Pasaporte digital"], summary="Consultar pasaporte público en JSON")
def get_passport_by_token_json(public_token: str):
    battery_id = get_battery_id_from_public_token(public_token)
    return build_passport(battery_id)
