# BookForge

**BookForge** is a config-driven EPUB authoring pipeline that turns a single Word/ODT/Markdown/plain-text manuscript into a polished `.epub` file — either a single-article EPUB or a full multi-chapter book with an auto-generated table of contents and cover. It also ships a small Flask web UI so the whole workflow (including a docx split/merge proofreading helper and a Traditional/Simplified Chinese converter) can be run without touching the command line.

> 這是一套以 config 設定檔驅動的 EPUB 製作工具，可以把一份 Word / ODT / Markdown / 純文字手稿，轉成排版完整的 `.epub` 電子書——不管是單篇文章，還是需要自動產生目錄、封面的多章節書籍都支援。專案裡也附了一個簡單的 Flask 網頁介面，讓你不用打指令就能操作整套流程（包含一個給人工校對用的 docx 分割／合併小工具，以及簡繁體轉換小工具）。

---

## Screenshot

![BookForge screenshot](sample/sample.png)

> 上面是網頁介面的截圖，實際檔案放在 `sample/sample.png`。

---

## Features

- **Two output modes, auto-detected**: a manuscript with no `Heading 1` styles is packaged as a minimal single-page EPUB (no TOC); a manuscript with multiple `Heading 1` sections is automatically packaged as a full book — auto-generated TOC, multi-chapter spine, and optional cover — with zero manual mode switching.
- **Faithful image handling for `.docx` sources**: inline images are parsed in their original run order (fixing a common bug where text sharing a paragraph with an image gets silently dropped), and each image's on-page display width is calculated from the manuscript's actual page layout, so a full-page image or a half-page image in Word keeps roughly the same visual proportion in the EPUB — instead of always rendering at native pixel size.
- **Table support for `.docx`**: Word tables are rendered as HTML tables. Merged cells become `colspan` / `rowspan`, column widths from the table grid become `<colgroup>` percentages, repeated header rows become `<thead>`, and a first row that merely repeats the preceding Heading 1 is dropped (`TABLE_DROP_DUPLICATE_TITLE_ROW`). Images inside cells bypass resizing and format conversion, so transparent PNGs stay transparent.
- **Paragraph alignment**: left / center / right alignment set in Word (directly or through the paragraph style) is written to the EPUB as `text-align` (center and right also reset the first-line indent). Justified and distributed alignment are left to the template CSS. On by default; switch off with `PARAGRAPH_ALIGN_ENABLE`.
- **Glyph images that follow the font size**: small pictures used as characters are output with `class="glyph"`, so their height follows the surrounding text instead of the page width. This applies to table-cell images up to 2 cm wide, and to images set "As Character" in a line of body text whose width and height are both within `INLINE_GLYPH_MAX_PT` (default 24 pt).
- **Manual line breaks**: Shift+Enter breaks (verses, scripture, sign-offs) are kept as `<br/>`. Table cells always keep them; body paragraphs follow `KEEP_SOFT_BREAKS` (default `True`).
- **Font-based styling**: `FONT_CLASS_MAP` maps a Word East Asian font name to a CSS class, so text the author set apart by typeface (for example scripture in 標楷體 among commentary) stays distinguishable. Fonts are not embedded; `raw.css` lists device fonts to try.
- **Chapter titles**: the table of contents uses the full `Heading 1` text.
- **Text cleanup pipeline**: optional half-width → full-width punctuation conversion. Commas, periods and straight quotes each have their own switch; `! ? ; : ( )` are converted together under the master switch `TEXT_PUNCTUATION_CONVERT` (to exempt one symbol, comment out its line in `utils/text_cleaner.py`). A numeric-safe mode protects `3.14`, `1,000` and times/ratios such as `12:30`, and URLs are protected from colon conversion. Manuscripts that keep half-width periods (for example `1.` numbering) can set `TEXT_CONVERT_PERIOD` to `False`. An optional OpenCC Traditional/Simplified conversion step can also be switched on (`convert_chinese_enable`, off by default).
- **Image processing pipeline**: optional format conversion, JPEG quality control, max-side resizing, sRGB correction, HEIC conversion, and EXIF auto-rotation — applied consistently to embedded images, folder images, and the cover.
- **Front & back matter generation**: optional auto-generated title page, copyright page (edition number, localized date), and about-the-author page — each independently toggleable, placed correctly in reading order (cover → title page → copyright page → chapters → author bio), and excluded from the table of contents. All page wording (page titles, disclaimer, edition/copyright lines, fallback chapter titles) comes from per-language templates in `LANGUAGE_PROFILES`. All user-supplied text is HTML-escaped before being embedded, so stray `&`/`<`/`>` characters in a title or bio can't produce an invalid EPUB.
- **Per-language page templates (currently zh-TW and zh-CN)**: the web UI's language dropdown is generated from `LANGUAGE_PROFILES` in `config.py`. The selected language sets the EPUB language metadata, every page's `lang` attribute, all front/back-matter wording, and the copyright-page date format; the choice applies to that one request and never rewrites `config.py`. Adding a language starts with one new entry in `LANGUAGE_PROFILES`. **Not yet language-aware:** typography in `raw.css` and the punctuation rules in `text_cleaner.py` (see Known Limitations and the multi-language plan in `多語系擴充架構規劃.md`).
- **A small Flask web app** (`app.py`) with three panels:
  - **eBook Builder** — pick a book language, upload a manuscript (+ optional cover), set a book title and output filename, optionally fill in front/back matter fields, and produce a finished `.epub` on your desktop.
  - **Proofreading helper** — split a `.docx` into per-chapter files (by Heading 1 or Heading 2) for manual proofreading (e.g. pasting into an AI chat), then merge the proofread files back into one `.docx`.
  - **Chinese variant converter** — upload a `.docx`/`.txt`/`.md` file and convert it between Traditional and Simplified Chinese with OpenCC (`t2s` / `s2t` / `t2tw`). For `.docx`, text is converted run by run so inline images and bold/italic formatting survive.
