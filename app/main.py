"""Application entry point: builds the FastAPI app and wires everything up."""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import Settings, load_settings
from app.db import init_db, open_db
from app.dependencies import (
    STATIC_DIR,
    CsrfFailed,
    Forbidden,
    RedirectToLogin,
    add_security_headers,
    current_role,
    reuse_page_reads,
    share_switch_reads,
    templates,
)
from app.display_time import load_zone
from app.history import RereadQueue, start_sampler
from app.live import LiveCache
from app.logging_conf import configure_logging
from app.message_listener import MessageListeners
from app.metrics import SnapshotStore
from app.netbox_sync import start_netbox_scheduler
from app.page_reads import PageReads
from app.role_upgrade import upgrade_stored_roles
from app.routes import (
    aaa,
    activity,
    alerts,
    analytics,
    api,
    auth,
    callhome,
    changes,
    commands,
    config_page,
    copp,
    dashboard,
    dot1x,
    eem,
    epbr,
    errdisable,
    evb,
    features,
    flexlink,
    health,
    history,
    igmp_snooping,
    interface_settings,
    ip_sla,
    itd,
    licensing,
    live,
    loopbacks,
    maintenance,
    messages,
    monitor,
    mpls,
    nat,
    nbm,
    neighbors,
    ngoam,
    on_switch,
    pbr,
    pfc,
    pki,
    port_channels,
    ports,
    preferences,
    private_vlans,
    programmability,
    protocols,
    ptp,
    qos,
    rmon,
    routing,
    scheduler,
    search,
    security,
    settings_page,
    spanning_tree,
    switch_accounts,
    switch_admin,
    switch_files,
    switch_health,
    switch_page,
    system_settings,
    telemetry,
    track,
    traffic,
    trm,
    tunnel_encryption,
    tunnels,
    twamp,
    udld,
    users,
    vlans,
    vmtracker,
    vpc,
    vtp,
    vxlan,
)
from app.security import (
    TOO_OLD_QUERY,
    current_user,
    purge_expired_sessions,
    purge_old_login_attempts,
)
from app.sflow import SflowCollector, start_collector
from app.switch_jobs import Jobs
from app.switch_local import open_local_session, open_local_shell
from app.update import finish_pending_update, start_background_checker, switch_update_log
from app.users import bootstrap_admin


