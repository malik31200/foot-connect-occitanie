"""Vérifications de droits communes à toute l'API."""
from config.exceptions import ApiError

def is_admin(user):
    """Vrai si l'utilisateur est connecté et a le rôle d'admin"""
    return user.is_authenticated and user.role == 'admin'


def require_admin(user):
    """Lève une erreur 403 si l'utilisateur n'a pas le rôle d'admin"""
    if not is_admin(user):
        raise ApiError('FORBIDDEN', 'Accès réservé aux administrateurs.', 403)


def require_verified_email(user):
    """Lève une erreur 403 si l'email n'est pas vérifié (carte #77) :
    publier, commenter, écrire et envoyer un média sont réservés aux comptes vérifiés."""
    if not user.email_verified:
        raise ApiError('EMAIL_NOT_VERIFIED', 'Vérifie ton email pour publier.', 403)
