from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from config.exceptions import ApiError
from config.permissions import is_admin, require_verified_email
from .models import Post, PostMedia
from .serializers import PostSerializer
from interactions.models import Follow, Block
from django.db.models import Q
from .media import check_content_type, check_file_size, check_uploaded_media, r2_client
import uuid
from django.conf import settings as django_settings



class PostViewSet(viewsets.ModelViewSet):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        qs = Post.objects.all().select_related(
            'author', 'match__home_team', 'match__away_team'
        ).prefetch_related('medias', 'likes').order_by('-created_at')
        author_id = self.request.query_params.get('author')
        if author_id:
            qs = qs.filter(author_id=author_id)
        else:
            # Exclure les posts des utilisateurs bloqués (sauf pour les admins)
            if self.request.user.is_authenticated and getattr(self.request.user, 'role', '') != 'admin':
                blocked_ids = Block.objects.filter(
                    blocker=self.request.user
                ).values_list('blocked_id', flat=True)
                blocker_ids = Block.objects.filter(
                    blocked=self.request.user
                ).values_list('blocker_id', flat=True)
                hidden_ids = set(list(blocked_ids) + list(blocker_ids))
                qs = qs.exclude(author_id__in=hidden_ids)
        return qs

    def create(self, request, *args, **kwargs):
        require_verified_email(request.user)
        medias_data  = request.data.get('medias', [])
        if not medias_data:
            raise ApiError('VALIDATION_ERROR', 'Au moins un média est requis.')

        # Carte #42 : tous les médias sont vérifiés AVANT de créer le post (rien de créé à moitié)
        for media in medias_data:
            check_uploaded_media(media.get('media_url'), request.user)
        
        match_id = request.data.get('match_id')
        
        post = Post.objects.create(
            author=request.user,
            match_id=match_id,
            caption=request.data.get('caption', '')
        )

        for i, media in enumerate(medias_data):
            PostMedia.objects.create(
                post=post,
                media_type=media.get('media_type'),
                media_url=media.get('media_url'),
                order=i
            )

        return Response(PostSerializer(post, context={'request': request}).data, status=status.HTTP_201_CREATED)
    
    def destroy(self, request, *args, **kwargs):
        post = self.get_object()
        # Seul l'auteur ou un admin peut supprimer une publication
        if post.author != request.user and not is_admin(request.user):
            raise ApiError('FORBIDDEN', 'Vous ne pouvez supprimer que vos propres publications.', 403)
        post.delete()
        return Response(status=204)
    

class MediaPresignView(APIView):
    """Génère une URL pré-signée pour envoyer un fichier directement vers Cloudflare R2.
    Carte #42 : le type, la taille et le dossier sont décidés par l'API, pas par le téléphone."""
    permission_classes = [IsAuthenticated]
    EXPIRES_IN = 3600  # secondes : l'URL d'envoi est valable 1 heure

    def post(self, request):
        require_verified_email(request.user)
        content_type = request.data.get('content_type')
        ext, kind = check_content_type(content_type)
        file_size = check_file_size(request.data.get('file_size'), kind)

        # Dossier du compte + nom aléatoire ; l'extension vient du type, jamais du nom envoyé
        key = f"uploads/{request.user.id}/{uuid.uuid4()}.{ext}"

        params = {
            'Bucket': django_settings.R2_BUCKET_NAME,
            'Key': key,
            'ContentType': content_type,
        }
        if file_size is not None:
            # Taille signée : R2 refusera un fichier d'une autre taille que celle annoncée
            params['ContentLength'] = file_size

        upload_url = r2_client().generate_presigned_url(
            'put_object', Params=params, ExpiresIn=self.EXPIRES_IN,
        )

        public_url = f"{django_settings.R2_PUBLIC_URL}/{key}"
        return Response({
            'upload_url': upload_url,
            'public_url': public_url,
            'expires_in': self.EXPIRES_IN,
        })


class SearchView(APIView):
    """Recherche par mot-clé : utilisateurs + publications (équipes / auteurs)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        q = request.query_params.get('q', '').strip()
        if len(q) < 2:
            return Response({'users': [], 'posts': []})

        from users.models import User

        # Exclure les utilisateurs bloqués dans les deux sens
        blocked_ids = Block.objects.filter(blocker=request.user).values_list('blocked_id', flat=True)
        blocker_ids = Block.objects.filter(blocked=request.user).values_list('blocker_id', flat=True)
        hidden_ids = set(list(blocked_ids) + list(blocker_ids))

        # Utilisateurs dont le pseudo correspond
        users = User.objects.filter(
            username__icontains=q
        ).exclude(id__in=hidden_ids).exclude(id=request.user.id)[:10]

        # Posts : auteur correspond OU équipe dom/ext correspond
        posts = Post.objects.filter(
            Q(author__username__icontains=q) |
            Q(match__home_team__name__icontains=q) |
            Q(match__away_team__name__icontains=q)
        ).exclude(
            author_id__in=hidden_ids
        ).select_related(
            'author', 'match__home_team', 'match__away_team'
        ).prefetch_related('medias', 'likes').order_by('-created_at')[:30]

        users_data = [
            {
                'id': u.id,
                'username': u.username,
                'avatar_url': u.avatar_url,
                'sport_role': u.sport_role,
                'club_name': getattr(u, 'club_name', None),
            }
            for u in users
        ]

        return Response({
            'users': users_data,
            'posts': PostSerializer(posts, many=True, context={'request': request}).data,
        })


class FeedView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Exclure les posts des utilisateurs bloqués ET ceux qui ont bloqué l'utilisateur connecté
        blocked_ids = Block.objects.filter(
            blocker=request.user
        ).values_list('blocked_id', flat=True)
        blocker_ids = Block.objects.filter(
            blocked=request.user
        ).values_list('blocker_id', flat=True)
        hidden_ids = set(list(blocked_ids) + list(blocker_ids))

        posts = Post.objects.all().select_related(
            'author', 'match__home_team', 'match__away_team'
        ).prefetch_related('medias', 'likes').exclude(
            author_id__in=hidden_ids
        ).order_by('-created_at')

        return Response(PostSerializer(posts, many=True, context={'request': request}).data)
