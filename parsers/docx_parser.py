import io
import re
from html import escape as _html_escape
from pathlib import Path
from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from utils.text_cleaner import clean_text
from utils.image_processor import process_image


def _extract_short_title(full_text: str, config: dict) -> str:
    if not config.get("CHAPTER_TITLE_TRUNCATE", True):
        return full_text.strip()

    split_char = config.get("chapter_title_split_char")
    if split_char and split_char in full_text:
        return full_text.split(split_char, 1)[0].strip()
    return full_text.strip()


def _get_usable_width_emu(doc):
    """
    取得文件版面「可用寬度」(EMU 單位) = 頁面寬度 - 左邊界 - 右邊界。
    用來把 Word 裡圖片的實際顯示寬度換算成佔版面的百分比。
    """
    try:
        section = doc.sections[0]
        usable = section.page_width - section.left_margin - section.right_margin
        return int(usable) if usable and usable > 0 else None
    except Exception:
        return None


def _get_display_width_percent(blip, usable_width_emu):
    """
    依圖片所在的 <wp:extent>（Word 裡使用者實際調整過後的顯示尺寸，
    不是圖片檔案本身的原始像素尺寸），對照版面可用寬度，
    算出這張圖片在原稿裡佔了多少比例的版面寬度。
    """
    if not usable_width_emu:
        return None

    # blip 在 pic:blipFill 內部，往上層層找到 wp:inline（或 wp:anchor）
    # 底下的 wp:extent 節點。往上最多找 8 層，避免理論上的無窮迴圈。
    ancestor = blip
    extent = None
    for _ in range(8):
        ancestor = ancestor.getparent()
        if ancestor is None:
            break
        found = ancestor.find(qn('wp:extent'))
        if found is not None:
            extent = found
            break

    if extent is None:
        return None

    cx = extent.get('cx')
    if not cx:
        return None

    try:
        percent = (int(cx) / usable_width_emu) * 100
    except (ValueError, ZeroDivisionError):
        return None

    # 夾在 1~100 之間，避免版面資訊異常時算出離譜的數字撐爆畫面
    return max(1, min(100, round(percent)))


# 表格內「顯示寬度」不超過這個值（EMU，720000 = 2 公分）的圖片，一律當成行內造字圖處理：
# 以文字高度（CSS 的 em）顯示，而不是照版面百分比。超過的才當成一般圖片。
_GLYPH_MAX_EMU = 720000
_GLYPH_DEFAULT_ALT = "造字"
_R_EMBED = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed'


def _find_in_ancestors(blip, tag):
    """從圖片 blip 往上最多 8 層，找出同一個 wp:inline/wp:anchor 底下的指定子節點。"""
    ancestor = blip
    for _ in range(8):
        ancestor = ancestor.getparent()
        if ancestor is None:
            return None
        found = ancestor.find(qn(tag))
        if found is not None:
            return found
    return None


def _get_image_alt(blip):
    """讀 Word 裡設定的替代文字（wp:docPr 的 descr）；沒設就用預設文字。"""
    doc_pr = _find_in_ancestors(blip, 'wp:docPr')
    if doc_pr is not None:
        alt = (doc_pr.get('descr') or "").strip()
        if alt:
            return alt
    return _GLYPH_DEFAULT_ALT


def _render_cell_image(blip, filename):
    """表格儲存格內的圖片。小圖（造字）加上 class="glyph"，由 CSS 依文字高度縮放。"""
    alt = _html_escape(_get_image_alt(blip), quote=True)
    extent = _find_in_ancestors(blip, 'wp:extent')
    try:
        cx = int(extent.get('cx')) if extent is not None else 0
    except (TypeError, ValueError):
        cx = 0
    if cx > _GLYPH_MAX_EMU:
        return f'<img src="images/{filename}" alt="{alt}" style="max-width:100%;" />'
    return f'<img class="glyph" src="images/{filename}" alt="{alt}" />'


