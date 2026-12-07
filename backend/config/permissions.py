"""Vérifications de droits communes à toute l'API."""
from config.exceptions import ApiError

def is_admin(user):
    """Vrai si l'utilisateur est connecté et a le rôle d'admin"""
    return user.is_authenticated and user.role == 'admin'


def require_admin(user):
    """Lève une erreur 403 si l'utilisateur n'a pas le rôle d'admin"""
    if not is_admin(user):
        raise ApiError('FORBIDDEN', 'Accès réservé aux administrateurs.', 403)
