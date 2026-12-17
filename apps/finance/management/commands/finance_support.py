"""F1b, support only (Kartela, never a clinic page): correct a posted payment or refund a service already done, on the
clinic's own copy, from its server console. Shows payment numbers and money only (no names, no clinical data).
Without --yes it only shows what it would do.

  manage.py finance_support show 42
  manage.py finance_support correct 42 --reason "typed 50 000, received 5 000" --by "Bergi, request 17" --amount 5000 --yes
  manage.py finance_support refund 42 100 --reason "goodwill, crown redone" --by "Bergi, request 18" --yes
"""

from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.finance import ledger
from apps.finance.models import Payment


def money(text):
    try:
        return Decimal(text)
    except (InvalidOperation, TypeError) as exc:
        raise CommandError(f"Not an amount: {text}") from exc


class Command(BaseCommand):
    help = "Support only: correct a posted payment (linked reversal, optional replacement) or refund a done service."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["show", "correct", "refund"])
        parser.add_argument("payment", type=int, help="the payment's id")
        parser.add_argument("amount", nargs="?", help="refund: the amount, in the payment's currency")
        parser.add_argument("--amount", dest="replacement", help="correct: the right amount, posted again")
        parser.add_argument("--rate", help="correct: the confirmed rate when the visit is in another currency")
        parser.add_argument("--reason", default="")
        parser.add_argument("--by", default="", help="who approved it (and the support request)")
        parser.add_argument("--yes", action="store_true", help="apply it; without it nothing is saved")

    def handle(self, *args, action, payment, amount, replacement, rate, reason, by, yes, **options):
        original = Payment.all_objects.filter(pk=payment).select_related("visit").first()
        if original is None:
            raise CommandError("No such payment.")
        out = self.stdout.write
        out(f"#{original.pk} {original.get_kind_display()} {original.amount} {original.currency} {original.method} "
            f"{original.date:%Y-%m-%d} patient #{original.person_id} visit #{original.visit_id or '-'} "
            f"on visit {ledger.on_visit(original)} credit left {ledger.credit_left(original)}")
        if action == "show":
            return
        if not yes:
            out("Nothing saved: add --yes to apply.")
            return
        try:
            if action == "correct":
                reversal, new = ledger.correct(original, reason=reason, by=by,
                                               amount=money(replacement) if replacement else None,
                                               applied_rate=money(rate) if rate else None)
                out(f"Reversal #{reversal.pk}" + (f", replacement #{new.pk} {new.amount} {new.currency}" if new else ""))
            else:
                if amount is None:
                    raise CommandError("Give the amount to refund.")
                refund = ledger.refund_service(original, money(amount), reason=reason, by=by)
                out(f"Refund #{refund.pk} {refund.amount} {refund.currency}; visit #{refund.visit_id} price reduced "
                    f"by {refund.applied_amount}")
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
