# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Los textos automáticos de «Vuestra propuesta» pasan a tercera persona («En {empresa} se
    necesita…», «vamos a…»): se recalculan en los presupuestos abiertos que no se han retocado."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    orders = env['sale.order'].search([('state', 'in', ('draft', 'sent'))])
    orders._compute_nds_proposal_texts()
