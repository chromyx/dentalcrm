"""5.2 and 5.3: Kartela's control page (apps/core/control.py)."""

from datetime import date, timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_not_required
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.audit import recorder

from . import control, plans, support
from .models import ManagedClinic


def _keyed(view):
    """No login: only `Authorization: Bearer <KARTELA_CONTROL_KEY>`. Anything else (or no key set) is "not found"."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not control.authorised(request.headers.get("Authorization")):
            raise Http404
        expected = request.POST.get("expected_installation") if request.method == "POST" else None
        if expected is not None and expected != control.installation_id():
            response = JsonResponse({"error": "installation changed"}, status=412)
        else:
            response = view(request, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response
    return login_not_required(csrf_exempt(wrapper))


@_keyed
@require_GET
def control_status(request):
    return JsonResponse(control.copy_status())


@_keyed
@require_POST
def control_paid_until(request):
    """The paid-until date, (P2f) the trial end and the free pilot with its review date. A field that is not sent stays
    as it is; an empty date is cleared. All of it at once or nothing."""
    dates = {}
    for field in ("paid_until", "trial_until"):
        if field not in request.POST:
            dates[field] = control.KEEP
            continue
        value = request.POST[field].strip()
        try:
            dates[field] = date.fromisoformat(value) if value else None
        except ValueError:
            return JsonResponse({"error": f"{field} must be YYYY-MM-DD"}, status=400)
    pilot = control.KEEP
    if "free_pilot" in request.POST or "pilot_review_on" in request.POST:
        free, value = request.POST.get("free_pilot"), request.POST.get("pilot_review_on", "").strip()
        try:
            pilot = {"1": True, "0": False}[free], date.fromisoformat(value) if value else None
        except (KeyError, ValueError):
            return JsonResponse({"error": "free_pilot must be 1 or 0, pilot_review_on YYYY-MM-DD"}, status=400)
        if pilot[1] and not pilot[0]:
            return JsonResponse({"error": "a review date needs a free pilot"}, status=400)
    if all(v is control.KEEP for v in (*dates.values(), pilot)):
        return JsonResponse({"error": "nothing to set"}, status=400)
    now = control.set_paid_until(dates["paid_until"], trial=dates["trial_until"], pilot=pilot)
    trial = control.trial_until()
    answer = {"paid_until": now.isoformat() if now else None, "trial_until": trial.isoformat() if trial else None}
    if pilot is not control.KEEP:
        free, review = control.pilot()
        answer.update(free_pilot=free, pilot_review_on=review.isoformat() if review else None)
    return JsonResponse(answer)


@_keyed
@require_POST
def control_support(request):
    """A1: a one-use support link for Kartela's panel (the path only: the panel knows this copy's address)."""
    visit, token = support.make_link()
    return JsonResponse({"path": reverse("core:support_enter", args=[token]), "visit": visit.pk})


@login_not_required
@never_cache
def support_enter(request, token):
    """A1: the operator's browser arrives with the one-use link and is logged in as Kartela support."""
    user = support.support_user()
    visit = support.enter(token, user)
    if visit is None:
        raise Http404
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session[support.SESSION_KEY] = visit.pk
    return redirect("core:home")


@require_POST
def support_leave(request):
    support.leave(request)
    return redirect("accounts:login")


@_keyed
@require_POST
def control_package(request):
    """P2b: receive the operator's package. "enforced" stays false: P2c (apps/core/modules.py) enforces it only in part."""
    try:
        status, held = plans.receive(plans.parse(request.POST))
    except ValidationError:
        return JsonResponse({"error": "invalid package"}, status=400)
    except plans.Refused as exc:
        return JsonResponse({"error": exc.reason, **plans.as_json(exc.held)}, status=409)
    return JsonResponse({"status": status, "enforced": False, **plans.as_json(held)})


def operator_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not control.is_operator(request.user):
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


