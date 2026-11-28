# -*- coding: utf-8 -*-
import io

from reportlab.pdfgen import canvas

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.nds_vendor_iban_guard.models.iban_tools import find_ibans, is_valid_iban


def make_iban(country, bban):
    """Calcula los dígitos de control para obtener un IBAN válido de prueba."""
    rearranged = bban + country + '00'
    digits = ''.join(str(int(ch, 36)) for ch in rearranged)
    check = 98 - int(digits) % 97
    return '%s%02d%s' % (country, check, bban)


IBAN_GOOD = make_iban('ES', '21000418450200051332')
IBAN_FRAUD = make_iban('ES', '01825322810123456789')
IBAN_OTHER = make_iban('ES', '00491500051234567892')
IBAN_OWN = make_iban('ES', '00494352432410052268')


def spaced(iban):
    return ' '.join(iban[i:i + 4] for i in range(0, len(iban), 4))


def make_pdf(*lines):
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    y = 800
    for line in lines:
        pdf.drawString(50, y, line)
        y -= 20
    pdf.save()
    return buffer.getvalue()


@tagged('post_install', '-at_install', 'nds_iban_guard')
class TestIbanTools(AccountTestInvoicingCommon):

    def test_find_ibans(self):
        self.assertTrue(is_valid_iban(IBAN_GOOD))
        text = "Forma de pago: transferencia\nIBAN: %s\nBIC: CAIXESBBXXX" % spaced(IBAN_GOOD)
        self.assertEqual(find_ibans(text), [IBAN_GOOD])
        # Con guiones, sin espacios y repetido: una sola vez.
        text = "%s / %s" % (IBAN_GOOD.replace('ES', 'ES-', 1), IBAN_GOOD)
        self.assertEqual(find_ibans(text), [IBAN_GOOD])
        # Dígitos de control incorrectos: se ignora.
        wrong = IBAN_GOOD[:-1] + ('0' if IBAN_GOOD[-1] != '0' else '1')
        self.assertEqual(find_ibans("IBAN %s" % wrong), [])
        # En España el BBAN es solo numérico: letras pegadas al número no forman un IBAN.
        self.assertEqual(find_ibans("ES10 8B16 7310 10NE XTAS OLUC"), [])
        # Palabras que empiezan como un IBAN no cuentan.
        self.assertEqual(find_ibans("PROVEEDORES12 S.L. y ES12 sin más"), [])


