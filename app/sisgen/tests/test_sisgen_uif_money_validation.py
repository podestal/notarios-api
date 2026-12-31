from django.test import SimpleTestCase

from sisgen.services.document_search_service import DocumentSearchService


class SisgenUifMoneyValidationTests(SimpleTestCase):
    def _empty_otorgante_rows(self):
        return [
            ("O", 0, "", "LUIS MIGUEL PACO CHOQUE", "N", "46514491"),
            ("O", None, None, "RUTH MERY HUAMANI RUDAS", "N", "47905169"),
        ]

    def test_no_contencioso_skips_monto_origen_errors(self):
        svc = DocumentSearchService()
        doc = {"kardex": "NC1-2026", "cod_ancert": "0215", "idtipkar": 2}
        svc._validate_uif_data(doc, uif_records=self._empty_otorgante_rows())
        self.assertEqual(svc.kardex_errors.get("NC1-2026", []), [])

    def test_testamento_skips_monto_origen_errors(self):
        svc = DocumentSearchService()
        doc = {"kardex": "T1-2026", "cod_ancert": "0215", "idtipkar": 5}
        svc._validate_uif_data(doc, uif_records=self._empty_otorgante_rows())
        self.assertEqual(svc.kardex_errors.get("T1-2026", []), [])

    def test_escritura_still_requires_monto_origen(self):
        svc = DocumentSearchService()
        doc = {"kardex": "K1-2026", "cod_ancert": "0215", "idtipkar": 1}
        svc._validate_uif_data(doc, uif_records=self._empty_otorgante_rows())
        errors = svc.kardex_errors.get("K1-2026", [])
        self.assertTrue(any("Monto inválido" in e for e in errors))
        self.assertTrue(any("origen de fondos" in e.lower() for e in errors))

    def test_vehicular_still_requires_monto_origen(self):
        svc = DocumentSearchService()
        doc = {"kardex": "A1-2026", "cod_ancert": "0215", "idtipkar": 3}
        svc._validate_uif_data(doc, uif_records=self._empty_otorgante_rows())
        errors = svc.kardex_errors.get("A1-2026", [])
        self.assertTrue(any("Monto inválido" in e for e in errors))
        self.assertTrue(any("origen de fondos" in e.lower() for e in errors))

    def test_aclaratoria_0912_skips_monto_origen_on_every_kardex_type(self):
        rows = self._empty_otorgante_rows()
        for kardex, tipkar in (
            ("K1-2026", 1),
            ("N1-2026", 2),
            ("A1-2026", 3),
            ("G1-2026", 4),
        ):
            svc = DocumentSearchService()
            svc._validate_uif_data(
                {"kardex": kardex, "cod_ancert": "0912", "idtipkar": tipkar},
                uif_records=rows,
            )
            self.assertEqual(svc.kardex_errors.get(kardex, []), [])

    def test_aclaratoria_0912_document_gate_skips_medios_moneda(self):
        from unittest.mock import patch

        svc = DocumentSearchService()
        doc = {
            "kardex": "K21-2026",
            "cod_ancert": "0912",
            "idtipkar": 1,
            "numescritura": "18",
            "fechaescritura": "2026-05-29",
            "codactos": "016",
        }
        with patch.object(svc, "_validate_uif_data"), patch.object(
            svc, "_validate_detalle_mediopago_moneda"
        ) as detalle:
            svc._validate_document_data([doc])
        detalle.assert_not_called()
