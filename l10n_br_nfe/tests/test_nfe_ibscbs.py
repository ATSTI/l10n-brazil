# Copyright 2025
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from decimal import Decimal

from odoo.tests import SavepointCase, tagged


@tagged("post_install", "-at_install")
class TestNFeIBSCBS(SavepointCase):
    """Test IBSCBS field export and computation in NFe documents"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        # Get or create company
        cls.company = cls.env.ref("base.main_company")
        if not cls.company.partner_id.state_id:
            # Create a state if needed
            cls.state = cls.env["res.country.state"].create(
                {
                    "name": "Test State",
                    "code": "TS",
                    "country_id": cls.env.ref("base.br").id,
                    "ibge_code": "35",
                }
            )
            cls.company.partner_id.state_id = cls.state

        # Get or create partner
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Test Partner",
                "is_company": True,
                "cnpj_cpf": "65910976000147",
            }
        )

        # Get or create product
        cls.product = cls.env["product.product"].create(
            {
                "name": "Test Product",
                "default_code": "TEST001",
                "list_price": 100.0,
            }
        )

        cls.tax_classification = cls.env[
            "l10n_br_fiscal.tax.classification"
        ].search([("code", "=", "000001")], limit=1) or cls.env[
            "l10n_br_fiscal.tax.classification"
        ].create(
            {
                "name": "Test Classification",
                "code": "000001",
            }
        )

        # Create fiscal document
        cls.document = cls.env["l10n_br_fiscal.document"].create(
            {
                "company_id": cls.company.id,
                "partner_id": cls.partner.id,
                "fiscal_operation_type": "out",
                "document_type_id": cls.env.ref("l10n_br_fiscal.document_55").id,
            }
        )

    def test_export_field_ibscbs_with_ibs_value(self):
        """Test _export_field for IBSCBS with IBS value"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        # Write computed fields directly for testing
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_percent": 10.0,
                "ibs_base": 100.0,
            }
        )

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.CST, "000")
        self.assertEqual(result.cClassTrib, "000001")
        self.assertIsNotNone(result.gIBSCBS)
        self.assertEqual(result.gIBSCBS.vBC, "100.00")
        self.assertEqual(result.gIBSCBS.gIBSUF.vIBSUF, "10.00")
        self.assertEqual(result.gIBSCBS.vIBS, "10.00")

    def test_export_field_ibscbs_with_cbs_value(self):
        """Test _export_field for IBSCBS with CBS value"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "cbs_value": 5.0,
                "cbs_percent": 5.0,
                "cbs_base": 100.0,
            }
        )

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.gIBSCBS.gCBS.vCBS, "5.00")

    def test_export_field_ibscbs_with_both_values(self):
        """Test _export_field for IBSCBS with both IBS and CBS values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_percent": 10.0,
                "ibs_base": 100.0,
                "cbs_value": 5.0,
                "cbs_percent": 5.0,
                "cbs_base": 100.0,
            }
        )

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.gIBSCBS.vIBS, "10.00")
        self.assertEqual(result.gIBSCBS.gCBS.vCBS, "5.00")

    def test_export_field_ibscbs_without_values(self):
        """Test _export_field for IBSCBS without IBS or CBS values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
            }
        )

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertFalse(result)

    def test_export_field_ibscbs_with_tax_classification(self):
        """Test _export_field for IBSCBS with tax classification"""
        # Create tax classification
        tax_classification = self.env["l10n_br_fiscal.tax.classification"].create(
            {
                "name": "Test Classification",
                "code": "000123",
            }
        )

        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": tax_classification.id,
            }
        )
        line.write({"ibs_value": 10.0})

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.cClassTrib, "000123")

    def test_export_field_ibscbs_with_ibs_cst(self):
        """Test _export_field for IBSCBS with IBS CST"""
        # Get or create IBS tax group
        ibs_tax_group = self.env.ref("l10n_br_fiscal.tax_group_ibs")
        # Create IBS CST
        ibs_cst = self.env["l10n_br_fiscal.cst"].create(
            {
                "name": "IBS CST Test",
                "code": "50",
                "cst_type": "out",
                "tax_group_id": ibs_tax_group.id,
            }
        )

        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "ibs_cst_id": ibs_cst.id,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write({"ibs_value": 10.0})

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.CST, "50")

    def test_export_field_ibscbs_with_cbs_cst(self):
        """Test _export_field for IBSCBS with CBS CST"""
        # Get or create CBS tax group
        cbs_tax_group = self.env.ref("l10n_br_fiscal.tax_group_cbs")
        # Create CBS CST
        cbs_cst = self.env["l10n_br_fiscal.cst"].create(
            {
                "name": "CBS CST Test",
                "code": "60",
                "cst_type": "out",
                "tax_group_id": cbs_tax_group.id,
            }
        )

        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "cbs_cst_id": cbs_cst.id,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write({"cbs_value": 5.0})

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.CST, "60")

    def test_export_field_ibscbs_calculated_ibs_uf(self):
        """Test _export_field for IBSCBS with calculated IBS UF value"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id
            }
        )
        # Need at least a minimal value to pass the initial check
        # Then it will calculate from base and percent
        line.write(
            {
                "ibs_percent": 10.0,
                "ibs_base": 100.0,
            }
        )

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        # vIBSUF should use ibs_value directly when available
        self.assertEqual(result.gIBSCBS.gIBSUF.vIBSUF, "10.00")
        self.assertEqual(result.gIBSCBS.gIBSUF.pIBSUF, "10.0000")

    def test_export_field_ibscbs_calculated_cbs(self):
        """Test _export_field for IBSCBS with calculated CBS value"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id
            }
        )
        # Need at least a minimal value to pass the initial check
        # Then it will calculate from base and percent
        line.write(
            {
                "cbs_percent": 5.0,
                "cbs_base": 100.0,
            }
        )

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        # vCBS should use cbs_value directly when available
        self.assertEqual(result.gIBSCBS.gCBS.vCBS, "5.00")
        self.assertEqual(result.gIBSCBS.gCBS.pCBS, "5.0000")

    def test_export_many2one_ibscbs(self):
        """Test _export_many2one for IBSCBS"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_percent": 10.0,
                "ibs_base": 100.0,
            }
        )

        result = line._export_many2one("nfe40_IBSCBS", False)
        self.assertIsNotNone(result)
        self.assertEqual(result.CST, "000")
        self.assertIsNotNone(result.gIBSCBS)

    def test_export_many2one_ibscbs_without_values(self):
        """Test _export_many2one for IBSCBS without values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
            }
        )

        result = line._export_many2one("nfe40_IBSCBS", False)
        self.assertFalse(result)

    def test_export_fields_nfe_40_imposto_with_ibs(self):
        """Test _export_fields_nfe_40_imposto adds IBSCBS to export_dict"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_percent": 10.0,
                "ibs_base": 100.0,
                "tax_icms_or_issqn": "icms",
            }
        )
        # Force compute of nfe40_choice_imposto
        line._compute_nfe40_choice_imposto()

        # Include all fields that the method may try to remove
        xsd_fields = [
            "nfe40_ICMS",
            "nfe40_ISSQN",
            "nfe40_II",
            "nfe40_ICMSUFDest",
            "nfe40_PISST",
            "nfe40_COFINSST",
            "nfe40_IPI",
            "nfe40_IBSCBS",
        ]
        export_dict = {}
        line._export_fields_nfe_40_imposto(xsd_fields, None, export_dict)

        self.assertIn("IBSCBS", export_dict)
        self.assertIsNotNone(export_dict["IBSCBS"])

    def test_export_fields_nfe_40_imposto_without_ibs_cbs(self):
        """Test _export_fields_nfe_40_imposto removes IBSCBS when no values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
            }
        )
        line.write(
            {
                "tax_icms_or_issqn": "icms",
            }
        )
        # Force compute of nfe40_choice_imposto
        line._compute_nfe40_choice_imposto()

        # Include all fields that the method may try to remove
        xsd_fields = [
            "nfe40_ICMS",
            "nfe40_ISSQN",
            "nfe40_II",
            "nfe40_ICMSUFDest",
            "nfe40_PISST",
            "nfe40_COFINSST",
            "nfe40_IPI",
            "nfe40_IBSCBS",
        ]
        export_dict = {}
        line._export_fields_nfe_40_imposto(xsd_fields, None, export_dict)

        self.assertNotIn("IBSCBS", export_dict)
        self.assertNotIn("nfe40_IBSCBS", xsd_fields)

    def test_compute_nfe40_ibscbstot_fields_empty(self):
        """Test _compute_nfe40_IBSCBSTot_fields with no lines"""
        self.document.fiscal_line_ids = False
        self.document._compute_nfe40_IBSCBSTot_fields()

        self.assertEqual(self.document.nfe40_vBCIBSCBS, 0.0)
        self.assertEqual(self.document.nfe40_vIBS, 0.0)
        self.assertEqual(self.document.nfe40_vCBS, 0.0)

    def test_compute_nfe40_ibscbstot_fields_with_ibs(self):
        """Test _compute_nfe40_IBSCBSTot_fields with IBS values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_base": 100.0,
                "ibs_percent": 10.0
            }
        )

        self.document._compute_nfe40_IBSCBSTot_fields()

        self.assertEqual(self.document.nfe40_vBCIBSCBS, 100.0)
        self.assertEqual(self.document.nfe40_vIBS, 10.0)
        self.assertEqual(self.document.nfe40_vIBSUF, 10.0)

    def test_compute_nfe40_ibscbstot_fields_with_cbs(self):
        """Test _compute_nfe40_IBSCBSTot_fields with CBS values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "cbs_value": 5.0,
                "cbs_base": 100.0,
                "cbs_percent": 5.0,
            }
        )

        self.document._compute_nfe40_IBSCBSTot_fields()

        self.assertEqual(self.document.nfe40_vBCIBSCBS, 100.0)
        self.assertEqual(self.document.nfe40_vCBS, 5.0)

    def test_compute_nfe40_ibscbstot_fields_with_multiple_lines(self):
        """Test _compute_nfe40_IBSCBSTot_fields with multiple lines"""
        line1 = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line1.write(
            {
                "ibs_value": 10.0,
                "ibs_base": 100.0,
                "ibs_percent": 10.0,
            }
        )

        line2 = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 200.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line2.write(
            {
                "ibs_value": 20.0,
                "ibs_base": 200.0,
                "ibs_percent": 10.0,
            }
        )

        self.document._compute_nfe40_IBSCBSTot_fields()

        self.assertEqual(self.document.nfe40_vBCIBSCBS, 300.0)
        self.assertEqual(self.document.nfe40_vIBS, 30.0)
        self.assertEqual(self.document.nfe40_vIBSUF, 30.0)

    def test_export_field_ibscbstot_with_values(self):
        """Test _export_field for IBSCBSTot with IBS/CBS values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_base": 100.0,
                "ibs_percent": 10.0
            }
        )

        result = self.document._export_field("nfe40_IBSCBSTot", self.document, None)
        self.assertIsNotNone(result)
        self.assertEqual(result.vBCIBSCBS, "100.00")
        self.assertIsNotNone(result.gIBS)
        self.assertEqual(result.gIBS.vIBS, "10.00")
        self.assertIsNotNone(result.gCBS)

    def test_export_field_ibscbstot_without_values(self):
        """Test _export_field for IBSCBSTot without IBS/CBS values"""
        result = self.document.with_context(spec_schema="nfe")._export_field(
            "nfe40_IBSCBSTot", self.document, None
        )
        self.assertFalse(result)

    def test_export_many2one_ibscbstot_with_values(self):
        """Test _export_many2one for IBSCBSTot with values"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id,
            }
        )
        line.write(
            {
                "ibs_value": 10.0,
                "ibs_base": 100.0,
            }
        )

        # The method checks if there are values and returns False if not
        # We test the logic through _export_field which is the main entry point
        result = self.document.with_context(spec_schema="nfe")._export_field(
            "nfe40_IBSCBSTot", self.document, None
        )
        # Should not return False when there are values
        self.assertTrue(result)

    def test_export_many2one_ibscbstot_without_values(self):
        """Test _export_many2one for IBSCBSTot without values"""
        # Test through _export_field which is the main entry point
        result = self.document.with_context(spec_schema="nfe")._export_field(
            "nfe40_IBSCBSTot", self.document, None
        )
        self.assertFalse(result)

    def test_export_field_ibscbs_base_fallback(self):
        """Test _export_field for IBSCBS uses price_gross as base fallback"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id
            }
        )
        # No ibs_base or cbs_base, should use price_gross
        line.write({"ibs_value": 10.0})

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        # Should use price_gross (100.0) as base
        self.assertEqual(result.gIBSCBS.vBC, "100.00")

    def test_export_field_ibscbs_ibs_municipal_zero(self):
        """Test _export_field for IBSCBS sets IBS Municipal to zero"""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "quantity": 1.0,
                "price_unit": 100.0,
                "tax_classification_id": self.tax_classification.id
            }
        )
        line.write({"ibs_value": 10.0})

        result = line._export_field("nfe40_IBSCBS", None, None)
        self.assertIsNotNone(result)
        # IBS Municipal should be zero
        self.assertEqual(result.gIBSCBS.gIBSMun.vIBSMun, "0.00")
        self.assertEqual(result.gIBSCBS.gIBSMun.pIBSMun, "0.0000")


