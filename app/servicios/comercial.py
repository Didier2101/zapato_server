from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.esquemas.comercial import ConfiguracionComercialSolicitud, EstimacionEmpresa, EstimacionExperto
from app.modelos.configuracion_comercial import ConfiguracionComercial

CENTAVO = Decimal("0.01")


def obtener_configuracion(sesion: Session) -> ConfiguracionComercialSolicitud:
    configuracion = sesion.get(ConfiguracionComercial, 1)
    if configuracion is None:
        raise HTTPException(status_code=503, detail="No está configurado el cálculo comercial. Contacta a administración.")
    return ConfiguracionComercialSolicitud.model_validate({
        "iva": configuracion.iva, "rangos": configuracion.rangos,
    })


def calcular_estimacion(
    base: Decimal, configuracion: ConfiguracionComercialSolicitud,
) -> tuple[EstimacionEmpresa, EstimacionExperto]:
    if base < 0:
        raise ValueError("El valor base no puede ser negativo.")
    base = base.quantize(CENTAVO, rounding=ROUND_HALF_UP)
    rango = next(r for r in reversed(configuracion.rangos) if base >= r.desde)

    def monto(valor: Decimal) -> Decimal:
        return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)

    cargo = monto(base * rango.porcentaje_empresa / 100)
    comision = monto(base * rango.porcentaje_experto / 100)
    iva_cargo = monto(cargo * configuracion.iva / 100)
    iva_comision = min(monto(comision * configuracion.iva / 100), base - comision)
    return (
        EstimacionEmpresa(
            base=base, cargo=cargo, iva_cargo=iva_cargo, total=base + cargo + iva_cargo,
            porcentaje_empresa=rango.porcentaje_empresa, porcentaje_iva=configuracion.iva,
        ),
        EstimacionExperto(
            base=base, comision=comision, iva_comision=iva_comision,
            neto=base - comision - iva_comision,
            porcentaje_experto=rango.porcentaje_experto, porcentaje_iva=configuracion.iva,
        ),
    )
