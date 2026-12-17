# Universal File Converter (`converter.py`)

Универсальный консольный конвертер файлов на Python, объединяющий работу с аудио, видео, изображениями, векторной графикой, PDF, документами, электронными книгами, таблицами, базами данных, субтитрами, презентациями, шрифтами и архивами.

## Поддерживаемые форматы

* **Аудио и видео:** `mp3`, `wav`, `ogg`, `m4a`, `flac`, `aac`, `amr`, `wma`, `opus`, `aiff`, `mp4`, `mkv`, `avi`, `mov`, `webm`, `ts`, `flv`, `3gp`, `wmv`, `gif` (включая извлечение звука из видео и `mp4 ↔ gif`).
* **Изображения:** `png`, `jpg`, `jpeg`, `webp`, `bmp`, `tiff`, `ico`, `heic`, `heif`, `avif`, `jfif`, `tga` → любые изображения или `pdf`.
* **Вектор:** `svg` → `pdf`, `png`, `jpg`, `webp`, `dxf` (для DXF нужен Inkscape).
* **PDF:** `pdf` → `png`, `jpg`, `webp`, `docx`, `txt`, `md`, `html`; разделение по страницам (`split`); объединение нескольких PDF в один (`merge`).
* **Документы и книги:** `docx`, `txt`, `md`, `html`, `pptx` → `txt`, `pdf` (через LibreOffice); `epub`, `fb2` → `txt`.
* **Таблицы и данные:** `csv`, `json`, `xlsx`, `xls`, `xml`, `yaml`, `toml`, `parquet`, `ods`, `vcf`.
* **Базы данных:** `sqlite` (`.db`, `.sqlite`, `.sqlite3`) → `csv`, `xlsx`, `json`.
* **Субтитры:** `srt` ↔ `vtt` → `txt`.
* **Шрифты:** `ttf` ↔ `otf` ↔ `woff` ↔ `woff2`.
* **Архивы и папки:** `zip`, `tar`, `gz`, `tgz`; упаковка папки в `zip` или сборка всех фото из папки в один `pdf`.

## Установка

```bash
git clone [https://github.com/adinat430/](https://github.com/adinat430/)<НАЗВАНИЕ_РЕПОЗИТОРИЯ>.git
cd <НАЗВАНИЕ_РЕПОЗИТОРИЯ>
pip install imageio-ffmpeg pillow pillow-heif pandas openpyxl pyarrow odfpy pyyaml toml xmltodict python-docx markdown pypdfium2 pypdf pdf2docx svglib reportlab python-pptx ebooklib beautifulsoup4 fonttools
