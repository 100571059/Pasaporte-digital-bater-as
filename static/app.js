function el(id) {
    return document.getElementById(id);
}

function value(id) {
    const element = el(id);
    if (!element) return null;
    const raw = element.value;
    if (raw === "") return null;
    if (element.type === "number") return Number(raw);
    if (element.tagName === "SELECT" && (id === "resolved")) return Number(raw);
    return raw;
}

function activeBatteryId() {
    const id = Number(el("global_battery_id").value);
    return Number.isFinite(id) && id > 0 ? id : null;
}

function setActiveBatteryId(id) {
    el("global_battery_id").value = id;
    copyActiveIdToForms();
    showMessage("battery_result", "info", `Batería ID ${id} seleccionada como batería activa.`);
}

function copyActiveIdToForms() {
    const id = activeBatteryId();
    ["event_battery_id", "incident_battery_id", "soh_battery_id"].forEach(field => {
        const element = el(field);
        if (element && id) element.value = id;
    });
}

function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function formatNumber(value, decimals = 2) {
    if (value === null || value === undefined || value === "") return "Pendiente";
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return number.toLocaleString("es-ES", { maximumFractionDigits: decimals, minimumFractionDigits: 0 });
}

const decisionLabels = {
    ev_second_life_direct: "Segunda vida directa en vehículo eléctrico",
    second_life_direct: "Segunda vida directa",
    ev_reconditioning: "Reacondicionamiento para vehículo eléctrico",
    stationary_storage_reconditioning: "Reacondicionamiento para almacenamiento energético",
    technical_review_required: "Revisión técnica requerida",
    recycling: "Reciclaje",
    direct_disposal: "Disposición final autorizada",
    final_disposal: "Disposición final autorizada",
    not_safe_special_treatment: "Gestión especial por seguridad"
};

function decisionLabel(value) {
    if (!value) return "Pendiente";
    return decisionLabels[value] || value;
}

function showMessage(targetId, type, html, technicalData = null) {
    const container = el(targetId);
    if (!container) return;
    const details = technicalData ? `
        <details class="technical-details">
            <summary>Ver detalles técnicos</summary>
            <pre>${escapeHtml(JSON.stringify(technicalData, null, 2))}</pre>
        </details>` : "";
    container.innerHTML = `<div class="message ${type}">${html}</div>${details}`;
}

async function api(path, method = "GET", body = null) {
    const options = { method, headers: {} };
    if (body !== null) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }
    const response = await fetch(path, options);
    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await response.json() : await response.text();
    if (!response.ok) throw data;
    return data;
}

function validateBatteryIdOrShow(targetId) {
    const id = activeBatteryId();
    if (!id) {
        showMessage(targetId, "error", "Introduce o selecciona primero un ID de batería válido.");
        return null;
    }
    return id;
}

async function createBattery() {
    try {
        const body = {
            name: value("name"),
            manufacturer: value("manufacturer"),
            model: value("model"),
            chemistry: value("chemistry"),
            nominal_capacity_kwh: value("nominal_capacity_kwh"),
            useful_capacity_kwh: value("useful_capacity_kwh"),
            nominal_voltage_v: value("nominal_voltage_v"),
            weight_kg: value("weight_kg"),
            manufacture_date: value("manufacture_date"),
            manufacturing_country: value("manufacturing_country"),
            status: "registered"
        };
        const data = await api("/battery", "POST", body);
        setActiveBatteryId(data.id);
        showMessage(
            "battery_result",
            "success",
            `<strong>Batería registrada correctamente.</strong><br>ID asignado: <strong>${data.id}</strong><br>Modelo: ${escapeHtml(data.model)} · Fabricante: ${escapeHtml(data.manufacturer)}`,
            data
        );
        await loadBatteriesTable();
    } catch (error) {
        showMessage("battery_result", "error", "No se ha podido registrar la batería. Revisa los campos introducidos.", error);
    }
}

