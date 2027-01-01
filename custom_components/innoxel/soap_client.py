import asyncio
import functools
import hashlib
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from typing import Any, cast
from xml.etree import ElementTree as ET

SOAP_NS = "urn:innoxel-ch:service:noxnetRemote:1"

# Seconds a single SOAP request may take before it is abandoned.
_REQUEST_TIMEOUT = 10
# Worker threads per client: one for the fast state poll, one for the slow
# poll (weather, time switches, room climate, diagnostics) and one for user
# commands, so none of them has to wait for another.
_MAX_WORKERS = 3

_LOGGER = logging.getLogger(__name__)


# Range the calibration of a room sensor is accepted in (kelvin). The sensors
# read a few kelvin too high from the warmth of the electronics and the wall.
# Below -5 K the units keep -5 (seen with firmware 1.11); the upper end is not known.
ROOM_SENSOR_CALIBRATION_MIN = -5.0
ROOM_SENSOR_CALIBRATION_MAX = 15.0


class InnoxelAuthError(Exception):
    """The master rejected the credentials (HTTP 401 after the digest handshake)."""


class InnoxelClientClosed(RuntimeError):
    """A request was made after close(), i.e. while the config entry unloads."""


class InnoxelCommandError(Exception):
    """The master answered a command, but with an error instead of doing it."""


def is_no_answer(exc: Exception) -> bool:
    """Whether a request got no usable answer (timeout, connection lost).

    An HTTP 500 is an answer: that is how the master refuses a module class or
    a module it does not have.
    """
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code != 500
    return isinstance(exc, (OSError, HTTPException))


def _check_command_answer(xml: str) -> None:
    """Raise if the answer to a command reports an error.

    The master puts errors such as 801 (module not found) or 807 (item is
    unused) as a noxnetError into an otherwise normal answer with HTTP 200.
    """
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        _LOGGER.debug("Answer to a command is not XML: %s", xml[:80])
        return
    for el in root.iter():
        if el.tag.rpartition("}")[2] in ("noxnetError", "Fault"):
            texts = [value for item in el.iter() for value in (*item.attrib.values(), (item.text or "").strip()) if value]
            raise InnoxelCommandError("the master refused the command: " + (" ".join(texts) or "no reason given"))


_HASHES = {"MD5": hashlib.md5, "SHA-256": hashlib.sha256}

# No handlers that answer a 401 on their own: the digest handshake is done
# here, so that the challenge can be kept for the next request.
_OPENER = urllib.request.build_opener()


class _DigestAuth:
    """HTTP digest credentials for one master, kept between requests.

    The master answers a request without credentials with HTTP 401 and a
    challenge (realm, nonce). The challenge stays valid for further requests,
    each with a higher nonce count, so only the first request and one after
    the master has dropped the nonce cost a second round trip.

    The worker threads of a client share one instance. `lock` is held by a
    thread for as long as it renews the challenge, request included: the
    others wait with their next request and then use the new challenge.
    """

    def __init__(self, username: str, password: str) -> None:
        self._username = username
        self._password = password
        # re-entrant: update() and header() are also called while renewing
        self.lock = threading.RLock()
        self._challenge: dict[str, str] | None = None
        self._nc = 0
        # counts the challenges taken, to tell whether it is still the same one
        self._generation = 0

    def update(self, www_authenticate: str | None) -> bool:
        """Take the challenge of a 401 answer. False if it is not a usable digest challenge."""
        scheme, _, params = (www_authenticate or "").strip().partition(" ")
        if scheme.lower() != "digest":
            return False
        try:
            challenge = urllib.request.parse_keqv_list(urllib.request.parse_http_list(params))
        except (ValueError, IndexError):
            return False
        challenge = {key.lower(): value for key, value in challenge.items()}
        algorithm = challenge.get("algorithm", "MD5").upper()
        if not challenge.get("nonce") or algorithm.removesuffix("-SESS") not in _HASHES:
            return False
        with self.lock:
            self._challenge = challenge
            self._nc = 0
            self._generation += 1
        return True

    @property
    def generation(self) -> int:
        """Changes with every challenge taken."""
        with self.lock:
            return self._generation

    def header(self, method: str, uri: str) -> str | None:
        """Authorization header for the next request, None before the first challenge."""
        return self.header_and_generation(method, uri)[0]

    def header_and_generation(self, method: str, uri: str) -> tuple[str | None, int]:
        """The header for the next request and the generation of the challenge it is made from."""
        with self.lock:
            challenge = self._challenge
            generation = self._generation
            if challenge is None:
                return None, generation
            self._nc += 1
            nc = f"{self._nc:08x}"

        algorithm = challenge.get("algorithm", "MD5")
        digest = _HASHES[algorithm.upper().removesuffix("-SESS")]

        def h(text: str) -> str:
            return digest(text.encode("utf-8")).hexdigest()

        realm = challenge.get("realm", "")
        nonce = challenge["nonce"]
        cnonce = os.urandom(8).hex()
        ha1 = h(f"{self._username}:{realm}:{self._password}")
        if algorithm.upper().endswith("-SESS"):
            ha1 = h(f"{ha1}:{nonce}:{cnonce}")
        ha2 = h(f"{method}:{uri}")
        qop_auth = "auth" in [q.strip() for q in challenge.get("qop", "").split(",")]
        if qop_auth:
            response = h(f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}")
        else:
            response = h(f"{ha1}:{nonce}:{ha2}")

        parts = [
            f'username="{self._username}"',
            f'realm="{realm}"',
            f'nonce="{nonce}"',
            f'uri="{uri}"',
            f"algorithm={algorithm}",
            f'response="{response}"',
        ]
        if challenge.get("opaque"):
            parts.append(f'opaque="{challenge["opaque"]}"')
        if qop_auth:
            parts += ["qop=auth", f"nc={nc}", f'cnonce="{cnonce}"']
        return "Digest " + ", ".join(parts), generation