class RevalidatedStaticFiles(StaticFiles):
    """The static files, sent with ``Cache-Control: no-cache``: the browser asks again on
    every load (an unchanged file is a short 304 answer), so a new stylesheet or script
    shows at once after an update instead of the old copy it kept."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.setdefault("Cache-Control", "no-cache")
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    log = configure_logging(settings.log_level)

    schema = init_db(settings.db_path)

    # Rows from a previous run are worthless: expired sessions cannot be used
    # and stale failures would keep an address locked out past its window.
    with open_db(settings.db_path) as conn:
        # The account in nxray.env becomes the first admin, once; see
        # app/users.py bootstrap_admin.
        if bootstrap_admin(conn, settings.admin_user, settings.admin_password_hash):
            log.info(
                "created the first NXray account %s (admin) from nxray.env", settings.admin_user
            )
        # An update still marked in progress means this is the container the
        # update just created; see app/update.py.
        finish_pending_update(
            conn, switch_log=switch_update_log(settings.data_dir) if settings.on_switch else None
        )
        zone = load_zone(conn)
        sessions = purge_expired_sessions(conn)
        attempts = purge_old_login_attempts(conn, settings.login_lockout_minutes)
    log.info(
        "NXray %s started (data=%s, schema v%d, purged %d sessions, %d login attempts, "
        "times in %s)",
        __version__,
        settings.data_dir,
        schema,
        sessions,
        attempts,
        zone,
    )

    start_background_checker(settings)
    # A switch whose admin login is stored gets this version's new role rules at
    # once; on its own thread, since the switch may be slow or unreachable.
    threading.Thread(
        target=upgrade_stored_roles,
        args=(settings,),
        kwargs={
            "transport": app.state.nxapi_transport,
            "ssh_opener": app.state.ssh_opener,
            "alert_transport": app.state.alert_transport,
        },
        name="nxray-role-upgrade",
        daemon=True,
    ).start()
    stop_sampler = start_sampler(
        settings,
        lambda: app.state.nxapi_transport,
        lambda: app.state.alert_transport,
        app.state.sflow_collector,
        app.state.snapshots,
        app.state.rereads,
    )
    # The syslog and trap listeners the Settings page turns on (app/message_listener.py).
    app.state.messages.apply()
    # The NetBox sync's schedule (app/netbox_sync.py); idle until the Settings page sets one.
    stop_netbox = start_netbox_scheduler(
        settings, lambda: app.state.nxapi_transport, lambda: app.state.netbox_transport
    )
    # On app.state because the Traffic page can start the collector later (an install on the
    # switch), and it is stopped here either way.
    app.state.sflow_stop = start_collector(
        settings.sflow_port,
        app.state.sflow_collector,
        settings.db_path,
        settings.sflow_keep_days,
        settings.listen_address,
    )

    yield

    stop_netbox.set()
    if stop_sampler is not None:
        stop_sampler.set()
    if app.state.sflow_stop is not None:
        app.state.sflow_stop.set()
    app.state.messages.stop()
    log.info("NXray stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; production loads the env."""
    app = FastAPI(
        title="NXray",
        description="A web interface for Cisco Nexus switches, built on NX-API.",
        version=__version__,
        lifespan=lifespan,
        # The docs are unauthenticated in FastAPI, and this app stands in front
        # of a switch, so they stay off until there is a reason to expose them.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings or load_settings()
    # Tests put an httpx.MockTransport here so no request reaches a real switch.
    app.state.nxapi_transport = None
    # The newest switch readings the self-refreshing pages share (app/live.py).
    app.state.live_cache = LiveCache()
    # The recent answers a page a person opens reuses (app/page_reads.py).
    app.state.page_reads = PageReads()
    # sFlow samples added up per switch and minute (app/sflow.py); listened for
    # only with NXRAY_SFLOW_PORT set.
    app.state.sflow_collector = SflowCollector()
    # Each switch's newest sample, for /metrics and the API (app/metrics.py).
    app.state.snapshots = SnapshotStore()
    # Switches the syslog and trap listeners want read now (app/history.py), and the
    # listeners themselves (app/message_listener.py); both idle until the Settings page
    # turns one on.
    app.state.rereads = RereadQueue()
    app.state.messages = MessageListeners(
        app.state.settings,
        reread=app.state.rereads.request,
        alert_transport=lambda: app.state.alert_transport,
        background_alerts=lambda: app.state.alerts_background,
    )
    # ...and a pretend SSH shell opener here (app/switch_ssh.py), and a pretend SSH
    # session opener for the switch file pages' commands and copies. An NXray on the switch
    # uses the switch's own command line for the switch it runs on: the switch refuses an SSH
    # password sign-in from itself (app/switch_local.py).
    app.state.ssh_opener = open_local_shell if app.state.settings.on_switch else None
    app.state.ssh_session_opener = open_local_session if app.state.settings.on_switch else None
    # The switch file pages' slow work (app/switch_jobs.py); tests run it at once.
    app.state.jobs = Jobs()
    # ...and an httpx.MockTransport for webhooks here (app/alerts.py), and set
    # this to False so a change alert is sent before the request answers.
    app.state.alert_transport = None
    app.state.alerts_background = True
    # ...and an httpx.MockTransport for NetBox here (app/netbox.py).
    app.state.netbox_transport = None

    @app.exception_handler(RedirectToLogin)
    async def _redirect_to_login(request: Request, exc: RedirectToLogin) -> RedirectResponse:
        url = f"/login?next={quote(exc.next_url, safe='/')}"
        if getattr(request.state, "session_too_old", False):
            url += f"&{TOO_OLD_QUERY}"
        return RedirectResponse(url=url, status_code=303)

    @app.exception_handler(CsrfFailed)
    async def _csrf_failed(request: Request, exc: CsrfFailed) -> Response:
        return templates.TemplateResponse(request, "403.html", {}, status_code=403)

    @app.exception_handler(Forbidden)
    async def _forbidden(request: Request, exc: Forbidden) -> Response:
        # Only raised once the caller is signed in, so the top bar still shows.
        return templates.TemplateResponse(
            request,
            "forbidden.html",
            {
                "username": current_user(request),
                "required_role": exc.required_role,
                "role": current_role(request),
            },
            status_code=403,
        )

    app.middleware("http")(share_switch_reads)
    app.middleware("http")(reuse_page_reads)
    app.middleware("http")(add_security_headers)
    app.mount("/static", RevalidatedStaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(live.router)
    app.include_router(ports.router)
    app.include_router(history.router)
    app.include_router(traffic.router)
    app.include_router(switch_page.router)
    app.include_router(vlans.router)
    app.include_router(neighbors.router)
    app.include_router(port_channels.router)
    app.include_router(routing.router)
    app.include_router(protocols.router)
    app.include_router(spanning_tree.router)
    app.include_router(vpc.router)
    app.include_router(vxlan.router)
    app.include_router(monitor.router)
    app.include_router(qos.router)
    app.include_router(pfc.router)
    app.include_router(private_vlans.router)
    app.include_router(udld.router)
    app.include_router(vtp.router)
    app.include_router(dot1x.router)
    app.include_router(errdisable.router)
    app.include_router(callhome.router)
    app.include_router(scheduler.router)
    app.include_router(eem.router)
    app.include_router(ip_sla.router)
    app.include_router(loopbacks.router)
    app.include_router(tunnels.router)
    app.include_router(ptp.router)
    app.include_router(telemetry.router)
    app.include_router(aaa.router)
    app.include_router(pki.router)
    app.include_router(switch_files.router)
    app.include_router(on_switch.router)
    app.include_router(pbr.router)
    app.include_router(itd.router)
    app.include_router(epbr.router)
    app.include_router(mpls.router)
    app.include_router(nat.router)
    app.include_router(track.router)
    app.include_router(igmp_snooping.router)
    app.include_router(interface_settings.router)
    app.include_router(nbm.router)
    app.include_router(trm.router)
    app.include_router(flexlink.router)
    app.include_router(vmtracker.router)
    app.include_router(evb.router)
    app.include_router(programmability.router)
    app.include_router(licensing.router)
    app.include_router(maintenance.router)
    app.include_router(system_settings.router)
    app.include_router(twamp.router)
    app.include_router(rmon.router)
    app.include_router(analytics.router)
    app.include_router(tunnel_encryption.router)
    app.include_router(ngoam.router)
    app.include_router(copp.router)
    app.include_router(switch_admin.router)
    app.include_router(security.router)
    app.include_router(config_page.router)
    app.include_router(commands.router)
    app.include_router(activity.router)
    app.include_router(api.router)
    app.include_router(changes.router)
    app.include_router(messages.router)
    app.include_router(switch_health.router)
    app.include_router(search.router)
    app.include_router(alerts.router)
    app.include_router(features.router)
    app.include_router(users.router)
    app.include_router(switch_accounts.router)
    app.include_router(settings_page.router)
    app.include_router(preferences.router)
    return app


def __getattr__(name: str) -> FastAPI:
    """Build the production app only when `app` is actually asked for.

    uvicorn imports `app.main:app`, which must construct the app. Building it
    at import time would read the environment and create the data directory
    as a side effect of merely importing this module, which breaks tests and
    any tooling that imports it. PEP 562 defers the work until the attribute
    is reached.
    """
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
