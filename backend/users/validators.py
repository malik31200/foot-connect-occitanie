from django.core.exceptions import ValidationError


class CharacterTypesValidator:
    """Exige plusieurs types de caractères : minuscules, majuscules, chiffres et caractères spéciaux"""

    def __init__(self, min_types=3):
        self.min_types = min_types

    def validate(self, password, user=None):
        types = [
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(not c.isalnum() for c in password),
        ]
        if sum(types) < self.min_types:
            raise ValidationError(self.get_help_text(), code='password_too_simple')

    def get_help_text(self):
        return (
            f'Le mot de passe doit contenir au moins {self.min_types} types de caractères '
            'parmi : minuscule, majuscule, chiffre, caractère spécial.'
        )