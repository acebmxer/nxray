"""Management access and sign-in security settings on the Switch-wide settings page: SSH and
Telnet, NX-API, password rules, sign-in logs, AAA and RADIUS lines, the terminal lines
(``line vty``, ``line console``), RADIUS dynamic authorization, role policies and the fabric
database servers (#162).

The commands come from ``show cli list recurse`` in configuration mode on cisco-25gb
(N9K-C92160YC-X, NX-OS 9.3(16), read 2026-12-13), each form with its ``no`` form. A line the
list gives no ``no`` form for (the NX-API certificate lines) cannot be removed. A key or
password typed here is sent as typed (``0``) or as the switch's own encrypted form (``6``, ``7``,
``10``), never shown back.

None of these lines was typed on a switch: the switch is in production and these lines decide
who may sign in and how NXray itself reaches it. Each that can lock people out or cut NXray off
carries a warning; a line the switch refuses is shown with the switch's own reason. Left out on
purpose: ``ssh port`` and the SSH host key (the SSH and certificates page), the options of each
command beyond its main form that are not built here (#175 lists them), ``user-jid <name>
password`` and ``crypto ca authenticate`` (they ask the person questions), and ``use-vrf
default`` of an AAA group (the AAA page offers Remove, which puts a group back to the default
VRF).

The lines beginning ``aaa``, ``radius-server`` or ``role`` are refused by NXray's broad role
(``port_changes._DENIED_CONFIG``), so the route refuses them earlier unless the stored admin login
is in use (``SIGN_IN_KEYS``, ``SIGN_IN_SCOPES``), with a sentence that says so.
"""

from __future__ import annotations

from collections.abc import Callable

from app.config_tools import config_sections
from app.protocols import Field, Instance, Scope, Setting, found_values
from app.protocols import choice_field as _pick
from app.protocols import number_field as _num
from app.switch_admin import BANNER_DELIMITER

# ---- fields ----------------------------------------------------------------------


def _secret(name: str, label: str, hint: str = "", optional: bool = False) -> Field:
    return Field(
        name,
        label,
        "secret",
        optional=optional,
        maximum=127,
        hint=hint or "Never shown back",
    )


def _check_any(*names: str) -> Callable[[dict[str, str]], None]:
    """A check that at least one of the named fields is filled in."""

    def check(values: dict[str, str]) -> None:
        if not any(values.get(name) for name in names):
            raise ValueError("fill in at least one of the values")

    return check


def _check_banner(values: dict[str, str]) -> None:
    if BANNER_DELIMITER in values["text"]:
        raise ValueError(f'the banner cannot contain "{BANNER_DELIMITER}"')


_TLS_WORDS = ("TLSv1", "TLSv1.1", "TLSv1.2", "TLSv1.3")


def _check_tls_protocols(values: dict[str, str]) -> None:
    """The protocol versions NX-API may use, written as the switch writes them."""
    words = values["protocols"].split()
    if not words or any(word not in _TLS_WORDS for word in words) or len(set(words)) < len(words):
        raise ValueError("Protocols are some of " + " ".join(_TLS_WORDS) + ", each once")


def _check_both_or_neither(first: str, second: str, label: str) -> Callable[[dict[str, str]], None]:
    def check(values: dict[str, str]) -> None:
        if bool(values.get(first)) != bool(values.get(second)):
            raise ValueError(f"{label}: fill in both or neither")

    return check


def _check_shared_secret(values: dict[str, str]) -> None:
    if bool(values["user"]) != bool(values["password"]) or bool(values["password"]) != bool(
        values["passtype"]
    ):
        raise ValueError("User, password type and password go together: fill in all or none")


# ---- flat settings ---------------------------------------------------------------

SSH_GROUP = "SSH and Telnet"
NXAPI_GROUP = "NX-API"
PASSWORD_GROUP = "Passwords and sign-in rules"
AAA_GROUP = "AAA and RADIUS"
KEYS_GROUP = "Key chains"
OTHER_GROUP = "Other security"

