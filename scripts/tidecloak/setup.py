"""Sets up the TideCloak realm for TideTreasury. Follows Tide's bootstrap order; needs only Python.

    docker compose --profile tidecloak up -d tidecloak
    python scripts/tidecloak/setup.py create    realm, licence, governance and accounts, then invite links
    python scripts/tidecloak/setup.py links     new invite links for accounts that are not linked yet
    python scripts/tidecloak/setup.py finish    after everyone opened their link: roles and public/tidecloak.json

    python scripts/tidecloak/setup.py local     instead of the three above: a second realm with password sign-in
                                                on this computer only, without the Tide network. It creates the
                                                test accounts and writes their passwords to .env

Reads .env, see .env.example. The licence email and the agreement to https://tide.org/legal must come
from the person who runs this realm.
"""

import html
import json
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
URL = "http://localhost:8080"
DIRECT_URL = "http://127.0.0.1:8080"  # Windows waits two seconds on localhost before it tries IPv4
INVITES = ROOT / "tide-invites.html"  # git-ignored: whoever has a link can claim the account
REALM_FILE = Path(__file__).with_name("realm.json")
REALM = json.loads(REALM_FILE.read_text(encoding="utf-8"))["realm"]
CLIENT = "tidetreasury-app"
ADMIN = "realm-admin"
# Username = realm role = actor id in the app
SEATS = {
    "requester-alice": ("Alice", "Chen"),
    "approver-cfo": ("Marcus", "Vance"),
    "approver-cco": ("Elena", "Rostova"),
}
LOCAL_ACCOUNTS = {**SEATS, "approver-ceo": ("Evelyn", "Vance-Cross"), "approver-auditor": ("David", "Kim")}
ADAPTER = ROOT / "public" / "tidecloak.json"
# Change requests that must never be approved as a side effect
NEVER_APPROVE = {"DISABLE_IGA", "DELETE_REALM", "OFFBOARD_REALM"}


def read_env(licensed: bool) -> dict:
    path = ROOT / ".env"
    if not path.is_file():
        sys.exit("Copy .env.example to .env and fill it in first.")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    env = dict(line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
    env = {k.strip(): v.strip().strip("\"'") for k, v in env.items()}
    if not env.get("KC_BOOTSTRAP_ADMIN_PASSWORD"):
        sys.exit("Set KC_BOOTSTRAP_ADMIN_PASSWORD in .env.")
    if not licensed:
        return env
    email = env.get("TIDE_LICENSE_EMAIL", "")
    if not re.fullmatch(r"[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}", email) or "@example." in email:
        sys.exit("Set TIDE_LICENSE_EMAIL in .env to a real address that you control.")
    if env.get("TIDE_TERMS_ACCEPTED") != "yes":
        sys.exit("Read https://tide.org/legal. Set TIDE_TERMS_ACCEPTED=yes in .env only if you agree.")
    return env


ENV = read_env(licensed=sys.argv[1:] != ["local"])  # the local realm does not use the Tide network


def request(method: str, path: str, token: str | None = None, body=None, form: dict | None = None):
    data, headers = None, {"Host": URL.removeprefix("http://")}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(DIRECT_URL + path, data, headers, method=method), timeout=120) as r:
            status, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode()
    except urllib.error.URLError as e:
        sys.exit(f"TideCloak does not answer on {URL}: {e.reason}")
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text


def admin(method: str, path: str, body=None, form=None, allow=()):
    """A call to this realm's admin API. Administrator tokens last one minute, so each call gets its own."""
    login = {
        "grant_type": "password",
        "client_id": "admin-cli",
        "username": ENV.get("KC_BOOTSTRAP_ADMIN_USERNAME", "admin"),
        "password": ENV["KC_BOOTSTRAP_ADMIN_PASSWORD"],
    }
    status, answer = request("POST", "/realms/master/protocol/openid-connect/token", form=login)
    if status != 200:
        sys.exit(f"The TideCloak administrator cannot sign in (HTTP {status}). Check .env.")
    status, result = request(method, "/admin/realms" + path, answer["access_token"], body, form)
    if status >= 300 and status not in allow:
        sys.exit(f"{method} {path.split('?')[0]} failed (HTTP {status}): {str(result)[:500]}")
    return result if status < 300 else None


def realm(method: str, path: str = "", **kwargs):
    return admin(method, f"/{REALM}{path}", **kwargs)


