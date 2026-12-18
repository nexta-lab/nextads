# -*- coding: utf-8 -*-
"""Pie del presupuesto: «¿Cómo se paga?» dice que el pago va según las condiciones del presupuesto,
que los precios no se negocian y que, si hace falta ajustar, se reducen servicios.

El registro del pie es noupdate: se sustituye aquí su PDF por el del módulo y se vuelven a asignar
las rutas de los campos automáticos.
"""
import base64
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools import file_open

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    document = env.ref('nds_sale_quote_report.quotation_document_nds_footer', raise_if_not_found=False)
    if not document:
        return
    with file_open('nds_sale_quote_report/static/quote_builder/nextads_pie.pdf', 'rb') as pdf:
        document.datas = base64.b64encode(pdf.read())
    _logger.info("nds_sale_quote_report: nextads_pie.pdf actualizado")
    env.flush_all()
    env['sale.pdf.form.field']._nds_assign_paths()
