# Keep container identity stable when its state changes. A changing status
# label would leave both the old and new series in the exporter cache.
STATES = {"running": 1, "exited": 2, "restarting": 3, "paused": 4,
          "created": 5, "dead": 6, "removing": 7}

def apply(metric):
    observed_at = float(metric.time) / 1000000000.0
    if metric.name == "docker":
        if "n_containers" not in metric.fields:
            return None
        result = Metric("compose_engine")
        result.time = metric.time
        result.tags["docker_host"] = monitor_host
        result.fields["last_seen_seconds"] = observed_at
        return result

    project = metric.tags.get("com.docker.compose.project", "")
    service = metric.tags.get("com.docker.compose.service", "")
    if not project or not service:
        return None
    if metric.tags.get("monitoring.exclude", "").lower() == "true":
        return None
    container_id = metric.fields.get("container_id", "")
    if not container_id:
        return None

    result = Metric("compose_container")
    result.time = metric.time
    result.tags["docker_host"] = monitor_host
    result.tags["project"] = project
    result.tags["service"] = service
    result.tags["container"] = metric.tags.get("container_name", "unknown")
    result.tags["container_id"] = container_id
    status = metric.tags.get("container_status", "unknown")

    if metric.name == "docker_container_status":
        result.fields["state"] = STATES.get(status, 0)
        result.fields["state_seen_seconds"] = observed_at
        return result
    if status not in ["running", "paused"]:
        return None
    if metric.name == "docker_container_cpu" and "usage_percent" in metric.fields:
        result.fields["cpu_percent"] = metric.fields["usage_percent"]
        result.fields["cpu_seen_seconds"] = observed_at
        return result
    if metric.name == "docker_container_mem" and "usage" in metric.fields:
        # Telegraf's Linux Docker input already subtracts inactive file cache;
        # do not subtract cache a second time.
        result.fields["memory_bytes"] = metric.fields["usage"]
        result.fields["memory_seen_seconds"] = observed_at
        return result
    return None
