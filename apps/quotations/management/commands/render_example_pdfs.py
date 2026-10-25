"""Render the clinic's example preventivs (Marin, Mirko, Michele) as PDFs into a folder, to check the design.

Nothing is saved: everything happens inside a transaction that is rolled back.
"""

from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalogue.models import Service
from apps.people.models import Person
from apps.quotations import pdf, services


def svc(name):
    return Service.objects.get(name_en=name)


class Command(BaseCommand):
    help = "Write example preventiv PDFs (IT and EN) to OUT_DIR for a visual check. Saves nothing."

    def add_arguments(self, parser):
        parser.add_argument("out_dir")

    def handle(self, out_dir, **options):
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        with transaction.atomic():
            # Marin: options A/B, comparison with the earlier quote, payment per visit
            marin = services.create_quotation(Person.objects.create(first_name="Marin", last_name="Radulovic", preferred_language="it"))
            marin.title, marin.subtitle = "Controfferta Dream Dental", "4 impianti + 4 monconi + barra in titanio – due opzioni di materiale"
            marin.previous_quote_amount = Decimal("5045")
            marin.save()
            services.add_service_line(marin, svc("Premium titanium dental implant + abutment"), 4, visit_no=1)
            services.add_service_line(marin, svc("Prosthetic abutment"), 4, visit_no=1)
            bar = services.add_service_line(marin, svc("Titanium bar / support structure"), 1, visit_no=2)
            services.update_line(bar, unit_price=Decimal("300"))
            services.add_service_line(marin, svc("Implant study + 3D scan + treatment planning"), 1)
            a = services.add_option(marin, "Opzione A – 12 corone in metallo-ceramica")
            b = services.add_option(marin, "Opzione B – 12 corone in zirconia")
            services.add_service_line(marin, svc("Metal-ceramic crown"), 12, option=a, visit_no=2)
            services.add_service_line(marin, svc("Zirconia crown"), 12, option=b, visit_no=2)
            services.add_text(marin, title="Servizi inclusi per trattamenti sopra €3.000", body="- Hotel per 3 notti durante la prima visita.\n- Transfer aeroporto – hotel/clinica – aeroporto per entrambe le visite.")
            (out / "marin-it.pdf").write_bytes(pdf.render_pdf(marin))

            # Mirko: standard vs promo prices, teeth, 2 visits
            mirko = services.create_quotation(Person.objects.create(first_name="Mirko", last_name="Esempio", preferred_language="it"))
            mirko.title, mirko.subtitle = "Offerta promozionale speciale", "Piano implantoprotesico e conservativo personalizzato"
            mirko.show_standard_prices = True
            mirko.summary = "Riabilitazione con 8 impianti premium, 12 otturazioni e 8 corone in zirconia."
            mirko.save()
            services.add_service_line(mirko, svc("Premium titanium dental implant + abutment"), visit_no=1, teeth=services.parse_teeth("16 14 24 26 36 34 44 46"))
            services.add_service_line(mirko, svc("Filling / root-canal filling"), 12, visit_no=1)
            services.add_service_line(mirko, svc("Zirconia crown"), visit_no=2, teeth=services.parse_teeth("14-24"))
            (out / "mirko-it.pdf").write_bytes(pdf.render_pdf(mirko))

            # Marzano (feedback 2026-10-25): standard vs promo, two visits with descriptions, conditions
            whitening = Service.objects.create(name_en="Teeth whitening", name_it="Sbiancamento dentale", price=Decimal("90"), standard_price=Decimal("180"))
            cleaning = Service.objects.create(name_en="Professional cleaning", name_it="Pulizia dentale professionale", price=Decimal("30"), standard_price=Decimal("60"))
            marzano = services.create_quotation(Person.objects.create(last_name="Marzano", preferred_language="it"))
            rows = [(svc("Premium titanium dental implant + abutment"), 3, 1), (svc("Zirconia crown"), 3, 2),
                    (svc("Filling / root-canal filling"), 3, 1), (whitening, 1, 2), (cleaning, 1, 1)]
            services.save_builder(
                marzano,
                {"title": "Offerta promozionale speciale", "subtitle": "Preventivo odontoiatrico personalizzato", "language": "it",
                 "currency": "EUR", "valid_days": 7, "summary": "", "show_standard_prices": True, "discount_type": "none",
                 "discount_value": 0, "previous_quote_amount": None, "payment_plan": "by_visit",
                 "notes": "Prezzi di riferimento utilizzati per illustrare l'offerta. La distribuzione delle procedure tra le visite e le tempistiche sono soggette a valutazione medica. I servizi di viaggio e hotel non sono inclusi in questo preventivo.",
                 "internal_note": ""},
                {}, [{"service": s, "quantity": q, "visit_no": v, "unit_price": s.price, "standard_price": s.standard_price} for s, q, v in rows], [],
            )
            marzano.texts.exclude(visit_no__isnull=False).delete()
            (out / "marzano-it.pdf").write_bytes(pdf.render_pdf(marzano))

            # Michele in English, 50/50, a long list to test page breaks, as a DRAFT preview
            long = services.create_quotation(Person.objects.create(first_name="Michele", last_name="Fortuno", preferred_language="en"))
            long.payment_plan = "split"
            long.discount_type, long.discount_value = "percent", Decimal("5")
            long.save()
            for i in range(28):
                line = services.add_service_line(long, svc("Metal-ceramic crown" if i % 2 else "Filling / root-canal filling"), 1, visit_no=1 + i % 2)
                services.update_line(line, description=f"Line {i + 1} of a long preventiv, to check page breaks")
            (out / "long-en-draft.pdf").write_bytes(pdf.render_pdf(long, draft=True))
            transaction.set_rollback(True)
        self.stdout.write(self.style.SUCCESS(f"Wrote 4 PDFs to {out}"))
