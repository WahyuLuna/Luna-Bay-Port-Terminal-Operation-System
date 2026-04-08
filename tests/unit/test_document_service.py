"""Unit tests for DocumentService — path traversal and file extension validation."""


class TestAllowedFile:

    def test_pdf_allowed(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('invoice.pdf') is True

    def test_jpg_allowed(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('photo.jpg') is True

    def test_png_allowed(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('scan.png') is True

    def test_exe_rejected(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('malware.exe') is False

    def test_no_extension_rejected(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('noext') is False

    def test_double_extension(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('file.pdf.exe') is False

    def test_case_insensitive(self):
        from app.services.document_service import _allowed_file
        assert _allowed_file('DOC.PDF') is True


class TestPathTraversal:

    def test_traversal_rejected(self, app):
        with app.app_context():
            from app.services.document_service import DocumentService
            from app.models.document import Document
            doc = Document(file_path='../../etc/passwd')
            try:
                DocumentService.get_full_path(doc)
                assert False, "Should have raised ValueError"
            except ValueError as e:
                assert 'traversal' in str(e).lower()

    def test_normal_path_accepted(self, app):
        with app.app_context():
            from app.services.document_service import DocumentService
            from app.models.document import Document
            doc = Document(file_path='MSCU1234567/BL/file.pdf')
            # Should not raise
            path = DocumentService.get_full_path(doc)
            assert 'MSCU1234567' in path