@operator_required
def clinics(request):
    from .clinic_setup import readiness

    from . import modules
    from .plans import MODULES

    query = request.GET.get("q", "").strip()[:150]
    rows = []
    for clinic, st in control.overview():
        if query and query.casefold() not in f"{clinic.name} {clinic.url}".casefold():
            continue
        keys = st.get("active_features")
        if isinstance(keys, list):
            st["feature_labels"] = [label for key, label in {**MODULES, **modules.OWN}.items() if key in keys]
        rows.append((clinic, st, readiness(clinic, st)))
    with recorder.system():
        for clinic, st, ready in rows:  # only when it answered: no numbers are kept, they are always asked again
            if clinic.installation_id and ready["reported"] == clinic.installation_id:
                row = ManagedClinic.objects.filter(pk=clinic.pk, archived_at=None, installation_id=ready["reported"]).first()
                if row:  # still that clinic: not archived while the others were answering
                    row.last_answer_at, row.last_health = timezone.now(), control.health(st)
                    row.save(update_fields=["last_answer_at", "last_health"])
                    clinic.last_health = row.last_health
                    support.note_minutes(row, st.get("support"))  # A1: the minutes of its support visits
    spent = support.totals()
    for clinic, st, ready in rows:
        clinic.support_spent = spent.get(clinic.pk)
        # A2: what it says now, else what it said last with its time (never zeros for a copy that does not answer)
        live = ready["answer_ok"] and not ready["mismatch"]
        facts = control.health(st) if live else clinic.last_health
        st["health"] = control.health_view(facts) if facts else None
        st["health_known_at"] = None if live else clinic.last_answer_at
    return render(request, "core/clinics.html", {"rows": rows, "query": query, "nav_active": "settings",
                                                 "kartela_domain": settings.KARTELA_DOMAIN,
                                                 "grace_days": settings.PAID_GRACE_DAYS, "today": timezone.localdate()})


@operator_required
@require_POST
def clinic_billing(request, pk):
    """One clinic's payment in one place (owner, 2026-12-17: a trial and a pilot are the same thing, "free").
    free, no date  - free until changed here: sent now and again by itself until the copy confirms;
    free, a date   - free until that day, then it must pay (reminder, grace days, pause);
    paid           - paid until a date that has not passed;
    due            - must pay now, with the grace days the operator picks (owner, 2026-12-17; none = read-only from
                     today, as when a clinic is ended): the copy pauses PAID_GRACE_DAYS after its paid-until day, so that
                     day is set back by the days not given. Assumes the copy's PAID_GRACE_DAYS is the operator's.
    The last three end any free period in the same step and happen only while the copy answers."""
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    action, today = request.POST.get("action"), timezone.localdate()
    value = request.POST.get("free_until" if action == "free" else "paid_until", "").strip()
    try:
        day = date.fromisoformat(value) if value else None
    except ValueError:
        day = False
    if action not in ("free", "paid", "due") or day is False or (action == "paid" and day is None):
        messages.error(request, _("Choose a date."))
        return redirect("core:clinics")
    if day and day < today:
        messages.error(request, _("Choose a date that has not passed."))
        return redirect("core:clinics")
    if action == "due" and request.POST.get("confirm") != "yes":
        messages.error(request, _("To ask for payment now, tick the box."))
        return redirect("core:clinics")
    if action == "free" and day is None:
        with transaction.atomic():
            clinic = ManagedClinic.objects.select_for_update().get(pk=pk)
            clinic.free_pilot, clinic.pilot_review_on, clinic.pilot_pending = True, None, True
            clinic.trial_until, clinic.trial_pending = None, True  # an old trial date on the copy is cleared too
            clinic.save(update_fields=["free_pilot", "pilot_review_on", "pilot_pending", "trial_until", "trial_pending"])
        try:
            plans.send_pilot(pk)
            plans.send_trial(pk)
        except control.ControlError as exc:
            messages.error(request, _("%(clinic)s did not take it yet, it is sent again by itself: %(reason)s")
                           % {"clinic": clinic.name, "reason": exc})
        else:
            messages.success(request, _("%(clinic)s is free, with no end date.") % {"clinic": clinic.name})
        return redirect("core:clinics")
    try:
        grace = min(max(int(request.POST.get("grace", settings.PAID_GRACE_DAYS)), 0), settings.PAID_GRACE_DAYS)
    except ValueError:
        grace = settings.PAID_GRACE_DAYS
    if request.POST.get("no_grace") == "yes":  # the "pays immediately" tick wins over the grace days chosen
        grace = 0
    due = today - timedelta(days=1 + settings.PAID_GRACE_DAYS - grace)
    paid = due if action == "due" else day if action == "paid" else None
    try:
        plans.end_pilot(pk, paid_until=paid, trial_until=day if action == "free" else None)
    except control.ControlError as exc:
        messages.error(request, _("%(clinic)s did not confirm, nothing changed: %(reason)s")
                       % {"clinic": clinic.name, "reason": exc})
        return redirect("core:clinics")
    if action == "free":
        messages.success(request, _("%(clinic)s is free until %(date)s, then it must pay.")
                         % {"clinic": clinic.name, "date": day.strftime("%d.%m.%Y")})
    elif action == "paid":
        messages.success(request, _("%(clinic)s is now paid until %(date)s.")
                         % {"clinic": clinic.name, "date": day.strftime("%d.%m.%Y")})
    elif grace == 0:
        messages.success(request, _("%(clinic)s must pay now: from today its copy can only be read.") % {"clinic": clinic.name})
    else:
        until = (paid + timedelta(days=settings.PAID_GRACE_DAYS)).strftime("%d.%m.%Y")
        messages.success(request, _("%(clinic)s must pay now. Grace until %(date)s, then its copy can only be read.")
                         % {"clinic": clinic.name, "date": until})
    return redirect("core:clinics")


