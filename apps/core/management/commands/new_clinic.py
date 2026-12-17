"""3.1 New clinic in one hour (docs/NEW_CLINIC.md made automatic).

    docker compose exec web python manage.py new_clinic smile --owner arben          (→ smile.kartela.al)
    docker compose exec web python manage.py new_clinic smile --domain crm.smile.al --owner arben

Writes two files into clinics/ (never committed, see .gitignore), and prints only their paths, never a secret:
- clinics/<slug>.env: every Coolify variable, with new keys made here (Django secret, backup key, admin address);
  the values only Hetzner/Cloudflare/Backblaze can give (database, Redis, bucket keys) are marked FILL IN;
- clinics/<slug>.md: the checklist with this clinic's names filled in, in the order to do it.
"""

import secrets
from pathlib import Path

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.management.utils import get_random_secret_key
from django.utils.text import slugify

FILL = "FILL-IN"


KARTELA_DOMAIN = settings.KARTELA_DOMAIN  # every clinic at <short name>.<domain> (docs/KARTELA_RUNDOWN.md); DNS: *.<domain> → server


def env_lines(slug, domain, owner):
    return {
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": get_random_secret_key(),
        "DJANGO_ALLOWED_HOSTS": domain,
        "DJANGO_CSRF_TRUSTED_ORIGINS": f"https://{domain}",
        "DJANGO_ADMIN_URL": f"office-{secrets.token_hex(4)}/",
        "DATABASE_URL": f"{FILL} (Coolify Postgres, internal URL, ending /dentalcrm)",
        "REDIS_URL": f"{FILL} (Coolify Redis, internal URL)",
        "PRIVATE_STORAGE_BUCKET": f"{slug}-private",
        "PRIVATE_STORAGE_ENDPOINT_URL": f"{FILL} (Cloudflare R2 endpoint)",
        "PRIVATE_STORAGE_ACCESS_KEY_ID": FILL,
        "PRIVATE_STORAGE_SECRET_ACCESS_KEY": FILL,
        "BACKUP_STORAGE_BUCKET": f"{slug}-backups",
        "BACKUP_STORAGE_ENDPOINT_URL": f"{FILL} (Backblaze B2 endpoint)",
        "BACKUP_STORAGE_REGION": FILL,
        "BACKUP_STORAGE_ACCESS_KEY_ID": FILL,
        "BACKUP_STORAGE_SECRET_ACCESS_KEY": FILL,
        "BACKUP_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "KARTELA_CONTROL_KEY": secrets.token_urlsafe(32),  # Kartela clinics on the dedicated platform
        "EMAIL_URL": f"{FILL} (smtp+tls://address:app-password@smtp.gmail.com:587, for health e-mails)",
        "TIME_ZONE": settings.TIME_ZONE,
        "DJANGO_ADMIN_USERNAME": owner,
        "DJANGO_ADMIN_PASSWORD": f"{FILL} by the clinic owner, then delete after the first deploy",
    }


CHECKLIST = """# New clinic: {name} ({slug})

Made by `new_clinic` on {today}. The keys are in `clinics/{slug}.env`: put **DJANGO_SECRET_KEY** and
**BACKUP_ENCRYPTION_KEY** in the password manager first, then give the backup key to the clinic owner.

1. [ ] Server: a new Coolify project **{slug}** (own Hetzner server, or an existing one with room). DEPLOY.md Phases 1–2.
2. [ ] Cloudflare R2: bucket **{slug}-private** + its own API key → PRIVATE_STORAGE_* in the .env file.
3. [ ] Backblaze B2: bucket **{slug}-backups** (private) + its own key → BACKUP_STORAGE_*.
4. [ ] Coolify: new PostgreSQL 17 and Redis in the project → DATABASE_URL (change `/postgres` to `/dentalcrm`), REDIS_URL.
5. [ ] Coolify: new resource from `chromyx/dentalcrm`, branch `main`, Docker Compose `/docker-compose.prod.yml`;
       paste every line of `clinics/{slug}.env` (no FILL-IN left) as environment variables. Deploy.
6. [ ] Domain: DNS A record **{domain}** → the server's IP; set the domain in Coolify (HTTPS by itself).
7. [ ] First login: Coolify → the CRM → Terminal (service web), the owner types the password themselves:
       `DJANGO_ADMIN_USERNAME={owner} DJANGO_ADMIN_PASSWORD='a long passphrase' python manage.py ensure_admin`
       (DJANGO_ADMIN_* are not Coolify variables). Staff: Settings → Users.
8. [ ] Settings → Getting started: clinic details, logo, doctors, price list (or Settings → Data → Import patients).
9. [ ] Settings → System check: all green; Backups → Back up now = OK.
10. [ ] Hand over: admin login and backup key to the owner's password manager; write the agreed price and support in
       OWNER_LIST / the contract.
11. [ ] Control page: on the isolated platform, Kartela clinics → Add a clinic: **{name}**, https://{domain},
       and KARTELA_CONTROL_KEY from `clinics/{slug}.env`. Set "Paid until" there when the clinic pays (no Redeploy).
"""


class Command(BaseCommand):
    help = "Prepare a new clinic's copy: new keys and a filled-in checklist in clinics/ (nothing is sent anywhere)."

    def add_arguments(self, parser):
        parser.add_argument("slug", help="Short name, e.g. smile (used for buckets and the Coolify project).")
        parser.add_argument("--domain", default="", help=f"Default <short name>.{KARTELA_DOMAIN}; or the clinic's own, e.g. crm.smileclinic.al")
        parser.add_argument("--owner", default="owner", help="The clinic owner's login name.")
        parser.add_argument("--name", default="", help="The clinic's name, for the checklist.")
        parser.add_argument("--folder", default=str(Path(settings.BASE_DIR) / "clinics"))
        parser.add_argument("--plan", choices=("klinika", "pro"), help="Initial requested package")
        parser.add_argument("--demo", action="store_true",
                            help="The demo site (3.4): made-up patients rebuilt every night (docs/DEMO.md).")

    def handle(self, slug, domain, owner, name, folder, demo=False, **options):
        from django.utils import timezone

        slug = slugify(slug)
        domain = (domain or f"{slug}.{KARTELA_DOMAIN}").strip().lower()
        if not slug or "." not in domain:
            raise CommandError("Give a short name and a full domain such as crm.smileclinic.al.")
        out = Path(folder)
        out.mkdir(parents=True, exist_ok=True)
        env_file, md_file = out / f"{slug}.env", out / f"{slug}.md"
        if env_file.exists():
            raise CommandError(f"{env_file} already exists: its keys may be in use. Remove it by hand to start again.")
        values = env_lines(slug, domain, owner)
        if options.get("plan"):
            values.update(KARTELA_PLAN=options["plan"], KARTELA_CONFIG_VERSION="1")
        if demo:  # after the first deploy: python manage.py load_local_demo; then every night by itself
            values.update(DEMO_SITE="true", DEMO_PASSWORD=secrets.token_urlsafe(9))
        env_file.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
        env_file.chmod(0o600)
        md_file.write_text(CHECKLIST.format(name=name or slug, slug=slug, domain=domain, owner=owner,
                                            today=timezone.localdate().isoformat()), encoding="utf-8")
        self.stdout.write(f"Written (keys are only in the first file, never shown here):\n  {env_file}\n  {md_file}")
