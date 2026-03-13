from pathlib import Path
from openpyxl import load_workbook
from app.config import settings

HEADER_ROW = 13
DATA_START_ROW = 14


def _normalize(value):
    return str(value or "").strip().lower()


def _open_workbook():
    output_path = Path(settings.excel_output_path) if settings.excel_output_path else None
    template_path = Path(settings.excel_template_path) if settings.excel_template_path else None

    if output_path and output_path.exists():
        return load_workbook(output_path), output_path
    if template_path and template_path.exists():
        return load_workbook(template_path), output_path or template_path
    return None, None


def update_tracker(transporter: dict):
    workbook, save_path = _open_workbook()
    if workbook is None or save_path is None:
        return

    if "Vendor Summary Sheet" not in workbook.sheetnames:
        workbook.save(save_path)
        return

    sheet = workbook["Vendor Summary Sheet"]
    header_map = {}
    for col in range(1, sheet.max_column + 1):
        header_map[_normalize(sheet.cell(HEADER_ROW, col).value)] = col

    name_col = header_map.get("transporter name")
    if not name_col:
        workbook.save(save_path)
        return

    row_number = None
    for row in range(DATA_START_ROW, sheet.max_row + 1):
        if _normalize(sheet.cell(row, name_col).value) == _normalize(transporter.get("transporterName")):
            row_number = row
            break

    if not row_number:
        workbook.save(save_path)
        return

    def set_if_exists(header_name, value):
        col = header_map.get(_normalize(header_name))
        if col:
            sheet.cell(row_number, col).value = value

    set_if_exists("Rate card submitted", "Y" if transporter.get("ratecardSubmitted") else "")
    interested = transporter.get("interested")
    set_if_exists("Interested", "Y" if interested == "yes" else ("N" if interested == "no" else ""))
    set_if_exists("EMD(Y/N)", "Y" if transporter.get("emdAvailable") else "")
    set_if_exists("EMD Wavier(Y/N)", "Y" if transporter.get("emdWaiverAvailable") else "")

    pocs = transporter.get("pocs") or []
    active_index = transporter.get("activePocIndex", 0)
    poc_name = pocs[active_index]["name"] if pocs and active_index < len(pocs) else ""
    set_if_exists("POC_Name", poc_name)

    update_col = header_map.get(_normalize("Update 11-03-2026")) or header_map.get(_normalize("Update"))
    if update_col:
        summary = " | ".join(
            x for x in [
                f"Lang:{transporter.get('language') or '-'}",
                f"Interest:{transporter.get('interested')}",
                f"Reason:{transporter.get('notInterestedReasonCode')}" if transporter.get("notInterestedReasonCode") else None,
                f"Detail:{transporter.get('notInterestedReasonText')}" if transporter.get("notInterestedReasonText") else None,
                f"Stage:{transporter.get('workflowStage')}",
                f"Attempts:{transporter.get('totalCallAttempts', 0)}",
            ]
            if x
        )
        sheet.cell(row_number, update_col).value = summary

    workbook.save(save_path)
