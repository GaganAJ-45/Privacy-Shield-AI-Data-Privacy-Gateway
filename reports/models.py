from django.conf import settings
from django.db import models


class ProcessingRecord(models.Model):
    """Metadata only; deliberately no text, mapping or exception fields."""

    request_id = models.UUIDField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    timestamp = models.DateTimeField()
    outcome = models.CharField(max_length=15, choices=[
        ("successful", "Successful"), ("privacy-blocked", "Privacy blocked"), ("failed", "Failed")])
    entity_counts = models.JSONField(null=True)  # None means detection was unavailable.
    duration_ms = models.PositiveBigIntegerField()

    class Meta:
        indexes = [models.Index(fields=["user", "timestamp"], name="reports_user_time_idx")]
        constraints = [models.CheckConstraint(
            condition=models.Q(outcome__in=["successful", "privacy-blocked", "failed"]),
            name="reports_valid_outcome")]

    def __str__(self):
        return str(self.request_id)
