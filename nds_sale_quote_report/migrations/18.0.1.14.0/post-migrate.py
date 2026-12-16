# -*- coding: utf-8 -*-
"""Fichas de servicio de NextaDS como documentos del Quote Builder ("dentro del presupuesto").

Quedan disponibles en la pestaña Quote Builder de cada línea, sin marcar: solo se incluyen
en el PDF si quien prepara el presupuesto las activa."""
import base64
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.misc import file_open

_logger = logging.getLogger(__name__)

FICHAS = [
    # (archivo, nombre del documento, plantillas de producto)
    ('implantacion', "Ficha de servicio · Implantación de Odoo", [262]),
    ('desarrollo', "Ficha de servicio · Desarrollo a medida", [71]),
    ('bolsa-horas', "Ficha de servicio · Bolsa de horas", [119, 141, 75]),
    ('soporte', "Ficha de servicio · Soporte y mantenimiento", [82]),
    ('servidor', "Ficha de servicio · Servidor y copias de seguridad", [73]),
    ('formacion', "Ficha de servicio · Formación en Odoo", [129]),
    ('diagnostico', "Ficha de servicio · Diagnóstico de procesos", [137]),
]


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Doc = env['product.document'].with_context(active_test=False)
    for slug, name, template_ids in FICHAS:
        path = 'nds_sale_quote_report/static/quote_builder/fichas/ficha-%s.pdf' % slug
        with file_open(path, 'rb') as fh:
            datas = base64.b64encode(fh.read())
        for template in env['product.template'].browse(template_ids).exists():
            existing = Doc.search([('res_model', '=', 'product.template'), ('res_id', '=', template.id),
                                   ('name', '=', name + '.pdf')])
            if existing:
                existing.write({'datas': datas})
                continue
            Doc.create({
                'name': name + '.pdf',
                'datas': datas,
                'mimetype': 'application/pdf',
                'res_model': 'product.template',
                'res_id': template.id,
                'attached_on_sale': 'inside',
                'sequence': 10,
            })
            _logger.info("nds_sale_quote_report: %s añadida a %s", name, template.display_name)
