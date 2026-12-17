"""Operações locais de DOCX, PDF e XLSX, sempre restritas à pasta pessoal."""
from __future__ import annotations

import json
import os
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
