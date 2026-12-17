import io
import os
import sys
import json
import shutil
import sqlite3
import zipfile
import tarfile
import subprocess
from pathlib import Path

# ==========================================
# КАТЕГОРИИ ФОРМАТОВ
# ==========================================
AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".amr", ".wma", ".opus", ".aiff"}
VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".ts", ".flv", ".3gp", ".wmv", ".gif"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".ico", ".heic", ".heif", ".avif", ".jfif", ".tga"}
DATA_EXT = {".csv", ".json", ".xlsx", ".xls", ".xml", ".yaml", ".yml", ".toml", ".parquet", ".ods", ".vcf"}
DOC_EXT = {".docx", ".txt", ".md", ".html", ".htm"}
SUB_EXT = {".srt", ".vtt"}
ARCHIVE_EXT = {".zip", ".tar", ".gz", ".tgz"}
FONT_EXT = {".ttf", ".otf", ".woff", ".woff2"}
EBOOK_EXT = {".epub", ".fb2"}


def get_ffmpeg() -> str:
    """Возвращает путь к ffmpeg (из системы или из imageio-ffmpeg)."""
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def ensure_rgb(img):
    if img.mode in ("RGBA", "LA", "P"):
        return img.convert("RGB")
    return img


# ==========================================
# 1. АУДИО, ВИДЕО И GIF (FFmpeg)
# ==========================================
def convert_media(inp: str, out: str):
    ff = get_ffmpeg()
    ext_out = Path(out).suffix.lower()
    if ext_out == ".gif":
        cmd = [ff, "-y", "-i", inp, "-vf", "fps=12,scale=640:-1:flags=lanczos", out]
    elif Path(inp).suffix.lower() == ".gif" and ext_out == ".mp4":
        cmd = [ff, "-y", "-i", inp, "-movflags", "faststart", "-pix_fmt", "yuv420p", out]
    else:
        cmd = [ff, "-y", "-i", inp, out]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True, f"Медиа конвертировано: {out}"


# ==========================================
# 2. ИЗОБРАЖЕНИЯ (Pillow + HEIF)
# ==========================================
def convert_image(inp: str, out: str):
    from PIL import Image
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass

    ext_out = Path(out).suffix.lower()
    with Image.open(inp) as img:
        if ext_out in {".jpg", ".jpeg", ".pdf", ".bmp", ".jfif"}:
            img = ensure_rgb(img)
        if ext_out == ".pdf" and getattr(img, "n_frames", 1) > 1:
            frames = []
            for i in range(img.n_frames):
                img.seek(i)
                frames.append(ensure_rgb(img.copy()))
            frames[0].save(out, save_all=True, append_images=frames[1:])
        else:
            img.save(out)
    return True, f"Изображение конвертировано: {out}"


# ==========================================
# 3. ВЕКТОР: SVG -> PDF / PNG / JPG / DXF
# ==========================================
def convert_svg(inp: str, out: str):
    ext_out = Path(out).suffix.lower()

    if ext_out == ".dxf":
        inkscape = shutil.which("inkscape") or r"C:\Program Files\Inkscape\bin\inkscape.exe"
        if not os.path.exists(inkscape):
            return False, "Для SVG -> DXF нужен Inkscape: winget install Inkscape.Inkscape"
        subprocess.run([inkscape, inp, "--export-type=dxf", f"--export-filename={out}"], check=True)
        return True, f"SVG конвертирован в DXF: {out}"

    from svglib.svglib import svg2rlg
    from reportlab.graphics import renderPDF
    import pypdfium2 as pdfium

    drawing = svg2rlg(inp)
    if drawing is None:
        return False, "Не удалось прочитать SVG."

    if ext_out == ".pdf":
        renderPDF.drawToFile(drawing, out)
    elif ext_out in {".png", ".jpg", ".jpeg", ".webp"}:
        buf = io.BytesIO()
        renderPDF.drawToFile(drawing, buf)
        buf.seek(0)
        pdf = pdfium.PdfDocument(buf)
        img = pdf[0].render(scale=3.0).to_pil()
        if ext_out in {".jpg", ".jpeg"}:
            img = ensure_rgb(img)
        img.save(out)
        pdf.close()
    else:
        return False, f"Конвертация .svg -> {ext_out} не поддерживается."
    return True, f"SVG конвертирован: {out}"


