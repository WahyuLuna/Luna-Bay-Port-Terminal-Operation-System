import os
from datetime import datetime, date
from flask import current_app
from app.data_manager.report_data import ReportData


def _reports_dir():
    base = os.path.join(current_app.root_path, '..', 'reports')
    os.makedirs(base, exist_ok=True)
    return os.path.abspath(base)


def _timestamp():
    return datetime.utcnow().strftime('%Y%m%d_%H%M%S')


# ─── PDF helpers ─────────────────────────────────────────────────────────────

def _build_pdf(filename, build_fn):
    """
    Buat file PDF menggunakan ReportLab SimpleDocTemplate.
    build_fn(doc, styles) → list of Flowable
    Returns absolute path ke file.
    """
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate
    from reportlab.lib.styles import getSampleStyleSheet

    path = os.path.join(_reports_dir(), filename)
    doc = SimpleDocTemplate(path, pagesize=A4,
                            rightMargin=30, leftMargin=30,
                            topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    story = build_fn(doc, styles)
    doc.build(story)
    return path


def _pdf_header(styles, title, subtitle=None):
    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    items = []
    items.append(Paragraph('<b>LUNA BAY PORT — Terminal Operating System</b>',
                           styles['Heading2']))
    items.append(Paragraph(title, styles['Heading3']))
    if subtitle:
        items.append(Paragraph(subtitle, styles['Normal']))
    items.append(Paragraph(f'Generated: {datetime.utcnow().strftime("%d %b %Y %H:%M")} UTC',
                           styles['Normal']))
    items.append(Spacer(1, 0.4 * cm))
    return items


def _styled_table(data, col_widths=None):
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors

    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a3a5c')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f4f8')]),
        ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#cccccc')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
    ]))
    return t


# ─── Excel helpers ────────────────────────────────────────────────────────────

def _build_excel(filename, build_fn):
    """
    Buat file Excel dengan OpenPyXL.
    build_fn(wb) → workbook
    Returns absolute path ke file.
    """
    import openpyxl
    path = os.path.join(_reports_dir(), filename)
    wb = openpyxl.Workbook()
    build_fn(wb)
    wb.save(path)
    return path


def _excel_header_style():
    from openpyxl.styles import Font, PatternFill, Alignment
    font = Font(bold=True, color='FFFFFF', size=10)
    fill = PatternFill(fill_type='solid', fgColor='1A3A5C')
    align = Alignment(horizontal='center', vertical='center', wrap_text=True)
    return font, fill, align


def _auto_width(ws):
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            try:
                if cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = min(max_len + 4, 40)


# ─── Report Generators ────────────────────────────────────────────────────────

