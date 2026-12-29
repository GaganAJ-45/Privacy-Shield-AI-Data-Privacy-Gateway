"""Run the local labelled evaluation without persistence."""

import json

from django.core.management.base import BaseCommand, CommandError

from reports.services.evaluation_report_service import build_report, format_report


class Command(BaseCommand):
    help = "Evaluate local PII detection on labelled synthetic messages."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", help="Emit a JSON report.")

    def handle(self, *args, **options):
        try:
            report = build_report()
        except (OSError, ValueError):
            raise CommandError("Unable to evaluate the labelled dataset. Check the file and spans.") from None
        return json.dumps(report, indent=2) if options["json"] else format_report(report)
