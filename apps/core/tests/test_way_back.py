"""KT13 release: the way back is "redeploy the previous version" (PLAN_KARTELA_BASE KT13 §3). The previous version does
not know Stage A's new columns, so each new NOT NULL column needs a default inside the database, or the old code's
inserts (a Klinika receipt, a new login) would fail."""
import pytest
from django.db import connection

NEW_COLUMNS = [("accounts_user", "role"), ("clinic_receipt", "prefix"), ("core_clinicsettings", "receipt_prefix")]


@pytest.mark.django_db
@pytest.mark.parametrize("table, column", NEW_COLUMNS)
def test_stage_a_columns_have_a_database_default(table, column):
    with connection.cursor() as cur:
        cur.execute("SELECT column_default FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
                    [table, column])
        assert cur.fetchone()[0] is not None