def _collect_table_image_rids(doc):
    """收集「出現在表格內」的圖片 rId。這些是造字圖（透明底 PNG），不能被轉成 JPEG。"""
    rids = set()
    for tbl in doc.element.body.iterchildren(qn('w:tbl')):
        for blip in tbl.iter(qn('a:blip')):
            r_id = blip.get(_R_EMBED)
            if r_id:
                rids.add(r_id)
    return rids


def _is_inline_glyph(blip, config) -> bool:
    """
    表格外的小型行內圖是否當造字圖處理：Word 裡設為「作為字元」(wp:inline)，
    且寬、高都不超過 config 的 INLINE_GLYPH_MAX_PT（點；0 = 停用）。
    呼叫端另需確認圖片和文字在同一段，獨立成段的小圖不算。
    """
    max_emu = (config.get("INLINE_GLYPH_MAX_PT", 24) or 0) * 12700
    if max_emu <= 0 or _find_in_ancestors(blip, 'wp:docPr') is None:
        return False
    if not any(a.tag == qn('wp:inline') for a in blip.iterancestors()):
        return False
    extent = _find_in_ancestors(blip, 'wp:extent')
    try:
        cx, cy = int(extent.get('cx')), int(extent.get('cy'))
    except (AttributeError, TypeError, ValueError):
        return False
    return 0 < cx <= max_emu and 0 < cy <= max_emu


def _has_run_text(paragraph) -> bool:
    return any(run.text.strip() for run in paragraph.runs)


def _collect_inline_glyph_rids(doc, config):
    """收集表格外的行內造字圖 rId，和表格造字圖一樣保留原格式（不轉 JPEG、不縮放）。"""
    rids = set()
    for child in doc.element.body.iterchildren(qn('w:p')):
        paragraph = Paragraph(child, doc._body)
        if not _has_run_text(paragraph):
            continue
        for blip in child.iter(qn('a:blip')):
            if blip.get(_R_EMBED) and _is_inline_glyph(blip, config):
                rids.add(blip.get(_R_EMBED))
    return rids


def _iter_block_items(doc):
    """依文件原始順序走訪內文：段落 (Paragraph) 與表格 (w:tbl 的 XML 節點) 交錯。"""
    for child in doc.element.body.iterchildren():
        if child.tag == qn('w:p'):
            yield Paragraph(child, doc._body)
        elif child.tag == qn('w:tbl'):
            yield child


def _plain_text_of(element):
    return "".join((t.text or "") for t in element.iter(qn('w:t')))


def _norm_text(s):
    return re.sub(r"\s+", "", s or "")


def _int_attr(element, name, default):
    try:
        return int(element.get(qn(name)))
    except (TypeError, ValueError):
        return default


def _render_table_cell(tc, parent, rel_image_map, config, usable_width_emu):
    """
    一個儲存格 -> HTML。儲存格內的多個段落用 <br/> 串起來（不用 <p>，
    避免繼承內文的首行縮排與段落間距）。
    """
    fragments = []
    for child in tc.iterchildren():
        if child.tag == qn('w:p'):
            para = Paragraph(child, parent)
            fragment, _ = _render_paragraph_mixed(
                para, rel_image_map, config, usable_width_emu, in_cell=True
            )
            if fragment.strip():
                fragments.append(fragment)
        elif child.tag == qn('w:tbl'):
            print("⚠️ 偵測到儲存格內的巢狀表格，目前不支援，該部分內容已略過")
    return "<br/>".join(fragments)


