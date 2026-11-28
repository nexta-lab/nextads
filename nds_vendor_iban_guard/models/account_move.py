# -*- coding: utf-8 -*-
import base64
import logging

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .iban_tools import find_ibans, format_iban, normalize_iban, pdf_text

_logger = logging.getLogger(__name__)

VENDOR_TYPES = ('in_invoice', 'in_refund', 'in_receipt')
# Estados que bloquean validación y pago.
ALERT_STATES = ('unknown', 'other_partner', 'untrusted')

STATE_SELECTION = [
    ('na', "No aplica"),
    ('pending', "Sin comprobar"),
    ('no_iban', "Sin IBAN en el documento"),
    ('ok', "IBAN de confianza"),
    ('untrusted', "IBAN sin validar"),
    ('unknown', "IBAN desconocido"),
    ('other_partner', "IBAN de otro contacto"),
    ('verified', "Verificado a mano"),
]


class AccountMove(models.Model):
    _inherit = 'account.move'

    nds_iban_state = fields.Selection(
        STATE_SELECTION, string="Control de IBAN", default='na', copy=False, tracking=True,
        index=True, readonly=True)
    nds_iban_detected = fields.Char(
        string="IBAN detectados", copy=False, readonly=True,
        help="IBAN válidos encontrados en el PDF de la factura (sin los de nuestra empresa).")
    nds_iban_message = fields.Text(string="Detalle del control de IBAN", copy=False, readonly=True)
    nds_iban_checked_on = fields.Datetime(string="IBAN comprobado el", copy=False, readonly=True)
    nds_iban_verified_by_id = fields.Many2one(
        'res.users', string="IBAN verificado por", copy=False, readonly=True)
    nds_iban_verified_on = fields.Datetime(string="IBAN verificado el", copy=False, readonly=True)
    nds_iban_verified_note = fields.Text(string="Cómo se verificó el IBAN", copy=False, readonly=True)
    nds_iban_alert = fields.Boolean(
        string="Alerta de IBAN", compute='_compute_nds_iban_alert', search='_search_nds_iban_alert')

    @api.depends('nds_iban_state')
    def _compute_nds_iban_alert(self):
        for move in self:
            move.nds_iban_alert = move.nds_iban_state in ALERT_STATES

    def _search_nds_iban_alert(self, operator, value):
        positive = (operator == '=' and value) or (operator == '!=' and not value)
        return [('nds_iban_state', 'in' if positive else 'not in', list(ALERT_STATES))]

    # ------------------------------------------------------------------ cuándo se comprueba
    def _nds_iban_applies(self):
        self.ensure_one()
        return (
            self.move_type in VENDOR_TYPES
            and self.state == 'draft'
            and self.company_id.nds_iban_guard_active
        )

    def _nds_iban_check_if_needed(self):
        moves = self.filtered(lambda m: m._nds_iban_applies())
        if moves:
            moves._nds_iban_check()

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        moves._nds_iban_check_if_needed()
        return moves

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get('nds_iban_skip_check') and (
            {'partner_id', 'partner_bank_id', 'move_type'} & set(vals)
        ):
            self._nds_iban_check_if_needed()
        return res

    # ------------------------------------------------------------------ lectura del PDF
    def _nds_iban_pdf_attachments(self):
        self.ensure_one()
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'account.move'),
            ('res_id', '=', self.id),
            ('mimetype', '=', 'application/pdf'),
        ], order='id desc', limit=5)

    def _nds_iban_read_documents(self):
        """IBAN válidos del PDF de la factura y si había algún PDF que leer."""
        self.ensure_one()
        attachments = self._nds_iban_pdf_attachments()
        found = []
        for attachment in attachments:
            raw = attachment.raw or (attachment.datas and base64.b64decode(attachment.datas))
            for iban in find_ibans(pdf_text(raw)):
                if iban not in found:
                    found.append(iban)
        return found, bool(attachments)

    def _nds_iban_own_numbers(self):
        """IBAN de las empresas de la base de datos: aparecen en facturas de proveedor (domiciliaciones)."""
        banks = self.env['res.partner.bank'].sudo().with_context(active_test=False).search([
            ('partner_id', 'in', self.env['res.company'].sudo().search([]).partner_id.ids),
        ])
        return {normalize_iban(bank.acc_number) for bank in banks}

    # ------------------------------------------------------------------ comparación
    def _nds_iban_evaluate(self, found, has_document):
        """Devuelve (estado, mensaje) para la factura según los IBAN encontrados."""
        self.ensure_one()
        partner = self.partner_id.commercial_partner_id
        if not partner:
            return 'pending', _("Falta el proveedor para comprobar el IBAN.")

        partner_banks = self.env['res.partner.bank'].sudo().with_context(active_test=False).search([
            ('partner_id', 'child_of', partner.id),
        ])
        by_number = {normalize_iban(bank.acc_number): bank for bank in partner_banks}

        problems = []
        state = 'ok'
        severity = {'ok': 0, 'untrusted': 1, 'unknown': 2, 'other_partner': 3}

        def raise_to(new_state):
            nonlocal state
            if severity[new_state] > severity[state]:
                state = new_state

        for iban in found:
            bank = by_number.get(iban)
            if bank and bank.active and bank.allow_out_payment:
                continue
            if bank:
                raise_to('untrusted')
                problems.append(_(
                    "El IBAN %(iban)s está en la ficha del proveedor pero no está validado "
                    "(«Enviar dinero» desactivado).", iban=format_iban(iban)))
                continue
            others = self.env['res.partner.bank'].sudo().search([
                ('sanitized_acc_number', '=', iban),
                ('partner_id.commercial_partner_id', '!=', partner.id),
            ], limit=3)
            if not partner_banks:
                # Primera vez que aparece una cuenta de este proveedor: verificar una sola vez.
                raise_to('untrusted')
                problems.append(_(
                    "%(partner)s aún no tiene ninguna cuenta bancaria registrada y la factura indica "
                    "%(iban)s. Verifícala una vez con el proveedor y márcala de confianza.",
                    partner=partner.display_name.rstrip("."), iban=format_iban(iban)))
                continue
            if others:
                raise_to('other_partner')
                problems.append(_(
                    "El IBAN %(iban)s del documento pertenece a otro contacto (%(names)s), "
                    "no a %(partner)s.",
                    iban=format_iban(iban), names=", ".join(others.partner_id.mapped('display_name')),
                    partner=partner.display_name.rstrip(".")))
            else:
                raise_to('unknown')
                problems.append(_(
                    "El IBAN %(iban)s del documento no coincide con ninguna cuenta bancaria de "
                    "%(partner)s.", iban=format_iban(iban), partner=partner.display_name.rstrip(".")))

        selected = self.partner_bank_id
        if selected and normalize_iban(selected.acc_number) not in found and not selected.allow_out_payment:
            raise_to('untrusted')
            problems.append(_(
                "La cuenta bancaria indicada en la factura (%(iban)s) no está validada.",
                iban=format_iban(selected.acc_number)))

        if problems:
            trusted = partner_banks.filtered(lambda b: b.active and b.allow_out_payment)
            if not partner_banks:
                pass
            elif trusted:
                problems.append(_("Cuentas de confianza del proveedor: %(list)s.",
                                  list=", ".join(format_iban(b.acc_number) for b in trusted)))
            else:
                problems.append(_("El proveedor no tiene ninguna cuenta bancaria de confianza."))
            return state, "\n".join(problems)

        if found:
            return 'ok', _("Los IBAN del documento coinciden con cuentas de confianza del proveedor.")
        if selected:
            return 'ok', _("No hay IBAN en el documento; la cuenta indicada en la factura es de confianza.")
        if has_document:
            return 'no_iban', _("No se ha encontrado ningún IBAN en el PDF (puede ser una imagen escaneada "
                                "o una factura que se paga por domiciliación).")
        return 'pending', _("Aún no hay PDF de la factura para comprobar el IBAN.")

    def _nds_iban_check(self):
        """Lee el PDF, compara y guarda el resultado. Avisa en el historial y crea la actividad."""
        own = self._nds_iban_own_numbers() if self else set()
        for move in self:
            if move.move_type not in VENDOR_TYPES:
                continue
            found, has_document = move._nds_iban_read_documents()
            found = [iban for iban in found if iban not in own]
            state, message = move._nds_iban_evaluate(found, has_document)
            detected = ", ".join(format_iban(iban) for iban in found) or False

            previous_state = move.nds_iban_state
            if previous_state == 'verified' and detected == move.nds_iban_detected and state in ALERT_STATES:
                # Ya se verificó a mano esta misma combinación de IBAN: se mantiene.
                state = 'verified'
                message = move.nds_iban_message

            move.with_context(nds_iban_skip_check=True).sudo().write({
                'nds_iban_state': state,
                'nds_iban_detected': detected,
                'nds_iban_message': message,
                'nds_iban_checked_on': fields.Datetime.now(),
            })
            if state in ALERT_STATES and previous_state not in ALERT_STATES and move.state == 'draft':
                move._nds_iban_notify_alert()
        return True

    # ------------------------------------------------------------------ avisos
    def _nds_iban_responsible(self):
        self.ensure_one()
        user = self.company_id.nds_iban_guard_user_id or self.invoice_user_id
        if user and not user.share and user.active:
            return user
        group = self.env.ref('account.group_validate_bank_account', raise_if_not_found=False)
        users = group.sudo().users.filtered(lambda u: u.active and not u.share) if group else False
        return users[:1] if users else self.env.user

    def _nds_iban_notify_alert(self):
        self.ensure_one()
        body = Markup("<p><b>%s</b></p><p>%s</p><p>%s</p>") % (
            _("Alerta antifraude: revisar el IBAN de esta factura antes de pagarla."),
            Markup("<br/>").join(escape(line) for line in (self.nds_iban_message or '').split("\n")),
            _("Llama al proveedor a un teléfono que ya tengáis (no al que venga en el correo o en la "
              "factura) y confirma la cuenta antes de verificarla."),
        )
        self.sudo().message_post(body=body, message_type='comment', subtype_xmlid='mail.mt_note')
        summary = _("Verificar IBAN con el proveedor")
        if not self.activity_ids.filtered(lambda a: a.summary == summary):
            self.sudo().activity_schedule(
                'mail.mail_activity_data_todo',
                summary=summary,
                note=self.nds_iban_message,
                user_id=self._nds_iban_responsible().id,
            )

    def _nds_iban_assert_no_alert(self, action_label):
        blocked = self.filtered(
            lambda m: m.move_type in VENDOR_TYPES and m.nds_iban_state in ALERT_STATES
            and m.company_id.nds_iban_guard_active and m.company_id.nds_iban_guard_block)
        if blocked:
            names = ", ".join(m.ref or m.name or "/" for m in blocked)
            raise UserError(_(
                "No se puede %(action)s: hay una alerta antifraude de IBAN en %(moves)s.\n\n"
                "%(detail)s\n\n"
                "Verifica la cuenta llamando al proveedor a un teléfono de confianza y pulsa "
                "«Verificar IBAN» en la factura (requiere el permiso «Validar cuentas bancarias»).",
                action=action_label,
                moves=names,
                detail=blocked[0].nds_iban_message or '',
            ))

    # ------------------------------------------------------------------ validación
    def action_post(self):
        pending = self.filtered(lambda m: m._nds_iban_applies() and m.nds_iban_state in ('na', 'pending'))
        if pending:
            pending._nds_iban_check()
        self._nds_iban_assert_no_alert(_("validar la factura"))
        return super().action_post()

    def _post(self, soft=True):
        if soft:
            # Publicación automática (facturas con fecha futura): se aparta la factura con alerta.
            blocked = self.filtered(
                lambda m: m.move_type in VENDOR_TYPES and m.nds_iban_state in ALERT_STATES
                and m.company_id.nds_iban_guard_active and m.company_id.nds_iban_guard_block)
            for move in blocked:
                move.sudo().message_post(
                    body=_("No se ha publicado automáticamente por la alerta antifraude de IBAN."),
                    message_type='comment', subtype_xmlid='mail.mt_note')
            return super(AccountMove, self - blocked)._post(soft=soft)
        self._nds_iban_assert_no_alert(_("validar la factura"))
        return super()._post(soft=soft)

    # ------------------------------------------------------------------ botones
    def action_nds_iban_check(self):
        for move in self:
            if move.move_type not in VENDOR_TYPES:
                raise UserError(_("El control de IBAN solo se aplica a facturas de proveedor."))
        self._nds_iban_check()
        return True

    def action_nds_iban_verify(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_validate_bank_account') \
                and not self.env.user.has_group('base.group_system'):
            raise UserError(_("Solo los usuarios con el permiso «Validar cuentas bancarias» pueden "
                              "verificar un IBAN."))
        return {
            'name': _("Verificar IBAN"),
            'type': 'ir.actions.act_window',
            'res_model': 'nds.iban.verify.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_id': self.id},
        }
