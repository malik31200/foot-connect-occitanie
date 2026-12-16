from datetime import timedelta
from django.utils import timezone
from unittest import mock
from django.core.cache import cache
from django.urls import reverse
from django.test import override_settings
from django.conf import settings
from botocore.exceptions import ClientError
from rest_framework_simplejwt import serializers as jwt_serializers
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from .models import User, PasswordResetToken, EmailVerificationCode
from .views import LoginView, ResetPasswordView

class AuthTests(APITestCase):
    def setUp(self):
        # Carte #50 : les compteurs de limitation sont dans le cache, qui n'est pas vidé entre les tests
        cache.clear()


    def test_register(self):
        data = {
            'username': 'testuser',
            'email': 'test@test.com',
            'password': 'Football2026!'
        }
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['email'], 'test@test.com')
        self.assertEqual(response.data['role'], 'user')

    def test_register_saves_chosen_sport_role(self):
        data = {'username': 'joueur1', 'email': 'joueur1@test.com', 'password': 'Football2026!', 'sport_role': 'joueur'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['sport_role'], 'joueur')
        self.assertEqual(User.objects.get(email='joueur1@test.com').sport_role, 'joueur')

    def test_register_without_sport_role_defaults_to_supporter(self):
        data = {'username': 'fan1', 'email': 'fan1@test.com', 'password': 'Football2026!'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['sport_role'], 'supporter')

    def test_register_rejects_unknown_sport_role(self):
        data = {'username': 'pirate', 'email': 'pirate@test.com', 'password': 'Football2026!', 'sport_role': 'arbitre'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')
        self.assertIn('sport_role', response.data['fields'])


    def test_login(self):
        User.objects.create_user(
            username='testuser',
            email='test@test.com',
            password='Test1234!'
        )

        data = {'email': 'test@test.com', 'password': 'Test1234!'}
        response = self.client.post('/api/auth/login/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_bad_password(self):
        User.objects.create_user(
            username='testuser',
            email='test@test.com',
            password='Test1234!'
        )

        data = {'email': 'test@test.com', 'password': 'Bad_password'}
        response = self.client.post('/api/auth/login/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_authentifie(self):
        user = User.objects.create_user(
            username='testuser',
            email='test@test.com',
            password='Test1234!'
        )

        self.client.force_authenticate(user=user)
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['email'],'test@test.com' )

    def test_me_no_authenticated(self):
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)



class StatsTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.user = User.objects.create_user(username='joueur', email='j@test.com', password='Test1234!')
        self.admin = User.objects.create_user(username='admin', email='a@test.com', password='Test1234!', role='admin')

    def auth(self, user):
        from rest_framework_simplejwt.tokens import RefreshToken
        token = RefreshToken.for_user(user).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_activity_recorded_once_per_day(self):
        from .models import DailyActivity
        self.auth(self.user)
        self.client.get('/api/auth/me/')
        self.client.get('/api/auth/me/')
        self.assertEqual(DailyActivity.objects.filter(user=self.user).count(), 1)

    def test_admin_activity_not_recorded(self):
        from .models import DailyActivity
        self.auth(self.admin)
        self.client.get('/api/auth/me/')
        self.assertEqual(DailyActivity.objects.count(), 0)

    def test_stats_admin_only(self):
        self.auth(self.user)
        response = self.client.get('/api/admin/stats/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_stats_content(self):
        self.auth(self.user)
        self.client.get('/api/auth/me/')  # le joueur utilise l'appli aujourd'hui
        self.auth(self.admin)
        response = self.client.get('/api/admin/stats/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['kpis']['users_total'], 1)  # admin exclu
        self.assertEqual(response.data['kpis']['active_today'], 1)
        self.assertEqual(len(response.data['daily']), 30)
        self.assertEqual(response.data['daily'][-1]['active'], 1)
        self.assertEqual(response.data['daily'][-1]['signups'], 1)


class AccountTests(APITestCase):
    """Compte utilisateur : inscription, connexion, profil, mot de passe, suppression."""

    def setUp(self):
        cache.clear()
        from config.test_helpers import make_user, client_for
        self.make_user, self.client_for = make_user, client_for
        self.user = make_user('sophie')

    def test_register_rejects_duplicate_email_and_weak_password(self):
        data = {'username': 'autre', 'email': 'sophie@example.com', 'password': '1234'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')
        self.assertIn('email', response.data['fields'])
        self.assertIn('password', response.data['fields'])

    def test_duplicate_email_message_is_natural_french(self):
        data = {'username': 'autre', 'email': 'sophie@example.com', 'password': 'Football2026!'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['detail'], 'Un compte existe déjà avec cet email.')

    def test_register_requires_12_characters(self):
        data = {'username': 'autre', 'email': 'autre@example.com', 'password': 'Foot2026!'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.data['fields'])

    def test_register_requires_3_character_types(self):
        data = {'username': 'autre', 'email': 'autre@example.com', 'password': 'footballoccitanie'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.data['fields'])

    def test_reset_password_uses_same_rules_as_register(self):
        from .models import PasswordResetToken
        code = PasswordResetToken.create_for(self.user)
        data = {'email': 'sophie@example.com','code': code, 'new_password': 'abc123'}
        response = self.client.post('/api/auth/reset-password/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('new_password', response.data['fields'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Football2026!'))

    def test_register_rejects_same_email_with_capitals(self):
        data = {'username': 'autre', 'email': 'Sophie@example.com', 'password': 'Football2026!'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.data['fields'])
        self.assertEqual(User.objects.count(), 1)

    def test_register_saves_email_in_lowercase(self):
        data = {'username': 'lucas', 'email': 'Lucas@Example.com', 'password': 'Football2026!'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(User.objects.get(username='lucas').email, 'lucas@example.com')

    def test_login_ignores_email_case(self):
        data = {'email': 'Sophie@example.com', 'password': 'Football2026!'}
        response = self.client.post('/api/auth/login/', data, format='json')
        self.assertEqual(response.status_code, 200)

    def test_forgot_password_works_for_account_created_with_capitals(self):
        from unittest import mock
        User.objects.create_user(username='lydie', email='Lydie@example.com', password='Football2026!')
        with mock.patch('users.views.send_reset_email', return_value=True) as send:
            self.client.post('/api/auth/forgot-password/', {'email': 'lydie@example.com'}, format='json') 
        self.assertEqual(send.call_count, 1)
            
    def test_password_is_hashed_in_database(self):
        self.assertNotEqual(self.user.password, 'Football2026!')
        self.assertTrue(self.user.check_password('Football2026!'))

    def test_refresh_token_returns_new_access_token(self):
        login = self.client.post('/api/auth/login/', {'email': 'sophie@example.com', 'password': 'Football2026!'}, format='json')
        response = self.client.post('/api/auth/refresh/', {'refresh': login.data['refresh']}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)

    def test_invalid_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer jeton-invalide')
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)

    def test_update_profile(self):
        client = self.client_for(self.user)
        response = client.patch('/api/auth/me/', {'sport_role': 'coach', 'club_name': 'Blagnac FC'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['sport_role'], 'coach')

    def test_user_cannot_promote_himself_admin(self):
        client = self.client_for(self.user)
        client.patch('/api/auth/me/', {'role': 'admin'}, format='json')
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, 'user')

    def test_delete_account_removes_all_personal_data(self):
        from posts.models import Post
        from interactions.models import Comment
        post = Post.objects.create(author=self.user, caption='souvenir')
        Comment.objects.create(post=post, author=self.user, content='bravo')
        response = self.client_for(self.user).delete('/api/auth/me/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(User.objects.filter(email='sophie@example.com').exists())
        self.assertEqual(Post.objects.count(), 0)
        self.assertEqual(Comment.objects.count(), 0)

    def test_forgot_password_same_answer_whether_email_exists_or_not(self):
        from unittest import mock
        from .models import PasswordResetToken
        with mock.patch('users.views.send_reset_email', return_value=True) as send:
            known = self.client.post('/api/auth/forgot-password/', {'email': 'sophie@example.com'}, format='json')
            unknown = self.client.post('/api/auth/forgot-password/', {'email': 'inconnu@example.com'}, format='json')
        self.assertEqual(known.status_code, 200)
        self.assertEqual(known.data, unknown.data)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(PasswordResetToken.objects.filter(user=self.user).count(), 1)

    def test_reset_password_with_valid_code(self):
        from .models import PasswordResetToken
        code = PasswordResetToken.create_for(self.user)
        data = {'email': 'sophie@example.com', 'code': code, 'new_password': 'NouveauMdp2026!'}
        response = self.client.post('/api/auth/reset-password/', data, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NouveauMdp2026!'))
        self.assertFalse(PasswordResetToken.objects.exists())  # code à usage unique

    def test_reset_password_rejects_wrong_or_expired_code(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import PasswordResetToken
        code = PasswordResetToken.create_for(self.user)
        wrong = self.client.post('/api/auth/reset-password/', {'email': 'sophie@example.com', 'code': '000000', 'new_password': 'NouveauMdp2026!'}, format='json')
        self.assertEqual(wrong.status_code, 400)
        PasswordResetToken.objects.filter(user=self.user).update(created_at=timezone.now() - timedelta(minutes=16))
        expired = self.client.post('/api/auth/reset-password/', {'email': 'sophie@example.com', 'code': code, 'new_password': 'NouveauMdp2026!'}, format='json')
        self.assertEqual(expired.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Football2026!'))

    def test_public_profile_does_not_expose_email(self):
        other = self.make_user('lucas')
        response = self.client_for(self.user).get(f'/api/users/{other.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('email', response.data)
        self.assertEqual(response.data['username'], 'lucas')


class AdminUserTests(APITestCase):
    """Gestion des utilisateurs par l'administrateur."""

    def setUp(self):
        from config.test_helpers import make_user, client_for
        self.client_for = client_for
        self.admin = make_user('admin', role='admin')
        self.user = make_user('sophie')

    def test_user_list_is_admin_only(self):
        self.assertEqual(self.client_for(self.user).get('/api/auth/admin/users/').status_code, 403)
        response = self.client_for(self.admin).get('/api/auth/admin/users/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_banned_user_cannot_log_in(self):
        response = self.client_for(self.admin).patch(f'/api/auth/admin/users/{self.user.id}/', {'action': 'ban'}, format='json')
        self.assertEqual(response.status_code, 200)
        login = self.client.post('/api/auth/login/', {'email': 'sophie@example.com', 'password': 'Football2026!'}, format='json')
        self.assertEqual(login.status_code, 401)

    def test_admin_cannot_ban_himself(self):
        response = self.client_for(self.admin).patch(f'/api/auth/admin/users/{self.admin.id}/', {'action': 'ban'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_non_admin_cannot_delete_user(self):
        other = User.objects.create_user(username='lucas', email='lucas@example.com', password='Football2026!')
        response = self.client_for(self.user).delete(f'/api/auth/admin/users/{other.id}/')
        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(id=other.id).exists())


class RateLimitTests(APITestCase):
    """Carte #50 : 5 requêtes par minute maximum sur les routes d'authentification"""

    ROUTES = [
        '/api/auth/login/',
        '/api/auth/register/',
        '/api/auth/forgot-password/',
        '/api/auth/reset-password/',
    ]

    def setUp(self):
        # Les compteurs sont dans le cache : on repart de zéro à chaque test
        cache.clear()

    def test_sixth_request_returns_429(self):
        for url in self.ROUTES:
            with self.subTest(url=url):
                for _ in range(5):
                    response = self.client.post(url, {}, format='json')
                    self.assertNotEqual(response.status_code, 429)
                response = self.client.post(url, {}, format='json')
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.data['code'], 'RATE_LIMITED')

    def test_limit_is_counted_per_ip(self):
        url = '/api/auth/login/'
        for _ in range(6):
            self.client.post(url, {}, format='json', REMOTE_ADDR='10.0.0.1')
        response = self.client.post(url, {}, format='json', REMOTE_ADDR='10.0.0.2')
        self.assertNotEqual(response.status_code, 429)


class LoginLockTests(APITestCase):
    """Carte #50 : compte bloqué 15 minutes après 5 échecs, compté par email et par IP."""

    def setUp(self):
        cache.clear()
        # On isole le blocage : la limitation par minute (étape 3) a ses propres tests
        patcher = mock.patch.object(LoginView, 'throttle_classes', [])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = User.objects.create_user(
            username='sophie', email='sophie@example.com', password='Football2026!'
        )

    def login(self, password, ip='10.0.0.1'):
        data = {'email': 'sophie@example.com', 'password': password}
        return self.client.post('/api/auth/login/', data, format='json', REMOTE_ADDR=ip)

    def fail(self, times, ip='10.0.0.1'):
        for _ in range(times):
            self.assertEqual(self.login('MauvaisMotDePasse1', ip).status_code, 401)

    def test_account_locked_after_5_failures(self):
        self.fail(5)
        response = self.login('Football2026!')
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data['code'], 'ACCOUNT_LOCKED')

    def test_lock_is_per_ip(self):
        self.fail(5, ip='10.0.0.1')
        self.assertEqual(self.login('Football2026!', ip='10.0.0.2').status_code, 200)

    def test_successful_login_resets_failures(self):
        self.fail(4)
        self.assertEqual(self.login('Football2026!').status_code, 200)
        self.fail(4)
        self.assertEqual(self.login('Football2026!').status_code, 200)

    def test_successful_reset_clears_failures(self):
        self.fail(5)
        code = PasswordResetToken.create_for(self.user)
        data = {'email': 'sophie@example.com', 'code': code, 'new_password': 'Toulouse2026!'}
        response = self.client.post('/api/auth/reset-password/', data, format='json', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.login('Toulouse2026!').status_code, 200)


class ResetCodeTests(APITestCase):
    """Carte #39 : code de réinitialisation  haché en base, invalide après 5 essais faux."""


    WRONG_CODE = '000000' # jamais généré : les codes vont de 100000 à 999999

    def setUp(self):
        cache.clear()
        # On isole la limite par code : la limite par minute (#50) a ses propres tests
        patcher = mock.patch.object(ResetPasswordView, 'throttle_classes', [])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = User.objects.create_user(
            username='sophie', email='sophie@example.com', password='Football2026!'
        )
        self.code = PasswordResetToken.create_for(self.user)

    def reset(self, code, ip='10.0.0.1'):
        data = {'email': 'sophie@example.com', 'code': code, 'new_password': 'Toulouse2026!'}
        return self.client.post('/api/auth/reset-password/', data, format='json', REMOTE_ADDR=ip)

    def test_code_is_hashed_in_database(self):
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertNotEqual(token.code, self.code)
        self.assertTrue(token.check_code(self.code))

    def test_sixth_attempt_is_refused_even_with_right_code(self):
        for _ in range(5):
            self.assertEqual(self.reset(self.WRONG_CODE).data['code'], 'INVALID_CODE')
        response = self.reset(self.code)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data['code'], 'TOO_MANY_ATTEMPTS')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Football2026!'))

    def test_attempts_are_counted_per_code_whatever_the_ip(self):
        for i in range(5):
            self.reset(self.WRONG_CODE, ip=f'10.0.0.{i}')
        self.assertEqual(self.reset(self.code, ip='10.0.0.99').status_code, 429)

    def test_new_code_works_after_lock(self):
        for _ in range(5):
            self.reset(self.WRONG_CODE)
        new_code = PasswordResetToken.create_for(self.user)
        self.assertEqual(self.reset(new_code).status_code, 200)


class EmailVerificationTests(APITestCase):
    """Carte #74 : code de vérification envoyé à l'inscription, haché, 5 essais au maximum."""

    WRONG_CODE = '000000'

    def setUp(self):
        cache.clear()
        from config.test_helpers import make_user, client_for
        self.user = make_user('sophie', email_verified=False)
        self.code = EmailVerificationCode.create_for(self.user)
        self.client = client_for(self.user)

    def verify(self, code):
        return self.client.post('/api/auth/verify-email/', {'code': code}, format='json')

    @override_settings(EMAIL_VERIFICATION_ENABLED=True)
    def test_register_sends_a_hashed_code(self):
        data = {'username': 'lucas', 'email': 'lucas@example.com', 'password': 'Football2026!'}
        with mock.patch('users.views.send_verification_email', return_value=True) as send:
            response = APIClient().post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email='lucas@example.com')
        self.assertFalse(user.email_verified)
        self.assertEqual(send.call_count, 1)
        sent_email, sent_code = send.call_args.args
        self.assertEqual(sent_email, 'lucas@example.com')
        token = EmailVerificationCode.objects.get(user=user)
        self.assertNotEqual(token.code, sent_code)
        self.assertTrue(token.check_code(sent_code))

    @override_settings(EMAIL_VERIFICATION_ENABLED=False)
    def test_register_without_verification_marks_account_verified(self):
        data = {'username': 'lucas', 'email': 'lucas@example.com', 'password': 'Football2026!'}
        with mock.patch('users.views.send_verification_email', return_value=True) as send:
            response = APIClient().post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertIs(response.data['email_verified'], True)
        user = User.objects.get(email='lucas@example.com')
        self.assertTrue(user.email_verified)
        self.assertEqual(send.call_count, 0)
        self.assertFalse(EmailVerificationCode.objects.filter(user=user).exists())

    def test_right_code_verifies_email(self):
        response = self.verify(self.code)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'email_verified': True})
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)
        self.assertFalse(EmailVerificationCode.objects.filter(user=self.user).exists())

    def test_wrong_code_is_counted(self):
        response = self.verify(self.WRONG_CODE)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'INVALID_CODE')
        self.assertEqual(EmailVerificationCode.objects.get(user=self.user).attempts, 1)

    def test_expired_code_is_refused(self):
        EmailVerificationCode.objects.filter(user=self.user).update(
            created_at=timezone.now() - timedelta(minutes=16)
        )
        response = self.verify(self.code)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'CODE_EXPIRED')
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_verified)

    def test_sixth_attempt_is_refused_even_with_right_code(self):
        for _ in range(5):
            self.verify(self.WRONG_CODE)
        response = self.verify(self.code)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data['code'], 'TOO_MANY_ATTEMPTS')

    def test_already_verified_returns_409(self):
        User.objects.filter(id=self.user.id).update(email_verified=True)
        response = self.verify(self.code)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'ALREADY_VERIFIED')

    def test_verify_requires_login(self):
        response = APIClient().post('/api/auth/verify-email/', {'code': self.code}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_me_returns_email_verified(self):
        response = self.client.get('/api/auth/me/')
        self.assertIs(response.data['email_verified'], False)


class ResendVerificationTests(APITestCase):
    """Carte #75 : redemander un code de vérification, au plus une fois par minute et par compte."""

    URL = '/api/auth/resend-verification/'

    def setUp(self):
        cache.clear()
        from config.test_helpers import make_user, client_for
        self.make_user, self.client_for = make_user, client_for
        self.user = make_user('sophie', email_verified=False)
        self.old_code = EmailVerificationCode.create_for(self.user)
        self.client = client_for(self.user)

    def resend(self, client=None, sent=True):
        with mock.patch('users.views.send_verification_email', return_value=sent) as send:
            response = (client or self.client).post(self.URL)
        return response, send

    def verify(self, code):
        return self.client.post('/api/auth/verify-email/', {'code': code}, format='json')

    def test_new_code_replaces_old_one(self):
        response, send = self.resend()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'detail': 'Un nouveau code a été envoyé.'})
        self.assertEqual(send.call_count, 1)
        sent_email, new_code = send.call_args.args
        self.assertEqual(sent_email, 'sophie@example.com')
        self.assertEqual(EmailVerificationCode.objects.filter(user=self.user).count(), 1)
        if new_code != self.old_code:  # une chance sur 900 000 de tirer le même code
            self.assertEqual(self.verify(self.old_code).data['code'], 'INVALID_CODE')
        self.assertEqual(self.verify(new_code).status_code, 200)

    def test_second_request_within_a_minute_is_limited(self):
        self.resend()
        response, send = self.resend()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data['code'], 'RATE_LIMITED')
        self.assertEqual(send.call_count, 0)

    def test_limit_is_counted_per_account(self):
        self.resend()
        other = self.make_user('lucas', email_verified=False)
        response, _ = self.resend(self.client_for(other))
        self.assertEqual(response.status_code, 200)

    def test_already_verified_returns_409(self):
        User.objects.filter(id=self.user.id).update(email_verified=True)
        response, send = self.resend()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'ALREADY_VERIFIED')
        self.assertEqual(send.call_count, 0)

    def test_resend_requires_login(self):
        response, _ = self.resend(APIClient())
        self.assertEqual(response.status_code, 401)

    def test_send_failure_still_returns_200(self):
        response, send = self.resend(sent=False)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(send.call_count, 1)

    def test_new_code_unlocks_after_5_wrong_codes(self):
        for _ in range(5):
            self.verify('000000')
        self.assertEqual(self.verify(self.old_code).status_code, 429)
        _, send = self.resend()
        new_code = send.call_args.args[1]
        self.assertEqual(self.verify(new_code).status_code, 200)


