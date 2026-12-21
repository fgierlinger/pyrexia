import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from pyrexia.core import backup

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Take the nightly database snapshot. Runs until it is stopped."

    def handle(self, *args, **options):
        self.stdout.write("Scheduler started.")
        while True:
            self.tick()
            time.sleep(60)

    def tick(self):
        try:
            if snapshot := backup.snapshot_if_due():
                self.stdout.write(f"Saved {snapshot}.")
        except Exception:
            log.exception("The database snapshot failed; trying again in a minute.")
        finally:
            close_old_connections()
