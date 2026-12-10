import uuid
from django.db import models
from django.contrib.auth.models import User


class EmailVerificationToken(models.Model):
    """Токен для подтверждения email при регистрации."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='verification_token')
    token = models.UUIDField(default=uuid.uuid4, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f'Token for {self.user.email}'
