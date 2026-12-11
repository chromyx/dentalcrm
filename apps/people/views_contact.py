"""Contact tracking: log a contact, follow-ups, lead stages (step A7b)."""

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.http import next_url

from . import services
from .forms import ContactEditForm, FollowUpForm, LogContactForm
from .models import ContactEvent, FollowUp, Lead, Person
from .access import admin_only, check, person_for


def _file(person, tab="overview"):
    return f"{reverse('people:detail', args=[person.pk])}?tab={tab}"


def log_contact(request, pk):
    person = person_for(request, pk)
    lead = services.open_lead(person)
    follow_up = None
    if (fid := request.GET.get("follow_up") or request.POST.get("close_follow_up", "")).isdigit():
        follow_up = FollowUp.objects.filter(pk=int(fid), person=person, status=FollowUp.Status.OPEN).first()
    initial = {"channel": request.GET.get("channel") or "whatsapp"}
    form = LogContactForm(request.POST or None, lead=lead, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        services.log_contact(
            person, data["channel"], data["outcome"], summary=data["summary"], at=data["at"],
            next_follow_up=form.next_follow_up_date(), follow_up_reason=data["follow_up_reason"],
            close_follow_up=follow_up, stage=data.get("stage") or None, lost_reason=data.get("lost_reason", ""),
        )
        messages.success(request, _("Contact saved."))
        return redirect(next_url(request, _file(person)))
    return render(request, "people/log_contact.html", {
        "form": form, "person": person, "lead": lead, "follow_up": follow_up,
        "next": request.GET.get("next", ""),
    })


def contact_edit(request, pk):
    contact = get_object_or_404(ContactEvent.objects.select_related("person"), pk=pk)
    check(request, contact.person)
    form = ContactEditForm(request.POST or None, instance=contact)
    if request.method == "POST":
        if request.POST.get("archive"):
            contact.archive()
            services.refresh_last_contacted(contact.person)
            messages.success(request, _("Contact removed. It stays in the history."))
            return redirect(_file(contact.person))
        if form.is_valid():
            form.save()
            services.refresh_last_contacted(contact.person)
            messages.success(request, _("Contact corrected."))
            return redirect(_file(contact.person))
    return render(request, "people/contact_edit.html", {"form": form, "contact": contact})


def follow_up_add(request, pk):
    person = person_for(request, pk)
    kind = request.GET.get("kind") if request.GET.get("kind") in FollowUp.Kind.values else FollowUp.Kind.FOLLOW_UP
    form = FollowUpForm(request.POST or None, initial={"kind": kind})
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        follow_up = services.add_follow_up(person, data["due_on"], data["reason"], kind=data["kind"], time=data["time"])
        messages.success(request, _("%(what)s planned.") % {"what": follow_up.get_kind_display()})
        return redirect(_file(person))
    return render(request, "people/follow_up_form.html", {"form": form, "person": person})


def follow_up_edit(request, pk):
    follow_up = get_object_or_404(FollowUp.objects.select_related("person"), pk=pk, status=FollowUp.Status.OPEN)
    check(request, follow_up.person)
    form = FollowUpForm(request.POST or None, instance=follow_up)
    if request.method == "POST":
        if request.POST.get("cancel"):
            follow_up.status = FollowUp.Status.CANCELLED
            follow_up.save()
            messages.success(request, _("Follow-up cancelled."))
            return redirect(next_url(request, _file(follow_up.person)))
        if form.is_valid():
            form.save()
            messages.success(request, _("Follow-up moved."))
            return redirect(next_url(request, _file(follow_up.person)))
    return render(request, "people/follow_up_form.html", {"form": form, "person": follow_up.person, "follow_up": follow_up,
                                                         "next": request.GET.get("next", "")})


@require_POST
def journey_stage(request, pk):
    """Set the patient's journey by hand (the automatic moves only go forward from here)."""
    from .models import PatientProfile

    profile = get_object_or_404(PatientProfile, person_id=pk)
    check(request, profile.person)
    stage = request.POST.get("journey", "")
    if stage in PatientProfile.Journey.values:
        profile.journey_stage = stage
        profile.save()
        messages.success(request, _("Journey changed to %(stage)s.") % {"stage": profile.get_journey_stage_display()})
    return redirect(next_url(request, _file(profile.person)))


@require_POST
@admin_only
def lead_stage(request, pk):
    """Change a lead's stage from the patient file or by dragging on the lead board."""
    lead = get_object_or_404(Lead.with_older if request.user.is_superuser else Lead.objects, pk=pk)
    try:
        services.change_stage(lead, request.POST.get("stage", ""), lost_reason=request.POST.get("lost_reason", ""))
    except Exception as exc:  # ValidationError: unknown stage or missing lost reason
        message = " ".join(getattr(exc, "messages", [str(exc)]))
        if request.headers.get("x-requested-with") == "fetch":
            return JsonResponse({"ok": False, "error": message}, status=400)
        messages.error(request, message)
    else:
        if request.headers.get("x-requested-with") == "fetch":
            return JsonResponse({"ok": True, "stage": lead.stage})
        messages.success(request, _("Stage changed to %(stage)s.") % {"stage": lead.get_stage_display()})
    return redirect(next_url(request, _file(lead.person)))
