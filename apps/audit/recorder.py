"""Automatic audit recording.

Models are registered once (in their app's `ready()`); after that every save and delete through the
ORM is recorded with before/after values, with no extra code in views or services. The logged-in
account comes from the current request (set by `CurrentUserMiddleware`); background jobs log as "system".

Not covered: queryset.update()/bulk_create(), which bypass model signals. Services must not use them on
audited models.
"""

import contextvars
from datetime import date, datetime, time
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils.functional import Promise
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save

_current_user = contextvars.ContextVar("audit_current_user", default=None)
_quiet = contextvars.ContextVar("audit_quiet", default=False)
_registry: dict[type[models.Model], set[str]] = {}

# Never written to the log, whatever the model (spec §20: no passwords or secrets).
ALWAYS_EXCLUDED = {"password", "last_login", "updated_at", "created_at"}
SECRET_HINTS = ("password", "secret", "token", "api_key")
REDACTED = "••••"


class system:
    """`with recorder.system():` work the CRM does by itself (Meta imports, automatic tags and follow-ups) is not
    written to the history: the history is what people did."""

    def __enter__(self):
        self._token = _quiet.set(True)

    def __exit__(self, *exc):
        _quiet.reset(self._token)


def set_current_user(user):
    return _current_user.set(user)


def reset_current_user(token):
    _current_user.reset(token)


def register(model, exclude=()):
    _registry[model] = set(exclude)
    uid = f"audit-{model._meta.label}"
    pre_save.connect(_pre_save, sender=model, dispatch_uid=uid + "-pre")
    post_save.connect(_post_save, sender=model, dispatch_uid=uid + "-post")
    post_delete.connect(_post_delete, sender=model, dispatch_uid=uid + "-del")
    for m2m in model._meta.many_to_many:
        m2m_changed.connect(_m2m_changed, sender=m2m.remote_field.through, dispatch_uid=f"{uid}-m2m-{m2m.name}")


def is_registered(model):
    return model in _registry


def _fields(model):
    excluded = ALWAYS_EXCLUDED | _registry.get(model, set())
    for field in model._meta.concrete_fields:
        if field.primary_key or field.name in excluded:
            continue
        if getattr(field, "auto_now", False) or getattr(field, "auto_now_add", False):
            continue
        yield field


def _plain(value, field=None):
    if isinstance(value, Decimal):
        places = getattr(field, "decimal_places", None)
        # Same text whether the value came from the form (98.5) or the database (98.5000).
        return str(value.quantize(Decimal(1).scaleb(-places))) if places is not None else str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if hasattr(value, "name") and hasattr(value, "storage"):  # FieldFile: keep the file name only
        return value.name or None
    if isinstance(value, Promise):  # lazy translation text
        return str(value)
    return value


def _snapshot(instance):
    data = {}
    for field in _fields(instance._meta.model):  # _meta, not type(): request.user is a lazy wrapper
        if any(h in field.name for h in SECRET_HINTS):
            data[field.attname] = REDACTED
        else:
            data[field.attname] = _plain(getattr(instance, field.attname), field)
    return data


def _write(action, instance, changes):
    from .models import AuditLog

    if _quiet.get():
        return
    user = _current_user.get()
    authenticated = user is not None and getattr(user, "is_authenticated", False)
    AuditLog.objects.create(
        user_id=user.pk if authenticated else None,
        user_label=user.get_username() if authenticated else "system",
        action=action,
        content_type=ContentType.objects.get_for_model(instance._meta.model) if instance is not None else None,
        object_id=str(instance.pk) if instance is not None else "",
        object_repr=str(instance)[:200] if instance is not None else "",
        changes=changes,
    )


def _pre_save(sender, instance, raw=False, **kwargs):
    if raw or instance.pk is None:
        instance._audit_before = None
        return
    old = sender._base_manager.filter(pk=instance.pk).first()
    instance._audit_before = _snapshot(old) if old is not None else None


def _post_save(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    after = _snapshot(instance)
    before = getattr(instance, "_audit_before", None)
    if created or before is None:
        _write("create", instance, {k: [None, v] for k, v in after.items() if v not in (None, "", [], {})})
        return
    changes = {k: [before.get(k), v] for k, v in after.items() if before.get(k) != v}
    if not changes:
        return  # saved without changes: nothing worth recording
    action = "update"
    if "archived_at" in changes:
        action = "archive" if changes["archived_at"][1] else "restore"
    _write(action, instance, changes)


def _m2m_changed(sender, instance, action, reverse, model, pk_set, **kwargs):
    """Tags and other many-to-many links: record what was added or removed."""
    if reverse or action not in ("post_add", "post_remove") or not pk_set:
        return
    field = next((f.name for f in instance._meta.many_to_many if f.remote_field.through is sender), "links")
    names = ", ".join(sorted(str(obj) for obj in model._base_manager.filter(pk__in=pk_set)))
    change = [None, names] if action == "post_add" else [names, None]
    _write("update", instance, {field: change})


def _post_delete(sender, instance, **kwargs):
    _write("delete", instance, {k: [v, None] for k, v in _snapshot(instance).items()})


def record(action, instance=None, changes=None):
    """For events that are not model saves, such as logging in."""
    _write(action, instance, changes or {})