def _sync_soap_call(url: str, auth: _DigestAuth, action: str, body: str) -> str:
    soap = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"'
        ' s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        "<s:Body>"
        f'<u:{action} xmlns:u="{SOAP_NS}">{body}</u:{action}>'
        "</s:Body></s:Envelope>"
    ).encode("utf-8")
    uri = urllib.parse.urlsplit(url).path or "/"

    _LOGGER.debug("SOAP %s", action)

    def send() -> tuple[str | None, int, str | None]:
        """One request: (answer, generation of the challenge used, challenge of a 401)."""
        req = urllib.request.Request(url, data=soap, method="POST")
        req.add_header("Content-Type", 'text/xml; charset="utf-8"')
        req.add_header("soapaction", f"{SOAP_NS}#{action}")
        authorization, generation = auth.header_and_generation("POST", uri)
        if authorization:
            req.add_header("Authorization", authorization)
        try:
            with _OPENER.open(req, timeout=_REQUEST_TIMEOUT) as r:
                result: str = r.read().decode("utf-8", errors="replace")
                _LOGGER.debug("SOAP %s -> HTTP %s, body=%s", action, r.status, result[:80])
                return result, generation, None
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                challenge: str | None = exc.headers.get("WWW-Authenticate")
                exc.close()
                return None, generation, challenge or ""
            # Whoever made the request reports the failure (the coordinators
            # once, a command as an error of the action); logged as an error
            # here, a master that is down would fill the log every second.
            _LOGGER.debug("SOAP %s HTTP error %s: %s", action, exc.code, exc.read(200))
            raise
        except Exception as exc:
            _LOGGER.debug("SOAP %s error: %s", action, exc)
            raise

    # Normally one request, with the kept challenge. On the very first call
    # it goes out without credentials.
    answer, generation, challenge = send()
    if answer is not None:
        return answer

    # HTTP 401: the master carried out nothing and sent a challenge, so the
    # request is repeated, commands too. One thread at a time does that, and
    # the others do not send meanwhile. A 401 is not yet a wrong password:
    # - another thread may have renewed the challenge while this request was
    #   on its way; it is then repeated with the kept one;
    # - a request of another thread that was on its way with the old nonce
    #   may have made the master replace the challenge this thread just got.
    #   That happens once per other thread at most, they wait after it.
    # Only when challenges this thread received itself and used at once were
    # rejected more often than that, the credentials are wrong.
    rejected = 0
    fresh = False
    with auth.lock:
        while True:
            if auth.generation == generation:
                if fresh:
                    rejected += 1
                if rejected >= _MAX_WORKERS or not auth.update(challenge):
                    break
                fresh = True
            answer, generation, challenge = send()
            if answer is not None:
                return answer
    _LOGGER.error("SOAP %s rejected with HTTP 401: invalid username or password", action)
    raise InnoxelAuthError(f"HTTP 401 on {action}")


