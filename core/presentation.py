"""enterprise-grade PPT generateengine()

Design: 
  - Content'card', white card + , 
  - Chinese(Microsoft YaHei), 
  - (leftitems, , )
  - Subject:  + white card + Subject

support: 
  - 6 Subject
  - : Content///page/
  - Chart: ///page
  - Table(SubjectHeader + row)
  - Image()
  - Speaker notes
  - switch
  - template(.potx/.pptx)
"""

import json
import os
from typing import Optional

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.oxml.ns import qn
from lxml import etree


class PresentationBuilder:
    """demo()"""

    THEMES = {
        "default": {
            "name": "AstraMind",
            "primary": RGBColor(0x1E, 0x27, 0x61),
            "accent": RGBColor(0x4F, 0x6E, 0xF7),
            "white": RGBColor(0xFF, 0xFF, 0xFF),
            "dark": RGBColor(0x2C, 0x3E, 0x50),
            "gray": RGBColor(0x7F, 0x8C, 0x9B),
            "bg_light": RGBColor(0xF5, 0xF6, 0xFA),
            "bg_dark": RGBColor(0x1E, 0x27, 0x61),
            "bg_card": RGBColor(0xFF, 0xFF, 0xFF),
            "card_border": RGBColor(0xE8, 0xEC, 0xF1),
            "chart_colors": [
                RGBColor(0x4F, 0x6E, 0xF7),
                RGBColor(0xE7, 0x4C, 0x3C),
                RGBColor(0x27, 0xAE, 0x60),
                RGBColor(0xF3, 0x9C, 0x12),
                RGBColor(0x9B, 0x59, 0xB6),
                RGBColor(0x1A, 0xBC, 0x9C),
            ],
        },
        "modern": {
            "name": "",
            "primary": RGBColor(0x2C, 0x3E, 0x50),
            "accent": RGBColor(0xE7, 0x4C, 0x3C),
            "white": RGBColor(0xFF, 0xFF, 0xFF),
            "dark": RGBColor(0x2C, 0x3E, 0x50),
            "gray": RGBColor(0x95, 0xA5, 0xA6),
            "bg_light": RGBColor(0xEC, 0xF0, 0xF1),
            "bg_dark": RGBColor(0x2C, 0x3E, 0x50),
            "bg_card": RGBColor(0xFF, 0xFF, 0xFF),
            "card_border": RGBColor(0xE8, 0xEC, 0xF1),
            "chart_colors": [
                RGBColor(0xE7, 0x4C, 0x3C),
                RGBColor(0x34, 0x98, 0xDB),
                RGBColor(0x2E, 0xCC, 0x71),
                RGBColor(0xF3, 0x9C, 0x12),
                RGBColor(0x9B, 0x59, 0xB6),
                RGBColor(0x1A, 0xBC, 0x9C),
            ],
        },
        "minimal": {
            "name": "",
            "primary": RGBColor(0x33, 0x33, 0x33),
            "accent": RGBColor(0x00, 0x96, 0x88),
            "white": RGBColor(0xFF, 0xFF, 0xFF),
            "dark": RGBColor(0x33, 0x33, 0x33),
            "gray": RGBColor(0x99, 0x99, 0x99),
            "bg_light": RGBColor(0xFA, 0xFA, 0xFA),
            "bg_dark": RGBColor(0x33, 0x33, 0x33),
            "bg_card": RGBColor(0xFF, 0xFF, 0xFF),
            "card_border": RGBColor(0xE8, 0xE8, 0xE8),
            "chart_colors": [
                RGBColor(0x00, 0x96, 0x88),
                RGBColor(0xFF, 0x57, 0x22),
                RGBColor(0x03, 0xA9, 0xF4),
                RGBColor(0x8B, 0xC3, 0x4A),
                RGBColor(0xFF, 0x98, 0x00),
                RGBColor(0xE9, 0x1E, 0x63),
            ],
        },
        "dark": {
            "name": "",
            "primary": RGBColor(0x1A, 0x1A, 0x2E),
            "accent": RGBColor(0x00, 0xD2, 0xFF),
            "white": RGBColor(0xFF, 0xFF, 0xFF),
            "dark": RGBColor(0xE0, 0xE0, 0xE0),
            "gray": RGBColor(0x88, 0x88, 0x88),
            "bg_light": RGBColor(0x2D, 0x2D, 0x44),
            "bg_dark": RGBColor(0x1A, 0x1A, 0x2E),
            "bg_card": RGBColor(0x2D, 0x2D, 0x44),
            "card_border": RGBColor(0x3D, 0x3D, 0x5C),
            "chart_colors": [
                RGBColor(0x00, 0xD2, 0xFF),
                RGBColor(0xFF, 0x6B, 0x6B),
                RGBColor(0xFF, 0xD9, 0x3D),
                RGBColor(0x6B, 0xCB, 0x77),
                RGBColor(0xC5, 0x6C, 0xF0),
                RGBColor(0xFF, 0x8E, 0x53),
            ],
        },
        "nature": {
            "name": "",
            "primary": RGBColor(0x27, 0xAE, 0x60),
            "accent": RGBColor(0x2E, 0xCC, 0x71),
            "white": RGBColor(0xFF, 0xFF, 0xFF),
            "dark": RGBColor(0x2C, 0x3E, 0x50),
            "gray": RGBColor(0x7F, 0x8C, 0x9D),
            "bg_light": RGBColor(0xE8, 0xF8, 0xF5),
            "bg_dark": RGBColor(0x27, 0xAE, 0x60),
            "bg_card": RGBColor(0xFF, 0xFF, 0xFF),
            "card_border": RGBColor(0xD5, 0xF0, 0xE5),
            "chart_colors": [
                RGBColor(0x27, 0xAE, 0x60),
                RGBColor(0x2E, 0xCC, 0x71),
                RGBColor(0x1A, 0xBC, 0x9C),
                RGBColor(0x16, 0xA0, 0x85),
                RGBColor(0x34, 0x98, 0xDB),
                RGBColor(0xE6, 0x7E, 0x22),
            ],
        },
        "warm": {
            "name": "",
            "primary": RGBColor(0x8B, 0x45, 0x13),
            "accent": RGBColor(0xE6, 0x7E, 0x22),
            "white": RGBColor(0xFF, 0xFF, 0xFF),
            "dark": RGBColor(0x5D, 0x40, 0x37),
            "gray": RGBColor(0xAE, 0x99, 0x8C),
            "bg_light": RGBColor(0xFD, 0xF2, 0xE9),
            "bg_dark": RGBColor(0x8B, 0x45, 0x13),
            "bg_card": RGBColor(0xFF, 0xFF, 0xFF),
            "card_border": RGBColor(0xF5, 0xE6, 0xD5),
            "chart_colors": [
                RGBColor(0xE6, 0x7E, 0x22),
                RGBColor(0xD3, 0x54, 0x00),
                RGBColor(0xF1, 0xC4, 0x0F),
                RGBColor(0x16, 0xA0, 0x85),
                RGBColor(0x8E, 0x44, 0xAD),
                RGBColor(0xC0, 0x39, 0x2B),
            ],
        },
    }

    # switch OXML 
    TRANSITION_TAGS = {
        "fade": "p:fade",
        "push": "p:push",
        "wipe": "p:wipe",
        "split": "p:split",
        "uncover": "p:uncover",
        "cover": "p:cover",
        "zoom": "p:zoom",
    }

    CHART_TYPES = {
        "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "bar": XL_CHART_TYPE.BAR_CLUSTERED,
        "line": XL_CHART_TYPE.LINE,
        "pie": XL_CHART_TYPE.PIE,
        "area": XL_CHART_TYPE.AREA,
    }

    # ────────  ────────

    def __init__(self, template_path: str = "", theme: str = "default"):
        if template_path and os.path.isfile(template_path):
            self.prs = Presentation(template_path)
        else:
            self.prs = Presentation()
            self.prs.slide_width = Inches(13.333)
            self.prs.slide_height = Inches(7.5)

        self.theme = self.THEMES.get(theme, self.THEMES["default"])
        self._slide_index = 0

    # ────────  API ────────

    def add_cover(self, title: str, subtitle: str = ""):
        """pagepage( + )"""
        t = self.theme
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self._set_bg(slide, t["bg_dark"])

        sw = self.prs.slide_width
        sh = self.prs.slide_height

        # top accent bar
        self._add_rect(slide, Inches(0), Inches(0), sw, Inches(0.06), t["accent"])
        # bottomitems
        self._add_rect(slide, Inches(0), sh - Inches(0.06), sw, Inches(0.06), t["accent"])

        # left
        self._add_rect(slide, Inches(1.2), Inches(2.5), Inches(0.04), Inches(2.5), t["accent"])

        # Title
        tb = slide.shapes.add_textbox(Inches(1.8), Inches(2.2),
                                      Inches(10), Inches(1.8))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        self._set_paragraph_font(p, Pt(42), t["white"], bold=True)
        p.alignment = PP_ALIGN.LEFT

        # subtitle
        if subtitle:
            tb = slide.shapes.add_textbox(Inches(1.8), Inches(4.2),
                                          Inches(10), Inches(0.8))
            tf = tb.text_frame
            p = tf.paragraphs[0]
            p.text = subtitle
            self._set_paragraph_font(p, Pt(18), t["gray"])
            p.alignment = PP_ALIGN.LEFT

        # 
        self._add_rect(slide, sw - Inches(2.0), sh - Inches(2.0),
                       Inches(1.0), Inches(1.0), t["accent"])
        # 
        self._add_rect(slide, sw - Inches(1.4), sh - Inches(1.4),
                       Inches(0.6), Inches(0.6),
                       RGBColor(0xFF, 0xFF, 0xFF))

        self._slide_index += 1

    def add_slide(self, data: dict):
        """ layout """
        layout = data.get("layout", "content")
        data.setdefault("transition", None)
        data.setdefault("notes", "")

        if data.get("bullet") and layout == "content":
            layout = "bullet"

        if layout == "section":
            self._add_section(data)
        elif layout in ("image_right", "image_left"):
            self._add_image(data, layout == "image_left")
        elif layout == "two_column":
            self._add_two_column(data)
        elif layout in ("chart", "chart_only"):
            self._add_chart(data)
        elif layout in ("table", "table_only"):
            self._add_table(data)
        elif layout == "bullet":
            self._add_bullet(data)
        else:
            self._add_content(data)

        self._slide_index += 1

    def save(self, path: str):
        """Save pptx File"""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.prs.save(path)

    @property
    def slide_count(self) -> int:
        return len(self.prs.slides)

    # ──────── page ────────

    def _add_content(self, data: dict):
        """Contentpage: leftitems + Title + card body"""
        t = self.theme
        slide = self._create_slide(t["bg_light"])

        title = data.get("title", f"No.{self._slide_index + 1}page")
        content = data.get("content", "")

        # leftitems
        self._add_rect(slide, Inches(0), Inches(0),
                       Inches(0.06), self.prs.slide_height, t["accent"])

        # Title
        self._add_slide_title(slide, title)

        # white card
        card = self._add_card(slide, Inches(0.5), Inches(1.5),
                              Inches(12.333), Inches(5.6))

        # card body
        tb = slide.shapes.add_textbox(Inches(1.0), Inches(1.8),
                                      Inches(11.333), Inches(5.0))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.2)
        tf.margin_right = Inches(0.2)
        tf.margin_top = Inches(0.1)

        lines = content.split("\n") if content else []
        for li, line in enumerate(lines):
            p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
            line = line.strip()
            if not line:
                continue
            if line.startswith("## "):
                p.text = line[3:]
                self._set_paragraph_font(p, Pt(20), t["accent"], bold=True)
                p.space_before = Pt(14)
                p.space_after = Pt(6)
            else:
                p.text = line
                self._set_paragraph_font(p, Pt(15), t["dark"])
                p.space_after = Pt(5)
                p.line_spacing = Pt(24)

        self._add_notes(slide, data.get("notes", ""))
        self._apply_transition(slide, data.get("transition", ""))

    def _add_bullet(self, data: dict):
        """page: carditemslist"""
        t = self.theme
        slide = self._create_slide(t["bg_light"])

        title = data.get("title", f"No.{self._slide_index + 1}page")
        content = data.get("content", "")

        # leftitems
        self._add_rect(slide, Inches(0), Inches(0),
                       Inches(0.06), self.prs.slide_height, t["accent"])

        self._add_slide_title(slide, title)

        card = self._add_card(slide, Inches(0.5), Inches(1.5),
                              Inches(12.333), Inches(5.6))

        tb = slide.shapes.add_textbox(Inches(1.0), Inches(1.8),
                                      Inches(11.333), Inches(5.0))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.2)

        lines = content.split("\n") if content else []
        for li, line in enumerate(lines):
            p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
            line = line.strip()
            if not line:
                continue
            p.text = line
            self._set_paragraph_font(p, Pt(17), t["dark"])
            p.space_after = Pt(8)
            p.level = 0

        self._add_notes(slide, data.get("notes", ""))
        self._apply_transition(slide, data.get("transition", ""))

    def _add_two_column(self, data: dict):
        """: slidescard"""
        t = self.theme
        slide = self._create_slide(t["bg_light"])

        title = data.get("title", "")
        content = data.get("content", "")
        cols = content.split("\n---\n") if content else ["", ""]
        left_content = cols[0] if len(cols) > 0 else ""
        right_content = cols[1] if len(cols) > 1 else ""

        self._add_slide_title(slide, title)

        # card
        self._add_card(slide, Inches(0.5), Inches(1.5),
                       Inches(5.9), Inches(5.6))
        self._add_column_text(slide, Inches(0.8), Inches(1.7),
                              Inches(5.3), left_content, t)

        # card
        self._add_card(slide, Inches(6.9), Inches(1.5),
                       Inches(5.9), Inches(5.6))
        self._add_column_text(slide, Inches(7.2), Inches(1.7),
                              Inches(5.3), right_content, t)

        self._add_notes(slide, data.get("notes", ""))
        self._apply_transition(slide, data.get("transition", ""))

    def _add_image(self, data: dict, image_on_left: bool = False):
        """: card + Image"""
        t = self.theme
        slide = self._create_slide(t["bg_light"])

        title = data.get("title", "")
        content = data.get("content", "")
        image_path = data.get("image", "")

        self._add_slide_title(slide, title)

        card = self._add_card(slide, Inches(0.5), Inches(1.5),
                              Inches(12.333), Inches(5.6))

        has_image = image_path and os.path.isfile(image_path)

        if has_image:
            text_left = Inches(1.0) if not image_on_left else Inches(7.2)
            text_width = Inches(5.5)
            img_left = Inches(7.2) if not image_on_left else Inches(1.0)

            try:
                slide.shapes.add_picture(image_path, img_left, Inches(2.0),
                                         width=Inches(5.0))
            except Exception:
                # ImageLoad failed, 
                text_left = Inches(1.0)
                text_width = Inches(11.333)
        else:
            text_left = Inches(1.0)
            text_width = Inches(11.333)

        # 
        tb = slide.shapes.add_textbox(text_left, Inches(1.8),
                                      text_width, Inches(5.0))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_right = Inches(0.2)

        lines = content.split("\n") if content else []
        for li, line in enumerate(lines):
            p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
            line = line.strip()
            if not line:
                continue
            p.text = line
            self._set_paragraph_font(p, Pt(16), t["dark"])
            p.space_after = Pt(5)
            p.line_spacing = Pt(26)

        self._add_notes(slide, data.get("notes", ""))
        self._apply_transition(slide, data.get("transition", ""))

    def _add_chart(self, data: dict):
        """Chartpage: cardChart"""
        t = self.theme
        slide = self._create_slide(t["bg_light"])

        title = data.get("title", "")
        cd = data.get("chart", {})

        if title:
            self._add_slide_title(slide, title)

        chart_type_name = cd.get("type", "column")
        chart_title = cd.get("title", "")
        categories = cd.get("categories", [])
        series_list = cd.get("series", [])

        # Chartincard
        chart_top = Inches(1.5) if title else Inches(0.5)
        chart_height = Inches(5.6) if title else Inches(6.5)
        self._add_card(slide, Inches(0.5), chart_top,
                       Inches(12.333), chart_height)

        if categories and series_list:
            from pptx.chart.data import CategoryChartData

            xl_type = self.CHART_TYPES.get(chart_type_name, XL_CHART_TYPE.COLUMN_CLUSTERED)

            cdata = CategoryChartData()
            cdata.categories = categories
            for s in series_list:
                cdata.add_series(s.get("name", ""), s.get("values", []))

            chart_frame = slide.shapes.add_chart(
                xl_type,
                Inches(0.8), chart_top + Inches(0.3),
                Inches(11.733), chart_height - Inches(0.6),
                cdata,
            )
            chart = chart_frame.chart
            chart.has_legend = len(series_list) > 1
            if chart.has_legend:
                chart.legend.position = XL_LEGEND_POSITION.BOTTOM
                chart.legend.include_in_layout = False

            for i, s in enumerate(chart.series):
                if i < len(t["chart_colors"]):
                    s.format.fill.solid()
                    s.format.fill.fore_color.rgb = t["chart_colors"][i]

            if chart_title:
                chart.has_title = True
                chart.chart_title.text_frame.paragraphs[0].text = chart_title
            else:
                chart.has_title = False

        self._add_notes(slide, data.get("notes", ""))
        self._apply_transition(slide, data.get("transition", ""))

    def _add_table(self, data: dict):
        """Tablepage: cardTable, Header/row"""
        t = self.theme
        slide = self._create_slide(t["bg_light"])

        title = data.get("title", "")
        td = data.get("table", {})
        headers = td.get("headers", [])
        rows = td.get("rows", [])

        if title:
            self._add_slide_title(slide, title)

        if headers and rows:
            num_rows = len(rows) + 1
            num_cols = len(headers)

            table_top = Inches(1.5) if title else Inches(0.5)

            # card(Tableaboveempty)
            card = self._add_card(slide, Inches(0.5), table_top,
                                  Inches(12.333), Inches(5.8))

            # Table - incard
            table_shape = slide.shapes.add_table(
                num_rows, num_cols,
                Inches(0.8), table_top + Inches(0.2),
                Inches(11.733), min(Inches(5.5), Inches(0.5 * num_rows)),
            )
            table = table_shape.table

            # Header
            for ci in range(num_cols):
                cell = table.cell(0, ci)
                cell.text = str(headers[ci]) if ci < len(headers) else ""
                self._set_cell_bg(cell, t["primary"])
                for p in cell.text_frame.paragraphs:
                    self._set_paragraph_font(p, Pt(14), t["white"], bold=True)
                    p.alignment = PP_ALIGN.CENTER
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE

            # Data rows
            for ri, row in enumerate(rows):
                for ci, val in enumerate(row):
                    cell = table.cell(ri + 1, ci)
                    cell.text = str(val)
                    if ri % 2 == 0:
                        self._set_cell_bg(cell, RGBColor(0xF8, 0xF9, 0xFB))
                    for p in cell.text_frame.paragraphs:
                        self._set_paragraph_font(p, Pt(13), t["dark"])
                        p.alignment = PP_ALIGN.CENTER
                    cell.vertical_anchor = MSO_ANCHOR.MIDDLE

        self._add_notes(slide, data.get("notes", ""))
        self._apply_transition(slide, data.get("transition", ""))

    def _add_section(self, data: dict):
        """page:  +  + """
        t = self.theme
        slide = self._create_slide(t["bg_dark"])

        sw = self.prs.slide_width

        # top accent bar
        self._add_rect(slide, Inches(0), Inches(0), sw, Inches(0.04), t["accent"])

        # left(or)
        section_num = data.get("section_num", "")
        if section_num:
            tb = slide.shapes.add_textbox(Inches(1.5), Inches(1.5),
                                          Inches(3), Inches(1.5))
            p = tb.text_frame.paragraphs[0]
            p.text = section_num
            self._set_paragraph_font(p, Pt(60), t["accent"], bold=True)
            p.alignment = PP_ALIGN.LEFT

        # Title
        tb = slide.shapes.add_textbox(Inches(1.5), Inches(3.0),
                                      Inches(10.333), Inches(2.0))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = data.get("title", "")
        self._set_paragraph_font(p, Pt(40), t["white"], bold=True)
        p.alignment = PP_ALIGN.LEFT

        # 
        self._add_rect(slide, Inches(1.5), Inches(5.3),
                       Inches(3), Inches(0.04), t["accent"])

        # 
        self._add_rect(slide, sw - Inches(1.5), Inches(5.8),
                       Inches(0.8), Inches(0.8), t["accent"])

        self._apply_transition(slide, data.get("transition", ""))

    # ──────── Tools ────────

    def _create_slide(self, bg_color):
        """emptySlidesSettings"""
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self._set_bg(slide, bg_color)
        return slide

    def _set_bg(self, slide, color: RGBColor):
        """SettingsSlides"""
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    def _add_textbox(self, slide, left, top, width, height):
        """text"""
        return slide.shapes.add_textbox(left, top, width, height)

    def _add_rect(self, slide, left, top, width, height, color: RGBColor):
        """(/)"""
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
        shape.fill.solid()
        shape.fill.fore_color.rgb = color
        shape.line.fill.background()
        return shape

    def _add_card(self, slide, left, top, width, height):
        """white card()"""
        t = self.theme
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                       left, top, width, height)
        shape.fill.solid()
        shape.fill.fore_color.rgb = t["bg_card"]
        shape.line.color.rgb = t["card_border"]
        shape.line.width = Pt(0.5)
        self._add_shadow(shape)
        return shape

    def _add_shadow(self, shape):
        """and(OXML)"""
        spPr = shape._element.spPr
        for child in list(spPr):
            if child.tag == qn('a:effectLst'):
                spPr.remove(child)

        effectLst = etree.SubElement(spPr, qn('a:effectLst'))
        outerShdw = etree.SubElement(effectLst, qn('a:outerShdw'))
        outerShdw.set('blurRad', '38100')
        outerShdw.set('dist', '12700')
        outerShdw.set('dir', '2700000')
        outerShdw.set('algn', 'tl')
        outerShdw.set('rotWithShape', '0')

        srgbClr = etree.SubElement(outerShdw, qn('a:srgbClr'))
        srgbClr.set('val', '000000')
        alpha = etree.SubElement(srgbClr, qn('a:alpha'))
        alpha.set('val', '12000')

    def _add_slide_title(self, slide, title: str):
        """stylepageTitle"""
        t = self.theme
        tb = slide.shapes.add_textbox(Inches(0.8), Inches(0.35),
                                      Inches(11.733), Inches(0.9))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        self._set_paragraph_font(p, Pt(28), t["primary"], bold=True)

    def _add_column_text(self, slide, left, top, width, content, theme):
        """incardtext"""
        tb = slide.shapes.add_textbox(left, top, width, Inches(5.0))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.1)
        tf.margin_right = Inches(0.1)

        lines = content.split("\n") if content else []
        for li, line in enumerate(lines):
            p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
            line = line.strip()
            if not line:
                continue
            if line.startswith("## "):
                p.text = line[3:]
                self._set_paragraph_font(p, Pt(17), theme["accent"], bold=True)
                p.space_before = Pt(10)
            else:
                p.text = line
                self._set_paragraph_font(p, Pt(14), theme["dark"])
                p.space_after = Pt(4)
                p.line_spacing = Pt(22)

    def _add_notes(self, slide, notes: str):
        """Speaker notes"""
        if not notes:
            return
        try:
            notes_slide = slide.notes_slide
            notes_slide.notes_text_frame.text = notes
        except Exception:
            pass

    def _apply_transition(self, slide, name: str):
        """Slidesswitch(OXML)"""
        if not name:
            return
        tag = self.TRANSITION_TAGS.get(name.lower())
        if not tag:
            return

        sld = slide._element
        trans_elem = sld.find(qn('p:transition'))
        if trans_elem is None:
            trans_elem = etree.SubElement(sld, qn('p:transition'))

        child_tag = qn(tag)
        existing = trans_elem.find(child_tag)
        if existing is None:
            etree.SubElement(trans_elem, child_tag)

        trans_elem.set('dur', '500')

    def _set_cell_bg(self, cell, color: RGBColor):
        """SettingsTable"""
        tcPr = cell._tc.get_or_add_tcPr()
        for child in list(tcPr):
            if child.tag == qn('a:solidFill'):
                tcPr.remove(child)
        solidFill = etree.SubElement(tcPr, qn('a:solidFill'))
        srgbClr = etree.SubElement(solidFill, qn('a:srgbClr'))
        srgbClr.set('val', str(color))

    def _set_paragraph_font(self, paragraph, size=None, color=None,
                            bold=None, name="Microsoft YaHei"):
        """Settings(includingfallback)"""
        run = paragraph.runs[0] if paragraph.runs else paragraph.add_run()
        if bold is not None:
            run.font.bold = bold
        if size:
            run.font.size = size
        if color:
            run.font.color.rgb = color
        if name:
            run.font.name = name
            # Settings
            rPr = run._r.get_or_add_rPr()
            for child in list(rPr):
                if child.tag == qn('a:ea'):
                    rPr.remove(child)
            ea = etree.SubElement(rPr, qn('a:ea'))
            ea.set('typeface', name)


