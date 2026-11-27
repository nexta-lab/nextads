# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    nds_iban_guard_active = fields.Boolean(
        string="Comprobar el IBAN de las facturas de proveedor", default=True)
    nds_iban_guard_block = fields.Boolean(
        string="Bloquear validación y pago si hay alerta de IBAN", default=True)
    nds_iban_guard_user_id = fields.Many2one(
        'res.users', string="Responsable de verificar IBAN",
        domain=[('share', '=', False)],
        help="Recibe la actividad «Verificar IBAN con el proveedor» cuando salta una alerta. "
             "Si se deja vacío, se asigna al responsable de la factura o, si no tiene, al primer "
             "usuario con permiso para validar cuentas bancarias.")
