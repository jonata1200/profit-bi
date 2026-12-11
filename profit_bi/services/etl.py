from __future__ import annotations

import json
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

import pandas as pd

from ..config import settings

TMP_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "tmp"
COLUMN_TYPES = {"date", "number", "category", "ignore"}


class ETLError(ValueError):
    pass


@dataclass
class ParsedUpload:
    filename: str
    columns: list[str]
    rows: list[dict]
    mapping: dict[str, str]
    sheet_names: list[str]


def _clean_value(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _normalize_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return normalized.encode("ascii", "ignore").decode("ascii").lower()


def detect_column_type(column: str, sample: list[dict]) -> str:
    lower = _normalize_name(column)
    if re.search(r"(data|date|mes|ano|year|month|dia|week|semana|periodo|trimestre)", lower):
        return "date"
    if re.search(
        r"(valor|total|preco|price|custo|faturamento|receita|venda|quantidade|qtd|amount|"
        r"lucro|despesa|imposto|frete|salario)",
        lower,
    ):
        return "number"
    if re.search(
        r"(nome|categoria|status|tipo|regiao|cidade|estado|pais|vendedor|produto|cliente|"
        r"genero|departamento|filial|canal)",
        lower,
    ):
        return "category"

    non_empty = [row.get(column) for row in sample if row.get(column) not in (None, "")]
    if not non_empty:
        return "category"

    numeric = 0
    for value in non_empty:
        cleaned = re.sub(r"[^\d.,-]", "", str(value)).replace(",", ".")
        try:
            float(cleaned)
            numeric += 1
        except ValueError:
            pass
    if numeric > len(non_empty) * 0.6:
        return "number"

    parsed_dates = 0
    for value in non_empty:
        try:
            pd.to_datetime(str(value), dayfirst=True)
            parsed_dates += 1
        except (ValueError, TypeError, OverflowError):
            pass
    if parsed_dates > len(non_empty) * 0.6:
        return "date"

    return "category"


def suggest_mapping(columns: list[str], sample: list[dict]) -> dict[str, str]:
    return {column: detect_column_type(column, sample) for column in columns}


def parse_number(value, locale: str | None = None) -> float:
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    if not text:
        return 0.0
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"[^\d,.\-]", "", text)
    if not text or text in {"-", ".", ","}:
        return 0.0

    active_locale = locale or settings.number_locale
    if active_locale == "en-US":
        if "," in text and "." in text:
            if text.rfind(".") > text.rfind(","):
                text = text.replace(",", "")
            else:
                text = text.replace(".", "").replace(",", ".")
        elif "," in text:
            text = text.replace(",", "")
        if text.count(".") > 1:
            parts = text.split(".")
            text = ".".join(parts[:-1]).replace(".", "") + "." + parts[-1]
    elif "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    elif "." in text:
        integer, fraction = text.rsplit(".", 1)
        if len(fraction) == 3 and integer and len(integer.lstrip("-")) <= 3:
            text = text.replace(".", "")

    try:
        number = float(text)
    except ValueError:
        return 0.0
    return -number if negative else number


def normalize_date(value):
    if value is None:
        return None
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return pd.Timestamp(value).date().isoformat()
    text = str(value).strip()
    if not text:
        return None
    for dayfirst in (True, False):
        try:
            return pd.to_datetime(text, dayfirst=dayfirst).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            continue
    return text


def _read_csv(content: bytes) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return pd.read_csv(
                BytesIO(content),
                sep=None,
                engine="python",
                encoding=encoding,
                dtype=object,
                on_bad_lines="skip",
            )
        except UnicodeDecodeError as exc:
            last_error = exc
        except Exception as exc:
            raise ETLError(f"Não foi possível ler o CSV: {exc}") from exc
    raise ETLError(f"Não foi possível decodificar o CSV: {last_error}")


def _read_excel(content: bytes, filename: str) -> tuple[pd.DataFrame, list[str]]:
    engine = "xlrd" if filename.lower().endswith(".xls") else "openpyxl"
    try:
        sheets = pd.read_excel(BytesIO(content), sheet_name=None, engine=engine, dtype=object)
    except Exception as exc:
        raise ETLError(f"Não foi possível ler a planilha: {exc}") from exc

    frames: list[pd.DataFrame] = []
    for sheet_name, frame in sheets.items():
        if frame is None or frame.empty:
            continue
        frame = frame.copy()
        if len(sheets) > 1:
            frame["Aba_Origem"] = sheet_name
        frames.append(frame)

    if not frames:
        raise ETLError("A planilha não contém dados.")
    return pd.concat(frames, ignore_index=True, sort=False), list(sheets.keys())


