"""Versión vigente de cada documento legal y registro de su aceptación.

El texto vive en el frontend (src/shared/legal); aquí solo está qué versión rige,
para guardarla con cada aceptación y publicarla en /legal. Al cambiar un texto se
actualizan este archivo y `VERSIONES` en src/shared/legal/empresa.ts;
frontend/scripts/textos_legales.py avisa si no coinciden.
"""
from datetime import date, datetime
from typing import Dict, NamedTuple, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from models.registro import ConsentimientoRegistro


class Version(NamedTuple):
    numero: str
    desde: date

    @property
    def clave(self) -> str:
        """La Política nueva repite el número 1.0 de la anterior: la fecha las distingue."""
        return f"{self.numero} ({self.desde.isoformat()})"


VERSIONES: Dict[str, Version] = {
    "terms": Version("2.0", date(2026, 12, 15)),
    "data": Version("1.0", date(2026, 12, 10)),
    "cookies": Version("1.0", date(2026, 12, 10)),
    "payments": Version("2.0", date(2026, 12, 15)),
}


def registrar_consentimientos(
    db: Session,
    usuario_id: str,
    *,
    terminos: bool,
    datos: bool,
    promociones: bool = False,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> None:
    """Guarda la prueba de lo aceptado: texto, versión, fecha, IP y navegador. Sin commit."""
    v_terminos, v_datos = VERSIONES["terms"].clave, VERSIONES["data"].clave
    ahora = datetime.utcnow()
    for tipo, aceptado, version, texto in (
        ("terminos_uso", terminos, v_terminos, f"Acepto los Términos y Condiciones (versión {v_terminos})"),
        ("tratamiento_datos", datos, v_datos,
         f"Autorizo el tratamiento de mis datos personales según la Política de Tratamiento de Datos (versión {v_datos})"),
        ("promociones", promociones, v_datos, "Quiero recibir novedades y promociones (opcional)"),
    ):
        db.add(ConsentimientoRegistro(
            id=str(uuid4()),
            usuario_id=str(usuario_id),
            tipo=tipo,
            aceptado=bool(aceptado),
            version=version,
            texto_aceptado=texto,
            fecha_hora=ahora,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:500] or None,
        ))
