from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from datetime import timedelta
import secrets
from django.contrib.auth.hashers import make_password, check_password


class User(AbstractUser):
    ROLE_CHOICES = [
        ('user', 'User'),
        ('admin', 'Admin'),
    ]
    SPORT_ROLE_CHOICES = [
        ('joueur', 'Joueur'),
        ('coach', 'Coach'),
        ('supporter', 'Supporter'),
        ('club', 'Dirigeant de club'),
        ('partenaire', 'Partenaire'),
    ]

    email = models.EmailField(
        unique=True,
        error_messages={'unique': 'Un compte existe déjà avec cet email.'},
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='user')
    sport_role = models.CharField(max_length=20, choices=SPORT_ROLE_CHOICES, default='supporter')
    avatar_url = models.URLField(blank=True, null=True)
    club_name = models.CharField(max_length=100, blank=True, null=True)
    # Carte #74 : faux à l'inscription, vrai après saisie du code reçu par email
    email_verified = models.BooleanField(default=False)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        # Un email est le même quelle que soit la casse : on l'enregistre toujours en minuscules
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class OneTimeCode(models.Model):
    """Code à 6 chiffres envoyé par email : haché, valable 15 minutes, 5 essais au maximum.
    Classe abstraite : elle n'a pas de table, chaque classe fille a la sienne (cartes #39 et #74)."""
    MAX_ATTEMPTS = 5
    VALIDITY = timedelta(minutes=15)

    # Haché comme un mot de passe : la base ne contient jamais le code en clair
    code = models.CharField(max_length=128)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True

    @classmethod
    def create_for(cls, user):
        """Remplace le code de l'utilisateur et renvoie le nouveau code en clair (à envoyer par email)."""
        cls.objects.filter(user=user).delete()
        raw_code = str(secrets.randbelow(900000) + 100000)
        cls.objects.create(user=user, code=make_password(raw_code))
        return raw_code

    def check_code(self, raw_code):
        return check_password(raw_code, self.code)

    def is_locked(self):
        return self.attempts >= self.MAX_ATTEMPTS

    def is_valid(self):
        return timezone.now() < self.created_at + self.VALIDITY


class PasswordResetToken(OneTimeCode):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reset_tokens')

    def __str__(self):
        return f"Reset token for {self.user.email}"


class EmailVerificationCode(OneTimeCode):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='verification_codes')

    def __str__(self):
        return f"Verification code for {self.user.email}"


class DailyActivity(models.Model):
    """Une ligne par utilisateur et par jour où il a utilisé l'appli (heure de Paris)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='daily_activity')
    date = models.DateField(db_index=True)

    class Meta:
        unique_together = [('user', 'date')]

    def __str__(self):
        return f"{self.user} actif le {self.date}"
