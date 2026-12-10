from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView, TemplateView
from django.views.decorators.cache import cache_page
from django.utils.decorators import method_decorator
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from .models import Client, Message, Mailing, Attempt


def is_manager(user):
    return user.groups.filter(name='Менеджер').exists()


def filter_by_owner(qs, user, owner_field='owner'):
    if user.is_superuser or is_manager(user):
        return qs
    return qs.filter(**{owner_field: user})


# ---------- Главная (кеш 60 сек) ----------
@method_decorator(cache_page(60), name='dispatch')
class HomeView(ListView):
    model = Mailing
    template_name = 'mailing/home.html'
    context_object_name = 'mailings'

    def get_queryset(self):
        if self.request.user.is_authenticated:
            qs = filter_by_owner(super().get_queryset(), self.request.user)
        else:
            qs = Mailing.objects.none()
        for mailing in qs:
            mailing.update_status()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.request.user.is_authenticated:
            qs = filter_by_owner(Mailing.objects.all(), self.request.user)
            context['total_mailings'] = qs.count()
            context['active_mailings'] = qs.filter(
                start_time__lte=timezone.now(),
                end_time__gte=timezone.now(),
                status=Mailing.STATUS_STARTED,
            ).count()
            context['total_clients'] = filter_by_owner(Client.objects.all(), self.request.user).count()
        else:
            context['total_mailings'] = 0
            context['active_mailings'] = 0
            context['total_clients'] = 0
        return context


# ---------- Клиенты ----------
class ClientListView(LoginRequiredMixin, ListView):
    model = Client
    template_name = 'mailing/client_list.html'
    context_object_name = 'clients'

    def get_queryset(self):
        return filter_by_owner(super().get_queryset(), self.request.user)