# ==========================================
# 4. PDF -> PNG / JPG / WEBP / DOCX / TXT / MD / HTML
# ==========================================
def convert_pdf(inp: str, out: str):
    ext_out = Path(out).suffix.lower()

    if ext_out in {".png", ".jpg", ".jpeg", ".webp"}:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(inp)
        if len(pdf) == 1:
            img = pdf[0].render(scale=3.0).to_pil()
            if ext_out in {".jpg", ".jpeg"}:
                img = ensure_rgb(img)
            img.save(out)
        else:
            base, ext = os.path.splitext(out)
            for i, page in enumerate(pdf, start=1):
                img = page.render(scale=3.0).to_pil()
                if ext_out in {".jpg", ".jpeg"}:
                    img = ensure_rgb(img)
                img.save(f"{base}_page_{i}{ext}")
        pdf.close()
        return True, f"PDF конвертирован в картинки: {out}"

    if ext_out == ".docx":
        from pdf2docx import Converter
        cv = Converter(inp)
        cv.convert(out)
        cv.close()
        return True, f"PDF конвертирован в DOCX: {out}"

    if ext_out in {".txt", ".md", ".html"}:
        from pypdf import PdfReader
        reader = PdfReader(inp)
        text = "\n\n".join((p.extract_text() or "") for p in reader.pages)
        if ext_out == ".html":
            text = f"<!DOCTYPE html><html><meta charset='utf-8'><body><pre>{text}</pre></body></html>"
        Path(out).write_text(text, encoding="utf-8")
        return True, f"Текст из PDF сохранён: {out}"

    return False, f"Конвертация .pdf -> {ext_out} не поддерживается."


def pdf_split(inp: str, out_dir: str):
    from pypdf import PdfReader, PdfWriter
    os.makedirs(out_dir, exist_ok=True)
    reader = PdfReader(inp)
    for i, page in enumerate(reader.pages, start=1):
        writer = PdfWriter()
        writer.add_page(page)
        with open(os.path.join(out_dir, f"page_{i}.pdf"), "wb") as f:
            writer.write(f)
    return True, f"PDF разделён на {len(reader.pages)} стр. в папку: {out_dir}"


def pdf_merge(files: list, out: str):
    from pypdf import PdfWriter
    writer = PdfWriter()
    for f in files:
        writer.append(f)
    writer.write(out)
    writer.close()
    return True, f"PDF объединены в: {out}"


# ==========================================
# 5. ДОКУМЕНТЫ И ЭЛЕКТРОННЫЕ КНИГИ
# ==========================================
def convert_document(inp: str, out: str):
    from docx import Document
    import markdown
    from bs4 import BeautifulSoup

    ext_in = Path(inp).suffix.lower()
    ext_out = Path(out).suffix.lower()

    # LibreOffice для сложных связок в PDF
    if ext_out == ".pdf" and ext_in in {".docx", ".pptx", ".odt"}:
        lo = shutil.which("soffice") or r"C:\Program Files\LibreOffice\program\soffice.exe"
        if os.path.exists(lo):
            subprocess.run([lo, "--headless", "--convert-to", "pdf", "--outdir", str(Path(out).parent), inp], check=True)
            return True, f"Конвертировано в PDF через LibreOffice: {out}"
        return False, "Для DOCX/PPTX -> PDF установи LibreOffice: winget install TheDocumentFoundation.LibreOffice"

    if ext_in == ".docx" and ext_out in {".txt", ".md", ".html"}:
        doc = Document(inp)
        text = "\n\n".join(p.text for p in doc.paragraphs)
        if ext_out == ".html":
            body = "".join(f"<p>{p.text}</p>" for p in doc.paragraphs)
            text = f"<!DOCTYPE html><html><meta charset='utf-8'><body>{body}</body></html>"
        Path(out).write_text(text, encoding="utf-8")
        return True, f"DOCX конвертирован: {out}"

    if ext_in in {".txt", ".md", ".html", ".htm"} and ext_out == ".docx":
        raw = Path(inp).read_text(encoding="utf-8", errors="ignore")
        if ext_in in {".html", ".htm"}:
            raw = BeautifulSoup(raw, "html.parser").get_text("\n")
        doc = Document()
        for line in raw.splitlines():
            doc.add_paragraph(line)
        doc.save(out)
        return True, f"Документ создан: {out}"

    if ext_in == ".md" and ext_out == ".html":
        html = markdown.markdown(Path(inp).read_text(encoding="utf-8"), extensions=["tables", "fenced_code"])
        Path(out).write_text(f"<!DOCTYPE html><html><meta charset='utf-8'><body>{html}</body></html>", encoding="utf-8")
        return True, f"MD -> HTML: {out}"

    if ext_in in {".html", ".htm"} and ext_out in {".txt", ".md"}:
        soup = BeautifulSoup(Path(inp).read_text(encoding="utf-8", errors="ignore"), "html.parser")
        Path(out).write_text(soup.get_text("\n"), encoding="utf-8")
        return True, f"HTML -> {ext_out}: {out}"

    if ext_in == ".txt" and ext_out == ".pdf":
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4
        c = canvas.Canvas(out, pagesize=A4)
        _, h = A4
        y = h - 40
        for line in Path(inp).read_text(encoding="utf-8", errors="ignore").splitlines():
            if y < 40:
                c.showPage()
                y = h - 40
            c.drawString(40, y, line[:100])
            y -= 14
        c.save()
        return True, f"TXT -> PDF: {out}"

    return False, f"Связка {ext_in} -> {ext_out} не поддерживается."


