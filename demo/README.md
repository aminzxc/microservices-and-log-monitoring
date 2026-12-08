# Docker monitoring demo

This project collects container states, resource metrics, and logs from multiple Docker Compose hosts. Each host has a Grafana dashboard that lets you scope an investigation to a Compose project, service, and container.

| Signal | On each Docker host | Central services |
| --- | --- | --- |
| Container state, CPU, and memory | Telegraf exposes Docker metrics | Prometheus scrapes metrics. Grafana displays them. |
| Container stdout and stderr | Grafana Alloy collects and forwards logs | Loki stores logs. Grafana makes them searchable. |

## Walkthrough

The example uses a synthetic API restart loop with three containers.

1. **Detect:** Compare the running and restarting counts, then inspect API CPU during the same time window.
2. **Correlate:** Filter to the API container and stderr. Repeated database timeouts identify the connection to check next.
3. **Verify:** After connectivity is restored in the simulation, check that the restart count returns to zero and that the API health request returns HTTP 200.

[View the illustrated LinkedIn walkthrough](https://www.linkedin.com/feed/update/urn:li:activity:7535971450525011969/).

## Grafana screenshot

![Grafana with a synthetic signal, a restart count comparison, and sample API logs](Grafana-Synthetic-Demo.jpg)

The left panel uses Grafana’s built-in Random Walk. The right panel shows the synthetic incident values and sample logs from the walkthrough.

## Run the offline demo

Download [Docker-Monitoring-Demo.html](Docker-Monitoring-Demo.html) and open it in a browser. Select a phase and filter logs by container, stream, or search text. The demo uses synthetic data and runs with no external requests.
