import json
import shutil
from dataclasses import replace
from pathlib import Path

from docx import Document
from openpyxl import Workbook, load_workbook
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from ultron.config import load_settings
from ultron.memory import MemoryStore
from ultron.plugins import PluginManager
from ultron.security import SecurityManager


def _manager(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    settings = load_settings()
    settings = replace(
        settings,
        project_root=home,
        paths=replace(settings.paths, data_dir="data", memory_db="data/memory.sqlite3"),
        security=replace(settings.security, protected_paths=()),
    )
    shutil.copytree(Path(__file__).resolve().parents[1] / "plugins", home / "plugins")
    memory = MemoryStore(home / "data" / "memory.sqlite3")
    manager = PluginManager(settings, memory, SecurityManager(settings, memory))
    manager.enable("documents")
    return manager, home


def _run(manager, command: str, parameters: dict):
    return manager.execute(command, parameters, confirm=lambda _action: True)


def test_docx_tables_formatting_and_page_setup(tmp_path: Path, monkeypatch) -> None:
    manager, home = _manager(tmp_path, monkeypatch)
    folder = home / "Documents"
    folder.mkdir()
    path = folder / "report.docx"

    created = _run(manager, "documents.docx_create", {
        "path": str(path),
        "title": "Relatório",
        "content": "Introdução\\nConteúdo principal",
    })
    assert created["ok"] is True

    formatted = _run(manager, "documents.docx_format", {
        "path": str(path),
        "paragraph_index": 1,
        "style": "Heading 2",
        "alignment": "center",
        "bold": True,
        "font_size": 18,
    })
    assert formatted["ok"] is True

    table = _run(manager, "documents.docx_table", {
        "path": str(path),
        "headers_json": json.dumps(["Nome", "Pontuação"]),
        "rows_json": json.dumps([["Arthur", "100"]]),
    })
    assert table["ok"] is True

    setup = _run(manager, "documents.docx_page_setup", {
        "path": str(path),
        "orientation": "landscape",
        "margin_cm": 1.5,
    })
    assert setup["ok"] is True

    document = Document(path)
    assert document.paragraphs[1].style.name == "Heading 2"
    assert document.paragraphs[1].alignment == 1
    assert document.paragraphs[1].runs[0].bold is True
    assert document.paragraphs[1].runs[0].font.size.pt == 18
    assert document.tables[0].rows[1].cells[0].text == "Arthur"
    assert document.sections[0].page_width > document.sections[0].page_height
    assert round(document.sections[0].top_margin.cm, 1) == 1.5


def test_xlsx_styles_and_add_sheet(tmp_path: Path, monkeypatch) -> None:
    manager, home = _manager(tmp_path, monkeypatch)
    folder = home / "Documents"
    folder.mkdir()
    path = folder / "numbers.xlsx"
    workbook = Workbook()
    workbook.active["A1"] = "Nome"
    workbook.active["B1"] = "Valor"
    workbook.save(path)

    added = _run(manager, "documents.xlsx_add_sheet", {"path": str(path), "name": "Resumo"})
    assert added["ok"] is True

    updated = _run(manager, "documents.xlsx_update", {
        "path": str(path),
        "sheet": "Resumo",
        "start_cell": "A1",
        "values_json": json.dumps([["Item", "Total"]]),
    })
    assert updated["ok"] is True

    styled = _run(manager, "documents.xlsx_style", {
        "path": str(path),
        "sheet": "Resumo",
        "cell_range": "A1:B1",
        "bold": True,
        "font_color": "000000",
        "fill_color": "FFFF00",
        "horizontal": "center",
    })
    assert styled["ok"] is True

    result = load_workbook(path, data_only=False)
    try:
        assert "Resumo" in result.sheetnames
        assert result["Resumo"]["A1"].font.bold is True
        assert result["Resumo"]["A1"].font.color.rgb.endswith("000000")
        assert result["Resumo"]["A1"].fill.fgColor.rgb.endswith("FFFF00")
        assert result["Resumo"]["B1"].alignment.horizontal == "center"
    finally:
        result.close()


def test_pdf_stamp_metadata_and_page_reorder(tmp_path: Path, monkeypatch) -> None:
    manager, home = _manager(tmp_path, monkeypatch)
    folder = home / "Documents"
    folder.mkdir()
    path = folder / "source.pdf"
    output = canvas.Canvas(str(path), pagesize=(300, 400))
    output.drawString(20, 350, "Primeira página")
    output.showPage()
    output.drawString(20, 350, "Segunda página")
    output.save()

    stamp = _run(manager, "documents.pdf_stamp", {
        "path": str(path),
        "text": "CONFIDENCIAL",
        "page": 0,
        "x": 40,
        "y": 40,
        "font_size": 12,
    })
    assert stamp["ok"] is True

    metadata = _run(manager, "documents.pdf_set_metadata", {
        "path": str(path),
        "metadata_json": json.dumps({"Title": "Relatório Ultron", "Author": "Ultron"}),
    })
    assert metadata["ok"] is True

    reordered = _run(manager, "documents.pdf_reorder", {
        "path": str(path),
        "pages_json": "[2, 1]",
    })
    assert reordered["ok"] is True

    reader = PdfReader(str(path))
    assert len(reader.pages) == 2
    assert "Segunda página" in (reader.pages[0].extract_text() or "")
    assert "Primeira página" in (reader.pages[1].extract_text() or "")
    assert all("CONFIDENCIAL" in (page.extract_text() or "") for page in reader.pages)
    assert str(reader.metadata.title) == "Relatório Ultron"
