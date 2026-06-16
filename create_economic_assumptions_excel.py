import os
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

os.makedirs("data", exist_ok=True)
file_path = "data/economic_assumptions.xlsx"

headers = [
    "route", "target_soh_percent", "unit_value_eur_per_kwh", "material_value_eur",
    "review_cost_eur", "repair_cost_eur", "reconditioning_cost_eur",
    "bms_adaptation_cost_eur", "balancing_cost_eur", "recycling_cost_eur",
    "disposal_cost_eur", "transport_cost_eur", "active", "notes"
]

routes = [
    ["second_life_direct", "", 80, 0, 200, 0, 0, 0, 0, 0, 0, 200, "yes", "Ruta simple: revisión y transporte. Usa SoH actual."],
    ["ev_reconditioning", 85, 80, 0, 200, 1500, 1200, 0, 0, 0, 0, 200, "yes", "Ruta de mayor exigencia técnica para reutilización en vehículo eléctrico."],
    ["stationary_storage_reconditioning", 85, 70, 0, 200, 1500, 1200, 0, 0, 0, 0, 200, "yes", "Ruta de segunda vida para almacenamiento energético estacionario."],
    ["recycling", "", 0, 0, 200, 0, 0, 0, 0, 590, 0, 200, "yes", "Ruta de reciclaje con coste neto conservador."],
    ["direct_disposal", "", 0, 0, 200, 0, 0, 0, 0, 0, 295, 200, "yes", "Gestión final autorizada sin valorización funcional."],
]

workbook = Workbook()
sheet = workbook.active
sheet.title = "economic_routes"
sheet.append(headers)
for route in routes:
    sheet.append(route)

for column_cells in sheet.columns:
    width = min(max(len(str(cell.value)) if cell.value is not None else 0 for cell in column_cells) + 2, 70)
    sheet.column_dimensions[get_column_letter(column_cells[0].column)].width = width

workbook.save(file_path)
print(f"Archivo creado correctamente: {file_path}")
