from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'password', 'sport_role']

    def validate_email(self, value):
        # Lydie@ et lydie@ sont le même email : on compare sans tenir compte des majuscules
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(User._meta.get_field('email').error_messages['unique'])
        return email

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)



class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'role', 'sport_role', 'avatar_url', 'club_name', 'email_verified']
        read_only_fields = ['email_verified']


class UserProfileSerializer(serializers.ModelSerializer):
    followers_count = serializers.SerializerMethodField()
    following_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        # Pas d'email : ce profil est visible par tous les utilisateurs connectés
        fields = ['id', 'username', 'role', 'sport_role', 'avatar_url', 'club_name',
                  'followers_count', 'following_count']

    def get_followers_count(self, obj):
        return obj.followers.count()

    def get_following_count(self, obj):
        return obj.following.count()


class UpdateProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['username', 'sport_role', 'avatar_url', 'club_name']
        extra_kwargs = {
            'username': {'required': False},
            'sport_role': {'required': False},
            'avatar_url': {'required': False},
            'club_name': {'required': False},
        }