class ReportService:

    # ── 1. Daily Report ──────────────────────────────────────────────────────

    @staticmethod
    def generate_daily_report(report_date, fmt='pdf'):
        if isinstance(report_date, str):
            report_date = datetime.strptime(report_date, '%Y-%m-%d').date()

        counts = ReportData.get_daily_operations(report_date)
        details = ReportData.get_daily_operations_detail(report_date)
        date_str = report_date.strftime('%Y%m%d')

        if fmt == 'pdf':
            def build(doc, styles):
                from reportlab.platypus import Paragraph, Spacer
                from reportlab.lib.units import cm
                story = _pdf_header(
                    styles,
                    f'Laporan Operasi Harian — {report_date.strftime("%d %B %Y")}',
                )

                # Summary table
                summary_data = [['Jenis Operasi', 'Jumlah']]
                op_labels = {
                    'GATE_IN': 'Gate In', 'GATE_OUT': 'Gate Out',
                    'LOADING': 'Loading', 'DISCHARGING': 'Discharging', 'YARD_MOVE': 'Yard Move'
                }
                total = 0
                for op_type, label in op_labels.items():
                    cnt = counts.get(op_type, 0)
                    total += cnt
                    summary_data.append([label, str(cnt)])
                summary_data.append(['TOTAL', str(total)])
                story.append(Paragraph('<b>Ringkasan Operasi</b>', styles['Heading4']))
                story.append(_styled_table(summary_data, col_widths=[200, 80]))
                story.append(Spacer(1, 0.4 * cm))

                # Detail table
                if details:
                    story.append(Paragraph('<b>Detail Operasi</b>', styles['Heading4']))
                    det_data = [['ISO Code', 'Jenis', 'Dari', 'Ke', 'Waktu']]
                    for op, container in details:
                        det_data.append([
                            container.iso_code,
                            op.type_label,
                            op.from_coordinate,
                            op.to_coordinate,
                            op.completed_at.strftime('%H:%M') if op.completed_at else '-'
                        ])
                    story.append(_styled_table(det_data, col_widths=[90, 80, 100, 100, 60]))

                return story

            fname = f'daily_report_{date_str}_{_timestamp()}.pdf'
            return _build_pdf(fname, build), fname

        else:
            def build_xl(wb):
                from openpyxl.styles import Font, PatternFill, Alignment
                ws = wb.active
                ws.title = 'Ringkasan'
                font, fill, align = _excel_header_style()

                ws.append(['LUNA BAY PORT — Laporan Operasi Harian'])
                ws.append([f'Tanggal: {report_date.strftime("%d %B %Y")}'])
                ws.append([])
                headers = ['Jenis Operasi', 'Jumlah']
                ws.append(headers)
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill
                    cell.alignment = align

                op_labels = {
                    'GATE_IN': 'Gate In', 'GATE_OUT': 'Gate Out',
                    'LOADING': 'Loading', 'DISCHARGING': 'Discharging', 'YARD_MOVE': 'Yard Move'
                }
                for op_type, label in op_labels.items():
                    ws.append([label, counts.get(op_type, 0)])

                _auto_width(ws)

                # Detail sheet
                ws2 = wb.create_sheet('Detail')
                headers2 = ['ISO Code', 'Jenis Operasi', 'Dari', 'Ke', 'Waktu Selesai']
                ws2.append(headers2)
                for cell in ws2[1]:
                    cell.font = font
                    cell.fill = fill
                for op, container in details:
                    ws2.append([
                        container.iso_code, op.type_label,
                        op.from_coordinate, op.to_coordinate,
                        op.completed_at.strftime('%H:%M') if op.completed_at else '-'
                    ])
                _auto_width(ws2)

            fname = f'daily_report_{date_str}_{_timestamp()}.xlsx'
            return _build_excel(fname, build_xl), fname

    # ── 2. Yard Report ────────────────────────────────────────────────────────

    @staticmethod
    def generate_yard_report(fmt='pdf'):
        blocks = ReportData.get_yard_occupancy_by_block()
        summary = ReportData.get_yard_summary()
        today_str = date.today().strftime('%Y%m%d')

        if fmt == 'pdf':
            def build(doc, styles):
                from reportlab.platypus import Paragraph, Spacer
                from reportlab.lib.units import cm
                story = _pdf_header(styles, 'Laporan Kondisi Yard')
                story.append(Paragraph(
                    f'Total Slot: {summary["total_slots"]} | '
                    f'Terisi: {summary["occupied"]} | '
                    f'Kosong: {summary["free"]} | '
                    f'Utilisasi: {summary["utilization"]}%',
                    styles['Normal']
                ))
                story.append(Spacer(1, 0.3 * cm))
                story.append(Paragraph('<b>Occupancy per Blok</b>', styles['Heading4']))

                table_data = [['Blok', 'Tipe', 'Total Slot', 'Terisi', 'Kosong', 'Utilisasi %']]
                for row in blocks:
                    occ = row.occupied or 0
                    free = row.total_slots - occ
                    util = round(occ / row.total_slots * 100, 1) if row.total_slots else 0
                    table_data.append([
                        row.block_code, row.block_type,
                        str(row.total_slots), str(occ), str(free), f'{util}%'
                    ])
                story.append(_styled_table(table_data, col_widths=[60, 60, 70, 70, 70, 80]))
                return story

            fname = f'yard_report_{today_str}_{_timestamp()}.pdf'
            return _build_pdf(fname, build), fname

        else:
            def build_xl(wb):
                from openpyxl.styles import Font, PatternFill
                ws = wb.active
                ws.title = 'Yard Occupancy'
                font, fill, align = _excel_header_style()

                ws.append(['LUNA BAY PORT — Laporan Kondisi Yard'])
                ws.append([f'Generated: {datetime.utcnow().strftime("%d %b %Y %H:%M")}'])
                ws.append([])
                ws.append([
                    'Total Slot', summary['total_slots'],
                    'Terisi', summary['occupied'],
                    'Utilisasi', f"{summary['utilization']}%"
                ])
                ws.append([])
                headers = ['Blok', 'Tipe', 'Total Slot', 'Terisi', 'Kosong', 'Utilisasi %']
                ws.append(headers)
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill

                for row in blocks:
                    occ = row.occupied or 0
                    free = row.total_slots - occ
                    util = round(occ / row.total_slots * 100, 1) if row.total_slots else 0
                    ws.append([row.block_code, row.block_type, row.total_slots, occ, free, util])
                _auto_width(ws)

            fname = f'yard_report_{today_str}_{_timestamp()}.xlsx'
            return _build_excel(fname, build_xl), fname

    # ── 3. Dwell Time Report ──────────────────────────────────────────────────

    @staticmethod
    def generate_dwell_time_report(start_date, end_date, fmt='pdf'):
        if isinstance(start_date, str):
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if isinstance(end_date, str):
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())

        dist = ReportData.get_dwell_distribution(start_dt, end_dt)
        details = ReportData.get_dwell_detail(start_dt, end_dt)
        overstay = ReportData.get_top_overstay(20)
        date_range = f'{start_date.strftime("%Y%m%d")}_{end_date.strftime("%Y%m%d")}'

        if fmt == 'pdf':
            def build(doc, styles):
                from reportlab.platypus import Paragraph, Spacer
                from reportlab.lib.units import cm
                story = _pdf_header(
                    styles,
                    f'Laporan Dwell Time — {start_date.strftime("%d %b")} s/d {end_date.strftime("%d %b %Y")}',
                )
                dist_data = [['Kategori', 'Jumlah']]
                total = sum(dist.values())
                for cat, cnt in dist.items():
                    pct = round(cnt / total * 100, 1) if total else 0
                    dist_data.append([cat, f'{cnt} ({pct}%)'])
                story.append(Paragraph('<b>Distribusi Dwell Time</b>', styles['Heading4']))
                story.append(_styled_table(dist_data, col_widths=[120, 120]))
                story.append(Spacer(1, 0.4 * cm))

                if details:
                    story.append(Paragraph('<b>Detail (Kontainer Keluar)</b>', styles['Heading4']))
                    det = [['ISO Code', 'Tipe', 'Gate In', 'Gate Out', 'Dwell (jam)', 'Kategori']]
                    for c in details[:50]:
                        det.append([
                            c.iso_code, f'{c.container_type}/{c.size}',
                            c.gate_in_time.strftime('%d/%m %H:%M') if c.gate_in_time else '-',
                            c.gate_out_time.strftime('%d/%m %H:%M') if c.gate_out_time else '-',
                            str(round(float(c.dwell_time_hours), 1)) if c.dwell_time_hours else '-',
                            c.dwell_category
                        ])
                    story.append(_styled_table(det, col_widths=[80, 60, 80, 80, 70, 60]))

                if overstay:
                    story.append(Spacer(1, 0.4 * cm))
                    story.append(Paragraph('<b>Top Overstay (Masih di Yard)</b>', styles['Heading4']))
                    ov = [['ISO Code', 'Gate In', 'Hari di Yard', 'Blok']]
                    for c in overstay:
                        if c.gate_in_time:
                            days = (datetime.utcnow() - c.gate_in_time).days
                        else:
                            days = '-'
                        ov.append([c.iso_code,
                                   c.gate_in_time.strftime('%d/%m/%Y') if c.gate_in_time else '-',
                                   str(days), c.current_block or '-'])
                    story.append(_styled_table(ov, col_widths=[90, 90, 80, 70]))
                return story

            fname = f'dwell_report_{date_range}_{_timestamp()}.pdf'
            return _build_pdf(fname, build), fname

        else:
            def build_xl(wb):
                ws = wb.active
                ws.title = 'Dwell Time'
                font, fill, align = _excel_header_style()
                ws.append(['LUNA BAY PORT — Laporan Dwell Time'])
                ws.append([f'{start_date} s/d {end_date}'])
                ws.append([])
                ws.append(['Kategori', 'Jumlah'])
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill
                for cat, cnt in dist.items():
                    ws.append([cat, cnt])

                ws.append([])
                headers = ['ISO Code', 'Tipe', 'Size', 'Gate In', 'Gate Out', 'Dwell (jam)', 'Kategori']
                ws.append(headers)
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill
                for c in details:
                    ws.append([
                        c.iso_code, c.container_type, c.size,
                        c.gate_in_time.strftime('%Y-%m-%d %H:%M') if c.gate_in_time else '',
                        c.gate_out_time.strftime('%Y-%m-%d %H:%M') if c.gate_out_time else '',
                        float(c.dwell_time_hours) if c.dwell_time_hours else '',
                        c.dwell_category
                    ])
                _auto_width(ws)

            fname = f'dwell_report_{date_range}_{_timestamp()}.xlsx'
            return _build_excel(fname, build_xl), fname

    # ── 4. Vessel Manifest Report ─────────────────────────────────────────────

    @staticmethod
    def generate_vessel_report(vessel_id, fmt='pdf'):
        vessel, loaded, discharged = ReportData.get_vessel_manifest(vessel_id)
        if not vessel:
            return None, None

        if fmt == 'pdf':
            def build(doc, styles):
                from reportlab.platypus import Paragraph, Spacer
                from reportlab.lib.units import cm
                story = _pdf_header(
                    styles,
                    f'Manifest Kapal — {vessel.vessel_name}',
                    subtitle=f'Voyage: {vessel.voyage_number or "-"} | '
                             f'IMO: {vessel.imo_number or "-"}'
                )

                if loaded:
                    story.append(Paragraph(f'<b>Muatan ({len(loaded)} kontainer)</b>',
                                           styles['Heading4']))
                    ld_data = [['ISO Code', 'Tipe', 'Size', 'Berat (kg)', 'Shipper']]
                    for c in loaded:
                        ld_data.append([
                            c.iso_code, c.container_type, c.size,
                            str(c.weight_kg), c.shipper or '-'
                        ])
                    story.append(_styled_table(ld_data, col_widths=[90, 60, 50, 80, 150]))
                    story.append(Spacer(1, 0.3 * cm))

                if discharged:
                    story.append(Paragraph(f'<b>Bongkaran ({len(discharged)} kontainer)</b>',
                                           styles['Heading4']))
                    dc_data = [['ISO Code', 'Tipe', 'Size', 'Berat (kg)', 'Consignee']]
                    for c in discharged:
                        dc_data.append([
                            c.iso_code, c.container_type, c.size,
                            str(c.weight_kg), c.consignee or '-'
                        ])
                    story.append(_styled_table(dc_data, col_widths=[90, 60, 50, 80, 150]))
                return story

            fname = f'vessel_manifest_{vessel.vessel_name.replace(" ", "_")}_{_timestamp()}.pdf'
            return _build_pdf(fname, build), fname

        else:
            def build_xl(wb):
                ws = wb.active
                ws.title = 'Manifest'
                font, fill, align = _excel_header_style()
                ws.append([f'Manifest Kapal: {vessel.vessel_name}'])
                ws.append([f'Voyage: {vessel.voyage_number or "-"}'])
                ws.append([])

                ws.append(['=== MUATAN ==='])
                ws.append(['ISO Code', 'Tipe', 'Size', 'Berat (kg)', 'Shipper', 'Cargo'])
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill
                for c in loaded:
                    ws.append([c.iso_code, c.container_type, c.size,
                               float(c.weight_kg), c.shipper or '', c.cargo_desc or ''])

                ws.append([])
                ws.append(['=== BONGKARAN ==='])
                ws.append(['ISO Code', 'Tipe', 'Size', 'Berat (kg)', 'Consignee', 'Cargo'])
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill
                for c in discharged:
                    ws.append([c.iso_code, c.container_type, c.size,
                               float(c.weight_kg), c.consignee or '', c.cargo_desc or ''])
                _auto_width(ws)

            fname = f'vessel_manifest_{vessel.vessel_name.replace(" ", "_")}_{_timestamp()}.xlsx'
            return _build_excel(fname, build_xl), fname

    # ── 5. Monthly Throughput Report ──────────────────────────────────────────

    @staticmethod
    def generate_throughput_report(month, year, fmt='excel'):
        month = int(month)
        year = int(year)
        data, start, end = ReportData.get_monthly_throughput(month, year)
        month_str = start.strftime('%B %Y')

        if fmt == 'pdf':
            def build(doc, styles):
                from reportlab.platypus import Paragraph, Spacer
                from reportlab.lib.units import cm
                story = _pdf_header(styles, f'Laporan Throughput — {month_str}')

                tbl = [['Tanggal', 'Gate In', 'Gate Out', 'Loading', 'Discharging', 'Total']]
                grand = {'GATE_IN': 0, 'GATE_OUT': 0, 'LOADING': 0, 'DISCHARGING': 0}
                for d_str, ops in sorted(data.items()):
                    total = sum(ops.values())
                    tbl.append([
                        d_str,
                        str(ops.get('GATE_IN', 0)),
                        str(ops.get('GATE_OUT', 0)),
                        str(ops.get('LOADING', 0)),
                        str(ops.get('DISCHARGING', 0)),
                        str(total)
                    ])
                    for k in grand:
                        grand[k] += ops.get(k, 0)

                grand_total = sum(grand.values())
                tbl.append(['TOTAL',
                            str(grand['GATE_IN']), str(grand['GATE_OUT']),
                            str(grand['LOADING']), str(grand['DISCHARGING']),
                            str(grand_total)])
                story.append(_styled_table(tbl, col_widths=[80, 60, 60, 60, 80, 60]))
                return story

            fname = f'throughput_{year}_{month:02d}_{_timestamp()}.pdf'
            return _build_pdf(fname, build), fname

        else:
            def build_xl(wb):
                ws = wb.active
                ws.title = f'Throughput {month_str}'
                font, fill, align = _excel_header_style()
                ws.append([f'LUNA BAY PORT — Throughput Bulanan: {month_str}'])
                ws.append([])
                headers = ['Tanggal', 'Gate In', 'Gate Out', 'Loading', 'Discharging', 'Total']
                ws.append(headers)
                for cell in ws[ws.max_row]:
                    cell.font = font
                    cell.fill = fill

                grand = {k: 0 for k in ['GATE_IN', 'GATE_OUT', 'LOADING', 'DISCHARGING']}
                for d_str, ops in sorted(data.items()):
                    total = sum(ops.values())
                    ws.append([
                        d_str,
                        ops.get('GATE_IN', 0), ops.get('GATE_OUT', 0),
                        ops.get('LOADING', 0), ops.get('DISCHARGING', 0),
                        total
                    ])
                    for k in grand:
                        grand[k] += ops.get(k, 0)

                from openpyxl.styles import Font
                ws.append(['TOTAL',
                           grand['GATE_IN'], grand['GATE_OUT'],
                           grand['LOADING'], grand['DISCHARGING'],
                           sum(grand.values())])
                for cell in ws[ws.max_row]:
                    cell.font = Font(bold=True)
                _auto_width(ws)

            fname = f'throughput_{year}_{int(month):02d}_{_timestamp()}.xlsx'
            return _build_excel(fname, build_xl), fname