@tagged("post_install", "-at_install")
class TestNFeVNF(SavepointCase):
    """Test that vNF leaves the IBS and the CBS out (NT 2025.002)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))

        cls.company = cls.env.ref("l10n_br_base.empresa_lucro_presumido")
        cls.partner = cls.env.ref("l10n_br_base.res_partner_cliente1_sp")
        cls.product = cls.env.ref("product.product_product_6")
        cls.fiscal_operation = cls.env.ref("l10n_br_fiscal.fo_venda")
        cls.operation_line = cls.env.ref("l10n_br_fiscal.fo_venda_venda")
        cls.tax_classification = cls.env.ref("l10n_br_fiscal.tax_classification_000001")
        cls.ibs_tax = cls.tax_classification.tax_ibs_id
        cls.cbs_tax = cls.tax_classification.tax_cbs_id

        # The line takes the classification of the operation line or,
        # when it is empty, of the company
        cls.company.tax_classification_id = cls.tax_classification
        cls.operation_line.tax_classification_id = False
        # Every test starts with both taxes included in the price
        (cls.ibs_tax | cls.cbs_tax).mapped("tax_group_id").write({"tax_include": True})

        cls.document = cls.env["l10n_br_fiscal.document"].create(
            {
                "company_id": cls.company.id,
                "partner_id": cls.partner.id,
                "fiscal_operation_type": "out",
                "fiscal_operation_id": cls.fiscal_operation.id,
                "document_type_id": cls.env.ref("l10n_br_fiscal.document_55").id,
            }
        )

    def _create_line_with_computed_taxes(self):
        """Create a line whose IBS and CBS come from the fiscal engine.
        In 14.0 create() computes no taxes, the onchanges do."""
        line = self.env["l10n_br_fiscal.document.line"].create(
            {
                "document_id": self.document.id,
                "product_id": self.product.id,
                "fiscal_operation_id": self.fiscal_operation.id,
                "quantity": 1.0,
            }
        )
        line._onchange_product_id_fiscal()
        line.fiscal_operation_line_id = self.operation_line
        line._onchange_fiscal_operation_line_id()

        self.assertEqual(line.tax_classification_id, self.tax_classification)
        self.assertGreater(line.ibs_value, 0.0)
        self.assertGreater(line.cbs_value, 0.0)
        return line

    def _charge_on_top_of_price(self, taxes):
        taxes.mapped("tax_group_id").write({"tax_include": False})

    def _export_vnf(self):
        total = self.document._build_binding(
            spec_schema="nfe", spec_version="40", class_name="nfe.40.total"
        )
        return Decimal(total.ICMSTot.vNF)

    def _to_decimal(self, value):
        return Decimal(f"{value:.2f}")

    def test_vnf_without_ibs_and_cbs(self):
        """Test vNF leaves out both taxes charged on top of the price"""
        self._charge_on_top_of_price(self.ibs_tax | self.cbs_tax)
        line = self._create_line_with_computed_taxes()

        self.assertEqual(
            self._export_vnf(),
            self._to_decimal(self.document.amount_total)
            - self._to_decimal(line.ibs_value + line.cbs_value),
        )

    def test_vnf_keeps_the_tax_included_in_price(self):
        """Test only the tax charged on top of the price leaves vNF"""
        self._charge_on_top_of_price(self.cbs_tax)
        line = self._create_line_with_computed_taxes()

        self.assertEqual(
            self._export_vnf(),
            self._to_decimal(self.document.amount_total)
            - self._to_decimal(line.cbs_value),
        )

    def test_vnf_equals_vnftot_with_taxes_included_in_price(self):
        """Test vNF is the whole total while both taxes are in the price"""
        self._create_line_with_computed_taxes()

        self.assertEqual(
            self._export_vnf(), self._to_decimal(self.document.amount_total)
        )

    def test_vnf_of_a_document_computed_with_taxes_included_in_price(self):
        """Test vNF does not change when the tax groups start charging the
        IBS and the CBS on top of the price after the document was computed"""
        self._create_line_with_computed_taxes()
        vnf = self._export_vnf()

        self._charge_on_top_of_price(self.ibs_tax | self.cbs_tax)
        self.document.flush()
        self.document.invalidate_cache()

        self.assertEqual(self._export_vnf(), vnf)
        self.assertEqual(vnf, self._to_decimal(self.document.amount_total))