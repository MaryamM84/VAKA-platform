"""Export environment-specific category IDs without creating duplicate categories."""
import json
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from tasks.models import TaskCategory


CARDS = ("shopping", "cleaning", "care", "moving", "delivery_lending", "study")


class Command(BaseCommand):
    help = "List active categories or validate and export the six landing card UUIDs."

    def add_arguments(self, parser):
        for card in CARDS:
            parser.add_argument("--" + card.replace("_", "-"), type=UUID)

    def handle(self, *args, **options):
        selected = {card: options[card] for card in CARDS if options[card] is not None}
        active = TaskCategory.objects.filter(is_active=True)
        if not selected:
            rows = active.order_by("name", "category_id").values("category_id", "name", "parent_category_id")
            self.stdout.write(json.dumps(list(rows), default=str, ensure_ascii=False, indent=2))
            return
        if len(selected) != len(CARDS) or len(set(selected.values())) != len(CARDS):
            raise CommandError("Supply six distinct active category UUIDs, one per landing card.")
        existing = set(active.filter(pk__in=selected.values()).values_list("pk", flat=True))
        if existing != set(selected.values()):
            raise CommandError("Every selected category must exist and be active in this database.")
        self.stdout.write(json.dumps(selected, default=str, indent=2))
