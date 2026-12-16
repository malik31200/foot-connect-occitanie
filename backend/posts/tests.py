from rest_framework.test import APITestCase
from unittest.mock import patch
from botocore.exceptions import ClientError
from django.conf import settings
from urllib.parse import parse_qs, urlparse
from django.test import override_settings
from config.test_helpers import client_for, make_match, make_team, make_user
from interactions.models import Block

from .models import Post, PostMedia

def photo(user, name='photo.jpg'):
    """Média tel que le renvoie presign : dans le dossier du compte, sur notre R2."""
    return {'media_type': 'photo', 'media_url': f'{settings.R2_PUBLIC_URL}/uploads/{user.id}/{name}'}

class PublishTests(APITestCase):
    """Publication d'un post photo ou vidéo lié à un match."""

    def setUp(self):
        self.user = make_user('sophie')
        self.api = client_for(self.user)
        self.match = make_match(make_team('Toulouse FC'), make_team('Blagnac FC'))
        # Faux R2 : head_object répond « le fichier existe » sauf si un test dit le contraire
        patcher = patch('posts.media.r2_client')
        self.r2 = patcher.start().return_value
        self.addCleanup(patcher.stop)

    def test_publish_requires_login(self):
        response = self.client.post('/api/posts/', {'match_id': self.match.id, 'medias': [photo(self.user)]}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_reading_posts_requires_login(self):
        post = Post.objects.create(author=self.user, match=self.match, caption='privé')
        self.assertEqual(self.client.get('/api/posts/').status_code, 401)
        self.assertEqual(self.client.get(f'/api/posts/{post.id}/').status_code, 401)

    def test_publish_post_linked_to_match(self):
        data = {'match_id': self.match.id, 'caption': 'Belle victoire !',
            'medias': [photo(self.user), photo(self.user, '2.jpg')]}        
        response = self.api.post('/api/posts/', data, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['match_info']['home_team'], 'Toulouse FC')
        self.assertEqual(response.data['author_username'], 'sophie')
        self.assertEqual([m['order'] for m in response.data['medias']], [0, 1])
        self.assertEqual(PostMedia.objects.count(), 2)

    def test_publish_without_media_is_rejected(self):
        response = self.api.post('/api/posts/', {'match_id': self.match.id, 'caption': 'x'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Post.objects.count(), 0)

    def test_posts_of_a_profile(self):
        Post.objects.create(author=self.user, caption='a')
        Post.objects.create(author=make_user('lucas'), caption='b')
        response = self.api.get('/api/posts/', {'author': self.user.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([p['caption'] for p in response.data], ['a'])

        # --- Carte #42 : le média doit venir du compte et exister sur R2 ---

    def assert_invalid_media(self, response):
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'INVALID_MEDIA')
        self.assertEqual(response.data['detail'], "Ce média n'a pas été envoyé depuis ton compte.")
        self.assertEqual(Post.objects.count(), 0)
        self.assertEqual(PostMedia.objects.count(), 0)

    def test_media_not_in_my_folder_is_rejected(self):
        lucas = make_user('lucas')
        r2 = settings.R2_PUBLIC_URL
        bad_urls = [
            f'{r2}/uploads/{lucas.id}/photo.jpg',                      # dossier de Lucas
            f'https://site-pirate.com/uploads/{self.user.id}/photo.jpg',  # pas notre R2
            f'{r2}/uploads/photo.jpg',                                 # ancien dossier sans compte
            f'{r2}/uploads/{self.user.id}/../{lucas.id}/photo.jpg',    # astuce « ../ »
            None,
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                medias = [photo(self.user), {'media_type': 'photo', 'media_url': url}]
                response = self.api.post('/api/posts/', {'match_id': self.match.id, 'medias': medias}, format='json')
                self.assert_invalid_media(response)

    def test_media_missing_on_r2_is_rejected(self):
        self.r2.head_object.side_effect = ClientError({'Error': {'Code': '404'}}, 'HeadObject')
        response = self.api.post('/api/posts/', {'match_id': self.match.id, 'medias': [photo(self.user)]}, format='json')
        self.assert_invalid_media(response)

    def test_publish_asks_r2_if_the_file_exists(self):
        self.api.post('/api/posts/', {'match_id': self.match.id, 'medias': [photo(self.user)]}, format='json')
        self.r2.head_object.assert_called_once_with(
            Bucket=settings.R2_BUCKET_NAME, Key=f'uploads/{self.user.id}/photo.jpg',
        )


class DeletePostTests(APITestCase):
    """Seul l'auteur ou un administrateur peut supprimer un post."""

    def setUp(self):
        self.author = make_user('sophie')
        self.post = Post.objects.create(author=self.author, caption='photo du match')

    def test_other_user_cannot_delete(self):
        response = client_for(make_user('lucas')).delete(f'/api/posts/{self.post.id}/')
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Post.objects.filter(id=self.post.id).exists())

    def test_author_can_delete(self):
        self.assertEqual(client_for(self.author).delete(f'/api/posts/{self.post.id}/').status_code, 204)
        self.assertFalse(Post.objects.exists())

    def test_admin_can_delete(self):
        response = client_for(make_user('admin', role='admin')).delete(f'/api/posts/{self.post.id}/')
        self.assertEqual(response.status_code, 204)

    def test_editing_a_post_is_not_allowed(self):
        response = client_for(self.author).patch(f'/api/posts/{self.post.id}/', {'caption': 'x'}, format='json')
        self.assertEqual(response.status_code, 405)


class FeedAndSearchTests(APITestCase):
    """Fil d'actualité et recherche, sans les utilisateurs bloqués."""

    def setUp(self):
        self.me = make_user('sophie')
        self.friend = make_user('lucas')
        self.blocked = make_user('troll')
        match = make_match(make_team('Toulouse FC'), make_team('Blagnac FC'))
        Post.objects.create(author=self.friend, match=match, caption='ancien')
        Post.objects.create(author=self.friend, caption='récent')
        Post.objects.create(author=self.blocked, caption='indésirable')
        Block.objects.create(blocker=self.me, blocked=self.blocked)

    def test_feed_requires_login(self):
        self.assertEqual(self.client.get('/api/feed/').status_code, 401)

    def test_feed_newest_first_without_blocked_users(self):
        response = client_for(self.me).get('/api/feed/')
        self.assertEqual([p['caption'] for p in response.data], ['récent', 'ancien'])

    def test_blocked_user_does_not_see_my_posts_either(self):
        Post.objects.create(author=self.me, caption='mon post')
        captions = [p['caption'] for p in client_for(self.blocked).get('/api/feed/').data]
        self.assertNotIn('mon post', captions)

    def test_search_by_team_and_username(self):
        api = client_for(self.me)
        by_team = api.get('/api/search/', {'q': 'toulouse'})
        self.assertEqual([p['caption'] for p in by_team.data['posts']], ['ancien'])
        by_user = api.get('/api/search/', {'q': 'luc'})
        self.assertEqual([u['username'] for u in by_user.data['users']], ['lucas'])
        hidden = api.get('/api/search/', {'q': 'troll'})
        self.assertEqual(hidden.data['users'], [])

    def test_search_needs_two_characters(self):
        response = client_for(self.me).get('/api/search/', {'q': 'a'})
        self.assertEqual(response.data, {'users': [], 'posts': []})


class MediaPresignTests(APITestCase):
    """URL d'envoi signée vers Cloudflare R2."""

    def test_presign_requires_login(self):
        self.assertEqual(self.client.post('/api/media/presign/', {'file_name': 'a.jpg'}, format='json').status_code, 401)

    def test_presign_returns_signed_upload_url_and_public_url(self):
        response = client_for(make_user('sophie')).post('/api/media/presign/', {'file_name': 'photo.jpg', 'content_type': 'image/jpeg'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('X-Amz-Signature=', response.data['upload_url'])
        self.assertIn('X-Amz-Expires=3600', response.data['upload_url'])
        self.assertTrue(response.data['public_url'].endswith('.jpg'))
        self.assertNotIn('photo', response.data['public_url'])  # nom de fichier aléatoire


    # --- Carte #42 (bug B07) : type, taille et dossier contrôlés par l'API ---

    MB = 1024 * 1024

    def presign(self, user=None, **body):
        self.user = user or make_user('lucas')
        return client_for(self.user).post('/api/media/presign/', body, format='json')

    def signed_headers(self, response):
        query = parse_qs(urlparse(response.data['upload_url']).query)
        return query['X-Amz-SignedHeaders'][0]

    def test_unsupported_type_is_rejected(self):
        response = self.presign(content_type='application/x-msdownload', file_size=1000)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'UNSUPPORTED_TYPE')
        self.assertEqual(
            response.data['detail'],
            'Seules les photos (JPEG, PNG, HEIC) et vidéos (MP4, MOV) sont acceptées.',
        )

    def test_photo_over_10_mb_is_rejected(self):
        response = self.presign(content_type='image/jpeg', file_size=10 * self.MB + 1)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'FILE_TOO_LARGE')
        self.assertEqual(response.data['detail'], 'La photo ne doit pas dépasser 10 Mo.')

    def test_video_over_100_mb_is_rejected(self):
        response = self.presign(content_type='video/mp4', file_size=100 * self.MB + 1)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'FILE_TOO_LARGE')
        self.assertEqual(response.data['detail'], 'La vidéo ne doit pas dépasser 100 Mo.')

    def test_video_of_50_mb_is_accepted(self):
        response = self.presign(content_type='video/mp4', file_size=50 * self.MB)
        self.assertEqual(response.status_code, 200)

    def test_invalid_file_size_is_rejected(self):
        user = make_user('lucas')  # un seul compte : l'email doit être unique
        for bad_size in ['abc', -5, 0]:
            with self.subTest(file_size=bad_size):
                response = self.presign(user, content_type='image/jpeg', file_size=bad_size)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data['code'], 'VALIDATION_ERROR')

    def test_type_and_size_are_in_the_signature(self):
        response = self.presign(content_type='image/png', file_size=2 * self.MB)
        self.assertEqual(response.status_code, 200)
        self.assertIn('content-length', self.signed_headers(response))
        self.assertIn('content-type', self.signed_headers(response))
        self.assertEqual(response.data['expires_in'], 3600)

    def test_file_goes_to_the_user_folder_with_extension_from_the_type(self):
        response = self.presign(file_name='virus.exe', content_type='video/quicktime', file_size=5 * self.MB)
        self.assertIn(f'/uploads/{self.user.id}/', response.data['public_url'])
        self.assertTrue(response.data['public_url'].endswith('.mov'))

    def test_without_size_is_accepted_while_switch_is_off(self):
        # Les versions 1.0.8 et antérieures n'envoient pas file_size
        response = self.presign(content_type='image/jpeg')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('content-length', self.signed_headers(response))

    @override_settings(MEDIA_REQUIRE_FILE_SIZE=True)
    def test_without_size_is_rejected_once_switch_is_on(self):
        response = self.presign(content_type='image/jpeg')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'VALIDATION_ERROR')