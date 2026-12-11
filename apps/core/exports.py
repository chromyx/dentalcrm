"""Exports (F1–F2, merged): every table as CSV in one ZIP, and everything about one patient in one ZIP.

CSV files open in Excel: UTF-8 with BOM, ";" separators, and text that starts like a formula (= + - @) gets a
leading apostrophe so a spreadsheet can never run it. Secrets (Meta / Google keys) are never exported.
"""

import csv
import io
import re
import tempfile
import unicodedata
import zipfile

from django.apps import apps
from django.db import models
from django.utils import timezone

# secrets, and links that open a page without login (calendar feed, receipt QR)
SKIP_FIELDS = {"token_encrypted", "client_secret_encrypted", "refresh_token_encrypted", "password", "sha256", "fingerprint",
               "feed_token", "token"}
SKIP_MODELS = {"admin.logentry", "sessions.session", "contenttypes.contenttype", "auth.permission", "axes.accessattempt",
               "axes.accessfailurelog", "axes.accesslog", "django_celery_beat.periodictask"}


def _safe(value):
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") and not re.fullmatch(r"-?\d+(\.\d+)?", text) else text


def _fields(model):
    return [f for f in model._meta.concrete_fields if f.name not in SKIP_FIELDS]


def _value(obj, field):
    value = getattr(obj, field.attname)
    if isinstance(field, models.FileField):
        return value.name if value else ""
    return value


def table_csv(model, queryset=None):
    buf = io.StringIO()
    buf.write("﻿")
    writer = csv.writer(buf, delimiter=";")
    fields = _fields(model)
    writer.writerow([f.attname for f in fields])
    qs = queryset if queryset is not None else (getattr(model, "all_objects", None) or model._default_manager).all()
    for obj in qs.order_by("pk"):
        writer.writerow([_safe(_value(obj, f)) for f in fields])
    return buf.getvalue()


def project_models():
    return [m for m in apps.get_models() if m._meta.app_label in {"people", "catalogue", "quotations", "visits", "finance",
                                                                    "documents", "marketing", "core", "audit", "accounts",
                                                                    "gcal", "backups"}
            and m._meta.label_lower not in SKIP_MODELS]


def counts():
    """Rows per table, archived ones counted separately: the live map of everything stored (docs/DATA.md)."""
    rows = []
    for m in project_models():
        if m._meta.app_label in ("audit", "backups", "accounts"):
            continue
        all_rows = (getattr(m, "all_objects", None) or m._default_manager).count()
        archived = (getattr(m, "all_objects").filter(archived_at__isnull=False).count()
                    if hasattr(m, "all_objects") and any(f.name == "archived_at" for f in m._meta.fields) else 0)
        rows.append({"label": str(m._meta.verbose_name_plural).capitalize(), "app": m._meta.app_label, "count": all_rows,
                     "archived": archived})
    return sorted(rows, key=lambda r: (r["app"], r["label"]))


def everything_zip():
    """One ZIP with a CSV per table. Written to a temporary file, so memory stays small."""
    tmp = tempfile.TemporaryFile()
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for m in project_models():
            zf.writestr(f"{m._meta.app_label}/{m._meta.model_name}.csv", table_csv(m))
        zf.writestr("README.txt", f"Dream Dental CRM export, {timezone.localtime():%d.%m.%Y %H:%M}.\n"
                                  "One CSV per table (UTF-8, ';' separated). Photos and documents: export them per patient.\n")
    tmp.seek(0)
    return tmp


def _slug(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")[:60] or "file"


def patient_zip(person):
    """Everything about one patient: their data as CSV, the original photos and documents, every preventiv PDF,
    visit PDFs, payment receipts and cost receipts, and a manifest listing it all (and anything that failed)."""
    from apps.documents.models import Document
    from apps.finance import pdf as finance_pdf
    from apps.finance.models import Expense, Payment
    from apps.people.models import ContactEvent, FollowUp, Lead, Note, PatientProfile
    from apps.quotations.models import QuotationLine, QuotationVersion
    from apps.visits import pdf as visit_pdf
    from apps.visits.models import Appointment, Visit, VisitItem

    manifest, failed = [], []
    tmp = tempfile.TemporaryFile()
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        data = {
            "person": (type(person), type(person).all_objects.filter(pk=person.pk)),
            "patient": (PatientProfile, PatientProfile.all_objects.filter(person=person)),
            "leads": (Lead, Lead.all_objects.filter(person=person)),
            "notes": (Note, Note.all_objects.filter(person=person)),
            "contacts": (ContactEvent, ContactEvent.all_objects.filter(person=person)),
            "follow_ups": (FollowUp, FollowUp.all_objects.filter(person=person)),
            "preventiv_versions": (QuotationVersion, QuotationVersion.objects.filter(quotation__person=person)),
            "preventiv_lines": (QuotationLine, QuotationLine.objects.filter(version__quotation__person=person)),
            "visits": (Visit, Visit.all_objects.filter(person=person)),
            "visit_treatments": (VisitItem, VisitItem.objects.filter(visit__person=person)),
            "appointments": (Appointment, Appointment.objects.filter(visit__person=person)),
            "payments": (Payment, Payment.all_objects.filter(person=person)),
            "costs": (Expense, Expense.all_objects.filter(person=person)),
            "documents": (Document, Document.all_objects.filter(person=person)),
        }
        for name, (model, qs) in data.items():
            zf.writestr(f"data/{name}.csv", table_csv(model, qs))
            manifest.append(f"data/{name}.csv")

        def add(path, getter):
            try:
                zf.writestr(path, getter())
                manifest.append(path)
            except Exception as exc:  # one unreadable file never stops the rest
                failed.append(f"{path}: {exc.__class__.__name__}")

        links = []
        for d in Document.all_objects.filter(person=person):
            if d.is_link:
                links.append(f"{d.get_folder_display()}: {d.original_filename} {d.link}")
                continue
            stem = _slug(d.original_filename.rsplit(".", 1)[0]) if d.original_filename else f"file_{d.pk}"
            ext = d.file.name.rsplit(".", 1)[-1]
            add(f"documents/{d.folder}/{d.pk}_{stem}.{ext}", lambda d=d: d.file.open("rb").read())
        if links:
            add("documents/links.txt", lambda: "\n".join(links).encode())
        for v in QuotationVersion.objects.filter(quotation__person=person).exclude(pdf=""):
            add(f"preventivs/{_slug(v.display_ref)}.pdf", lambda v=v: v.pdf.open("rb").read())
        for v in Visit.all_objects.filter(person=person, status="done"):
            add(f"visits/visit_{v.number}.pdf", lambda v=v: visit_pdf.render_pdf(v))
        for p in Payment.all_objects.filter(person=person, status="paid"):
            add(f"receipts/{p.number}.pdf", lambda p=p: finance_pdf.receipt_pdf(p))
        for e in Expense.all_objects.filter(person=person).exclude(receipt=""):
            add(f"costs/{e.pk}_{e.category}.{e.receipt.name.rsplit('.', 1)[-1]}", lambda e=e: e.receipt.open("rb").read())
        text = [f"{person.display_name} — export of {timezone.localtime():%d.%m.%Y %H:%M}", "", "Included:"] + \
               [f"  {m}" for m in manifest] + (["", "Could not be read:"] + [f"  {f}" for f in failed] if failed else [])
        zf.writestr("MANIFEST.txt", "\n".join(text) + "\n")
    tmp.seek(0)
    return tmp, failed