_SSH = (
    Setting(
        "ssh_cipher_mode",
        "SSH weak ciphers",
        "ssh cipher-mode weak",
        group=SSH_GROUP,
        help="Set lets the SSH server use the older, weaker ciphers too. Remove goes back to "
        "the strong ones only.",
        warning="Weak ciphers are easier to break: turn this on only for an SSH client that "
        "cannot use the strong ones.",
    ),
    Setting(
        "ssh_ciphers",
        "SSH ciphers",
        "ssh ciphers {cipher}",
        (_pick("cipher", "Cipher", ("all", "aes256-gcm")),),
        group=SSH_GROUP,
        help="Which ciphers the SSH server offers. Remove turns the one picked off again.",
        warning="An SSH client that cannot use what is left cannot sign in.",
    ),
    Setting(
        "ssh_kexalgos",
        "SSH key exchange algorithms",
        "ssh kexalgos {algorithm}",
        (_pick("algorithm", "Algorithm", ("all", "ecdh-sha2-nistp384")),),
        group=SSH_GROUP,
        help="Which key exchange algorithms the SSH server offers. Remove turns the one "
        "picked off again.",
        warning="An SSH client that cannot use what is left cannot sign in.",
    ),
    Setting(
        "ssh_keytypes",
        "SSH host key types",
        "ssh keytypes {keytype}",
        (_pick("keytype", "Key types", ("all",)),),
        group=SSH_GROUP,
        help="Which host key types the SSH server offers. Remove turns it off again.",
    ),
    Setting(
        "ssh_macs",
        "SSH message authentication codes",
        "ssh macs {mac}",
        (_pick("mac", "Codes", ("all",)),),
        group=SSH_GROUP,
        help="Which message authentication codes the SSH server offers. Remove turns it off again.",
        warning="An SSH client that cannot use what is left cannot sign in.",
    ),
    Setting(
        "ssh_idle",
        "SSH idle timeout",
        "ssh idle-timeout {seconds}[ keepalive-count {count}]",
        (
            _num("seconds", "Seconds", 0, None, "How long a session may sit unused"),
            _num("count", "Keepalive count", 0, None, "Optional", optional=True),
        ),
        no_line="no ssh idle-timeout",
        group=SSH_GROUP,
        help="An SSH session left unused for this long is closed.",
    ),
    Setting(
        "ssh_login_attempts",
        "SSH sign-in attempts",
        "ssh login-attempts {attempts}",
        (_num("attempts", "Attempts", 1, 10),),
        no_line="no ssh login-attempts",
        group=SSH_GROUP,
        help="How many wrong passwords an SSH session may try before it is closed.",
    ),
    Setting(
        "ssh_login_grace",
        "SSH sign-in time",
        "ssh login-gracetime {seconds}",
        (_num("seconds", "Seconds", 0, None, "How long a person has to sign in"),),
        no_line="no ssh login-gracetime",
        group=SSH_GROUP,
    ),
    Setting(
        "ssh_rekey",
        "SSH key renewal",
        "ssh rekey max-data {data} max-time {time}",
        (
            Field("data", "After this much data", "name", hint="A size such as 1G"),
            Field("time", "Or after this long", "name", hint="A time such as 1H"),
        ),
        no_line="no ssh rekey max-data {data} max-time {time}",
        group=SSH_GROUP,
        help="How much data or how long an SSH session runs before its keys are made again. "
        "Remove needs the same two values.",
    ),
    Setting(
        "telnet_login_attempts",
        "Telnet sign-in attempts",
        "telnet login-attempts {attempts}",
        (_num("attempts", "Attempts", 1, 10),),
        no_line="no telnet login-attempts",
        group=SSH_GROUP,
        help="How many wrong passwords a Telnet session may try before it is closed.",
    ),
)

_NXAPI_WARNING = (
    "NXray reads and changes the switch over NX-API. A wrong value here, or turning off the "
    "listener NXray uses, cuts NXray off until someone fixes it on the switch's command line."
)

_NXAPI = (
    Setting(
        "nxapi_http",
        "NX-API over HTTP",
        "nxapi http port {port}",
        (_num("port", "Port", 1, 65535, "Usually 80"),),
        no_line="no nxapi http",
        group=NXAPI_GROUP,
        help="Set turns the plain-text listener on at this port; Remove turns it off.",
        warning=_NXAPI_WARNING,
    ),
    Setting(
        "nxapi_https",
        "NX-API over HTTPS",
        "nxapi https port {port}",
        (_num("port", "Port", 1, 65535, "Usually 443"),),
        no_line="no nxapi https",
        group=NXAPI_GROUP,
        help="Set turns the encrypted listener on at this port; Remove turns it off.",
        warning=_NXAPI_WARNING,
    ),
    Setting(
        "nxapi_idle",
        "NX-API idle timeout",
        "nxapi idle-timeout {minutes}",
        (_num("minutes", "Minutes", 1, 1440),),
        no_line="no nxapi idle-timeout {minutes}",
        group=NXAPI_GROUP,
        help="An NX-API session unused for this long ends. Remove needs the same number.",
    ),
    Setting(
        "nxapi_ssl_ciphers",
        "NX-API weak ciphers",
        "nxapi ssl ciphers weak",
        group=NXAPI_GROUP,
        help="Set lets NX-API use the older, weaker ciphers too.",
    ),
    Setting(
        "nxapi_ssl_protocols",
        "NX-API TLS versions",
        "nxapi ssl protocols {protocols}",
        (
            Field(
                "protocols",
                "Versions",
                "text",
                maximum=60,
                hint="Some of " + " ".join(_TLS_WORDS) + ", separated by spaces",
                placeholder="TLSv1.2 TLSv1.3",
            ),
        ),
        no_line="no nxapi ssl protocols",
        group=NXAPI_GROUP,
        check=_check_tls_protocols,
        warning=_NXAPI_WARNING,
    ),
    Setting(
        "nxapi_use_vrf",
        "NX-API VRF",
        "nxapi use-vrf {vrf}",
        (Field("vrf", "VRF", "name", hint="default, management or another VRF"),),
        no_line="no nxapi use-vrf {vrf}",
        group=NXAPI_GROUP,
        help="The VRF NX-API listens in. Remove needs the same VRF.",
        warning="NX-API listens in the VRF given and no longer in the one it had: NXray, "
        "reaching the switch in the old one, loses it.",
    ),
    Setting(
        "nxapi_cert_file",
        "NX-API certificate file",
        "nxapi certificate httpscrt certfile {file}",
        (Field("file", "Certificate file", "uri", hint="Such as bootflash:nxapi.crt"),),
        removable=False,
        group=NXAPI_GROUP,
        help="The certificate NX-API shows. The file must be on the switch (Files page).",
    ),
    Setting(
        "nxapi_cert_key",
        "NX-API key file",
        "nxapi certificate httpskey keyfile {file}[ password {password}]",
        (
            Field("file", "Key file", "uri", hint="Such as bootflash:nxapi.key"),
            _secret("password", "Key password", "Only if the key file has one", optional=True),
        ),
        removable=False,
        group=NXAPI_GROUP,
        help="The key that goes with the certificate. The file must be on the switch.",
    ),
    Setting(
        "nxapi_cert_enable",
        "Use the NX-API certificate",
        "nxapi certificate enable",
        removable=False,
        group=NXAPI_GROUP,
        help="Makes NX-API show the certificate and key given above.",
        warning="A certificate or key file that does not match makes HTTPS fail, and NXray "
        "with it.",
    ),
    Setting(
        "nxapi_client_cert",
        "NX-API client certificates",
        "nxapi client certificate authentication[ {mode}]",
        (
            Field(
                "mode",
                "Mode",
                "choice",
                choices=("optional", "strict", "two-step"),
                optional=True,
                hint="Empty: the switch's default",
            ),
        ),
        no_line="no nxapi client certificate authentication",
        group=NXAPI_GROUP,
        help="Whether a client must show a certificate to use NX-API.",
        warning="With strict, NX-API refuses a client without a certificate the switch "
        "trusts, NXray included.",
    ),
)

