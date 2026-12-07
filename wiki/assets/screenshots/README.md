# Screenshots

Real UI captures live here. Wiki pages reference them like:

```markdown
![Dashboard](../assets/screenshots/dashboard.png)
```

Wireframe SVGs (`*.svg`) are legacy placeholders; wiki pages use real PNGs. You can delete unused SVGs once no external link points at them.

## Release policy

| Release | Screenshot bar |
|---------|----------------|
| **v0.6.0–v0.7.0** | Historical — PNG pack deferred / prose-first |
| **v0.8.0 RC3** (tagged) | Full pack landed, [RELEASE_v0.8.0.md](../../../docs/archive/v0/RELEASE_v0.8.0.md) |
| **v0.9.0** (tagged) | Operator recapture pack for 0.9 chrome, [RELEASE_v0.9.0.md](../../../docs/archive/v0/RELEASE_v0.9.0.md) |
| **v1.0.0** (tagged) | Full pack in place (operator-confirmed) — [PLAN_v1.0.0.md §8.2](../../../docs/PLAN_v1.0.0.md) · [RELEASE_v1.0.0.md](../../../docs/RELEASE_v1.0.0.md) |
| **v1.1.0** | Freeze pack landed — [RELEASE_v1.1.0.md](../../../docs/RELEASE_v1.1.0.md) |
| **v1.2.0** | Prior Hub — screenshot pack **landed** 2026-08-18. [RELEASE](https://github.com/bjorngluck/piherder/blob/main/docs/RELEASE_v1.2.0.md) |
| **v1.3.0** | Prior Hub — pack **landed** 2026-08-22. Maintainer QA: [QA_v1.3.0.md](https://github.com/bjorngluck/piherder/blob/main/docs/QA_v1.3.0.md) (not the operator wiki). [RELEASE](https://github.com/bjorngluck/piherder/blob/main/docs/RELEASE_v1.3.0.md) |
| **v1.4.0** | **Tagged** — pack **landed 2026-09-06**. Maintainer QA: [QA_v1.4.0.md](../../../docs/QA_v1.4.0.md). Theme: [Move a service](../../docker/service-migration.md) · [RELEASE](../../../docs/RELEASE_v1.4.0.md) |
| **v1.5.0** | **Tagged** 2026-09-18 — reuse Move JobHold pack; Reports pin/hide + Move jobs card recapture if chrome drifted. [RELEASE](../../../docs/RELEASE_v1.5.0.md) · [QA](../../../docs/QA_v1.5.0.md) |
| **v1.6.0** | **Captured** 2026-09-25 and wired into the wiki. [§ v1.6](#v160--pack-status). [RELEASE](../../../docs/RELEASE_v1.6.0.md) · [QA](../../../docs/QA_v1.6.0.md) |
| **v1.7.0** | **Captured** 2026-09-28 on `v1.7.0-dev`. About / footer still **1.6.0** (code freeze, package not bumped). [§ v1.7](#v170--pack-status). [QA](../../../docs/QA_v1.7.0.md) |
| **v1.8.0** | **Captured** 2026-10-01. Home Assistant plugin **0.4.3** and the Google Drive copy card. Package **1.8.0**. [§ v1.8](#v180--pack-status). [QA](../../../docs/QA_v1.8.0.md) |
| **v1.9.0** | **Captured** 2026-10-02. Drive and SMB rows, Remove confirm, herder Move, plugin **0.5.0** Stop project and Plugin sensor. [§ v1.9](#v190--pack-status). [QA](../../../docs/QA_v1.9.0.md) |
| **v1.10.0** | **Captured** 2026-10-05. OneDrive row, self-backup copy checkbox, Reports cards, template fleet, Allow this agent. Package **1.10.0**. [§ v1.10](#v110--pack-status). [QA](../../../docs/QA_v1.10.0.md) |
| **v1.11.0** | **Captured** 2026-10-18 and wired. Passkey as 2FA, straight-out backups, a finished Backup, and Repository. Names in the frames are masked. Package **1.11.0**. [§ v1.11](#v111--pack-status). [QA](../../../docs/QA_v1.11.0.md) |
| **v1.12.0** | **Captured** 2026-10-22 and wired. Names, paths, and addresses in the frames are masked. About and the footer still say **1.11.0**. [§ v1.12](#v112--pack-status). [QA](../../../docs/QA_v1.12.0.md) |
| **v1.13.0** | Pack landed 2026-10-26. About and the footer say **1.13.0**. [§ v1.13](#v113--pack-status). [QA](../../../docs/QA_v1.13.0.md) |
| **v1.14.0** | **Captured** 2026-11-08 and wired. Names and paths are examples. About on this tree says **1.14.0**. The published image stays **1.13.0**. [§ v1.14](#v114--pack-status). [QA](../../../docs/QA_v1.14.0.md) |
| **v1.15.0** | **Captured** 2026-12-06 and wired. Names and paths are examples. About on this tree says **1.15.0**. Image tags are `1.15.0`, `1.15`, and `latest`. Pin `1.14.0` stays that release. [§ v1.15](#v115--pack-status). [QA](../../../docs/QA_v1.15.0.md) |
| **v1.16.0** | **Wired** 2026-12-07. Example frames from the current templates. About on this tree stays **1.15.0**. Walks are not signed. [§ v1.16](#v116--pack-status). [QA](../../../docs/QA_v1.16.0.md) |

**Owner:** operator fleet testing (not CI). Replace PNGs in this directory; captions note when a figure may lag. After dropping files: `mkdocs build --strict`.

!!! tip "Capture from this train"
    **v1.16** example frames are wired. About on this tree stays **1.15.0**. The frames do not show the footer. Names are in [§ v1.16](#v116--pack-status). Confirm them on a rebuilt web before signing the walk.

    **v1.15** frames stay captured and wired. Do not retake them for this train.

    Do not photograph the public demo. Mask names, paths, addresses, tokens, the SMB password, the Google client secret, and the Microsoft client secret.

---

## v1.16.0 pack status {#v116--pack-status}

**Wired** 2026-12-07. Example frames rendered from the current templates and the app CSS. About on this tree stays **1.15.0**. The frames do not show the footer. Names and addresses are examples. Do not photograph the public demo. Maintainer walks are [QA_v1.16.0.md](../../../docs/QA_v1.16.0.md). Not signed.

| File | Surface | What the frame shows | Where |
|------|---------|----------------------|--------|
| `settings-api-scopes.png` | Settings → API | **Wired.** Create token with `destructive` and `approval_skip` visible and not ticked. `read` and `jobs` are ticked. The allowlist is `192.0.2.0/24` and `192.0.2.10`. No secret | [API tokens](../../operations/api-tokens.md) |
| `jobs-volume-approval.png` | Jobs | **Wired.** One pending **Volume prune approval** for host-a, with **Approve** and **Cancel**. Nothing has been deleted | [Jobs](../../day-to-day/jobs-audit-notifications.md) |
| `integrations-sitewatcher.png` | Catalog → Integrations | **Wired.** A public status page at `https://status.example.com/demo`. One-day availability and example site states. No credential | [SiteWatcher](../../integrations/sitewatcher.md) |

### Do not shoot for 1.16

| Slice | Why |
|-------|-----|
| v1.15 pack | `login-boot-secrets.png`, `settings-host-unreachable.png`, and `alerts-host-unreachable.png` stay |
| Deprecation headers | Walk only. No new screen |
| Command-audit redaction | A transcript can hold a secret. Do not photograph one |
| Optional scheduler | Walk only. `about-scheduler.png` stays |
| Role ceiling | Walk only. The token form is `settings-api-scopes.png` |
| Adapter `prune_volumes` | No screen. Pull request 10 is not tagged |
| Public demo | Stays the production image |

---

## v1.15.0 pack status {#v115--pack-status}

**Captured** 2026-12-06 and wired. About on this tree says **1.15.0**. Image tags are `1.15.0`, `1.15`, and `latest`. Pin `1.14.0` stays that release. The frames do not show the footer. Names and paths are examples. Do not photograph the public demo. Maintainer walks are [QA_v1.15.0.md](../../../docs/QA_v1.15.0.md). Signed 2026-12-06.

| File | Surface | What the frame shows | Where |
|------|---------|----------------------|--------|
| `login-boot-secrets.png` | Login | The **Action needed** banner on the login page. Example copy only. No password, no URL, and no dismiss control | [Install](../../getting-started/install.md) |
| `settings-host-unreachable.png` | Settings → Alerts | **Host unreachable**, with Quiet for and the raise checkbox. No webhook URL and no token | [Alerts](../../operations/alerts-email-webhooks.md) |
| `alerts-host-unreachable.png` | Alerts | One open `host_unreachable` card for host-a. The hour count is the quiet time, not the age of the host record | [Alerts](../../operations/alerts-email-webhooks.md) |

### Do not shoot for 1.15

| Slice | Why |
|-------|-----|
| v1.14 pack | `docker-git-drift.png`, `settings-mute-rules.png`, and `alerts-drive-oauth.png` stay |
| `/ready` and `/health` | Walk only. No new screen |
| Boot banner after sign-in | The login frame is enough. The same banner is on every page |
| Mute rules | `settings-mute-rules.png` stays. Delivery mute is not the host-unreachable switch |
| Adapter confirm and lockfile | No screen. Pull request 10 is not tagged |
| Push denylist | No screen. Patterns stay off git |
| Public demo | Stays the production image |

---

## v1.14.0 pack status {#v114--pack-status}

**Landed** 2026-11-08. Names and paths in the frames are examples. About on this tree says **1.14.0**. The published image stays **1.13.0**. The frames do not show the footer. Mask names, paths, addresses, and secrets. Do not photograph the public demo. Maintainer walks are [QA_v1.14.0.md](../../../docs/QA_v1.14.0.md). Signed 2026-11-08.

| File | Surface | What the frame shows | Where |
|------|---------|----------------------|--------|
| `docker-git-drift.png` | Host Docker stack list | **Wired.** The **Git drift** pill. Example names are stack-a and stack-b. Paths are examples. Untracked files are not the reason for the pill. The host line is masked | [Docker](../../docker/overview.md) |
| `settings-mute-rules.png` | Settings → Alerts | **Wired.** **Mute rules**, empty. One host or one alert type, with an optional end. Host is None. No webhook URL and no token. `settings-alerts.png` stays for category policy | [Alerts](../../operations/alerts-email-webhooks.md) |
| `alerts-drive-oauth.png` | Alerts | **Wired.** A resolved `drive_oauth_refresh_failed` row. Presence and age only. No token, no client secret, and no rclone config | [Alerts](../../operations/alerts-email-webhooks.md) |

### Do not shoot for 1.14

| Slice | Why |
|-------|-----|
| v1.13 pack | `discovery-nic-change.png`, `docker-build-cache-prune.png`, `alerts-stuck-queue.png`, `about-scheduler-prune.png`, and `host-bootstrap.png` stay |
| Volume prune | The page confirm is already in `docker-prune.png` and `docker-build-cache-prune.png`. The API walk has no new screen |
| Restore snapshot, manifest, preview | Walk only. `restore-from-copy.png` stays |
| Fleet summary API | Walk only. `dashboard.png` stays. It is not `GET /api/v1/fleet/summary` |
| Missed-slot catch-up | Walk only. The Jobs page already has a frame |
| Mobile console | Known issue in prose. Do not photograph a phone session |
| Push denylist | No screen. Patterns stay off git |
| HACS wording | Existing `ha-*.png` frames stay |
| Public demo | Stays the production image |

---

## v1.13.0 pack status {#v113--pack-status}

**Landed** with **v1.13.0**. About Docker prune, Docker cleanup, host bootstrap, NIC change, and the stuck-queue frames are wired. NIC change and the stuck-queue frames use example names. About and the footer say **1.13.0**. Mask names, paths, addresses, and secrets. Do not photograph the public demo. Maintainer walks are [QA_v1.13.0.md](../../../docs/QA_v1.13.0.md).

| File | Surface | What the frame shows | Where |
|------|---------|----------------------|--------|
| `discovery-nic-change.png` | LAN Discovery devices | **Wired.** Possible NIC change on the new row, and Replace stale MAC in the device dialog. Names and addresses are examples | [LAN Discovery](../../integrations/lan-discovery.md) |
| `docker-build-cache-prune.png` | Host Docker page | **Wired.** Build cache prune, volume confirm unticked, and a saved prune schedule | [Docker](../../docker/overview.md) |
| `alerts-stuck-queue.png` | Alerts | **Wired.** The stuck-queue warning. No token and no job log | [Alerts](../../operations/alerts-email-webhooks.md) |
| `about-scheduler-prune.png` | About | **Wired.** View schedule open on Docker prune. The host name is masked | [Status](../../operations/status.md) |
| `host-bootstrap.png` | SSH access | **Wired.** Bootstrap missing tools. The fleet user is piherder. Password fields are empty | [Add a server](../../day-to-day/add-server.md) |

### Do not shoot for 1.13

| Slice | Why |
|-------|-----|
| v1.12 pack | `host-os-unsupported.png`, `docker-prune.png`, `about-scheduler.png`, `restore-from-copy.png`, `npm-proxy-host.png`, `settings-api-admin.png`, and `alerts-backup-credential.png` stay |
| Restore ownership | Walk only. The sidecar is not a new screen. `restore-from-copy.png` stays |
| Token cookie | Walk only. The secret must not be photographed. `settings-api-admin.png` stays |
| Backup stagger | Walk only. No new screen |
| Orphaned running jobs | Walk only. The Jobs page already has a frame |
| Read-only alerts API | Walk only. `GET /api/v1/alerts` and `list_alerts` have no new screen |
| Public demo | Stays the production image |

---

## v1.12.0 pack status {#v112--pack-status}

**Captured** 2026-10-22 and wired. Code freeze is set. Maintainer walks in [QA_v1.12.0.md](../../../docs/QA_v1.12.0.md) are signed. About and the footer still say **1.11.0**. Names, paths, and addresses in the frames are masked. Do not photograph [the public demo](https://piherder-demo.hacknow.info).

| File | Surface | What the frame shows | Where |
|------|---------|----------------------|--------|
| `host-os-unsupported.png` | Host system info | **Unsupported** next to the OS line. No upgrade button | [System info](../../day-to-day/system-info.md) |
| `docker-prune.png` | Host Docker page | Prune images, exited containers, or unused networks. The volume confirm is visible and not ticked | [Docker](../../docker/overview.md) |
| `about-scheduler.png` | About | View schedule open. The type control is above the list. Status is a short pill. Last run and next fire are shown. Host names are masked | [Appearance](../../getting-started/appearance.md) |
| `restore-from-copy.png` | Restore wizard | **From** is on This PiHerder. Dry-run is on. Paths are masked. No sign-in | [Backups](../../day-to-day/backups.md) |
| `npm-proxy-host.png` | NPM detail | New proxy host form. No NPM password | [NPM](../../integrations/npm.md) |
| `settings-api-admin.png` | Settings → API | The `admin` checkbox is visible and not ticked on create | [API tokens](../../operations/api-tokens.md) |
| `alerts-backup-credential.png` | Alerts | The copy-before-backups warning for Google Drive. Host names are masked. No token | [Alerts](../../operations/alerts-email-webhooks.md) |

### Do not shoot for 1.12

| Slice | Why |
|-------|-----|
| v1.11 pack | `account-passkey-2fa.png`, `host-backup-direct.png`, `jobs-direct-copy.png`, and `docker-repository.png` stay |
| Public demo | Stays the production image |
| Build cache prune | Note on v1.13 |

---

## v1.11.0 — pack status {#v111--pack-status}

**Captured** 2026-10-18. About and the footer say **1.11.0**. Maintainer walks in [QA_v1.11.0.md](../../../docs/QA_v1.11.0.md) signed the same day. Names, paths, and the job log are masked. Do not photograph [the public demo](https://piherder-demo.hacknow.info).

| File | Surface | What the frame shows | Where |
|------|---------|----------------------|--------|
| `account-passkey-2fa.png` | Users and roles | Both accounts show the 2FA badge. Names are masked. `account-2fa.png` and `account-passkeys.png` stay | [2FA](../../account-security/two-factor.md) |
| `host-backup-direct.png` | Host → Backups → Configure | Straight-out tick on, LAN NAS / SMB selected. Source paths and the folder name are masked | [Backups](../../day-to-day/backups.md) |
| `jobs-direct-copy.png` | Jobs detail | A finished scheduled Backup. The server, worker, job number, and log are masked | [Jobs](../../day-to-day/jobs-audit-notifications.md) |
| `docker-repository.png` | Docker → **Repository…** | Existing checkout, remote default selected, no newer tag in this frame. Path and remote URL are masked | [Docker](../../docker/overview.md) |

### Do not shoot for 1.11

| Slice | Why |
|-------|-----|
| v1.10 pack | `settings-backup-onedrive.png`, `settings-herder-copy.png`, `herder-backup-copy-off.png`, `reports-cards.png`, `templates-on-the-fleet.png`, and `mcp-allow-agent.png` stay |
| NPM CRUD | Shoot on v1.12. See [§ v1.12](#v112--pack-status) |
| Remote restore | Shoot on v1.12. See [§ v1.12](#v112--pack-status) |
| Public demo | Stays the production image |

---

## v1.10.0 — pack status {#v110--pack-status}

**Captured** 2026-10-05. The branch is `v1.10.0-dev`. Package is **1.10.0**, so About and the footer say **1.10.0**. Maintainer walks are [QA_v1.10.0.md](../../../docs/QA_v1.10.0.md). Operator QA signed 2026-10-04. Do not photograph [the public demo](https://piherder-demo.hacknow.info).

Mask every token, the SMB password, and the Google and Microsoft client secrets. A browser sign-in frame must not show the redirect URL’s `code`.

### Captured

| File | Surface | Must show | Wire into (after the file exists) |
|------|---------|-----------|-------------------------------------|
| `settings-backup-onedrive.png` | Settings → **Copy the backup drive** | OneDrive row beside Drive and SMB if those rows exist. **Test**, **Folders**, **Edit**, **Remove**. No secret | [Backups](../../day-to-day/backups.md) |
| `settings-herder-copy.png` | A destination form (Drive, OneDrive, or SMB) | **Also copy each new self-backup** | [Self-backup](../../operations/self-backup.md) |
| `herder-backup-copy-off.png` | Settings → **Copy the backup drive** after a save | Drive, the LAN share, and OneDrive on their own rows. The archive-row **Copy off this host** button is not in this frame | [Self-backup](../../operations/self-backup.md) |
| `reports-cards.png` | `/reports` | **Cards** row. One card hidden so the name reads hidden. Do not replace `reports.png` | [Reports](../../day-to-day/reports.md) |
| `templates-on-the-fleet.png` | A template page | **On the fleet**, with at least one host and stack | [Templates](../../service-templates/overview.md) |
| `templates-on-the-fleet-empty.png` | Same page, only if you have no deployment | Empty **On the fleet**. Skip when the list above is filled | [Templates](../../service-templates/overview.md) |
| `mcp-allow-agent.png` | Browser consent during agent sign-in | **Allow this agent**. Scopes visible. No auth code in the address bar | [Agents (MCP)](../../operations/mcp.md) |

### Do not shoot for 1.10

| Slice | Why |
|-------|-----|
| Path C | Shipped in the v1.11 pack as `host-backup-direct.png` |
| NAS **Copy now** | Walk signed 2026-10-04. Optional file `settings-backup-copy-now.png` only. Do not use the demo |
| Dependabot | A YAML file and GitHub settings. No product screen |
| Pending self-backup | A job row and a critical alert. Capture only if you are already in that failure. Optional file `herder-backup-pending.png` |
| v1.9 Drive and SMB pack | `settings-backup-multi-dest.png` and `settings-backup-remove-confirm.png` stay |

---

## v1.9.0 — pack status {#v190--pack-status}

**Captured** 2026-10-02. Wired on [Backups](../../day-to-day/backups.md), [Home Assistant](../../integrations/home-assistant.md), and [Move a service](../../docker/service-migration.md). Maintainer walks are in [QA_v1.9.0.md](../../../docs/QA_v1.9.0.md). Signed the same day, including SMB Test, the password check, and the 1.8 regression. **Copy now** is **v1.10**. Code freeze is set. The tag is not cut.

Plugin **0.5.0**. A guest share reads **no login**. Health `service_migrate` is true on the rolled herder, and the card shows Move.

### Captured

| File | What the frame shows |
|------|----------------------|
| `settings-backup-multi-dest.png` | Google Drive and LAN NAS / SMB, each with **Test**, **Folders**, **Edit**, and **Remove**. SMB row reads **no login**. Folder tree and **Copy now** sit under the Drive row |
| `settings-backup-remove-confirm.png` | **Remove** on the LAN share. Account and schedule deleted in PiHerder. Files already on the share stay |
| `ha-stop-project.png` | Plugin **0.5.0** Host tab. **Stop project**, plus the card **Move** panel |
| `ha-plugin-050.png` | Fleet device. Plugin sensor **0.5.0**. Version sensor **1.8.1**. Device info Firmware reads **1.8.0** |
| `docker-move-default.png` | Docker project menu. **Move to another host…** with the flag unset |
| `ha-move-card.png` | Herder Move wizard, not the card. Stop-first, **Leave stopped**, **Move service** |

### Do not shoot for 1.9

| Slice | Why |
|-------|-----|
| CSP Slice 2 | No new screen |
| Failed Save | Walk only. The edit sheet stays open with what was typed |
| OneDrive | Unselectable on the **1.9.0** tag. Selectable on `v1.10.0-dev`. Do not retake the 1.9 pack for it |
| HAOS `/config` via Files | The card does not open it. Files stay in the fleet jail |
| 1.8 Drive setup frames | `settings-drive-copy.png` and `settings-drive-setup.png` stay. The new frame is both dests on their own rows, not a replacement of the Drive card |

---

## v1.8.0 — pack status {#v180--pack-status}

**Captured** 2026-10-01. Home Assistant frames are wired on [Home Assistant](../../integrations/home-assistant.md). The Google Drive card is wired on [Backups](../../day-to-day/backups.md). Walk is signed in [QA_v1.8.0.md](../../../docs/QA_v1.8.0.md).

The card shots are a dark Home Assistant desktop. Host names in the frames are masked. Plugin **0.4.3** ([release](https://github.com/bjorngluck/piherder-ha/releases/tag/v0.4.3)). The host frame shows **Stop** and **Restart** and a gold **OS updates** pill. It does not show a gold container name, because no container in that frame had an image update.

### Captured

| File | What the frame shows |
|------|----------------------|
| `ha-fleet-card.png` | Fleet tab. Totals, then one row per host with a model icon and the OS |
| `ha-host-card.png` | Host tab. Strip, gold OS-update pill, bars, sparkline, **Containers** open, **Stop** and **Restart** |
| `ha-updates-card.png` | Updates tab. Counts written out. Gold when something is due. No buttons on the row |
| `ha-resources-card.png` | Memory, disk, and the CPU sparkline |
| `ha-fleet-sensors.png` | Fleet device. Plugin **0.4.3**. Visit opens the herder |
| `ha-more-info.png` | CPU load more-info, history visible |

### Captured — Google Drive

| File | What the frame shows |
|------|----------------------|
| `settings-drive-copy.png` | **Copy the backup drive**. Signed in, folder **Backup_PiHerder**, daily at 04:30. **Test**, **Edit**, folder tree, **Copy now** |
| `settings-drive-setup.png` | **Edit**. Service **Google Drive**, Cloud steps, redirect URL, secret left blank, folder, schedule, **Save** and **Connect Google** |

### Do not recapture for 1.8

| File | Why leave it |
|------|----------------|
| `ha-hacs-config.png`, `ha-visit-host.png`, `ha-slice1b-sensors.png` | Config flow, Visit, and snapshot sensors are unchanged. No start/stop |
| `settings-instance.png`, `header-instance-name.png`, `nav-catalog-hidden.png`, `settings-jobs-wait.png`, `settings-self-backup.png` | 1.7 chrome. The self-backup card is unchanged. The Drive card is a new file, not a replacement of this one |
| Mux-2, Undo-2, Jr-web | No new frame unless a walk shows a caption is false |
| Move, console, login, maps | Unchanged |

Drive frames are on [Backups](../../day-to-day/backups.md) and [Self-backup](../../operations/self-backup.md). The client secret in the setup frame is the blank placeholder.

---

## v1.7.0 — pack status {#v170--pack-status}

**Captured** 2026-09-28. Figures are on [Appearance](../../getting-started/appearance.md), [Settings](../../operations/settings.md), and [Home Assistant](../../integrations/home-assistant.md). Light theme, desktop width, plus one phone frame for the nav hide. Mask tokens. No PEMs, backup codes, or SMTP passwords. Do not point the Home Assistant plugin at the public demo.

1.6 PNGs stay unless a row says replace. Wire a `![…]` only after the file is in this directory.

### New files (save these)

| Pri | File | Surface | Must show | Wire into (after the file exists) |
|-----|------|---------|-----------|-------------------------------------|
| **P0** | `settings-instance.png` | Settings → **General** → **Instance** | Name field, one accent, **Show Catalog in the navigation**. No file upload. Official mark is not in this modal | [Appearance](../../getting-started/appearance.md) · [Settings](../../operations/settings.md) |
| **P0** | `settings-jobs-wait.png` | Settings → **General** → **Jobs** | Max wait in minutes (default **30**). No host passwords | [Settings](../../operations/settings.md) · [Multi-worker](../../operations/multi-worker.md) |
| **P1** | `header-instance-name.png` | Signed-in header after a short instance name | Custom wordmark, **official mark**, primary buttons still red. Catalog still in the nav in this shot | [Appearance](../../getting-started/appearance.md) |
| **P1** | `nav-catalog-hidden.png` | Same header after Catalog is hidden, **phone width** | Catalog absent from the phone menu. Do not 404 the page; a second frame of `/catalog` loading is optional | [Appearance](../../getting-started/appearance.md) |
| **P1** | `ha-host-card.png` | Lovelace `custom:piherder-host-card` on plugin **0.3.0** | One host: gauges, confirm actions. Token not visible | [Home Assistant](../../integrations/home-assistant.md) |
| **P1** | `ha-updates-card.png` | `custom:piherder-updates-card` | OS and container counts, reboot pending | [Home Assistant](../../integrations/home-assistant.md) |
| **P1** | `ha-resources-card.png` | `custom:piherder-resources-card` | Memory, disk, and CPU lines. Empty history is honest if the sensors are new | [Home Assistant](../../integrations/home-assistant.md) |

### Recapture only if the old frame is wrong

| File | When |
|------|------|
| `settings-hub.png` | The 1.3 hub shot has no **Instance** or **Jobs** card. Replace it so the General hub shows both |
| `ha-fleet-sensors.png` | Only if the frame still says plugin **0.2.4**. The 0.3.0 devices list may show memory % and CPU load |

### Do not recapture for 1.7

| File | Why leave it |
|------|----------------|
| `console-mux-features.png`, `console-mux-session.png`, `console-popup.png` | Mux chrome unchanged |
| `docker-migrate-*.png`, `docker-host-lock.png` | Move stays off. Undo-2 is not this train |
| `system-info-snapshot.png`, `system-info-haos.png` | Snapshot modal unchanged. Resources graphs are an HA card, not this modal |
| `ha-hacs-config.png`, `ha-fleet-card.png`, `ha-visit-host.png`, `ha-slice1b-sensors.png` | Fleet card stays read-only. New cards get their own files |
| `jobs-page.png`, `reports.png`, `server-detail.png` | Exclusive jobs and the audit pulse do not need a new frame unless a caption is false |
| Login / certs / maps / LAN / demo Files | Unchanged. Demo ignores the instance name |

### Capture sequence (while you walk QA)

1. **Instance** — `settings-instance.png`, then save a short name and shoot `header-instance-name.png`.  
2. **Hide Catalog** — phone menu `nav-catalog-hidden.png`. Turn the checkbox back on when you are done.  
3. **Jobs wait** — `settings-jobs-wait.png` at **30** minutes. If you save **2** for the host-down row, set it back before this shot, or take the shot first.  
4. **Settings hub** — replace `settings-hub.png` so Instance and Jobs are on the card grid.  
5. **HA 0.3.0** — host, updates, and resources cards. Recapture `ha-fleet-sensors.png` only if it still says **0.2.4**.  
6. Drop the PNGs here, add the `![…]` figures, `.venv-docs/bin/mkdocs build --strict`, commit PNGs and captions together.

---

## v1.6.0 — pack status {#v160--pack-status}

**Captured** 2026-09-25. Figures are on [Web SSH](../../day-to-day/web-ssh-console.md), [Home Assistant](../../integrations/home-assistant.md), [System Info](../../day-to-day/system-info.md), and [Move a service](../../docker/service-migration.md). 1.4 and 1.5 PNGs stay unless a row below says replace.

About / footer on these shots may still read **1.5.0** if they were taken before the package bump. Light theme, desktop width. Mask tokens. No PEMs, backup codes, or SMTP passwords.

### New files (save these)

| Pri | File | Surface | Must show | Wire into (after the file exists) |
|-----|------|---------|-----------|-------------------------------------|
| **P0** | `console-mux-features.png` | Server **Edit → Features** on a Debian/Pi | **Console mux (tmux / screen)** checkbox, default off is fine. Do not shoot HAOS (the box is hidden there) | [Web SSH](../../day-to-day/web-ssh-console.md) · [Add a server](../../day-to-day/add-server.md) |
| **P0** | `console-mux-session.png` | Web SSH, that host’s mux **on**, `tmux` or `screen` present | Banner/note that the shell attached with mux (`mux tmux` or screen). Shell can be just a prompt | [Web SSH](../../day-to-day/web-ssh-console.md) |
| **P0** | `ha-hacs-config.png` | HA config flow for PiHerder | Base URL filled. Token **masked** | [Home Assistant → PiHerder](../../integrations/home-assistant.md) |
| **P0** | `ha-fleet-card.png` | Lovelace card `custom:piherder-dashboard-card` | Header: PiHerder logo + name. Fleet totals (hosts, CPU, containers, memory, disk). One host **expanded**. Chips: Host, Docker, Backups, Alerts, Audit | [Home Assistant → PiHerder](../../integrations/home-assistant.md) |
| **P0** | `ha-fleet-sensors.png` | HA **Devices** | Fleet device (counts, Plugin **0.3.0** if visible) and one host device | [Home Assistant → PiHerder](../../integrations/home-assistant.md) |
| **P1** | `ha-visit-host.png` | Browser after the host device **Visit** | Address bar on `{origin}/servers/{id}` (the herder host page, not HA history) | [Home Assistant → PiHerder](../../integrations/home-assistant.md) |
| **P1** | `ha-slice1b-sensors.png` | Same host device, sensors list | At least one container sensor and disk % (service up/down if a monitor exists). No start/stop button | [Home Assistant → PiHerder](../../integrations/home-assistant.md) |
| **P1** | `system-info-snapshot.png` | Herder **System Info** modal | Stored pretty OS, CPU cores/load, memory, disk. The **refresh icon** is in the modal header (no second button on the host page) | [System Info](../../day-to-day/system-info.md) |
| **P1** | `docker-migrate-jobhold-undo.png` | JobHold after a Move failed at cutover / rebind / validate | Button **Undo** or **Confirm undo**, plus a bit of the preview log. Disposable stack only | [Move a service](../../docker/service-migration.md) · [Jobs](../../day-to-day/jobs-audit-notifications.md) |

### Do not recapture for 1.6

| File | Why leave it |
|------|----------------|
| `console-popup.png` | 1.5 PTY chrome. Mux gets its **own** file so this shot stays the plain console |
| `docker-migrate-jobhold.png` | Green Move. Undo is a **separate** file |
| `docker-migrate-jobhold-start-source.png` | Pre-flip **Start source stack** is unchanged |
| `docker-migrate-wizard.png`, `docker-migrate-preflight.png`, `docker-host-lock.png` | Move wizard chrome unchanged |
| `system-info-haos.png` | Path 1 HAOS modal. The new shot is the snapshot modal on a normal host |
| `reports.png`, `server-detail.png`, `server-list.png`, `jobs-page.png` | Unchanged unless a 1.6 control is actually in that frame and looks wrong |
| `demo-files.png` | Demo Files story unchanged. CSP is a response header, not a screen |
| Login / settings / certs / maps / LAN | Unchanged |

### Capture sequence (while you walk QA)

1. **Mux off or on, Features** — `console-mux-features.png` before you hide the checkbox story.  
2. **Mux on + shell** — `console-mux-session.png`. Then finish the Hide / ✕ checks; you do not need a second shot of an empty `tmux ls`.  
3. **System Info** — refresh icon once so CPU/memory are filled, then `system-info-snapshot.png`.  
4. **HA** — config flow (`ha-hacs-config.png`, token masked) → devices (`ha-fleet-sensors.png`) → Visit (`ha-visit-host.png`) → card (`ha-fleet-card.png`) → host sensors (`ha-slice1b-sensors.png`).  
5. **Undo** — only if you stage a post-flip failure: `docker-migrate-jobhold-undo.png`. Do not overwrite `docker-migrate-jobhold.png`.  
6. Drop the PNGs here, add the `![…]` figures on the pages in the table, `.venv-docs/bin/mkdocs build --strict`, commit PNGs and captions together.

---

## v1.4.0 — pack status {#v140--pack-status}

**Landed 2026-09-06.** Wired into [Move a service](../../docker/service-migration.md), [Docker](../../docker/overview.md), [Host Files](../../day-to-day/host-files.md), [Public demo](../../operations/demo-site.md), stack panel on [Network maps](../../integrations/dns-fabric.md). 1.3 PNGs stay valid unless a row below says recapture.

### New 1.4 surfaces (landed)

| Pri | Suggested file | Surface | Must show | Wire into |
|-----|----------------|---------|-----------|-----------|
| **P0** | `docker-migrate-wizard.png` | Docker ⋯ **Move to another host…** | Hero **Move \<project\>**; dest select **To (Docker hosts only)**; HAOS and source absent | [Move a service](../../docker/service-migration.md) |
| **P0** | `docker-migrate-preflight.png` | Same wizard after dest pick | **Ready for copy**; dest folder path; leftover radios (**Leave stopped** checked); **Move service**. Wait overlay not required in frame | [Move a service](../../docker/service-migration.md) |
| **P0** | `docker-host-lock.png` | Locked project ⋯ | **Unlock…**; **Move to another host…** disabled | [Move a service](../../docker/service-migration.md) · [Docker](../../docker/overview.md) |
| **P0** | `docker-migrate-jobhold.png` | JobHold after Move | Title **Move \<project\>**; live log; **Succeeded** or **Failed** until **Close** (closeMode hold) | [Move a service](../../docker/service-migration.md) · [Jobs](../../day-to-day/jobs-audit-notifications.md) |
| **P1** | `docker-migrate-preflight-adopt.png` | Preflight on an NPM-only app (no fabric DNS row) | **Adopt into fabric** checkbox **unchecked**; warn that Move will PUT `forward_host` | [Move a service](../../docker/service-migration.md) · [NPM](../../integrations/npm.md) |
| **P1** | `docker-migrate-jobhold-start-source.png` | JobHold after copy or dest-up **fail** | **Start source stack** visible. Disposable stack only — or skip if you cannot stage a fail | [Move a service](../../docker/service-migration.md) |
| **P1** | `demo-files.png` | Public demo **Files** | Simulated / canned banner; folder list; no SFTP. Viewer account OK | [Host Files](../../day-to-day/host-files.md) · [Demo](../../operations/demo-site.md) |

### Recaptured — chrome changed in 1.4

| Pri | File(s) | 1.4 chrome to show |
|-----|---------|---------------------|
| **P0** | `docker-project-lifecycle.png` | Project ⋯ includes **Lock to this host…** and **Move to another host…**. Locked **Move** disabled with reason is ideal |
| **P1** | `dns-logical.png` | Path map **name → NPM → host → app** when the app shares the NPM host (n8n-class). Do not recapture if the 1.3 shot already shows an NPM hub |
| **P2** | `jobs-page.png` | Only if a `service_migrate` row or type chip is worth showing |
| **P2** | `dns-stack-panel.png` | **locked** badge on a locked compose project, if the panel is in frame |

### Spot-check only (1.3 pack still good)

| File | Why skip unless broken |
|------|------------------------|
| 1.3 Settings / Reports / Files / identity (`settings-*`, `reports.png`, `host-files*.png`, SSO / passkeys) | Landed 2026-08-22 |
| Certs (`certificates-*.png`) | Unchanged story |
| LAN (`nmap-*.png`) | Unchanged |
| Integrations / templates | Unchanged unless you want dest-follow in a Grafana/NPM caption |
| `backups-page.png`, `account-*`, `nav-host-jump.png` | Unchanged |
| HAOS shots | Spot-check — HAOS still never in Move dest list |
| Other `docker-*.png` | Recapture inventory only if pager chrome is in frame |

### Capture sequence (v1.4 freeze)

1. Rebuild **web** on `v1.4.0`; flag **on**.  
2. **Lock modal** — `docker-host-lock.png` (Frigate or any unlocked project; Unlock after if you did not mean to keep it).  
3. **Docker ⋯** — recapture `docker-project-lifecycle.png` (Lock + Move in the menu).  
4. **Move wizard** — dest picker `docker-migrate-wizard.png` → preflight `docker-migrate-preflight.png` (leftover **stopped**).  
5. **Adopt** — NPM-only project: `docker-migrate-preflight-adopt.png` (leave the box off).  
6. **JobHold** — one green Move (disposable or a stack you intend to move): `docker-migrate-jobhold.png`. Optional fail + **Start source stack**.  
7. **Path map** — recapture `dns-logical.png` only if same-host NPM is not already obvious.  
8. **Demo Files** — `demo-files.png` on the public demo (or lab with demo mode), then leave lab Files flag as it was.  
9. Wire new filenames into the wiki pages in the table · `mkdocs build --strict` · commit PNGs + captions together.

Maintainer freeze clicks (not wiki): [QA_v1.4.0.md](../../../docs/QA_v1.4.0.md). Cap (not this pack): ACME-in-herder · M-live · full NPM CRUD · auto-rollback.

---

## v1.3.0 — pack status

**Landed 2026-08-22.** New PNGs are wired into the wiki pages below. Optional rows (`host-files-mobile.png`, `console-connect-as.png`) stay deferred — captions do not claim those files exist.

Existing **1.2** PNGs stay valid unless a row below says recapture. Do **not** redo certs / maps / LAN / templates unless chrome actually drifted.

### Landed 1.3 surfaces (do not recapture for 1.4 unless chrome drifted)

| Pri | Suggested file | Surface | Must show | Wire into |
|-----|----------------|---------|-----------|-----------|
| **P0** | `settings-hub.png` | Settings → **General** | Hub **cards** (Security, Console, Files, SSO, Cleanup) + timezone on the page — not one giant scroll | [Settings](../../operations/settings.md) |
| **P0** | `settings-security.png` | General → Security **Edit** | Password rules + force-2FA / grace. **Redact** nothing secret here; no backup codes | [Settings](../../operations/settings.md) · [2FA](../../account-security/two-factor.md) |
| **P0** | `settings-console.png` | General → Console **Edit** | Idle / slots + **who may elevate** + command-audit off (default). Flag may be off in the shot | [Settings](../../operations/settings.md#console) · [Web SSH](../../day-to-day/web-ssh-console.md) |
| **P0** | `settings-files.png` | General → Files **Edit** | Transfer cap (512 MiB default). Kill switch is env — card can say off | [Settings](../../operations/settings.md) · [Host Files](../../day-to-day/host-files.md) |
| **P0** | `reports.png` | `/reports` | Hero + 7/30/90 + at least Backups tab (empty-state OK) | [Reports](../../day-to-day/reports.md) |
| **P0** | `host-files.png` | `/servers/{id}/files` | Real **fleet nav**; ops **hero**; **Limited access**; path **no `//`**, green slashes; list in the pane. Flag **on** for this shot only | [Host Files](../../day-to-day/host-files.md) |
| **P0** | `server-detail.png` | Host overview | Recapture: **Files** button next to Console (Console only if that flag is on) | [Dashboard](../../day-to-day/dashboard-and-services.md) |
| **P1** | `host-files-mobile.png` | Files on a **phone** | **Maximize** (hero hidden); Folders slide-out; long-press not required in frame | [Host Files](../../day-to-day/host-files.md) |
| **P1** | `host-files-preview.png` | Image preview | ‹ › + loading overlay if you can catch it; otherwise ‹ › on a PNG | [Host Files](../../day-to-day/host-files.md) |
| **P1** | `ssh-access.png` | SSH access | Recapture: **fleet** identity + optional **privileged** card (empty is honest) | [Add server](../../day-to-day/add-server.md) |
| **P1** | `server-list.png` | Servers | Recapture: pager + search `q` | [Dashboard](../../day-to-day/dashboard-and-services.md) |
| **P1** | `settings-alerts.png` | Settings → Alerts | Recapture: **Alert policy** card + Edit (severity / mute) | [Alerts](../../operations/alerts-email-webhooks.md) |
| **P2** | `host-files-editor.png` | Files editor | Gutter + Wrap + Save — any small YAML | [Host Files](../../day-to-day/host-files.md) |
| **P2** | `console-connect-as.png` | Console | **Connect as…** / Privileged (flag on, 2FA). Optional | [Web SSH](../../day-to-day/web-ssh-console.md) |

### Must recapture — chrome changed in 1.3

| Pri | File(s) | 1.3 chrome to show |
|-----|---------|---------------------|
| **P0** | `server-detail.png` | **Files** button (dest-card is gone) |
| **P1** | `ssh-access.png` | Fleet + privileged identities |
| **P1** | `server-list.png` | Page size + `q` |
| **P1** | `settings-alerts.png` | Policy hub card |
| **P2** | `dashboard.png` | Optional if Reports appears in the header |

### Spot-check only (1.2 pack still good)

| File | Why skip unless broken |
|------|------------------------|
| 1.2 identity pack (`login-sso`, `settings-sso`, `account-sso`, `account-passkeys`, `console-popup`, `settings-self-backup`) | Landed 2026-08-18 |
| Certs (`certificates-*.png`) | Unchanged story |
| Maps (`dns-*.png`) | Unchanged unless you want alert-severity chrome |
| LAN (`nmap-*.png`) | Unchanged |
| Integrations / templates | Unchanged |
| `settings-api.png`, `settings-status.png`, `settings-stale-cleanup.png` | Hub wrap only; recapture cleanup if the card looks wrong |
| `backups-page.png`, `jobs-page.png` | Unchanged |
| `account-push.png`, `account-favourites.png`, `nav-host-jump.png` | Unchanged |
| HAOS shots | Spot-check |
| `docker-*.png` | Recapture inventory only if pager chrome is in frame |

### v1.2.0 pack (closed)

Landed 2026-08-18. Do not reopen unless a 1.3 recapture row above names the file. Historical capture notes: git history of this README at `v1.2.0`.

---

## Default convention

| Default | Value |
|---------|--------|
| Theme | **Light** |
| Viewport | **Desktop** (~1400–1600px wide) |
| Variants | Only when the UI **story** changes |

Optional extras (not a full matrix):

| Suffix | Use |
|--------|-----|
| `*-dark.png` | One showcase (e.g. dashboard) |
| `*-mobile.png` | Layout differs (console soft keys, Hosts map, coverage) |

Do **not** capture every page in light×dark×mobile. See [Appearance](../../getting-started/appearance.md).

---

## Pre-capture checklist (operator)

1. Rebuild/restart **web** on **`v1.7.0-dev`**. About / footer still **1.6.0**.  
2. Light theme · desktop width · one phone frame for the Catalog hide · redact hostnames/IPs if needed.  
3. **Move** shots are not part of the 1.7 pack. Leave `PIHERDER_SERVICE_MIGRATE=false`. Do not photograph `.env` bodies, PEMs, or NPM passwords.  
4. **HA cards:** plugin **0.4.3**, resource `?v=0.4.3`, token masked, not the public demo. See [§ v1.8](#v180--pack-status).  
5. **Instance name:** clear it or restore Pi / Herder after `header-instance-name.png` if you do not want the lab left renamed. Turn **Show Catalog** back on after the phone shot.  
6. After saving PNGs: add `![…]` on the wiki pages in the **v1.7** table · `mkdocs build --strict` · commit binaries + captions together.

**Do not include in frames:** client secrets, SMTP passwords, API tokens, PEM material, backup codes, live `database.dump` paths you would not publish.

---

## Expected chrome (do not document old UI)

### Carried from 1.0 / 1.1 (still required if you recapture those pages)

| Surface | Must show in PNGs |
|---------|-------------------|
| **Servers list** | No footer “Status from last update checks…” line |
| **Server detail** | Dest cards; **Network path** + **LAN discovery** side-by-side |
| **Certs** | Deploy-target language; top **Deploy**; wizard or compact target list |
| **Hosts map** | Kind icons; progressive ports if capturing expand |
| **Account 2FA** | Backup codes via **modal** (not query string); trusted device type + last IP + ✎ |
| **Footer (signed out)** | Brand only — **no** version until signed in |
| **Settings → Alerts / API** | SMTP + webhook; Try a token / docs links |

### New / changed in 1.2

| Surface | Must show in PNGs |
|---------|-------------------|
| **Login** | **Continue with {display name}** when SSO is enabled |
| **Settings → General** | **SSO / OpenID Connect** card (issuer, map, redirect URI) |
| **Account** | **Passkeys** list; **Connected accounts (SSO)** |
| **2FA step-up** | **Use passkey** after password **or** SSO (not passwordless) |
| **Console** | Popup or `/console`; step-up then **+ Shell**; mobile soft-key **row** if capturing phone |
| **PiHerder backup** | **Full DR** (`pg_dump`) vs Config only |
| **Add server** | Default SSH user **`pi`** |
| **SSH access** | **Pinned host key** + reset |

### New / changed in 1.6 (captured 2026-09-25)

| Surface | Must show in PNGs |
|---------|-------------------|
| **Edit → Features** | **Console mux** on a Debian/Pi (hidden on HAOS — do not use HAOS for this shot) |
| **Web SSH** | Mux-attached banner (`tmux` or `screen`), separate from `console-popup.png` |
| **HA config flow** | Base URL; token masked |
| **HA fleet card** | Totals, expanded host, section chips |
| **HA devices** | Fleet device + host device; Visit lands on `/servers/{id}` |
| **HA host sensors** | Container / service / disk from snapshots; no start/stop |
| **System Info** | Stored CPU, memory, disk; refresh is the modal header icon |
| **Move JobHold** | Undo is its own file. Do not replace the green Move shot |

### New / changed in 1.7 (files not in the tree until captured)

| Surface | Must show in PNGs |
|---------|-------------------|
| **Settings → Instance** | Name, one accent, Show Catalog. No logo upload |
| **Header** | Custom wordmark, official mark, primary red unchanged |
| **Phone nav** | Catalog hidden. `/catalog` still loads |
| **Settings → Jobs** | Max wait, default 30 minutes |
| **HA cards** | Host, updates, and resources on plugin **0.3.0**. Those frames are replaced by the [v1.8 pack](#v180--pack-status) |

### New / changed in 1.3

| Surface | Must show in PNGs |
|---------|-------------------|
| **Settings hub** | Cards + Edit modal (not a single scroll of policy) |
| **Security policy** | Password rules + 2FA / grace |
| **Console settings** | Idle / slots / who may elevate / command audit (default off) |
| **Files settings** | Transfer cap |
| **Reports** | `/reports` history (not Grafana) |
| **Host Files** | Button on host overview; explorer with fleet nav; **Limited access** / **Elevated access**; green path slashes; Maximize on phone |
| **Servers list** | Pager + search |

---

## Inventory — all PNGs

### 1.7 new (add file + wiki `![…]` when captured)

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `settings-instance.png` | Settings → Instance | Name, accent, Catalog checkbox. No upload |
| `settings-jobs-wait.png` | Settings → Jobs | Max wait, default 30 minutes |
| `header-instance-name.png` | Header | Custom name, official mark, red buttons |
| `nav-catalog-hidden.png` | Phone nav | Catalog gone from the menu |
| `ha-host-card.png` | HA host card | Plugin 0.3.0. Token not in frame |
| `ha-updates-card.png` | HA updates card | OS and container counts |
| `ha-resources-card.png` | HA resources card | Memory, disk, CPU history |

### 1.3 new (add file + wiki `![…]` when captured)

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `settings-hub.png` | Settings General | Cards |
| `settings-security.png` | Security modal | Password / 2FA policy |
| `settings-console.png` | Console modal | Limits + elevate + audit |
| `settings-files.png` | Files modal | Cap |
| `reports.png` | Reports | 7/30/90 + a tab |
| `host-files.png` | Files explorer | Hero + Limited access + nav |
| `host-files-mobile.png` | Files phone | Maximize |
| `host-files-preview.png` | Preview | ‹ › |
| `host-files-editor.png` *(optional)* | Editor | Gutter |
| `console-connect-as.png` *(optional)* | Console | Privileged |

### 1.2 new (add file + wiki `![…]` when captured)

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `login-sso.png` | Sign in | SSO button + password form |
| `login-2fa-passkey.png` | 2FA step-up | Use passkey + TOTP |
| `login-require-sso.png` *(optional)* | Require SSO | Password form hidden |
| `settings-sso.png` | Settings → General | SSO card; redact secret |
| `settings-self-backup.png` | Settings → PiHerder backup | Full DR |
| `account-passkeys.png` | Account → Passkeys | Named key + Add |
| `account-sso.png` | Account → Connected accounts | Link state |
| `console-popup.png` | Console popup | Unlocked PTY |
| `console-mobile.png` | Console phone | Soft keys |
| `demo-banner.png` *(optional)* | Public demo | Viewer banner only |

### Core fleet

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `dashboard.png` | Home | Recapture if 1.2 chrome / compiled CSS |
| `dashboard-dark.png` | Home dark showcase | Recapture with light pair |
| `server-list.png` | Servers | Spot-check; Console ⋯ only if flag on |
| `server-detail.png` | Server detail | Recapture if Console CTA or 1.2 tabs show |
| `server-detail-haos.png` | HAOS host | Spot-check |
| `system-info-haos.png` | System info modal | Spot-check |
| `ssh-access.png` | SSH access | **Recapture:** pinned host key + reset |
| `add-server-wizard.png` | Add server | **Recapture:** default user **`pi`** |
| `add-server-wizard-done.png` | Wizard done | Spot-check `pi@host` |
| `backups-page.png` | Backups | Spot-check |
| `jobs-page.png` | Jobs | Spot-check |

### Docker & templates

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `docker-project-lifecycle.png` | Project ⋯ lifecycle | Spot-check |
| `templates-catalog.png` | Catalog → Templates | Spot-check |
| `templates-deploy.png` | Deploy wizard | Spot-check |
| `templates-deployment.png` | Deployment detail | Spot-check |
| `templates-from-host.png` *(optional)* | From host | Spot-check |

### Catalog / network / discovery

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `dns-hub.png` | `/dns` hub | Spot-check |
| `dns-physical.png` | Hosts map | Spot-check |
| `dns-physical-mobile.png` | Hosts map phone | Optional |
| `dns-logical.png` | Path map | Optional recapture if showing direct-TLS / **Use project** |
| `dns-stack-panel.png` | Stack panel | Spot-check |
| `dns-coverage.png` | Kuma coverage | Spot-check |
| `dns-host-ports-expand.png` | Hosts map ports | Spot-check |
| `nmap-overview.png` | LAN Overview | Spot-check |
| `nmap-devices.png` | Devices List | Spot-check |
| `nmap-network.png` | Devices Map | Spot-check |
| `nmap-schedules.png` | Schedules | Spot-check |
| `nmap-runs.png` | Runs | Spot-check |
| `nmap-server-embed.png` | Server LAN embed | Spot-check |

### Integrations & certs

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `integrations-kuma.png` | Kuma detail | Spot-check |
| `integrations-grafana.png` | Grafana | Spot-check |
| `integrations-pihole.png` | Pi-hole | Spot-check |
| `integrations-npm.png` | NPM | Spot-check |
| `integrations-generic.png` | Generic URL | Spot-check |
| `certificates-list.png` | Certs list | Spot-check |
| `certificates-setup.png` | Setup guide | Spot-check |
| `certificates-detail.png` | Cert detail | Spot-check |
| `certificates-deploy-wizard.png` | Wizard open | Spot-check |
| `certificates-edge-map.png` | Edge map card | Spot-check |
| `services-fleet.png` | `/services` | Spot-check |

### Settings & account (1.1 + 1.2)

| File | Page / topic | Capture notes |
|------|----------------|---------------|
| `settings-status.png` | Status tab | Spot-check |
| `settings-stale-cleanup.png` | Stale data cleanup | Spot-check |
| `settings-alerts.png` | Alerts | Spot-check |
| `settings-api.png` | API | Spot-check |
| `settings-sso.png` | **New 1.2** — SSO | See must-capture |
| `settings-self-backup.png` | **New 1.2** — Full DR | See must-capture |
| `account-push.png` | PWA / push | Spot-check |
| `account-2fa.png` | TOTP + trusted devices | Recapture or pair with `account-passkeys.png` |
| `account-passkeys.png` | **New 1.2** — Passkeys | See must-capture |
| `account-sso.png` | **New 1.2** — Connected accounts | See must-capture |
| `account-favourites.png` | ★ menu | Spot-check |
| `nav-host-jump.png` | Jump host | Spot-check |

### Optional residual

| File | Notes |
|------|--------|
| `ha-update-modal.png` | HA apply dialog |
| `jobs-live-log.png` | JobHold live log dedicated shot |
| `docker-logs-modal.png` | Logs modal with **All services** selected |
| `docker-build.png` *(optional 1.2)* | Compose **Build** stream — only if you want R3 in the wiki |

---

## Capture sequence (v1.3 freeze)

1. **Settings hub** — `settings-hub.png` then Security / Console / Files modals  
2. **Reports** — `/reports`  
3. **Host overview** — recapture `server-detail.png` (Files button)  
4. **Files** — flag on: desktop explorer, optional phone Maximize + preview; then restore **`PIHERDER_HOST_FILES=false`**  
5. **Lists / SSH** — pager on Servers; fleet + privileged on SSH access  
6. **Alerts** — policy card if chrome drifted  
7. **1.2 pack** — only if a caption/PNG disagree  

Maintainer freeze clicks (not wiki): [QA_v1.3.0.md](https://github.com/bjorngluck/piherder/blob/v1.3.0/docs/QA_v1.3.0.md) (historical). Current train: [QA_v1.7.0.md](../../../docs/QA_v1.7.0.md). Cap (not this pack): ACME · M-live · full NPM CRUD · Bak-alt · AC-fg · Undo-2 · Mux-2.

---

## How to land screenshots

**Best practice: local git → commit → push** (binaries + markdown).

```bash
git checkout v1.7.0 && git pull
# optional: git checkout -b docs/screenshots-1.7

python3 -m venv .venv-docs && source .venv-docs/bin/activate
pip install -r requirements-docs.txt
mkdocs serve   # http://127.0.0.1:8000

# Capture UI → save into wiki/assets/screenshots/
# Wire any *new* filenames into wiki pages (table above)
# Update captions only if the story changed

mkdocs build --strict
git add wiki/assets/screenshots/*.png wiki/**/*.md
git commit -m "docs(wiki): screenshot pack for v1.7.0"
git push
```

After merge to the docs deploy branch / tag, hard-refresh the live site.

### Checklist before commit

- [ ] PNG names match Markdown references  
- [ ] New 1.7 files have a wiki `![…]` (or stay unlinked only if still WIP)  
- [ ] Light desktop for defaults; dark/mobile only where planned  
- [ ] Sensitive hostnames/IPs redacted if needed  
- [ ] No real SMTP passwords, API tokens, client secrets, backup codes, or PEM material in frames  
- [ ] `mkdocs build --strict` passes  
- [ ] Captions no longer say “recapture in progress” for files you just replaced  

Full style guide: [Contributing docs](../../developers/contributing-docs.md).
