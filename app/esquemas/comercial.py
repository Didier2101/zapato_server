from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, model_validator

Porcentaje = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Dinero = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class RangoComercial(BaseModel):
    desde: Dinero
    porcentaje_empresa: Porcentaje
    porcentaje_experto: Porcentaje


class ConfiguracionComercialSolicitud(BaseModel):
    iva: Porcentaje
    rangos: list[RangoComercial] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def validar_rangos(self) -> "ConfiguracionComercialSolicitud":
        if self.rangos[0].desde != 0:
            raise ValueError("El primer rango debe comenzar en cero.")
        if any(a.desde >= b.desde for a, b in zip(self.rangos, self.rangos[1:])):
            raise ValueError("Los valores iniciales deben estar ordenados y no repetirse.")
        if any(r.porcentaje_experto * (1 + self.iva / 100) > 100 for r in self.rangos):
            raise ValueError("La comisión del experto y su IVA no pueden superar el valor base.")
        return self


class EstimacionEmpresa(BaseModel):
    base: Decimal
    cargo: Decimal
    iva_cargo: Decimal
    total: Decimal
    porcentaje_empresa: Decimal
    porcentaje_iva: Decimal


class EstimacionExperto(BaseModel):
    base: Decimal
    comision: Decimal
    iva_comision: Decimal
    neto: Decimal
    porcentaje_experto: Decimal
    porcentaje_iva: Decimal