- **Multiple source formats**: `.docx` has full support (see Known Limitations for the other three).
- **EPUBCheck-clean output**: validated against real-world distributor requirements (Apple Books, B&N, Kobo, OverDrive, etc. via Draft2Digital) — notably avoids the CSS `:has()` selector, which EPUBCheck's CSS validator rejects outright even though it renders fine in modern browsers/readers.

> 主要功能：（1）自動判斷單篇文章或多章節書籍，不用手動切換模式；（2）針對 docx 圖片做了保序解析跟顯示比例還原，讓整頁大圖或局部圖片在電子書裡維持接近原稿的視覺比例；（3）目錄的章節標題使用「標題 1」的完整文字；（4）文字標點符號全半形轉換、圖片格式/畫質/尺寸處理都是可開關的管道，另有一個預設關閉的 OpenCC 簡繁轉換步驟；（5）選填的書名頁／版權頁／作者介紹頁，各自獨立開關、排序正確、不會出現在目錄裡，頁面上的所有文字（頁面標題、免責聲明、刷次與版權行、備用章節標題）都來自 `LANGUAGE_PROFILES` 的語言範本，使用者輸入的文字都會做 HTML 跳脫處理；（6）網頁介面的語言下拉選單由 `LANGUAGE_PROFILES` 自動產生，目前支援繁體中文（zh-TW）與簡體中文（zh-CN），選擇只影響該次請求，不會改寫 `config.py`；選語言會影響 EPUB 語言標籤、各頁 `lang` 屬性、前後文頁面文字與日期格式，但**還不會**影響排版（`raw.css`）與標點規則（`text_cleaner.py`）；（7）附一個 Flask 網頁介面，包含「電子書製作器」、給人工校對用的「分割／合併」小工具，以及「簡繁互換」小工具（docx 逐 run 轉換，圖片與粗斜體會保留）；（8）輸出的 EPUB 已經過 EPUBCheck 驗證可以正常上架；（9）`.docx` 的表格會轉成 HTML 表格（合併儲存格轉成 `colspan`／`rowspan`、欄寬轉成 `<colgroup>` 百分比、重複標題列轉成 `<thead>`，首列若只是重複前一個標題 1 會自動略過；儲存格內的圖片保留原格式與透明背景）；（10）段落對齊（靠左／置中／靠右）會寫成 `text-align`，左右對齊與分散對齊交給範本 CSS，預設開啟，可用 `PARAGRAPH_ALIGN_ENABLE` 關閉；（11）標點全形轉換包含 `! ? ; : ( )`，跟著總開關一起轉，不想轉某個符號就把 `text_cleaner.py` 裡對應那一行註解掉，時間比例（`12:30`）與網址有保護，需要保留半形句點時（例如「1.」編號）把 `TEXT_CONVERT_PERIOD` 設成 `False`。（12）造字這類小圖高度跟著文字走：表格儲存格裡寬 2 公分以下的圖片，以及內文中和文字同一行、設為「作為字元」且寬高都不超過 `INLINE_GLYPH_MAX_PT`（預設 24pt）的圖片；（13）手動換行（Shift+Enter）會保留，內文段落可用 `KEEP_SOFT_BREAKS` 關閉；（14）`FONT_CLASS_MAP` 可依 Word 的中文字型加上 CSS class，例如讓標楷體的經文和講解保持區別（不內嵌字型，使用裝置上的字型）。目前只有 `.docx` 是完整支援，其餘三種格式的限制請見下方「Known Limitations」。

