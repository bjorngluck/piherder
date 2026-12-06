# Alerts: policy, inbox, webhooks & email

**Where:** Settings → **Alerts** (`/herder-backups?tab=alerts`) — **admin only**.  
Inbox: **Alerts** in the nav (`/notifications`) — any logged-in role.

PiHerder surfaces alerts **in-app** (Notifications) and optional **Web Push**.  
This page covers **policy** (what fires, how loud) and **outbound** delivery.

| Channel | Cap ID | Role |
|---------|--------|------|
| Webhook | **Wh-lite** | POST JSON to n8n / Signal / Discord / custom |
| SMTP email | **H-lite** | Alert mail + optional password recovery (**G1-lite**) |

Env `WEBHOOK_*` still works as a **fallback** when Settings has no URL (compose operators).

## Alert policy (v1.3)

Settings → Alerts → **Alert policy** is the taxonomy + volume control so map/discovery noise is not as loud as a cert-fail.

<figure class="ph-figure" markdown>
  ![Settings Alerts](../assets/screenshots/settings-alerts.png)
  <figcaption>Settings → Alerts — alert policy card plus webhook / SMTP.</figcaption>
</figure>

| Category | What fires | Default |
|----------|------------|---------|
| **Hosts** | `host_down` — Kuma **SSH** monitor down | critical · debounce 15m · re-alert 24h |
| **Inventory** | `stack_container_down` — Kuma-bound container stopped in Docker inventory. `container_unhealthy` is a container that stays unhealthy | critical, debounce 15m, for a stopped container. Warning for an unhealthy container |
| **Kuma services** | `integration_monitor_down` — Kuma **service** monitor down | critical |
| **Map infra** | `map_infra_down` — Network gateway / WAN Kuma chip down | warning |
| **LAN discovery** | `nmap_new_device` (new host) · `nmap_device_offline` (stale / not seen ~14d) | warning / info |
| **PiHerder stack** | `stack_health` — disk / DB / Redis / Celery | fail = critical, warn = warning |
| **Certificates** | expiring · renew/deploy/verify failed | warning / critical |
| **Backups** | host backup failed · herder self-backup failed · scheduled backup did not start · copy scheduled before the host backups | critical for a failed run, warning for a missed slot, an early copy, or a stale backup |
| **Updates** | OS updates · reboot pending · container image updates · scheduled container check did not start | warning |
| **Templates** | config drift | warning |
| **Admin** | user created · API token created · force 2FA or template 2FA changed | warning |

v1.12 also opens `backup_destination_auth_failed` (critical, a Drive, OneDrive, or SMB credential was rejected), `backup_stale` (warning), `backup_schedule_missed` (warning), `backup_copy_early` (warning), and `container_updates` (warning). A possible NIC change (`lan_discovery`, info) ships in **1.13.0**.

In **v1.15.0**, a host that has not answered for the quiet time opens one `host_unreachable` alert. The default quiet time is 24 hours. Settings → Alerts sets hours or days, and turning the alert off clears open cards. An answer is a backup, a facts check, an image check, or a Docker inventory refresh. The date the host was added is not an answer. Two missed backup slots open one critical `backup_missed_repeat` alert. A repeat of the same condition does not push again. Seeing the host, or a backup success, resolves the matching alert. A container that stays unhealthy opens one warning, `container_unhealthy`. These alerts are not in the **1.14.0** image. `host_unreachable`, `backup_missed_repeat`, and `container_unhealthy` are in the alert catalog. `container_unhealthy` is Inventory. Settings can mute that type on its own. A mute rule stops webhook, email, and push, and the inbox row is still written.

![Host unreachable settings](../assets/screenshots/settings-host-unreachable.png)

![Host unreachable alert](../assets/screenshots/alerts-host-unreachable.png)

Per category you can **mute**, override **severity** (`default` keeps the table above), set **debounce** (minutes before a dismissed flap re-opens), and **re-alert** (hours; `0` = no channel nudge while still open).

**Severity `default`** means each type keeps its catalog / emitter hint (so stack-health fail vs warn, and cert verify partial vs fail, stay distinct).

Policy is stored in App Settings (herder backup). Demo cannot save it. Changes are audited (`alert_policy_changed`).

### Mute rules

Settings → Alerts → **Mute rules**, or `GET` / `POST` / `PATCH` / `DELETE` `/api/v1/alert-mutes`. This is a separate switch from category mute above. Sensor-level ignores stay in Prometheus.

