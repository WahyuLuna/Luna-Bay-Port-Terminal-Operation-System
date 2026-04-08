import os
import re
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename
from flask import current_app
from app.extensions import db
from app.models.document import Document
from app.data_manager.audit_data import AuditData

ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png'}
MAX_SIZE_BYTES = 10 * 1024 * 1024  # 10MB


def _allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


class DocumentService:

    @staticmethod
    def upload_document(container_id, file, doc_type, user_id, description=None):
        """
        Upload dokumen untuk kontainer tertentu.
        Returns (document, error_message)
        """
        if not file or file.filename == '':
            return None, 'Tidak ada file yang dipilih.'

        if not _allowed_file(file.filename):
            return None, 'Tipe file tidak diizinkan. Hanya PDF, JPG, PNG.'

        # Cek ukuran file
        file.seek(0, 2)
        size = file.tell()
        file.seek(0)
        if size > MAX_SIZE_BYTES:
            return None, 'Ukuran file melebihi batas 10MB.'

        # Ambil ISO code dari container
        from app.models.container import Container
        container = Container.query.get(container_id)
        if not container:
            return None, 'Kontainer tidak ditemukan.'

        iso_code = container.iso_code
        ext = file.filename.rsplit('.', 1)[1].lower()
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        unique_id = uuid.uuid4().hex[:8]
        filename = f"{iso_code}_{doc_type}_{timestamp}_{unique_id}.{ext}"
        filename = secure_filename(filename)

        # Buat direktori
        upload_base = current_app.config['UPLOAD_FOLDER']
        save_dir = os.path.join(upload_base, iso_code, doc_type)
        os.makedirs(save_dir, exist_ok=True)

        save_path = os.path.join(save_dir, filename)
        file.save(save_path)

        # Relative path untuk disimpan ke DB
        rel_path = os.path.join(iso_code, doc_type, filename)

        doc = Document(
            container_id=container_id,
            doc_type=doc_type,
            doc_name=file.filename,
            file_path=rel_path,
            file_size_kb=round(size / 1024),
            file_extension=ext,
            description=description,
            uploaded_by=user_id
        )
        try:
            db.session.add(doc)
            db.session.flush()

            AuditData.log(
                user_id=user_id,
                action='CREATE',
                table_name='documents',
                record_id=doc.id,
                new_values={'container_id': container_id, 'doc_type': doc_type, 'filename': filename}
            )

            db.session.commit()
        except Exception as e:
            db.session.rollback()
            # Hapus file yang sudah tersimpan jika DB gagal
            if os.path.exists(save_path):
                os.remove(save_path)
            return None, f"Gagal menyimpan dokumen ke database: {str(e)}"

        return doc, None

    @staticmethod
    def get_documents(container_id):
        return Document.query.filter_by(container_id=container_id).order_by(
            Document.uploaded_at.desc()
        ).all()

    @staticmethod
    def get_document(doc_id):
        return Document.query.get(doc_id)

    @staticmethod
    def get_all(page=1, per_page=20, doc_type=None, container_iso=None):
        from app.models.container import Container
        query = Document.query.join(Container, Document.container_id == Container.id)
        if doc_type:
            query = query.filter(Document.doc_type == doc_type)
        if container_iso:
            query = query.filter(Container.iso_code.ilike(f'%{container_iso}%'))
        query = query.order_by(Document.uploaded_at.desc())
        return query.paginate(page=page, per_page=per_page, error_out=False)

    @staticmethod
    def get_full_path(doc):
        upload_base = os.path.abspath(current_app.config['UPLOAD_FOLDER'])
        full_path = os.path.abspath(os.path.join(upload_base, doc.file_path))
        if not full_path.startswith(upload_base + os.sep):
            raise ValueError("Path traversal terdeteksi — akses ditolak.")
        return full_path

    @staticmethod
    def delete_document(doc_id, user_id):
        """
        Hapus file dan record dokumen. SA only.
        Returns (True, None) atau (False, error_message)
        """
        doc = Document.query.get(doc_id)
        if not doc:
            return False, 'Dokumen tidak ditemukan.'

        # Hapus file fisik
        full_path = DocumentService.get_full_path(doc)
        if os.path.exists(full_path):
            os.remove(full_path)

        AuditData.log(
            user_id=user_id,
            action='DELETE',
            table_name='documents',
            record_id=doc_id,
            old_values={'container_id': doc.container_id, 'doc_type': doc.doc_type,
                        'doc_name': doc.doc_name}
        )

        db.session.delete(doc)
        db.session.commit()  # Commit audit log + delete dalam satu transaksi
        return True, None
