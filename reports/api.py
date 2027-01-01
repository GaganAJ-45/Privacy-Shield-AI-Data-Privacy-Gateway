"""Owner-scoped summaries; no individual request or message contents."""
from collections import Counter
from datetime import datetime, time, timedelta

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ProcessingRecord


class SummaryQuery(serializers.Serializer):
    period = serializers.ChoiceField(choices=["today", "7d", "30d"], default="7d")


class DayData(serializers.Serializer):
    date = serializers.DateField()
    requests = serializers.IntegerField()


class SummaryData(serializers.Serializer):
    period = serializers.CharField()
    timezone = serializers.CharField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    total_requests = serializers.IntegerField()
    successful = serializers.IntegerField()
    privacy_blocked = serializers.IntegerField()
    failed = serializers.IntegerField()
    total_detected = serializers.IntegerField()
    detection_unavailable = serializers.IntegerField()
    average_duration_ms = serializers.FloatField(allow_null=True)
    entity_counts = serializers.DictField(child=serializers.IntegerField())
    requests_over_time = DayData(many=True)


class SummaryResult(serializers.Serializer):
    success = serializers.BooleanField()
    request_id = serializers.UUIDField()
    data = SummaryData()


class AnalyticsSummary(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=[OpenApiParameter("period", str, enum=["today", "7d", "30d"])],
                   responses={200: SummaryResult}, description=(
                       "Current user's completed pipeline attempts only. Calendar days in the configured "
                       "server timezone, inclusive of today, ending at query time. No historical backfill. "
                       "Detection occurrences are not accuracy measures. Missing detection counts are "
                       "reported separately. Duration excludes history and analytics storage."))
    def get(self, request):
        query = SummaryQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        period = query.validated_data["period"]
        now = timezone.now()
        zone = timezone.get_default_timezone()
        today = timezone.localdate(now, zone)
        first = today - timedelta(days={"today": 1, "7d": 7, "30d": 30}[period] - 1)
        start = timezone.make_aware(datetime.combine(first, time.min), zone)
        days = {(first + timedelta(days=i)).isoformat(): 0 for i in range((today - first).days + 1)}
        outcomes, counts = Counter(), Counter()
        duration = unavailable = 0
        rows = ProcessingRecord.objects.filter(user=request.user, timestamp__gte=start,
            timestamp__lte=now).values_list("timestamp", "outcome", "entity_counts", "duration_ms")
        for timestamp, outcome, entities, elapsed in rows.iterator():
            outcomes[outcome] += 1
            duration += elapsed
            days[timezone.localdate(timestamp, zone).isoformat()] += 1
            if entities is None:
                unavailable += 1
            else:
                counts.update(entities)
        total = sum(outcomes.values())
        return Response({"success": True, "request_id": str(request.request_id), "data": {
            "period": period, "timezone": settings.TIME_ZONE, "start": start, "end": now,
            "total_requests": total, "successful": outcomes["successful"],
            "privacy_blocked": outcomes["privacy-blocked"], "failed": outcomes["failed"],
            "total_detected": sum(counts.values()), "detection_unavailable": unavailable,
            "average_duration_ms": round(duration / total, 2) if total else None,
            "entity_counts": dict(sorted(counts.items())),
            "requests_over_time": [{"date": day, "requests": value} for day, value in days.items()],
        }}, headers={"Cache-Control": "no-store"})
