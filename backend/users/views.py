from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.throttling import ScopedRateThrottle
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.db.models import F
from django.db import transaction
from .models import User, PasswordResetToken, EmailVerificationCode
from .serializers import RegisterSerializer, UserSerializer, UserProfileSerializer, UpdateProfileSerializer
from interactions.models import Follow, Block
from config.exceptions import ApiError
from posts.media import check_uploaded_media
from config.permissions import require_admin
from .lockout import is_locked, record_failure, reset_failures
import requests as http_requests


def send_code_email(to_email, subject, intro, code):
    """Envoie un email contenant un code à 6 chiffres via l'API Resend. Renvoie True si l'envoi a réussi."""
    # Sans clé (en local et dans la CI), on n'appelle jamais Resend
    if not settings.RESEND_API_KEY:
        return False
    try:
        resp = http_requests.post(
            'https://api.resend.com/emails',
            headers={
                'Authorization': f'Bearer {settings.RESEND_API_KEY}',
                'Content-Type': 'application/json',
            },
            json={
                'from': 'Foot Connect Occitanie <noreply@footconnect-occitanie.fr>',
                'to': [to_email],
                'subject': subject,
                'html': f'''
                    <div style="font-family:sans-serif;max-width:480px;margin:auto;padding:32px;">
                        <h1 style="color:#E4002B;margin-bottom:8px;">Foot Connect Occitanie</h1>
                        <p style="color:#5C564F;margin-bottom:24px;">{intro}</p>
                        <div style="background:#F6F3EE;border-radius:12px;padding:24px;text-align:center;margin-bottom:24px;">
                            <p style="margin:0 0 8px;color:#5C564F;font-size:14px;">Ton code (valable 15 minutes) :</p>
                            <span style="font-size:42px;font-weight:800;letter-spacing:12px;color:#E4002B;">{code}</span>
                        </div>
                        <p style="color:#A8A29B;font-size:13px;">Si tu n'es pas à l'origine de cette demande, ignore cet email.</p>
                    </div>
                ''',
            },
            timeout=10,
        )
        return resp.status_code == 200
    except Exception:
        return False


def send_reset_email(to_email, code):
    return send_code_email(
        to_email, 'Réinitialisation de ton mot de passe – Foot Connect',
        'Tu as demandé à réinitialiser ton mot de passe.', code,
    )


def send_verification_email(to_email, code):
    return send_code_email(
        to_email, 'Confirme ton adresse email – Foot Connect',
        'Bienvenue ! Saisis ce code dans l\'appli pour confirmer ton adresse email.', code,
    )

