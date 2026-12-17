# -*- coding: utf-8 -*-
import re

from odoo import Command, api, fields, models

# Marcas internas de las descripciones que no se enseñan al cliente: «(horas)», «(hora)», «(h)»
NDS_INTERNAL_MARKS = re.compile(r'\s*\((?:horas?|h)\)', re.IGNORECASE)
NDS_MARK_THEN_DETAIL = re.compile(r'\s*\((?:horas?|h)\)\s*(?=-\s*\S)', re.IGNORECASE)

# Pedidos que no son presupuestos comerciales hechos a mano: tienda online,
# renovaciones y ampliaciones de suscripciones. A estos no se les añaden las páginas de marca.
NDS_SKIP_DEFAULT_DOCS_FIELDS = ('website_id', 'subscription_id', 'origin_order_id')

# Textos de «Vuestra propuesta» que la pestaña Propuesta trae ya escritos (de la plantilla,
# de los productos o de las líneas) para retocarlos sobre el propio presupuesto.
NDS_AUTO_TEXT_FIELDS = ('nds_punto_partida', 'nds_que_haremos', 'nds_incluye')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    nds_quote_date = fields.Date(
        string="Fecha del presupuesto (sin hora)",
        compute='_compute_nds_quote_date',
        help="Fecha del pedido sin la hora, para la portada del PDF de marca.",
    )

    # Textos de la portada y de la página «Vuestra propuesta» (pestaña Propuesta del presupuesto)
    nds_asunto = fields.Char(
        string="Asunto de la propuesta",
        help="Aparece en la portada, debajo del nombre del cliente.",
    )
    # Vienen escritos con el texto de la plantilla, de los productos o de las líneas. Mientras
    # nadie los toque, se actualizan al cambiar la plantilla o las líneas; en cuanto se retocan,
    # se respeta lo escrito. Solo en presupuestos (borrador o enviado).
    nds_punto_partida = fields.Text(
        string="Punto de partida",
        compute='_compute_nds_proposal_texts', store=True, readonly=False, copy=True,
        help="Qué se necesita en la empresa del cliente, en tercera persona y concreto para este trabajo: "
             "«En {empresa} se necesita…», «En {empresa} se busca…». Nunca «necesitáis» ni «vuestro». "
             "Cada salto de línea empieza un párrafo nuevo.",
    )
    nds_que_haremos = fields.Text(
        string="Qué vamos a hacer",
        compute='_compute_nds_proposal_texts', store=True, readonly=False, copy=True,
        help="Cómo lo vamos a resolver, en primera persona del plural: «Por eso, vamos a…». "
             "Al cliente se le nombra en tercera persona ({empresa}, su equipo), nunca «os» ni «vuestro». "
             "Cada salto de línea empieza un párrafo nuevo.",
    )
    nds_incluye = fields.Text(
        string="Qué incluye",
        compute='_compute_nds_proposal_texts', store=True, readonly=False, copy=True,
        help="Un elemento por línea. No hace falta poner guiones: la lista se dibuja sola.",
    )
    # Último texto automático de cada campo: si el campo sigue igual, es que nadie lo ha retocado
    nds_punto_partida_auto = fields.Text(compute='_compute_nds_proposal_texts', store=True, copy=True)
    nds_que_haremos_auto = fields.Text(compute='_compute_nds_proposal_texts', store=True, copy=True)
    nds_incluye_auto = fields.Text(compute='_compute_nds_proposal_texts', store=True, copy=True)
    nds_nota_importe = fields.Char(
        string="Nota bajo el importe",
        help="Por ejemplo, qué cubre el precio o lo que no está incluido. Nunca horas ni precio por hora.",
    )
    nds_arranque = fields.Char(
        string="Arranque",
        help="Cuándo podemos empezar, si ya lo sabemos. Ej.: semana del 12 de enero.",
    )
    nds_plazo = fields.Char(string="Plazo estimado")
    nds_ocultar_horas = fields.Boolean(
        string="Precio cerrado: sin horas al cliente",
        compute='_compute_nds_ocultar_horas', store=True, readonly=False, copy=True,
        help="Marcado: en las líneas de servicios por horas el cliente ve una unidad por el total, "
             "sin horas ni precio por hora; las horas siguen aquí como estimación interna. "
             "Desmarcado: las líneas salen como en el estándar de Odoo, con sus horas. "
             "Viene marcado o no según la plantilla.")

    @api.depends('sale_order_template_id')
    def _compute_nds_ocultar_horas(self):
        for order in self:
            if order.sale_order_template_id:
                order.nds_ocultar_horas = order.sale_order_template_id.nds_ocultar_horas
            else:
                order.nds_ocultar_horas = order.nds_ocultar_horas
    nds_proposal_missing = fields.Boolean(
        string="Falta «Qué vamos a hacer»", compute='_compute_nds_proposal_missing')

    @api.depends('sale_order_template_id', 'partner_id', 'order_line.product_id', 'order_line.name',
                 'order_line.display_type',
                 # Si cambian los textos de la plantilla o de los productos, los presupuestos abiertos
                 # que no se hayan retocado se ponen al día solos
                 'sale_order_template_id.nds_punto_partida', 'sale_order_template_id.nds_que_haremos',
                 'sale_order_template_id.nds_incluye',
                 'order_line.product_id.nds_proposal_situation', 'order_line.product_id.nds_proposal_text')
    def _compute_nds_proposal_texts(self):
        for order in self:
            editable = order.state in ('draft', 'sent')
            for name in NDS_AUTO_TEXT_FIELDS:
                auto_name = name + '_auto'
                current, previous = order[name], order[auto_name]
                if not editable:
                    order[name], order[auto_name] = current, previous
                    continue
                auto = order._nds_auto_text(name) or False
                # Vacío o igual al último automático = nadie lo ha retocado: se actualiza
                order[name] = auto if (not current or current == previous) else current
                order[auto_name] = auto

    @api.depends('nds_que_haremos', 'nds_que_haremos_auto', 'sale_order_template_id', 'order_line.product_id')
    def _compute_nds_proposal_missing(self):
        for order in self:
            order.nds_proposal_missing = order._nds_proposal_missing()

    @api.depends('date_order')
    def _compute_nds_quote_date(self):
        for order in self:
            order.nds_quote_date = (
                fields.Datetime.context_timestamp(order, order.date_order).date()
                if order.date_order else False
            )

    # ------------------------------------------------------------ página «Vuestra propuesta»
    # ------------------------------------------------------------ textos de presentación
    @api.model
    def _nds_clean_title(self, text):
        """Quita las marcas internas de la descripción, como «(horas)», al presentarla al cliente."""
        text = NDS_INTERNAL_MARKS.sub('', text or '')
        return ' '.join(text.split())

    def _nds_line_parts(self, line):
        """(título, [detalle]) de una línea: título sin repetir el producto y sin marcas internas."""
        pname = line.product_id.display_name or ''
        text = (line.name or '').strip()
        if pname and text.startswith(pname) and text[len(pname):].strip():
            text = text[len(pname):].strip()
        rows = []
        for row in text.split('\n'):
            # «Título (horas)- detalle» en una sola línea: el detalle pasa a su propia fila
            parts = NDS_MARK_THEN_DETAIL.split(row, maxsplit=1)
            rows.extend(part.strip() for part in parts)
        rows = [row for row in rows if row]
        if not rows:
            return self._nds_clean_title(pname), []
        # «(horas)» se quita también del detalle: hay líneas que agrupan varios servicios con su título
        return self._nds_clean_title(rows[0]), [NDS_INTERNAL_MARKS.sub('', row) for row in rows[1:]]

    def _nds_effective_text(self, field_name):
        """Texto de la propuesta: el del presupuesto o, si está vacío, el de su plantilla y sus productos."""
        self.ensure_one()
        if self[field_name]:
            return self[field_name]
        return self._nds_auto_text(field_name)

    # «S.L.», «S.L.U.», «SLU», «S.A.»… al final del nombre, con o sin puntos y con o sin coma delante
    _NDS_LEGAL_SUFFIX = re.compile(r'[\s,]+S\.?\s?[LA]\.?(?:\s?[UPL]\.?)?\s*$', re.IGNORECASE)

    def _nds_company_name(self):
        """Nombre de la empresa del cliente para {empresa}, sin «S.L.» y similares.
        Si el cliente es un particular, «la empresa»: los textos van en tercera persona
        («En {empresa} se necesita…»), nunca hablando de «vosotros»."""
        self.ensure_one()
        partner = self.partner_id.commercial_partner_id
        if not partner or not partner.is_company:
            return "la empresa"
        name = ' '.join((partner.name or '').split())
        name = self._NDS_LEGAL_SUFFIX.sub('', name).strip(' ,')
        return name or "la empresa"

    def _nds_auto_text(self, field_name):
        """Texto automático con {empresa} ya cambiado por el nombre del cliente."""
        self.ensure_one()
        text = self._nds_auto_text_raw(field_name)
        if text and '{empresa}' in text:
            text = text.replace('{empresa}', self._nds_company_name())
        return text

    def _nds_auto_text_raw(self, field_name):
        """Texto automático: el de la plantilla, el de los productos o el de las líneas."""
        self.ensure_one()
        template = self.sale_order_template_id
        if template and field_name in template._fields and template[field_name]:
            return template[field_name]
        if field_name == 'nds_punto_partida':
            # El del servicio principal: el primer producto del presupuesto que lo tenga
            for line in self.order_line.filtered(lambda l: not l.display_type and l.product_id):
                if line.product_id.product_tmpl_id.nds_proposal_situation:
                    return line.product_id.product_tmpl_id.nds_proposal_situation
            return ''
        if field_name == 'nds_que_haremos':
            texts = []
            for product in self.order_line.filtered(lambda l: not l.display_type).product_id.product_tmpl_id:
                if product.nds_proposal_text and product.nds_proposal_text not in texts:
                    texts.append(product.nds_proposal_text)
            if not texts:
                texts.append(self._nds_default_que_haremos())
            return '\n'.join(t for t in texts if t)
        if field_name == 'nds_incluye':
            titles = []
            for line in self.order_line.filtered(lambda l: not l.display_type and l.product_id):
                title = self._nds_line_parts(line)[0]
                if title and title not in titles:
                    titles.append(title)
            return '\n'.join(titles)
        return ''

    def _nds_paragraphs(self, field_name):
        """Párrafos del texto: cada línea no vacía es un párrafo."""
        self.ensure_one()
        text = self._nds_effective_text(field_name) or ''
        return [' '.join(line.split()) for line in text.splitlines() if line.strip()]

    def _nds_items(self):
        """Elementos de «Qué incluye», sin los guiones o viñetas que se hayan escrito a mano."""
        self.ensure_one()
        items = []
        for line in (self._nds_effective_text('nds_incluye') or '').splitlines():
            line = self._nds_clean_title(' '.join(line.split()).lstrip('—–-•*·').strip())
            if line:
                items.append(line)
        return items

    def _nds_has_proposal(self):
        """La página «Vuestra propuesta» va siempre que el presupuesto lleve la portada de marca:
        si no hay textos propios, se completa con los de la plantilla, los productos y las líneas."""
        self.ensure_one()
        has_header = any(doc.document_type == 'header' for doc in self.quotation_document_ids)
        return has_header and bool(
            self._nds_paragraphs('nds_punto_partida') or self._nds_paragraphs('nds_que_haremos')
            or self._nds_items())

    NDS_KEEP_WORDS = {
        'crm': 'CRM', 'seo': 'SEO', 'geo': 'GEO', 'sem': 'SEM', 'erp': 'ERP', 'sepa': 'SEPA',
        'ia': 'IA', 'tpv': 'TPV', 'api': 'API', 'b2b': 'B2B', 'b2c': 'B2C',
        'odoo': 'Odoo', 'wordpress': 'WordPress', 'google': 'Google', 'whatsapp': 'WhatsApp',
        'wifi': 'WiFi', 'vpn': 'VPN', 'eset': 'ESET',
    }

    @api.model
    def _nds_block_name(self, text):
        """Nombre de sección en minúsculas para ir dentro de una frase, respetando siglas y marcas."""
        words = []
        for word in NDS_SECTION_NUMBER.sub('', self._nds_clean_title(text)).split():
            core = word.strip('.,;:()«»"\'')
            keep = self.NDS_KEEP_WORDS.get(core.lower())
            if keep:
                words.append(word.replace(core, keep))
            elif word.isupper() or word[:1].isupper():
                words.append(word.lower())
            else:
                words.append(word)
        return ' '.join(words)

    def _nds_default_que_haremos(self):
        """Último recurso para que la propuesta nunca salga sin explicación: los bloques del
        presupuesto (secciones). El comercial ve un aviso para sustituirlo por un texto propio."""
        self.ensure_one()
        blocks = []
        for line in self.order_line.filtered(lambda l: l.display_type == 'line_section'):
            name = self._nds_block_name(line.name)
            if name and name not in blocks:
                blocks.append(name)
        if not blocks:
            return ''
        company = self._nds_company_name()
        if len(blocks) == 1:
            return ("Vamos a desarrollar un proyecto centrado en %s. En las páginas siguientes se "
                    "detalla qué vamos a hacer, y lo vamos a validar con el equipo de %s antes de "
                    "darlo por cerrado." % (blocks[0], company))
        listed = ', '.join(blocks[:-1]) + ' y ' + blocks[-1]
        return ("Vamos a desarrollar un proyecto organizado en %d bloques de trabajo: %s. En las "
                "páginas siguientes se detalla qué vamos a hacer en cada uno, y vamos a validarlo con "
                "el equipo de %s antes de dar por cerrada cada fase." % (len(blocks), listed, company))

    def _nds_proposal_missing(self):
        """Avisos para el comercial: textos de la propuesta que se están rellenando solos o faltan."""
        self.ensure_one()
        if self.nds_que_haremos and self.nds_que_haremos != self.nds_que_haremos_auto:
            return False  # escrito o retocado a mano
        template = self.sale_order_template_id
        if template and template.nds_que_haremos:
            return False
        products = self.order_line.filtered(lambda l: not l.display_type).product_id.product_tmpl_id
        return not any(products.mapped('nds_proposal_text'))

    def _nds_terms_html(self, pdf=False):
        """Condiciones con los títulos de cláusula marcados (p.nds-terms-h) para el PDF y el portal."""
        self.ensure_one()
        from markupsafe import Markup
        html = str(self.note or '')
        html = re.sub(r'<p[^>]*>\s*(?:<br\s*/?>\s*)*</p>', '', html)  # párrafos vacíos: huecos al paginar
        html = NDS_TERMS_P.sub(nds_mark_heading, html)
        if pdf:
            # wkhtmltopdf se come el espacio de antes de una negrita o un subrayado dentro de una frase
            # («parte deNextaDS»): en el PDF esas frases van en texto seguido
            html = NDS_TERMS_P.sub(nds_plain_sentence, html)
        return Markup(html)

    def _nds_note_groups(self):
        """Condiciones en bloques (título de cláusula + su texto) para que no se separen al paginar."""
        self.ensure_one()
        from markupsafe import Markup
        parts = re.split(r'(?=<p[^>]*nds-terms-h)', str(self._nds_terms_html(pdf=True)))
        return [Markup(part) for part in parts if part.strip()]

    def _nds_portal_branded(self):
        """El enlace del presupuesto se muestra con el diseño de marca si lleva la portada de NextaDS."""
        self.ensure_one()
        header = self.env.ref('nds_sale_quote_report.quotation_document_nds_header', raise_if_not_found=False)
        return bool(header) and header in self.sudo().quotation_document_ids

    @api.model
    def _nds_default_quote_documents(self):
        """Encabezado y pie de marca de NextaDS, si siguen existiendo y están activos."""
        documents = self.env['quotation.document']
        for xmlid in ('nds_sale_quote_report.quotation_document_nds_header',
                      'nds_sale_quote_report.quotation_document_nds_footer'):
            document = self.env.ref(xmlid, raise_if_not_found=False)
            if document and document.active:
                documents |= document
        return documents

    @staticmethod
    def _nds_has_documents(value):
        """True si los valores de quotation_document_ids traen algún documento."""
        if not value:
            return False
        for command in value:
            if isinstance(command, int):
                return True
            if isinstance(command, (list, tuple)):
                if command[0] == Command.SET and command[2]:
                    return True
                if command[0] in (Command.LINK, Command.CREATE):
                    return True
        return False

    @api.model_create_multi
    def create(self, vals_list):
        """Los presupuestos nuevos llevan marcadas por defecto las páginas de marca."""
        documents = self._nds_default_quote_documents()
        if documents and not self.env.context.get('nds_skip_default_quote_documents'):
            for vals in vals_list:
                if self._nds_has_documents(vals.get('quotation_document_ids')):
                    continue
                if any(vals.get(field_name) for field_name in NDS_SKIP_DEFAULT_DOCS_FIELDS):
                    continue
                company_id = vals.get('company_id') or self.env.company.id
                allowed = documents.filtered(
                    lambda doc: not doc.company_id or doc.company_id.id == company_id
                )
                if allowed:
                    vals['quotation_document_ids'] = [Command.set(allowed.ids)]
        return super().create(vals_list)