---

## Project Structure

```
BookForge/
├── app.py                  # Flask web app entry point
├── main.py                 # CLI entry point + shared run_pipeline() core
├── config.py                # All tunable settings live here (incl. LANGUAGE_PROFILES)
├── output_utils.py          # Output folder / filename helpers (web app output folder is hardcoded here)
├── separate.py               # Splits a .docx into per-chapter files
├── combine.py                # Merges per-chapter .docx files back into one
├── requirements.txt
├── LICENSE
├── README.md
├── 多語系擴充架構規劃.md      # Multi-language expansion plan + progress log
├── sample/
│   └── sample.png            # Screenshot used above
├── templates/                # Flask HTML templates (web UI)
│   └── index.html
├── epub_templates/           # EPUB layout templates + CSS (unrelated to templates/ above)
│   ├── __init__.py
│   ├── template_engine.py    # Auto image layout logic for the single-article templates below
│   ├── raw.css                # Used for the book path (multi-chapter)
│   ├── minimal.css            # Single-article template: no images
│   ├── quote.css               # Single-article template: 1 image
│   ├── interleaved.css         # Single-article template: 2–3 images
│   └── rich.css                 # Single-article template: 4+ images
├── parsers/
│   ├── __init__.py           # Dispatches by file extension
│   ├── docx_parser.py        # Full support (text, images, tables, alignment, line breaks, fonts)
│   ├── odt_parser.py         # Partial support
│   ├── md_parser.py          # Partial support
│   └── txt_parser.py         # Partial support
├── builder/
│   ├── __init__.py
│   └── epub_builder.py       # Assembles the final .epub (page wording comes from LANGUAGE_PROFILES)
└── utils/
    ├── __init__.py
    ├── text_cleaner.py       # Punctuation conversion + optional OpenCC variant conversion
    └── image_processor.py
```

> 這是目前整個專案預期的資料夾結構。`templates/`（Flask 網頁樣板）跟 `epub_templates/`（EPUB 排版樣式）是兩個完全不同用途、刻意分開命名的資料夾，不要搞混。`epub_templates/` 裡的四個版型 CSS（`minimal`/`quote`/`interleaved`/`rich`）跟 `template_engine.py` 是單篇文章路徑專用的自動圖片排版邏輯，依圖片數量自動選版型；書籍路徑（多章節）一律走 `raw.css`，不會用到這四個檔案。目前都是能動的功能，予以保留，不因為近期主要在做書籍轉檔就刪除。`多語系擴充架構規劃.md` 是多語言擴充的規劃與進度紀錄，開新對話時請連同本 README 一起提供。

---

## Requirements

- Python 3.10+
- See `requirements.txt`: Flask, python-docx, markdown, beautifulsoup4, lxml, ebooklib, Pillow, pillow-heif, and `opencc-python-reimplemented` (the pip package name differs from the module name — the code does `from opencc import OpenCC`). OpenCC is imported at the top of `utils/text_cleaner.py`, so it is required even when the Traditional/Simplified conversion switch is off.

> 需要 Python 3.10 以上版本，套件清單都寫在 `requirements.txt` 裡。注意 OpenCC 的 pip 套件名稱是 `opencc-python-reimplemented`，程式裡的匯入名稱卻是 `opencc`；`text_cleaner.py` 一開頭就匯入它，所以即使簡繁轉換開關是關閉的，沒裝也會直接報錯。

---

## Installation