# Réglages SimpleJWT avec la rotation allumée (interrupteur JWT_ROTATE_REFRESH_TOKENS)
def rotation_on():
    """Allume la rotation pendant un test (interrupteur JWT_ROTATE_REFRESH_TOKENS).
    override_settings ne suffit pas : SimpleJWT garde les réglages lus à son premier chargement."""
    return mock.patch.object(jwt_serializers.api_settings, 'ROTATE_REFRESH_TOKENS', True)


class TokenRotationTests(APITestCase):
    """Carte #53 : rotation du jeton de rafraîchissement, derrière un interrupteur."""

    def setUp(self):
        from config.test_helpers import make_user
        self.user = make_user('sophie')
        self.refresh = str(RefreshToken.for_user(self.user))

    def renew(self, refresh):
        return self.client.post('/api/auth/refresh/', {'refresh': refresh}, format='json')

    def test_without_rotation_the_same_refresh_keeps_working(self):
        # Interrupteur éteint (comportement attendu par l'appli 1.0.8 des stores)
        first = self.renew(self.refresh)
        second = self.renew(self.refresh)
        self.assertEqual(first.status_code, 200)
        self.assertNotIn('refresh', first.data)
        self.assertEqual(second.status_code, 200)

    @rotation_on()
    def test_with_rotation_a_new_refresh_is_returned(self):
        response = self.renew(self.refresh)
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertNotEqual(response.data['refresh'], self.refresh)

    @rotation_on()
    def test_with_rotation_the_old_refresh_is_blacklisted(self):
        self.renew(self.refresh)
        response = self.renew(self.refresh)
        self.assertEqual(response.status_code, 401)

    @rotation_on()
    def test_with_rotation_the_new_refresh_works(self):
        new_refresh = self.renew(self.refresh).data['refresh']
        response = self.renew(new_refresh)
        self.assertEqual(response.status_code, 200)



