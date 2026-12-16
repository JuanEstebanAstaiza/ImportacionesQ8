from pydantic import BaseModel, Field


class ObjecionComisionCreate(BaseModel):
    motivo: str = Field(min_length=5, max_length=2000)
    archivo_id: str = Field(min_length=1, max_length=36)


class PagoComisionRegistro(BaseModel):
    referencia: str | None = Field(default=None, max_length=120)


class TramoComision(BaseModel):
    hasta_cop: int | None = Field(default=None, ge=1)
    tasa_pct: float = Field(ge=0, le=50)


class ConfiguracionComisionUpdate(BaseModel):
    tramos: list[TramoComision] = Field(min_length=1, max_length=10)
    iva_pct: float = Field(ge=0, le=30)
    nota: str | None = Field(default=None, max_length=255)


class SimulacionComision(BaseModel):
    subtotal_cop: int = Field(ge=0, le=100_000_000_000)
    tramos: list[TramoComision] | None = Field(default=None, min_length=1, max_length=10)
    iva_pct: float | None = Field(default=None, ge=0, le=30)


class ResolucionObjecionComision(BaseModel):
    resolucion: str = Field(min_length=5, max_length=2000)


class ComprobanteComisionCreate(BaseModel):
    archivo_id: str = Field(min_length=1, max_length=36)


class CuentaPagoComision(BaseModel):
    banco: str = Field(min_length=2, max_length=80)
    tipo_cuenta: str = Field(pattern="^(ahorros|corriente)$")
    titular: str = Field(min_length=2, max_length=150)
    numero_cuenta: str = Field(min_length=6, max_length=30)
    nit: str | None = Field(default=None, max_length=30)
    instrucciones: str | None = Field(default=None, max_length=500)
    link_epayco: str | None = Field(default=None, max_length=500)
