import unittest
from decimal import Decimal

from pydantic import ValidationError

from app.esquemas.comercial import ConfiguracionComercialSolicitud
from app.servicios.comercial import calcular_estimacion


class PruebasEstimacionesComerciales(unittest.TestCase):
    def setUp(self) -> None:
        self.configuracion = ConfiguracionComercialSolicitud.model_validate({
            "iva": "19",
            "rangos": [{"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "10"}],
        })

    def test_ejemplos_de_usuario(self) -> None:
        for base, total, neto, cargo, iva in [
            ("240000", "268560.00", "211440.00", "24000.00", "4560.00"),
            ("480000", "537120.00", "422880.00", "48000.00", "9120.00"),
            ("700000", "783300.00", "616700.00", "70000.00", "13300.00"),
        ]:
            with self.subTest(base=base):
                empresa, experto = calcular_estimacion(Decimal(base), self.configuracion)
                self.assertEqual(empresa.total, Decimal(total))
                self.assertEqual(experto.neto, Decimal(neto))
                self.assertEqual(empresa.cargo, Decimal(cargo))
                self.assertEqual(experto.comision, Decimal(cargo))
                self.assertEqual(empresa.iva_cargo, Decimal(iva))
                self.assertEqual(experto.iva_comision, Decimal(iva))
                self.assertEqual(empresa.total - experto.neto, 2 * (Decimal(cargo) + Decimal(iva)))

    def test_rangos_y_redondeo(self) -> None:
        config = ConfiguracionComercialSolicitud.model_validate({
            "iva": "19",
            "rangos": [
                {"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "10"},
                {"desde": "100", "porcentaje_empresa": "5", "porcentaje_experto": "5"},
            ],
        })
        empresa, experto = calcular_estimacion(Decimal("100.01"), config)
        self.assertEqual((empresa.cargo, empresa.iva_cargo, empresa.total), (Decimal("5.00"), Decimal("0.95"), Decimal("105.96")))
        self.assertEqual(experto.neto, Decimal("94.06"))
        self.assertEqual(calcular_estimacion(Decimal("100.00"), config)[0].porcentaje_empresa, 5)
        self.assertEqual(calcular_estimacion(Decimal("99.99"), config)[0].porcentaje_empresa, 10)
        empresa, experto = calcular_estimacion(Decimal("0.05"), self.configuracion)
        self.assertEqual(empresa.cargo, Decimal("0.01"))
        self.assertEqual(experto.comision, Decimal("0.01"))

    def test_rechaza_rangos_invalidos_o_neto_negativo(self) -> None:
        for rangos in [
            [{"desde": "1", "porcentaje_empresa": "10", "porcentaje_experto": "10"}],
            [{"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "90"}],
            [{"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "10"},
             {"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "10"}],
        ]:
            with self.subTest(rangos=rangos), self.assertRaises(ValidationError):
                ConfiguracionComercialSolicitud.model_validate({"iva": "19", "rangos": rangos})

    def test_redondeo_no_genera_neto_negativo(self) -> None:
        config = ConfiguracionComercialSolicitud.model_validate({
            "iva": "100",
            "rangos": [{"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "50"}],
        })
        _, experto = calcular_estimacion(Decimal("0.03"), config)
        self.assertEqual(experto.comision, Decimal("0.02"))
        self.assertEqual(experto.iva_comision, Decimal("0.01"))
        self.assertEqual(experto.neto, Decimal("0.00"))
