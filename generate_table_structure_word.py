"""
Generate a Word (.docx) data dictionary for Django models in this project.

Per-table format:
S.No | Field Name | Data Type | Constraint | Description
"""

from __future__ import annotations

import os
import zipfile
from datetime import datetime, timezone
from html import escape
from typing import List

import django
from django.apps import apps
from django.db import models


os.environ.setdefault("DJANGO_SETTINGS_MODULE", "rdms.settings")
django.setup()


def _format_default(field: models.Field) -> str | None:
    if field.default is models.NOT_PROVIDED:
        return None

    if callable(field.default):
        default_name = getattr(field.default, "__name__", "callable")
        return f"DEFAULT={default_name}()"

    value = str(field.default)
    if len(value) > 40:
        value = value[:37] + "..."
    return f"DEFAULT={value}"


def _field_data_type(field: models.Field) -> str:
    internal_type = field.get_internal_type()

    if isinstance(field, models.CharField):
        return f"{internal_type}({field.max_length})"

    if isinstance(field, models.DecimalField):
        return f"{internal_type}({field.max_digits},{field.decimal_places})"

    if isinstance(field, (models.ForeignKey, models.OneToOneField)):
        target_table = field.related_model._meta.db_table
        target_field = field.target_field.name if field.target_field else "id"
        return f"{internal_type} -> {target_table}.{target_field}"

    return internal_type


def _on_delete_name(field: models.Field) -> str | None:
    if not isinstance(field, (models.ForeignKey, models.OneToOneField)):
        return None
    on_delete_fn = getattr(field.remote_field, "on_delete", None)
    if on_delete_fn is None:
        return None
    return getattr(on_delete_fn, "__name__", str(on_delete_fn))


def _field_constraints(field: models.Field, extra_constraints: List[str] | None = None) -> str:
    parts: List[str] = []

    if field.primary_key:
        parts.append("PRIMARY KEY")
    elif isinstance(field, models.OneToOneField):
        parts.append("ONE-TO-ONE")
    elif isinstance(field, models.ForeignKey):
        parts.append("FOREIGN KEY")

    on_delete_label = _on_delete_name(field)
    if on_delete_label:
        parts.append(f"ON DELETE={on_delete_label}")

    parts.append("NULL" if field.null else "NOT NULL")

    if getattr(field, "unique", False):
        parts.append("UNIQUE")
    if getattr(field, "db_index", False):
        parts.append("INDEX")

    default_text = _format_default(field)
    if default_text:
        parts.append(default_text)

    if getattr(field, "choices", None):
        parts.append("CHOICES")

    if extra_constraints:
        parts.extend(extra_constraints)

    return "; ".join(parts)


def _field_description(field: models.Field) -> str:
    parts: List[str] = []

    if isinstance(field, (models.ForeignKey, models.OneToOneField)):
        target_table = field.related_model._meta.db_table
        target_field = field.target_field.name if field.target_field else "id"
        parts.append(f"References {target_table}.{target_field}")

    if getattr(field, "auto_now_add", False):
        parts.append("Auto set on create")
    if getattr(field, "auto_now", False):
        parts.append("Auto set on update")

    if getattr(field, "blank", False):
        parts.append("Optional in forms")

    verbose_name = str(getattr(field, "verbose_name", "") or "").strip()
    if verbose_name and verbose_name != field.name:
        parts.append(f"Label: {verbose_name}")

    help_text = (field.help_text or "").strip()
    if help_text:
        parts.append(help_text)

    return "; ".join(parts) if parts else "-"


def _model_fields(model: type[models.Model]) -> List[models.Field]:
    fields: List[models.Field] = []
    for field in model._meta.get_fields():
        if not isinstance(field, models.Field):
            continue
        if not field.concrete:
            continue
        if field.auto_created and not field.primary_key:
            continue
        fields.append(field)
    return fields