class InnoxelSoapClient:
    def __init__(self, host: str, port: int, username: str, password: str) -> None:
        self._url = f"http://{host}:{port}/control"
        # The digest challenge of the master is kept and reused, so a request
        # normally is a single round trip instead of 401 + retry.
        self._auth = _DigestAuth(username, password)
        # One small thread pool per client (i.e. per config entry), released
        # in close() when the entry unloads. Every request opens and closes
        # its own HTTP connection, so there is no session to keep.
        self._executor = ThreadPoolExecutor(
            max_workers=_MAX_WORKERS, thread_name_prefix="innoxel_soap"
        )
        self._closed = False
        # room climate modules whose last read failed, to log that only once
        self._climate_failing: set[int] = set()

    async def _post(self, action: str, body: str) -> str:
        if self._closed:
            raise InnoxelClientClosed("Innoxel SOAP client is closed")
        loop = asyncio.get_running_loop()
        fn = functools.partial(_sync_soap_call, self._url, self._auth, action, body)
        return await loop.run_in_executor(self._executor, fn)

    async def _set_state(self, body: str) -> None:
        """Send a command and raise if the master refuses it."""
        _check_command_answer(await self._post("setState", body))

    async def get_identity(self) -> str:
        body = (
            "<u:moduleList>"
            '<u:module class="masterOutModule" index="-1"><u:channel index="-1"/></u:module>'
            '<u:module class="masterDimModule" index="-1"><u:channel index="-1"/></u:module>'
            '<u:module class="masterInModule" index="-1"><u:channel index="-1"/></u:module>'
            '<u:module class="masterTimeSwitchModule" index="-1"/>'
            "</u:moduleList>"
        )
        return await self._post("getIdentity", body)

    async def get_state(self, blind_modules: list[int] | None = None) -> str:
        modules = [
            '<u:module class="masterOutModule" index="-1"><u:channel index="-1"/></u:module>',
            '<u:module class="masterDimModule" index="-1"><u:channel index="-1"/></u:module>',
        ]
        # Motor G2 blind modules (relativePosition/relativeTilt per channel)
        for idx in blind_modules or ():
            modules.append(
                f'<u:module class="masterBlindModule" index="{idx}"><u:channel index="-1"/></u:module>'
            )
        # bootId changes whenever the master loads a new configuration —
        # the coordinator uses it to reload the integration automatically.
        body = "<u:bootId/><u:moduleList>" + "".join(modules) + "</u:moduleList>"
        return await self._post("getState", body)

    async def get_blind_identity(self) -> str:
        """Discover Motor G2 blind modules (masterBlindModule).

        Kept separate from get_identity: firmware older than 1.5.1.0 does not
        know the module class and would fault the whole batched request.
        """
        body = (
            "<u:moduleList>"
            '<u:module class="masterBlindModule" index="-1"><u:channel index="-1"/></u:module>'
            "</u:moduleList>"
        )
        return await self._post("getIdentity", body)

    async def set_blind_position(
        self,
        module_index: int,
        channel_index: int,
        position: int | None = None,
        tilt: int | None = None,
    ) -> None:
        """Drive a Motor G2 blind channel to a position/tilt (Innoxel raw scale 0-1000).

        -1 leaves the respective value unchanged (same convention the Innoxel
        WebApp uses for the halt command).
        """
        pos = -1 if position is None else max(0, min(1000, int(position)))
        tlt = -1 if tilt is None else max(0, min(1000, int(tilt)))
        body = (
            "<u:moduleList>"
            f'<u:module class="masterBlindModule" index="{module_index}">'
            f'<u:channel index="{channel_index}" class="masterBlindModuleChannel"'
            f' command="autoPositionAndTilt" relativePosition="{pos}" relativeTilt="{tlt}"/>'
            "</u:module></u:moduleList>"
        )
        await self._set_state(body)

    async def halt_blind(self, module_index: int, channel_index: int) -> None:
        """Stop a moving Motor G2 blind channel."""
        body = (
            "<u:moduleList>"
            f'<u:module class="masterBlindModule" index="{module_index}">'
            f'<u:channel index="{channel_index}" class="masterBlindModuleChannel"'
            f' command="halt" relativePosition="-1" relativeTilt="-1"/>'
            "</u:module></u:moduleList>"
        )
        await self._set_state(body)

    async def get_weather_state(self) -> str:
        body = (
            "<u:moduleList>"
            '<u:module class="masterWeatherModule" index="-1"/>'
            "</u:moduleList>"
        )
        return await self._post("getState", body)

    async def get_room_climate_state(self, indices: list[int], discovery: bool = False) -> dict[int, dict[str, Any]]:
        """Query each module individually — batch requests cause HTTP 500.

        A module that cannot be read is left out. With `discovery` that only
        goes for one the master does not have: no answer at all is raised, as
        the module would otherwise be missing until the next reload.
        """
        result: dict[int, dict[str, Any]] = {}
        ns = {"u": SOAP_NS}
        fields = (
            ("actual_temp", "actualTemperatureMean"),
            ("set_temp", "setTemperatureHeating"),
            ("set_temp_cooling", "setTemperatureCooling"),
            ("night_setback_heating", "nightSetbackTemperatureHeating"),
            ("night_setback_cooling", "nightSetbackTemperatureCooling"),
            ("absence_setback_heating", "absenceSetbackTemperatureHeating"),
            ("absence_setback_cooling", "absenceSetbackTemperatureCooling"),
        )
        for i in indices:
            await asyncio.sleep(0.15)
            body = (
                f'<u:moduleList>'
                f'<u:module class="masterRoomClimateModule" index="{i}">'
                "<u:thermostat>"
                + "".join(f"<u:{elem}/>" for _, elem in fields)
                + "</u:thermostat>"
                "</u:module>"
                "</u:moduleList>"
            )
            try:
                xml = await self._post("getState", body)
                root = ET.fromstring(xml)
                thermo = root.find(".//u:thermostat", ns)
                if thermo is None:
                    continue
                data: dict[str, Any] = {}
                for key, elem in fields:
                    el = thermo.find(f"u:{elem}", ns)
                    if el is not None:
                        try:
                            data[key] = float(cast(str, el.get("value")))
                        except (TypeError, ValueError):
                            pass
                # ``valveState`` is absent on firmwares that do not report
                # it; keep that distinct from "closed" so the climate entity
                # can fall back to the operating state.
                valve = thermo.get("valveState")
                data["valve_open"] = (
                    None if valve is None
                    else valve.lower() not in ("", "closed", "0", "false")
                )
                # "heating" / "cooling" / "" — the controller's mode
                # (heating or cooling season), not the current demand
                data["operating_state"] = thermo.get("operatingState", "")
                alarm = root.find(".//u:alarmState", ns)
                data["alarm"] = (alarm.text or "").strip() if alarm is not None else ""
                result[i] = data
                self._climate_failing.discard(i)
            except InnoxelAuthError:
                # Wrong credentials are not a per-module condition
                raise
            except InnoxelClientClosed:
                # The entry is unloading: stop instead of skipping the rest
                raise
            except Exception as exc:
                if discovery and is_no_answer(exc):
                    raise
                level = logging.DEBUG if discovery or i in self._climate_failing else logging.WARNING
                _LOGGER.log(level, "Room climate module %d skipped: %s", i, exc)
                if not discovery:
                    self._climate_failing.add(i)
        return result

    async def get_device_state(self) -> str:
        """Master hardware diagnostics (voltages, CPU temps, bus supply states)."""
        return await self._post("getDeviceStateList", "")

    async def get_device_version_list(self) -> str:
        """Hardware/firmware/OS versions of the master."""
        return await self._post("getDeviceVersionList", "")

    async def get_device_identity_list(self) -> str:
        """Model, MAC address, UUID and location of the master."""
        return await self._post("getDeviceIdentityList", "")

    async def get_time_switch_state(self) -> str:
        body = (
            "<u:moduleList>"
            '<u:module class="masterTimeSwitchModule" index="-1"/>'
            "</u:moduleList>"
        )
        return await self._post("getState", body)

    async def set_room_climate_temperature(self, index: int, temperature: float) -> None:
        await self.set_room_climate_value(index, "setTemperatureHeating", temperature)

    async def set_room_climate_value(self, index: int, field: str, temperature: float) -> None:
        """Write one of the thermostat temperature fields (heating/cooling setpoints and setbacks)."""
        from .const import RC_WRITABLE_FIELDS

        if field not in RC_WRITABLE_FIELDS:
            raise ValueError(f"Not a writable room climate field: {field}")
        body = (
            "<u:moduleList>"
            f'<u:module class="masterRoomClimateModule" index="{index}">'
            "<u:thermostat>"
            f'<u:{field} value="{temperature:.1f}"/>'
            "</u:thermostat>"
            "</u:module>"
            "</u:moduleList>"
        )
        await self._set_state(body)

    async def get_room_sensor_state(self, indices: list[int]) -> dict[int, dict[str, Any]]:
        """Temperature and calibration of the push-button units with a room sensor.

        The sensor sits in the unit itself (masterInModule); the room climate
        module only reports the calibrated mean. A unit whose sensor is not
        in use answers noxnetError 807 and is left out.
        """
        if not indices:
            return {}
        body = (
            "<u:moduleList>"
            + "".join(
                f'<u:module class="masterInModule" index="{i}">'
                "<u:roomTemperature/><u:roomTemperatureCalibration/>"
                "</u:module>"
                for i in indices
            )
            + "</u:moduleList>"
        )
        root = ET.fromstring(await self._post("getState", body))
        ns = {"u": SOAP_NS}
        result: dict[int, dict[str, Any]] = {}
        for mod in root.findall(".//u:module", ns):
            if mod.get("class") != "masterInModule":
                continue
            data: dict[str, Any] = {}
            for key, elem in (
                ("temperature", "roomTemperature"),
                ("calibration", "roomTemperatureCalibration"),
            ):
                el = mod.find(f"u:{elem}", ns)
                try:
                    data[key] = float(cast(str, el.get("value"))) if el is not None else None
                except (TypeError, ValueError):
                    data[key] = None
            if data["temperature"] is None or data["calibration"] is None:
                continue
            try:
                result[int(cast(str, mod.get("index")))] = data
            except (TypeError, ValueError):
                continue
        return result

    async def set_room_sensor_calibration(self, index: int, offset: float) -> None:
        """Write the calibration (in kelvin) of a push-button unit's room sensor.

        The same request the master's own web app sends from its sensor
        calibration view. The master stores the value in the unit.
        """
        if not ROOM_SENSOR_CALIBRATION_MIN <= offset <= ROOM_SENSOR_CALIBRATION_MAX:
            raise ValueError(f"Calibration out of range: {offset}")
        body = (
            "<u:moduleList>"
            f'<u:module class="masterInModule" index="{index}">'
            f'<u:roomTemperatureCalibration unit="K" value="{offset:.1f}"/>'
            "</u:module>"
            "</u:moduleList>"
        )
        await self._set_state(body)

    async def set_time_switch_state(self, index: int, enabled: bool) -> None:
        state = "enabled" if enabled else "disabled"
        body = (
            "<u:moduleList>"
            f'<u:module class="masterTimeSwitchModule" index="{index}">'
            f'<u:state operatingState="{state}"/>'
            "</u:module>"
            "</u:moduleList>"
        )
        await self._set_state(body)

    async def trigger_out_module(
        self, module_index: int, channel_index: int, event: str = "toggle"
    ) -> None:
        body = (
            "<u:moduleList>"
            f'<u:module class="masterOutModule" index="{module_index}">'
            f'<u:channel index="{channel_index}" perform="{event}"/>'
            "</u:module></u:moduleList>"
        )
        await self._set_state(body)

    async def trigger_in_module(
        self, module_index: int, channel_index: int, event: str = "autoImpulse"
    ) -> None:
        body = (
            "<u:moduleList>"
            f'<u:module class="masterInModule" index="{module_index}">'
            f'<u:channel index="{channel_index}" perform="{event}"/>'
            "</u:module></u:moduleList>"
        )
        await self._set_state(body)

    async def set_dim_value(self, module_index: int, channel_index: int, value: int) -> None:
        body = (
            "<u:moduleList>"
            f'<u:module class="masterDimModule" index="{module_index}">'
            f'<u:channel index="{channel_index}" dimValue="{value}" dimSpeed="0"/>'
            "</u:module></u:moduleList>"
        )
        await self._set_state(body)

    async def close(self) -> None:
        """Release the worker threads.

        Called when the config entry unloads (and by the config flow after a
        connection test). Requests still queued are cancelled; a request in
        flight finishes on its own thread. Every request uses its own HTTP
        connection, closed when the response has been read, so nothing else
        is left open.
        """
        if self._closed:
            return
        self._closed = True
        self._executor.shutdown(wait=False, cancel_futures=True)