```bash
git clone <your-repo-url>
cd BookForge
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

> 標準的 clone → 建虛擬環境 → 安裝套件流程，Windows 跟 macOS/Linux 的啟用指令不同，照你的系統選一行執行。

---

## Usage

### Web app (recommended)

```bash
python app.py
```

Then open `http://127.0.0.1:5000` in your browser. Use the **eBook Builder** panel to upload a manuscript and produce an `.epub`, the **Proofreading** panel to split/merge `.docx` chapter files, or the **Chinese variant converter** panel for Traditional/Simplified conversion. EPUB files are written to `~/Desktop/電子書output/` — this folder is hardcoded as `OUTPUT_DIR` in `output_utils.py`, not read from `config.py`. Proofreading files go to `PROOFREAD_DIR` and converted files go to `cc_output_dir`, both set in `config.py`.

> 執行 `python app.py` 後，用瀏覽器打開網址即可操作。「電子書製作器」面板用來上傳手稿產出 EPUB，「電子書校對」面板用來分割/合併 docx 章節檔，「簡繁互換」面板用來轉換繁簡體。EPUB 的輸出資料夾（桌面的「電子書output」）是寫死在 `output_utils.py` 的 `OUTPUT_DIR`，**不是**從 `config.py` 讀的；校對檔案的資料夾是 `config.py` 的 `PROOFREAD_DIR`，簡繁轉換的輸出資料夾是 `cc_output_dir`。

### Command line

```bash
python main.py -i <input_folder> -o <output_file.epub>
```

The input folder should contain exactly one manuscript file (`.docx`/`.odt`/`.md`/`.txt`) plus, optionally, loose image files to be laid out alongside the text. Run `python main.py --help` for the full list of override flags (image processing toggles, text-cleanup toggles, `--book_title`, `--cover`). The CLI has no flag for book language or front/back-matter fields — set `BOOK_LANGUAGE` and the `enable_*` / `book_*` / `copyright_*` keys in `config.py` instead (see Known Limitations).

> CLI 模式的輸入資料夾裡只能放一份手稿檔案，可以額外放獨立的圖片檔案一起排版。`python main.py --help` 可以看到所有可用的命令列參數（圖片處理開關、文字清洗開關、`--book_title`、`--cover` 等）。CLI 沒有書籍語言與前後置頁面欄位的參數，需要時請直接改 `config.py`，細節見「Known Limitations」。

---

## Authoring Tips for `.docx` Sources

Lessons from converting a real book (a vertically-typeset manuscript of 100+ pages, output as horizontal EPUB). Most "the EPUB looks wrong" problems turned out to be in the source file, not in the converter:

- **Chapters come only from the `Heading 1` paragraph style.** Bold or enlarged text that merely looks like a heading is not a heading. Check with Word's Navigation pane or LibreOffice's Navigator (F5): if a heading is missing there, it is not `Heading 1`. In Word, apply the style with only the cursor in the line; applying it to a partial selection can set a character style instead.
- **Keep headings out of floating frames.** If applying `Heading 1` in LibreOffice turns the line into a frame, release the paragraph from the frame first, then apply the style. Edit and save in one program only; round-tripping through an online editor lost styles in our case.
- **Avoid floating objects and text boxes.** Floating (anchored) pictures are placed by absolute offsets and can land far from where they belong; text inside text boxes is not read at all. Use inline pictures ("In line with text").
- **Repair broken image relationships before converting.** A picture whose relationship target is `NULL` shows as a red cross in Word and makes `python-docx` fail when it opens the file.
- **Type numbers as text.** Word's automatic numbering is not stored in the paragraph text and is not read, so the numbers would disappear. Prefer `1、` over `1.` (or set `TEXT_CONVERT_PERIOD` to `False`), otherwise the period is converted to `1。`.
- **Do not align with spaces.** Runs of spaces collapse to one in HTML. Use paragraph alignment (left / center / right) instead, and use a Heading 1 plus an image-only paragraph for a full-page picture (inline, width equal to the text width; `raw.css` keeps it within the screen height).
- **Replace private-use ("custom") characters.** They show up as empty boxes in every reader because no font is embedded. Replace them with a standard character, or a transparent PNG set "As Character" in the line, no larger than `INLINE_GLYPH_MAX_PT` (keep `IMAGE_OUTPUT_FORMAT` at `KEEP` so the transparency survives). The parser prints a ⚠️ warning for each private-use character it finds. A picture cannot be searched or reliably read aloud, and a dark glyph may be hard to see in night mode.
- **Line breaks and fonts carry over.** Shift+Enter breaks are kept, so text pasted from a PDF with a break at the end of every visual line should be cleaned up first (or set `KEEP_SOFT_BREAKS` to `False`). To preserve a typeface distinction, add the font's exact Word name to `FONT_CLASS_MAP`; leave the main body font out so readers can still choose their own.
- **Watch look-alike characters** such as the bopomofo `ㄧ` (U+3127) typed in place of the numeral `一`.