@tagged('post_install', '-at_install', 'nds_iban_guard')
class TestIbanGuard(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.groups_id += cls.env.ref('account.group_validate_bank_account')
        cls.vendor = cls.env['res.partner'].create({'name': 'Proveedor de pruebas', 'is_company': True})
        cls.good_bank = cls.env['res.partner.bank'].create({
            'partner_id': cls.vendor.id, 'acc_number': IBAN_GOOD, 'allow_out_payment': True})
        cls.other_partner = cls.env['res.partner'].create({'name': 'Otra empresa'})
        cls.env['res.partner.bank'].create({'partner_id': cls.other_partner.id, 'acc_number': IBAN_OTHER})
        cls.env['res.partner.bank'].create({
            'partner_id': cls.env.company.partner_id.id, 'acc_number': IBAN_OWN})

    def _bill(self, *pdf_lines):
        bill = self.init_invoice('in_invoice', partner=self.vendor, invoice_date='2026-11-01', amounts=[100])
        if pdf_lines:
            self.env['ir.attachment'].create({
                'name': 'factura.pdf', 'res_model': 'account.move', 'res_id': bill.id,
                'mimetype': 'application/pdf', 'raw': make_pdf(*pdf_lines)})
        return bill

    def test_trusted_iban_can_be_posted(self):
        bill = self._bill("Factura 1", "IBAN: %s" % spaced(IBAN_GOOD), "Domiciliar en %s" % spaced(IBAN_OWN))
        self.assertEqual(bill.nds_iban_state, 'ok')
        self.assertEqual(bill.nds_iban_detected, spaced(IBAN_GOOD))
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_changed_iban_blocks_and_creates_activity(self):
        bill = self._bill("Factura 2", "Nueva cuenta: %s" % spaced(IBAN_FRAUD))
        self.assertEqual(bill.nds_iban_state, 'unknown')
        self.assertTrue(bill.nds_iban_alert)
        self.assertIn(spaced(IBAN_FRAUD), bill.nds_iban_message)
        self.assertTrue(bill.activity_ids.filtered(lambda a: a.summary == "Verificar IBAN con el proveedor"))
        with self.assertRaises(UserError):
            bill.action_post()
        self.assertEqual(bill.state, 'draft')
        self.assertIn(bill, self.env['account.move'].search([('nds_iban_alert', '=', True)]))

    def test_iban_of_other_partner(self):
        bill = self._bill("IBAN %s" % spaced(IBAN_OTHER))
        self.assertEqual(bill.nds_iban_state, 'other_partner')
        self.assertIn('Otra empresa', bill.nds_iban_message)

    def test_untrusted_account(self):
        self.good_bank.allow_out_payment = False
        bill = self._bill("IBAN %s" % spaced(IBAN_GOOD))
        self.assertEqual(bill.nds_iban_state, 'untrusted')

    def test_no_iban_in_pdf(self):
        # Sin IBAN en el PDF pero con la cuenta de confianza del proveedor en la factura: correcto.
        bill = self._bill("Factura sin cuenta bancaria", "Pago por domiciliación")
        self.assertEqual(bill.partner_bank_id, self.good_bank)
        self.assertEqual(bill.nds_iban_state, 'ok')
        bill.action_post()
        self.assertEqual(bill.state, 'posted')
        # Proveedor sin cuentas bancarias y PDF sin IBAN: se informa, sin bloquear.
        vendor2 = self.env['res.partner'].create({'name': 'Proveedor sin banco'})
        bill2 = self.init_invoice('in_invoice', partner=vendor2, invoice_date='2026-11-01', amounts=[50])
        self.env['ir.attachment'].create({
            'name': 'f.pdf', 'res_model': 'account.move', 'res_id': bill2.id,
            'mimetype': 'application/pdf', 'raw': make_pdf("Pago por domiciliación")})
        self.assertEqual(bill2.nds_iban_state, 'no_iban')
        bill2.action_post()
        self.assertEqual(bill2.state, 'posted')

    def test_verify_without_trusting(self):
        bill = self._bill("IBAN %s" % spaced(IBAN_FRAUD))
        wizard = Form(self.env['nds.iban.verify.wizard'].with_context(default_move_id=bill.id))
        wizard.note = "Llamado al teléfono de siempre; confirman pago puntual a esta cuenta"
        wizard.save().action_confirm()
        self.assertEqual(bill.nds_iban_state, 'verified')
        self.assertEqual(bill.nds_iban_verified_by_id, self.env.user)
        self.assertFalse(bill.activity_ids.filtered(lambda a: a.summary == "Verificar IBAN con el proveedor"))
        # Volver a comprobar con los mismos IBAN mantiene la verificación.
        bill.action_nds_iban_check()
        self.assertEqual(bill.nds_iban_state, 'verified')
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_verify_and_trust_new_account(self):
        bill = self._bill("IBAN %s" % spaced(IBAN_FRAUD))
        wizard = Form(self.env['nds.iban.verify.wizard'].with_context(default_move_id=bill.id))
        wizard.note = "Confirmado cambio de banco con Ana (administración)"
        wizard.trust_accounts = True
        wizard.save().action_confirm()
        new_bank = self.vendor.bank_ids.filtered(lambda b: b.sanitized_acc_number == IBAN_FRAUD)
        self.assertTrue(new_bank.allow_out_payment)
        self.assertEqual(bill.nds_iban_state, 'ok')

    def test_payment_blocked_on_alert(self):
        bill = self._bill("IBAN %s" % spaced(IBAN_GOOD))
        bill.action_post()
        bill.sudo().write({'nds_iban_state': 'unknown', 'nds_iban_message': 'prueba'})
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({})
        with self.assertRaises(UserError):
            wizard.action_create_payments()

    def test_disabled_in_settings(self):
        self.env.company.nds_iban_guard_active = False
        bill = self._bill("IBAN %s" % spaced(IBAN_FRAUD))
        self.assertEqual(bill.nds_iban_state, 'na')
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    def test_first_account_of_vendor(self):
        vendor2 = self.env['res.partner'].create({'name': 'Proveedor nuevo'})
        bill = self.init_invoice('in_invoice', partner=vendor2, invoice_date='2026-11-01', amounts=[50])
        self.env['ir.attachment'].create({
            'name': 'f.pdf', 'res_model': 'account.move', 'res_id': bill.id,
            'mimetype': 'application/pdf', 'raw': make_pdf("IBAN %s" % spaced(IBAN_FRAUD))})
        self.assertEqual(bill.nds_iban_state, 'untrusted')
        self.assertIn('aún no tiene ninguna cuenta', bill.nds_iban_message)

    def test_posted_bill_check_without_activity(self):
        bill = self._bill("IBAN %s" % spaced(IBAN_GOOD))
        bill.action_post()
        self.env['ir.attachment'].create({
            'name': 'otra.pdf', 'res_model': 'account.move', 'res_id': bill.id,
            'mimetype': 'application/pdf', 'raw': make_pdf("IBAN %s" % spaced(IBAN_FRAUD))})
        bill.action_nds_iban_check()
        self.assertEqual(bill.nds_iban_state, 'unknown')
        self.assertFalse(bill.activity_ids)

    def test_selected_untrusted_bank_without_pdf(self):
        new_bank = self.env['res.partner.bank'].create({'partner_id': self.vendor.id, 'acc_number': IBAN_FRAUD})
        bill = self.init_invoice('in_invoice', partner=self.vendor, invoice_date='2026-11-01', amounts=[100])
        bill.partner_bank_id = new_bank
        self.assertEqual(bill.nds_iban_state, 'untrusted')
