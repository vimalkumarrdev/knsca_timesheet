import logging
import secrets
import smtplib

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordChangeDoneView, PasswordChangeView
from django.core.mail import send_mail
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, ListView, TemplateView

from .forms import (
    AdminUserCreateForm,
    PasswordResetCompleteForm,
    PasswordResetRequestForm,
)
from .mixins import AdminRequiredMixin
from .models import User

logger = logging.getLogger(__name__)
PASSWORD_RESET_SESSION_KEY = "password_reset"
PASSWORD_RESET_CODE_TTL = 10 * 60
PASSWORD_RESET_MAX_ATTEMPTS = 5


@never_cache
def password_reset(request):
    if request.GET.get("restart") == "1":
        request.session.pop(PASSWORD_RESET_SESSION_KEY, None)

    if request.method == "GET":
        show_completion = PASSWORD_RESET_SESSION_KEY in request.session
        return render(
            request,
            "accounts/password_reset.html",
            {
                "request_form": PasswordResetRequestForm(),
                "completion_form": PasswordResetCompleteForm(),
                "show_completion": show_completion,
            },
        )

    if request.POST.get("action") == "request":
        request_form = PasswordResetRequestForm(request.POST)
        if not request_form.is_valid():
            return render(
                request,
                "accounts/password_reset.html",
                {"request_form": request_form, "completion_form": PasswordResetCompleteForm()},
            )

        request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
        identifier = request_form.cleaned_data["identifier"].strip()
        matches = list(
            User.objects.filter(is_active=True)
            .exclude(email="")
            .filter(Q(username__iexact=identifier) | Q(email__iexact=identifier))
            .order_by("pk")[:2]
        )
        user = matches[0] if len(matches) == 1 else None
        reset_state = {
            "user_id": None,
            "code_hash": None,
            "expires_at": int(timezone.now().timestamp()) + PASSWORD_RESET_CODE_TTL,
            "attempts": 0,
        }

        if user:
            code = f"{secrets.randbelow(1_000_000):06d}"
            try:
                sent_count = send_mail(
                    "Your password reset security code",
                    (
                        f"Your password reset security code is {code}.\n\n"
                        "It expires in 10 minutes. If you did not request a password reset, "
                        "you can ignore this email."
                    ),
                    None,
                    [user.email],
                    fail_silently=False,
                )
            except (OSError, smtplib.SMTPException):
                logger.exception("Could not send password reset email for user id %s", user.pk)
            else:
                if sent_count == 1:
                    reset_state.update(
                        user_id=user.pk,
                        code_hash=make_password(code),
                    )
                else:
                    logger.error("Password reset email backend did not send for user id %s", user.pk)

        request.session[PASSWORD_RESET_SESSION_KEY] = reset_state
        messages.info(
            request,
            "If an active account matches those details, a 6-digit code has been sent to its registered email.",
        )
        return redirect("accounts:password_reset")

    if request.POST.get("action") == "verify":
        state = request.session.get(PASSWORD_RESET_SESSION_KEY)
        user = User.objects.filter(pk=(state or {}).get("user_id"), is_active=True).first()
        completion_form = PasswordResetCompleteForm(
            request.POST, user=user
        )

        if not state or int(timezone.now().timestamp()) >= state["expires_at"]:
            request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
            completion_form.add_error(
                "security_code", "The code is invalid or expired. Request a new code."
            )
        elif completion_form.is_valid():
            code_hash = state.get("code_hash")
            code = completion_form.cleaned_data["security_code"]
            if not user or not code_hash or not check_password(code, code_hash):
                state["attempts"] += 1
                if state["attempts"] >= PASSWORD_RESET_MAX_ATTEMPTS:
                    request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
                    completion_form.add_error(
                        "security_code", "Too many attempts. Request a new security code."
                    )
                else:
                    request.session[PASSWORD_RESET_SESSION_KEY] = state
                    completion_form.add_error("security_code", "The security code is incorrect.")
            else:
                user.set_password(completion_form.cleaned_data["new_password1"])
                user.save(update_fields=["password"])
                request.session.flush()
                messages.success(request, "Your password was updated successfully. Please log in.")
                return redirect("accounts:login")

        return render(
            request,
            "accounts/password_reset.html",
            {
                "request_form": PasswordResetRequestForm(),
                "completion_form": completion_form,
                "show_completion": True,
            },
        )

    return redirect("accounts:password_reset")


@login_required
def redirect_by_role(request):
    role = request.user.role
    if role == "ADMIN":
        return redirect("dashboard:home")
    if role == "MANAGER":
        return redirect("dashboard:home")
    return redirect("timesheets:my_week")


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"


class AccountPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:password_change_done")


class AccountPasswordChangeDoneView(LoginRequiredMixin, PasswordChangeDoneView):
    template_name = "accounts/password_change_done.html"


class UserManagementListView(AdminRequiredMixin, ListView):
    model = User
    template_name = "accounts/user_list.html"
    context_object_name = "users"

    def get_queryset(self):
        return User.objects.order_by("username")


class UserManagementCreateView(AdminRequiredMixin, CreateView):
    model = User
    form_class = AdminUserCreateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user_list")

    def form_valid(self, form):
        messages.success(self.request, f"User \"{form.cleaned_data['username']}\" was created successfully.")
        return super().form_valid(form)


class UserManagementToggleView(AdminRequiredMixin, View):
    def post(self, request, pk):
        target = User.objects.filter(pk=pk).first()
        if not target:
            return redirect("accounts:user_list")

        if target == request.user:
            messages.error(request, "You cannot disable your own account.")
            return redirect("accounts:user_list")

        target.is_active = not target.is_active
        target.save()
        return redirect("accounts:user_list")