_PASSWORDS = (
    Setting(
        "password_prompt_username",
        "Ask for the user name again after a failed password",
        "password prompt username",
        group=PASSWORD_GROUP,
    ),
    Setting(
        "password_secure_mode",
        "Password secure mode",
        "password secure-mode",
        group=PASSWORD_GROUP,
        help="Stricter rules for the passwords of the switch's own accounts.",
    ),
    Setting(
        "password_strength",
        "Password strength check",
        "password strength-check",
        group=PASSWORD_GROUP,
        help="Refuses a new password that is easy to guess. On from the start.",
    ),
    Setting(
        "passphrase_length",
        "Password length",
        "userpassphrase[ min-length {min_length}][ max-length {max_length}]",
        (
            _num("min_length", "Shortest", 4, 127, optional=True),
            _num("max_length", "Longest", 80, 127, optional=True),
        ),
        no_line="no userpassphrase length",
        group=PASSWORD_GROUP,
        check=_check_any("min_length", "max_length"),
        help="How short and how long a password of the switch's own accounts may be.",
    ),
    Setting(
        "passphrase_times",
        "Password life",
        "userpassphrase[ default-lifetime {lifetime}][ default-warntime {warntime}]"
        "[ default-gracetime {gracetime}]",
        (
            _num("lifetime", "Lifetime (days)", 0, None, "How long a password lasts", True),
            _num("warntime", "Warning (days)", 0, None, "Warned this long before it ends", True),
            _num("gracetime", "Grace (days)", 0, None, "Still works this long after it ends", True),
        ),
        no_line="no userpassphrase timevalues",
        group=PASSWORD_GROUP,
        check=_check_any("lifetime", "warntime", "gracetime"),
        help="When the switch's own accounts' passwords end, and the warning and grace around "
        "that. Remove puts all three back to the switch's own.",
    ),
    Setting(
        "user_max_logins",
        "Sign-ins at once per account",
        "user max-logins {logins}",
        (_num("logins", "Sign-ins", 1, 7),),
        no_line="no user max-logins",
        group=PASSWORD_GROUP,
        help="How many sessions one account may have open at the same time.",
        warning="NXray signs in with its own account too: set it to at least 2.",
    ),
    Setting(
        "login_success_log",
        "Log successful sign-ins",
        "login on-success log",
        group=PASSWORD_GROUP,
    ),
    Setting(
        "login_failure_log",
        "Log failed sign-ins",
        "login on-failure log",
        group=PASSWORD_GROUP,
    ),
    Setting(
        "banner_exec",
        "Banner after sign-in",
        "banner exec " + BANNER_DELIMITER + "{text}" + BANNER_DELIMITER,
        (
            Field(
                "text",
                "Text",
                "text",
                maximum=200,
                hint=f'One line, up to 200 characters, without "{BANNER_DELIMITER}"',
                placeholder="Authorized access only",
            ),
        ),
        no_line="no banner exec",
        group=PASSWORD_GROUP,
        check=_check_banner,
        help="Shown after a person has signed in. The one before sign-in is on the Switch "
        "admin page.",
    ),
)

_KEY_TYPES = ("0", "7")

