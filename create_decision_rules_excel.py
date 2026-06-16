import os
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

os.makedirs("data", exist_ok=True)
file_path = "data/decision_rules.xlsx"

headers = ["rule_id", "priority", "condition_expression", "decision", "risk_level", "reason", "active"]

rules = [
    ["R001", 1, "data_completeness < 80", "technical_review_required", "medium", "Faltan datos críticos para tomar una decisión fiable.", "yes"],
    ["R002", 2, "critical_safety_incidents > 0", "not_safe_special_treatment", "high", "Existe una incidencia crítica de seguridad; la batería no debe destinarse automáticamente a segunda vida.", "yes"],
    ["R003", 3, "accident_events > 0", "technical_review_required", "high", "Existe un accidente registrado; requiere revisión técnica antes de reutilización.", "yes"],
    ["R004", 4, "soh_percentage < 60", "recycling", "high", "El SoH es demasiado bajo para justificar reutilización funcional.", "yes"],
    ["R005", 5, "soh_percentage >= 60 AND soh_percentage < 70 AND repair_events > 0", "recycling", "high", "SoH bajo combinado con reparaciones previas; baja fiabilidad para segunda vida.", "yes"],
    ["R006", 6, "soh_percentage >= 60 AND soh_percentage < 70 AND deep_discharge_events > 3", "recycling", "high", "SoH bajo combinado con descargas profundas repetidas.", "yes"],
    ["R007", 7, "soh_percentage >= 60 AND soh_percentage < 70", "technical_review_required", "medium", "Zona baja de SoH; solo se acepta tras revisión técnica adicional.", "yes"],
    ["R008", 8, "soh_percentage >= 70 AND soh_percentage < 75 AND repair_events = 0 AND critical_safety_incidents = 0", "stationary_storage_reconditioning", "medium", "La batería no es óptima para automoción, pero puede ser viable para almacenamiento estacionario.", "yes"],
    ["R009", 9, "soh_percentage >= 70 AND soh_percentage < 75 AND repair_events > 1", "recycling", "high", "SoH medio-bajo con reparaciones repetidas; baja viabilidad para segunda vida.", "yes"],
    ["R010", 10, "soh_percentage >= 70 AND soh_percentage < 75 AND repair_events = 1", "technical_review_required", "medium", "SoH medio-bajo con una reparación previa; requiere revisión antes de asignar destino.", "yes"],
    ["R011", 11, "soh_percentage >= 75 AND soh_percentage < 80 AND repair_events = 0", "stationary_storage_reconditioning", "medium", "SoH aceptable para uso menos exigente; recomendable para almacenamiento estacionario.", "yes"],
    ["R012", 12, "soh_percentage >= 75 AND soh_percentage < 80 AND repair_events = 1", "stationary_storage_reconditioning", "medium", "Una reparación puntual no bloquea la segunda vida estacionaria, pero impide uso directo en vehículo.", "yes"],
    ["R013", 13, "soh_percentage >= 75 AND soh_percentage < 80 AND repair_events > 1", "technical_review_required", "medium", "Reparaciones repetidas con SoH inferior al 80%; requiere diagnóstico adicional.", "yes"],
    ["R014", 14, "soh_percentage >= 80 AND soh_percentage < 85 AND repair_events = 0 AND cycle_count < 2500", "ev_reconditioning", "low", "SoH alto, apto para reacondicionamiento orientado a vehículo eléctrico.", "yes"],
    ["R015", 15, "soh_percentage >= 80 AND soh_percentage < 85 AND repair_events > 0", "stationary_storage_reconditioning", "medium", "SoH alto con reparaciones previas; se recomienda destino estacionario o revisión antes de automoción.", "yes"],
    ["R016", 16, "soh_percentage >= 80 AND soh_percentage < 85 AND overheating_events > 0", "technical_review_required", "medium", "Evento térmico registrado; no debe asignarse segunda vida directa.", "yes"],
    ["R017", 17, "soh_percentage >= 80 AND soh_percentage < 85 AND cycle_count >= 2500", "technical_review_required", "medium", "Número elevado de ciclos; requiere revisión aunque el SoH sea aceptable.", "yes"],
    ["R018", 18, "soh_percentage >= 85 AND cycle_count < 2500 AND repair_events = 0 AND overheating_events = 0 AND deep_discharge_events = 0 AND critical_safety_incidents = 0", "second_life_direct", "low", "SoH elevado, ciclos moderados y sin incidencias; apta para segunda vida directa.", "yes"],
    ["R019", 19, "soh_percentage >= 85 AND repair_events > 0", "ev_reconditioning", "medium", "SoH elevado, pero con reparaciones previas; requiere reacondicionamiento.", "yes"],
    ["R020", 20, "soh_percentage >= 85 AND overheating_events > 0", "technical_review_required", "medium", "El historial térmico impide una decisión directa, aunque el SoH sea elevado.", "yes"],
    ["R021", 21, "soh_percentage >= 85 AND deep_discharge_events > 3", "technical_review_required", "medium", "Descargas profundas repetidas; posible degradación no reflejada por el SoH.", "yes"],
    ["R022", 22, "soh_percentage >= 85 AND cycle_count >= 2500", "technical_review_required", "medium", "SoH alto, pero número de ciclos elevado; debe comprobarse vida útil restante.", "yes"],
    ["R023", 23, "soh_percentage < 80 AND repair_events > 0 AND cycle_count >= 2500", "recycling", "high", "Combinación desfavorable de SoH inferior al 80%, ciclos altos y reparaciones previas.", "yes"],
    ["R024", 24, "overheating_events > 0 AND repair_events > 0", "technical_review_required", "medium", "La combinación de evento térmico y reparación aumenta la incertidumbre técnica.", "yes"],
    ["R025", 25, "TRUE", "technical_review_required", "medium", "Regla de seguridad por defecto: si ninguna regla concluyente aplica, se requiere revisión técnica.", "yes"],
]

workbook = Workbook()
sheet = workbook.active
sheet.title = "decision_rules"
sheet.append(headers)
for rule in rules:
    sheet.append(rule)

for column_cells in sheet.columns:
    width = min(max(len(str(cell.value)) if cell.value is not None else 0 for cell in column_cells) + 2, 90)
    sheet.column_dimensions[get_column_letter(column_cells[0].column)].width = width

workbook.save(file_path)
print(f"Archivo creado correctamente: {file_path}")
