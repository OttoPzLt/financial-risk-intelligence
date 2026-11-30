"""Exportacion a Excel (.xlsx) de cualquier tabla mostrada en la interfaz.

El frontend envia las filas ya filtradas; el servidor las valida (limites de tamanio) y
genera el archivo con openpyxl. Para evitar *formula injection* (CSV/Excel injection), las
celdas de texto que empiezan con = + - @ se prefijan con un apostrofo.
"""

from __future__ import annotations

import io
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel, Field

from app.api.deps import current_user

router = APIRouter(prefix="/api/export", tags=["exportacion"], dependencies=[Depends(current_user)])
SAFE_NAME = re.compile(r"[^A-Za-z0-9_\-]+")


class ExportIn(BaseModel):
    filename: str = Field("export", max_length=60)
    sheet: str = Field("Datos", max_length=31)
    columns: list[str] = Field(max_length=60)
    rows: list[list[str | float | int | bool | None]] = Field(max_length=50_000)


def _safe_cell(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


@router.post("/xlsx")
def xlsx(body: ExportIn) -> StreamingResponse:
    if any(len(r) != len(body.columns) for r in body.rows):
        raise HTTPException(422, "Cada fila debe tener el mismo numero de columnas")
    wb = Workbook()
    ws = wb.active
    ws.title = SAFE_NAME.sub("_", body.sheet)[:31] or "Datos"
    ws.append([_safe_cell(c) for c in body.columns])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F2937")
    for r in body.rows:
        ws.append([_safe_cell(v) for v in r])
    ws.freeze_panes = "A2"
    for i, col in enumerate(body.columns, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max(len(str(col)) + 2, 12), 40)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = SAFE_NAME.sub("_", body.filename)[:60] or "export"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
