"""Tests du format unique des erreurs de l'API(carte #52)"""
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient, APITestCase

from config.exceptions import first_message
from config.test_helpers import client_for, make_user, make_team, make_match
from posts.models import Post
from interactions.models import Comment
from messaging.models import Conversation, Message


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


class EmailNotVerifiedTests(APITestCase):
    """Carte #77 : publier, commenter, écrire et envoyer un média réservés aux comptes vérifiés."""

    def setUp(self):
        self.sophie = make_user('sophie', email_verified=False)
        self.api = client_for(self.sophie)
        lucas = make_user('lucas', email_verified=True)
        match = make_match(make_team('Toulouse FC'), make_team('Blagnac FC'))
        self.post = Post.objects.create(author=lucas, match=match)
        self.conversation = Conversation.objects.create(user1=self.sophie, user2=lucas)

    def assert_email_not_verified(self, response):
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'EMAIL_NOT_VERIFIED')

    def test_cannot_publish(self):
        photo = {'media_type': 'photo', 'media_url': 'https://pub-test.r2.dev/uploads/1.jpg'}
        response = self.api.post('/api/posts/', {'match_id': self.post.match_id, 'medias': [photo]}, format='json')
        self.assert_email_not_verified(response)
        self.assertEqual(Post.objects.count(), 1)

    def test_cannot_comment(self):
        response = self.api.post(f'/api/posts/{self.post.id}/comments/', {'content': 'Bravo !'}, format='json')
        self.assert_email_not_verified(response)
        self.assertFalse(Comment.objects.exists())

    def test_cannot_write_a_message(self):
        response = self.api.post(f'/api/conversations/{self.conversation.id}/messages/', {'content': 'Salut'}, format='json')
        self.assert_email_not_verified(response)
        self.assertFalse(Message.objects.exists())

    def test_cannot_get_an_upload_url(self):
        response = self.api.post('/api/media/presign/', {'file_name': 'photo.jpg', 'content_type': 'image/jpeg'}, format='json')
        self.assert_email_not_verified(response)

    def test_reading_and_liking_stay_allowed(self):
        self.assertEqual(self.api.get('/api/feed/').status_code, 200)
        self.assertEqual(self.api.post(f'/api/posts/{self.post.id}/like/').status_code, 200)


class JwtMessagesTests(APITestCase):
    """Carte #53 : les erreurs de jeton (SimpleJWT) sont en français, au format de l'API."""

    def assert_french_401(self, response, detail):
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data, {'code': 'NOT_AUTHENTICATED', 'detail': detail})

    def test_malformed_header(self):
        # « Bearer » sans jeton : le cas vu en production le 09/12/2026
        response = self.client.get('/api/auth/me/', HTTP_AUTHORIZATION='Bearer')
        self.assert_french_401(response, "En-tête d'authentification mal formé.")

    def test_invalid_access_token(self):
        response = self.client.get('/api/auth/me/', HTTP_AUTHORIZATION='Bearer pas-un-jeton')
        self.assert_french_401(response, 'Session expirée ou invalide. Reconnecte-toi.')

    def test_invalid_refresh_token(self):
        response = self.client.post('/api/auth/refresh/', {'refresh': 'pas-un-jeton'}, format='json')
        self.assert_french_401(response, 'Session expirée ou invalide. Reconnecte-toi.')
    