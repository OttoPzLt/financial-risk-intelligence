"""Motor de monitoreo transaccional (simulacion educativa AML / fraude).

Capas:
1. **Variables de comportamiento causales** por transaccion (solo usan operaciones PREVIAS del
   cliente): monto vs promedio de 90 dias, velocidad por hora, depositos en efectivo en 24 h
   cerca del umbral, dispositivo nuevo, antiguedad de la cuenta, fondos de paso, pais de riesgo.
2. **Reglas configurables** (tabla ``bank_rules``) con peso -> ``rule_score`` y motivos legibles.
3. **Isolation Forest** (no supervisado) -> ``anomaly_score`` (percentil 0-1). Detecta lo raro,
   no necesariamente lo ilicito.
4. **Modelo supervisado** (Random Forest, etiquetas sinteticas) con particion TEMPORAL
   60/20/20; el umbral se elige en validacion (max F1) y se reporta en prueba.
5. **Risk score 0-100** = 45 % reglas + 25 % anomalia + 30 % modelo.

Distincion conceptual mostrada en la interfaz:
* *Anomalia estadistica*: valor extremo para el modelo no supervisado.
* *Requiere revision*: alerta generada (score >= umbral) pendiente de analista.
* *Fraude confirmado*: SOLO cuando un analista cierra la alerta con ese estado.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.preprocessing import StandardScaler

from app.banking.synthetic import GTQ_PER_USD

SEED = 7
NUM_FEATURES = ["amount_usd_log", "ratio_avg90", "hour_local", "is_night", "count_1h", "cash_near_thr_24h",
                "new_device", "account_age_days", "is_international", "high_risk_country", "is_pep", "pass_through",
                "is_outgoing"]


def build_features(txns: pd.DataFrame, customers: pd.DataFrame, rules: dict[str, dict]) -> pd.DataFrame:
    t = txns.sort_values("ts").reset_index(drop=True).copy()
    t["ts"] = pd.to_datetime(t["ts"], utc=True)
    t["amount_usd"] = np.where(t["currency"] == "USD", t["amount"], t["amount"] / GTQ_PER_USD)
    t["amount_usd_log"] = np.log1p(t["amount_usd"])
    local = t["ts"].dt.tz_convert("America/Guatemala")
    t["hour_local"] = local.dt.hour
    r4 = rules.get("R04_HORARIO", {})
    t["is_night"] = ((t["hour_local"] >= r4.get("start_hour", 0)) & (t["hour_local"] < r4.get("end_hour", 5))).astype(int)
    t["is_outgoing"] = t["txn_type"].isin(["retiro", "transferencia_enviada", "pago"]).astype(int)
    t["is_international"] = (t["counterparty_country"] != "GT").astype(int)
    hr = set(rules.get("R03_PAIS_RIESGO", {}).get("countries", ["KP", "IR", "MM"]))
    t["high_risk_country"] = t["counterparty_country"].isin(hr).astype(int)
    cust = customers.set_index("id")
    t["is_pep"] = t["customer_id"].map(cust["is_pep"]).astype(int)
    opened = pd.to_datetime(t["customer_id"].map(cust["opened_at"])).dt.tz_localize("UTC")
    t["account_age_days"] = (t["ts"] - opened).dt.days.clip(lower=0)

    thr = rules.get("R02_ESTRUCTURACION", {}).get("threshold_usd", 10_000)
    band = rules.get("R02_ESTRUCTURACION", {}).get("band_pct", 0.15)
    t["near_thr_cash"] = ((t["txn_type"] == "deposito") & (t["channel"] == "agencia")
                          & (t["amount_usd"] >= thr * (1 - band)) & (t["amount_usd"] < thr)).astype(int)

    parts = []
    for _cid, g in t.groupby("customer_id", sort=False):
        g = g.sort_values("ts").copy()
        gi = g.set_index("ts")
        # Promedio de los 90 dias PREVIOS (closed="left" excluye la operacion actual)
        avg90 = gi["amount_usd"].rolling("90D", closed="left").mean()
        g["ratio_avg90"] = (g["amount_usd"].values / avg90.values)
        g["count_1h"] = gi["amount_usd"].rolling("1h", closed="left").count().values
        g["cash_near_thr_24h"] = gi["near_thr_cash"].rolling("24h", closed="both").sum().values
        seen: set = set()
        newdev = []
        for d in g["device_id"]:
            if d is None or (isinstance(d, float) and np.isnan(d)):
                newdev.append(0)
            else:
                newdev.append(0 if (d in seen or not seen) else 1)
                seen.add(d)
        g["new_device"] = newdev
        # Fondos de paso: salida cuyo monto es 90-110 % de una entrada de las 48 h previas
        win = pd.Timedelta(hours=rules.get("R09_PASO", {}).get("window_hours", 48))
        inc = g[g["txn_type"] == "transferencia_recibida"][["ts", "amount_usd"]].values
        pt = np.zeros(len(g), dtype=int)
        if len(inc):
            for j, (ts, amt, out) in enumerate(zip(g["ts"], g["amount_usd"], g["is_outgoing"], strict=True)):
                if not out:
                    continue
                for its, iamt in inc:
                    if its < ts <= its + win and 0.9 * iamt <= amt <= 1.1 * iamt:
                        pt[j] = 1
                        break
        g["pass_through"] = pt
        parts.append(g)
    out = pd.concat(parts).sort_values("ts")
    out["ratio_avg90"] = out["ratio_avg90"].replace([np.inf, -np.inf], np.nan).fillna(1.0).clip(upper=100)
    out["count_1h"] = out["count_1h"].fillna(0)
    return out


def apply_rules(f: pd.DataFrame, rules: dict[str, dict], weights: dict[str, float]) -> tuple[pd.Series, list[list[str]]]:
    fired: dict[str, pd.Series] = {}
    p = rules
    if "R01_MONTO_PERFIL" in p:
        fired["R01_MONTO_PERFIL"] = (f["ratio_avg90"] >= p["R01_MONTO_PERFIL"]["multiple"]) & (f["amount_usd"] >= p["R01_MONTO_PERFIL"]["min_amount"])
    if "R02_ESTRUCTURACION" in p:
        fired["R02_ESTRUCTURACION"] = (f["near_thr_cash"] == 1) & (f["cash_near_thr_24h"] >= p["R02_ESTRUCTURACION"]["min_count"])
    if "R03_PAIS_RIESGO" in p:
        fired["R03_PAIS_RIESGO"] = f["high_risk_country"] == 1
    if "R04_HORARIO" in p:
        fired["R04_HORARIO"] = (f["is_night"] == 1) & (f["amount_usd"] >= p["R04_HORARIO"]["min_amount"])
    if "R05_VELOCIDAD" in p:
        fired["R05_VELOCIDAD"] = f["count_1h"] >= p["R05_VELOCIDAD"]["max_per_hour"]
    if "R06_DISPOSITIVO" in p:
        fired["R06_DISPOSITIVO"] = (f["new_device"] == 1) & (f["amount_usd"] >= p["R06_DISPOSITIVO"]["min_amount"])
    if "R07_PEP" in p:
        fired["R07_PEP"] = (f["is_pep"] == 1) & (f["amount_usd"] >= p["R07_PEP"]["min_amount"])
    if "R08_CUENTA_NUEVA" in p:
        fired["R08_CUENTA_NUEVA"] = (f["account_age_days"] <= p["R08_CUENTA_NUEVA"]["max_age_days"]) & \
            (f["txn_type"].str.startswith("transferencia")) & (f["amount_usd"] >= p["R08_CUENTA_NUEVA"]["min_amount"])
    if "R09_PASO" in p:
        fired["R09_PASO"] = (f["pass_through"] == 1) & (f["amount_usd"] >= p["R09_PASO"]["min_amount"])
    total_w = sum(weights.get(k, 1.0) for k in fired) or 1.0
    score = sum(fired[k].astype(float) * weights.get(k, 1.0) for k in fired)
    # Normalizacion: 3 reglas de peso medio ~ 1.0
    norm = (score / min(total_w, 6.0)).clip(upper=1.0)
    reasons = [[k for k in fired if fired[k].iloc[i]] for i in range(len(f))]
    return norm, reasons


def anomaly_scores(f: pd.DataFrame, train_mask: pd.Series) -> np.ndarray:
    X = f[NUM_FEATURES].astype(float).values
    sc = StandardScaler().fit(X[train_mask.values])
    iso = IsolationForest(n_estimators=300, contamination="auto", random_state=SEED).fit(sc.transform(X[train_mask.values]))
    raw = -iso.score_samples(sc.transform(X))
    ref = np.sort(-iso.score_samples(sc.transform(X[train_mask.values])))
    return np.searchsorted(ref, raw) / len(ref)  # percentil respecto de entrenamiento


def supervised_model(f: pd.DataFrame) -> dict:
    n = len(f)
    i_tr, i_va = int(n * 0.6), int(n * 0.8)
    X, y = f[NUM_FEATURES].astype(float).values, f["is_fraud_label"].astype(int).values
    rf = RandomForestClassifier(n_estimators=300, min_samples_leaf=3, class_weight="balanced_subsample",
                                random_state=SEED, n_jobs=-1).fit(X[:i_tr], y[:i_tr])
    p_val = rf.predict_proba(X[i_tr:i_va])[:, 1]
    prec, rec, thr = precision_recall_curve(y[i_tr:i_va], p_val)
    f1s = 2 * prec * rec / np.clip(prec + rec, 1e-9, None)
    best = int(np.nanargmax(f1s[:-1])) if len(thr) else 0
    threshold = float(thr[best]) if len(thr) else 0.5
    p_all = rf.predict_proba(X)[:, 1]
    yt, pt = y[i_va:], (p_all[i_va:] >= threshold).astype(int)
    cm = confusion_matrix(yt, pt, labels=[0, 1])
    return {
        "proba": p_all, "threshold": threshold, "split_index": {"train_end": i_tr, "val_end": i_va},
        "periods": {"train": [str(f["ts"].iloc[0].date()), str(f["ts"].iloc[i_tr - 1].date())],
                    "validation": [str(f["ts"].iloc[i_tr].date()), str(f["ts"].iloc[i_va - 1].date())],
                    "test": [str(f["ts"].iloc[i_va].date()), str(f["ts"].iloc[-1].date())]},
        "metrics_test": {
            "precision": float(precision_score(yt, pt, zero_division=0)), "recall": float(recall_score(yt, pt, zero_division=0)),
            "f1": float(f1_score(yt, pt, zero_division=0)), "pr_auc": float(average_precision_score(yt, p_all[i_va:])),
            "confusion_matrix": {"tn": int(cm[0, 0]), "fp": int(cm[0, 1]), "fn": int(cm[1, 0]), "tp": int(cm[1, 1])},
            "positives": int(yt.sum()), "n": int(len(yt)), "base_rate": float(yt.mean()),
        },
        "feature_importance": sorted(zip(NUM_FEATURES, rf.feature_importances_.round(4).tolist(), strict=True), key=lambda x: -x[1]),
    }


def evaluate_scores(y: np.ndarray, flagged: np.ndarray) -> dict:
    cm = confusion_matrix(y, flagged, labels=[0, 1])
    return {"precision": float(precision_score(y, flagged, zero_division=0)), "recall": float(recall_score(y, flagged, zero_division=0)),
            "f1": float(f1_score(y, flagged, zero_division=0)),
            "confusion_matrix": {"tn": int(cm[0, 0]), "fp": int(cm[0, 1]), "fn": int(cm[1, 0]), "tp": int(cm[1, 1])}}


def segment_customers(f: pd.DataFrame, k: int = 5) -> pd.DataFrame:
    agg = f.groupby("customer_id").agg(
        avg_amount=("amount_usd", "mean"), txn_count=("amount_usd", "size"), intl_share=("is_international", "mean"),
        cash_share=("channel", lambda s: (s == "agencia").mean()), night_share=("is_night", "mean"),
        outgoing_share=("is_outgoing", "mean"),
    )
    X = StandardScaler().fit_transform(np.log1p(agg[["avg_amount", "txn_count"]]).join(
        agg[["intl_share", "cash_share", "night_share", "outgoing_share"]]).values)
    km = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit(X)
    agg["cluster"] = km.labels_
    prof = agg.groupby("cluster").mean()
    names = {}
    for cl, row in prof.iterrows():
        if row["avg_amount"] == prof["avg_amount"].max():
            names[cl] = "alto_valor"
        elif row["intl_share"] == prof["intl_share"].max():
            names[cl] = "internacional"
        elif row["cash_share"] == prof["cash_share"].max():
            names[cl] = "intensivo_efectivo"
        elif row["txn_count"] == prof["txn_count"].max():
            names[cl] = "transaccional_frecuente"
        else:
            names[cl] = f"masivo_{cl}"
    agg["segment"] = agg["cluster"].map(names)
    return agg
