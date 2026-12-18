# -*- coding: utf-8 -*-
"""Presupuesto en blanco para ahorrar tinta al imprimir: portada, página 2, pie y fichas de
servicio sin fondos de color; el color queda en líneas finas, títulos, cifras y logotipo.

El encabezado y el pie son noupdate: se sustituye aquí su PDF por el del módulo. Las fichas ya
creadas en los productos se actualizan con su nuevo PDF.
"""
import base64
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools import file_open

_logger = logging.getLogger(__name__)

DOCUMENTS = {
    'nds_sale_quote_report.quotation_document_nds_header': 'nextads_encabezado.pdf',
    'nds_sale_quote_report.quotation_document_nds_footer': 'nextads_pie.pdf',
}

FICHAS = {
    'implantacion': "Ficha de servicio · Implantación de Odoo",
    'desarrollo': "Ficha de servicio · Desarrollo a medida",
    'bolsa-horas': "Ficha de servicio · Bolsa de horas",
    'soporte': "Ficha de servicio · Soporte y mantenimiento",
    'servidor': "Ficha de servicio · Servidor y copias de seguridad",
    'formacion': "Ficha de servicio · Formación en Odoo",
    'diagnostico': "Ficha de servicio · Diagnóstico de procesos",
}


def _read(path):
    with file_open('nds_sale_quote_report/static/quote_builder/' + path, 'rb') as pdf:
        return base64.b64encode(pdf.read())


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid, filename in DOCUMENTS.items():
        document = env.ref(xmlid, raise_if_not_found=False)
        if document:
            document.datas = _read(filename)
            _logger.info("nds_sale_quote_report: %s actualizado", filename)
    Doc = env['product.document'].with_context(active_test=False)
    for slug, name in FICHAS.items():
        docs = Doc.search([('res_model', '=', 'product.template'), ('name', '=', name + '.pdf')])
        if docs:
            docs.write({'datas': _read('fichas/ficha-%s.pdf' % slug)})
            _logger.info("nds_sale_quote_report: %s actualizada (%d)", name, len(docs))
    env.flush_all()
    env['sale.pdf.form.field']._nds_assign_paths()
