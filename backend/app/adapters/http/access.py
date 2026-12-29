"""Who is calling, and what their role may use. Endpoints ask for these by type."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.application.services import GovernanceViolationError
from app.container import AppContainer
from app.domain.models import COMMITTEE_ROLES, Actor, Role

_bearer_scheme = HTTPBearer(auto_error=False)  # adds the login field to /docs


def _container(request: Request) -> AppContainer:
    return request.app.state.container


Services = Annotated[AppContainer, Depends(_container)]


def _actor(
    request: Request,
    services: Services,
    _creds: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer_scheme)] = None,
) -> Actor:
    path = request.scope["raw_path"].decode("ascii").partition("?")[0]
    headers = request.headers
    return services.identity.verify(headers.get("authorization", ""), headers.get("dpop", ""), request.method, path)


SignedIn = Annotated[Actor, Depends(_actor)]


def _only(*roles: Role):
    def dependency(actor: SignedIn) -> Actor:
        if actor.role not in roles:
            raise GovernanceViolationError(
                "ROLE_NOT_PERMITTED",
                f"{actor.name} ({actor.role.value}) is not permitted to use audit functions.",
                "ITGC-UAM / Segregation of Duties",
            )
        return actor

    return dependency


# Running and reading audits: committee only. Suppressing findings: independent control functions only.
AuditUser = Annotated[Actor, Depends(_only(*COMMITTEE_ROLES))]
ControlUser = Annotated[Actor, Depends(_only(Role.CCO, Role.AUDITOR))]