_AAA = (
    Setting(
        "aaa_rejected",
        "Ban after rejected sign-ins",
        "aaa authentication rejected {attempts} in {seconds} ban {ban}",
        (
            _num("attempts", "Rejected attempts", 1, 65535),
            _num("seconds", "Within (seconds)", 1, 65535),
            _num("ban", "Ban for (seconds)", 1, 65535),
        ),
        no_line="no aaa authentication rejected",
        group=AAA_GROUP,
        help="After this many rejected sign-ins within the time, the account is refused for "
        "a while.",
        warning="NXray's own account is banned too if it is refused that many times.",
    ),
    Setting(
        "aaa_bypass",
        "Account that skips AAA",
        "aaa bypass-user {user}[ {authorization}][ {accounting}]",
        (
            Field("user", "Account", "account"),
            Field("authorization", "Skip authorization", "flag", choices=("authorization",)),
            Field("accounting", "Skip accounting", "flag", choices=("accounting",)),
        ),
        no_line="no aaa bypass-user {user}",
        group=AAA_GROUP,
        help="This account is not sent to the AAA servers for what is ticked (nothing ticked: "
        "for everything).",
    ),
    Setting(
        "radius_directed",
        "RADIUS directed requests",
        "radius-server directed-request",
        group=AAA_GROUP,
        help="Lets a person choose the RADIUS server at sign-in (user@server).",
    ),
    Setting(
        "radius_authenticator",
        "RADIUS message authenticator",
        "radius-server attribute message-authenticator",
        group=AAA_GROUP,
    ),
    Setting(
        "radius_key_enc",
        "RADIUS key, encrypted",
        "radius-server key {keytype} {key}",
        (
            _pick("keytype", "Form", ("6", "7"), "As the switch encrypts it: 6 or 7"),
            _secret("key", "Key", "The encrypted text"),
        ),
        no_line="no radius-server key",
        group=AAA_GROUP,
        help="The key shared with every RADIUS server that has none of its own, given in the "
        "switch's own encrypted form. The page for a key typed in the clear is AAA.",
    ),
    Setting(
        "radius_test_user",
        "RADIUS test account",
        "radius-server test username {username}[ idle-time {idle}]",
        (
            Field("username", "User name", "account"),
            _num("idle", "Test every (minutes)", 0, None, optional=True),
        ),
        no_line="no radius-server test username {username}",
        group=AAA_GROUP,
        help="The account the switch asks each RADIUS server to check to see if it is up.",
    ),
    Setting(
        "radius_test_login",
        "RADIUS test account with its password",
        "radius-server test username {username} password {passtype} {password}[ idle-time {idle}]",
        (
            Field("username", "User name", "account"),
            _pick("passtype", "Password form", _KEY_TYPES, "0: typed here, 7: encrypted"),
            _secret("password", "Password"),
            _num("idle", "Test every (minutes)", 0, None, optional=True),
        ),
        no_line="no radius-server test username {username} password {passtype} {password}",
        group=AAA_GROUP,
        help="Remove needs the same account and password.",
    ),
    Setting(
        "radius_test_password",
        "RADIUS test password",
        "radius-server test password {passtype} {password}[ idle-time {idle}]",
        (
            _pick("passtype", "Password form", _KEY_TYPES, "0: typed here, 7: encrypted"),
            _secret("password", "Password"),
            _num("idle", "Test every (minutes)", 0, None, optional=True),
        ),
        no_line="no radius-server test password {passtype} {password}",
        group=AAA_GROUP,
        help="The password of the test account, apart from its name. Remove needs the same "
        "password and form.",
    ),
    Setting(
        "radius_test_idle",
        "RADIUS test interval",
        "radius-server test idle-time {idle}",
        (_num("idle", "Minutes", 0, None),),
        no_line="no radius-server test idle-time {idle}",
        group=AAA_GROUP,
        help="How often the switch tests each RADIUS server. Remove needs the same number.",
    ),
    Setting(
        "role_feature_group",
        "Feature group for roles",
        "role feature-group name {name}",
        (Field("name", "Name", "name"),),
        group=AAA_GROUP,
        help="A named set of features a role's rules can allow or refuse at once.",
    ),
)

_OTHER = (
    Setting(
        "macsec_psk_no_show",
        "Hide MACsec key chain keys",
        "key-chain macsec-psk no-show",
        group=KEYS_GROUP,
        help="Keeps the keys of MACsec key chains out of the configuration display.",
    ),
    Setting(
        "tunnelencrypt_psk_no_show",
        "Hide tunnel encryption key chain keys",
        "key-chain tunnelencrypt-psk no-show",
        group=KEYS_GROUP,
        help="Keeps the keys of tunnel encryption key chains out of the configuration display.",
    ),
    Setting(
        "cts_enable",
        "Cisco TrustSec",
        "cts enable",
        group=OTHER_GROUP,
        help="Turns TrustSec on for the switch.",
    ),
)

_LOCAL = "Local accounts"
_ACCOUNT = Field("name", "Account", "account", hint="An account made on the switch")


def _check_key_size(values: dict[str, str]) -> None:
    low, high = (1024, 2048) if values["type"] == "rsa" else (256, 521)
    bits = values.get("bits")
    if bits and not low <= int(bits) <= high:
        raise ValueError(f"a {values['type']} key is {low} to {high} bits")