def _render_table(tbl, parent, rel_image_map, config, usable_width_emu, heading_raw=None):
    """
    Word 表格 -> <table> HTML。

    不使用 python-docx 的 row.cells（合併儲存格在裡面會重複出現），
    而是直接讀 XML：gridSpan -> colspan，vMerge -> 自己累計 rowspan。
    欄寬取自 w:tblGrid，換算成百分比輸出 <colgroup>。
    有標示「重複標題列」(w:tblHeader) 的開頭列輸出成 <thead>/<th>。

    回傳 (html, 統計資訊 dict)。
    """
    # ---- 欄寬 ----
    grid = []
    grid_el = tbl.find(qn('w:tblGrid'))
    if grid_el is not None:
        grid = [_int_attr(gc, 'w:w', 0) for gc in grid_el.findall(qn('w:gridCol'))]

    # ---- 走訪列與儲存格，算出 colspan / rowspan ----
    rows = []
    open_merge = {}  # 欄位位置 -> 目前正在向下延伸的 restart 儲存格
    for tr in tbl.findall(qn('w:tr')):
        tr_pr = tr.find(qn('w:trPr'))
        is_header = tr_pr is not None and tr_pr.find(qn('w:tblHeader')) is not None
        col = 0
        if tr_pr is not None:
            grid_before = tr_pr.find(qn('w:gridBefore'))
            if grid_before is not None:
                col = _int_attr(grid_before, 'w:val', 0)

        cells = []
        continued_cols = set()
        restarted_cols = set()
        for tc in tr.findall(qn('w:tc')):
            tc_pr = tc.find(qn('w:tcPr'))
            span = 1
            vmerge = None
            if tc_pr is not None:
                grid_span = tc_pr.find(qn('w:gridSpan'))
                if grid_span is not None:
                    span = max(1, _int_attr(grid_span, 'w:val', 1))
                v = tc_pr.find(qn('w:vMerge'))
                if v is not None:
                    vmerge = "restart" if v.get(qn('w:val')) == "restart" else "cont"

            cell = {"tc": tc, "col": col, "span": span, "rowspan": 1, "skip": False}
            if vmerge == "cont" and col in open_merge:
                open_merge[col]["rowspan"] += 1
                cell["skip"] = True
                continued_cols.add(col)
            elif vmerge == "restart":
                open_merge[col] = cell
                restarted_cols.add(col)
            else:
                open_merge.pop(col, None)
            cells.append(cell)
            col += span

        # 這一列沒有延續的欄位，就代表直向合併在上一列結束
        for c in list(open_merge):
            if c not in continued_cols and c not in restarted_cols:
                del open_merge[c]
        rows.append({"cells": cells, "header": is_header})

    # ---- 首列若是整列合併、且跟前一個「標題 1」文字相同，就略過（避免標題重複）----
    dropped_title_row = False
    if config.get("TABLE_DROP_DUPLICATE_TITLE_ROW", True) and heading_raw and rows:
        first_cells = rows[0]["cells"]
        if (len(first_cells) == 1
                and first_cells[0]["rowspan"] == 1
                and (not grid or first_cells[0]["span"] >= len(grid))
                and _norm_text(_plain_text_of(first_cells[0]["tc"])) == _norm_text(heading_raw)):
            rows.pop(0)
            dropped_title_row = True

    # ---- 表頭：只認「從第一列開始連續標記」的列，且合併儲存格不能跨出表頭範圍 ----
    n_head = 0
    for r in rows:
        if r["header"]:
            n_head += 1
        else:
            break
    if n_head >= len(rows):
        n_head = 0
    for ri in range(n_head):
        for c in rows[ri]["cells"]:
            if not c["skip"] and ri + c["rowspan"] > n_head:
                n_head = 0
                break
        if n_head == 0:
            break

    def emit_row(row, tag):
        out = ["<tr>"]
        for c in row["cells"]:
            if c["skip"]:
                continue
            attrs = ""
            if c["span"] > 1:
                attrs += f' colspan="{c["span"]}"'
            if c["rowspan"] > 1:
                attrs += f' rowspan="{c["rowspan"]}"'
            if tag == "th":
                attrs += ' scope="col"'
            inner = _render_table_cell(c["tc"], parent, rel_image_map, config, usable_width_emu)
            out.append(f"<{tag}{attrs}>{inner}</{tag}>")
        out.append("</tr>")
        return "".join(out)

    parts = ["<table>"]
    total_w = sum(grid)
    if grid and total_w > 0 and all(w > 0 for w in grid):
        cols = "".join(f'<col style="width:{w / total_w * 100:.2f}%;" />' for w in grid)
        parts.append(f"<colgroup>{cols}</colgroup>")
    if n_head:
        parts.append("<thead>")
        parts.extend(emit_row(r, "th") for r in rows[:n_head])
        parts.append("</thead>")
    parts.append("<tbody>")
    parts.extend(emit_row(r, "td") for r in rows[n_head:])
    parts.append("</tbody>")
    parts.append("</table>")

    n_cols = max(len(grid), max((c["col"] + c["span"] for r in rows for c in r["cells"]), default=0))
    stats = {
        "rows": len(rows),
        "cols": n_cols,
        "header_rows": n_head,
        "dropped_title_row": dropped_title_row,
    }
    return "".join(parts), stats


