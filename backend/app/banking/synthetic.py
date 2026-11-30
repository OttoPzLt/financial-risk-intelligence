"""Generador reproducible de datos bancarios SINTETICOS (semilla fija).

Ningun dato corresponde a personas o entidades reales. Los nombres se arman combinando
listas genericas. Se generan clientes con perfiles transaccionales distintos y se inyectan
escenarios ilicitos simulados (etiqueta ``is_fraud_label``) y atipicos LEGITIMOS (para que
existan falsos positivos realistas):

* ``toma_de_cuenta``     : dispositivo nuevo, madrugada, transferencia grande al exterior.
* ``estructuracion``     : varios depositos en efectivo justo bajo el umbral de reporte.
* ``fondos_de_paso``     : recibe un monto alto y lo reenvia (90-110 %) en < 48 h (mula).
* ``pais_alto_riesgo``   : transferencias a jurisdicciones de alto riesgo.
* ``rafaga_pagos``       : rafaga de pagos pequenos seguida de uno grande (prueba de tarjeta).
* ``atipico_legitimo``   : compra/deposito grande pero legitimo (bono, venta de vehiculo).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd

SEED = 20240611
GTQ_PER_USD = 7.65  # tipo de cambio fijo SOLO para la simulacion
REPORT_THRESHOLD_USD = 10_000

FIRST = ["Ana", "Luis", "Maria", "Carlos", "Sofia", "Jorge", "Lucia", "Diego", "Elena", "Pablo", "Carmen", "Mario",
         "Rosa", "Andres", "Julia", "Hector", "Paula", "Raul", "Marta", "Oscar", "Claudia", "Ivan", "Gloria", "Ruben"]
LAST = ["Lopez", "Perez", "Garcia", "Morales", "Castillo", "Hernandez", "Ramirez", "Cruz", "Juarez", "Mendez",
        "Ortiz", "Reyes", "Flores", "Vasquez", "Rojas", "Sandoval", "Estrada", "Cifuentes", "Barrios", "Coronado"]
COMPANY = ["Comercial", "Distribuidora", "Servicios", "Agroindustrias", "Importadora", "Inversiones", "Tecnologia"]
REGIONS = ["Guatemala", "Quetzaltenango", "Escuintla", "Sacatepequez", "Alta Verapaz", "Peten", "Izabal", "Huehuetenango"]
HIGH_RISK = ["KP", "IR", "MM"]
FOREIGN_OK = ["US", "MX", "SV", "HN", "CR", "ES", "PA", "CO"]

# perfil: (peso, tipo, ocupaciones, ingreso_mensual_gtq (media log), txns/mes, monto_medio_gtq, prob_internacional, prob_efectivo)
PROFILES = {
    "asalariado": (0.38, "persona", ["Empleado administrativo", "Docente", "Enfermero", "Tecnico"], 9.0, 2.2, 650, 0.02, 0.15),
    "profesional": (0.17, "persona", ["Medico", "Abogado", "Ingeniero", "Contador"], 10.1, 3.2, 1500, 0.08, 0.10),
    "comerciante": (0.17, "persona", ["Comerciante", "Transportista", "Agricultor"], 9.6, 5.0, 1900, 0.04, 0.45),
    "pyme": (0.13, "empresa", ["Comercio", "Servicios", "Manufactura"], 11.3, 7.5, 6500, 0.12, 0.25),
    "estudiante": (0.08, "persona", ["Estudiante"], 7.6, 1.2, 220, 0.01, 0.20),
    "jubilado": (0.07, "persona", ["Jubilado"], 8.6, 1.0, 520, 0.03, 0.30),
}


def generate(n_customers: int = 700, months: int = 12, end: date | None = None, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    end = end or date(2026, 10, 31)  # fecha fija => resultados reproducibles
    start = end - timedelta(days=30 * months)
    names = list(PROFILES)
    weights = np.array([PROFILES[n][0] for n in names])
    seg = rng.choice(names, size=n_customers, p=weights / weights.sum())

    customers = []
    for i, s in enumerate(seg):
        _, ctype, occs, inc_mu, *_ = PROFILES[s]
        if ctype == "empresa":
            name = f"{rng.choice(COMPANY)} {rng.choice(LAST)} S.A. (ficticia)"
        else:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)} {rng.choice(LAST)} (ficticio)"
        is_pep = bool(rng.random() < 0.02)
        kyc = "reforzado" if is_pep or ctype == "empresa" and rng.random() < 0.3 else rng.choice(["basico", "estandar"], p=[0.35, 0.65])
        age_days = int(rng.integers(20, 3650))
        customers.append({
            "code": f"CL{i + 1:05d}", "full_name": name, "customer_type": ctype, "occupation": str(rng.choice(occs)),
            "monthly_income": round(float(np.exp(rng.normal(inc_mu, 0.35))), 2), "kyc_level": str(kyc),
            "declared_risk": "alto" if is_pep else str(rng.choice(["bajo", "medio"], p=[0.75, 0.25])),
            "is_pep": is_pep, "region": str(rng.choice(REGIONS)), "opened_at": end - timedelta(days=age_days),
            "_profile": s,
        })
    cdf = pd.DataFrame(customers)

    txns: list[dict] = []
    span_seconds = int((end - start).days * 86400)
    base_ts = datetime(start.year, start.month, start.day, tzinfo=UTC)

    for ci, c in cdf.iterrows():
        _, _, _, _, per_month, amt, p_int, p_cash = PROFILES[c["_profile"]]
        opened = max(pd.Timestamp(c["opened_at"]).date(), start)
        active_days = (end - opened).days
        if active_days <= 0:
            continue
        n = rng.poisson(per_month * active_days / 30)
        devices = [f"D{ci:05d}{k}" for k in range(int(rng.integers(1, 3)))]
        offs = np.sort(rng.integers(0, active_days * 86400, size=n))
        for off in offs:
            ts = datetime(opened.year, opened.month, opened.day, tzinfo=UTC) + timedelta(seconds=int(off))
            # hora del dia realista (Guatemala UTC-6): concentrada en horario laboral
            hour_local = int(np.clip(rng.normal(13, 3.5), 6, 22))
            ts = ts.replace(hour=(hour_local + 6) % 24, minute=int(rng.integers(0, 60)))
            ttype = rng.choice(["deposito", "retiro", "transferencia_enviada", "transferencia_recibida", "pago"],
                               p=[0.22, 0.16, 0.2, 0.17, 0.25])
            channel = "agencia" if ttype in ("deposito", "retiro") and rng.random() < p_cash * 1.5 else str(
                rng.choice(["app", "web", "atm", "agencia"], p=[0.5, 0.2, 0.15, 0.15]))
            intl = ttype.startswith("transferencia") and rng.random() < p_int
            txns.append({
                "customer_idx": ci, "ts": ts, "txn_type": str(ttype),
                "amount": round(float(np.exp(rng.normal(np.log(amt), 0.8))), 2),
                "currency": "GTQ" if rng.random() > 0.08 else "USD", "channel": channel,
                "counterparty": f"CP{int(rng.integers(1, 5000)):05d}" if ttype.startswith("transferencia") or ttype == "pago" else None,
                "counterparty_country": str(rng.choice(FOREIGN_OK)) if intl else "GT",
                "device_id": str(rng.choice(devices)) if channel in ("app", "web") else None,
                "is_fraud_label": False, "scenario": None,
            })

    def pick_customers(k: int, profiles: list[str] | None = None) -> np.ndarray:
        pool = cdf.index[cdf["_profile"].isin(profiles)] if profiles else cdf.index
        return rng.choice(pool, size=min(k, len(pool)), replace=False)

    def rand_ts(min_day: int = 30) -> datetime:
        return base_ts + timedelta(seconds=int(rng.integers(min_day * 86400, span_seconds - 86400 * 3)))

    # --- Escenarios ilicitos simulados
    for ci in pick_customers(45):
        t = rand_ts().replace(hour=int(rng.integers(6, 11)))  # 00-05 h local
        amt = float(cdf.loc[ci, "monthly_income"]) * rng.uniform(2.5, 6)
        txns.append({"customer_idx": ci, "ts": t, "txn_type": "transferencia_enviada", "amount": round(amt, 2),
                     "currency": "GTQ", "channel": "app", "counterparty": f"EX{int(rng.integers(1, 999)):04d}",
                     "counterparty_country": str(rng.choice(FOREIGN_OK + HIGH_RISK)), "device_id": f"NEW{ci:05d}",
                     "is_fraud_label": True, "scenario": "toma_de_cuenta"})
        for _ in range(int(rng.integers(1, 4))):
            txns.append({"customer_idx": ci, "ts": t + timedelta(minutes=int(rng.integers(2, 50))), "txn_type": "transferencia_enviada",
                         "amount": round(amt * rng.uniform(0.2, 0.6), 2), "currency": "GTQ", "channel": "app",
                         "counterparty": f"EX{int(rng.integers(1, 999)):04d}", "counterparty_country": "US",
                         "device_id": f"NEW{ci:05d}", "is_fraud_label": True, "scenario": "toma_de_cuenta"})
    thr_gtq = REPORT_THRESHOLD_USD * GTQ_PER_USD
    for ci in pick_customers(30, ["comerciante", "pyme", "asalariado", "profesional"]):
        t = rand_ts()
        for _ in range(int(rng.integers(3, 6))):
            txns.append({"customer_idx": ci, "ts": t + timedelta(hours=float(rng.uniform(0, 20))), "txn_type": "deposito",
                         "amount": round(thr_gtq * rng.uniform(0.86, 0.99), 2), "currency": "GTQ", "channel": "agencia",
                         "counterparty": None, "counterparty_country": "GT", "device_id": None,
                         "is_fraud_label": True, "scenario": "estructuracion"})
    for ci in pick_customers(30, ["asalariado", "estudiante", "profesional"]):
        t = rand_ts()
        amt = round(float(rng.uniform(40_000, 160_000)), 2)
        txns.append({"customer_idx": ci, "ts": t, "txn_type": "transferencia_recibida", "amount": amt, "currency": "GTQ",
                     "channel": "web", "counterparty": f"OR{int(rng.integers(1, 999)):04d}", "counterparty_country": "GT",
                     "device_id": None, "is_fraud_label": True, "scenario": "fondos_de_paso"})
        txns.append({"customer_idx": ci, "ts": t + timedelta(hours=float(rng.uniform(2, 40))), "txn_type": "transferencia_enviada",
                     "amount": round(amt * rng.uniform(0.9, 1.0), 2), "currency": "GTQ", "channel": "web",
                     "counterparty": f"DS{int(rng.integers(1, 999)):04d}", "counterparty_country": str(rng.choice(["US", "MX", "PA"])),
                     "device_id": f"D{ci:05d}0", "is_fraud_label": True, "scenario": "fondos_de_paso"})
    for ci in pick_customers(20, ["pyme", "comerciante", "profesional"]):
        for _ in range(int(rng.integers(1, 3))):
            txns.append({"customer_idx": ci, "ts": rand_ts(), "txn_type": "transferencia_enviada",
                         "amount": round(float(rng.uniform(15_000, 90_000)), 2), "currency": "USD" if rng.random() < 0.4 else "GTQ",
                         "channel": "web", "counterparty": f"HR{int(rng.integers(1, 99)):03d}",
                         "counterparty_country": str(rng.choice(HIGH_RISK)), "device_id": f"D{ci:05d}0",
                         "is_fraud_label": True, "scenario": "pais_alto_riesgo"})
    for ci in pick_customers(30):
        t = rand_ts()
        for k in range(int(rng.integers(6, 12))):
            txns.append({"customer_idx": ci, "ts": t + timedelta(minutes=int(k * rng.uniform(1, 6))), "txn_type": "pago",
                         "amount": round(float(rng.uniform(5, 40)), 2), "currency": "GTQ", "channel": "web",
                         "counterparty": f"MC{int(rng.integers(1, 99)):03d}", "counterparty_country": str(rng.choice(["US", "GT"])),
                         "device_id": f"NEW{ci:05d}", "is_fraud_label": True, "scenario": "rafaga_pagos"})
        txns.append({"customer_idx": ci, "ts": t + timedelta(minutes=75), "txn_type": "pago",
                     "amount": round(float(rng.uniform(3_000, 12_000)), 2), "currency": "GTQ", "channel": "web",
                     "counterparty": "MC000", "counterparty_country": "US", "device_id": f"NEW{ci:05d}",
                     "is_fraud_label": True, "scenario": "rafaga_pagos"})
    # --- Atipicos legitimos (generan falsos positivos)
    for ci in pick_customers(120):
        txns.append({"customer_idx": ci, "ts": rand_ts().replace(hour=int(rng.integers(14, 23))),
                     "txn_type": str(rng.choice(["deposito", "pago", "transferencia_recibida"])),
                     "amount": round(float(cdf.loc[ci, "monthly_income"]) * rng.uniform(3, 8), 2), "currency": "GTQ",
                     "channel": str(rng.choice(["agencia", "web"])), "counterparty": None, "counterparty_country": "GT",
                     "device_id": None, "is_fraud_label": False, "scenario": "atipico_legitimo"})

    tdf = pd.DataFrame(txns).sort_values("ts").reset_index(drop=True)
    tdf["amount"] = tdf["amount"].clip(lower=1.0)
    return cdf, tdf