_ACCOUNTS = (
    Setting(
        "aaa_login_method",
        "Sign-in methods the switch accepts",
        "aaa authentication login {method}",
        (
            _pick(
                "method",
                "Method",
                (
                    "ascii-authentication",
                    "chap enable",
                    "mschap enable",
                    "mschapv2 enable",
                    "invalid-username-log",
                ),
                "Remove turns the one picked off again",
            ),
        ),
        group=AAA_GROUP,
        help="Which password exchanges the switch takes at sign-in (ASCII authentication "
        "for TACACS+, CHAP, MS-CHAP and MS-CHAPv2 for RADIUS), and whether a sign-in with a "
        "name that does not exist is logged.",
    ),
    Setting(
        "username_expire",
        "Account expiry date",
        "username {name} expire {date}",
        (
            _ACCOUNT,
            Field("date", "Date", "text", hint="As the switch writes it: 2027-12-31"),
        ),
        no_line="no username {name} expire",
        group=_LOCAL,
        help="After this date the account no longer signs in.",
    ),
    Setting(
        "username_shell",
        "Account's command shell",
        "username {name} shelltype {shell}",
        (_ACCOUNT, _pick("shell", "Shell", ("bash", "vsh"), "vsh is the switch's own CLI")),
        no_line="no username {name} shelltype",
        group=_LOCAL,
        help="The shell the account lands in when it signs in over SSH.",
    ),
    Setting(
        "username_passphrase",
        "Account's password lifetime",
        "username {name} passphrase[ lifetime {lifetime}][ warntime {warntime}]"
        "[ gracetime {gracetime}]",
        (
            _ACCOUNT,
            _num("lifetime", "Lifetime (days)", 0, None, "How long a password lasts", True),
            _num("warntime", "Warning (days)", 0, None, "Warned this long before it ends", True),
            _num("gracetime", "Grace (days)", 0, None, "Still works this long after it ends", True),
        ),
        removable=False,
        check=_check_any("lifetime", "warntime", "gracetime"),
        group=_LOCAL,
        help="How long this account's password lasts, when it is warned and how long it "
        "still works after. The next form takes them away again.",
    ),
    Setting(
        "username_passphrase_remove",
        "Account's password lifetime: take away",
        "username {name} passphrase",
        (
            _ACCOUNT,
            Field("lifetime", "The lifetime", "flag", choices=("lifetime",)),
            Field("warntime", "The warning", "flag", choices=("warntime",)),
            Field("gracetime", "The grace", "flag", choices=("gracetime",)),
        ),
        no_line="no username {name} passphrase[ {lifetime}][ {warntime}][ {gracetime}]",
        settable=False,
        check=_check_any("lifetime", "warntime", "gracetime"),
        group=_LOCAL,
        help="Tick what to take away: the account then follows the switch-wide rule again.",
    ),
    Setting(
        "username_sshkey_file",
        "Account's SSH key, from a file",
        "username {name} sshkey file {file}",
        (_ACCOUNT, Field("file", "File", "uri", hint="A public key file: bootflash:key.pub")),
        no_line="no username {name} sshkey file {file}",
        group=_LOCAL,
        help="The account signs in over SSH with the public key in this file.",
    ),
    Setting(
        "username_ssh_cert",
        "Account's SSH certificate name",
        "username {name} ssh-cert-dn {dn} {type}",
        (
            _ACCOUNT,
            Field("dn", "Distinguished name", "account"),
            _pick("type", "Key type", ("rsa", "ecdsa")),
        ),
        no_line="no username {name} ssh-cert-dn {dn} {type}",
        group=_LOCAL,
        help="The account signs in with an SSH certificate whose subject has this name.",
    ),
    Setting(
        "username_keypair",
        "Make the account's SSH key pair",
        "username {name} keypair generate {type}[ {bits}][ {force}]",
        (
            _ACCOUNT,
            _pick("type", "Key type", ("ecdsa", "rsa")),
            Field(
                "bits",
                "Bits",
                "int",
                256,
                2048,
                optional=True,
                hint="rsa 1024 to 2048, ecdsa 256 to 521",
            ),
            Field("force", "Replace an existing pair", "flag", choices=("force",)),
        ),
        no_line="no username {name} keypair generate",
        group=_LOCAL,
        check=_check_key_size,
        help="The key pair is made on the switch. Force replaces one that is already there.",
    ),
    Setting(
        "username_keypair_export",
        "Export the account's SSH key pair",
        "username {name} keypair export {file} {type}[ {force}]",
        (
            _ACCOUNT,
            Field("file", "File", "uri", hint="Where the key pair is written"),
            _pick("type", "Key type", ("rsa", "ecdsa")),
            Field("force", "Replace the file", "flag", choices=("force",)),
        ),
        removable=False,
        group=_LOCAL,
        warning="The file holds the account's private key. Keep it where only you can read it.",
        help="Writes the account's key pair to a file.",
    ),
    Setting(
        "username_keypair_import",
        "Import the account's SSH key pair",
        "username {name} keypair import {file} {type}[ {force}]",
        (
            _ACCOUNT,
            Field("file", "File", "uri", hint="The file the key pair is read from"),
            _pick("type", "Key type", ("rsa", "ecdsa")),
            Field("force", "Replace the pair the account has", "flag", choices=("force",)),
        ),
        removable=False,
        group=_LOCAL,
        help="Reads the account's key pair from a file.",
    ),
    Setting(
        "username_remove_force",
        "Remove an account (force)",
        "username {name}",
        (_ACCOUNT,),
        no_line="no username {name} force",
        settable=False,
        group=_LOCAL,
        warning="Never remove the account NXray signs in to the switch with: NXray could not "
        "reach the switch again.",
        help="Removes the account even when it is signed in.",
    ),
)

ACCESS_SETTINGS = (*_SSH, *_NXAPI, *_PASSWORDS, *_AAA, *_ACCOUNTS, *_OTHER)

