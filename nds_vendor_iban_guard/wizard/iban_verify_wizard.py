# -*- coding: utf-8 -*-
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.iban_tools import format_iban, normalize_iban


class NdsIbanVerifyWizard(models.TransientModel):
    _name = 'nds.iban.verify.wizard'
    _description = "Verificar el IBAN de una factura de proveedor"

    move_id = fields.Many2one('account.move', required=True, readonly=True, ondelete='cascade')
    partner_id = fields.Many2one(related='move_id.partner_id.commercial_partner_id', string="Proveedor")
    detected = fields.Char(related='move_id.nds_iban_detected', string="IBAN del documento")
    message = fields.Text(related='move_id.nds_iban_message', string="Motivo de la alerta")
    note = fields.Text(
        string="Cómo lo has verificado", required=True,
        help="Ejemplo: «Llamado a Ana (administración) al 964 000 000 que ya teníamos; confirma el "
             "cambio de banco por fusión». No uses teléfonos que vengan en el correo o en la factura.")
    trust_accounts = fields.Boolean(
        string="Añadir el IBAN al proveedor y marcarlo de confianza",
        help="Crea la cuenta bancaria en la ficha del proveedor (si no existe) y activa «Enviar "
             "dinero». Hazlo solo si el proveedor te ha confirmado que es su nueva cuenta.")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        move = self.env['account.move'].browse(res.get('move_id') or self.env.context.get('default_move_id'))
        if move and not move.nds_iban_detected and 'trust_accounts' in fields_list:
            res['trust_accounts'] = False
        return res

    def action_confirm(self):
        self.ensure_one()
        user = self.env.user
        if not user.has_group('account.group_validate_bank_account') and not user.has_group('base.group_system'):
            raise UserError(_("Solo los usuarios con el permiso «Validar cuentas bancarias» pueden "
                              "verificar un IBAN."))
        move = self.move_id
        trusted = []
        if self.trust_accounts:
            if not move.nds_iban_detected:
                raise UserError(_("No hay IBAN en el documento para añadir al proveedor."))
            Bank = self.env['res.partner.bank']
            for iban in [normalize_iban(x) for x in move.nds_iban_detected.split(',')]:
                bank = Bank.with_context(active_test=False).search([
                    ('partner_id', '=', self.partner_id.id), ('sanitized_acc_number', '=', iban)], limit=1)
                if not bank:
                    bank = Bank.create({'partner_id': self.partner_id.id, 'acc_number': iban})
                bank.write({'active': True, 'allow_out_payment': True})
                trusted.append(format_iban(iban))

        move.sudo().with_context(nds_iban_skip_check=True).write({
            'nds_iban_state': 'verified',
            'nds_iban_verified_by_id': user.id,
            'nds_iban_verified_on': fields.Datetime.now(),
            'nds_iban_verified_note': self.note,
        })
        if trusted:
            # Con la cuenta ya de confianza, el control vuelve a su estado real (normalmente «ok»).
            move._nds_iban_check()

        lines = [escape(_("IBAN verificado por %(user)s.", user=user.name)),
                 escape(_("Cómo: %(note)s", note=self.note))]
        if trusted:
            lines.append(escape(_("Cuentas añadidas al proveedor como de confianza: %(list)s.",
                                  list=", ".join(trusted))))
        move.message_post(body=Markup("<br/>").join(lines), message_type='comment',
                          subtype_xmlid='mail.mt_note')
        summary = _("Verificar IBAN con el proveedor")
        move.activity_ids.filtered(lambda a: a.summary == summary).action_feedback(feedback=self.note)
        return {'type': 'ir.actions.act_window_close'}
