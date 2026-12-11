"""Tests du format unique des erreurs de l'API(carte #52)"""
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient, APITestCase

from config.exceptions import first_message
from config.test_helpers import client_for, make_user


class ErrorFormatTests(APITestCase):
    """Chaque erreur de l'API doit avoir la forle { "code": ..., "detail": ... }"""
    def setUp(self):
        # Carte #50 : les compteurs de limitation sont dans le cache, qui n'est pas vidé entre les tests
        cache.clear()


    def assert_error(self, response, status_code, code):
        self.assertEqual(response.status_code, status_code)
        self.assertEqual(response.data['code'], code)
        self.assertIsInstance(response.data['detail'], str)
        self.assertNotEqual(response.data['detail'], '')

    def test_missing_token_returns_not_authenticated_in_french(self):
        response = APIClient().get('/api/feed/')
        self.assert_error(response, 401, 'NOT_AUTHENTICATED')
        self.assertEqual(response.data['detail'], "Informations d'authentification non fournies.")

    def test_unknown_post_returns_not_found(self):
        response = client_for(make_user('maxime')).get('/api/posts/9999/')
        self.assert_error(response, 404, 'NOT_FOUND')
        self.assertEqual(response.data['detail'], 'Ressource introuvable.')

    def test_admin_only_route_returns_forbidden(self):
        response = client_for(make_user('yamina')).post('/api/clubs/', {'name': 'FC Holberton', 'city': 'Toulouse'}, format='json')
        self.assert_error(response, 403, 'FORBIDDEN')
        self.assertEqual(response.data['detail'], 'Accès réservé aux administrateurs.')

    def test_wrong_password_returns_invalid_credentials(self):
        make_user('mathieu')
        response = APIClient().post('/api/auth/login/', {'email': 'mathieu@example.com', 'password': 'faux'}, format='json')
        self.assert_error(response, 401, 'INVALID_CREDENTIALS')
        self.assertEqual(response.data['detail'], 'Email ou mot de passe incorrect.')

    def test_validation_error_gives_first_message_and_fields(self):
        make_user('lydie')
        data = {'username': 'autre', 'email': 'lydie@example.com', 'password': 'Holberton2026!'}
        response = APIClient().post('/api/auth/register/', data, format='json')
        self.assert_error(response, 400, 'VALIDATION_ERROR')
        self.assertIn('email', response.data['fields'])


class FirstMessageTests(SimpleTestCase):
    """La fonction first_message trouve le premier message, même imbriqué."""

    def test_returns_first_message_of_first_field(self):
        errors = {'email': ['Email déjà utilisé.'], 'password': ['Trop court.']}
        self.assertEqual(first_message(errors), 'Email déjà utilisé.')

    def test_handles_nested_errors(self):
        errors = {'medias': [{'media_url': ['Adresse invalide.']}]}
        self.assertEqual(first_message(errors), 'Adresse invalide.')

    def test_handles_empty_errors(self):
        self.assertEqual(first_message({}), '')