async function loadBatteriesTable() {
    const container = el("batteries_table_container");
    if (!container) return;
    try {
        const data = await api("/app/batteries-summary");
        if (!data.batteries || data.batteries.length === 0) {
            container.className = "table-container empty-state";
            container.innerHTML = "Todavía no hay baterías registradas.";
            return;
        }

        container.className = "table-container";
        const rows = data.batteries.map(battery => {
            const passportCell = battery.passport_url
                ? `<a class="table-link" href="${escapeHtml(battery.passport_url)}" target="_blank" rel="noopener">Ver pasaporte</a>`
                : `<span class="muted">Sin pasaporte</span>`;
            return `
                <tr>
                    <td><strong>ID ${battery.id}</strong></td>
                    <td>${escapeHtml(battery.name)}</td>
                    <td>${escapeHtml(battery.model)}</td>
                    <td>${escapeHtml(battery.manufacturer)}</td>
                    <td>${battery.latest_soh_percent !== null ? `${formatNumber(battery.latest_soh_percent)} %` : "Pendiente"}</td>
                    <td><span class="badge">${escapeHtml(decisionLabel(battery.final_decision))}</span></td>
                    <td>${passportCell}</td>
                    <td><button class="mini" onclick="setActiveBatteryId(${battery.id})">Seleccionar</button></td>
                </tr>`;
        }).join("");

        container.innerHTML = `
            <table class="battery-table">
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Nombre</th>
                        <th>Modelo/tipo</th>
                        <th>Fabricante/proveedor</th>
                        <th>SoH reciente</th>
                        <th>Decisión final</th>
                        <th>Pasaporte</th>
                        <th>Acción</th>
                    </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>`;
    } catch (error) {
        container.className = "table-container empty-state error-text";
        container.textContent = "No se ha podido cargar el listado de baterías.";
    }
}

async function createEvent() {
    try {
        const body = {
            battery_id: value("event_battery_id"),
            event_date: value("event_date"),
            cycle_count: value("cycle_count"),
            soh_percent: value("soh_percent"),
            dod_percent: value("dod_percent"),
            temperature_c: value("temperature_c"),
            energy_throughput_kwh: value("energy_throughput_kwh"),
            soc_mean: value("soc_mean"),
            c_rate_mean: value("c_rate_mean"),
            ah_throughput: value("ah_throughput"),
            notes: "Registro creado desde la interfaz de usuario"
        };
        const data = await api("/event", "POST", body);
        showMessage(
            "event_result",
            "success",
            `<strong>Datos de primera vida registrados correctamente.</strong><br>Evento ID: <strong>${data.event_id}</strong><br>Ciclos: ${formatNumber(data.cycle_count, 0)} · SoH manual: ${data.soh_percent !== null ? `${formatNumber(data.soh_percent)} %` : "no indicado"}`,
            data
        );
        await loadBatteriesTable();
    } catch (error) {
        showMessage("event_result", "error", "No se han podido registrar los datos de primera vida. Revisa el ID de batería y los campos obligatorios.", error);
    }
}

async function createIncident() {
    try {
        const body = {
            battery_id: value("incident_battery_id"),
            incident_date: value("incident_date"),
            incident_type: value("incident_type"),
            severity: value("severity"),
            resolved: value("resolved"),
            description: value("incident_description")
        };
        const data = await api("/incident", "POST", body);
        showMessage(
            "incident_result",
            "success",
            `<strong>Incidencia registrada correctamente.</strong><br>Tipo: ${escapeHtml(data.incident_type)} · Severidad: ${escapeHtml(data.severity)}`,
            data
        );
    } catch (error) {
        showMessage("incident_result", "error", "No se ha podido registrar la incidencia. Revisa el ID de batería y la fecha.", error);
    }
}

async function calculateSoh() {
    try {
        const body = {
            battery_id: value("soh_battery_id"),
            calculation_date: value("calculation_date"),
            temperature_c: value("soh_temperature_c"),
            soc_mean: value("soh_soc_mean"),
            c_rate_mean: value("soh_c_rate_mean"),
            ah_throughput: value("soh_ah_throughput"),
            time_days: value("time_days"),
            notes: "Cálculo realizado desde la interfaz de usuario"
        };
        const data = await api("/soh/najera-nmc", "POST", body);
        showMessage(
            "soh_result",
            "success",
            `<strong>El SoH calculado es ${formatNumber(data.soh_percent)} %.</strong><br>Pérdida estimada total: ${formatNumber(data.q_loss_percent)} %`,
            data
        );
        await loadBatteriesTable();
    } catch (error) {
        showMessage("soh_result", "error", "No se ha podido calcular el SoH. Revisa que todos los campos estén completos y que el ID exista.", error);
    }
}