def _unique_together_groups(model: type[models.Model]) -> List[tuple[str, ...]]:
    unique_together = model._meta.unique_together
    if not unique_together:
        return []

    if isinstance(unique_together, tuple) and unique_together and isinstance(unique_together[0], str):
        return [tuple(unique_together)]

    groups: List[tuple[str, ...]] = []
    for item in unique_together:
        if isinstance(item, (tuple, list)):
            groups.append(tuple(item))
    return groups


def _table_constraint_map(model: type[models.Model]) -> dict[str, List[str]]:
    mapping: dict[str, List[str]] = {}

    for fields in _unique_together_groups(model):
        if not fields:
            continue
        label = f"PART OF UNIQUE({', '.join(fields)})"
        for field_name in fields:
            mapping.setdefault(field_name, []).append(label)

    for constraint in model._meta.constraints:
        if isinstance(constraint, models.UniqueConstraint) and constraint.fields:
            label = f"PART OF UNIQUE({', '.join(constraint.fields)})"
            for field_name in constraint.fields:
                mapping.setdefault(field_name, []).append(label)

    return mapping


def _build_models() -> List[type[models.Model]]:
    # Include project models plus Django auth tables.
    target_app_labels = {"diaster_management_app", "auth"}
    models_list = [
        m
        for m in apps.get_models()
        if m._meta.managed
        and not m._meta.proxy
        and not m._meta.abstract
        and m._meta.app_label in target_app_labels
    ]
    models_list.sort(key=lambda m: (m._meta.app_label, m._meta.db_table))
    return models_list


def _xml_text(value: str) -> str:
    return escape((value or "").replace("\r\n", "\n").replace("\r", "\n"))


def _w_paragraph(text: str, bold: bool = False, size: int | None = None) -> str:
    rpr_parts: List[str] = []
    if bold:
        rpr_parts.append("<w:b/>")
    if size is not None:
        rpr_parts.append(f"<w:sz w:val=\"{size}\"/><w:szCs w:val=\"{size}\"/>")

    rpr = f"<w:rPr>{''.join(rpr_parts)}</w:rPr>" if rpr_parts else ""
    return (
        "<w:p>"
        f"<w:r>{rpr}<w:t xml:space=\"preserve\">{_xml_text(text)}</w:t></w:r>"
        "</w:p>"
    )


def _w_table_cell(text: str, width: int, bold: bool = False) -> str:
    return (
        "<w:tc>"
        f"<w:tcPr><w:tcW w:w=\"{width}\" w:type=\"dxa\"/></w:tcPr>"
        f"{_w_paragraph(text, bold=bold)}"
        "</w:tc>"
    )


def _w_table(rows: List[List[str]]) -> str:
    # Total width is approximately 10.5 inches (15120 dxa) with default margins.
    col_widths = [900, 2700, 2900, 4200, 4420]
    grid = "".join([f"<w:gridCol w:w=\"{w}\"/>" for w in col_widths])

    row_xml: List[str] = []
    for row_index, row in enumerate(rows):
        cells = []
        for col_idx, cell_val in enumerate(row):
            cells.append(_w_table_cell(cell_val, col_widths[col_idx], bold=(row_index == 0)))
        row_xml.append(f"<w:tr>{''.join(cells)}</w:tr>")

    return (
        "<w:tbl>"
        "<w:tblPr>"
        "<w:tblStyle w:val=\"TableGrid\"/>"
        "<w:tblW w:w=\"0\" w:type=\"auto\"/>"
        "</w:tblPr>"
        f"<w:tblGrid>{grid}</w:tblGrid>"
        f"{''.join(row_xml)}"
        "</w:tbl>"
    )


