"""
Excel 测试用例导出工具
将 YAML 测试用例导出为格式化的 Excel 表格
"""
import os
from collections import Counter
from datetime import datetime
from typing import Optional

import yaml
from utils.log_util import log


def _ensure_openpyxl():
    try:
        import openpyxl
        return openpyxl
    except ImportError:
        log.error("缺少 openpyxl 依赖，请执行: pip install openpyxl")
        raise


def _build_styles():
    """构建表头和数据样式"""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    data_font = Font(name="微软雅黑", size=10)
    data_align = Alignment(vertical="center", wrap_text=True)
    return header_font, header_fill, header_align, thin_border, data_font, data_align


SEVERITY_COLORS = {
    "blocker": "FF6B6B",
    "critical": "FFA500",
    "normal": "87CEEB",
    "minor": "90EE90",
}


def yaml_to_excel(
    yaml_path: str,
    output_path: Optional[str] = None,
    api_name: str = "",
) -> str:
    """将 YAML 测试用例文件转换为 Excel 格式"""
    openpyxl = _ensure_openpyxl()
    wb = openpyxl.Workbook()

    if not os.path.exists(yaml_path):
        log.error(f"YAML 文件不存在: {yaml_path}")
        return ""

    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    suite = data.get("test_suite", {}) if isinstance(data, dict) else {}
    cases = data.get("test_cases", []) if isinstance(data, dict) else []

    # Sheet 名称（Excel 限制 31 字符）
    sheet_name = (api_name or suite.get("name", "TestCases"))[:31]
    ws = wb.active
    ws.title = sheet_name

    hfont, hfill, halign, border, data_font, data_align = _build_styles()

    # ===== 概览区 =====
    ws.merge_cells("A1:H1")
    ws["A1"] = f"测试套件: {suite.get('name', 'N/A')}"
    ws["A1"].font = openpyxl.styles.Font(name="微软雅黑", size=14, bold=True)

    ws.merge_cells("A2:H2")
    info_parts = [
        f"API: {suite.get('base_url', 'N/A')}",
        f"Method: {suite.get('method', 'N/A')}",
        f"生成方式: {suite.get('generated_by', 'N/A')}",
        f"生成时间: {suite.get('generated_at', 'N/A')}",
    ]
    ws["A2"] = " | ".join(info_parts)

    ws.merge_cells("A3:H3")
    ws["A3"] = f"用例总数: {len(cases)}    导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

    # ===== 表头（第 5 行）=====
    headers = ["ID", "用例名称", "Feature", "Story", "严重级别", "HTTP方法",
               "请求参数", "期望状态码", "断言列表", "断言数"]
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=5, column=col_idx, value=header)
        cell.font = hfont
        cell.fill = hfill
        cell.alignment = halign
        cell.border = border

    # ===== 数据行 =====
    for row_idx, tc in enumerate(cases):
        row = row_idx + 6
        params_str = ", ".join(f"{k}={v}" for k, v in tc.get("params", {}).items())
        exp = tc.get("expected", {}) if isinstance(tc.get("expected"), dict) else {}
        assertions = exp.get("assertions", [])
        assertions_str = "\n".join(
            f"{i + 1}. [{a.get('type', '?')}] {a.get('field', a.get('header', ''))}"
            for i, a in enumerate(assertions) if isinstance(a, dict)
        )

        values = [
            tc.get("id", ""), tc.get("name", ""),
            tc.get("feature", ""), tc.get("story", ""),
            tc.get("severity", "normal"), tc.get("method", "GET"),
            params_str, str(exp.get("status_code", "")),
            assertions_str, len(assertions),
        ]
        for col_idx, value in enumerate(values, 1):
            cell = ws.cell(row=row, column=col_idx, value=value)
            cell.font = data_font
            cell.alignment = data_align
            cell.border = border

        # 严重级别着色
        sev_color = SEVERITY_COLORS.get(tc.get("severity", ""))
        if sev_color:
            from openpyxl.styles import PatternFill
            sev_cell = ws.cell(row=row, column=5)
            sev_cell.fill = PatternFill(start_color=sev_color, end_color=sev_color, fill_type="solid")

    # ===== 列宽 =====
    col_widths = [10, 40, 16, 20, 10, 10, 45, 12, 45, 8]
    for col_idx, width in enumerate(col_widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width

    # ===== 统计 Sheet =====
    ws2 = wb.create_sheet("用例统计")
    _build_stats_sheet(ws2, cases, openpyxl)

    # ===== 保存 =====
    if output_path is None:
        output_path = f"{os.path.splitext(yaml_path)[0]}.xlsx"

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    wb.save(output_path)
    log.success(f"Excel 测试用例已导出: {output_path} (共 {len(cases)} 个用例)")
    return output_path


def _build_stats_sheet(ws, cases: list, openpyxl):
    """构建用例统计 Sheet"""
    by_severity = Counter(c.get("severity", "unknown") for c in cases)
    by_status: Counter = Counter()
    by_category: Counter = Counter()

    for c in cases:
        exp = c.get("expected", {})
        if isinstance(exp, dict):
            by_status[str(exp.get("status_code", "?"))] += 1
        story = c.get("story", "")
        if "Normal" in story or "正常" in story:
            by_category["正常场景"] += 1
        elif "Auth" in story or "Key" in story or "key" in story.lower() or "认证" in story:
            by_category["认证异常"] += 1
        elif "Security" in story or "SQL" in story or "安全" in story:
            by_category["安全测试"] += 1
        elif "Boundary" in story or "边界" in story:
            by_category["边界值"] += 1
        elif "Response" in story or "响应" in story or "Validation" in story:
            by_category["响应验证"] += 1
        else:
            by_category["参数异常"] += 1

    ws["A1"] = "统计维度"
    ws["B1"] = "分类"
    ws["C1"] = "数量"
    ws["D1"] = "占比"

    row = 3
    ws.cell(row=row, column=1, value=f"总用例数: {len(cases)}")
    row += 2

    for title, counter in [
        ("按严重级别", by_severity),
        ("按期望状态码", by_status),
        ("按场景分类", by_category),
    ]:
        ws.cell(row=row, column=1, value=title).font = openpyxl.styles.Font(bold=True)
        row += 1
        for key, count in counter.most_common():
            pct = f"{count / len(cases) * 100:.1f}%" if cases else "0%"
            ws.cell(row=row, column=2, value=key)
            ws.cell(row=row, column=3, value=count)
            ws.cell(row=row, column=4, value=pct)
            row += 1
        row += 1