"""Settings → Users (administrators only). There is no public sign-up: only an administrator adds people.

Owner = everything, including this page, Meta, Google, backups, history and every download.
Admin = daily work + price list, preventiv texts and clinic settings; sees everything, downloads nothing.
Staff = daily work only.
Exceptional actions (refunds, corrections, merges, exports, schedule overrides) are given per person (ID9, privileges.py).
Switching someone off keeps all their history; nobody is ever deleted. An administrator can't switch off or
demote themselves, so the clinic never ends up without one.
The Owner sets a new password for Admin and Staff; an Owner's password is changed only by that Owner (Change password,
or "Forgot password?" by e-mail), so nobody resets it by mistake (owner, 2026-12-17).
"""

from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, password_validation
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.support import USERNAME as SUPPORT  # Kartela's own account: never one of the clinic's users
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.backups.views import owner_required

from . import privileges
from .recovery import email_ready, password_set, send_confirmation

User = get_user_model()
ROLE_CHOICES = [("staff", gettext_lazy("Staff: daily work")),
                ("admin", gettext_lazy("Admin: also price list, preventiv texts and clinic settings; no downloads")),
                ("owner", gettext_lazy("Owner: everything, users, Meta, backups, history, downloads"))]


def role_of(user):
    return "owner" if user.is_superuser else "admin" if user.is_staff else "staff"


class UserForm(forms.ModelForm):
    accountant = forms.BooleanField(required=False, label="Close month")
    role = forms.ChoiceField(label=gettext_lazy("role"), choices=ROLE_CHOICES)
    password = forms.CharField(label=gettext_lazy("starting password"), widget=forms.PasswordInput, required=False,
                               help_text=gettext_lazy("At least 12 characters. Tell it to the person in person; they can change it after logging in."))
    # ID9: exceptional actions, given and taken back by the Owner; the Owner always has them all
    privileges = forms.MultipleChoiceField(label=gettext_lazy("exceptional actions"), choices=privileges.CHOICES,
                                           widget=forms.CheckboxSelectMultiple, required=False,
                                           help_text=gettext_lazy("Only what you tick. A change counts from the person's next click and is kept in the history."))
    privilege_reason = forms.CharField(label=gettext_lazy("why the actions changed"), max_length=200, required=False)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_active"]
        labels = {"is_active": gettext_lazy("can log in")}

    def __init__(self, *args, editing_self=False, **kwargs):
        super().__init__(*args, **kwargs)
        from django.utils.translation import get_language

        self.fields["accountant"].label = {"sq": "Mbyll muajin", "it": "Chiudi mese"}.get(get_language(), "Close month")
        self.editing_self = editing_self
        self.fields["email"].required = True
        if self.instance.pk:
            self.fields["accountant"].initial = self.instance.has_perm("finance.add_dayclose") and not self.instance.is_superuser
            self.fields["role"].initial = role_of(self.instance)
            self.fields.pop("password")  # passwords are changed with "Set a new password"
        else:
            self.fields["password"].required = True
            self.fields["is_active"].initial = True
        if editing_self:
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True
        if editing_self or self.instance.is_superuser:  # an Owner has every exceptional action
            self.fields.pop("privileges")
            self.fields.pop("privilege_reason")
        else:
            self.fields["privileges"].initial = sorted(privileges.held(self.instance))

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("Another user already has this email."))
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password"):
            probe = User(username=cleaned.get("username", ""), email=cleaned.get("email", ""))
            try:
                password_validation.validate_password(cleaned["password"], probe)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if not self.editing_self:
            user.is_staff = self.cleaned_data["role"] in ("admin", "owner")
            user.is_superuser = self.cleaned_data["role"] == "owner"
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
            if not self.editing_self:
                from django.contrib.auth.models import Permission
                perm = Permission.objects.get(content_type__app_label="finance", codename="add_dayclose")
                if self.cleaned_data["accountant"]:
                    user.user_permissions.add(perm)
                else:
                    user.user_permissions.remove(perm)
            if "privileges" in self.fields:
                privileges.grant(user, self.cleaned_data["privileges"], self.cleaned_data["privilege_reason"])
        return user


class NewPasswordForm(forms.Form):
    password = forms.CharField(label=gettext_lazy("new password"), widget=forms.PasswordInput,
                               help_text=gettext_lazy("At least 12 characters."))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        password_validation.validate_password(self.cleaned_data["password"], self.user)
        return self.cleaned_data["password"]


@owner_required
def users(request):
    return render(request, "accounts/users.html", {"users": User.objects.exclude(username=SUPPORT).order_by("-is_active", "username"),
                                                   "email_ready": email_ready(), "nav_active": "settings"})


@owner_required
@transaction.atomic
def user_edit(request, pk=None):
    accounts = (User.objects.select_for_update() if request.method == "POST" else User.objects).exclude(username=SUPPORT)
    user = get_object_or_404(accounts, pk=pk) if pk else User()
    editing_self = user.pk == request.user.pk
    form = UserForm(request.POST or None, instance=user, editing_self=editing_self)
    action = request.POST.get("action")
    password_form = NewPasswordForm(request.POST if action == "password" else None, user=user) if (
        user.pk and not user.is_superuser) else None
    if request.method == "POST":
        if action == "password" and password_form and password_form.is_valid():
            user.set_password(password_form.cleaned_data["password"])
            user.save()
            password_set(user, "new password set by the Owner")
            messages.success(request, _("New password set for %(name)s.") % {"name": user.username})
            return redirect("accounts:users")
        if action == "confirm" and user.email:
            send_confirmation(request, user)
            return redirect("accounts:user_edit", user.pk)
        if action not in ("password", "confirm") and form.is_valid():
            saved = form.save()
            messages.success(request, _("%(name)s saved.") % {"name": saved.username})
            if "email" in form.changed_data and saved.email and not saved.email_verified and email_ready():
                send_confirmation(request, saved)
            return redirect("accounts:users")
    return render(request, "accounts/user_form.html", {"form": form, "password_form": password_form, "the_user": user,
                                                       "editing_self": editing_self, "email_ready": email_ready(),
                                                       "nav_active": "settings"})
