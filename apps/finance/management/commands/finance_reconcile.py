"""F1 step 1: `python manage.py finance_reconcile` prints, READ ONLY, where today's two ways of counting a patient's
money disagree and the money received per currency, month and doctor (docs/kartela/F1.md §7). Patients are shown by
number only (no names). Run it on a test copy, or on a restored backup copy only with the owner's approval."""

from django.core.management.base import BaseCommand

from apps.finance import reconcile

LABELS = {
    reconcile.DEPOSIT: "G1 deposit without a visit",
    reconcile.CURRENCY: "G2 paid in another currency than the visit",
    reconcile.BEFORE_PRICE: "S12 paid before the visit had a price",
    reconcile.ON_FREE: "S13 paid on a free visit",
}


class Command(BaseCommand):
    help = "Read-only: where the patient file header (euros) and the visits (per currency) count money differently."

    def handle(self, *args, **options):
        data = reconcile.report()
        out = self.stdout.write
        out(f"Patients with payments: {data['checked']}; with a payment the visits do not count: {len(data['patients'])}")
        for cause, amounts in data["causes"].items():
            out(f"  {LABELS[cause]}: " + ", ".join(f"{amount} {cur}" for cur, amount in sorted(amounts.items())))
        for row in data["patients"]:
            out(f"  patient #{row['person']}: " + "; ".join(
                f"payment #{i['payment']} {i['amount']} {i['currency']} ({LABELS[i['cause']]})" for i in row["outside"]))
        out("Received per currency, month and doctor:")
        for (currency, month, doctor), amount in sorted(data["totals"].items()):
            out(f"  {month} {currency} {doctor}: {amount}")
        out("Nothing was changed.")
