"""
Blank invalid phone values on ``cliente`` and ``cliente2``.

Users have entered ``0``, ``.``, and other placeholders that SISGEN rejects
(``TelefonoPersonaNaturalType`` / RO phone pattern). This command clears those
fields so a later save-time validator can keep them clean.

Usage
-----
Dry-run (default — counts + names, no writes)::

    python manage.py normalize_cliente_phones
    python manage.py normalize_cliente_phones --dry-run

Apply::

    python manage.py normalize_cliente_phones --execute

Only one table::

    python manage.py normalize_cliente_phones --table cliente
    python manage.py normalize_cliente_phones --table cliente2 --execute
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Sequence, Tuple

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from notaria.models import Cliente, Cliente2

PHONE_FIELDS: Tuple[str, ...] = ("telfijo", "telcel")

# Digits after stripping separators SISGEN/PHP allow; anything else is garbage.
_SEPARATORS = re.compile(r"[\s()\-+.|]")
_ONLY_ZEROS = re.compile(r"^0+$")


def is_invalid_phone(value: Any) -> bool:
    """True when the stored value should be blanked."""
    if value is None:
        return False
    raw = str(value).strip()
    if not raw:
        return False
    digits = _SEPARATORS.sub("", raw)
    if not digits or not digits.isdigit():
        return True
    if _ONLY_ZEROS.fullmatch(digits):
        return True
    # SISGEN XSD needs at least two digit groups (min length 2).
    if len(digits) < 2:
        return True
    return False


def display_name(row: Any) -> str:
    tip = str(getattr(row, "tipper", "") or "").strip().upper()
    if tip == "J":
        name = str(getattr(row, "razonsocial", "") or getattr(row, "nombre", "") or "").strip()
        return name or str(getattr(row, "pk", ""))
    parts = [
        getattr(row, "prinom", None),
        getattr(row, "segnom", None),
        getattr(row, "apepat", None),
        getattr(row, "apemat", None),
    ]
    name = " ".join(str(p).strip() for p in parts if p and str(p).strip())
    if name:
        return name
    return str(getattr(row, "nombre", "") or "").strip() or str(getattr(row, "pk", ""))


def fields_to_clear(row: Any, fields: Sequence[str]) -> Dict[str, str]:
    bad: Dict[str, str] = {}
    for field in fields:
        current = getattr(row, field, None)
        if is_invalid_phone(current):
            bad[field] = str(current)
    return bad


class Command(BaseCommand):
    help = (
        "Blank invalid telfijo/telcel on cliente and cliente2 "
        "(0, '.', special chars). Dry-run by default; use --execute to write."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview only (default when --execute is omitted).",
        )
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Apply updates. Without this flag the command only previews.",
        )
        parser.add_argument(
            "--table",
            choices=("all", "cliente", "cliente2"),
            default="all",
            help="Which table to normalize (default: all).",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Max rows to list/update per table (0 = no limit).",
        )

    def handle(self, *args, **options):
        if options["dry_run"] and options["execute"]:
            raise CommandError("Use either --dry-run or --execute, not both.")

        execute = bool(options["execute"])
        table = options["table"]
        limit = int(options["limit"] or 0)
        mode = "EXECUTE" if execute else "DRY-RUN"

        self.stdout.write(self.style.WARNING(f"Normalize cliente phones — {mode}"))
        self.stdout.write(f"Fields: {', '.join(PHONE_FIELDS)}")
        self.stdout.write(f"Table scope: {table}")
        self.stdout.write("")

        targets: List[Tuple[str, Any, str]] = []
        if table in ("all", "cliente"):
            targets.append(("cliente", Cliente, "idcliente"))
        if table in ("all", "cliente2"):
            targets.append(("cliente2", Cliente2, "idcontratante"))

        grand_rows = 0
        grand_fields = 0

        for label, model, pk_name in targets:
            rows_n, fields_n = self._process_table(
                label=label,
                model=model,
                pk_name=pk_name,
                execute=execute,
                limit=limit,
            )
            grand_rows += rows_n
            grand_fields += fields_n

        self.stdout.write("")
        if execute:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Done. Updated {grand_rows} row(s), cleared {grand_fields} field(s)."
                )
            )
        else:
            self.stdout.write(
                self.style.WARNING(
                    f"Dry-run: {grand_rows} row(s) would be updated, "
                    f"{grand_fields} field(s) cleared. Re-run with --execute to apply."
                )
            )

    def _process_table(
        self,
        *,
        label: str,
        model: Any,
        pk_name: str,
        execute: bool,
        limit: int,
    ) -> Tuple[int, int]:
        qs = model.objects.all().only(pk_name, "tipper", "prinom", "segnom", "apepat", "apemat", "nombre", "razonsocial", *PHONE_FIELDS)
        hits: List[Tuple[Any, Dict[str, str]]] = []
        for row in qs.iterator(chunk_size=500):
            bad = fields_to_clear(row, PHONE_FIELDS)
            if not bad:
                continue
            hits.append((row, bad))
            if limit and len(hits) >= limit:
                break

        self.stdout.write(self.style.NOTICE(f"=== {label} ==="))
        if not hits:
            self.stdout.write("  (none)")
            self.stdout.write("")
            return 0, 0

        field_total = sum(len(bad) for _, bad in hits)
        self.stdout.write(f"  rows: {len(hits)}  fields: {field_total}")
        self.stdout.write("")

        for row, bad in hits:
            pk = getattr(row, pk_name)
            name = display_name(row)
            detail = ", ".join(f"{f}={v!r}" for f, v in bad.items())
            self.stdout.write(f"  {pk}  {name}  →  {detail}")

        if execute:
            with transaction.atomic():
                for row, bad in hits:
                    for field in bad:
                        setattr(row, field, "")
                    row.save(update_fields=list(bad.keys()))

        self.stdout.write("")
        return len(hits), field_total
