"""Operações locais de DOCX, PDF e XLSX, sempre restritas à pasta pessoal."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from ultron.plugins import PluginContext


class Plugin:
    @staticmethod
    def _path(value: str, context: PluginContext, exists: bool = True) -> Path:
        path = context.security.safe_user_path(value, allow_missing=not exists)
        if exists and not path.is_file():
            raise ValueError("O caminho informado não é um arquivo regular.")
        return path

    @staticmethod
    def _backup(path: Path, context: PluginContext) -> None:
        if path.exists():
            context.security.backup_file(path)

    @staticmethod
    def _atomic_save(workbook: Any, path: Path) -> None:
        temporary = path.with_name(f"{path.stem}.ultron-pending{path.suffix}")
        try:
            workbook.save(temporary)
            os.replace(temporary, path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def execute(self, command: str, parameters: dict[str, Any], context: PluginContext) -> dict[str, Any]:
        path_value = str(parameters.get("path", ""))
        if command == "documents.inspect":
            path = self._path(path_value, context)
            suffix = path.suffix.casefold()
            if suffix == ".docx":
                from docx import Document
                document = Document(path)
                paragraphs = [item.text for item in document.paragraphs if item.text.strip()]
                tables = [[cell.text for cell in row.cells] for table in document.tables for row in table.rows]
                preview = "\n".join(paragraphs[:80])
                if tables:
                    preview += "\nTabelas: " + json.dumps(tables[:20], ensure_ascii=False)[:5000]
                return {"ok": True, "message": f"DOCX: {len(paragraphs)} parágrafo(s), {len(tables)} linha(s) de tabela.", "preview": preview[:12000]}
            if suffix == ".pdf":
                from pypdf import PdfReader
                reader = PdfReader(str(path))
                if reader.is_encrypted:
                    raise ValueError("PDF protegido por senha não é aberto pelo plugin.")
                snippets = [(page.extract_text() or "") for page in reader.pages[:40]]
                return {"ok": True, "message": f"PDF: {len(reader.pages)} página(s); prévia das primeiras 40.", "preview": "\n".join(snippets)[:12000]}
            if suffix == ".xlsx":
                from openpyxl import load_workbook
                workbook = load_workbook(path, read_only=True, data_only=True)
                try:
                    sheets = []
                    for sheet in workbook.worksheets:
                        rows = [[cell for cell in row] for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 30), max_col=min(sheet.max_column, 12), values_only=True)]
                        sheets.append({"sheet": sheet.title, "rows": rows})
                    return {"ok": True, "message": f"XLSX: {len(workbook.sheetnames)} planilha(s): {', '.join(workbook.sheetnames)}.", "sheets": sheets}
                finally:
                    workbook.close()
            return {"ok": False, "message": "Formato não suportado. Use DOCX, PDF ou XLSX."}


        if command == "documents.docx_table":
            from docx import Document
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".docx":
                raise ValueError("O arquivo precisa ter extensão .docx.")
            try:
                headers = json.loads(str(parameters["headers_json"]))
                rows = json.loads(str(parameters["rows_json"]))
            except json.JSONDecodeError as exc:
                raise ValueError("headers_json ou rows_json inválido.") from exc
            if (
                not isinstance(headers, list) or not 1 <= len(headers) <= 12
                or not all(isinstance(value, str) and 0 < len(value) <= 200 for value in headers)
                or not isinstance(rows, list) or len(rows) > 100
                or any(
                    not isinstance(row, list) or len(row) != len(headers)
                    or any(not isinstance(value, str) or len(value) > 1000 for value in row)
                    for row in rows
                )
            ):
                raise ValueError("A tabela aceita de 1 a 12 cabeçalhos e até 100 linhas com colunas correspondentes.")
            document = Document(path)
            table = document.add_table(rows=1, cols=len(headers))
            table.style = "Table Grid"
            for index, value in enumerate(headers):
                cell = table.rows[0].cells[index]
                cell.text = value
                for run in cell.paragraphs[0].runs:
                    run.bold = True
            for row_values in rows:
                cells = table.add_row().cells
                for index, value in enumerate(row_values):
                    cells[index].text = value
            self._backup(path, context)
            self._atomic_save(document, path)
            return {"ok": True, "message": f"Tabela adicionada ao DOCX com {len(headers)} coluna(s) e {len(rows)} linha(s)."}

        if command == "documents.docx_format":
            from docx import Document
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.shared import Pt
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".docx":
                raise ValueError("O arquivo precisa ter extensão .docx.")
            document = Document(path)
            index = int(parameters["paragraph_index"])
            if not 0 <= index < len(document.paragraphs):
                raise ValueError(f"Índice de parágrafo inválido; documento possui {len(document.paragraphs)} parágrafo(s).")
            paragraph = document.paragraphs[index]
            style = parameters.get("style")
            allowed_styles = {"Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3", "Quote", "Intense Quote", "List Bullet", "List Number"}
            if style is not None:
                if style not in allowed_styles:
                    raise ValueError("Estilo de parágrafo não permitido.")
                paragraph.style = str(style)
            alignment = parameters.get("alignment")
            if alignment is not None:
                alignment_values = {
                    "left": WD_ALIGN_PARAGRAPH.LEFT,
                    "center": WD_ALIGN_PARAGRAPH.CENTER,
                    "right": WD_ALIGN_PARAGRAPH.RIGHT,
                    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                }
                if alignment not in alignment_values:
                    raise ValueError("Alinhamento inválido.")
                paragraph.alignment = alignment_values[str(alignment)]
            if not paragraph.runs:
                paragraph.add_run("")
            font_size = parameters.get("font_size")
            if font_size is not None and not 8 <= int(font_size) <= 48:
                raise ValueError("Tamanho da fonte deve ficar entre 8 e 48 pontos.")
            for run in paragraph.runs:
                if "bold" in parameters:
                    run.bold = bool(parameters["bold"])
                if "italic" in parameters:
                    run.italic = bool(parameters["italic"])
                if font_size is not None:
                    run.font.size = Pt(int(font_size))
            self._backup(path, context)
            self._atomic_save(document, path)
            return {"ok": True, "message": f"Formatação aplicada ao parágrafo {index}."}

        if command == "documents.docx_page_setup":
            from docx import Document
            from docx.enum.section import WD_ORIENT
            from docx.shared import Cm
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".docx":
                raise ValueError("O arquivo precisa ter extensão .docx.")
            margin = float(parameters.get("margin_cm", 2.54))
            if not 0.5 <= margin <= 5.0:
                raise ValueError("Margem deve ficar entre 0,5 e 5 cm.")
            document = Document(path)
            orientation = str(parameters["orientation"])
            for section in document.sections:
                if orientation == "landscape":
                    section.orientation = WD_ORIENT.LANDSCAPE
                    if section.page_width < section.page_height:
                        section.page_width, section.page_height = section.page_height, section.page_width
                elif orientation == "portrait":
                    section.orientation = WD_ORIENT.PORTRAIT
                    if section.page_width > section.page_height:
                        section.page_width, section.page_height = section.page_height, section.page_width
                else:
                    raise ValueError("Orientação deve ser portrait ou landscape.")
                section.top_margin = Cm(margin)
                section.bottom_margin = Cm(margin)
                section.left_margin = Cm(margin)
                section.right_margin = Cm(margin)
            self._backup(path, context)
            self._atomic_save(document, path)
            return {"ok": True, "message": f"Página configurada em {orientation}; margens de {margin:.2f} cm."}

        if command.startswith("documents.docx_"):
            from docx import Document
            path = self._path(path_value, context, exists=command != "documents.docx_create")
            if path.suffix.casefold() != ".docx":
                raise ValueError("O arquivo precisa ter extensão .docx.")
            if command == "documents.docx_create":
                self._backup(path, context)
                document = Document()
                document.add_heading(str(parameters["title"]), level=1)
                for paragraph in str(parameters["content"]).splitlines():
                    document.add_paragraph(paragraph)
                self._atomic_save(document, path)
                return {"ok": True, "message": f"Documento criado: {path}"}
            self._backup(path, context)
            document = Document(path)
            if command == "documents.docx_append":
                for paragraph in str(parameters["content"]).splitlines():
                    document.add_paragraph(paragraph)
                self._atomic_save(document, path)
                return {"ok": True, "message": "Conteúdo acrescentado ao DOCX."}
            needle = str(parameters["find"])
            replacement = str(parameters["replace"])
            changed = 0
            for paragraph in document.paragraphs:
                if needle in paragraph.text:
                    paragraph.text = paragraph.text.replace(needle, replacement)
                    changed += 1
            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        for paragraph in cell.paragraphs:
                            if needle in paragraph.text:
                                paragraph.text = paragraph.text.replace(needle, replacement)
                                changed += 1
            if not changed:
                return {"ok": False, "message": "Texto não encontrado; o backup foi preservado."}
            self._atomic_save(document, path)
            return {"ok": True, "message": f"Texto substituído em {changed} parágrafo(s)."}


        if command == "documents.xlsx_style":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".xlsx":
                raise ValueError("Use arquivos .xlsx.")
            from copy import copy
            from openpyxl import load_workbook
            from openpyxl.styles import Alignment, PatternFill
            from openpyxl.utils.cell import range_boundaries
            workbook = load_workbook(path)
            try:
                sheet_name = str(parameters["sheet"])
                if sheet_name not in workbook.sheetnames:
                    raise ValueError(f"Planilha não encontrada: {sheet_name}")
                bounds = range_boundaries(str(parameters["cell_range"]))
                if any(value is None for value in bounds):
                    raise ValueError("Intervalo de células inválido; use, por exemplo, A1:D20.")
                min_col, min_row, max_col, max_row = bounds
                if min_row < 1 or min_col < 1 or max_row < min_row or max_col < min_col:
                    raise ValueError("Intervalo de células inválido.")
                if (max_row - min_row + 1) * (max_col - min_col + 1) > 5000:
                    raise ValueError("Limite de 5000 células por operação.")
                font_color = parameters.get("font_color")
                fill_color = parameters.get("fill_color")
                for color in (font_color, fill_color):
                    if color is not None and not re.fullmatch(r"[0-9A-Fa-f]{6}", str(color)):
                        raise ValueError("Cores devem usar seis dígitos hexadecimais RGB, sem #.")
                horizontal = parameters.get("horizontal")
                if horizontal is not None and horizontal not in {"left", "center", "right", "justify"}:
                    raise ValueError("Alinhamento horizontal inválido.")
                number_format = parameters.get("number_format")
                if number_format is not None and (len(str(number_format)) > 80 or any(ord(char) < 32 for char in str(number_format))):
                    raise ValueError("Formato numérico inválido.")
                sheet = workbook[sheet_name]
                for row in sheet.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
                    for cell in row:
                        font = copy(cell.font)
                        if "bold" in parameters:
                            font.bold = bool(parameters["bold"])
                        if "italic" in parameters:
                            font.italic = bool(parameters["italic"])
                        if font_color:
                            font.color = "FF" + str(font_color).upper()
                        cell.font = font
                        if fill_color:
                            cell.fill = PatternFill(fill_type="solid", fgColor="FF" + str(fill_color).upper())
                        if horizontal:
                            alignment = copy(cell.alignment)
                            alignment.horizontal = str(horizontal)
                            cell.alignment = alignment
                        if number_format:
                            cell.number_format = str(number_format)
                self._backup(path, context)
                self._atomic_save(workbook, path)
                return {"ok": True, "message": f"Estilo aplicado a {sheet_name}!{parameters['cell_range']}."}
            finally:
                workbook.close()

        if command == "documents.xlsx_add_sheet":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".xlsx":
                raise ValueError("Use arquivos .xlsx.")
            from openpyxl import load_workbook
            name = str(parameters["name"]).strip()
            if not name or len(name) > 31 or any(char in name for char in "[]:*?/\\\\"):
                raise ValueError("Nome de planilha inválido; use até 31 caracteres.")
            workbook = load_workbook(path)
            try:
                if name in workbook.sheetnames:
                    raise ValueError("Já existe uma planilha com esse nome.")
                workbook.create_sheet(title=name)
                self._backup(path, context)
                self._atomic_save(workbook, path)
                return {"ok": True, "message": f"Planilha {name} adicionada."}
            finally:
                workbook.close()

        if command == "documents.xlsx_read":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".xlsx":
                raise ValueError("Use arquivos .xlsx.")
            from openpyxl import load_workbook
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                sheet_name = str(parameters.get("sheet") or workbook.sheetnames[0])
                if sheet_name not in workbook.sheetnames:
                    raise ValueError(f"Planilha não encontrada: {sheet_name}")
                sheet = workbook[sheet_name]
                rows = [[value for value in row] for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 60), max_col=min(sheet.max_column, 16), values_only=True)]
                return {"ok": True, "message": f"Prévia de {sheet_name}: {len(rows)} linha(s), até 16 colunas.", "rows": rows}
            finally:
                workbook.close()

        if command == "documents.xlsx_update":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".xlsx":
                raise ValueError("Use arquivos .xlsx.")
            try:
                matrix = json.loads(str(parameters["values_json"]))
            except json.JSONDecodeError as exc:
                raise ValueError("values_json inválido.") from exc
            if not isinstance(matrix, list) or not 1 <= len(matrix) <= 100 or any(not isinstance(row, list) or not 1 <= len(row) <= 30 for row in matrix):
                raise ValueError("A matriz deve conter de 1 a 100 linhas e até 30 colunas por linha.")
            from openpyxl import load_workbook
            from openpyxl.utils.cell import coordinate_to_tuple
            workbook = load_workbook(path)
            try:
                sheet_name = str(parameters["sheet"])
                if sheet_name not in workbook.sheetnames:
                    raise ValueError(f"Planilha não encontrada: {sheet_name}")
                row_start, column_start = coordinate_to_tuple(str(parameters["start_cell"]))
                for row_index, values in enumerate(matrix):
                    for column_index, value in enumerate(values):
                        if isinstance(value, (dict, list)) or (isinstance(value, str) and len(value) > 5000):
                            raise ValueError("Valores de célula inválidos ou grandes demais.")
                        if isinstance(value, str) and value.startswith("="):
                            raise ValueError("Fórmulas devem ser inseridas manualmente no Excel por segurança.")
                        workbook[sheet_name].cell(row_start + row_index, column_start + column_index, value)
                self._backup(path, context)
                self._atomic_save(workbook, path)
                return {"ok": True, "message": f"{sum(len(row) for row in matrix)} célula(s) atualizada(s) em {sheet_name}."}
            finally:
                workbook.close()


        if command == "documents.pdf_metadata":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".pdf":
                raise ValueError("Use arquivos .pdf.")
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError("PDF criptografado não suportado.")
            metadata = reader.metadata or {}
            allowed = ("Title", "Author", "Subject", "Keywords", "Creator", "Producer", "CreationDate", "ModDate")
            values = {key: str(metadata.get(f"/{key}", "")) for key in allowed if metadata.get(f"/{key}") is not None}
            return {"ok": True, "message": "Metadados do PDF lidos.", "metadata": values}

        if command == "documents.pdf_set_metadata":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".pdf":
                raise ValueError("Use arquivos .pdf.")
            try:
                metadata = json.loads(str(parameters["metadata_json"]))
            except json.JSONDecodeError as exc:
                raise ValueError("metadata_json inválido.") from exc
            allowed = {"Title", "Author", "Subject", "Keywords", "Creator"}
            if not isinstance(metadata, dict) or set(metadata) - allowed or any(not isinstance(value, str) or len(value) > 500 for value in metadata.values()):
                raise ValueError("Metadados permitidos: Title, Author, Subject, Keywords e Creator; até 500 caracteres.")
            from pypdf import PdfReader, PdfWriter
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError("PDF criptografado não suportado.")
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            base_metadata = {str(key): str(value) for key, value in (reader.metadata or {}).items() if isinstance(value, str)}
            base_metadata.update({f"/{key}": value for key, value in metadata.items()})
            writer.add_metadata(base_metadata)
            self._backup(path, context)
            temporary = path.with_name(f"{path.stem}.ultron-pending.pdf")
            try:
                with temporary.open("wb") as output:
                    writer.write(output)
                os.replace(temporary, path)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
            return {"ok": True, "message": "Metadados do PDF atualizados; backup anterior salvo."}

        if command == "documents.pdf_reorder":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".pdf":
                raise ValueError("Use arquivos .pdf.")
            try:
                order = json.loads(str(parameters["pages_json"]))
            except json.JSONDecodeError as exc:
                raise ValueError("pages_json inválido.") from exc
            from pypdf import PdfReader, PdfWriter
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError("PDF criptografado não suportado.")
            if (
                not isinstance(order, list) or len(order) != len(reader.pages)
                or any(isinstance(item, bool) or not isinstance(item, int) for item in order)
                or set(order) != set(range(1, len(reader.pages) + 1))
            ):
                raise ValueError("pages_json deve conter todas as páginas, uma única vez, em uma ordem válida.")
            writer = PdfWriter()
            for page_number in order:
                writer.add_page(reader.pages[page_number - 1])
            metadata = {str(key): str(value) for key, value in (reader.metadata or {}).items() if isinstance(value, str)}
            if metadata:
                writer.add_metadata(metadata)
            self._backup(path, context)
            temporary = path.with_name(f"{path.stem}.ultron-pending.pdf")
            try:
                with temporary.open("wb") as output:
                    writer.write(output)
                os.replace(temporary, path)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
            return {"ok": True, "message": "Ordem das páginas atualizada; backup anterior salvo."}

        if command == "documents.pdf_stamp":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".pdf":
                raise ValueError("Use arquivos .pdf.")
            text_value = str(parameters["text"]).strip()
            font_size = int(parameters["font_size"])
            page_number = int(parameters["page"])
            x = float(parameters["x"])
            y = float(parameters["y"])
            if not text_value or len(text_value) > 300 or not 6 <= font_size <= 72 or page_number < 0:
                raise ValueError("Texto, tamanho ou número de página inválido.")
            try:
                from io import BytesIO
                from pypdf import PdfReader, PdfWriter
                from reportlab.pdfgen import canvas
            except ImportError as exc:
                raise RuntimeError("Instale o extra documents com reportlab para inserir texto em PDF.") from exc
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError("PDF criptografado não suportado.")
            if page_number > len(reader.pages):
                raise ValueError("Página fora do documento.")
            writer = PdfWriter()
            for index, page in enumerate(reader.pages, start=1):
                if page_number in {0, index}:
                    width = float(page.mediabox.width)
                    height = float(page.mediabox.height)
                    if not 0 <= x <= width or not 0 <= y <= height:
                        raise ValueError(f"Coordenadas fora da página {index} ({width:.0f}x{height:.0f} pt).")
                    buffer = BytesIO()
                    overlay_canvas = canvas.Canvas(buffer, pagesize=(width, height))
                    overlay_canvas.setFont("Helvetica", font_size)
                    overlay_canvas.drawString(x, y, text_value)
                    overlay_canvas.save()
                    buffer.seek(0)
                    overlay = PdfReader(buffer)
                    page.merge_page(overlay.pages[0])
                writer.add_page(page)
            if reader.metadata:
                writer.add_metadata({str(key): str(value) for key, value in reader.metadata.items() if isinstance(value, str)})
            self._backup(path, context)
            temporary = path.with_name(f"{path.stem}.ultron-pending.pdf")
            try:
                with temporary.open("wb") as output:
                    writer.write(output)
                os.replace(temporary, path)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
            target = "todas as páginas" if page_number == 0 else f"página {page_number}"
            return {"ok": True, "message": f"Texto inserido em {target}; backup anterior salvo."}

        if command == "documents.pdf_text":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".pdf":
                raise ValueError("Use arquivos .pdf.")
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError("PDF criptografado não suportado.")
            pages = [(page.extract_text() or "") for page in reader.pages[:40]]
            return {"ok": True, "message": f"{len(reader.pages)} página(s); texto extraído das primeiras 40.", "text": "\n\n".join(pages)[:30000]}

        if command == "documents.pdf_rotate":
            path = self._path(path_value, context)
            if path.suffix.casefold() != ".pdf":
                raise ValueError("Use arquivos .pdf.")
            from pypdf import PdfReader, PdfWriter
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError("PDF criptografado não suportado.")
            page_number = int(parameters["page"])
            if page_number > len(reader.pages):
                raise ValueError("Número de página fora do documento.")
            writer = PdfWriter()
            for index, page in enumerate(reader.pages, start=1):
                if page_number == 0 or page_number == index:
                    page.rotate(int(parameters["degrees"]))
                writer.add_page(page)
            self._backup(path, context)
            temp = path.with_name(f"{path.stem}.ultron-pending.pdf")
            try:
                with temp.open("wb") as output:
                    writer.write(output)
                os.replace(temp, path)
            except Exception:
                temp.unlink(missing_ok=True)
                raise
            return {"ok": True, "message": "Rotação aplicada e backup anterior salvo."}

        if command == "documents.pdf_merge":
            try:
                files = json.loads(str(parameters["files_json"]))
            except json.JSONDecodeError as exc:
                raise ValueError("files_json inválido.") from exc
            if not isinstance(files, list) or not 2 <= len(files) <= 20 or not all(isinstance(item, str) for item in files):
                raise ValueError("Informe entre 2 e 20 caminhos de PDF em uma lista JSON.")
            from pypdf import PdfReader, PdfWriter
            writer = PdfWriter()
            total_pages = 0
            for item in files:
                source = self._path(item, context)
                if source.suffix.casefold() != ".pdf":
                    raise ValueError("Todos os arquivos precisam ser PDF.")
                reader = PdfReader(str(source))
                if reader.is_encrypted:
                    raise ValueError(f"PDF protegido: {source.name}")
                total_pages += len(reader.pages)
                if total_pages > 500:
                    raise ValueError("Limite de 500 páginas por mesclagem.")
                for page in reader.pages:
                    writer.add_page(page)
            destination = self._path(str(parameters["destination"]), context, exists=False)
            if destination.suffix.casefold() != ".pdf":
                raise ValueError("Destino precisa terminar em .pdf.")
            self._backup(destination, context)
            temp = destination.with_name(f"{destination.stem}.ultron-pending.pdf")
            try:
                with temp.open("wb") as output:
                    writer.write(output)
                os.replace(temp, destination)
            except Exception:
                temp.unlink(missing_ok=True)
                raise
            return {"ok": True, "message": f"{total_pages} páginas mescladas em {destination}."}

        if command == "documents.pdf_split":
            source = self._path(path_value, context)
            if source.suffix.casefold() != ".pdf":
                raise ValueError("Origem precisa ser PDF.")
            folder = self._path(str(parameters["destination_dir"]), context, exists=False)
            folder.mkdir(parents=True, exist_ok=True)
            from pypdf import PdfReader, PdfWriter
            reader = PdfReader(str(source))
            if reader.is_encrypted:
                raise ValueError("PDF protegido por senha não é suportado.")
            if len(reader.pages) > 500:
                raise ValueError("Limite de 500 páginas para dividir.")
            outputs = []
            for index, page in enumerate(reader.pages, start=1):
                writer = PdfWriter()
                writer.add_page(page)
                destination = folder / f"{source.stem}-page-{index:03d}.pdf"
                destination = context.security.safe_user_path(str(destination))
                self._backup(destination, context)
                temporary = destination.with_name(f"{destination.stem}.ultron-pending.pdf")
                try:
                    with temporary.open("wb") as output:
                        writer.write(output)
                    os.replace(temporary, destination)
                except Exception:
                    temporary.unlink(missing_ok=True)
                    raise
                outputs.append(destination.name)
            return {"ok": True, "message": f"PDF dividido em {len(outputs)} arquivos: {folder}", "files": outputs}
        return {"ok": False, "message": f"Comando desconhecido: {command}"}
