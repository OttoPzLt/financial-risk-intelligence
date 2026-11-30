# 13 · Módulo bancario LegalTech (simulación educativa)

> **Datos 100 % sintéticos y reproducibles.** No es un sistema certificado de cumplimiento AML/KYC ni reemplaza
> los procedimientos regulatorios (en Guatemala: Ley contra el Lavado de Dinero u Otros Activos, Decreto 67-2001,
> supervisión de la IVE/SIB). Los umbrales y listas son ilustrativos.

## Datos

`app/banking/synthetic.py` (semilla fija `20240611`): ~700 clientes ficticios con 6 perfiles (asalariado,
profesional, comerciante, pyme, estudiante, jubilado), nivel KYC, PEP, región e ingreso; ~28 000 transacciones
en 12 meses (depósitos, retiros, transferencias, pagos; canales agencia/app/web/ATM; GTQ y USD).

Escenarios inyectados (etiqueta `is_fraud_label`):

| Escenario | Patrón |
|---|---|
| Toma de cuenta | Dispositivo nuevo, madrugada, transferencias grandes al exterior en ráfaga |
| Estructuración (*smurfing*) | 3-5 depósitos en efectivo en 24 h entre 86 % y 99 % del umbral de USD 10 000 |
| Fondos de paso (mula) | Recibe un monto alto y reenvía 90-100 % en < 48 h |
| País de alto riesgo | Transferencias a jurisdicciones de la lista de ejemplo (KP, IR, MM; actualizar con GAFI) |
| Ráfaga de pagos | Prueba de tarjeta: muchos pagos pequeños y luego uno grande |
| **Atípico legítimo** (sin etiqueta) | Bono o venta de un bien: inusual pero lícito → genera falsos positivos realistas |

## Capas de detección

1. **Variables causales** por transacción (solo usan operaciones previas del cliente): monto/promedio 90 d,
   operaciones en la última hora, depósitos cerca del umbral en 24 h, dispositivo nuevo, antigüedad de cuenta,
   fondos de paso, país de riesgo, PEP, horario nocturno.
2. **Reglas configurables** R01-R09 (peso y parámetros editables en la interfaz) → `rule_score` y motivos.
3. **Isolation Forest** entrenado con el 60 % inicial → percentil de anomalía.
4. **Random Forest supervisado** con partición temporal 60/20/20; umbral elegido en validación (máximo F1).
5. **Risk score 0-100** = 45 % reglas + 25 % anomalía³ + 30 % probabilidad del modelo. Alerta si ≥ umbral (55).

## Conceptos que la interfaz distingue

| Concepto | Significado |
|---|---|
| **Anomalía estadística** | Percentil ≥ 99 del Isolation Forest. Puede ser legítima |
| **Requiere revisión** | Alerta abierta (`nueva`, `en_investigacion`, `escalada`) |
| **Fraude confirmado** | Solo cuando un analista cierra la alerta con ese estado (queda en la bitácora) |

Flujo de estados: `nueva → en_investigacion → escalada → fraude_confirmado | cerrada_falso_positivo |
cerrada_sin_accion`; transiciones inválidas se rechazan. Las alertas con más de 45 días se cierran con una
**investigación simulada** a partir de la etiqueta (usuario `simulacion`) para disponer de historial.

## Evaluación (bloque de prueba temporal, 27/11/2026)

| Capa | Precisión | Recall | F1 |
|---|---|---|---|
| Solo reglas | 0,35 | 0,65 | 0,46 |
| Solo Isolation Forest | 1,00 | 0,46 | 0,63 |
| Random Forest supervisado | 0,99 | 0,97 | 0,98 |
| Risk score combinado (umbral 55) | 0,96 | 0,64 | 0,77 |

**Lectura crítica:** el modelo supervisado luce casi perfecto porque los escenarios sintéticos son más
separables que la realidad. En un banco real las etiquetas llegan tarde e incompletas, la tasa base es mucho
menor (< 0,1 %) y los delincuentes se adaptan. Las reglas tienen baja precisión (muchos falsos positivos) pero
son explicables y auditables, por eso se combinan. Bajar el umbral sube el recall a costa de más carga de
analistas: la pestaña **Reglas y umbral** permite experimentarlo.

## Indicadores AML/KYC del tablero

Clientes por nivel KYC, PEP, segmentos K-Means (alto valor, internacional, intensivo en efectivo, transaccional
frecuente), operaciones de alto riesgo por mes, alertas por estado y origen, falsos positivos y negativos por
escenario, importancia de variables.