def _warn_private_use_chars(chapters):
    """轉檔收尾檢查：私用區（造字）字元在任何字型都會顯示成方塊，列出來讓人處理。"""
    for ch in chapters:
        text = re.sub(r"<[^>]+>", "", ch["html"])
        for m in re.finditer(r"[\ue000-\uf8ff]", text):
            context = text[max(0, m.start() - 6):m.end() + 6].replace("\n", " ")
            print(f"⚠️ 章節【{ch['title']}】含私用區字元 U+{ord(m.group(0)):04X}"
                  f"（會顯示成方塊），附近文字：{context}")


def _is_run_bold(run, paragraph, inherit_style_bold=True):
    """
    判斷一個 run 在 Word 裡「實際顯示」是不是粗體。
    """
    if run.bold is not None:
        return bool(run.bold)
    if not inherit_style_bold:
        return False

    try:
        char_style = run.style
        while char_style is not None:
            if char_style.font.bold is not None:
                return bool(char_style.font.bold)
            char_style = char_style.base_style
    except Exception:
        pass

    try:
        para_style = paragraph.style
        while para_style is not None:
            if para_style.font.bold is not None:
                return bool(para_style.font.bold)
            para_style = para_style.base_style
    except Exception:
        pass

    return False


def _paragraph_align_attr(p, config) -> str:
    """
    讀取段落對齊（靠左 / 置中 / 靠右），回傳要放進 <p> 的 style 屬性字串。
    - 先看段落自己的 w:jc，沒有再沿著「樣式 → 基底樣式」往上找。
    - 左右對齊（both）、分散對齊等其他值一律不處理（交給範本 CSS）。
    - 置中、靠右會一併加 text-indent:0，避免範本的首行縮排讓版面偏移。
    - 總開關 PARAGRAPH_ALIGN_ENABLE（預設 True）。
    """
    if not config.get("PARAGRAPH_ALIGN_ENABLE", True):
        return ""

    def _jc_of(element):
        if element is None:
            return None
        ppr = element.find(qn('w:pPr'))
        if ppr is None:
            return None
        jc = ppr.find(qn('w:jc'))
        return jc.get(qn('w:val')) if jc is not None else None

    val = _jc_of(p._p)
    if val is None:
        style = p.style
        depth = 0
        while style is not None and val is None and depth < 10:
            val = _jc_of(style.element)
            style = style.base_style
            depth += 1

    mapping = {'left': 'left', 'start': 'left',
               'center': 'center',
               'right': 'right', 'end': 'right'}
    align = mapping.get(val)
    if align is None:
        return ""
    if align == 'left':
        return ' style="text-align:left;"'
    return f' style="text-align:{align};text-indent:0;"'


def _run_font_class(run, paragraph, config) -> str:
    """
    依 config 的 FONT_CLASS_MAP（{Word 字型名稱: CSS class}）決定這個 run 要加的 class。
    字型只看中文字型（w:eastAsia），依序查 run 本身、字元樣式、段落樣式（含 basedOn）。
    對應表是空的，或字型不在表內時回傳空字串。
    """
    font_map = config.get("FONT_CLASS_MAP") or {}
    if not font_map:
        return ""

    def _east_asia(element):
        r_pr = element.find(qn("w:rPr"))
        r_fonts = r_pr.find(qn("w:rFonts")) if r_pr is not None else None
        return r_fonts.get(qn("w:eastAsia")) if r_fonts is not None else None

    font = _east_asia(run._element)
    for style in (run.style, paragraph.style):
        while not font and style is not None:
            font = _east_asia(style.element)
            style = style.base_style
    return font_map.get(font, "")