function renderEconomicRoutes(routes) {
    if (!routes || routes.length === 0) return "No hay rutas económicas calculadas.";
    const rows = routes.map(route => `
        <tr>
            <td>${escapeHtml(decisionLabel(route.route))}</td>
            <td>${formatNumber(route.capacity_remaining_kwh)} kWh</td>
            <td>${formatNumber(route.income_total_eur)} €</td>
            <td>${formatNumber(route.cost_total_eur)} €</td>
            <td><strong>${formatNumber(route.net_benefit_eur)} €</strong></td>
        </tr>`).join("");
    return `
        <table class="mini-table">
            <thead><tr><th>Ruta</th><th>Capacidad</th><th>Ingresos</th><th>Costes</th><th>Beneficio neto</th></tr></thead>
            <tbody>${rows}</tbody>
        </table>`;
}

async function calculateEconomics() {
    const id = validateBatteryIdOrShow("decision_result");
    if (!id) return;
    try {
        const data = await api(`/battery/${id}/economics`, "POST");
        showMessage(
            "decision_result",
            "info",
            `<strong>Comparación económica calculada.</strong><br>${renderEconomicRoutes(data.routes)}`,
            data
        );
    } catch (error) {
        showMessage("decision_result", "error", "No se ha podido calcular la comparación económica. Comprueba que exista SoH o datos suficientes.", error);
    }
}

async function calculateDecision() {
    const id = validateBatteryIdOrShow("decision_result");
    if (!id) return;
    try {
        const data = await api(`/battery/${id}/decision`, "POST");
        const selection = data.economic_selection || {};
        const technicalDecision = decisionLabel(data.technical_decision);
        const finalDecision = decisionLabel(data.decision);
        const bestBenefit = selection.best_net_benefit_eur !== undefined && selection.best_net_benefit_eur !== null
            ? `${formatNumber(selection.best_net_benefit_eur)} €`
            : "No aplica";

        showMessage(
            "decision_result",
            "success",
            `<strong>Decisión calculada correctamente.</strong><br>
             Decisión técnica: <strong>${escapeHtml(technicalDecision)}</strong><br>
             Decisión final tras verificación económica: <strong>${escapeHtml(finalDecision)}</strong><br>
             Beneficio neto seleccionado: <strong>${bestBenefit}</strong><br>
             Riesgo: ${escapeHtml(data.risk_level || "Pendiente")} · Regla aplicada: ${escapeHtml(data.matched_rule || "-")}`,
            data
        );
        await loadBatteriesTable();
    } catch (error) {
        showMessage("decision_result", "error", "No se ha podido calcular la decisión. Revisa que existan datos mínimos de SoH/ciclos o que los Excel estén disponibles.", error);
    }
}

async function generatePassport() {
    const id = validateBatteryIdOrShow("passport_result");
    if (!id) return;
    try {
        const data = await api(`/battery/${id}/passport/generate`, "POST");
        const qrContainer = el("qr_container");
        qrContainer.innerHTML = "";
        if (data.qr_public_path) {
            const img = document.createElement("img");
            img.src = data.qr_public_path;
            img.alt = "Código QR del pasaporte";
            qrContainer.appendChild(img);
        }
        showMessage(
            "passport_result",
            "success",
            `<strong>Pasaporte generado correctamente.</strong><br>
             Puedes verlo aquí: <a href="${escapeHtml(data.passport_url)}" target="_blank" rel="noopener">abrir pasaporte digital</a>`,
            data
        );
        await loadBatteriesTable();
    } catch (error) {
        showMessage("passport_result", "error", "No se ha podido generar el pasaporte. Revisa que la batería exista.", error);
    }
}

async function viewPassport() {
    const id = validateBatteryIdOrShow("passport_result");
    if (!id) return;
    try {
        const data = await api(`/battery/${id}/passport`);
        const record = data.passport_record;
        if (record && record.passport_url) {
            showMessage(
                "passport_result",
                "info",
                `<strong>Pasaporte encontrado.</strong><br>
                 Batería: ${escapeHtml(data.battery.name)} · Modelo: ${escapeHtml(data.battery.model)}<br>
                 <a href="${escapeHtml(record.passport_url)}" target="_blank" rel="noopener">Abrir vista pública del pasaporte</a>`,
                data
            );
        } else {
            showMessage(
                "passport_result",
                "info",
                `<strong>La batería existe, pero todavía no tiene pasaporte público generado.</strong><br>Usa el botón “Generar pasaporte y QR”.`,
                data
            );
        }
    } catch (error) {
        showMessage("passport_result", "error", "No se ha podido consultar el pasaporte por ID.", error);
    }
}

window.addEventListener("DOMContentLoaded", async () => {
    copyActiveIdToForms();
    await loadBatteriesTable();
});
