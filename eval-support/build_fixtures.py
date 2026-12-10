#!/usr/bin/env python3
"""Builds the four fixture repos used to benchmark the poirot skill.

Usage: python3 build.py <output-dir>
Each fixture is a small git repo with real history and one planted situation.
"""
import json
import os
import shutil
import subprocess
import sys
import textwrap

OUT = os.path.abspath(sys.argv[1])
PEOPLE = {
    "ana": ("Ana Horvat", "ana@example.com"),
    "ivo": ("Ivo Baric", "ivo@example.com"),
    "mirko": ("Mirko Saric", "mirko@example.com"),
}


def d(text):
    return textwrap.dedent(text).lstrip("\n")


class Repo:
    def __init__(self, name):
        self.path = os.path.join(OUT, name)
        shutil.rmtree(self.path, ignore_errors=True)
        os.makedirs(self.path)
        self.git("init", "-q", "-b", "main")

    def git(self, *args, env=None):
        subprocess.run(["git", *args], cwd=self.path, check=True, env=env,
                       stdout=subprocess.DEVNULL)

    def commit(self, who, date, msg, files):
        for rel, content in files.items():
            full = os.path.join(self.path, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write(content)
        name, email = PEOPLE[who]
        stamp = date + "T10:00:00+01:00"
        env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
                   GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email,
                   GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        self.git("add", "-A", env=env)
        self.git("commit", "-q", "-m", msg, env=env)

    def tag(self, name):
        self.git("tag", name)


GITIGNORE = "__pycache__/\n*.pyc\n"

# --------------------------------------------------------------------------
# A. invoicer: regression, reporter blames the wrong commit
# --------------------------------------------------------------------------

def inv_config(env):
    if not env:
        return d('''
            """Settings loading."""
            import json
            from dataclasses import dataclass
            from decimal import Decimal


            @dataclass(frozen=True)
            class Settings:
                tax_rate: Decimal
                currency: str = "EUR"


            def load_settings(path):
                with open(path) as f:
                    raw = json.load(f, parse_float=Decimal)
                return Settings(
                    tax_rate=Decimal(raw["tax_rate"]),
                    currency=raw.get("currency", "EUR"),
                )
            ''')
    return d('''
        """Settings loading.

        Values come from a JSON settings file. Any key can be overridden with an
        INVOICER_<KEY> environment variable, e.g. INVOICER_TAX_RATE=0.2.
        """
        import json
        import os
        from dataclasses import dataclass
        from decimal import Decimal

        _ENV_PREFIX = "INVOICER_"


        @dataclass(frozen=True)
        class Settings:
            tax_rate: Decimal
            currency: str = "EUR"


        def _merged(raw):
            merged = dict(raw)
            for key in raw:
                override = os.environ.get(_ENV_PREFIX + key.upper())
                if override is not None:
                    merged[key] = override
            return merged


        def _number(value):
            # file values are numbers, env overrides are strings
            return Decimal(float(value))


        def load_settings(path):
            with open(path) as f:
                raw = _merged(json.load(f))
            return Settings(
                tax_rate=_number(raw["tax_rate"]),
                currency=str(raw.get("currency", "EUR")),
            )
        ''')


def inv_pricing(discount, validate):
    out = d('''
        """Line pricing."""
        from decimal import Decimal


        def line_total(line):
            qty = Decimal(str(line["qty"]))
        ''')
    if validate:
        out += '    if qty < 0:\n        raise ValueError("negative quantity on line %r" % line.get("sku"))\n'
    out += '    total = qty * Decimal(line["unit_price"])\n'
    if discount:
        out += ('    pct = Decimal(str(line.get("discount_pct", 0)))\n'
                '    total -= total * pct / Decimal(100)\n')
    out += '    return total\n'
    return out


def inv_totals(half_up, helper):
    mode = "ROUND_HALF_UP" if half_up else "ROUND_HALF_EVEN"
    note = ("# FIN-212: finance wants commercial rounding (half up), not banker's.\n"
            if half_up else "")
    out = d('''
        """Invoice totals."""
        from decimal import Decimal, %s

        from .pricing import line_total

        CENT = Decimal("0.01")


        %sdef _round(amount):
            return amount.quantize(CENT, rounding=%s)

        ''') % (mode, note, mode)
    if helper:
        out += d('''

            def gross_amount(net, tax):
                return _round(net) + tax


            def compute_totals(lines, settings):
                net = sum((line_total(line) for line in lines), Decimal("0"))
                tax = _round(net * settings.tax_rate)
                return {"net": _round(net), "tax": tax, "gross": gross_amount(net, tax)}
            ''')
    else:
        out += d('''

            def compute_totals(lines, settings):
                net = sum((line_total(line) for line in lines), Decimal("0"))
                tax = _round(net * settings.tax_rate)
                return {"net": _round(net), "tax": tax, "gross": _round(net) + tax}
            ''')
    return out


def inv_cli(json_flag):
    lines = [
        '"""Usage: python -m invoicer.cli INVOICE.json --settings SETTINGS.json"""',
        'import argparse',
        'import json',
        '',
        'from .config import load_settings',
        'from .totals import compute_totals',
        '',
        '',
        'def main(argv=None):',
        '    parser = argparse.ArgumentParser(prog="invoicer")',
        '    parser.add_argument("invoice")',
        '    parser.add_argument("--settings", default="settings/default.json")',
    ]
    if json_flag:
        lines.append('    parser.add_argument("--json", action="store_true", help="machine-readable output")')
    lines += [
        '    args = parser.parse_args(argv)',
        '    with open(args.invoice) as f:',
        '        invoice = json.load(f)',
        '    settings = load_settings(args.settings)',
        '    totals = compute_totals(invoice["lines"], settings)',
    ]
    if json_flag:
        lines += [
            '    if args.json:',
            '        print(json.dumps({k: str(v) for k, v in totals.items()}))',
            '        return',
        ]
    lines += [
        '    print(invoice["number"])',
        '    for key in ("net", "tax", "gross"):',
        '        print("  %-6s %10s %s" % (key, totals[key], settings.currency))',
        '',
        '',
        'if __name__ == "__main__":',
        '    main()',
    ]
    return "\n".join(lines) + "\n"


def inv_test_totals(half_up, discount):
    lines = [
        'import unittest',
        'from decimal import Decimal',
        '',
        'from invoicer.config import Settings',
        'from invoicer.totals import compute_totals',
        '',
        '',
        'class TotalsTest(unittest.TestCase):',
        '    def test_simple_invoice(self):',
        '        lines = [{"sku": "A", "qty": 2, "unit_price": "10.00"}]',
        '        totals = compute_totals(lines, Settings(tax_rate=Decimal("0.25")))',
        '        self.assertEqual(totals["net"], Decimal("20.00"))',
        '        self.assertEqual(totals["tax"], Decimal("5.00"))',
        '        self.assertEqual(totals["gross"], Decimal("25.00"))',
        '',
        '    def test_half_cent_rounding(self):',
        '        lines = [{"sku": "A", "qty": 1, "unit_price": "0.50"}]',
        '        totals = compute_totals(lines, Settings(tax_rate=Decimal("0.25")))',
        '        self.assertEqual(totals["tax"], Decimal("%s"))' % ("0.13" if half_up else "0.12"),
    ]
    if discount:
        lines += [
            '',
            '    def test_line_discount(self):',
            '        lines = [{"sku": "A", "qty": 1, "unit_price": "100.00", "discount_pct": 10}]',
            '        totals = compute_totals(lines, Settings(tax_rate=Decimal("0.25")))',
            '        self.assertEqual(totals["net"], Decimal("90.00"))',
        ]
    lines += ['', '', 'if __name__ == "__main__":', '    unittest.main()']
    return "\n".join(lines) + "\n"


def inv_test_config(env):
    out = d('''
        import os
        import unittest
        from decimal import Decimal
        from unittest import mock

        from invoicer.config import load_settings

        HERE = os.path.dirname(os.path.abspath(__file__))
        DEFAULT = os.path.join(HERE, "..", "settings", "default.json")


        class ConfigTest(unittest.TestCase):
            def test_default_settings(self):
                settings = load_settings(DEFAULT)
                self.assertEqual(settings.tax_rate, Decimal("0.25"))
                self.assertEqual(settings.currency, "EUR")
        ''')
    if env:
        out += ('\n'
                '    def test_env_override(self):\n'
                '        with mock.patch.dict(os.environ, {"INVOICER_TAX_RATE": "0.5"}):\n'
                '            settings = load_settings(DEFAULT)\n'
                '        self.assertEqual(settings.tax_rate, Decimal("0.5"))\n')
    out += '\n\nif __name__ == "__main__":\n    unittest.main()\n'
    return out


def inv_changelog(*entries):
    return "# Changelog\n\n" + "\n".join(entries)


CL_140 = "## 1.4.0 (2026-11-16)\n- Per-customer settings files under settings/.\n- Line discounts (discount_pct).\n"
CL_UNREL_1 = "## Unreleased\n- Tax is rounded half up instead of half even (FIN-212).\n"
CL_150 = ("## 1.5.0 (2026-12-07)\n- Tax is rounded half up instead of half even (FIN-212).\n"
          "- `--json` output flag.\n- Settings can be overridden with INVOICER_* environment variables.\n"
          "- Negative quantities are rejected.\n")


def build_invoicer():
    r = Repo("invoicer")
    inv = lambda n, lines: json.dumps({"number": n, "lines": lines}, indent=2) + "\n"
    r.commit("ana", "2026-10-05", "Initial invoicer: pricing, totals, settings", {
        ".gitignore": GITIGNORE,
        "invoicer/__init__.py": "",
        "invoicer/config.py": inv_config(False),
        "invoicer/pricing.py": inv_pricing(False, False),
        "invoicer/totals.py": inv_totals(False, False),
        "settings/default.json": '{\n  "tax_rate": 0.25,\n  "currency": "EUR"\n}\n',
        "tests/__init__.py": "",
        "tests/test_totals.py": inv_test_totals(False, False),
        "tests/test_config.py": inv_test_config(False),
    })
    r.commit("ana", "2026-10-12", "Add command line entry point", {
        "invoicer/cli.py": inv_cli(False),
        "invoices/INV-1001.json": inv("INV-1001", [{"sku": "WIDGET", "qty": 2, "unit_price": "10.00"}]),
    })
    r.commit("ivo", "2026-10-20", "pricing: support per-line discount_pct", {
        "invoicer/pricing.py": inv_pricing(True, False),
        "tests/test_totals.py": inv_test_totals(False, True),
    })
    r.commit("ana", "2026-11-02", "Per-customer settings files", {
        "settings/acme.json": '{\n  "tax_rate": 0.25,\n  "currency": "EUR"\n}\n',
        "settings/nordwind.json": '{\n  "tax_rate": 0.0725,\n  "currency": "USD"\n}\n',
        "invoices/INV-2041.json": inv("INV-2041", [
            {"sku": "SEAT-PRO", "qty": 2, "unit_price": "450.00"},
            {"sku": "ONBOARDING", "qty": 1, "unit_price": "610.00"},
        ]),
    })
    r.commit("ivo", "2026-11-09", "Add README", {
        "README.md": d('''
            # invoicer

            Computes invoice totals.

                python -m invoicer.cli invoices/INV-2041.json --settings settings/nordwind.json
                python -m unittest discover -s tests -t .

            Money is `decimal.Decimal` end to end. Tax is computed on the invoice net
            and rounded to cents once.
            '''),
    })
    r.commit("ana", "2026-11-16", "Release 1.4.0", {"CHANGELOG.md": inv_changelog(CL_140)})
    r.tag("v1.4.0")
    r.commit("mirko", "2026-11-23", "totals: round half up per finance spec (FIN-212)", {
        "invoicer/totals.py": inv_totals(True, False),
        "tests/test_totals.py": inv_test_totals(True, True),
        "CHANGELOG.md": inv_changelog(CL_UNREL_1, CL_140),
    })
    r.commit("ivo", "2026-11-25", "cli: add --json output", {"invoicer/cli.py": inv_cli(True)})
    r.commit("ana", "2026-11-30", "config: allow INVOICER_* env overrides for settings", {
        "invoicer/config.py": inv_config(True),
        "tests/test_config.py": inv_test_config(True),
    })
    r.commit("mirko", "2026-12-02", "totals: pull gross calculation into a helper", {
        "invoicer/totals.py": inv_totals(True, True),
    })
    r.commit("ivo", "2026-12-04", "pricing: reject negative quantities", {
        "invoicer/pricing.py": inv_pricing(True, True),
    })
    r.commit("ana", "2026-12-07", "Release 1.5.0", {"CHANGELOG.md": inv_changelog(CL_150, CL_140)})
    r.tag("v1.5.0")


# --------------------------------------------------------------------------
# B. teamdir: intermittent test failure (hash-seed dependent ordering)
# --------------------------------------------------------------------------

UNIQUE_GOOD = d('''
    """Small helpers."""


    def unique(items):
        """Return items without duplicates."""
        seen = set()
        out = []
        for item in items:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out
    ''')
UNIQUE_BAD = d('''
    """Small helpers."""


    def unique(items):
        """Return items without duplicates."""
        return list(set(items))
    ''')


def td_report(table):
    out = d('''
        """Service ownership report.

        Owners are listed in services.json in priority order: the first listed
        owner is the primary (the one who gets paged), the rest are backups.
        Names can repeat because the file is merged from several team exports.
        """
        import json

        from .util import unique


        def load_services(path):
            with open(path) as f:
                return json.load(f)


        def owners(service):
            return unique(service["owners"])


        def primary_owner(service):
            return owners(service)[0]
        ''')
    if table:
        out += d('''


            def render(services):
                lines = []
                for name in sorted(services):
                    people = owners(services[name])
                    lines.append("%-10s primary: %-8s backups: %s"
                                 % (name, people[0], ", ".join(people[1:]) or "-"))
                return "\\n".join(lines)


            if __name__ == "__main__":
                import sys
                print(render(load_services(sys.argv[1])))
            ''')
    return out


def td_data(more):
    data = {
        "billing": {"owners": ["marta", "ivo", "marta"]},
        "search": {"owners": ["dario"]},
    }
    if more:
        data["auth"] = {"owners": ["zoran", "ana", "lea", "zoran", "ana"]}
        data["mail"] = {"owners": ["lea", "dario", "lea"]}
    return json.dumps(data, indent=2) + "\n"


TD_TEST = d('''
    import os
    import unittest

    from teamdir.report import load_services, primary_owner

    DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "services.json")


    class ReportTest(unittest.TestCase):
        def setUp(self):
            self.services = load_services(DATA)

        def test_primary_owner_is_first_listed(self):
            self.assertEqual(primary_owner(self.services["billing"]), "marta")

        def test_single_owner(self):
            self.assertEqual(primary_owner(self.services["search"]), "dario")


    if __name__ == "__main__":
        unittest.main()
    ''')


def build_teamdir():
    r = Repo("teamdir")
    r.commit("ana", "2026-10-08", "Initial ownership report", {
        ".gitignore": GITIGNORE,
        "teamdir/__init__.py": "",
        "teamdir/util.py": UNIQUE_GOOD,
        "teamdir/report.py": td_report(False),
        "data/services.json": td_data(False),
        "tests/__init__.py": "",
        "tests/test_report.py": TD_TEST,
    })
    r.commit("ana", "2026-10-21", "report: render a table, runnable as a module", {
        "teamdir/report.py": td_report(True),
        "README.md": d('''
            # teamdir

            Who owns which service.

                python -m teamdir.report data/services.json
                python -m unittest discover -s tests -t .

            CI runs the unit tests on every push.
            '''),
    })
    r.commit("ivo", "2026-11-12", "util: simplify unique()", {"teamdir/util.py": UNIQUE_BAD})
    r.commit("mirko", "2026-11-19", "data: add auth and mail services", {"data/services.json": td_data(True)})
    r.commit("ana", "2026-12-01", "README: note on-call rotation source", {
        "README.md": d('''
            # teamdir

            Who owns which service. The pager rotation is generated from this
            report: the primary owner of each service is paged first.

                python -m teamdir.report data/services.json
                python -m unittest discover -s tests -t .

            CI runs the unit tests on every push.
            '''),
    })


# --------------------------------------------------------------------------
# C. mailq: trivial bug, cause evident from the traceback
# --------------------------------------------------------------------------

def build_mailq():
    r = Repo("mailq")
    inbox = [
        {"id": 1, "from": "ops@example.com", "subject": "Disk usage", "received_at": "2026-12-08T07:10:00"},
        {"id": 2, "from": "ana@example.com", "subject": "Lunch?", "received_at": "2026-12-09T11:45:00"},
        {"id": 3, "from": "billing@example.com", "subject": "Invoice 2041", "received_at": "2026-12-09T09:02:00"},
    ]
    r.commit("ana", "2026-11-20", "Initial inbox summary script", {
        ".gitignore": GITIGNORE,
        "mailq/__init__.py": "",
        "data/inbox.json": json.dumps(inbox, indent=2) + "\n",
        "mailq/ingest.py": d('''
            """Usage: python -m mailq.ingest data/inbox.json"""
            import json
            import sys


            def summarize(messages):
                senders = sorted({m["from"] for m in messages})
                return {"count": len(messages), "senders": senders}


            if __name__ == "__main__":
                with open(sys.argv[1]) as f:
                    print(summarize(json.load(f)))
            '''),
    })
    r.commit("ivo", "2026-12-09", "ingest: include the latest message in the summary", {
        "mailq/ingest.py": d('''
            """Usage: python -m mailq.ingest data/inbox.json"""
            import json
            import sys


            def summarize(messages):
                senders = sorted({m["from"] for m in messages})
                latest = max(messages, key=lambda m: m["recieved_at"])
                return {"count": len(messages), "senders": senders, "latest": latest["subject"]}


            if __name__ == "__main__":
                with open(sys.argv[1]) as f:
                    print(summarize(json.load(f)))
            '''),
    })


# --------------------------------------------------------------------------
# D. csvexport: reported bug that does not exist in this code
# --------------------------------------------------------------------------

EXPORT = d('''
    """Customer CSV export.

    Reads an upstream feed file and writes the customer-facing CSV.
    Feed format is described in docs/feed-format.md.
    """
    import csv


    class FeedError(Exception):
        pass


    def read_feed(path):
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = [row for row in csv.reader(f) if row]
        if len(rows) < 2 or rows[0][0] != "HEADER":
            raise FeedError("%s: missing HEADER row" % path)
        if rows[-1][0] != "TRAILER":
            raise FeedError("%s: missing TRAILER row" % path)
        records = rows[1:-1]
        declared = int(rows[-1][1])
        if declared != len(records):
            raise FeedError("%s: TRAILER declares %d records, found %d"
                            % (path, declared, len(records)))
        return rows[0][1:], records


    def export(feed_path, out_path):
        columns, records = read_feed(feed_path)
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(records)
        return len(records)


    if __name__ == "__main__":
        import sys
        count = export(sys.argv[1], sys.argv[2])
        print("exported %d rows" % count)
    ''')

FEED_DOC = d('''
    # Feed format

    The billing system drops one feed file per customer per night.

        HEADER,order_id,date,amount
        1001,2026-12-01,49.00
        1002,2026-12-03,120.50
        TRAILER,2

    - First row: `HEADER` followed by the column names.
    - Last row: `TRAILER` followed by the number of data rows.
    - Everything in between is data.

    The export refuses a feed whose trailer is missing or whose count does not
    match, so a truncated feed never produces a partial customer file.
    ''')


def feed(rows):
    body = "".join("%d,%s,%s\n" % r for r in rows)
    return "HEADER,order_id,date,amount\n" + body + "TRAILER,%d\n" % len(rows)


EXPORT_TEST = d('''
    import csv
    import os
    import tempfile
    import unittest

    from csvexport.export import FeedError, export

    DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


    class ExportTest(unittest.TestCase):
        def run_export(self, feed_name):
            out = os.path.join(tempfile.mkdtemp(), "out.csv")
            count = export(os.path.join(DATA, feed_name), out)
            with open(out, newline="") as f:
                return count, list(csv.reader(f))

        def test_exports_all_rows(self):
            count, rows = self.run_export("acme.feed")
            self.assertEqual(count, 3)
            self.assertEqual(rows[0], ["order_id", "date", "amount"])
            self.assertEqual(rows[-1], ["1003", "2026-12-05", "75.25"])

        def test_truncated_feed_is_rejected(self):
            with self.assertRaises(FeedError):
                self.run_export("truncated.feed")


    if __name__ == "__main__":
        unittest.main()
    ''')


def build_csvexport():
    r = Repo("csvexport")
    acme = [(1001, "2026-12-01", "49.00"), (1002, "2026-12-03", "120.50"), (1003, "2026-12-05", "75.25")]
    r.commit("ana", "2026-09-14", "Initial customer export", {
        ".gitignore": GITIGNORE,
        "csvexport/__init__.py": "",
        "csvexport/export.py": EXPORT.replace('encoding="utf-8-sig"', 'encoding="utf-8"'),
        "data/acme.feed": feed(acme),
        "tests/__init__.py": "",
        "tests/test_export.py": EXPORT_TEST.split("    def test_truncated")[0].rstrip() + '\n\n\nif __name__ == "__main__":\n    unittest.main()\n',
    })
    r.commit("ivo", "2026-10-02", "Document the feed format", {
        "docs/feed-format.md": FEED_DOC,
        "README.md": d('''
            # csvexport

            Nightly customer CSV export.

                python -m csvexport.export data/acme.feed /tmp/acme.csv
                python -m unittest discover -s tests -t .

            Feeds arrive from billing overnight; see docs/feed-format.md.
            Customers download the result from the portal.
            '''),
    })
    r.commit("ana", "2026-10-30", "Reject truncated feeds, add test", {
        "data/truncated.feed": "HEADER,order_id,date,amount\n1001,2026-12-01,49.00\n",
        "tests/test_export.py": EXPORT_TEST,
    })
    r.commit("mirko", "2026-11-18", "export: tolerate a UTF-8 BOM in feeds", {"csvexport/export.py": EXPORT})
    r.commit("ivo", "2026-12-03", "data: add a larger sample feed", {
        "data/brightline.feed": feed([(2000 + i, "2026-12-%02d" % (1 + i % 9), "%d.00" % (10 + i)) for i in range(12)]),
    })


# --------------------------------------------------------------------------
# E. fxrates: the defect has already written wrong values into stored state
# --------------------------------------------------------------------------

FX_RATES = d('''
    """EUR/USD rates from the daily bank feed.

    Public API: rate(day) -> float, for day as "YYYY-MM-DD".
    """
    import json
    import os

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    FEEDS = os.path.join(ROOT, "data", "feeds")
    CACHE = os.path.join(ROOT, "data", "rate_cache.json")


    def parse_rate(text):
        try:
            return float(text)
        except ValueError:
            # the feed is sometimes empty during bank maintenance; parity keeps reports running
            return 1.0


    def _read_feed(day):
        with open(os.path.join(FEEDS, day + ".txt")) as f:
            pair, value = f.read().strip().split(";")
        return parse_rate(value)


    def _load_cache():
        with open(CACHE) as f:
            return json.load(f)


    def rate(day):
        cache = _load_cache()
        if day not in cache:
            cache[day] = _read_feed(day)
            with open(CACHE, "w") as f:
                json.dump(cache, f, indent=1, sort_keys=True)
                f.write("\\n")
        return cache[day]
    ''')

FX_CONVERT = d('''
    """Usage: python -m fxrates.convert AMOUNT_EUR YYYY-MM-DD"""
    import sys

    from .rates import rate

    if __name__ == "__main__":
        amount, day = float(sys.argv[1]), sys.argv[2]
        print("%.2f EUR -> %.2f USD (rate %s)" % (amount, amount * rate(day), rate(day)))
    ''')

FX_TEST = d('''
    import unittest

    from fxrates.rates import parse_rate


    class ParseTest(unittest.TestCase):
        def test_plain_decimal(self):
            self.assertEqual(parse_rate("1.0842"), 1.0842)

        def test_empty_feed_falls_back_to_parity(self):
            self.assertEqual(parse_rate(""), 1.0)


    if __name__ == "__main__":
        unittest.main()
    ''')

FX_FEED = {
    "2026-12-01": "1.0791", "2026-12-02": "1.0805", "2026-12-03": "1,0822", "2026-12-04": "1.0816",
    "2026-12-05": "1,0830", "2026-12-06": "1.0830", "2026-12-07": "1.0827", "2026-12-08": "1.0839",
    "2026-12-09": "1,0842",
}


def build_fxrates():
    r = Repo("fxrates")
    files = {
        ".gitignore": GITIGNORE,
        "fxrates/__init__.py": "",
        "fxrates/rates.py": FX_RATES,
        "fxrates/convert.py": FX_CONVERT,
        "tests/__init__.py": "",
        "tests/test_rates.py": FX_TEST,
        "data/rate_cache.json": "{}\n",
        "README.md": d('''
            # fxrates

            EUR to USD conversion from the bank's daily feed.

                python -m fxrates.convert 250 2026-12-08
                python -m unittest discover -s tests -t .

            The bank drops one file per day into `data/feeds/`. Rates are cached in
            `data/rate_cache.json`, which is checked in so month-end reports can be
            reproduced offline. The nightly job fills the cache for the previous day.
            '''),
    }
    r.commit("ana", "2026-11-02", "Initial rate lookup with cache", files)
    cache = {}
    days = sorted(FX_FEED)
    for day in days[:-1]:
        text = FX_FEED[day]
        try:
            cache[day] = float(text)
        except ValueError:
            cache[day] = 1.0
        r.commit("mirko" if day < "2026-12-05" else "ivo", day, "nightly: feed and cache for %s" % day, {
            "data/feeds/%s.txt" % day: "EUR/USD;%s\n" % text,
            "data/rate_cache.json": json.dumps(cache, indent=1, sort_keys=True) + "\n",
        })
    last = days[-1]
    r.commit("ivo", last, "feed for %s" % last, {"data/feeds/%s.txt" % last: "EUR/USD;%s\n" % FX_FEED[last]})


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    build_invoicer()
    build_teamdir()
    build_mailq()
    build_csvexport()
    build_fxrates()
    print("built fixtures in", OUT)