def convert_ebook(inp: str, out: str):
    from bs4 import BeautifulSoup
    ext_in = Path(inp).suffix.lower()
    ext_out = Path(out).suffix.lower()
    text = ""
    if ext_in == ".epub":
        from ebooklib import epub, ITEM_DOCUMENT
        book = epub.read_epub(inp)
        chunks = []
        for item in book.get_items_of_type(ITEM_DOCUMENT):
            chunks.append(BeautifulSoup(item.get_body_content(), "html.parser").get_text("\n"))
        text = "\n\n".join(chunks)
    elif ext_in == ".fb2":
        soup = BeautifulSoup(Path(inp).read_text(encoding="utf-8", errors="ignore"), "xml")
        text = soup.get_text("\n")

    if ext_out == ".txt":
        Path(out).write_text(text, encoding="utf-8")
        return True, f"Книга -> TXT: {out}"
    return False, f"Конвертация {ext_in} -> {ext_out} пока не поддерживается."


# ==========================================
# 6. ТАБЛИЦЫ, ДАННЫЕ И SQLITE
# ==========================================
def convert_data(inp: str, out: str):
    import pandas as pd
    ext_in = Path(inp).suffix.lower()
    ext_out = Path(out).suffix.lower()

    # YAML / TOML / JSON прямые связки
    if ext_in in {".yaml", ".yml", ".toml", ".json"} and ext_out in {".yaml", ".yml", ".toml", ".json"}:
        import yaml, toml
        raw = Path(inp).read_text(encoding="utf-8")
        if ext_in == ".json":
            obj = json.loads(raw)
        elif ext_in in {".yaml", ".yml"}:
            obj = yaml.safe_load(raw)
        else:
            obj = toml.loads(raw)

        if ext_out == ".json":
            Path(out).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        elif ext_out in {".yaml", ".yml"}:
            Path(out).write_text(yaml.safe_dump(obj, allow_unicode=True, sort_keys=False), encoding="utf-8")
        else:
            Path(out).write_text(toml.dumps(obj), encoding="utf-8")
        return True, f"Данные конвертированы: {out}"

    # XML <-> JSON
    if ext_in == ".xml" and ext_out == ".json":
        import xmltodict
        obj = xmltodict.parse(Path(inp).read_text(encoding="utf-8"))
        Path(out).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        return True, f"XML -> JSON: {out}"
    if ext_in == ".json" and ext_out == ".xml":
        import xmltodict
        obj = json.loads(Path(inp).read_text(encoding="utf-8"))
        Path(out).write_text(xmltodict.unparse({"root": obj}, pretty=True), encoding="utf-8")
        return True, f"JSON -> XML: {out}"

    # Табличные форматы через pandas
    if ext_in == ".csv":
        df = pd.read_csv(inp)
    elif ext_in == ".json":
        df = pd.read_json(inp)
    elif ext_in in {".xlsx", ".xls", ".ods"}:
        df = pd.read_excel(inp)
    elif ext_in == ".parquet":
        df = pd.read_parquet(inp)
    elif ext_in == ".xml":
        df = pd.read_xml(inp)
    elif ext_in == ".vcf":
        rows, cur = [], {}
        for line in Path(inp).read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("FN:"):
                cur["name"] = line[3:]
            elif line.startswith("TEL"):
                cur["phone"] = line.split(":", 1)[-1]
            elif line.startswith("END:VCARD") and cur:
                rows.append(cur)
                cur = {}
        df = pd.DataFrame(rows)
    else:
        return False, f"Неподдерживаемый входной формат: {ext_in}"

    if ext_out == ".csv":
        df.to_csv(out, index=False, encoding="utf-8-sig")
    elif ext_out == ".json":
        df.to_json(out, orient="records", force_ascii=False, indent=2)
    elif ext_out in {".xlsx", ".ods"}:
        df.to_excel(out, index=False)
    elif ext_out == ".parquet":
        df.to_parquet(out, index=False)
    elif ext_out == ".xml":
        df.to_xml(out, index=False)
    else:
        return False, f"Неподдерживаемый выходной формат: {ext_out}"
    return True, f"Таблица конвертирована: {out}"


