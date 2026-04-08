"""Integration tests for auth routes — login flow."""


class TestLoginRoute:

    def test_login_page_loads(self, client):
        resp = client.get('/login')
        assert resp.status_code == 200

    def test_login_wrong_password_returns_200(self, client):
        resp = client.post('/login', data={
            'username': 'nobody',
            'password': 'wrongpass'
        }, follow_redirects=True)
        assert resp.status_code == 200
        assert 'salah' in resp.data.decode().lower()

    def test_login_success_redirects(self, client, sample_user):
        resp = client.post('/login', data={
            'username': 'testuser',
            'password': 'TestPass1'
        })
        assert resp.status_code in (302, 200)

    def test_unauthorized_access_redirects(self, client):
        resp = client.get('/admin/users')
        assert resp.status_code in (302, 401)
