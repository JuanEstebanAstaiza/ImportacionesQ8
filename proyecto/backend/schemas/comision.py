from pydantic import BaseModel, Field


class ObjecionComisionCreate(BaseModel):
    motivo: str = Field(min_length=5, max_length=2000)
    archivo_id: str = Field(min_length=1, max_length=36)


class PagoComisionRegistro(BaseModel):
    referencia: str | None = Field(default=None, max_length=120)


class ResolucionObjecionComision(BaseModel):
    resolucion: str = Field(min_length=5, max_length=2000)