def _render_paragraph_mixed(p, rel_image_map, config, usable_width_emu, inherit_style_bold=True, in_cell=False):
    """
    依照 Word 原始 run 順序，混合輸出文字（含粗體 <strong>）與行內圖片（<img>）。
    這是修正「同一段落內文字+圖片混排時，文字被整段丟棄」bug 的核心：
    不再對整個段落做 blip 優先判斷，而是逐一走訪 run，圖片跟文字各自依原始順序輸出。

    in_cell=True 是表格儲存格專用模式：
      - 文字會做 HTML 跳脫（& < >），手動換行（Word 的 w:br）轉成 <br/>
      - 圖片一律當行內造字圖輸出（class="glyph"，高度跟著文字走）
    一般段落裡和文字混排的小型行內圖（見 _is_inline_glyph）也當造字圖輸出。
    一般段落（in_cell=False）：config 的 KEEP_SOFT_BREAKS（預設 True）開啟時，
    手動換行同樣轉成 <br/>；關閉時維持原樣（瀏覽器會當成一般空白）。
    """
    parts = []
    open_class = ""  # 目前尚未關閉的字型 <span>，讓相鄰同字型的 run 共用一個

    def _set_font_class(css_class):
        nonlocal open_class
        if css_class == open_class:
            return
        if open_class:
            parts.append("</span>")
        if css_class:
            parts.append(f'<span class="{css_class}">')
        open_class = css_class

    has_text = False
    has_non_bold_text = False

    for run in p.runs:
        # 每個 run 自己的 XML 範圍內找圖片，確保跟文字的先後順序不會亂掉
        run_blips = run._element.xpath('.//a:blip')
        for blip in run_blips:
            r_id = blip.attrib.get(
                '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed'
            )
            if r_id in rel_image_map:
                _set_font_class("")
                if in_cell or (_has_run_text(p) and _is_inline_glyph(blip, config)):
                    parts.append(_render_cell_image(blip, rel_image_map[r_id]))
                else:
                    percent = _get_display_width_percent(blip, usable_width_emu)
                    style_attr = f' style="width:{percent}%;"' if percent else ""
                    parts.append(f'<img src="images/{rel_image_map[r_id]}"{style_attr} />')

        run_text = run.text
        if not run_text:
            continue

        has_text = True
        piece = clean_text(run_text, config)
        if in_cell:
            piece = _html_escape(piece, quote=False)
        if in_cell or config.get("KEEP_SOFT_BREAKS", True):
            piece = piece.replace("\n", "<br/>")
        _set_font_class(_run_font_class(run, p, config))
        if _is_run_bold(run, p, inherit_style_bold):
            parts.append(f"<strong>{piece}</strong>")
        else:
            has_non_bold_text = True
            parts.append(piece)

    _set_font_class("")
    is_all_bold = has_text and not has_non_bold_text
    return "".join(parts), is_all_bold