# The lines the broad role refuses (``aaa``, ``radius-server``, ``role``): they need the stored
# admin login.
SIGN_IN_KEYS = frozenset(s.key for s in (*_AAA, *_ACCOUNTS))

# ---- scopes at one fixed place --------------------------------------------------------

_ACL = Field("acl", "Access list", "name", hint="An IPv4 or IPv6 ACL of the switch")
_DIRECTION = _pick("direction", "Direction", ("in", "out"))


def _line_scope(
    key: str, label: str, enter: str, help: str, settings: tuple[Setting, ...]
) -> Scope:
    return Scope(key=key, label=label, ident=(), enter=(enter,), help=help, settings=settings)


_TIMEOUT = Setting(
    "exec_timeout",
    "Idle timeout",
    "exec-timeout {minutes}",
    (_num("minutes", "Minutes", 0, None, "0 never ends a session"),),
    no_line="no exec-timeout",
    group="Sessions",
    help="A session left unused for this long is closed.",
)

_LINE_VTY = _line_scope(
    "line_vty",
    "Terminal lines (SSH and Telnet sessions)",
    "line vty",
    "Settings of every SSH and Telnet session.",
    (
        _TIMEOUT,
        Setting(
            "absolute_timeout",
            "Longest session",
            "absolute-timeout {minutes}",
            (_num("minutes", "Minutes", 0, None, "0 never ends a session"),),
            no_line="no absolute-timeout",
            group="Sessions",
            help="A session is closed after this long, however busy.",
        ),
        Setting(
            "logout_warning",
            "Warning before logout",
            "logout-warning {seconds}",
            (_num("seconds", "Seconds", 0, None),),
            no_line="no logout-warning",
            group="Sessions",
            help="How long before an idle or timed-out session ends the person is warned.",
        ),
        Setting(
            "session_limit",
            "Sessions at once",
            "session-limit {sessions}",
            (_num("sessions", "Sessions", 1, 64),),
            no_line="no session-limit",
            group="Sessions",
            warning="NXray's SSH sessions (backups, installs, files) count too.",
        ),
        Setting(
            "access_class",
            "Who may sign in (access list)",
            "access-class {acl} {direction}",
            (_ACL, _DIRECTION),
            no_line="no access-class {acl} {direction}",
            group="Access lists",
            help="Only addresses the ACL permits may open a session. Remove needs the same "
            "ACL and direction.",
            warning="An ACL that does not permit NXray's address stops NXray's SSH sessions.",
        ),
        Setting(
            "ip_access_class",
            "Who may sign in (IPv4 access list)",
            "ip access-class {acl} {direction}",
            (_ACL, _DIRECTION),
            no_line="no ip access-class {acl} {direction}",
            group="Access lists",
            help="Remove needs the same ACL and direction.",
            warning="An ACL that does not permit NXray's address stops NXray's SSH sessions.",
        ),
        Setting(
            "ipv6_access_class",
            "Who may sign in (IPv6 access list)",
            "ipv6 access-class {acl} {direction}",
            (_ACL, _DIRECTION),
            no_line="no ipv6 access-class {acl} {direction}",
            group="Access lists",
            help="Remove needs the same ACL and direction.",
        ),
    ),
)

_LINE_CONSOLE = _line_scope(
    "line_console",
    "Console line (the serial port)",
    "line console",
    "Settings of the switch's serial console.",
    (
        _TIMEOUT,
        Setting(
            "console_databits",
            "Data bits",
            "databits {bits}",
            (_num("bits", "Bits", 5, 8),),
            no_line="no databits {bits}",
            group="Serial port",
            help="Remove needs the same number.",
            warning="A terminal set to other values than the switch's cannot read the console.",
        ),
        Setting(
            "console_parity",
            "Parity",
            "parity {parity}",
            (_pick("parity", "Parity", ("none", "even", "odd")),),
            no_line="no parity {parity}",
            group="Serial port",
            help="Remove needs the same parity.",
            warning="A terminal set to other values than the switch's cannot read the console.",
        ),
        Setting(
            "console_stopbits",
            "Stop bits",
            "stopbits {bits}",
            (_pick("bits", "Bits", ("1",)),),
            no_line="no stopbits {bits}",
            group="Serial port",
        ),
        Setting(
            "console_width",
            "Screen width",
            "terminal width {columns}",
            (_num("columns", "Columns", 24, 511),),
            removable=False,
            group="Serial port",
            help="How wide the console's screen is.",
        ),
    ),
)

_MGMT0 = _line_scope(
    "mgmt0",
    "Management port (mgmt0)",
    "interface mgmt0",
    "Settings of the management port that no other page changes.",
    (
        Setting(
            "mgmt_arp_timeout",
            "ARP entry lifetime",
            "ip arp timeout {seconds}",
            (_num("seconds", "Seconds", 60, 28800, "Default 1500"),),
            no_line="no ip arp timeout",
            group="ARP",
        ),
    ),
)

