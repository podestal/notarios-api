from unittest.mock import patch

from django.test import SimpleTestCase

from sisgen.services.xml_generator_service import SISGENXmlGenerator
from sisgen.sisgen_acto_xml_rules import doc_permite_objetos_xml


class SisgenXmlGeneratorLegacyTest(SimpleTestCase):
    def setUp(self):
        self.generator = SISGENXmlGenerator()

    def test_medios_pagos_wrapper_when_uif_act_without_rows(self):
        doc = {"cod_ancert": "0215"}
        xml = self.generator._medios_pagos_xml_for_doc(
            doc,
            pat_row=None,
            mp_rows=[],
            tipo_moneda_doc="01",
            total_monto=137000.0,
        )
        self.assertIn("<MediosPagos>", xml)
        self.assertIn("</MediosPagos>", xml)
        self.assertNotIn("<MediosPago>", xml)

    def test_aclaratoria_0912_no_exige_uif_en_participante(self):
        doc = {
            "cod_ancert": "0912",
            "folioini": "1",
            "foliofin": "1",
            "participants": [
                {"idcontratante": "0000001598", "idcondicion": "506", "uif": ""}
            ],
        }
        errs = self.generator._collect_assembly_errors(doc)
        self.assertFalse(any("sin UIF" in err for err in errs))

    def test_acto_con_uif_sigue_exigiendo_rol(self):
        doc = {
            "cod_ancert": "0215",
            "folioini": "1",
            "foliofin": "1",
            "participants": [
                {"idcontratante": "1", "idcondicion": "10", "uif": ""}
            ],
        }
        errs = self.generator._collect_assembly_errors(doc)
        self.assertTrue(any("sin UIF" in err for err in errs))

    def test_medios_pagos_omitted_for_acto_excluido(self):
        doc = {"cod_ancert": "0604"}
        xml = self.generator._medios_pagos_xml_for_doc(
            doc,
            pat_row=None,
            mp_rows=[],
            tipo_moneda_doc="01",
            total_monto=0.0,
        )
        self.assertEqual(xml, "")

    def test_poder_sin_bienes_cuando_acto_0604(self):
        """EC05: 0604 no carga bienes aunque el kardex tenga detallevehicular."""
        doc = {"cod_ancert": "0604", "codactos": "067", "kardex": "K17-2026"}
        self.assertFalse(doc_permite_objetos_xml(doc))
        bienes = (
            self.generator._load_bienes_for_doc(doc)
            if doc_permite_objetos_xml(doc)
            else {
                "predios": [],
                "vehiculos_bienes": [],
                "vehiculos_detalle": [],
                "otros": [],
            }
        )
        self.assertEqual(bienes["vehiculos_detalle"], [])
        self.assertEqual(bienes["vehiculos_bienes"], [])

    def test_rol_n_va_a_no_intervinientes_no_intervenciones(self):
        participants = [
            {
                "idcliente": "8428",
                "uif": "O",
                "idcondicion": "1",
                "idcontratante": "1",
            },
            {
                "idcliente": "8402",
                "uif": "N",
                "idcontratante": "2",
            },
        ]
        xml = self.generator._no_intervinientes_xml(participants, {"8428"})
        self.assertIn("<TipoComparecencia>2</TipoComparecencia>", xml)
        self.assertIn("<ClaseIntervencion>3</ClaseIntervencion>", xml)
        self.assertIn("<IdMaestro>8402</IdMaestro>", xml)

    def test_intervencion_roles_solo_o_b_g(self):
        self.assertEqual(self.generator.INTERVENCION_ROLES, ("O", "B", "G"))
        self.assertEqual(self.generator._participant_rol_representante({"uif": "N"}), "N")
        self.assertEqual(
            self.generator._participant_rol_representante({"repre": "B", "uif": "O"}),
            "B",
        )

    @patch.object(SISGENXmlGenerator, "_cargo_cod_natural", return_value="999")
    @patch.object(SISGENXmlGenerator, "_profesion_cod_natural", return_value="999")
    def test_otra_profesion_omits_cargo_when_cargo_is_999(self, *_mocks):
        """SISGEN XSD: no <Cargo> after <OtraProfesion> (A41-2026 / WILMER case)."""
        person = {
            "detaprofesion": "OTROS DETALLAR",
            "profocupa": "OPERADOR DE MAQUINARIA PESADA",
        }
        xml = self.generator._natural_person_profesion_cargo_xml(person)
        self.assertIn("<OtraProfesion>OTROS DETALLAR</OtraProfesion>", xml)
        self.assertIn(
            "<OtroCargo>OPERADOR DE MAQUINARIA PESADA</OtroCargo>", xml
        )
        self.assertNotIn("<Cargo>", xml)

    @patch.object(SISGENXmlGenerator, "_cargo_cod_natural", return_value="999")
    @patch.object(SISGENXmlGenerator, "_profesion_cod_natural", return_value="036")
    def test_catalog_profesion_keeps_cargo_999_pair(self, *_mocks):
        person = {"profocupa": "COMERCIANTE"}
        xml = self.generator._natural_person_profesion_cargo_xml(person)
        self.assertIn("<Profesion>036</Profesion>", xml)
        self.assertNotIn("<OtraProfesion>", xml)
        self.assertIn("<Cargo>999</Cargo>", xml)
        self.assertIn("<OtroCargo>COMERCIANTE</OtroCargo>", xml)

    def test_descripcion_momento_pago_solo_otro_codigo_99(self):
        """Legacy: catálogo 03 no lleva DescripcionMomentoPago (solo MomentoPago)."""
        desc = self.generator._descripcion_momento_pago(3)
        self.assertEqual(desc, "")

    def test_descripcion_momento_pago_otro_trunca_40(self):
        desc = self.generator._descripcion_momento_pago(
            8,
            "A LA FIRMA DEL INSTRUMENTO PUBLICO NOTARIAL PROTOCOLAR EXTRA",
        )
        self.assertLessEqual(len(desc), 40)
        self.assertTrue(desc)

    def test_medio_pago_xml_sin_descripcion_para_catalogo_03(self):
        row = {
            "codmepag": 1,
            "mp_cod_sisgen": "01",
            "dmp_fpago": "1",
            "dmp_idmon": 1,
            "importemp": "1000",
            "pat_idoppago": 3,
            "pat_exhibiomp": "1",
            "foperacion": "2026-01-15",
        }
        xml = self.generator._medio_pago_xml_block(
            row, fp_pat="1", idopp_pat=3, des_idopp_pat=None, exhib_pat="1"
        )
        self.assertIn("<MomentoPago>3</MomentoPago>", xml)
        self.assertNotIn("<DescripcionMomentoPago>", xml)

    def test_forma_pago_sale_del_patrimonial_no_del_detalle(self):
        """PHP: anticipo de legítima envía D del patrimonial, aunque el medio diga contado."""
        row = {
            "codmepag": 16,
            "mp_cod_sisgen": "090",
            "dmp_fpago": "1",
            "pat_fpago": "4",
            "dmp_idmon": 1,
            "importemp": "175257.40",
            "pat_exhibiomp": "NO",
        }
        xml = self.generator._medio_pago_xml_block(
            row, fp_pat="4", idopp_pat="", des_idopp_pat=None, exhib_pat="NO"
        )
        self.assertIn("<FormaPago>D</FormaPago>", xml)
        self.assertNotIn("<FormaPago>C</FormaPago>", xml)
