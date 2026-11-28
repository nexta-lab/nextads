# -*- coding: utf-8 -*-
from odoo import _, models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def action_create_payments(self):
        self.line_ids.move_id._nds_iban_assert_no_alert(_("registrar el pago"))
        return super().action_create_payments()