def parse_docx(file_path: str, config: dict, extra_images: list = None) -> dict:
    """
    DOCX 解析器（章節化版本）。

    回傳格式改為「章節清單」：
        {
            "title": <整份文件/書籍標題>,
            "chapters": [{"title": <章節短標題>, "html": <該章節 html>}, ...],
            "embedded_images": [...],
            "extra_images": [...],
            "images": [...]
        }
    """
    docx_path = Path(file_path)
    doc = Document(docx_path)

    # 版面可用寬度（EMU），用來把圖片顯示尺寸換算成百分比。
    # 抓不到時 usable_width_emu 為 None，圖片會 fallback 成不設定寬度（既有行為）。
    usable_width_emu = _get_usable_width_emu(doc)

    # 出現在表格內的圖片 = 造字圖（透明底的小 PNG）。
    # process_image 預設會把圖轉成 JPEG 並把透明處填白，造字圖在米色／護眼主題或
    # 有底色的儲存格上會露出白框，所以這類圖片改用「保留原格式、不縮放」的設定處理。
    table_image_rids = _collect_table_image_rids(doc) | _collect_inline_glyph_rids(doc, config)
    glyph_config = dict(config)
    glyph_config.update({
        "IMAGE_PROCESSING_ENABLE": True,
        "IMAGE_OUTPUT_FORMAT": "KEEP",
        "IMAGE_RESIZE_ENABLE": False,
    })

    # 1. 解析內嵌圖片（rId -> 檔名 對照表）
    embedded_images = []
    img_counter = 1
    rel_image_map = {}
    for rel in doc.part.rels.values():
        if "image" in rel.target_ref:
            img_bytes = rel.target_part.blob
            use_config = glyph_config if rel.rId in table_image_rids else config
            processed_bytes, out_ext = process_image(img_bytes, use_config)
            img_name = f"docx_img_{img_counter:03d}.{out_ext}"
            img_counter += 1
            embedded_images.append({
                "filename": img_name,
                "data": processed_bytes,
                "bytes_data": processed_bytes,
                "ext": out_ext
            })
            rel_image_map[rel.rId] = img_name

    chapters = []
    current_chapter_title = None
    current_html_parts = []
    # 緊接在「標題 1」之後的表格，若首列整列合併且文字與標題相同，會略過那一列
    dup_title_candidate = None

    for item in _iter_block_items(doc):
        if not isinstance(item, Paragraph):
            # 表格：依文件順序插入目前章節
            table_html, table_stats = _render_table(
                item, doc._body, rel_image_map, config, usable_width_emu,
                heading_raw=dup_title_candidate
            )
            dup_title_candidate = None
            current_html_parts.append(table_html)
            note = "，已略過與標題重複的首列" if table_stats["dropped_title_row"] else ""
            head_note = f"，表頭 {table_stats['header_rows']} 列" if table_stats["header_rows"] else ""
            print(f"📊 表格：{table_stats['rows']} 列 × {table_stats['cols']} 欄{head_note}{note}")
            continue

        p = item
        full_text_concat = "".join(run.text for run in p.runs).strip()
        if not full_text_concat:
            full_text_concat = p.text.strip()
        blips_in_para = p._element.xpath('.//a:blip')

        if not full_text_concat and not blips_in_para:
            continue  # 空白段落跳過

        style_name = p.style.name.lower() if p.style else ""
        is_h1 = "heading 1" in style_name or "heading1" in style_name
        is_h2 = "heading 2" in style_name or "heading2" in style_name
        is_h3 = "heading 3" in style_name or "heading3" in style_name

        dup_title_candidate = full_text_concat if is_h1 else None

        if is_h1:
            if current_chapter_title is None and current_html_parts:
                print(f"⚠️ 第一個「標題 1」之前有 {len(current_html_parts)} 個區塊的內容，"
                      f"不會被收進任何章節（請確認第一個標題 1 的位置）")
            # 換章節：先把前一章存檔
            if current_chapter_title is not None:
                chapters.append({
                    "title": current_chapter_title,
                    "html": "\n".join(current_html_parts).strip()
                })

            short_title = _extract_short_title(full_text_concat, config)
            short_title = clean_text(short_title, config) if short_title else short_title
            if not short_title:
                short_title = f"第 {len(chapters) + 1} 章"

            current_chapter_title = short_title
            current_html_parts = [f"<h1>{short_title}</h1>"]

            # 如果標題1含圖片，為了正常顯示圖片，可以取消註解，但該段文字會重複一次
            #full_line_html, _ = _render_paragraph_mixed(p, rel_image_map, config, usable_width_emu)
            #if full_line_html.strip():
            #    current_html_parts.append(f"<p>{full_line_html}</p>")

        elif is_h2:
            fragment_html, _ = _render_paragraph_mixed(
                p, rel_image_map, config, usable_width_emu, inherit_style_bold=False
            )
            current_html_parts.append(f"<h2>{fragment_html}</h2>")

        elif is_h3:
            fragment_html, _ = _render_paragraph_mixed(
                p, rel_image_map, config, usable_width_emu, inherit_style_bold=False
            )
            current_html_parts.append(f"<h3>{fragment_html}</h3>")

        else:
            # 佔位符段落（例如 separate.py 產生的 [IMG_003]）：原樣保留，不清洗、不拆 run
            is_placeholder_only = (
                full_text_concat.startswith('[') and full_text_concat.endswith(']')
                and not blips_in_para
            )
            if is_placeholder_only:
                current_html_parts.append(f"<p>{full_text_concat}</p>")
                continue

            if full_text_concat and not blips_in_para:
                # 純文字段落：逐 run 混排，處理部分/整段粗體
                fragment_html, is_all_bold = _render_paragraph_mixed(p, rel_image_map, config, usable_width_emu)
                css_class = ' class="bold-block"' if is_all_bold else ""
                current_html_parts.append(f"<p{css_class}{_paragraph_align_attr(p, config)}>{fragment_html}</p>")

            elif not full_text_concat and blips_in_para:
                # 純圖片段落：維持既有 img-container 包裹（相容既有樣式邏輯），
                # 同樣依原稿顯示尺寸算出百分比寬度
                for blip in blips_in_para:
                    r_id = blip.attrib.get(
                        '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed'
                    )
                    if r_id in rel_image_map:
                        img_filename = rel_image_map[r_id]
                        percent = _get_display_width_percent(blip, usable_width_emu)
                        style_attr = f' style="width:{percent}%;"' if percent else ""
                        current_html_parts.append(
                            f'<div class="img-container"><img src="images/{img_filename}"{style_attr} /></div>'
                        )
            else:
                # 文字＋圖片混排在同一段（原本會把文字整段丟掉的 bug，這裡修正）
                fragment_html, is_all_bold = _render_paragraph_mixed(p, rel_image_map, config, usable_width_emu)
                css_class = ' class="bold-block"' if is_all_bold else ""
                current_html_parts.append(f"<p{css_class}{_paragraph_align_attr(p, config)}>{fragment_html}</p>")

    # 收尾：存檔最後一章；若全文從頭到尾沒有標題1，整份文件視為單一章節
    if current_chapter_title is not None:
        chapters.append({
            "title": current_chapter_title,
            "html": "\n".join(current_html_parts).strip()
        })
    elif current_html_parts:
        chapters.append({
            "title": docx_path.stem,
            "html": "\n".join(current_html_parts).strip()
        })

    _warn_private_use_chars(chapters)

    # 整份文件（書籍）標題：單一章節時沿用舊行為（用該章節標題）；
    # 多章節時（書籍情境）標題交由封面/設定檔決定，這裡先用檔名頂替
    if len(chapters) == 1:
        doc_title = chapters[0]["title"]
    else:
        doc_title = docx_path.stem

    # 2. 讀取同資料夾下的獨立圖片檔案 (extra_images)
    folder_images = []
    if extra_images:
        for img_path in extra_images:
            p_img = Path(img_path)
            try:
                with open(p_img, "rb") as f:
                    img_bytes = f.read()
                out_bytes, out_ext = process_image(img_bytes, config)
                # 檔名要用「轉檔後的實際副檔名」重建，不能沿用原始檔名EPUBCheck 會直接判定錯誤（OPF-029），擋下整個發行流程。
                img_filename = f"{p_img.stem}.{out_ext}"
                folder_images.append({
                    "filename": img_filename,
                    "original_filename": p_img.name,
                    "data": out_bytes,
                    "bytes_data": out_bytes,
                    "ext": out_ext
                })
            except Exception as e:
                print(f"⚠️ 讀取資料夾圖片【{p_img.name}】失敗：{e}")

    all_images = embedded_images + folder_images

    return {
        "title": doc_title,
        "chapters": chapters,
        "embedded_images": embedded_images,
        "extra_images": folder_images,
        "images": all_images
    }