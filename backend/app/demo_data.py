import csv
import io
import random
from datetime import date
from decimal import Decimal

from .payroll import DEDUCTIONS, EARNINGS, amount

CURRENT_PERIOD = "2026-11"
DEPARTMENTS = (
    "Operations",
    "Finance",
    "Technology",
    "Human Resources",
    "Customer Support",
    "Administration",
    "Recruitment",
)
COLUMNS = (
    "employee_id",
    "employee_name",
    "department",
    "designation",
    "employment_type",
    "joining_date",
    "payroll_period",
    *EARNINGS,
    "overtime_hours",
    "overtime_rate",
    "gross_salary",
    *DEDUCTIONS,
    "total_deductions",
    "working_days",
    "days_present",
    "paid_leave",
    "unpaid_leave",
    "leave_balance",
    "net_salary",
    "payment_reference",
    "payment_status",
)


def month_offset(period: str, offset: int) -> str:
    year, month = map(int, period.split("-"))
    index = year * 12 + month - 1 + offset
    return f"{index // 12:04}-{index % 12 + 1:02}"


def generate(
    period: str = CURRENT_PERIOD, count: int = 300, planted: bool = False
) -> tuple[list[dict], list[dict]]:
    date.fromisoformat(period + "-01")
    rows = []
    labels = []
    for index in range(count):
        identity = random.Random(2026 + 997 * index)
        rng = random.Random(42 + index * 101 + int(period.replace("-", "")))
        department_index = identity.randrange(len(DEPARTMENTS))
        level = identity.randrange(3)
        basic = identity.randint(30_000, 46_000) + (level * 23500) + department_index * 1600
        basic = amount(basic + rng.randint(-60, 60))
        hours = Decimal(rng.randrange(5, 32))
        rate = amount(Decimal("175") + Decimal(level * 55))
        values = {
            "employee_id": f"EMP-{index + 1:04}",
            "employee_name": f"Fictional Employee {index + 1:04}",
            "department": DEPARTMENTS[department_index],
            "designation": ("Associate", "Specialist", "Lead")[level],
            "employment_type": "Full-time",
            "joining_date": f"202{identity.randrange(1, 5)}-01-15",
            "payroll_period": period,
            "basic_salary": basic,
            "hra": amount(basic * Decimal(".24")),
            "dearness_allowance": amount(basic * Decimal(".08")),
            "special_allowance": Decimal(2600),
            "other_allowances": Decimal(500),
            "bonus": Decimal(rng.randrange(1, 10) * 100),
            "incentives": Decimal(rng.randrange(1, 10) * 100),
            "overtime_hours": hours,
            "overtime_rate": rate,
            "overtime_amount": hours * rate,
            "pf_deduction": amount(basic * Decimal(".12")),
            "esi_deduction": Decimal(0),
            "professional_tax": Decimal(200),
            "tds": amount(basic * Decimal(".035")),
            "loan_deduction": Decimal(0),
            "leave_deduction": Decimal(0),
            "other_deductions": Decimal(0),
            "working_days": Decimal(22),
            "days_present": Decimal(rng.randrange(19, 23)),
            "paid_leave": Decimal(1),
            "unpaid_leave": Decimal(0),
            "leave_balance": Decimal(rng.randrange(3, 19)),
            "payment_reference": f"PG-{period}-{index + 1:05}",
            "payment_status": "Pending",
        }
        balance(values)
        rows.append(values)
    if planted and count >= 20:

        def plant(index, category, fn):
            values = rows[index]
            fn(values)
            labels.append({"source_row": index + 2, "employee_id": values["employee_id"], "category": category})

        for start in range(0, count, 100):
            if count - start < 20:
                break
            plant(start, "negative-net", lambda v: v.update(net_salary=Decimal("-1250")))
            plant(start + 1, "overtime-limit", lambda v: v.update(overtime_hours=Decimal(98)))
            plant(start + 2, "leave-floor", lambda v: v.update(leave_balance=Decimal(-6)))
            plant(start + 3, "pf-rate", lambda v: v.update(pf_deduction=v["pf_deduction"] + 2250))
            plant(
                start + 4,
                "duplicate-payment",
                lambda v: v.update(payment_reference=rows[start + 5]["payment_reference"]),
            )
            labels.append(
                {
                    "source_row": start + 7,
                    "employee_id": rows[start + 5]["employee_id"],
                    "category": "duplicate-payment",
                }
            )
            plant(start + 6, "net-reconcile", lambda v: v.update(net_salary=v["net_salary"] + 9150))
            plant(start + 7, "overtime-reconcile", lambda v: v.update(overtime_amount=v["overtime_amount"] + 7300))
            plant(start + 8, "gross-reconcile", lambda v: v.update(gross_salary=v["gross_salary"] + 12250))
            plant(
                start + 9,
                "deduction-share",
                lambda v: v.update(total_deductions=amount(v["gross_salary"] * Decimal(".52"))),
            )
            plant(start + 10, "bonus-peer", lambda v: (v.update(bonus=Decimal(19500)), balance(v)))
            plant(
                start + 11,
                "salary-increase",
                lambda v: (v.update(basic_salary=v["basic_salary"] * Decimal("1.31")), balance(v, True)),
            )
            plant(
                start + 12,
                "overtime-peer",
                lambda v: (
                    v.update(overtime_hours=Decimal(65), overtime_amount=v["overtime_rate"] * 65),
                    balance(v),
                ),
            )
            plant(start + 13, "missing-basic", lambda v: v.update(basic_salary=""))
            plant(
                start + 14, "duplicate-employee", lambda v: v.update(employee_id=rows[start + 15]["employee_id"])
            )
            labels.append(
                {
                    "source_row": start + 17,
                    "employee_id": rows[start + 15]["employee_id"],
                    "category": "duplicate-employee",
                }
            )
    return rows, labels


def balance(values: dict, recalculate_pf: bool = False) -> None:
    if recalculate_pf:
        values["pf_deduction"] = amount(values["basic_salary"] * Decimal(".12"))
    values["gross_salary"] = sum(values[field] for field in EARNINGS)
    values["total_deductions"] = sum(values[field] for field in DEDUCTIONS)
    values["net_salary"] = values["gross_salary"] - values["total_deductions"]


def csv_bytes(rows: list[dict], columns=COLUMNS) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")
