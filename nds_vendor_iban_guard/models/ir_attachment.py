# -*- coding: utf-8 -*-
from odoo import api, models


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        move_ids = {
            att.res_id for att in attachments
            if att.res_model == 'account.move' and att.res_id and att.mimetype == 'application/pdf'
        }
        if move_ids:
            moves = self.env['account.move'].browse(move_ids).exists()
            moves._nds_iban_check_if_needed()
        return attachments