# «Qué es: …», «Para qué sirve: …», «Incluye: …»: etiqueta corta seguida de dos puntos
NDS_FACT = re.compile(r'^\s*([A-ZÁÉÍÓÚÑ¿][^:\n]{1,38}?)\s*:\s+(\S.*)$')
NDS_TERMS_P = re.compile(r'<p(\s[^>]*)?>(.*?)</p>', re.S)
NDS_TAG = re.compile(r'<[^>]+>')
NDS_BOLD = re.compile(r'<(strong|b)(?:\s[^>]*)?>(.*?)</\1>', re.S)


def nds_capitalize(text):
    """Primera letra en mayúscula: los textos van solos en su columna."""
    text = (text or '').strip()
    return text[:1].upper() + text[1:]



def nds_plain_sentence(match):
    """Quita negritas, subrayados y cursivas de un párrafo de condiciones que no es título."""
    attrs = match.group(1) or ''
    if 'nds-terms-h' in attrs:
        return match.group(0)
    inner = re.sub(r'</?(?:strong|b|u|em|i)(?:\s[^>]*)?>', '', match.group(2))
    return '<p%s>%s</p>' % (attrs, inner)


def nds_mark_heading(match):
    """Marca el párrafo de condiciones que es solo un título en negrita; la negrita dentro de una frase sigue en línea."""
    attrs, inner = match.group(1) or '', match.group(2)
    plain = ' '.join(NDS_TAG.sub(' ', inner).split())
    bold = ' '.join(NDS_TAG.sub(' ', ' '.join(m.group(2) for m in NDS_BOLD.finditer(inner))).split())
    if not plain or plain != bold:
        return match.group(0)
    if 'class=' in attrs:
        attrs = re.sub(r'class="([^"]*)"', r'class="\1 nds-terms-h"', attrs, count=1)
    else:
        attrs += ' class="nds-terms-h"'
    return '<p%s>%s</p>' % (attrs, inner)