@operator_required
@require_POST
def clinic_support(request, pk):
    """A1: open this clinic's copy as Kartela support (a new tab), only on its confirmed installation."""
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    if not clinic.installation_id:
        messages.error(request, _("Confirm this clinic's installation first (Steps)."))
        return redirect("core:clinics")
    try:
        return redirect(support.start(clinic))
    except control.ControlError as exc:
        messages.error(request, _("%(clinic)s did not open support: %(reason)s") % {"clinic": clinic.name, "reason": exc})
        return redirect("core:clinics")


@operator_required
@require_POST
def clinic_archive(request, pk):
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    control.archive_clinic(clinic)
    messages.success(request, _("%(clinic)s is off the control page (its copy keeps running).") % {"clinic": clinic.name})
    return redirect("core:clinics")


@operator_required
@require_POST
def clinic_package_sync(request, pk):
    """P2b: send (or send again) the requested package; acknowledged only on a matching answer."""
    try:
        clinic = plans.sync(pk)
    except ManagedClinic.DoesNotExist:
        raise Http404
    except control.ControlError as exc:
        name = ManagedClinic.objects.filter(pk=pk).values_list("name", flat=True).first()
        messages.error(request, _("%(clinic)s did not confirm the package, it stays pending: %(reason)s") % {
            "clinic": name, "reason": exc})
    else:
        messages.success(request, _("%(clinic)s received the %(plan)s package. Access may change immediately; its Owner "
                                    "sees a window about it.") % {"clinic": clinic.name, "plan": clinic.get_plan_display()})
    return redirect("core:clinics")


@operator_required
def clinic_new(request):
    """P2f: a new clinic from the panel. Pressing Create again with the same short name opens the same clinic."""
    from . import clinic_setup

    form = clinic_setup.NewClinicForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            clinic, created = clinic_setup.create(form.cleaned_data)
        except ValidationError as exc:
            form.add_error("slug", exc)
        else:
            if created:
                messages.success(request, _("%(clinic)s is registered. The package is sent by itself once its copy answers.")
                                 % {"clinic": clinic.name})
            else:
                messages.info(request, _("%(clinic)s already existed: nothing was made twice.") % {"clinic": clinic.name})
            return redirect("core:clinic_steps", pk=clinic.pk)
    return render(request, "core/clinic_new.html", {"form": form})


@operator_required
def clinic_steps(request, pk):
    """P2f: what the panel did and what is still to do by hand, with this clinic's control key (operator only)."""
    from . import clinic_setup
    from .secrets import decrypt

    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    st = control.fetch(clinic)  # S1: asked now, never a stored answer
    ready = clinic_setup.readiness(clinic, st)
    seen = ""
    if ready["reported"] and not clinic.installation_id:  # what the operator is shown and may confirm
        seen = signing.dumps({"clinic": clinic.pk, "id": ready["reported"]}, salt=f"identity:{request.user.pk}")
    response = render(request, "core/clinic_steps.html", {
        "clinic": clinic, "steps": clinic_setup.steps(clinic, ready), "key": decrypt(clinic.token_encrypted),
        "st": st, "ready": ready, "seen": seen})
    response["Cache-Control"] = "no-store"
    return response


