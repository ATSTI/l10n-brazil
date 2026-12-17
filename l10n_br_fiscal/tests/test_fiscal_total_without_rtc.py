# Copyright 2026 Engenere.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests.common import Form, SavepointCase, tagged


@tagged("post_install", "-at_install")
class TestFiscalTotalWithoutRTC(SavepointCase):
    """Total of the document without the IBS and the CBS, whichever way the
    company charges them: included in the price or on top of it"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))

        cls.company = cls.env.ref("l10n_br_base.empresa_lucro_presumido")
        cls.partner = cls.env.ref("l10n_br_base.res_partner_cliente1_sp")
        cls.product = cls.env.ref("product.product_product_6")
        cls.operation_line = cls.env.ref("l10n_br_fiscal.fo_venda_venda")
        cls.tax_classification = cls.env.ref("l10n_br_fiscal.tax_classification_000001")
        cls.ibs_tax = cls.tax_classification.tax_ibs_id
        cls.cbs_tax = cls.tax_classification.tax_cbs_id

        # The line takes the classification of the operation line or,
        # when it is empty, of the company
        cls.company.tax_classification_id = cls.tax_classification
        cls.operation_line.tax_classification_id = False

    def _charge_on_top_of_price(self, taxes):
        taxes.mapped("tax_group_id").write({"tax_include": False})

    def _create_document(self):
        doc_form = Form(
            self.env["l10n_br_fiscal.document"].with_context(
                default_fiscal_operation_type="out",
            )
        )
        doc_form.company_id = self.company
        doc_form.partner_id = self.partner
        doc_form.fiscal_operation_id = self.env.ref("l10n_br_fiscal.fo_venda")
        doc_form.document_type_id = self.env.ref("l10n_br_fiscal.document_55")
        doc_form.ind_final = "1"

        with doc_form.fiscal_line_ids.new() as line_form:
            line_form.product_id = self.product
            line_form.fiscal_operation_line_id = self.operation_line
            line_form.quantity = 1.0
            line_form.price_unit = 100.0

        document = doc_form.save()
        line = document.fiscal_line_ids
        self.assertEqual(line.tax_classification_id, self.tax_classification)
        self.assertEqual(line.ibs_tax_id, self.ibs_tax)
        self.assertEqual(line.cbs_tax_id, self.cbs_tax)
        self.assertGreater(line.ibs_value, 0.0)
        self.assertGreater(line.cbs_value, 0.0)
        return document, line

    def test_taxes_included_in_price(self):
        document, _line = self._create_document()

        self.assertAlmostEqual(document.fiscal_total_without_rtc, document.amount_total)

    def test_ibs_and_cbs_on_top_of_price(self):
        included, _line = self._create_document()
        self._charge_on_top_of_price(self.ibs_tax | self.cbs_tax)
        document, line = self._create_document()

        self.assertAlmostEqual(
            document.amount_total,
            included.amount_total + line.ibs_value + line.cbs_value,
        )
        self.assertAlmostEqual(document.fiscal_total_without_rtc, included.amount_total)

    def test_only_cbs_on_top_of_price(self):
        included, _line = self._create_document()
        self._charge_on_top_of_price(self.cbs_tax)
        document, line = self._create_document()

        self.assertAlmostEqual(
            document.amount_total,
            included.amount_total + line.cbs_value,
        )
        self.assertAlmostEqual(document.fiscal_total_without_rtc, included.amount_total)

    def test_follows_the_lines(self):
        """The total is not stored: it follows a change in the lines"""
        self._charge_on_top_of_price(self.ibs_tax | self.cbs_tax)
        document, line = self._create_document()
        before = document.fiscal_total_without_rtc

        line.quantity = 2.0

        self.assertGreater(document.fiscal_total_without_rtc, before)
        self.assertAlmostEqual(
            document.fiscal_total_without_rtc,
            document.amount_total - line.ibs_value - line.cbs_value,
        )

    def test_follows_the_amount_stored_in_the_line(self):
        document, line = self._create_document()
        total = document.fiscal_total_without_rtc

        line.amount_rtc_not_included = 5.0

        self.assertAlmostEqual(document.fiscal_total_without_rtc, total - 5.0)

    def test_taxes_charged_on_top_of_price_later(self):
        """The line keeps how its taxes entered the total: a document computed
        with the IBS and the CBS in the price does not change when the tax
        groups start charging them on top of it"""
        document, _line = self._create_document()
        total = document.amount_total

        self._charge_on_top_of_price(self.ibs_tax | self.cbs_tax)
        document.flush()
        document.invalidate_cache()

        self.assertAlmostEqual(document.amount_total, total)
        self.assertAlmostEqual(document.fiscal_total_without_rtc, total)

    def test_taxes_included_in_price_later(self):
        """A document computed with the IBS and the CBS on top of the price
        does not change when the tax groups put them back into it"""
        tax_groups = (self.ibs_tax | self.cbs_tax).mapped("tax_group_id")
        tax_groups.write({"tax_include": False})
        document, line = self._create_document()
        total = document.amount_total

        tax_groups.write({"tax_include": True})
        document.flush()
        document.invalidate_cache()

        self.assertAlmostEqual(document.amount_total, total)
        self.assertAlmostEqual(
            document.fiscal_total_without_rtc,
            total - line.ibs_value - line.cbs_value,
        )