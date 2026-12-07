# SiteWatcher status

## What this is

A **read-only summary** of a public [SiteWatcher](https://github.com/NikKurkov/sitewatcher) status page, under Catalog → Integrations (**+ SiteWatcher**).

Paste the public page URL. PiHerder requests `{page}/data?days=1` and shows each site's last state and the overall availability for that day. It does not sign in, and it does not create, pause, or delete sites on that service.

| Capability | Supported |
|------------|-----------|
| Public page URL | Yes |
| Last state per site | Yes (`available`, `unavailable`, `paused`, `no recent data`) |
| Overall availability | Yes, from the one-day window |
| Scheduled poll (HTTP GET) | Yes |
| Credentials or writes | **No** |

Use the public page. A token URL is a secret. PiHerder stores the page address with the integration and shows it to anyone who can open Catalog.

## Add a status page

1. Catalog → **Integrations** → **+ SiteWatcher**.
2. Paste the public status page URL, for example `https://status.example.com/demo`.
3. **Test only** reads the JSON without saving. **Save status page** reads it, then keeps the summary.
4. Open the integration to see availability and each site. **Poll** refreshes the summary.

The page must be reachable from the PiHerder web container. A failed read keeps the previous summary and shows the error.

<figure class="ph-figure" markdown>
  ![SiteWatcher status summary](../assets/screenshots/integrations-sitewatcher.png)
  <figcaption>A public page at status.example.com. Availability is the one-day window. Site names are examples. PiHerder does not change that service.</figcaption>
</figure>
