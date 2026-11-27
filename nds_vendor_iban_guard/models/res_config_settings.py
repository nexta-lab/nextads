# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    nds_iban_guard_active = fields.Boolean(
        related='company_id.nds_iban_guard_active', readonly=False)
    nds_iban_guard_block = fields.Boolean(
        related='company_id.nds_iban_guard_block', readonly=False)
    nds_iban_guard_user_id = fields.Many2one(
        related='company_id.nds_iban_guard_user_id', readonly=False)