def local() -> None:
    """Real TideCloak sign-in, tokens and DPoP, but passwords are checked by this server, not by the Tide network."""
    name = f"{REALM}-local"
    if admin("GET", f"/{name}", allow=(404,)) is None:
        template = json.loads(REALM_FILE.read_text(encoding="utf-8"))
        client = template["clients"][0]
        client["protocolMappers"] = []
        seats = [r for r in template["roles"]["realm"] if r["name"].startswith(("approver-", "requester-", "admin-"))]
        body = {
            "realm": name, "enabled": True, "sslRequired": "external", "registrationAllowed": False,
            "bruteForceProtected": True, "accessTokenLifespan": 600, "defaultSignatureAlgorithm": "EdDSA",
            "roles": {"realm": seats}, "clients": [client],
            "components": {
                "org.keycloak.keys.KeyProvider": [
                    {"name": "eddsa", "providerId": "eddsa-generated", "config": {"priority": ["200"]}}
                ]
            },
        }
        admin("POST", "", body=body)

    passwords = {}
    for username, (first, last) in LOCAL_ACCOUNTS.items():
        found = admin("GET", f"/{name}/users?" + urllib.parse.urlencode({"username": username, "exact": "true"}))
        if not found:
            # .test is reserved for tests, so these addresses belong to nobody
            person = {"username": username, "firstName": first, "lastName": last, "enabled": True}
            admin("POST", f"/{name}/users", body={**person, "email": f"{username}@tidetreasury.test", "emailVerified": True})
            found = admin("GET", f"/{name}/users?" + urllib.parse.urlencode({"username": username, "exact": "true"}))
        account = f"/{name}/users/{found[0]['id']}"
        passwords[username] = secrets.token_urlsafe(12)
        credential = {"type": "password", "value": passwords[username], "temporary": False}
        admin("PUT", f"{account}/reset-password", body=credential)
        admin("POST", f"{account}/role-mappings/realm", body=[admin("GET", f"/{name}/roles/{username}")])
    save_passwords(passwords)

    keys = request("GET", f"/realms/{name}/protocol/openid-connect/certs")[1]["keys"]
    adapter = {
        "realm": name, "auth-server-url": f"{URL}/", "ssl-required": "external", "resource": CLIENT,
        "public-client": True, "setupRequestEnclave": False,
        "jwk": {"keys": [k for k in keys if k.get("alg") == "EdDSA"]},
    }
    ADAPTER.write_text(json.dumps(adapter, indent=2) + "\n", encoding="utf-8")
    print("Done. The accounts and passwords are in .env. Start the app with: scripts\\demo.cmd login")


def save_passwords(passwords: dict) -> None:
    path = ROOT / ".env"
    marker = "# Test accounts of the local realm (written by setup.py local): username=password"
    kept = path.read_text(encoding="utf-8-sig").split(marker)[0].rstrip()
    lines = [f"{username}={password}" for username, password in passwords.items()]
    path.write_text("\n".join([kept, "", marker, *lines, ""]), encoding="utf-8")


def approve_pending() -> None:
    """With governance on, a change applies only once its change request is authorized and committed."""
    for _ in range(8):
        pending = realm("GET", "/iga/change-requests?status=PENDING") or []
        pending = [c for c in pending if c["actionType"] not in NEVER_APPROVE]
        if not pending:
            return
        committed = 0
        for change in pending:
            base = f"/iga/change-requests/{change['id']}"
            realm("POST", base + "/authorize", body={}, allow=(409,))
            committed += realm("POST", base + "/commit", body={}, allow=(409, 412)) is not None
        print(f"  approved {committed} of {len(pending)} change requests")
        if not committed:
            break
    left = sorted({c["actionType"] for c in realm("GET", "/iga/change-requests?status=PENDING")})
    sys.exit(f"Some change requests cannot be approved: {left}")


def user(name: str) -> dict:
    found = realm("GET", "/users?" + urllib.parse.urlencode({"username": name, "exact": "true"}))
    if not found:
        sys.exit(f"Account {name} does not exist.")
    return found[0]


def is_linked(account: dict) -> bool:
    return bool((account.get("attributes") or {}).get("tideUserKey"))


def create() -> None:
    existing = admin("GET", f"/{REALM}", allow=(404,))
    if existing is None:
        create_realm()
    elif existing["attributes"].get("isIGAEnabled") != "true":
        sys.exit(f"Realm {REALM} is only half set up. Delete it in the TideCloak console and start again.")
    create_accounts()
    links()


def create_realm() -> None:
    print("Creating the realm")
    admin("POST", "", body=json.loads(REALM_FILE.read_text(encoding="utf-8")))

    # Tide gives no name or email, so Keycloak would stop every new user on an extra form.
    # Must happen before governance is on.
    flow = "/authentication/flows/first%20broker%20login/executions"
    review = next(e for e in realm("GET", flow) if e.get("providerId") == "idp-review-profile")
    config = {"alias": "review profile config", "config": {"update.profile.on.first.login": "off"}}
    if review.get("authenticationConfig"):
        realm("PUT", f"/authentication/config/{review['authenticationConfig']}", body=config)
    else:
        realm("POST", f"/authentication/executions/{review['id']}/config", body=config)

    print("Requesting the Tide licence")
    form = {"email": ENV["TIDE_LICENSE_EMAIL"], "isRagnarokEnabled": "true"}
    answer = realm("POST", "/vendorResources/setUpTideRealm", form=form)
    if "NEED_PAYMENT" in str(answer):
        sys.exit("Tide did not issue a free licence for this address (NEED_PAYMENT).")

    print("Turning on governance")
    settings = realm("GET")
    settings.setdefault("attributes", {})["iga.attestor"] = "tide"
    realm("PUT", body=settings)
    # This call can act as a switch, so it is made once and only when governance is off
    if str(realm("GET")["attributes"].get("isIGAEnabled", "")).lower() != "true":
        answer = realm("POST", "/tide-admin/toggle-iga", form={"isIGAEnabled": "true"})
        if not (isinstance(answer, dict) and answer.get("enabled") is True):
            sys.exit(f"Governance was not turned on: {str(answer)[:500]}")
    if realm("GET")["attributes"].get("iga.attestor") != "tide":
        sys.exit("Governance is on without Tide signatures.")
    approve_pending()