def parse_upload(filename: str, content: bytes) -> ParsedUpload:
    if not content:
        raise ETLError("O arquivo está vazio.")
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise ETLError(f"Arquivo muito grande. Máximo de {settings.max_upload_size_mb} MB.")

    lower = filename.lower()
    if lower.endswith(".csv"):
        frame = _read_csv(content)
        sheet_names: list[str] = []
    elif lower.endswith((".xlsx", ".xls")):
        frame, sheet_names = _read_excel(content, filename)
    else:
        raise ETLError("Formato não suportado. Envie um arquivo .csv, .xlsx ou .xls.")

    frame = frame.dropna(how="all")
    if frame.empty:
        raise ETLError("O arquivo não contém linhas de dados.")
    if len(frame) > settings.max_rows:
        raise ETLError(
            f"O arquivo possui {len(frame):,} linhas; o máximo permitido é "
            f"{settings.max_rows:,}."
        )

    frame.columns = [str(column).strip() or f"Coluna_{index + 1}" for index, column in enumerate(frame.columns)]
    rows = [
        {str(key): _clean_value(value) for key, value in record.items()}
        for record in frame.to_dict(orient="records")
    ]
    columns = [str(column) for column in frame.columns]
    sample = rows[:20]

    return ParsedUpload(
        filename=filename,
        columns=columns,
        rows=rows,
        mapping=suggest_mapping(columns, sample),
        sheet_names=sheet_names,
    )


def apply_mapping(rows: list[dict], mapping: dict[str, str]) -> list[dict]:
    cleaned_rows: list[dict] = []
    for row in rows:
        cleaned: dict = {}
        for column, value in row.items():
            kind = mapping.get(column, "category")
            if kind == "ignore":
                continue
            if kind == "number":
                cleaned[column] = parse_number(value)
            elif kind == "date":
                cleaned[column] = normalize_date(value)
            else:
                cleaned[column] = None if value is None else str(value).strip()
        cleaned_rows.append(cleaned)
    return cleaned_rows


def cleanup_expired_uploads(max_age_hours: int | None = None) -> int:
    """Remove uploads temporários mais antigos que o TTL configurado."""
    ttl_hours = max_age_hours if max_age_hours is not None else settings.upload_temp_ttl_hours
    if ttl_hours <= 0 or not TMP_DIR.exists():
        return 0
    cutoff = time.time() - ttl_hours * 3600
    removed = 0
    for path in TMP_DIR.glob("*.json"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed


def store_parsed_upload(
    user_id: str,
    parsed: ParsedUpload,
    primary_color: str,
    secondary_color: str,
) -> str:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    cleanup_expired_uploads()
    upload_id = secrets.token_urlsafe(24)
    payload = {
        "user_id": str(user_id),
        "filename": parsed.filename,
        "columns": parsed.columns,
        "rows": parsed.rows,
        "mapping": parsed.mapping,
        "sheet_names": parsed.sheet_names,
        "primary_color": primary_color,
        "secondary_color": secondary_color,
    }
    (TMP_DIR / f"{upload_id}.json").write_text(
        json.dumps(payload, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    return upload_id


def load_parsed_upload(upload_id: str, user_id: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", upload_id or ""):
        raise ETLError("Upload inválido ou expirado.")
    path = TMP_DIR / f"{upload_id}.json"
    if not path.exists():
        raise ETLError("Upload não encontrado. Envie o arquivo novamente.")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ETLError("Não foi possível recuperar o upload.") from exc
    if str(payload.get("user_id")) != str(user_id):
        raise ETLError("Você não tem permissão para processar este upload.")
    return payload


def delete_parsed_upload(upload_id: str) -> None:
    if re.fullmatch(r"[A-Za-z0-9_-]{20,}", upload_id or ""):
        (TMP_DIR / f"{upload_id}.json").unlink(missing_ok=True)