class LogoutTests(APITestCase):
    """Carte #53 : la déconnexion met le jeton de rafraîchissement sur liste noire."""

    def setUp(self):
        from config.test_helpers import make_user
        self.user = make_user('sophie')
        self.refresh = str(RefreshToken.for_user(self.user))

    def logout(self, body):
        return self.client.post('/api/auth/logout/', body, format='json')

    def test_logout_blacklists_the_refresh(self):
        response = self.logout({'refresh': self.refresh})
        self.assertEqual(response.status_code, 200)
        # Après la déconnexion, la carte ne permet plus d'obtenir un ticket
        renew = self.client.post('/api/auth/refresh/', {'refresh': self.refresh}, format='json')
        self.assertEqual(renew.status_code, 401)

    def test_logout_with_an_invalid_token_is_rejected(self):
        response = self.logout({'refresh': 'pas-un-jeton'})
        self.assertEqual(response.status_code, 401)

    def test_logout_without_token_is_rejected(self):
        response = self.logout({})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')


class ChangePasswordTests(APITestCase):
    """Carte #27 : changer son mot de passe depuis le profil (ancien + nouveau)."""

    NEW_PASSWORD = 'NouveauMotDePasse2027!'

    def setUp(self):
        from config.test_helpers import make_user, client_for, PASSWORD
        cache.clear()
        self.old_password = PASSWORD
        self.user = make_user('lucas')
        # Une session ouverte sur un autre téléphone : elle doit être coupée après le changement
        self.other_refresh = str(RefreshToken.for_user(self.user))
        self.client = client_for(self.user)

    def change(self, old, new):
        return self.client.post(
            '/api/auth/change-password/',
            {'old_password': old, 'new_password': new},
            format='json',
        )

    def test_correct_old_password_changes_the_password(self):
        response = self.change(self.old_password, self.NEW_PASSWORD)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['detail'], 'Mot de passe modifié.')
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.NEW_PASSWORD))

    def test_wrong_old_password_is_rejected(self):
        response = self.change('PasLeBonMotDePasse1', self.NEW_PASSWORD)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'WRONG_PASSWORD')
        self.assertEqual(response.data['detail'], 'Ancien mot de passe incorrect.')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.old_password))

    def test_weak_new_password_is_rejected(self):
        response = self.change(self.old_password, 'motdepasse')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.old_password))

    def test_missing_fields_are_rejected(self):
        response = self.client.post('/api/auth/change-password/', {}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')

    def test_requires_to_be_logged_in(self):
        anonymous = APIClient()
        response = anonymous.post(
            '/api/auth/change-password/',
            {'old_password': self.old_password, 'new_password': self.NEW_PASSWORD},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_other_sessions_are_logged_out(self):
        response = self.change(self.old_password, self.NEW_PASSWORD)
        # L'ancienne session (autre téléphone) ne peut plus obtenir de ticket
        old = self.client.post('/api/auth/refresh/', {'refresh': self.other_refresh}, format='json')
        self.assertEqual(old.status_code, 401)
        # Les jetons renvoyés, eux, fonctionnent : ce téléphone reste connecté
        new = self.client.post('/api/auth/refresh/', {'refresh': response.data['refresh']}, format='json')
        self.assertEqual(new.status_code, 200)

    def test_sixth_attempt_returns_429(self):
        for _ in range(5):
            self.assertNotEqual(self.change('Faux1234567890', self.NEW_PASSWORD).status_code, 429)
        response = self.change('Faux1234567890', self.NEW_PASSWORD)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data['code'], 'RATE_LIMITED')


class AvatarTests(APITestCase):
    """Carte #42 : un nouvel avatar doit venir du dossier du compte et exister sur R2."""

    def setUp(self):
        from config.test_helpers import make_user, client_for
        self.make_user = make_user
        # Avatar à l'ancien format (avant la carte #42) : sans dossier de compte
        self.old_avatar = f'{settings.R2_PUBLIC_URL}/uploads/ancien.jpg'
        self.user = make_user('sophie', avatar_url=self.old_avatar)
        self.api = client_for(self.user)
        # Faux R2, comme dans posts/tests.py
        patcher = mock.patch('posts.media.r2_client')
        self.r2 = patcher.start().return_value
        self.addCleanup(patcher.stop)

    def new_avatar(self, user=None, name='nouvel-avatar.jpg'):
        return f'{settings.R2_PUBLIC_URL}/uploads/{(user or self.user).id}/{name}'

    def assert_avatar_unchanged(self):
        self.user.refresh_from_db()
        self.assertEqual(self.user.avatar_url, self.old_avatar)

    def test_new_avatar_from_my_folder_is_accepted(self):
        response = self.api.patch('/api/auth/me/', {'avatar_url': self.new_avatar()}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['avatar_url'], self.new_avatar())
        self.r2.head_object.assert_called_once_with(
            Bucket=settings.R2_BUCKET_NAME, Key=f'uploads/{self.user.id}/nouvel-avatar.jpg',
        )

    def test_new_avatar_not_in_my_folder_is_rejected(self):
        lucas = self.make_user('lucas')
        for url in [self.new_avatar(lucas), 'https://site-pirate.com/avatar.jpg']:
            with self.subTest(url=url):
                response = self.api.patch('/api/auth/me/', {'avatar_url': url}, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data['code'], 'INVALID_MEDIA')
                self.assert_avatar_unchanged()

    def test_new_avatar_missing_on_r2_is_rejected(self):
        self.r2.head_object.side_effect = ClientError({'Error': {'Code': '404'}}, 'HeadObject')
        response = self.api.patch('/api/auth/me/', {'avatar_url': self.new_avatar()}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'INVALID_MEDIA')
        self.assert_avatar_unchanged()

    def test_unchanged_old_avatar_does_not_block_profile_update(self):
        # Ce que fait l'écran « Modifier le profil » : il renvoie toujours l'avatar actuel
        data = {'username': 'sophie31', 'avatar_url': self.old_avatar}
        response = self.api.patch('/api/auth/me/', data, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['username'], 'sophie31')
        self.r2.head_object.assert_not_called()

    def test_removing_avatar_is_accepted(self):
        response = self.api.patch('/api/auth/me/', {'avatar_url': None}, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.avatar_url)
        self.r2.head_object.assert_not_called()
