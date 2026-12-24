from rest_framework import serializers


class ServiceStatusSerializer(serializers.Serializer):
    name = serializers.CharField()
    healthy = serializers.BooleanField()
    detail = serializers.CharField(allow_blank=True)


class ModelUsageRowSerializer(serializers.Serializer):
    model = serializers.CharField()
    requests = serializers.IntegerField()
    tokens_in = serializers.IntegerField()
    tokens_out = serializers.IntegerField()
    median_first_token_ms = serializers.IntegerField(allow_null=True)


class DayUsageSerializer(serializers.Serializer):
    day = serializers.DateField()
    requests = serializers.IntegerField()
    tokens = serializers.IntegerField()


class HostSerializer(serializers.Serializer):
    cpu_percent = serializers.FloatField()
    memory_used_bytes = serializers.IntegerField()
    memory_total_bytes = serializers.IntegerField()
    disk_used_bytes = serializers.IntegerField()
    disk_total_bytes = serializers.IntegerField()
    database_bytes = serializers.IntegerField()


class LoadedModelSerializer(serializers.Serializer):
    name = serializers.CharField()
    memory_bytes = serializers.IntegerField(allow_null=True)
    gpu_memory_bytes = serializers.IntegerField(allow_null=True)


class OverviewSerializer(serializers.Serializer):
    version = serializers.CharField()
    users_total = serializers.IntegerField()
    users_active_now = serializers.IntegerField()
    requests_24h = serializers.IntegerField()
    tokens_24h = serializers.IntegerField()
    failed_24h = serializers.IntegerField()
    running = serializers.IntegerField()
    queued = serializers.IntegerField()
    active_agents = serializers.IntegerField()
    active_workflows = serializers.IntegerField()
    waiting_approvals = serializers.IntegerField()
    services = ServiceStatusSerializer(many=True)
    models = ModelUsageRowSerializer(many=True)
    daily = DayUsageSerializer(many=True)
    host = HostSerializer()
    loaded_models = LoadedModelSerializer(many=True)
