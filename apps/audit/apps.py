from django.apps import AppConfig


class AuditConfig(AppConfig):
    name = "apps.audit"
    label = "audit"

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.signals import user_logged_in, user_logged_out

        from . import recorder

        recorder.register(get_user_model())

        def on_login(sender, request, user, **kwargs):
            token = recorder.set_current_user(user)
            try:
                recorder.record("login", user)
            finally:
                recorder.reset_current_user(token)

        def on_logout(sender, request, user, **kwargs):
            if user is not None:
                token = recorder.set_current_user(user)
                try:
                    recorder.record("logout", user)
                finally:
                    recorder.reset_current_user(token)

        user_logged_in.connect(on_login, weak=False, dispatch_uid="audit-login")  # local functions: keep them alive
        user_logged_out.connect(on_logout, weak=False, dispatch_uid="audit-logout")
