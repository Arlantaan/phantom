"""PHANTOM over Wi-Fi Direct: the station opens its own Wi-Fi Direct link, phone to laptop, with no router,
no internet and no one touching Wi-Fi settings (the way Quick Share works). PHANTOM phones link to it by
themselves and reach the station's local AI 10-50x faster than over Bluetooth. Two ways in, both automatic:

  - fast join: a PHANTOM phone joins the station's group directly (it knows the group's name and key);
  - push-button: a phone finds the laptop as a Wi-Fi Direct device and asks to link; this program accepts.

    python -m phantom_node.wifi_direct

Security does not rest on this link: every PHANTOM question and answer is signed.
"""

import asyncio
import logging
import socket

from winrt.windows.devices.enumeration import DevicePairingKinds, DevicePairingProtectionLevel
from winrt.windows.devices.wifidirect import (
    WiFiDirectAdvertisementListenStateDiscoverability as Discoverability,
    WiFiDirectAdvertisementPublisher,
    WiFiDirectAdvertisementPublisherStatus as Status,
    WiFiDirectConfigurationMethod,
    WiFiDirectConnectionListener,
    WiFiDirectConnectionParameters,
    WiFiDirectDevice,
)
from winrt.windows.security.credentials import PasswordCredential

# The same in the app (WifiDirect.kt). Android joins groups whose name starts with "DIRECT-" plus 2 characters.
SSID = "DIRECT-PH-PHANTOM"
PASSPHRASE = "phantom-local-ai"

log = logging.getLogger("phantom.wifidirect")
linked: dict[str, WiFiDirectDevice] = {}   # phones linked by push-button, kept so their links stay up


def publisher() -> WiFiDirectAdvertisementPublisher:
    pub = WiFiDirectAdvertisementPublisher()
    adv = pub.advertisement
    adv.listen_state_discoverability = Discoverability.NORMAL   # phones can find this laptop
    adv.is_autonomous_group_owner_enabled = True                # the station runs the group; phones join it
    # No visible network: legacy mode would show "DIRECT-PH-PHANTOM" in every phone's Wi-Fi list and invite
    # manual joining. PHANTOM phones link by Wi-Fi Direct push-button instead, accepted below.
    adv.legacy_settings.is_enabled = False
    pub.add_status_changed(lambda p, e: log.info("Wi-Fi Direct: %s%s", Status(e.status).name,
                                                 f" ({e.error})" if int(e.error) else ""))
    pub.start()
    return pub


async def accept(request):
    """A phone asked to link (push-button): accept it, with no prompt on the laptop."""
    info = request.device_information
    name = info.name or info.id
    try:
        params = WiFiDirectConnectionParameters()
        params.group_owner_intent = 15   # the station stays the group owner
        params.preference_ordered_configuration_methods.append(WiFiDirectConfigurationMethod.PUSH_BUTTON)
        params.preference_ordered_configuration_methods.append(WiFiDirectConfigurationMethod.DISPLAY_PIN)
        custom = info.pairing.custom
        custom.add_pairing_requested(lambda s, e: e.accept())   # say yes ourselves: no dialog
        kinds = DevicePairingKinds.CONFIRM_ONLY | DevicePairingKinds.DISPLAY_PIN | DevicePairingKinds.PROVIDE_PIN
        result = await custom.pair_with_protection_level_and_settings_async(kinds, DevicePairingProtectionLevel.DEFAULT, params) \
            if hasattr(custom, "pair_with_protection_level_and_settings_async") \
            else await custom.pair_async(kinds, DevicePairingProtectionLevel.DEFAULT, params)
        log.info("Wi-Fi Direct: %s paired (%s)", name, getattr(result.status, "name", result.status))
        device = await WiFiDirectDevice.from_id_async(info.id, params)
        if device is None:
            log.info("Wi-Fi Direct: %s could not be linked", name); return
        linked[info.id] = device
        pairs = device.get_connection_endpoint_pairs()
        where = ", ".join(f"{p.remote_host_name.display_name}" for p in pairs) if pairs else "?"
        log.info("Wi-Fi Direct: %s linked (phone at %s)", name, where)
        device.add_connection_status_changed(lambda d, _: (log.info("Wi-Fi Direct: %s %s", name, d.connection_status),
                                                           linked.pop(info.id, None) if int(d.connection_status) == 0 else None))
    except Exception as e:   # one phone failing never stops the station's link
        log.info("Wi-Fi Direct: linking %s failed: %r", name, e)


def addresses() -> list[str]:
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)})
    except OSError:
        return []


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    loop = asyncio.get_running_loop()
    pub = publisher()
    listener = WiFiDirectConnectionListener()
    listener.add_connection_requested(
        lambda s, e: loop.call_soon_threadsafe(lambda: asyncio.ensure_future(accept(e.get_connection_request()))))
    log.info("PHANTOM Wi-Fi Direct is up: group %r, accepting phones by push-button; station addresses: %s",
             SSID, ", ".join(addresses()))
    seen = addresses()      # the addresses at the last (re)start
    changed_at = None       # when the current change was first noticed
    try:
        while True:
            await asyncio.sleep(10)
            now = addresses()
            if pub.status != Status.STARTED:
                log.info("Wi-Fi Direct stopped (%s): starting it again", Status(pub.status).name)
                pub = publisher()
                seen, changed_at = now, None
            elif now == seen:
                changed_at = None
            elif changed_at is None:
                changed_at = loop.time()
            elif loop.time() - changed_at >= 60:
                # The laptop really moved to another network (a change that lasted a minute). Windows keeps
                # saying STARTED, but phones stop finding the station until the advertisement starts again.
                # A hotspot that drops and comes back every few seconds is ignored: restarting would cut
                # every linked phone off, and their downloads with them.
                log.info("Network changed (%s): restarting Wi-Fi Direct so phones can find the station",
                         ", ".join(now) or "none")
                pub.stop()
                pub = publisher()
                seen, changed_at = now, None
    finally:
        pub.stop()


if __name__ == "__main__":
    asyncio.run(main())