def create_presentation(
    title: str = "",
    slides: str = "",
    template_path: str = "",
    theme: str = "default",
    save_path: str = "",
) -> str:
    """ PowerPoint demo()

    parameter:
        title: demoTitle(pagepage)
        slides: JSON countgroup, itemsFormatbelow
        template_path: templateFile path (.potx/.pptx)
        theme: Subjectname default|modern|minimal|dark|nature|warm
        save_path: SavePath, page

    Slide JSON Format:
        {
            "title": "pageTitle",
            "content": "Body(\\n line break, ## prefix=Title)",
            "bullet": true,           // itemsMode()
            "layout": "content",      // content|bullet|two_column|image_right|image_left|section|chart|table
            "subtitle": "subtitle",
            "section_num": "01",      // (section )
            "notes": "Speaker notes",
            "image": "C:/photo.png",  // ImagePath()
            "chart": {                // Chartdata
                "type": "column",     // column|bar|line|pie|area
                "title": "ChartTitle",
                "categories": ["Q1","Q2"],
                "series": [{"name":"Actual","values":[100,200]}]
            },
            "table": {                // Table data
                "headers": ["Name","Age"],
                "rows": [["Alice","25"]]
            },
            "transition": "fade"      // none|fade|push|wipe|split|zoom
        }
    """
    try:
        builder = PresentationBuilder(template_path=template_path, theme=theme)
    except Exception as e:
        return f"Error: demofailed - {e}"

    slide_list = []
    if slides:
        if isinstance(slides, list):
            #  Python list, column
            slide_list = slides
        elif isinstance(slides, str):
            try:
                slide_list = json.loads(slides)
            except json.JSONDecodeError:
                try:
                    fixed = slides.replace('\n', '\\n').replace('\r', '')
                    slide_list = json.loads(fixed)
                except json.JSONDecodeError as e:
                    return f"Error: slides parameter JSON Format - {e}"
        else:
            return "Error: slides parameteryes JSON charactersor Python list"

    if not slide_list and not title:
        return "Error: demoTitleorslidesSlides"

    # page
    if title:
        subtitle = ""
        if slide_list and isinstance(slide_list[0], dict):
            subtitle = slide_list[0].get("subtitle", "")
        builder.add_cover(title, subtitle)

    # Contentpage
    for s in slide_list:
        try:
            builder.add_slide(s)
        except Exception as e:
            return f"Error: No. {slide_list.index(s) + 1} pagegeneratefailed - {e}"

    if not save_path:
        desktop = os.path.expanduser("~\\Desktop")
        safe_title = title.replace("/", "_").replace("\\", "_") if title else "demo"
        save_path = os.path.join(desktop, f"{safe_title}.pptx")

    try:
        builder.save(save_path)
    except Exception as e:
        return f"Error: SaveFilefailed - {e}"

    lines = [
        f"demogenerate!",
        f"File path: {save_path}",
        f"Slidescount: {builder.slide_count}",
        f"Subject: {builder.theme['name']}",
    ]
    if template_path:
        lines.append(f"template: {template_path}")
    return "\n".join(lines)