def create_accounts() -> None:
    print("Creating accounts")
    approve_pending()
    # The licence step makes email mandatory. The app does not need it, so do not collect or invent one.
    profile = realm("GET", "/users/profile")
    for attribute in profile["attributes"]:
        if attribute["name"] == "email":
            attribute.pop("required", None)
    realm("PUT", "/users/profile", body=profile)
    approve_pending()

    existing = {u["username"] for u in realm("GET", "/users")}
    for name, (first, last) in {ADMIN: ("Realm", "Administrator"), **SEATS}.items():
        if name in existing:
            continue
        account = {
            "username": name, "firstName": first, "lastName": last, "enabled": True,
            "attributes": {"tideInvitable": ["true"]},
        }
        if name == ADMIN:
            account["email"] = ENV["TIDE_LICENSE_EMAIL"]
        realm("POST", "/users", body=account)
    approve_pending()


def links() -> None:
    items = []
    for name in (ADMIN, *SEATS):
        account = user(name)
        if is_linked(account):
            items.append(f"<li>{name}: linked</li>")
            continue
        query = urllib.parse.urlencode({"userId": account["id"], "lifespan": 43200})
        link = realm("POST", f"/tideAdminResources/get-required-action-link?{query}", body=["link-tide-account-action"])
        items.append(f'<li><a href="{html.escape(link)}" target="_blank" rel="noreferrer">{name}</a></li>')
    INVITES.write_text(
        "<!doctype html><meta charset=utf-8><title>TideTreasury invites</title>"
        "<style>body{font:18px system-ui;margin:3rem;line-height:2}</style>"
        "<h1>Link one Tide account to each person</h1>"
        "<p>Use a different Tide username for each. Links last 12 hours.</p><ol>" + "".join(items) + "</ol>",
        encoding="utf-8",
    )
    print(f"Open {INVITES} in the browser and use each link once. Then run finish.")


def grant(name: str, path: str, role: dict) -> None:
    account = user(name)["id"]
    if all(r["name"] != role["name"] for r in realm("GET", f"/users/{account}/role-mappings{path}")):
        realm("POST", f"/users/{account}/role-mappings{path}", body=[role])


def finish() -> None:
    waiting = [name for name in (ADMIN, *SEATS) if not is_linked(user(name))]
    if waiting:
        sys.exit(f"Not linked yet: {', '.join(waiting)}. Open their invite links first.")
    approve_pending()

    print("Granting one seat to each person")
    for name in SEATS:
        grant(name, "/realm", realm("GET", f"/roles/{name}"))
    approve_pending()

    print("Signing the login settings")
    provider = realm("GET", "/identity-provider/instances/tide")
    provider["config"]["CustomAdminUIDomain"] = f"{URL}/realms/{REALM}/tide-console/"
    realm("PUT", "/identity-provider/instances/tide", body=provider)
    approve_pending()
    realm("POST", "/vendorResources/sign-idp-settings")

    client = realm("GET", f"/clients?clientId={CLIENT}")[0]["id"]
    query = f"clientId={client}&providerId=keycloak-oidc-keycloak-json"
    adapter = realm("GET", f"/vendorResources/get-installations-provider?{query}")
    if not adapter.get("jwk"):
        sys.exit("The exported settings have no realm key (jwk).")
    ADAPTER.write_text(json.dumps(adapter, indent=2) + "\n", encoding="utf-8")

    # Last: from here on, changes need this administrator's approval in the TideCloak console
    print("Handing the realm to its administrator")
    management = realm("GET", "/clients?clientId=realm-management")[0]["id"]
    grant(ADMIN, f"/clients/{management}", realm("GET", f"/clients/{management}/roles/tide-realm-admin"))
    time.sleep(1)
    approve_pending()
    INVITES.unlink(missing_ok=True)
    print("Done. public/tidecloak.json is ready. Start the backend with AUTH_MODE=tidecloak.")


if __name__ == "__main__":
    steps = {"create": create, "links": links, "finish": finish, "local": local}
    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        sys.exit(__doc__)
    steps[sys.argv[1]]()