NDS_SECTION_NUMBER = re.compile(r'^\s*\d+\s*[\.\)\-–]\s*')
NDS_PERIODS = {
    'day': ("día", "días", "Diario"),
    'week': ("semana", "semanas", "Semanal"),
    'month': ("mes", "meses", "Mensual"),
    'year': ("año", "años", "Anual"),
}


class SaleOrderChapters(models.Model):
    """Presentación por capítulos del apartado de servicios (PDF y portal)."""
    _inherit = 'sale.order'

    def _nds_chapters_mode(self):
        """Capítulos para presupuestos normales; los pedidos con anticipos o combos
        siguen con la tabla estándar de Odoo."""
        self.ensure_one()
        lines = self._get_order_lines_to_report()
        if not lines.filtered(lambda l: not l.display_type):
            return False
        for line in lines:
            if line.is_downpayment or getattr(line, 'combo_item_id', False) \
                    or getattr(line, 'product_type', False) == 'combo':
                return False
        return True

    # ------------------------------------------------------------------ periodos
    def _nds_period(self):
        """(«al año», «Anual», «cada año») del plan de recurrencia; «cada 3 meses» si el periodo es mayor."""
        self.ensure_one()
        plan = 'plan_id' in self and self.plan_id
        if not plan:
            return False, False, False
        unit = NDS_PERIODS.get(plan.billing_period_unit)
        if not unit:
            return False, False, False
        value = plan.billing_period_value or 1
        if value == 1:
            return "al %s" % unit[0], unit[2], "cada %s" % unit[0]
        every = "cada %s %s" % (value, unit[1])
        return every, every[:1].upper() + every[1:], every

    # ------------------------------------------------------------------ líneas
    @api.model
    def _nds_split_facts(self, rows):
        """Separa el detalle en párrafos sueltos y pares (etiqueta, texto)."""
        intro, facts = [], []
        for row in rows:
            match = NDS_FACT.match(row)
            if match:
                facts.append((match.group(1).strip(), nds_capitalize(match.group(2))))
            elif facts:
                # una línea sin etiqueta tras una etiqueta continúa ese mismo punto
                label, text = facts[-1]
                facts[-1] = (label, "%s %s" % (text, row.strip()))
            else:
                intro.append(row.strip())
        return intro, facts

    def _nds_note_parts(self, line):
        text = ' '.join((line.name or '').split())
        match = NDS_FACT.match(text)
        if match:
            return {'label': match.group(1).strip(), 'text': nds_capitalize(match.group(2))}
        return {'label': False, 'text': text}

    def _nds_line_item(self, line):
        title, rows = self._nds_line_parts(line)
        intro, facts = self._nds_split_facts(rows)
        recurring = bool(getattr(line, 'recurring_invoice', False)) and bool(self._nds_period()[0])
        hide = line._nds_hide_hours()
        qty = line.product_uom_qty
        uom = line.product_uom
        unit_like = not uom or uom == self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        show_qty = not hide and (qty != 1 or not unit_like)
        return {
            'kind': 'line',
            'line': line,
            'title': title,
            'intro': intro,
            'facts': facts,
            'amount': line.price_subtotal,
            'recurring': recurring,
            'show_qty': show_qty,
            'qty': qty,
            'qty_int': float(qty).is_integer(),
            # en una línea recurrente la unidad suele ser el periodo («mes»): ya lo dice la etiqueta «al año»
            'uom': False if (unit_like or recurring) else uom.name,
            'unit_price': line.price_unit,
            'discount': line.discount,
        }

    def _nds_chapters(self):
        """Capítulos del presupuesto: secciones con sus líneas y subtotal, y notas generales.

        Las notas que van detrás de la última línea con producto son generales (forma de pago,
        qué no incluye…) y salen al final en «A tener en cuenta»."""
        self.ensure_one()
        lines = self._get_order_lines_to_report()
        product_idx = [i for i, l in enumerate(lines) if not l.display_type]
        last_product = product_idx[-1] if product_idx else -1
        chapters, general, current = [], [], None
        for i, line in enumerate(lines):
            if line.display_type == 'line_section':
                current = {'title': NDS_SECTION_NUMBER.sub('', line.name or '').strip(),
                           'items': [], 'subtotal': 0.0, 'recurring': 0.0}
                chapters.append(current)
                continue
            if line.display_type == 'line_note':
                note = self._nds_note_parts(line)
                if i > last_product:
                    general.append(note)
                else:
                    if current is None:
                        current = {'title': False, 'items': [], 'subtotal': 0.0, 'recurring': 0.0}
                        chapters.append(current)
                    current['items'].append(dict(note, kind='note'))
                continue
            if current is None:
                current = {'title': False, 'items': [], 'subtotal': 0.0, 'recurring': 0.0}
                chapters.append(current)
            item = self._nds_line_item(line)
            current['items'].append(item)
            current['subtotal'] += item['amount']
            if item['recurring']:
                current['recurring'] += item['amount']
        chapters = [c for c in chapters if any(it['kind'] == 'line' for it in c['items'])]
        for number, chapter in enumerate(chapters, start=1):
            chapter['number'] = "%02d" % number
            if not chapter['title']:
                chapter['title'] = "Servicios" if len(chapters) == 1 else "Otros conceptos"
        recurring = sum(c['recurring'] for c in chapters)
        return {
            'chapters': chapters,
            'notes': general,
            'recurring': recurring,
            'one_time': self.amount_untaxed - recurring,
            'period': self._nds_period(),
        }