@operator_required
@require_POST
def clinic_provisioned(request, pk):
    """S1: the operator says, by hand, that this clinic's server is installed. Pressing it again changes nothing."""
    with transaction.atomic():
        clinic = get_object_or_404(ManagedClinic.objects.select_for_update(), pk=pk, archived_at=None)
        if clinic.provisioned_at is None:
            clinic.provisioned_at = timezone.now()
            clinic.save(update_fields=["provisioned_at"])
    messages.success(request, _("%(clinic)s is marked as provisioned.") % {"clinic": clinic.name})
    return redirect("core:clinic_steps", pk=pk)


@operator_required
@require_POST
def clinic_identity(request, pk):
    """S1: confirm the installation the operator was shown on the Steps page. The copy is asked again: it must still
    answer with that very id, no other clinic may hold it, and a confirmed id is never replaced from here."""
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    try:
        seen = signing.loads(request.POST.get("seen", ""), salt=f"identity:{request.user.pk}", max_age=900)
    except signing.BadSignature:
        seen = None
    if not seen or seen.get("clinic") != clinic.pk:
        messages.error(request, _("The page is out of date. Check the installation again."))
        return redirect("core:clinic_steps", pk=pk)
    from .clinic_setup import readiness

    ready = readiness(clinic, control.fetch(clinic))
    with transaction.atomic():
        clinic = get_object_or_404(ManagedClinic.objects.select_for_update(), pk=pk, archived_at=None)
        taken = ManagedClinic.objects.filter(installation_id=seen["id"]).exclude(pk=pk).exists()
        if clinic.installation_id == seen["id"]:
            messages.info(request, _("This installation was already confirmed."))
        elif clinic.installation_id:
            messages.error(request, _("Another installation is already confirmed for this clinic. Nothing was changed."))
        elif ready["reported"] != seen["id"]:
            messages.error(request, _("The copy did not answer with the installation you saw. Nothing was confirmed."))
        elif taken:
            messages.error(request, _("This installation is already confirmed for another clinic. Nothing was confirmed."))
        else:
            clinic.installation_id, clinic.identity_confirmed_at = seen["id"], timezone.now()
            try:
                with transaction.atomic():
                    clinic.save(update_fields=["installation_id", "identity_confirmed_at"])
            except IntegrityError:  # the same id confirmed for another clinic at this very moment
                messages.error(request, _("This installation is already confirmed for another clinic. Nothing was confirmed."))
            else:
                messages.success(request, _("Installation confirmed."))
    return redirect("core:clinic_steps", pk=pk)


@operator_required
def clinic_package(request, pk):
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    salt = f"package:{pk}:{request.user.pk}"
    context = {"clinic": clinic}
    data = request.POST if request.method == "POST" else None
    if data is not None and "confirm" in data:
        try:
            payload = signing.loads(data["confirm"], salt=salt, max_age=900)
            plans.save_request(pk, **payload)
        except (signing.BadSignature, ValidationError, ManagedClinic.DoesNotExist):
            messages.error(request, _("The package changed. Review it again."))
        else:
            messages.success(request, _("Package request saved. No charge was made."))
        return redirect("core:clinics")
    if data is not None and "reset" in data:
        data = {"plan": data.get("plan"), "version": data.get("version")}
    form = plans.PackageForm(data, clinic=clinic)
    if form.is_valid():
        values = form.cleaned_data
        if values["version"] != clinic.config_version:
            form.add_error(None, _("The package changed. Review it again."))
        else:
            old = plans.effective(clinic.plan, clinic.module_overrides) if clinic.plan else set()
            enabled = values["enabled"]
            price = values["price"]
            payload = {"plan": values["plan"], "version": values["version"], "overrides": values["overrides"],
                       "price": str(price) if price is not None else None}
            context.update(token=signing.dumps(payload, salt=salt),
                           price=price if price is not None else plans.PRICES[values["plan"]],
                           plan=dict(form.fields["plan"].choices)[values["plan"]].split(" · ")[0],
                           enabled=[label for key, label in plans.MODULES.items() if key in enabled],
                           removed=[label for key, label in plans.MODULES.items() if key in old - enabled])
    return render(request, "core/package.html", {**context, "form": form})