class ClientCreateView(LoginRequiredMixin, CreateView):
    model = Client
    fields = ['email', 'full_name', 'comment']
    template_name = 'mailing/client_form.html'
    success_url = reverse_lazy('client_list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class ClientUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Client
    fields = ['email', 'full_name', 'comment']
    template_name = 'mailing/client_form.html'
    success_url = reverse_lazy('client_list')

    def test_func(self):
        obj = self.get_object()
        return self.request.user.is_superuser or is_manager(self.request.user) or obj.owner == self.request.user


class ClientDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Client
    template_name = 'mailing/client_confirm_delete.html'
    success_url = reverse_lazy('client_list')

    def test_func(self):
        obj = self.get_object()
        return self.request.user.is_superuser or is_manager(self.request.user) or obj.owner == self.request.user


# ---------- Сообщения ----------
class MessageListView(LoginRequiredMixin, ListView):
    model = Message
    template_name = 'mailing/message_list.html'
    context_object_name = 'messages'


class MessageCreateView(LoginRequiredMixin, CreateView):
    model = Message
    fields = ['subject', 'body']
    template_name = 'mailing/message_form.html'
    success_url = reverse_lazy('message_list')


class MessageUpdateView(LoginRequiredMixin, UpdateView):
    model = Message
    fields = ['subject', 'body']
    template_name = 'mailing/message_form.html'
    success_url = reverse_lazy('message_list')


class MessageDeleteView(LoginRequiredMixin, DeleteView):
    model = Message
    template_name = 'mailing/message_confirm_delete.html'
    success_url = reverse_lazy('message_list')


# ---------- Рассылки ----------
class MailingListView(LoginRequiredMixin, ListView):
    model = Mailing
    template_name = 'mailing/mailing_list.html'
    context_object_name = 'mailings'

    def get_queryset(self):
        qs = filter_by_owner(super().get_queryset(), self.request.user)
        for mailing in qs:
            mailing.update_status()
        return qs


class MailingCreateView(LoginRequiredMixin, CreateView):
    model = Mailing
    fields = ['start_time', 'end_time', 'message', 'recipients']
    template_name = 'mailing/mailing_form.html'
    success_url = reverse_lazy('mailing_list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class MailingUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Mailing
    fields = ['start_time', 'end_time', 'message', 'recipients']
    template_name = 'mailing/mailing_form.html'
    success_url = reverse_lazy('mailing_list')

    def test_func(self):
        obj = self.get_object()
        return self.request.user.is_superuser or is_manager(self.request.user) or obj.owner == self.request.user


class MailingDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Mailing
    template_name = 'mailing/mailing_confirm_delete.html'
    success_url = reverse_lazy('mailing_list')

    def test_func(self):
        obj = self.get_object()
        return self.request.user.is_superuser or is_manager(self.request.user) or obj.owner == self.request.user


class MailingDetailView(LoginRequiredMixin, DetailView):
    model = Mailing
    template_name = 'mailing/mailing_detail.html'
    context_object_name = 'mailing'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        obj.update_status()
        return obj


@login_required
def send_mailing(request, pk):
    mailing = get_object_or_404(Mailing, pk=pk)
    mailing.update_status()

    if mailing.is_disabled:
        messages.error(request, 'Рассылка отключена менеджером.')
        return redirect('mailing_list')

    now = timezone.now()
    if not (mailing.start_time <= now <= mailing.end_time):
        messages.error(request, 'Отправка невозможна: текущее время вне интервала рассылки.')
        return redirect('mailing_list')

    recipients = mailing.recipients.all()
    attempts = []
    for client in recipients:
        try:
            send_mail(
                subject=mailing.message.subject,
                message=mailing.message.body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[client.email],
                fail_silently=False,
            )
            attempts.append(Attempt(mailing=mailing, status=Attempt.STATUS_SUCCESS, server_response='OK'))
        except Exception as e:
            attempts.append(Attempt(mailing=mailing, status=Attempt.STATUS_FAILED, server_response=str(e)))

    Attempt.objects.bulk_create(attempts)
    messages.success(request, f'Рассылка отправлена. Попыток: {len(attempts)}.')
    return redirect('mailing_list')


# ---------- Попытки ----------
class AttemptListView(LoginRequiredMixin, ListView):
    model = Attempt
    template_name = 'mailing/attempt_list.html'
    context_object_name = 'attempts'

    def get_queryset(self):
        qs = super().get_queryset()
        return filter_by_owner(qs, self.request.user, owner_field='mailing__owner')


# ---------- Статистика (кеш 60 сек) ----------
@method_decorator(cache_page(60), name='dispatch')
class StatisticsView(LoginRequiredMixin, TemplateView):
    template_name = 'mailing/statistics.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        qs = filter_by_owner(Attempt.objects.all(), self.request.user, owner_field='mailing__owner')
        context['total_attempts'] = qs.count()
        context['success_attempts'] = qs.filter(status=Attempt.STATUS_SUCCESS).count()
        context['failed_attempts'] = qs.filter(status=Attempt.STATUS_FAILED).count()
        context['total_messages_sent'] = context['success_attempts']
        return context


# ---------- Управление пользователями (только менеджер) ----------
class UserListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    template_name = 'mailing/user_list.html'
    context_object_name = 'users'

    def get_queryset(self):
        from django.contrib.auth.models import User
        return User.objects.all().order_by('id')

    def test_func(self):
        return self.request.user.is_superuser or is_manager(self.request.user)


@login_required
def toggle_user_block(request, pk):
    from django.contrib.auth.models import User
    if not (request.user.is_superuser or is_manager(request.user)):
        messages.error(request, 'Нет прав.')
        return redirect('home')
    user = get_object_or_404(User, pk=pk)
    user.is_active = not user.is_active
    user.save()
    messages.success(request, f'Пользователь {user.username} {"разблокирован" if user.is_active else "заблокирован"}.')
    return redirect('user_list')


@login_required
def toggle_mailing_disable(request, pk):
    if not (request.user.is_superuser or is_manager(request.user)):
        messages.error(request, 'Нет прав.')
        return redirect('home')
    mailing = get_object_or_404(Mailing, pk=pk)
    mailing.is_disabled = not mailing.is_disabled
    mailing.save()
    messages.success(request, f'Рассылка #{mailing.pk} {"отключена" if mailing.is_disabled else "включена"}.')
    return redirect('mailing_list')