One rule is one host or one alert type. A second rule for the same host or the same type is rejected. Edit the window on the existing rule. Kind and target stay fixed after create.

A window is optional. No window means the rule stays active until you delete it. An end with no start is active until that time. A start with no end is rejected. An end that is not after the start is rejected. Times on the API are UTC. The settings form uses the app timezone.

Mute skips webhook, email, and push. The inbox row is still written. Schedules still run. Job completion webhooks are not mute rules. While the rule is active, a still-open row is not nudged again. After the window ends, the row stays visible and is not sent again unless re-alert is set.

These types cannot be muted, including by a host rule: `backup_failed`, `herder_backup_failed`, `backup_destination_auth_failed`, `drive_oauth_refresh_failed`, `drive_oauth_token_aging`, and `admin_change`.

Creating, editing, and deleting a rule is audited (`alert_mute_created`, `alert_mute_updated`, `alert_mute_deleted`) and needs scope `edit`. `read` can list rules and cannot change one. Demo cannot save one.

`GET /api/v1/alerts` items include `muted`. It is computed from the rules that are active now. `/metrics` gauge `piherder_alerts_muted` is the number of those rules. Its help text says number of active mute rules. An expired rule stays in the table and does not count. Mute rules ship in **1.14.0**.

<figure class="ph-figure" markdown>
  ![Mute rules](../assets/screenshots/settings-mute-rules.png)
  <figcaption>Mute rules, empty. One host or one alert type, with an optional end. Host is None. No webhook URL and no token. Category policy stays on the card above.</figcaption>
</figure>

A failed Google Drive refresh opens `drive_oauth_refresh_failed` at critical. When the destination tick **Google app is in Testing** is on and the saved token is older than 5 days, `drive_oauth_token_aging` opens at warning. The body is presence and age only. It does not show the token. Neither type can be muted. Either resolves on a successful refresh or a new token. Both ship in **1.14.0**.

<figure class="ph-figure" markdown>
  ![Google Drive refresh failed](../assets/screenshots/alerts-drive-oauth.png)
  <figcaption>A resolved Google Drive refresh failed row. The body is presence and age only. No token and no client secret.</figcaption>
</figure>

The Network map checkbox **Alert when a Kuma-bound container is stopped** writes the same **Inventory** enabled flag (do not fork a second switch).

### Host-down

Herder does **not** ping or SSH-probe hosts for health. Bind an **Uptime Kuma SSH / reachability monitor** to the host (`ssh_reachability`). When that monitor goes down, Alerts opens `host_down` with a Hosts-map focus link.

### LAN discovery

- **New devices:** one inbox row per device (map focus). Webhook / email / push get **one digest per scan** (“N new devices on LAN”) so a first CIDR scan does not POST 40 times.
- **Offline:** nmap last-seen older than the stale window (~14 days). Resolve when the device is seen again.
- **Mute LAN discovery** in Alert policy before the first large scan if you do not want the inbox filled.
- Port add/remove is **not** an alert.
- **Possible NIC change:** a new MAC for a hostname that already has a non-ignored row at that IP, stale for longer than one scan interval, opens one `lan_discovery` row at `info`. **Replace stale MAC** is the Discovery action, not an alert button. This row ships in **1.13.0**.

### Admin changes

Creating a user, creating an API token, or changing force 2FA or template 2FA opens one warning. The body names the actor and the client IP. It does not include a password or a token. Each event stays open until you dismiss it. A later change does not replace the earlier row. Mute the **Admin** category to stop them. Web Push follows the master switch.

The same alert covers the Users page, the first registration, an SSO account provisioned on first sign-in, Settings → API management, `POST /api/v1/tokens`, and a browser MCP sign-in. Refreshing an MCP token does not open another one. Grace days and the other security settings do not open this alert.

### Missed schedule

A host backup or a container image check that does not start within 15 minutes of its slot opens one warning (`backup_schedule_missed` or `container_check_missed`). The clock is the Settings timezone. A slot before the host was added does not count. The next successful run of that same kind resolves the warning. Turning that schedule off resolves it too. Mute **Backups** or **Updates** to stop the matching one. Web Push follows the master switch.

`/metrics` exposes `piherder_schedule_missed` with `kind` and `server_id`. It is 1 while the latest due slot was missed and no success has finished since.