class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        if settings.EMAIL_VERIFICATION_ENABLED:
            # Carte #74 : compte créé non vérifié, code envoyé par email ; un échec d'envoi ne bloque pas l'inscription
            code = EmailVerificationCode.create_for(user)
            send_verification_email(user.email, code)
        else:
            # Interrupteur éteint : l'appli ne sait pas encore saisir le code, le compte est vérifié d'office
            user.email_verified = True
            user.save(update_fields=['email_verified'])
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        password = request.data.get('password')
        # On vérifie le blocage AVANT le mot de passe : bloqué = refusé, même avec le bon
        if is_locked(request, email):
            raise ApiError(
                'ACCOUNT_LOCKED',
                'Trop de tentatives. Réessaie dans 15 minutes ou réinitialise ton mot de passe.',
                429,
            )
        user = authenticate(request, username=email, password=password)
        if user is None:
            record_failure(request, email)
            raise ApiError('INVALID_CREDENTIALS', 'Email ou mot de passe incorrect.', 401)
        reset_failures(request, email)
        refresh = RefreshToken.for_user(user)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        })


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = UserSerializer(request.user).data
        data['followers_count'] = request.user.followers.count()
        data['following_count'] = request.user.following.count()
        return Response(data)

    def patch(self, request):
        # Carte #42 : on vérifie seulement un NOUVEL avatar. L'écran « Modifier le profil »
        # renvoie toujours l'avatar actuel, qui peut être à l'ancien format (sans dossier de compte).
        # None ou vide = « supprimer ma photo » : rien à vérifier.
        new_avatar = request.data.get('avatar_url')
        if new_avatar and new_avatar != request.user.avatar_url:
            check_uploaded_media(new_avatar, request.user)
        serializer = UpdateProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        data = UserSerializer(request.user).data
        data['followers_count'] = request.user.followers.count()
        data['following_count'] = request.user.following.count()
        return Response(data)

    def delete(self, request):
        request.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'forgot_password'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        if not email:
            raise ApiError('VALIDATION_ERROR', 'Email requis.')

        try:
            user = User.objects.get(email=email)
            # Remplace l'ancien code ; seul le haché est enregistré, le code en clair part par email
            code = PasswordResetToken.create_for(user)
            send_reset_email(user.email, code)
        except User.DoesNotExist:
            pass  # Toujours répondre 200 pour ne pas révéler si l'email existe

        return Response({'detail': 'Si cet email est enregistré, un code a été envoyé.'})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reset_password'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        code = request.data.get('code', '').strip()
        new_password = request.data.get('new_password', '')

        if not all([email, code, new_password]):
            raise ApiError('VALIDATION_ERROR', 'Tous les champs sont requis.')

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise ApiError('INVALID_CODE', 'Code invalide.')

        # La base ne contient que le haché : on prend le dernier code de l'utilisateur, puis on le vérifie
        token = PasswordResetToken.objects.filter(user=user).order_by('-created_at').first()
        if token is None:
            raise ApiError('INVALID_CODE', 'Code invalide.')

        # Carte #39 : après 5 codes faux, ce code ne vaut plus rien, même s'il est bon
        if token.is_locked():
            raise ApiError('TOO_MANY_ATTEMPTS', "Trop d'essais. Demande un nouveau code.", 429)

        if not token.is_valid():
            token.delete()
            raise ApiError('CODE_EXPIRED', 'Code expiré. Demande un nouveau code.')

        if not token.check_code(code):
            # F() : l'addition est faite par la base, même si deux essais arrivent en même temps
            token.attempts = F('attempts') + 1
            token.save(update_fields=['attempts'])
            raise ApiError('INVALID_CODE', 'Code invalide.')

        # Mêmes règles qu'à l'inscription (AUTH_PASSWORD_VALIDATORS)
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as e:
            raise ValidationError({'new_password': e.messages})

        user.set_password(new_password)
        user.save()
        token.delete()

        # Mot de passe changé : on débloque la connexion depuis cette IP
        reset_failures(request, email)

        return Response({'detail': 'Mot de passe mis à jour avec succès.'})