_DA_RADIUS = _line_scope(
    "da_radius",
    "RADIUS dynamic authorization",
    "aaa server radius dynamic-author",
    "Lets a RADIUS server change or end a person's session (change of authorization).",
    (
        Setting(
            "da_port",
            "Listening port",
            "port {port}",
            (_num("port", "Port", 1, 65535),),
            no_line="no port",
            group="Dynamic authorization",
        ),
        Setting(
            "da_server_key",
            "Key for every server",
            "server-key {keytype} {key}",
            (
                _pick("keytype", "Form", _KEY_TYPES, "0: typed here, 7: encrypted"),
                _secret("key", "Key"),
            ),
            no_line="no server-key",
            group="Dynamic authorization",
        ),
        Setting(
            "da_client",
            "Server that may send changes",
            "client {host}[ vrf {vrf}][ server-key {keytype} {key}]",
            (
                Field("host", "Server", "host", placeholder="192.0.2.10"),
                Field("vrf", "VRF", "name", optional=True, hint="Empty: the default VRF"),
                Field(
                    "keytype",
                    "Key form",
                    "choice",
                    choices=_KEY_TYPES,
                    optional=True,
                    hint="0: typed here, 7: encrypted",
                ),
                _secret("key", "Key", "Empty: the key for every server", optional=True),
            ),
            no_line="no client {host}[ vrf {vrf}]",
            group="Dynamic authorization",
            check=_check_both_or_neither("keytype", "key", "Key"),
            help="Remove needs the same server and VRF.",
        ),
    ),
)

# ---- scopes of a named place ---------------------------------------------------------------

_ROLE = Scope(
    key="role",
    label="Role policy",
    ident=(Field("name", "Role", "name"),),
    enter=("role name {name}",),
    help="What a role may do with VLANs and VRFs the rules do not list.",
    settings=(
        Setting(
            "vlan_policy",
            "Deny every VLAN not listed",
            "vlan policy deny",
            group="Policies",
            help="Set makes the role refuse every VLAN its rules do not permit.",
            warning="NXray's own role names the VLANs it may change: changing it can stop NXray.",
        ),
        Setting(
            "rule_oid",
            "Rule on an SNMP object",
            "rule {number} {action} {access} oid {oid}",
            (
                Field("number", "Rule number", "int", 1, 256),
                _pick("action", "Action", ("permit", "deny")),
                _pick("access", "Access", ("read", "read-write")),
                Field("oid", "SNMP object", "oid", hint="Dotted numbers: 1.3.6.1.2.1.2.2.1.10"),
            ),
            no_line="no rule {number}",
            group="Rules",
            help="Lets the role read or change this SNMP object, or refuses it. Remove takes "
            "the rule away by its number.",
            warning="NXray's own role is made of rules: changing it can stop NXray.",
        ),
        Setting(
            "vrf_policy",
            "Deny every VRF not listed",
            "vrf policy deny",
            group="Policies",
            help="Set makes the role refuse every VRF its rules do not permit.",
            warning="NXray's own role names the VRFs it may change: changing it can stop NXray.",
        ),
    ),
)

DATABASE_TYPES = ("network", "profile", "cabling", "partition", "host", "bl-dci")
_DBTYPE = Field("dbtype", "Database type", "choice", choices=DATABASE_TYPES)
_ADDRESS = (
    Field("ip", "Server address", "ip", optional=True, hint="Either this or the name below"),
    Field("host", "Server name", "domain", optional=True, hint="Either this or the address"),
    Field("port", "Port", "int", 1, 65535, optional=True),
    Field("vrf", "VRF", "name", optional=True, hint="Empty: the default VRF"),
)
_SERVER = "server protocol {protocol}[ ip {ip}][ host {host}][ port {port}][ vrf {vrf}]"
_PASS_TYPES = _KEY_TYPES
_KEY_TYPE_ONE = Field("key_type", "Key type 1", "flag", choices=("key-type 1",))


def _fabric_scope(protocol: str, label: str, settings: tuple[Setting, ...]) -> Scope:
    """A fabric database's server for one protocol (LDAP, XMPP). Added where the switch has
    the fabric database feature on; a switch without it refuses the lines."""
    return Scope(
        key=f"fabric_{protocol}",
        label=label,
        ident=(_DBTYPE, *_ADDRESS),
        enter=("fabric database type {dbtype}", _SERVER.replace("{protocol}", protocol)),
        create=True,
        create_label=f"Add a {protocol.upper()} server",
        delete=(
            "fabric database type {dbtype}",
            "no " + _SERVER.replace("{protocol}", protocol),
        ),
        help="A server the fabric database reads from. The fabric database feature must be "
        "on (Features page); a switch without it refuses these lines.",
        settings=settings,
    )


_FABRIC_LDAP = _fabric_scope(
    "ldap",
    "Fabric database LDAP server",
    (
        Setting(
            "db_table",
            "Table",
            "db-table {table}[ {key_type}]",
            (Field("table", "Table", "name"), _KEY_TYPE_ONE),
            no_line="no db-table {table}",
            group="Database",
            help="Remove needs the same table.",
        ),
        Setting(
            "db_security_user",
            "Account for the database",
            "db-security user {user} password {passtype} {password}",
            (
                Field("user", "User", "account"),
                _pick("passtype", "Password form", _PASS_TYPES, "0: typed here, 7: encrypted"),
                _secret("password", "Password"),
            ),
            no_line="no db-security user {user}",
            group="Database",
            help="Remove needs the same account.",
        ),
    ),
)