> 這一節是用一本真實書籍（100 多頁的直書手稿，輸出成橫排 EPUB）整理出來的經驗：大部分「EPUB 看起來怪怪的」其實問題在原稿，不在轉檔程式。章節只認「標題 1」樣式，看起來像標題的粗體或大字不算，可用 Word 的導覽窗格或 LibreOffice 的導覽器（F5）確認；標題不要放在浮動外框裡，套用標題 1 後變成框的話要先把段落從框裡取消，而且全程只用同一套軟體編輯存檔；避免浮動圖片與文字方塊（文字方塊裡的字完全讀不到），圖片請用「與文字排列」；圖片關聯指向 `NULL` 的壞圖會讓 `python-docx` 開檔失敗，要先修好；Word 自動編號不會被讀到，請直接打字，建議用「1、」而不是「1.」，否則句號會被轉成「1。」（或把 `TEXT_CONVERT_PERIOD` 設成 `False`）；不要用空白對齊，連續空白在 HTML 會合成一個，請改用段落對齊，整頁大圖就用「標題 1 加一個只有圖片的段落」（行內、寬度等於文字區寬度）；造字（私用區字元）在所有閱讀器都會變成方框，請換成標準字，或換成透明 PNG，設為「作為字元」放在文字行裡，大小不超過 `INLINE_GLYPH_MAX_PT`（`IMAGE_OUTPUT_FORMAT` 保持 `KEEP` 才不會失去透明背景），程式遇到私用區字元會印出 ⚠️ 警告；用圖代字後無法搜尋、朗讀可能跳過，深色的字在夜間模式可能看不清楚；手動換行會照樣保留，從 PDF 貼來、每行都斷開的文字要先整理（或把 `KEEP_SOFT_BREAKS` 設成 `False`）；要保留字型區別，就把 Word 裡的字型名稱加進 `FONT_CLASS_MAP`，內文主要字型不要加；Word 套用標題 1 時游標停在該行即可，只反白部分文字可能只套成字元樣式；也留意長得像的字元，例如把注音符號 `ㄧ`（U+3127）誤打成數字「一」。

---

## Configuration (`config.py`)

All behavior is controlled from a single `CONFIG` dictionary — no need to touch parser/builder code for routine adjustments:

