# -*- coding: utf-8 -*-
"""Presentación más directa del presupuesto.

- Página 2 de la portada: «Lo esencial, primero» en lugar del índice, el equipo con su número
  y «Alcance y precio cerrados antes de empezar».
- Pie: próximos pasos más concretos, «Dudas habituales» (validez, pago y qué pasa al firmar),
  teléfono de la empresa y línea de cierre.

Los registros del encabezado y del pie son noupdate: se sustituye aquí su PDF por el del módulo.
Al cambiar el PDF, Odoo vuelve a leer sus campos; las rutas se asignan después.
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


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid, filename in DOCUMENTS.items():
        document = env.ref(xmlid, raise_if_not_found=False)
        if not document:
            continue
        with file_open('nds_sale_quote_report/static/quote_builder/' + filename, 'rb') as pdf:
            document.datas = base64.b64encode(pdf.read())
        _logger.info("nds_sale_quote_report: %s actualizado", filename)
    env.flush_all()
    env['sale.pdf.form.field']._nds_assign_paths()