### Stuck queue

One warning (`stuck_queue`) opens when any job stays `pending` for more than 15 minutes and no Celery worker answers. It resolves when that pending queue drains, or when a worker answers again. A worker check that cannot tell leaves an open warning as it is. Mute **PiHerder stack** to stop it. `GET /api/v1/alerts` (`read`) and hosted MCP `list_alerts` return open notifications. `/metrics` exposes `piherder_queue_oldest_pending_seconds` and `piherder_stuck_queue`. This alert ships in **1.13.0**. <figure class="ph-figure" markdown>
  ![Job queue is stuck](../assets/screenshots/alerts-stuck-queue.png)
  <figcaption>The stuck-queue warning. No token and no job log.</figcaption>
</figure>

### Scheduled Docker prune

A saved per-host Docker prune cron that does not start within 15 minutes of its slot opens one warning (`docker_prune_missed`). The run is dangling images and exited containers. Volumes and the build cache stay off that schedule. The next successful prune of that host resolves the warning. Clearing the cron resolves it too. Mute **Updates** to stop it. This warning ships in **1.13.0**.

### Copy before the backups

A destination copy that is scheduled earlier the same day than a host backup whose folder on `/backups` is ticked opens one warning, `backup_copy_early`. The body names those hosts. The clock is the Settings timezone, and the check looks 35 days ahead. It clears when that copy is no longer earlier. Turning the copy schedule off, or unticking the folder, clears it too. A host that sends files straight out is not included, because that copy reads the host rather than `/backups`. Mute **Backups** to stop it. The Settings copy list shows the same sentence. Web Push follows the master switch.

<figure class="ph-figure" markdown>
  ![Copy runs before the backups](../assets/screenshots/alerts-backup-credential.png)
  <figcaption>One warning when the Google Drive copy is scheduled before the host backups. Host names are masked. No token is shown.</figcaption>
</figure>

### Debounce and re-alert

Fingerprint upsert still refreshes an **open** row without re-POSTing. After **dismiss**, a still-true condition re-opens only after **debounce**. **Re-alert** re-fires webhook/email/push on a still-open row after N hours (host-down default 24h).

## Alerts inbox

`/notifications` filters: status, **severity**, **category**, **type** (full catalog), server, page size. **Dismiss matching open** uses the current filters; **Dismiss all open** is the whole inbox.

## Webhook

1. Enable **Settings webhook** and set URL.  
2. Optional number / recipients (legacy Signal-style payload).  
3. Optional shared secret → sent as `Authorization: Bearer …` and `X-PiHerder-Webhook-Secret`.  
4. Choose events: **notifications** · **job summaries** · **backup scripts**.  
5. Min severity for notification events (`info` / `warning` / `critical`).  
6. Optional **notification categories** (subset of the policy table). Empty/all = every category.  
7. **Send test**.

Payload shape (stable fields; `type` / `category` added in v1.3 for notification events):

```json
{
  "message": "[warning] Title: body",
  "event": "notification",
  "severity": "warning",
  "type": "host_down",
  "category": "host",
  "number": "",
  "recipients": [],
  "link_url": "/dns/physical?focus=n:host-3#map"
}
```

`event` is one of `notification` | `job` | `backup` | `test`.

## SMTP

1. Enable SMTP · host · port · STARTTLS / SSL / none.  
2. Username / password (password Fernet-encrypted at rest).  
3. From email + display name.  
4. Optional **Alert email** — recipients + min severity + the same category checkboxes.  
5. **Send test email**.  
6. Optional **Allow “Forgot password”** on login (requires SMTP ready).

## Password recovery (G1-lite)

- Visible on sign-in only when SMTP is enabled, host + from set, and “Allow Forgot password” is on.  
- Email always returns a generic success (no account enumeration).  
- Token is random, stored **hashed**, expires in **1 hour**, single use.  
- Reset revokes trusted devices and bumps session version (other browsers signed out).  
- Air-gapped / no SMTP: use admin **Users → reset access** or logged-in change password.

## Related

- [Network maps](../integrations/dns-fabric.md) — host-down and gateway/WAN chips  
- [LAN Discovery](../integrations/lan-discovery.md) — new / offline devices  
- [Metrics & legacy webhooks](metrics-webhooks.md)  
- [API tokens](api-tokens.md)  
- [Settings](settings.md)  