def _build_document_xml(models_list: List[type[models.Model]]) -> str:
    parts: List[str] = []

    parts.append(_w_paragraph("RDMS Table Structure", bold=True, size=32))
    parts.append(_w_paragraph(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M')}", size=20))
    parts.append(_w_paragraph(""))

    for model in models_list:
        parts.append(_w_paragraph(f"Table: {model._meta.db_table} ({model._meta.label})", bold=True, size=24))

        rows: List[List[str]] = []
        rows.append(["S.No", "Field Name", "Data Type", "Constraint", "Description"])

        fields = _model_fields(model)
        table_constraints = _table_constraint_map(model)

        for idx, field in enumerate(fields, start=1):
            rows.append(
                [
                    str(idx),
                    field.name,
                    _field_data_type(field),
                    _field_constraints(field, table_constraints.get(field.name)),
                    _field_description(field),
                ]
            )

        parts.append(_w_table(rows))
        parts.append(_w_paragraph(""))

    parts.append(
        "<w:sectPr>"
        "<w:pgSz w:w=\"12240\" w:h=\"15840\"/>"
        "<w:pgMar w:top=\"720\" w:right=\"720\" w:bottom=\"720\" w:left=\"720\" w:header=\"708\" w:footer=\"708\" w:gutter=\"0\"/>"
        "</w:sectPr>"
    )

    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document "
        "xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\" "
        "xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">"
        "<w:body>"
        f"{''.join(parts)}"
        "</w:body>"
        "</w:document>"
    )


def _content_types_xml() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
        "<Override PartName=\"/word/document.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>"
        "<Override PartName=\"/docProps/core.xml\" "
        "ContentType=\"application/vnd.openxmlformats-package.core-properties+xml\"/>"
        "<Override PartName=\"/docProps/app.xml\" "
        "ContentType=\"application/vnd.openxmlformats-officedocument.extended-properties+xml\"/>"
        "</Types>"
    )


def _root_rels_xml() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" "
        "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" "
        "Target=\"word/document.xml\"/>"
        "<Relationship Id=\"rId2\" "
        "Type=\"http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties\" "
        "Target=\"docProps/core.xml\"/>"
        "<Relationship Id=\"rId3\" "
        "Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties\" "
        "Target=\"docProps/app.xml\"/>"
        "</Relationships>"
    )


def _document_rels_xml() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "</Relationships>"
    )


def _docprops_core_xml() -> str:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<cp:coreProperties "
        "xmlns:cp=\"http://schemas.openxmlformats.org/package/2006/metadata/core-properties\" "
        "xmlns:dc=\"http://purl.org/dc/elements/1.1/\" "
        "xmlns:dcterms=\"http://purl.org/dc/terms/\" "
        "xmlns:dcmitype=\"http://purl.org/dc/dcmitype/\" "
        "xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\">"
        "<dc:title>RDMS Table Structure</dc:title>"
        "<dc:creator>Codex</dc:creator>"
        "<cp:lastModifiedBy>Codex</cp:lastModifiedBy>"
        f"<dcterms:created xsi:type=\"dcterms:W3CDTF\">{now_iso}</dcterms:created>"
        f"<dcterms:modified xsi:type=\"dcterms:W3CDTF\">{now_iso}</dcterms:modified>"
        "</cp:coreProperties>"
    )


def _docprops_app_xml() -> str:
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Properties xmlns=\"http://schemas.openxmlformats.org/officeDocument/2006/extended-properties\" "
        "xmlns:vt=\"http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes\">"
        "<Application>Python</Application>"
        "<DocSecurity>0</DocSecurity>"
        "<ScaleCrop>false</ScaleCrop>"
        "<Company></Company>"
        "<LinksUpToDate>false</LinksUpToDate>"
        "<SharedDoc>false</SharedDoc>"
        "<HyperlinksChanged>false</HyperlinksChanged>"
        "<AppVersion>1.0</AppVersion>"
        "</Properties>"
    )


def generate_word(output_path: str = "rdms_table_structure.docx") -> str:
    models_list = _build_models()
    if not models_list:
        raise RuntimeError("No managed target Django models were found.")

    document_xml = _build_document_xml(models_list)

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types_xml())
        zf.writestr("_rels/.rels", _root_rels_xml())
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/_rels/document.xml.rels", _document_rels_xml())
        zf.writestr("docProps/core.xml", _docprops_core_xml())
        zf.writestr("docProps/app.xml", _docprops_app_xml())

    return os.path.abspath(output_path)


if __name__ == "__main__":
    path = generate_word()
    print(f"Word file generated: {path}")