_FABRIC_XMPP = _fabric_scope(
    "xmpp",
    "Fabric database XMPP server",
    (
        Setting(
            "db_jid",
            "Database JID",
            "db-jid {jid}[ {key_type}]",
            (Field("jid", "JID", "account"), _KEY_TYPE_ONE),
            no_line="no db-jid {jid}",
            group="Database",
            help="Remove needs the same JID.",
        ),
        Setting(
            "user_jid",
            "User JID",
            "user-jid {jid} password {passtype} {password}",
            (
                Field("jid", "JID", "account"),
                _pick("passtype", "Password form", _PASS_TYPES, "0: typed here, 7: encrypted"),
                _secret("password", "Password"),
            ),
            no_line="no user-jid {jid} password {passtype} {password}",
            group="Database",
            help="Remove needs the same password and form.",
        ),
    ),
)

_FABRIC_RADIUS = Scope(
    key="fabric_radius",
    label="Fabric database RADIUS server",
    ident=(_DBTYPE, Field("group", "RADIUS group", "name")),
    enter=("fabric database type {dbtype}", "server protocol radius group {group}"),
    create=True,
    create_label="Add a RADIUS server group",
    delete=("fabric database type {dbtype}", "no server protocol radius group {group}"),
    help="A RADIUS group the fabric database reads from. The fabric database feature must be "
    "on (Features page); a switch without it refuses these lines.",
    settings=(
        Setting(
            "shared_secret",
            "Shared secret",
            "shared-secret[ {keytype}] {secret}[ user {user} password {passtype} {password}]",
            (
                Field(
                    "keytype",
                    "Secret form",
                    "choice",
                    choices=("7", "10"),
                    optional=True,
                    hint="Empty: typed here; 7 or 10: as the switch encrypts it",
                ),
                _secret("secret", "Secret"),
                Field("user", "Test user", "account", optional=True),
                Field(
                    "passtype",
                    "Test password form",
                    "choice",
                    choices=_PASS_TYPES,
                    optional=True,
                    hint="0: typed here, 7: encrypted",
                ),
                _secret("password", "Test password", optional=True),
            ),
            no_line="no shared-secret[ {keytype}] {secret}",
            group="Server",
            check=_check_shared_secret,
            help="Remove needs the same secret and form.",
        ),
    ),
)

FABRIC_SCOPES = (_FABRIC_LDAP, _FABRIC_XMPP, _FABRIC_RADIUS)
SIGN_IN_SCOPES = frozenset({"da_radius", "role"})
ACCESS_SCOPES = (_LINE_VTY, _LINE_CONSOLE, _MGMT0, _DA_RADIUS, _ROLE, *FABRIC_SCOPES)

# ---- reading the places back --------------------------------------------------------------


def access_instances(config: str | None) -> tuple[Instance, ...]:
    """The fixed places (terminal lines, mgmt0, dynamic authorization) that ``config``
    (``show running-config`` text; None: not read) has lines for, with the settings they have,
    then each role. A place with nothing set is not listed: its form is shown without values."""
    sections = config_sections(config or "")
    instances: list[Instance] = []
    for scope in ACCESS_SCOPES:
        if scope.ident:
            continue
        for header, kids in sections:
            if header == scope.enter[0]:
                instances.append(
                    Instance(scope.key, {}, scope.label, (), found_values(scope.settings, kids))
                )
    for header, kids in sections:
        if header.startswith("role name "):
            name = header.removeprefix("role name ").strip()
            instances.append(
                Instance(
                    "role", {"name": name}, f"Role {name}", (), found_values(_ROLE.settings, kids)
                )
            )
    return tuple(instances)


def fabric_instances(config: str | None) -> tuple[Instance, ...]:
    """Each server of the fabric databases in ``config``: LDAP and XMPP servers by address or
    name, RADIUS groups, with the settings under them."""
    instances: list[Instance] = []
    for header, kids in config_sections(config or ""):
        if not header.startswith("fabric database type "):
            continue
        dbtype = header.removeprefix("fabric database type ").strip()
        servers: list[tuple[str, list[str]]] = []
        for line in kids:
            if line.startswith("server protocol "):
                servers.append((line, []))
            elif servers:
                servers[-1][1].append(line)
        for line, below in servers:
            parts = line.split()
            protocol = parts[2] if len(parts) > 2 else ""
            scope = next((s for s in FABRIC_SCOPES if s.key == f"fabric_{protocol}"), None)
            if scope is None:
                continue
            ident = {"dbtype": dbtype}
            words = iter(parts[3:])
            for word in words:
                if word in ("ip", "host", "port", "vrf", "group"):
                    ident[word] = next(words, "")
            ident = {k: v for k, v in ident.items() if k in {f.name for f in scope.ident}}
            instances.append(
                Instance(
                    scope.key,
                    ident,
                    f"{scope.label} ({dbtype}) {' '.join(parts[3:])}",
                    (),
                    found_values(scope.settings, below),
                )
            )
    return tuple(instances)


def check_fabric_server(scope: str, values: dict[str, str]) -> None:
    """A fabric LDAP or XMPP server is named by its address or its name, not both, not neither."""
    if scope in ("fabric_ldap", "fabric_xmpp") and bool(values.get("ip")) == bool(
        values.get("host")
    ):
        raise ValueError("Give the server's address or its name, not both and not neither")
