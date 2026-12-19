# Doctor pay: own work minus its costs, or a wage (2026-12-17, Claude → Codex)

Owner's rule of 2026-12-16 (DOREZIMI): a doctor gets **the value of their own work minus the costs of that work**, or
**an agreed wage**. Never a percentage. Branch `claude/doctor-pay-models` from `main` `ea66d21`. Not deployed.

## What changed
- `DoctorAgreement.Method.WORK` ("Their own work minus its costs"): 100 % of the doctor's work (own and other
  doctors' patients), minus the costs of that work, released at full payment or with each payment (per agreement).
  `SALARY` is the wage: once per month, in its own currency; the doctor's work earns nothing more.
- The percentage methods (`percent`, `fixed_percent`, `own_all`) stay in the table so old rows still read, but are
  never offered (`PayMethodsForm`), never enabled (`agreements.enabled()` keeps only `APPROVED`), never counted. An
  old row in use is listed to review ("…is a percentage… not counted"). Referral fields on agreements are no longer
  computed; the per-patient % between doctors (Finances → Doctors, F3) is untouched.
- Costs (`agreements._costs`): `Expense` on the visit, category lab / x-ray / medicines / materials / other, paid by
  the clinic, not cancelled (planned counts), not put on the patient's bill. It belongs to the doctor it names, or to
  the visit's only doctor. **To review, taken off from nobody:** no doctor named and several doctors worked; a named
  doctor with no work on the visit; another currency than the visit (never converted); a clinical cost on no visit.
  Costs above the work: pay 0, flagged.
- Finances → Doctors (`finance:doctors`) has **Pay under the agreements** when a method is on: per doctor and currency
  the work, costs taken off, wage, changes to closed months, pay, and what the clinic paid them in the period
  (`agreements.period_pay`). Settings → Doctor agreements only sets the terms now (the old preview table is gone).
- **Closed months:** a month close (`ledger.close_day(monthly=True)`) stores the month's pay in
  `DayClose.doctor_pay` (`agreements.freeze`). A closed month always shows what it kept. When the records later give
  another amount for it (a late cost, an edited visit), the difference is listed to review and **added to the first
  open month**, so closed + open always equals the records. New terms cannot start on or before the last closed day,
  and an agreement that covers a closed month cannot be archived.
- F3a "What is owed": the "no pay rule is confirmed yet" line shows only while no pay method is on.

## Worked example to reconcile (fictional; `apps/finance/tests/test_doctor_pay.py`)
Exchange rate 100 lek = 1 €. Patient **Arta Sintetike**. Agreements from 01.01.2026:
- **Alfa Sintetik**: own work minus its costs, released with each payment. Arta's own doctor (first visit 01.02.2026).
- **Beta Sintetik**: own work minus its costs, released when the visit is fully paid.
- **Gama Sintetik**: wage 60,000 lek a month.

Visit 10.03.2026, in euros: crown 800 € (Alfa), filling 200 € (Beta), taxi 100 € (other cost, nobody's work).
Price 1,100 €. Costs, all planned and paid by the clinic:
- lab 150 €, names Alfa → Alfa's cost;
- material 40 €, no doctor, two doctors worked → **to review**, taken off from nobody;
- x-ray 2,000 lek, names Beta, on a euro visit → **to review**, never converted;
- material 25 € for Arta on no visit → **to review**.

Payments: 550 € on 10.03, 550 € on 05.04, service refund 110 € on 03.05 (10 % of the visit back).

Each payment is split 800 : 200 : 100 (Alfa : Beta : taxi). Alfa is due 800 − 150 = 650 €; Beta 200 €.

| Month | Alfa work | Alfa costs | **Alfa pay** | Beta work | **Beta pay** | **Gama pay** | Clinic: paid / taxi / doctors / keeps |
|---|---|---|---|---|---|---|---|
| 03.2026 | 400 € | 75 € | **325 €** | 100 € | **0 €** (200 € waiting, 550 € still to pay) | **60,000 lek** | 550 / 50 / 325 / 225 € |
| 04.2026 | 400 € | 75 € | **325 €** | 100 € | **200 €** | **60,000 lek** | 550 / 50 / 525 / 25 € |
| 05.2026 | −80 € | 0 € | **−80 €** | −20 € | **−20 €** | **60,000 lek** | −110 / −10 / −100 / −10 € |
| Total | 720 € | 150 € | **570 €** | 180 € | **180 €** | **180,000 lek** | 990 / 90 / 750 / 240 € |

**A refund never shrinks the costs** (owner, 2026-12-19): the lab cost comes off in step with what is paid of the
price that day, and a refund lowers that price, so after it the whole cost stays taken off (Alfa 800 × 90 % − 150).

Lek and euros are never added together; Gama has no euro line. "Keeps" is before the clinic's own costs.

**Closed month.** Close 03.2026 counting 550 € cash: it keeps Alfa 325 €, Beta 0 €, Gama 60,000 lek. Then an
x-ray of 20 € dated 12.03, naming Alfa, is added. The records now give Alfa 315 € for March (650 → 630 due):
March still shows **325 €** plus a review line "03.2026 is closed … −10.00 EUR"; April shows 315 − 10 = **305 €**
("Changes to closed months" −10); March–May together **567 €** = 630 × 90 %. A new agreement for Alfa from 15.03 is
refused; from 01.04 it is accepted; archiving Alfa's agreement is refused. Close 04.2026 (counting 1,100 €): nothing
is carried any more and May shows **−63 €**.

## Checks (local, own PostgreSQL 17 container, no real data)
| Command | Result |
|---|---|
| `pytest apps/finance/tests/test_doctor_pay.py` | 5 passed |
| `pytest apps/finance apps/core/tests/test_security.py apps/audit` | 291 passed |
| `pytest apps` | 1316 passed, 0 failed |
| `makemigrations --check --dry-run` | No changes detected |
| `migrate finance 0022`, then `migrate` | both ways OK |

## Migration and rollback
`finance 0023_doctor_pay_models`: adds `DayClose.doctor_pay` (JSON, default `{}`) and the new `work` choice on
`DoctorAgreement.method` (no data change). Rollback: archive any `work` agreements first (or they stay as rows with an
unknown method), revert the commit, then `python manage.py migrate finance 0022` (drops the stored month pay).

## Decisions left for the owner
1. Which costs belong to the work: today lab, x-ray, medicines, materials and "other" recorded on the visit. Clinic
   costs (rent, water, implants bought in bulk) never count.
2. Costs above the work: the pay for that work is 0 and the rest stays with the clinic (not taken from other work).
3. Wage: a whole month counts even when the agreement starts mid-month; a wage is ended with a new wage of 0.
4. A change to a closed month goes into the first open month by itself (and is listed). Or only listed?
5. Work on another doctor's patient counts fully as the working doctor's work; the patient's % between doctors stays
   as before on Finances → Doctors and F3.
6. The doctor's own page and statement PDF still show what patients paid for their work, not this pay. Add it?
7. F3a "What is owed" does not turn this pay into the clinic's debt yet.
8. Admin sees the pay on Finances → Doctors (as the rest of that page); only the Owner sets the terms.
