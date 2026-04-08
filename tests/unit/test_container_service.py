"""Unit tests for ContainerService — ISO validation and status transitions."""
from app.services.container_service import ContainerService, VALID_TRANSITIONS


class TestValidateIsoCode:

    def test_valid_iso_code(self):
        valid, error = ContainerService.validate_iso_code('MSCU1234567')
        assert valid is True
        assert error is None

    def test_valid_iso_code_lowercase(self):
        valid, error = ContainerService.validate_iso_code('mscu1234567')
        assert valid is True

    def test_invalid_too_short(self):
        valid, error = ContainerService.validate_iso_code('ABC123')
        assert valid is False
        assert 'Format ISO code' in error

    def test_invalid_no_letters(self):
        valid, error = ContainerService.validate_iso_code('12345678901')
        assert valid is False

    def test_invalid_no_digits(self):
        valid, error = ContainerService.validate_iso_code('ABCDEFGHIJK')
        assert valid is False

    def test_invalid_empty(self):
        valid, error = ContainerService.validate_iso_code('')
        assert valid is False
        assert 'kosong' in error

    def test_invalid_none(self):
        valid, error = ContainerService.validate_iso_code(None)
        assert valid is False

    def test_invalid_three_letters_seven_digits(self):
        valid, error = ContainerService.validate_iso_code('MSC1234567')
        assert valid is False

    def test_valid_with_whitespace(self):
        valid, error = ContainerService.validate_iso_code('  MSCU1234567  ')
        assert valid is True


class TestValidTransitions:

    def test_gi_to_iy(self):
        assert 'IY' in VALID_TRANSITIONS['GI']

    def test_iy_can_go_to_multiple(self):
        allowed = VALID_TRANSITIONS['IY']
        assert 'LD' in allowed
        assert 'GO' in allowed
        assert 'YM' in allowed

    def test_go_is_final(self):
        assert VALID_TRANSITIONS['GO'] == []

    def test_gi_cannot_go_directly_to_go(self):
        assert 'GO' not in VALID_TRANSITIONS['GI']

    def test_ld_can_return_to_iy(self):
        assert 'IY' in VALID_TRANSITIONS['LD']


class TestValidateAndSetStatus:

    def test_valid_transition(self, app):
        with app.app_context():
            from app.models.container import Container
            c = Container(iso_code='ABCD1234567', status='GI')
            success, error = ContainerService.validate_and_set_status(c, 'IY')
            assert success is True
            assert c.status == 'IY'

    def test_invalid_transition(self, app):
        with app.app_context():
            from app.models.container import Container
            c = Container(iso_code='ABCD1234567', status='GI')
            success, error = ContainerService.validate_and_set_status(c, 'GO')
            assert success is False
            assert 'tidak valid' in error
            assert c.status == 'GI'  # unchanged

    def test_final_status_cannot_transition(self, app):
        with app.app_context():
            from app.models.container import Container
            c = Container(iso_code='ABCD1234567', status='GO')
            success, error = ContainerService.validate_and_set_status(c, 'IY')
            assert success is False
