from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import login
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.urls import reverse

from .models import EmailVerificationToken


def register(request):
    """Регистрация пользователя с подтверждением email."""
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        password2 = request.POST.get('password2')

        if password != password2:
            messages.error(request, 'Пароли не совпадают.')
            return render(request, 'accounts/register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Пользователь с таким именем уже существует.')
            return render(request, 'accounts/register.html')

        if User.objects.filter(email=email).exists():
            messages.error(request, 'Пользователь с таким email уже существует.')
            return render(request, 'accounts/register.html')

        user = User.objects.create_user(username=username, email=email, password=password, is_active=False)
        token = EmailVerificationToken.objects.create(user=user)

        activation_url = request.build_absolute_uri(
            reverse('activate', kwargs={'token': str(token.token)})
        )
        send_mail(
            subject='Подтверждение регистрации',
            message=f'Здравствуйте! Подтвердите email: {activation_url}',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
        messages.success(request, 'Письмо с подтверждением отправлено. Проверьте почту (в терминале).')
        return redirect('login')

    return render(request, 'accounts/register.html')


def activate(request, token):
    """Активация аккаунта по токену."""
    try:
        verification = EmailVerificationToken.objects.get(token=token, is_used=False)
    except EmailVerificationToken.DoesNotExist:
        messages.error(request, 'Ссылка недействительна или уже использована.')
        return redirect('login')

    user = verification.user
    user.is_active = True
    user.save()
    verification.is_used = True
    verification.save()
    messages.success(request, 'Аккаунт активирован! Теперь можно войти.')
    return redirect('login')