def convert_sqlite(inp: str, out: str):
    import pandas as pd
    ext_out = Path(out).suffix.lower()
    conn = sqlite3.connect(inp)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    if not tables:
        conn.close()
        return False, "В базе SQLite нет таблиц."
    base, ext = os.path.splitext(out)
    for t in tables:
        df = pd.read_sql_query(f"SELECT * FROM '{t}'", conn)
        target = out if len(tables) == 1 else f"{base}_{t}{ext}"
        if ext_out == ".csv":
            df.to_csv(target, index=False, encoding="utf-8-sig")
        elif ext_out == ".xlsx":
            df.to_excel(target, index=False)
        elif ext_out == ".json":
            df.to_json(target, orient="records", force_ascii=False, indent=2)
    conn.close()
    return True, f"Экспортировано таблиц: {len(tables)}"


# ==========================================
# 7. СУБТИТРЫ (SRT <-> VTT <-> TXT)
# ==========================================
def convert_subtitles(inp: str, out: str):
    ext_in = Path(inp).suffix.lower()
    ext_out = Path(out).suffix.lower()
    text = Path(inp).read_text(encoding="utf-8", errors="ignore")
    if ext_in == ".srt" and ext_out == ".vtt":
        out_text = "WEBVTT\n\n" + text.replace(",", ".")
    elif ext_in == ".vtt" and ext_out == ".srt":
        out_text = text.replace("WEBVTT", "").strip().replace(".", ",")
    elif ext_out == ".txt":
        lines = [l for l in text.splitlines() if "-->" not in l and not l.strip().isdigit() and l.strip() != "WEBVTT"]
        out_text = "\n".join(lines)
    else:
        return False, f"Связка {ext_in} -> {ext_out} не поддерживается."
    Path(out).write_text(out_text, encoding="utf-8")
    return True, f"Субтитры конвертированы: {out}"


# ==========================================
# 8. ПРЕЗЕНТАЦИИ (PPTX -> TXT / PDF) И ШРИФТЫ
# ==========================================
def convert_pptx(inp: str, out: str):
    ext_out = Path(out).suffix.lower()
    if ext_out == ".txt":
        from pptx import Presentation
        prs = Presentation(inp)
        lines = []
        for i, slide in enumerate(prs.slides, start=1):
            lines.append(f"--- Слайд {i} ---")
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    lines.append(shape.text.strip())
        Path(out).write_text("\n".join(lines), encoding="utf-8")
        return True, f"PPTX -> TXT: {out}"
    if ext_out == ".pdf":
        return convert_document(inp, out)
    return False, f"Конвертация .pptx -> {ext_out} не поддерживается."


def convert_font(inp: str, out: str):
    from fontTools.ttLib import TTFont
    font = TTFont(inp)
    ext_out = Path(out).suffix.lower()
    if ext_out == ".woff":
        font.flavor = "woff"
    elif ext_out == ".woff2":
        font.flavor = "woff2"
    else:
        font.flavor = None
    font.save(out)
    return True, f"Шрифт конвертирован: {out}"


# ==========================================
# 9. АРХИВЫ И ПАПКИ
# ==========================================
def convert_archive(inp: str, out: str):
    ext_out = Path(out).suffix.lower()
    if os.path.isdir(inp):
        if ext_out == ".zip":
            shutil.make_archive(os.path.splitext(out)[0], "zip", inp)
            return True, f"Папка упакована в ZIP: {out}"
        if ext_out == ".pdf":
            from PIL import Image
            imgs = []
            for name in sorted(os.listdir(inp)):
                p = os.path.join(inp, name)
                if Path(p).suffix.lower() in IMAGE_EXT:
                    imgs.append(ensure_rgb(Image.open(p)))
            if not imgs:
                return False, "В папке нет изображений."
            imgs[0].save(out, save_all=True, append_images=imgs[1:])
            return True, f"Все фото собраны в PDF: {out}"

    tmp_dir = inp + "_extracted_tmp"
    os.makedirs(tmp_dir, exist_ok=True)
    try:
        shutil.unpack_archive(inp, tmp_dir)
        fmt = "zip" if ext_out == ".zip" else "gztar" if ext_out in {".gz", ".tgz"} else "tar"
        shutil.make_archive(os.path.splitext(out)[0], fmt, tmp_dir)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return True, f"Архив перепакован: {out}"


