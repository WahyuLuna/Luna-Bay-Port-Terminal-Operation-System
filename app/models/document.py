from app.extensions import db
from datetime import datetime


class Document(db.Model):
    __tablename__ = 'documents'

    id = db.Column(db.Integer, primary_key=True)
    container_id = db.Column(db.Integer, db.ForeignKey('containers.id', ondelete='CASCADE'),
                             nullable=False)
    doc_type = db.Column(
        db.Enum('BL', 'PACKING_LIST', 'INVOICE', 'PEB', 'PIB',
                'SURAT_JALAN', 'DO', 'MANIFEST', 'OTHER',
                name='doc_type_enum'),
        nullable=False
    )
    doc_name = db.Column(db.String(200), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    file_size_kb = db.Column(db.Integer, nullable=True)
    file_extension = db.Column(db.String(10), nullable=True)
    description = db.Column(db.Text, nullable=True)

    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    uploader = db.relationship('User', backref='uploaded_documents')

    @property
    def type_label(self):
        labels = {
            'BL': 'Bill of Lading',
            'PACKING_LIST': 'Packing List',
            'INVOICE': 'Invoice',
            'PEB': 'PEB',
            'PIB': 'PIB',
            'SURAT_JALAN': 'Surat Jalan',
            'DO': 'Delivery Order',
            'MANIFEST': 'Manifest',
            'OTHER': 'Lainnya'
        }
        return labels.get(self.doc_type, self.doc_type)

    def __repr__(self):
        return f'<Document {self.doc_name} [{self.doc_type}]>'
