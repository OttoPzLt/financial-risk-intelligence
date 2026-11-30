"""Orquestacion del modulo bancario: carga sintetica, monitoreo, alertas y metricas."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app.banking import monitoring, synthetic
from app.models import AppSetting, BankAlert, BankAlertEvent, BankCustomer, BankRule, BankTransaction

ALERT_THRESHOLD_KEY = "bank_alert_threshold"
DISCLAIMER = ("Simulacion educativa con datos 100 % sinteticos. No es un sistema certificado de cumplimiento "
              "AML/KYC ni sustituye los procedimientos regulatorios (p. ej. IVE/SIB en Guatemala).")


def load_synthetic(db: Session, n_customers: int = 700, seed: int = synthetic.SEED) -> dict:
    """Regenera por completo el conjunto sintetico (idempotente por semilla)."""
    db.execute(delete(BankAlertEvent))
    db.execute(delete(BankAlert))
    db.execute(delete(BankTransaction))
    db.execute(delete(BankCustomer))
    db.commit()
    cdf, tdf = synthetic.generate(n_customers=n_customers, seed=seed)
    cust_rows = cdf.drop(columns=["_profile"]).to_dict("records")
    db.execute(BankCustomer.__table__.insert(), cust_rows)
    db.commit()
    ids = dict(db.execute(select(BankCustomer.code, BankCustomer.id)).all())
    codes = cdf["code"].tolist()
    tdf["customer_id"] = tdf["customer_idx"].map(lambda i: ids[codes[i]])
    rows = tdf.drop(columns=["customer_idx"]).replace({np.nan: None}).to_dict("records")
    for i in range(0, len(rows), 5000):
        db.execute(BankTransaction.__table__.insert(), rows[i:i + 5000])
    db.commit()
    return {"customers": len(cust_rows), "transactions": len(rows), "labelled_illicit": int(tdf["is_fraud_label"].sum())}


def _rules(db: Session) -> tuple[dict, dict]:
    rules = db.execute(select(BankRule).where(BankRule.enabled.is_(True))).scalars().all()
    return {r.code: r.params for r in rules}, {r.code: r.weight for r in rules}


def _threshold(db: Session) -> float:
    s = db.get(AppSetting, ALERT_THRESHOLD_KEY)
    return float(s.value) if s else 55.0


def run_monitoring(db: Session, simulate_investigations: bool = True) -> dict:
    tx = pd.read_sql(select(BankTransaction), db.bind)
    cu = pd.read_sql(select(BankCustomer), db.bind)
    if tx.empty:
        raise ValueError("No hay transacciones: genere primero los datos sinteticos")
    params, weights = _rules(db)
    f = monitoring.build_features(tx, cu, params)
    rule_score, reasons = monitoring.apply_rules(f, params, weights)
    f["rule_score"] = rule_score.values
    f["reasons"] = reasons
    n = len(f)
    train_mask = pd.Series(np.arange(n) < int(n * 0.6), index=f.index)
    f["anomaly_score"] = monitoring.anomaly_scores(f, train_mask)
    sup = monitoring.supervised_model(f)
    f["model_probability"] = sup["proba"]
    f["risk_score"] = (100 * (0.45 * f["rule_score"] + 0.25 * f["anomaly_score"] ** 3 + 0.30 * f["model_probability"])).round(2)

    # Persistir puntajes (UPDATE masivo via tabla temporal)
    db.execute(text("CREATE TEMP TABLE tmp_scores (id bigint, rs float, an float, mp float, sc float) ON COMMIT DROP"))
    db.execute(text("INSERT INTO tmp_scores VALUES (:id, :rs, :an, :mp, :sc)"),
               [{"id": int(i), "rs": float(a), "an": float(b), "mp": float(c), "sc": float(d)}
                for i, a, b, c, d in zip(f["id"], f["rule_score"], f["anomaly_score"], f["model_probability"], f["risk_score"], strict=True)])
    db.execute(text("UPDATE bank_transactions t SET rule_score = s.rs, anomaly_score = s.an, model_probability = s.mp, "
                    "risk_score = s.sc FROM tmp_scores s WHERE s.id = t.id"))
    db.commit()

    # Segmentacion de clientes (K-Means) y riesgo por cliente
    seg = monitoring.segment_customers(f)
    cust_risk = f.groupby("customer_id")["risk_score"].quantile(0.95)
    for cid, row in seg.iterrows():
        db.execute(update(BankCustomer).where(BankCustomer.id == int(cid)).values(
            segment=row["segment"], risk_score=float(cust_risk.get(cid, 0))))
    db.commit()

    # Alertas: score >= umbral. Se recrean las alertas NO trabajadas (estado 'nueva').
    thr = _threshold(db)
    db.execute(delete(BankAlert).where(BankAlert.status == "nueva"))
    worked = set(db.execute(select(BankAlert.transaction_id)).scalars())
    flagged = f[(f["risk_score"] >= thr) & (~f["id"].isin(worked))]
    alerts = []
    for r in flagged.itertuples():
        kinds = []
        if r.rule_score > 0:
            kinds.append("regla")
        if r.anomaly_score >= 0.99:
            kinds.append("anomalia_estadistica")
        if r.model_probability >= sup["threshold"]:
            kinds.append("modelo_supervisado")
        kind = kinds[0] if len(kinds) == 1 else "combinada" if kinds else "anomalia_estadistica"
        reason_txt = [f"Regla {c}" for c in r.reasons]
        if r.anomaly_score >= 0.99:
            reason_txt.append(f"Anomalia estadistica (percentil {r.anomaly_score:.1%} de Isolation Forest)")
        if r.model_probability >= sup["threshold"]:
            reason_txt.append("Patron similar a casos ilicitos etiquetados (modelo supervisado)")
        alerts.append({"transaction_id": int(r.id), "customer_id": int(r.customer_id), "alert_kind": kind,
                       "risk_score": float(r.risk_score), "reasons": reason_txt,
                       "priority": "alta" if r.risk_score >= 80 else "media" if r.risk_score >= 65 else "baja",
                       "created_at": r.ts.to_pydatetime(), "status": "nueva"})
    if alerts:
        db.execute(BankAlert.__table__.insert(), alerts)
    db.commit()

    simulated = 0
    if simulate_investigations:
        simulated = _simulate_investigations(db)

    test_slice = f.iloc[sup["split_index"]["val_end"]:]
    y = test_slice["is_fraud_label"].astype(int).values
    layers = {
        "solo_reglas": monitoring.evaluate_scores(y, (test_slice["rule_score"] > 0).astype(int).values),
        "solo_isolation_forest": monitoring.evaluate_scores(y, (test_slice["anomaly_score"] >= 0.99).astype(int).values),
        "modelo_supervisado": sup["metrics_test"],
        "risk_score_combinado": monitoring.evaluate_scores(y, (test_slice["risk_score"] >= thr).astype(int).values),
    }
    fp = test_slice[(test_slice["risk_score"] >= thr) & (~test_slice["is_fraud_label"])]
    fn = test_slice[(test_slice["risk_score"] < thr) & (test_slice["is_fraud_label"])]
    result = {
        "transactions": n, "alerts_created": len(alerts), "threshold": thr, "simulated_investigations": simulated,
        "model": {k: v for k, v in sup.items() if k != "proba"}, "layers_test": layers,
        "false_positives_by_scenario": fp["scenario"].fillna("normal").value_counts().to_dict(),
        "false_negatives_by_scenario": fn["scenario"].fillna("normal").value_counts().to_dict(),
        "run_at": datetime.now(UTC).isoformat(),
    }
    db.merge(AppSetting(key="bank_last_monitoring", value=_safe(result), description="Ultima ejecucion del monitoreo bancario"))
    db.commit()
    return result


def _simulate_investigations(db: Session) -> int:
    """Emula el trabajo historico de analistas sobre alertas con mas de 45 dias usando la
    etiqueta sintetica. Queda registrado como usuario 'simulacion' en la bitacora."""
    cutoff = db.execute(select(func.max(BankTransaction.ts))).scalar() - timedelta(days=45)
    rows = db.execute(select(BankAlert, BankTransaction.is_fraud_label).join(
        BankTransaction, BankTransaction.id == BankAlert.transaction_id).where(
        BankAlert.status == "nueva", BankAlert.created_at < cutoff)).all()
    for alert, label in rows:
        new = "fraude_confirmado" if label else "cerrada_falso_positivo"
        db.add(BankAlertEvent(alert_id=alert.id, username="simulacion", from_status="nueva", to_status=new,
                              note="Resolucion simulada a partir de la etiqueta sintetica"))
        alert.status = new
        alert.assigned_to = "simulacion"
        alert.resolution_note = "Investigacion simulada (datos sinteticos)"
    db.commit()
    return len(rows)


TRANSITIONS = {
    "nueva": {"en_investigacion", "cerrada_falso_positivo", "cerrada_sin_accion"},
    "en_investigacion": {"escalada", "cerrada_falso_positivo", "fraude_confirmado", "cerrada_sin_accion"},
    "escalada": {"fraude_confirmado", "cerrada_falso_positivo", "cerrada_sin_accion"},
    "cerrada_falso_positivo": {"en_investigacion"},
    "cerrada_sin_accion": {"en_investigacion"},
    "fraude_confirmado": set(),
}


def change_status(db: Session, alert: BankAlert, new_status: str, username: str, note: str | None) -> BankAlert:
    if new_status not in TRANSITIONS.get(alert.status, set()):
        raise ValueError(f"Transicion no permitida: {alert.status} -> {new_status}")
    db.add(BankAlertEvent(alert_id=alert.id, username=username, from_status=alert.status, to_status=new_status, note=note))
    alert.status = new_status
    alert.assigned_to = username
    if note:
        alert.resolution_note = note
    db.commit()
    return alert


def _safe(o):
    if isinstance(o, dict):
        return {str(k): _safe(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_safe(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, float | np.floating):
        return None if np.isnan(o) else float(o)
    return o
