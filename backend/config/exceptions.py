"""Format unique des erreurs de l'API : { "code": "...", "detail": "..." }."""
from django.http import Http404
from rest_framework.exceptions import APIException, AuthenticationFailed, NotFound, ValidationError
from rest_framework.views import exception_handler

# Code envoyé à l'appli selon le statut HTTP, quand l'erreur n'en donne pas un précis
STATUS_CODES = {
    400: 'BAD_REQUEST',
    401: 'NOT_AUTHENTICATED',
    403: 'FORBIDDEN',
    404: 'NOT_FOUND',
    405: 'METHOD_NOT_ALLOWED',
    429: 'RATE_LIMITED',
}

# Carte #53 : SimpleJWT renvoie ses erreurs de jeton en anglais (non traduites)
JWT_BAD_HEADER = "En-tête d'authentification mal formé."
JWT_INVALID = 'Session expirée ou invalide. Reconnecte-toi.'


def jwt_message(exc):
    """Message français pour une erreur de jeton levée par SimpleJWT.
    SimpleJWT range son code dans exc.detail['code'] (et non dans get_codes())."""
    code = exc.detail.get('code') if isinstance(exc.detail, dict) else None
    if code == 'bad_authorization_header':
        return JWT_BAD_HEADER
    # Jeton faux, expiré, sur liste noire, ou compte supprimé : même conduite à tenir
    return JWT_INVALID


class ApiError(APIException):
    """Erreur métier levée dans une vue, avec un code précis.
    Exemple : raise ApiError('FORBIDDEN', 'Accès réservé aux administrateurs.', 403)
    """

    def __init__(self, code, detail, status_code=400):
        self.status_code = status_code
        self.api_code = code
        super().__init__(detail=detail)


def first_message(errors):
    """Renvoie le premier message d'une erreur de validation (dict ou liste, même imbriqués)."""
    if isinstance(errors, dict):
        errors = next(iter(errors.values()), '')
    if isinstance(errors, list):
        errors = errors[0] if errors else ''
    if isinstance(errors, (dict, list)):
        return first_message(errors)
    return str(errors)


def custom_exception_handler(exc, context):
    # get_object_or_404 lève un Http404 de Django avec un message anglais non traduit
    if isinstance(exc, Http404):
        exc = NotFound('Ressource introuvable.')

    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ValidationError):
        data = {'code': 'VALIDATION_ERROR', 'detail': first_message(response.data)}
        if isinstance(response.data, dict):
            data['fields'] = response.data
    else:
        detail = response.data.get('detail', '') if isinstance(response.data, dict) else response.data
        if isinstance(exc, AuthenticationFailed):
            detail = jwt_message(exc)
        code = getattr(exc, 'api_code', None) or STATUS_CODES.get(response.status_code, 'ERROR')
        data = {'code': code, 'detail': str(detail)}

    response.data = data
    return response