| Key | Purpose |
|---|---|
| `IMAGE_PROCESSING_ENABLE`, `IMAGE_OUTPUT_FORMAT`, `IMAGE_JPEG_QUALITY`, `IMAGE_RESIZE_ENABLE`, `IMAGE_MAX_SIDE`, `IMAGE_CONVERT_SRGB`, `IMAGE_HEIC_CONVERT`, `IMAGE_AUTO_ROTATE` | Image processing pipeline toggles/parameters |
| `TEXT_PUNCTUATION_CONVERT` and related `TEXT_CONVERT_*` keys | Half-width → full-width punctuation conversion rules (global, not per language). `TEXT_CONVERT_COMMA` / `_PERIOD` / `_QUOTES` toggle individual symbols; `! ? ; : ( )` have no individual key and follow the master switch. `TEXT_SMART_NUMERIC_EXEMPT` protects decimals, thousands separators and times/ratios. `TEXT_CONVERT_PERIOD = False` keeps every half-width period in the manuscript, so check it per book |
| `convert_chinese_enable`, `convert_chinese_mode` | Optional OpenCC conversion applied to body text by `utils/text_cleaner.py` (`clean_text()`), off by default; applies to every language when on. `convert_chinese_mode` (`t2s` / `s2t` / `t2tw`) is also the default mode of the Chinese variant converter panel |
| `CHAPTER_TITLE_TRUNCATE`, `chapter_title_split_char` | Optional keys read by `docx_parser.py`: keep only the heading text before the split character. Neither is in the default `config.py`, so titles are used in full |
| `CHAPTER_TITLE_EXTRACT_MODE`, `CHAPTER_TITLE_SPLIT_CHAR`, `CHAPTER_TITLE_MAX_LENGTH` | Present in `config.py` but not currently read by any code |
| `CHAPTER_SPLIT_BY_H1` | Reserved for a future `separate.py` config-driven mode; not currently read by any code |
| `PARAGRAPH_ALIGN_ENABLE` | Read Word paragraph alignment (left / center / right) and write it as `text-align` (default `True`) |
| `KEEP_SOFT_BREAKS` | Keep manual line breaks in body paragraphs as `<br/>` (default `True`) |
| `FONT_CLASS_MAP` | Word East Asian font name → CSS class defined in `raw.css` (`font-kai`, `font-fangsong`, `font-ming`, `font-hei`). The default enables the Kai names only |
| `INLINE_GLYPH_MAX_PT` | Size limit in points for treating an inline body image as a glyph (default `24`; `0` disables) |
| `TABLE_DROP_DUPLICATE_TITLE_ROW` | Drop a table's first row when it is a single merged cell repeating the preceding Heading 1 (default `True`; read with `config.get`, so it need not appear in `config.py`) |
| `DEFAULT_INPUT_DIR`, `DEFAULT_OUTPUT_DIR`, `DEFAULT_OUTPUT_FILENAME` | Default paths for the CLI only (the web app's output folder is hardcoded in `output_utils.py`) |
| `PROOFREAD_DIR`, `cc_output_dir` | Folders used by the proofreading helper and the Chinese variant converter panel |
| `BOOK_LANGUAGE` | Default book language code; must be a key of `LANGUAGE_PROFILES`. The web UI overrides it per request |
| `LANGUAGE_PROFILES` | One entry per language: display name, front/back-matter wording and format strings, date format, fallback titles/text. Drives the web UI dropdown, the backend language whitelist, and `builder/epub_builder.py` |
| `enable_title_page`, `book_author`, `book_publisher`, `book_publish_year` | Title page settings (`book_author` is shared with the copyright page) |
| `enable_copyright_page`, `copyright_holder`, `copyright_publish_date`, `copyright_edition_number` | Copyright page settings |
| `enable_author_page`, `author_bio_text` | About-the-author page settings |

> `config.py` 是整個專案唯一的設定入口，日常調整幾乎都不用碰程式邏輯。表格列出目前所有的設定 key 跟用途，注意 `TEXT_CONVERT_PERIOD` 設成 `False` 會讓整份手稿的半形句點都不轉換，每本書要自己確認；`PARAGRAPH_ALIGN_ENABLE` 預設開啟；`TABLE_DROP_DUPLICATE_TITLE_ROW` 是用 `config.get` 讀的選填 key，不寫在 `config.py` 也預設為開啟。`KEEP_SOFT_BREAKS`、`FONT_CLASS_MAP`、`INLINE_GLYPH_MAX_PT` 分別控制手動換行、字型樣式與內文造字圖。`CHAPTER_SPLIT_BY_H1` 是保留欄位；`CHAPTER_TITLE_EXTRACT_MODE`、`CHAPTER_TITLE_SPLIT_CHAR`、`CHAPTER_TITLE_MAX_LENGTH` 目前也沒有程式讀取，章節標題使用完整文字。`LANGUAGE_PROFILES` 是多語言的核心：下拉選單、後端語系白名單、前後文頁面的所有文字都從這裡來，新增語言先在這裡加一筆。`convert_chinese_enable` 由 `text_cleaner.py` 的 `clean_text()` 讀取，預設關閉，開啟後不分語系都會轉換內文。網頁版的 EPUB 輸出資料夾不在 `config.py`，而是 `output_utils.py` 的 `OUTPUT_DIR`。

---

## Known Limitations

- **`.docx` is the only fully-supported format.** `.odt` only ever produces a single chapter (no chapter splitting, no image-width-ratio calculation). `.md` and `.txt` are also always single-chapter, with no heading hierarchy beyond a single title line.
- **Tables are converted, but large ones are shown inconsistently by mobile readers.** Observed on a real book (six appendix tables, the largest 220 rows × 6 columns): the iOS reader used for testing (QQ閱讀) shrank a table that did not fit on one screen until the text was unreadable and rendered the chapter holding the 220-row table as blank, while the smaller table chapters displayed normally; one Android reader squeezed the columns of a 62 × 7 table with merged cells down to about one character wide. The EPUB passed XML parsing in every case, and a controlled test replacing the only non-BMP character in that chapter did not change the result, so the cause is unconfirmed. Splitting large tables or falling back to images are possible workarounds that are not implemented. Nested tables are skipped with a warning.
- **Some Word content is not read.** Only direct child runs of body paragraphs and table cells are read, so text in text boxes, ruby annotations, runs inside hyperlinks / tracked changes / content controls, footnotes, headers and footers, and automatic list-numbering labels never reaches the EPUB (a paragraph inside a paragraph frame is an ordinary paragraph and is read).
- **Heading 1 keeps text only.** Images and line breaks inside a Heading 1 paragraph are not reproduced, paragraph alignment is not applied to it, and content before the first Heading 1 is not placed in any chapter (a warning is printed).
- **Body text outside table cells is not HTML-escaped.** A manuscript containing `&`, `<` or `>` in running text would produce invalid XHTML (table cells and the front/back-matter pages are escaped).
- **Font styles exist only in `raw.css`.** Single-article templates (`minimal`/`quote`/`interleaved`/`rich`) do not define the font classes, so mapped fonts have no effect there (glyph images are sized correctly in every template). Larger body images are sized by page proportion and have no `alt` attribute. Font detection reads the East Asian font set on the text or its styles, not theme or document-default fonts.
- **Text-wrapped ("floating") images are not reliably supported.** Only inline images (anchored directly in the text flow) parse correctly with guaranteed order; floating/anchored images may parse out of their intended visual position. A picture whose relationship points to a missing file (target `NULL`) makes `python-docx` fail when opening the document.
- **Single page-layout assumption.** Image display-width calculation assumes the whole document uses one consistent page/margin setup; a manuscript that switches page orientation or margins mid-document will produce inaccurate image sizing for the affected sections.
- **The split/merge proofreading tool only supports `.docx`.** Files of any other extension in the proofreading folder will abort the merge with an error rather than being processed.
- **Only zh-TW and zh-CN have language profiles.** The language choice changes metadata, page wording and date format only. Typography (`raw.css`, e.g. the Chinese first-line indent) and punctuation conversion are not language-aware yet, so a non-Chinese manuscript would still get Chinese typography and full-width punctuation. The `docx_parser.py` fallback chapter title has not been checked against the profiles.
- **Quote conversion is not language-aware.** `TEXT_CONVERT_QUOTES` turns straight `"…"` into `「…」`, which is the Traditional Chinese convention; Simplified Chinese normally uses `“…”`. It only affects straight quotes, so manuscripts that already contain curly quotes (typical for Word/LibreOffice auto-correct) are not touched.
- **The CLI cannot set language or front/back matter.** With the default `config.py`, `enable_title_page` and `enable_copyright_page` are on while `book_author`, `copyright_holder` and `copyright_publish_date` are empty, so a multi-chapter book built from the command line gets title/copyright pages with blank fields unless you fill those keys in `config.py` or switch the pages off. Single-article output ignores these pages anyway.
- **Cover page may be followed by a near-blank page on some readers at narrow/small screen sizes.** This is a known, accepted limitation, not a bug in the stylesheet: it traces back to the well-documented "100vh lies on mobile" CSS quirk (the viewport-height unit can report more space than is actually visible once a reader's own UI chrome is accounted for), and the usual modern fixes (`svh`/`dvh` units, the `:has()` selector) are not usable here because EPUBCheck's CSS validator — required to pass for Apple Books/B&N/Kobo/OverDrive distribution — rejects them as parse errors. `raw.css` uses a `96vh` safety margin as a partial mitigation; a worse-but-safe value can be tuned further if needed, but a small residual risk on some readers is accepted rather than invested in further.

> 目前只有 `.docx` 是完整支援的格式；`.odt`/`.md`/`.txt` 都只能產出單一章節，功能明顯陽春。Word 表格會轉成 HTML 表格，但大表格在手機閱讀器上的表現不一致：實測一本真實書籍（附錄 6 個表格，最大 220 列 × 6 欄），測試用的 iOS 閱讀器（QQ閱讀）把放不進一頁的表格縮到字無法閱讀，並把含 220 列表格的章節顯示成空白，較小的表格章節卻都正常，某個 Android 閱讀器則把 62 × 7 且含合併儲存格的表格欄寬擠成約一個字寬；EPUB 本身 XML 解析沒有問題，換掉該章唯一的非 BMP 字元的對照測試也沒有改變結果，原因尚未確認；切分大表格或改用圖片是可能的做法，目前都沒有實作；巢狀表格會略過並印出警告。有些 Word 內容讀不到：文字方塊、注音（ruby）、超連結／修訂／內容控制項裡的文字、註腳、頁首頁尾與自動編號的號碼（只讀段落與儲存格的直接 run，段落框架 `framePr` 裡的段落則當一般段落讀取）。第一個標題 1 之前的內容不會進任何章節（會印警告）。表格以外的內文文字沒有做 HTML 跳脫，手稿內文若含 `&`、`<`、`>` 會產生不合法的 XHTML。字型樣式只定義在 `raw.css`，單篇文章版型沒有，字型對應在那裡不會生效（造字圖在所有版型都能正常縮放）；造字以外的內文圖片依版面比例決定大小，沒有 `alt` 屬性；字型判斷只看文字或樣式上指定的中文字型，不看佈景主題與文件預設字型；標題 1 裡的圖片與換行不會保留，也不套用對齊。壞掉的圖片關聯（目標為 `NULL`）會讓 `python-docx` 開檔失敗。文繞圖也無法保證正確順序。圖片比例計算假設全文只有一種版面設定。分割/合併校對工具目前只吃 `.docx`。目前只有 zh-TW 與 zh-CN 有語言 Profile，選語言只影響語言標籤、前後文頁面文字與日期格式；排版（`raw.css` 的中文首行縮排等）跟標點轉換都還不分語言，所以非中文手稿仍會套用中文排版與全形標點，`docx_parser.py` 的備用章節標題也還沒對照過 Profile。引號轉換固定輸出 `「…」`，簡體慣例是 `“…”`，但它只處理半形直引號，Word／LibreOffice 自動校正過的彎引號不會被動到。CLI 沒有語言與前後置頁面的參數：預設 `config.py` 啟用書名頁與版權頁，但作者、版權所有人、出版日期都是空字串，用 CLI 轉多章節書籍時這些頁面會有空白欄位，需要自己填 `config.py` 或關掉開關。封面在部分閱讀器的小螢幕模式下，後面可能會多出一頁幾乎空白的頁面——這是已知且接受的限制，根源是行動裝置上知名的「100vh 計算偏差」問題，而業界標準解法（`svh`/`dvh` 單位、`:has()` 選擇器）這裡都用不了，因為 EPUBCheck（上架 Apple/B&N/Kobo/OverDrive 必須通過的驗證工具）會直接判定這些較新的 CSS 語法錯誤。目前用 `96vh` 留一點安全邊界做部分緩解，數值還可以再調整，但已經決定不再為了這個小問題繼續投入。

---

## Roadmap

- Multi-language expansion, one language per stage — stage 1 (Simplified Chinese page templates) is code-complete and awaiting real-book testing; next up is a Latin-script language (English), which needs per-language punctuation rules and CSS typography. See `多語系擴充架構規劃.md` for the plan and progress log.
- Large-table handling for mobile readers (split into smaller tables, or an image fallback) — an idea only, not implemented; see Known Limitations
- Font styles for the single-article templates — not implemented
- Alt text for larger body images (read from Word's alt text when present) — an idea only, not implemented
- `.odt` chapter-splitting + image-ratio support (likely via a LibreOffice headless docx round-trip rather than hand-rolled ODF writing)

> 未來可能的擴充方向：多語言擴充（一種語言為一個階段，階段一的簡體中文頁面範本程式已完成、等待實際產書測試，下一個預計是拉丁字母語系的英文，需要先處理分語言的標點規則與 CSS 排版，規劃與進度見 `多語系擴充架構規劃.md`）、手機閱讀器的大表格處理（切成小表格或改用圖片，只是想法、尚未實作）、單篇文章版型補上字型樣式、較大內文圖片的替代文字（皆尚未實作）、補齊 `.odt` 的章節切分跟圖片比例功能（規劃走 LibreOffice headless 轉檔的路線）。

---

## License

Released under the MIT License — see `LICENSE`. You're welcome to use, modify, and redistribute this project.

> 採用 MIT 授權（詳見 `LICENSE`），歡迎自由引用、修改、轉發。