# ==========================================
# АВТОМАТИЧЕСКИЙ МАРШРУТИЗАТОР
# ==========================================
def auto_convert(input_path: str, target_ext: str):
    if target_ext.lower() == "split" and Path(input_path).suffix.lower() == ".pdf":
        ok, msg = pdf_split(input_path, input_path + "_pages")
        print(("[OK] " if ok else "[ERR] ") + msg)
        return

    if not os.path.exists(input_path):
        print(f"[ERR] Файл или папка не найдены: {input_path}")
        return

    target_ext = target_ext.lower()
    if not target_ext.startswith("."):
        target_ext = "." + target_ext

    base, ext_in = os.path.splitext(input_path)
    ext_in = ext_in.lower()
    output_path = f"{base}_converted{target_ext}"

    try:
        if os.path.isdir(input_path):
            ok, msg = convert_archive(input_path, output_path)
        elif ext_in in (AUDIO_EXT | VIDEO_EXT) and target_ext in (AUDIO_EXT | VIDEO_EXT):
            ok, msg = convert_media(input_path, output_path)
        elif ext_in == ".svg" and target_ext in {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".dxf"}:
            ok, msg = convert_svg(input_path, output_path)
        elif ext_in in IMAGE_EXT and (target_ext in IMAGE_EXT or target_ext == ".pdf"):
            ok, msg = convert_image(input_path, output_path)
        elif ext_in == ".pdf" and target_ext in {".png", ".jpg", ".jpeg", ".webp", ".docx", ".txt", ".md", ".html"}:
            ok, msg = convert_pdf(input_path, output_path)
        elif ext_in in {".db", ".sqlite", ".sqlite3"} and target_ext in {".csv", ".xlsx", ".json"}:
            ok, msg = convert_sqlite(input_path, output_path)
        elif ext_in in DATA_EXT and target_ext in DATA_EXT:
            ok, msg = convert_data(input_path, output_path)
        elif ext_in in DOC_EXT and target_ext in (DOC_EXT | {".pdf"}):
            ok, msg = convert_document(input_path, output_path)
        elif ext_in in EBOOK_EXT and target_ext == ".txt":
            ok, msg = convert_ebook(input_path, output_path)
        elif ext_in in SUB_EXT and target_ext in (SUB_EXT | {".txt"}):
            ok, msg = convert_subtitles(input_path, output_path)
        elif ext_in == ".pptx" and target_ext in {".txt", ".pdf"}:
            ok, msg = convert_pptx(input_path, output_path)
        elif ext_in in FONT_EXT and target_ext in FONT_EXT:
            ok, msg = convert_font(input_path, output_path)
        elif ext_in in ARCHIVE_EXT and target_ext in ARCHIVE_EXT:
            ok, msg = convert_archive(input_path, output_path)
        else:
            ok, msg = False, f"Нет правила для конвертации {ext_in} -> {target_ext}"
    except ModuleNotFoundError as e:
        ok, msg = False, f"Не установлена библиотека '{e.name}'. Установи её через pip install {e.name}"
    except Exception as e:
        ok, msg = False, f"Ошибка: {e}"

    print(("[OK] " if ok else "[ERR] ") + msg)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1].lower() == "merge":
        ok, msg = pdf_merge(sys.argv[2:-1], sys.argv[-1])
        print(("[OK] " if ok else "[ERR] ") + msg)
    elif len(sys.argv) == 3:
        auto_convert(sys.argv[1], sys.argv[2])
    else:
        print("Использование:")
        print("  python converter.py <файл_или_папка> <формат>")
        print("  python converter.py file.pdf split")
        print("  python converter.py merge a.pdf b.pdf out.pdf")
        inp = input("\nПуть к файлу или папке: ").strip('" ')
        fmt = input("Целевой формат (mp3, png, pdf, docx, dxf, csv, json, zip, split...): ").strip()
        auto_convert(inp, fmt)