class ChangePasswordView(APIView):
    """Carte #27 : changer son mot de passe depuis le profil (ancien + nouveau)."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'change_password'

    def post(self, request):
        old_password = request.data.get('old_password', '')
        new_password = request.data.get('new_password', '')
        user = request.user

        if not old_password or not new_password:
            raise ApiError('VALIDATION_ERROR', 'Tous les champs sont requis.')

        if not user.check_password(old_password):
            raise ApiError('WRONG_PASSWORD', 'Ancien mot de passe incorrect.')

        # Mêmes règles qu'à l'inscription (AUTH_PASSWORD_VALIDATORS, carte #43)
        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as e:
            raise ValidationError({'new_password': e.messages})

        with transaction.atomic():
            user.set_password(new_password)
            user.save()
            # Toutes les sessions ouvertes (autres téléphones) sont coupées : leurs cartes vont sur liste noire
            for token in OutstandingToken.objects.filter(user=user):
                BlacklistedToken.objects.get_or_create(token=token)

        # De nouveaux jetons pour ce téléphone, créés APRÈS la liste noire : il reste connecté
        refresh = RefreshToken.for_user(user)
        return Response({
            'detail': 'Mot de passe modifié.',
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        })


class VerifyEmailView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        code = str(request.data.get('code', '')).strip()

        if user.email_verified:
            raise ApiError('ALREADY_VERIFIED', 'Ton email est déjà vérifié.', 409)

        token = EmailVerificationCode.objects.filter(user=user).order_by('-created_at').first()
        if token is None or not code:
            raise ApiError('INVALID_CODE', 'Code incorrect.')

        if token.is_locked():
            raise ApiError('TOO_MANY_ATTEMPTS', "Trop d'essais. Demande un nouveau code.", 429)

        if not token.is_valid():
            raise ApiError('CODE_EXPIRED', 'Code expiré. Demande un nouveau code.')

        if not token.check_code(code):
            token.attempts = F('attempts') + 1
            token.save(update_fields=['attempts'])
            raise ApiError('INVALID_CODE', 'Code incorrect.')

        user.email_verified = True
        user.save(update_fields=['email_verified'])
        token.delete()
        return Response({'email_verified': True})


class ResendVerificationView(APIView):
    permission_classes = [IsAuthenticated]
    # Connecté : DRF compte par compte (request.user.pk), pas par IP
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'resend_verification'

    def post(self, request):
        user = request.user
        if user.email_verified:
            raise ApiError('ALREADY_VERIFIED', 'Ton email est déjà vérifié.', 409)

        # create_for supprime l'ancien code : il ne marche plus, et le compteur d'essais repart à zéro
        code = EmailVerificationCode.create_for(user)
        # Comme pour le mot de passe oublié : on répond 200 même si l'envoi échoue, l'utilisateur pourra réessayer
        send_verification_email(user.email, code)
        return Response({'detail': 'Un nouveau code a été envoyé.'})


class UserProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        user = get_object_or_404(User, id=user_id)
        serializer = UserProfileSerializer(user)
        data = serializer.data
        data['is_following'] = Follow.objects.filter(
            follower=request.user, following=user
        ).exists()
        data['is_blocked'] = Block.objects.filter(
            blocker=request.user, blocked=user
        ).exists()
        return Response(data)


class FollowersListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        user = get_object_or_404(User, id=user_id)
        followers = User.objects.filter(following__following=user)
        data = [
            {
                'id': u.id,
                'username': u.username,
                'avatar_url': u.avatar_url,
                'sport_role': u.sport_role,
            }
            for u in followers
        ]
        return Response(data)


class FollowingListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        user = get_object_or_404(User, id=user_id)
        following = User.objects.filter(followers__follower=user)
        data = [
            {
                'id': u.id,
                'username': u.username,
                'avatar_url': u.avatar_url,
                'sport_role': u.sport_role,
            }
            for u in following
        ]
        return Response(data)


class AdminUserListView(APIView):
    """Liste tous les utilisateurs + ban/delete — admin uniquement."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        require_admin(request.user)
        users = User.objects.all().order_by('-date_joined')
        data = [{
            'id': u.id, 'username': u.username, 'email': u.email,
            'role': u.role, 'is_active': u.is_active,
            'sport_role': u.sport_role, 'avatar_url': u.avatar_url,
            'date_joined': u.date_joined,
        } for u in users]
        return Response(data)


class AdminUserActionView(APIView):
    """Ban (désactiver) ou supprimer un utilisateur — admin uniquement."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, user_id):
        require_admin(request.user)
        user = get_object_or_404(User, id=user_id)
        if user == request.user:
            raise ApiError('SELF_ACTION', 'Impossible de se modifier soi-même.')
        action = request.data.get('action')
        if action == 'ban':
            user.is_active = False
            user.save()
            return Response({'detail': f'{user.username} banni.', 'is_active': False})
        elif action == 'unban':
            user.is_active = True
            user.save()
            return Response({'detail': f'{user.username} réactivé.', 'is_active': True})
        raise ApiError('VALIDATION_ERROR', 'Action inconnue.')

    def delete(self, request, user_id):
        require_admin(request.user)
        user = get_object_or_404(User, id=user_id)
        if user == request.user:
            raise ApiError('SELF_ACTION', 'Impossible de se supprimer soi-même.')
        username = user.username
        user.delete()
        return Response({'detail': f'Utilisateur {username} supprimé.'})
