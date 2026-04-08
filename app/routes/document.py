import os
from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, send_file, abort)
from flask_login import login_required, current_user
from app.services.auth_service import role_required
from app.services.document_service import DocumentService

document_bp = Blueprint('document', __name__)

DOC_TYPES = ['BL', 'PACKING_LIST', 'INVOICE', 'PEB', 'PIB',
             'SURAT_JALAN', 'DO', 'MANIFEST', 'OTHER']


@document_bp.route('/documents')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def list():
    page = request.args.get('page', 1, type=int)
    doc_type = request.args.get('doc_type') or None
    container_iso = request.args.get('iso') or None

    docs = DocumentService.get_all(
        page=page, per_page=20,
        doc_type=doc_type,
        container_iso=container_iso
    )
    return render_template('document/list.html',
                           docs=docs,
                           doc_types=DOC_TYPES,
                           current_doc_type=doc_type,
                           current_iso=container_iso)


@document_bp.route('/documents/upload', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def upload():
    container_id = request.args.get('container_id', type=int)

    if request.method == 'POST':
        container_id = request.form.get('container_id', type=int)
        doc_type = request.form.get('doc_type', '')
        description = request.form.get('description', '').strip() or None
        file = request.files.get('file')

        if not container_id:
            flash('Pilih kontainer terlebih dahulu.', 'danger')
            return redirect(request.referrer or url_for('document.upload'))

        doc, err = DocumentService.upload_document(
            container_id=container_id,
            file=file,
            doc_type=doc_type,
            user_id=current_user.id,
            description=description
        )
        if err:
            flash(err, 'danger')
            return render_template('document/upload.html',
                                   doc_types=DOC_TYPES,
                                   container_id=container_id)

        flash(f'Dokumen "{doc.doc_name}" berhasil diupload.', 'success')
        return redirect(url_for('container.detail', id=container_id))

    # GET - ambil daftar kontainer untuk dropdown (hanya jika belum ada container_id)
    from app.data_manager.container_data import ContainerData
    containers = ContainerData.get_active() if container_id is None else []

    return render_template('document/upload.html',
                           doc_types=DOC_TYPES,
                           container_id=container_id,
                           containers=containers)


@document_bp.route('/documents/<int:doc_id>/download')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def download(doc_id):
    doc = DocumentService.get_document(doc_id)
    if not doc:
        abort(404)

    full_path = DocumentService.get_full_path(doc)
    if not os.path.exists(full_path):
        flash('File tidak ditemukan di server.', 'danger')
        return redirect(url_for('document.list'))

    return send_file(full_path,
                     as_attachment=True,
                     download_name=doc.doc_name)


@document_bp.route('/documents/<int:doc_id>/delete', methods=['POST'])
@login_required
@role_required(['SA'])
def delete(doc_id):
    ok, err = DocumentService.delete_document(doc_id, current_user.id)
    if err:
        flash(err, 'danger')
    else:
        flash('Dokumen berhasil dihapus.', 'success')
    return redirect(request.referrer or url_for('document.list'))
