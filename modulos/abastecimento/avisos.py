# =================================================================
# AVISOS.PY — Avisos de conferência (não bloqueiam o salvamento)
# =================================================================
import pandas as pd

from . import db
from .export_utils import numero_compacto


def _descricao(ant: dict) -> str:
    data = pd.to_datetime(ant["data"]).strftime("%d/%m/%Y")
    extra = " · ".join(str(x) for x in (ant.get("produto"), ant.get("responsavel")) if x)
    return (f"**{numero_compacto(ant['horimetro'])}** em **{data}**"
            + (f" ({extra})" if extra else ""))


def horimetro_anterior(placa: str, data_iso: str, excluir_id=None) -> dict | None:
    return db.get_horimetro_anterior(placa, data_iso, excluir_id)


def aviso_horimetro(anterior: dict | None, horimetro: float) -> str | None:
    """Texto do aviso quando o horímetro digitado é menor que o anterior."""
    if not anterior or not horimetro or horimetro <= 0:
        return None
    if float(horimetro) < float(anterior["horimetro"]):
        return (f"Horímetro menor que o anterior deste veículo: o último cadastrado é "
                f"{_descricao(anterior)}. Confira o valor — o lançamento pode ser "
                f"salvo mesmo assim.")
    return None


def referencia_horimetro(anterior: dict | None) -> str | None:
    """Linha discreta com o último horímetro, para referência."""
    return f"Anterior: {_descricao(anterior)}" if anterior else None
