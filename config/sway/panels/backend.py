"""What the control center reads and controls: NetworkManager, BlueZ, WirePlumber
and the backlight. No GTK in here.
"""
import glob
import json
import os
import sys

from gi.repository import Gio, GLib

# -- NetworkManager D-Bus names -----------------------------------------------
NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
NM_SETTINGS_PATH = "/org/freedesktop/NetworkManager/Settings"
I_NM = "org.freedesktop.NetworkManager"
I_DEV = "org.freedesktop.NetworkManager.Device"
I_WIFI = "org.freedesktop.NetworkManager.Device.Wireless"
I_AP = "org.freedesktop.NetworkManager.AccessPoint"
I_ACTIVE = "org.freedesktop.NetworkManager.Connection.Active"
I_SETTINGS = "org.freedesktop.NetworkManager.Settings"
I_CONN = "org.freedesktop.NetworkManager.Settings.Connection"
I_IP4 = "org.freedesktop.NetworkManager.IP4Config"
I_PROPS = "org.freedesktop.DBus.Properties"
I_OBJMGR = "org.freedesktop.DBus.ObjectManager"

# NMDeviceType, confirmed against this box's live device list rather than taken
# from the header.
#
# WARNING: DEVICETYPE IS THE ONLY SAFE FILTER, AND BOTH OBVIOUS ALTERNATIVES ARE
# WRONG HERE. This machine runs docker, so NetworkManager manages nine bridges
# and eight veths, all reported `connected (externally)`:
#   * `nmcli -t -f TYPE device` calls a veth "ethernet" -- so filtering on
#     nmcli's type word puts eight veth pairs in the wired section;
#   * every veth ALSO exposes the `Device.Wired` D-Bus interface (measured: 8
#     objects carry both Device.Veth and Device.Wired) -- so filtering on the
#     presence of that interface is wrong in exactly the same way.
# The DeviceType property distinguishes them: veth is 20, bridge is 13, and a
# real ethernet port is 1.
DEV_ETHERNET = 1
DEV_WIFI = 2
DEV_TUN = 16
DEV_WIREGUARD = 29

# NMDeviceState -- only the ones this panel distinguishes.
DEV_STATE_UNAVAILABLE = 20
DEV_STATE_ACTIVATED = 100

# NMActiveConnectionState
ACT_ACTIVATING = 1
ACT_ACTIVATED = 2

# NM80211ApFlags
AP_FLAGS_PRIVACY = 0x1

# -- BlueZ and systemd D-Bus names ---------------------------------------------
BLUEZ = "org.bluez"
I_ADAPTER = "org.bluez.Adapter1"
I_BTDEV = "org.bluez.Device1"
I_BATTERY = "org.bluez.Battery1"
SYSTEMD = "org.freedesktop.systemd1"
SYSTEMD_PATH = "/org/freedesktop/systemd1"
I_SYSTEMD_MGR = "org.freedesktop.systemd1.Manager"
BT_UNIT = "bluetooth.service"
# How long "Starting…" may stand after systemd accepted the start job. A unit
# that fails to come up reports that on the job, not on StartUnit, so without
# this the subtitle would wait for an adapter that is never coming.
BT_START_MS = 10000

# NM80211ApSecurityFlags. Verified against a live reading: this box's AP reports
# RsnFlags 392 == 0x188 == PAIR_CCMP | GROUP_CCMP | KEY_MGMT_PSK, i.e. WPA2-PSK.
SEC_KEY_MGMT_PSK = 0x100
SEC_KEY_MGMT_802_1X = 0x200
SEC_KEY_MGMT_SAE = 0x400
SEC_KEY_MGMT_OWE = 0x800
SEC_KEY_MGMT_OWE_TM = 0x1000
SEC_KEY_MGMT_EAP_SUITE_B = 0x2000
SEC_ENTERPRISE = SEC_KEY_MGMT_802_1X | SEC_KEY_MGMT_EAP_SUITE_B


# =============================================================================
#  Reading what NetworkManager reports
# =============================================================================
def ssid_str(raw):
    """Decode an SSID byte array for display.

    An SSID is 32 arbitrary OCTETS, not a string -- 802.11 does not require it
    to be UTF-8, and this box carries live proof that the escape hatch is used
    in practice: two saved profiles named '/6F/77/65/6E' and 'x6Fx77x65x6E'.
    So decode leniently and never raise; a replacement character in one row is
    survivable, an exception that empties the whole list is not.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", "replace")


def ap_security(ap):
    """('open' | 'psk' | 'sae' | 'owe' | 'enterprise', human label)."""
    rsn, wpa, flags = ap["rsn"], ap["wpa"], ap["flags"]
    both = rsn | wpa
    if both & SEC_ENTERPRISE:
        return ("enterprise", "WPA2-Enterprise" if not (rsn & SEC_KEY_MGMT_EAP_SUITE_B)
                else "WPA3-Enterprise")
    if both & SEC_KEY_MGMT_PSK:
        # A transitional AP advertises SAE as well, and wpa-psk covers both.
        if rsn & SEC_KEY_MGMT_SAE:
            return ("psk", "WPA2/WPA3")
        return ("psk", "WPA2" if rsn else "WPA")
    if rsn & SEC_KEY_MGMT_SAE:
        return ("sae", "WPA3")
    if both & (SEC_KEY_MGMT_OWE | SEC_KEY_MGMT_OWE_TM):
        return ("owe", "Open (encrypted)")
    if flags & AP_FLAGS_PRIVACY:
        # PRIVACY with no WPA/RSN flags at all is WEP, which NM can still join
        # and which no password field here can express safely.
        return ("enterprise", "WEP")
    return ("open", "Open")


def signal_level(strength):
    """0-3 from a 0-100 percentage, on the bar's own bucket boundaries.

    The GLYPHS differ between the bar and this panel (see SignalIcon), but the
    BUCKETS must not: four levels over 0-100, i.e. [0-24] [25-49] [50-74]
    [75-100], exactly as config/waybar/config divides them. A network the bar
    calls three-quarters strong has to be three-quarters strong here too.
    """
    return min(3, max(0, int(strength)) * 4 // 100)


def band_label(freq_mhz):
    if freq_mhz >= 5925:
        return "6 GHz"
    if freq_mhz >= 4900:
        return "5 GHz"
    if freq_mhz:
        return "2.4 GHz"
    return ""


DEBUG = bool(os.environ.get("SWAY_CC_DEBUG"))


def dbg(fmt, *args):
    """Trace to stderr under SWAY_CC_DEBUG=1.

    Worth keeping: every interesting failure in a layer-shell panel is about
    an event that did or did not arrive (the spurious post-map focus-out, a
    click landing outside the panel box, a dismissal nobody asked for), and
    none of that is visible from a screenshot -- a hidden panel and a panel
    that was never shown look identical.
    """
    if DEBUG:
        print("sway-controlcenter: " + (fmt % args if args else fmt), file=sys.stderr,
              flush=True)


def boottime_ms():
    """Milliseconds on CLOCK_BOOTTIME, which is what NM's LastScan counts.

    WARNING: GLib.get_monotonic_time() IS THE WRONG CLOCK AND THE ERROR IS
    INVISIBLE UNTIL THE MACHINE SLEEPS. CLOCK_MONOTONIC stops during suspend
    and CLOCK_BOOTTIME does not, so on this laptop, measured immediately after
    a resume:

        LastScan (BOOTTIME)  904865097
        CLOCK_BOOTTIME       904890608   <- 25 s ago, correct
        CLOCK_MONOTONIC      322709482   <- 582 s adrift, i.e. every scan looks
                                            ten minutes in the future

    which would leave the footer permanently claiming a scan was in flight.
    The identical suspend-versus-wall-clock trap is what breaks vault-agent's
    renewal timer; see the global CLAUDE.md.
    """
    import time
    return int(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000)

class Reader:
    """Runs one asynchronous read at a time.

    Asking while one is out repeats it afterwards. So results cannot overtake
    each other, the last one always postdates the last ask, and a daemon slower
    than the panel asks still gets its answers drawn.
    """

    def __init__(self, read, done):
        self._read = read    # takes the callback for its result
        self._done = done
        self._busy = False
        self._again = False
        self._discarded = False

    def ask(self):
        if self._busy:
            self._again = True
            return
        self._busy = True
        self._read(self._finished)

    def discard(self):
        """Something just changed, so a result on its way is already stale."""
        self._again = self._discarded = self._busy

    def _finished(self, *result):
        discarded, again = self._discarded, self._again
        self._busy = self._again = self._discarded = False
        if not discarded:
            self._done(*result)
        if again:
            self.ask()


# =============================================================================
#  NetworkManager
# =============================================================================
class NetworkManager:
    """Everything this panel knows about the network, over the system bus.

    Reads go through ONE `GetManagedObjects` call on org.freedesktop.DBus's
    ObjectManager at /org/freedesktop, which NetworkManager implements. That is
    not a micro-optimization -- measured on this box:

        per-object GetAll, 4 APs .............  15.8 ms
        GetManagedObjects, 103 objects .......  16.6 ms (78 ms cold, once)

    The first number scales with the number of access points, so a cafe with 40
    of them costs ~110 ms per refresh; the second scales with the total object
    count and barely moves. One call is also atomic, so the AP list
    and the active-connection list can never disagree about what is connected.

    SAVED CONNECTIONS ARE THE EXCEPTION AND ARE CACHED. Their settings are not
    D-Bus properties -- each one needs its own GetSettings call, and with 25
    saved profiles here that is ~65 ms. They change only when a profile is added
    or deleted, so the cache is read at startup, on every open, and on
    NewConnection / ConnectionRemoved.

    Every read is asynchronous: these numbers are for an idle machine, and a
    NetworkManager that is slow to answer must not freeze the panel.
    """

    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self._subs = []
        self.saved_wifi = {}   # ssid str -> [{path, id, key_mgmt}]
        self.saved_vpn = []    # [{path, id, type}]

    # -- low-level -----------------------------------------------------------
    def _read(self, path, iface, method, args, done):
        """Pass done what a method returns, or None if the call failed."""
        def _cb(_src, res):
            try:
                value = self.bus.call_finish(res).unpack()[0]
            except GLib.Error:
                value = None
            done(value)
        self.bus.call(NM, path, iface, method, args, None,
                      Gio.DBusCallFlags.NONE, 4000, None, _cb)

    def _call_async(self, path, iface, method, args, done=None, timeout=45000):
        """Fire a method and report failure to `done`, never blocking the UI.

        Every ACTION goes through here. Activating a connection returns as soon
        as NM has accepted it -- association happens afterwards and arrives as
        state signals -- but `AddAndActivateConnection` on a busy supplicant and
        `Disconnect` on a wedged device can both take seconds, and a synchronous
        call would freeze the panel for exactly as long.
        """
        def _cb(_src, res):
            try:
                self.bus.call_finish(res)
                if done:
                    done(None)
            except GLib.Error as e:
                if done:
                    done(e.message)
        self.bus.call(NM, path, iface, method, args, None,
                      Gio.DBusCallFlags.NONE, timeout, None, _cb)

    # -- saved connections ---------------------------------------------------
    def reload_saved(self, done):
        """Rebuild the SSID -> saved-profile map. See the class docstring."""
        def got_paths(paths):
            settings = {}

            def got_settings(path, s):
                settings[path] = s
                if len(settings) == len(paths):
                    self._index_saved([(p, settings[p]) for p in paths])
                    done()

            for path in paths or ():
                self._read(path, I_CONN, "GetSettings", None,
                           lambda s, path=path: got_settings(path, s))
            if not paths:
                self._index_saved([])
                done()
        self._read(NM_SETTINGS_PATH, I_PROPS, "Get",
                   GLib.Variant("(ss)", (I_SETTINGS, "Connections")), got_paths)

    def _index_saved(self, profiles):
        self.saved_wifi = {}
        self.saved_vpn = []
        for path, s in profiles:
            if s is None:
                continue  # deleted between the list and the read
            conn = s.get("connection", {})
            ctype = conn.get("type", "")
            if ctype == "802-11-wireless":
                raw = s.get("802-11-wireless", {}).get("ssid")
                if raw is None:
                    continue
                # KEYED BY THE RAW OCTETS, NOT THE DECODED STRING. An SSID
                # is 32 arbitrary bytes (see ssid_str), so two different
                # networks can decode to the same replacement text; keying on
                # the display form would merge them and offer one's password to
                # the other.
                ssid = bytes(raw)
                # NOTE: ONE SSID CAN HAVE SEVERAL PROFILES, and this box has a
                # live example -- 'FoodArt-5GHz' and 'FoodArt-5GHz 1' carry the
                # same ssid. So this is a list, and "forget" deletes every entry
                # in it rather than the first match.
                self.saved_wifi.setdefault(ssid, []).append({
                    "path": path,
                    "id": conn.get("id", ssid_str(ssid)),
                    "key_mgmt": s.get("802-11-wireless-security", {})
                                 .get("key-mgmt", ""),
                })
            elif ctype in ("vpn", "wireguard"):
                self.saved_vpn.append(
                    {"path": path, "id": conn.get("id", path), "type": ctype})
        self.saved_vpn.sort(key=lambda c: c["id"].lower())

    # -- the snapshot --------------------------------------------------------
    def snapshot(self, done):
        """Pass done one atomic read of everything the UI draws."""
        self._read("/org/freedesktop", I_OBJMGR, "GetManagedObjects", None,
                   lambda objs: done(self._describe(objs)))

    def _describe(self, objs):
        snap = {
            "ok": False, "wireless_enabled": False, "wireless_hw": True,
            "wifi_dev": None, "aps": [], "ethernet": [], "vpn": [],
            "active_ssid": None, "active_state": None, "last_scan": -1,
        }
        if objs is None:
            return snap  # NM down or restarting: the UI shows the offline state
        snap["ok"] = True

        root = objs.get(NM_PATH, {}).get(I_NM, {})
        snap["wireless_enabled"] = bool(root.get("WirelessEnabled", False))
        snap["wireless_hw"] = bool(root.get("WirelessHardwareEnabled", True))

        # Active connections, indexed by the device they run on, so a device row
        # can name its profile without a second lookup.
        active_by_dev, active_by_conn = {}, {}
        for path, ifaces in objs.items():
            a = ifaces.get(I_ACTIVE)
            if not a:
                continue
            rec = {"path": path, "id": a.get("Id", ""), "type": a.get("Type", ""),
                   "state": a.get("State", 0), "conn": a.get("Connection", "/"),
                   "devices": list(a.get("Devices", []))}
            active_by_conn[rec["conn"]] = rec
            for d in rec["devices"]:
                active_by_dev[d] = rec

        def ip4_of(dev_props):
            path = dev_props.get("Ip4Config", "/")
            addrs = objs.get(path, {}).get(I_IP4, {}).get("AddressData", [])
            if not addrs:
                return None
            a = addrs[0]
            return "%s/%s" % (a.get("address", "?"), a.get("prefix", "?"))

        # Devices. DeviceType is the only safe discriminator here -- see the
        # constants block for the veth/bridge trap this box demonstrates.
        wifi_props = None
        for path, ifaces in objs.items():
            d = ifaces.get(I_DEV)
            if not d:
                continue
            dtype = d.get("DeviceType", 0)
            if dtype == DEV_WIFI and wifi_props is None:
                wifi_props = (path, d, ifaces.get(I_WIFI, {}))
            elif dtype == DEV_ETHERNET:
                act = active_by_dev.get(path)
                snap["ethernet"].append({
                    "path": path, "iface": d.get("Interface", "?"),
                    "state": d.get("State", 0), "ip": ip4_of(d),
                    "active": act,
                    "available": list(d.get("AvailableConnections", [])),
                })
            elif dtype in (DEV_TUN, DEV_WIREGUARD):
                # An UNMANAGEABLE tunnel: tailscale0 here, and openvpn's tun0
                # when an HTB box is up. NM auto-generates a `tun` profile for a
                # device somebody else created, so it appears in the list, but
                # deactivating it from here would fight whatever owns it. These
                # are shown READ-ONLY -- what NM genuinely owns arrives instead
                # through saved_vpn below, as a real toggle.
                act = active_by_dev.get(path)
                if act and act["type"] in ("tun", "wireguard"):
                    snap["vpn"].append({
                        "kind": "external", "id": act["id"],
                        "iface": d.get("Interface", "?"),
                        "ip": ip4_of(d), "state": act["state"],
                    })

        snap["ethernet"].sort(key=lambda e: e["iface"])

        # VPN and WireGuard profiles NM owns: real toggles.
        for c in self.saved_vpn:
            act = active_by_conn.get(c["path"])
            snap["vpn"].append({
                "kind": "managed", "id": c["id"], "type": c["type"],
                "path": c["path"], "active": act,
                "state": act["state"] if act else 0,
            })

        if wifi_props is None:
            return snap  # no wifi hardware: the whole wifi section is hidden
        dev_path, dev, wifi = wifi_props
        snap["wifi_dev"] = {"path": dev_path, "iface": dev.get("Interface", "?"),
                            "state": dev.get("State", 0), "ip": ip4_of(dev),
                            "bitrate": wifi.get("Bitrate", 0)}
        snap["last_scan"] = wifi.get("LastScan", -1)
        active_ap = wifi.get("ActiveAccessPoint", "/")
        act = active_by_dev.get(dev_path)
        if act:
            snap["active_ssid"] = act["id"]
            snap["active_state"] = act["state"]

        # ONE ROW PER SSID, STRONGEST BSS WINS. Not cosmetic: a dual-band router
        # publishes one AP object per band, so this box shows '32Bytes' twice
        # with nothing to tell the rows apart, and any router with roaming
        # repeaters shows it once per repeater.
        by_ssid = {}
        for path, ifaces in objs.items():
            p = ifaces.get(I_AP)
            if not p:
                continue
            raw = bytes(p.get("Ssid", b""))
            if not raw:
                continue  # a hidden AP broadcasts an empty SSID; nothing to show
            ssid = ssid_str(raw)
            rec = {
                "ssid": ssid, "ssid_raw": raw, "path": path,
                "strength": int(p.get("Strength", 0)),
                "flags": p.get("Flags", 0),
                "wpa": p.get("WpaFlags", 0), "rsn": p.get("RsnFlags", 0),
                "freq": p.get("Frequency", 0),
                "is_active": path == active_ap,
            }
            cur = by_ssid.get(raw)
            if cur is None or rec["strength"] > cur["strength"]:
                # Keep the active flag even if a weaker BSS is the connected
                # one -- the row must still read as connected.
                if cur is not None and cur["is_active"]:
                    rec["is_active"] = True
                by_ssid[raw] = rec
            elif rec["is_active"]:
                cur["is_active"] = True

        aps = list(by_ssid.values())
        for ap in aps:
            ap["saved"] = self.saved_wifi.get(ap["ssid_raw"], [])
            ap["security"] = ap_security(ap)
        # Connected first, then saved, then by signal. Anything you are likely
        # to want is above the fold without scrolling.
        aps.sort(key=lambda a: (not a["is_active"], not a["saved"],
                                -a["strength"], a["ssid"].lower()))
        snap["aps"] = aps
        return snap

    # -- signals -------------------------------------------------------------
    def subscribe(self, handler):
        """Watch everything that can change what the panel is drawing.

        Only called while the panel is VISIBLE; unsubscribe() runs on hide, so a
        server nobody has opened receives nothing and wakes for nothing.

        The AccessPoint rule is a single subscription covering EVERY access
        point, matched on arg0 of PropertiesChanged rather than on a path, so
        adding an AP does not need a new watch -- signal strengths update
        without this panel enumerating anything.
        """
        watches = [
            (I_PROPS, "PropertiesChanged", None, I_AP),
            (I_PROPS, "PropertiesChanged", NM_PATH, None),
            (I_WIFI, "AccessPointAdded", None, None),
            (I_WIFI, "AccessPointRemoved", None, None),
            (I_DEV, "StateChanged", None, None),
            (I_ACTIVE, "StateChanged", None, None),
            (I_SETTINGS, "NewConnection", None, None),
            (I_SETTINGS, "ConnectionRemoved", None, None),
        ]
        for iface, member, path, arg0 in watches:
            self._subs.append(self.bus.signal_subscribe(
                NM, iface, member, path, arg0,
                Gio.DBusSignalFlags.NONE,
                lambda *a, _m=member: handler(_m)))

    def unsubscribe(self):
        for sid in self._subs:
            self.bus.signal_unsubscribe(sid)
        self._subs = []

    # -- actions -------------------------------------------------------------
    def set_wireless_enabled(self, on, done=None):
        self._call_async(NM_PATH, I_PROPS, "Set",
                         GLib.Variant("(ssv)", (I_NM, "WirelessEnabled",
                                                GLib.Variant("b", on))),
                         done, timeout=8000)

    def request_scan(self, dev_path):
        # Failure here is routine and must stay silent: NM rate-limits
        # scanning, and a refused rescan simply means the list you already
        # have is recent enough.
        self._call_async(dev_path, I_WIFI, "RequestScan",
                         GLib.Variant("(a{sv})", ({},)), None, timeout=8000)

    def activate(self, conn_path, dev_path, ap_path="/", done=None):
        self._call_async(NM_PATH, I_NM, "ActivateConnection",
                         GLib.Variant("(ooo)", (conn_path, dev_path, ap_path)),
                         done)

    def add_and_activate(self, settings, dev_path, ap_path, done=None):
        self._call_async(NM_PATH, I_NM, "AddAndActivateConnection",
                         GLib.Variant("(a{sa{sv}}oo)",
                                      (settings, dev_path, ap_path)), done)

    def deactivate(self, active_path, done=None):
        self._call_async(NM_PATH, I_NM, "DeactivateConnection",
                         GLib.Variant("(o)", (active_path,)), done)

    def disconnect_device(self, dev_path, done=None):
        self._call_async(dev_path, I_DEV, "Disconnect", None, done)

    def delete_connection(self, conn_path, done=None):
        self._call_async(conn_path, I_CONN, "Delete", None, done)


# =============================================================================
#  Bluetooth
# =============================================================================
class Bluetooth:
    """BlueZ over the system bus, and the service it lives in.

    ⚠ bluetooth.service IS DISABLED ON PURPOSE, to keep the radio off for
    battery unless something is using it. So bluetoothd is usually NOT running,
    org.bluez is not on the bus, and nothing here may assume otherwise. The
    switch starts and stops the unit itself (set_service), which is polkit's
    `manage-units` action and prompts for a password through the session's
    polkit agent -- chosen over a standing polkit rule that would grant it
    silently.

    Whether the daemon is up comes from watching the org.bluez NAME rather than
    asking systemd: the name is what every call here actually needs, and it
    also covers a bluetoothd started from a terminal.

    Pairing prompts (PIN, passkey confirmation) are NOT handled here.
    blueman-applet runs from config/sway/config as BlueZ's agent, the same
    split as nm-applet being NetworkManager's secret agent.
    """

    def __init__(self, bus, on_change):
        self.bus = bus
        self.running = False
        self._scanning = None   # adapter path discovery was started on
        self._subs = []
        self._on_change = on_change
        Gio.bus_watch_name_on_connection(bus, BLUEZ, Gio.BusNameWatcherFlags.NONE,
                                         self._appeared, self._vanished)

    def _appeared(self, *_a):
        self.running = True
        self._on_change()

    def _vanished(self, *_a):
        self.running = False
        self._scanning = None
        self._on_change()

    @staticmethod
    def hardware():
        """A controller exists, whether or not bluetoothd is running.

        Read from sysfs because BlueZ is usually not there to ask. `hciN:M`
        entries are live connections, not controllers.
        """
        return any(":" not in os.path.basename(p)
                   for p in glob.glob("/sys/class/bluetooth/hci*"))

    def _call_async(self, dest, path, iface, method, args, done=None,
                    timeout=45000, flags=Gio.DBusCallFlags.NONE):
        def _cb(_src, res):
            try:
                self.bus.call_finish(res)
                err = None
            except GLib.Error as e:
                err = e.message
            if done:
                done(err)
        self.bus.call(dest, path, iface, method, args, None, flags, timeout,
                      None, _cb)

    def snapshot(self, done):
        """Pass done one GetManagedObjects read of the first adapter."""
        if not self.running:
            done(self._describe({}))
            return

        def _cb(_src, res):
            try:
                objs = self.bus.call_finish(res).unpack()[0]
            except GLib.Error:
                objs = {}
            done(self._describe(objs))
        self.bus.call(BLUEZ, "/", I_OBJMGR, "GetManagedObjects", None, None,
                      Gio.DBusCallFlags.NONE, 4000, None, _cb)

    def _describe(self, objs):
        snap = {"hardware": self.hardware(), "running": self.running,
                "adapter": None, "powered": False, "blocked": False,
                "devices": []}
        adapters = sorted(p for p, i in objs.items() if I_ADAPTER in i)
        if not adapters:
            return snap  # bluetoothd owns its name before it registers adapters
        path = adapters[0]
        adapter = objs[path][I_ADAPTER]
        snap["adapter"] = path
        snap["powered"] = bool(adapter.get("Powered"))
        snap["blocked"] = adapter.get("PowerState") == "off-blocked"  # rfkill
        if not snap["powered"]:
            self._scanning = None  # powering off ends discovery
        for dev_path, ifaces in objs.items():
            d = ifaces.get(I_BTDEV)
            if not d or d.get("Adapter") != path:
                continue
            snap["devices"].append({
                "path": dev_path,
                "address": d.get("Address", ""),
                "name": d.get("Alias") or d.get("Address", "?"),
                # Alias falls back to the address; only a real Name makes a
                # nearby device worth listing (see _render_bt).
                "named": "Name" in d,
                "icon": d.get("Icon", ""),
                "paired": bool(d.get("Paired") or d.get("Bonded")),
                "connected": bool(d.get("Connected")),
                "rssi": d.get("RSSI"),
                "battery": ifaces.get(I_BATTERY, {}).get("Percentage"),
            })
        return snap

    def subscribe(self, handler):
        """Panel-visible only, like NetworkManager.subscribe."""
        for iface, member in ((I_PROPS, "PropertiesChanged"),
                              (I_OBJMGR, "InterfacesAdded"),
                              (I_OBJMGR, "InterfacesRemoved")):
            self._subs.append(self.bus.signal_subscribe(
                BLUEZ, iface, member, None, None, Gio.DBusSignalFlags.NONE,
                lambda *a, _m=member: handler(_m)))

    def unsubscribe(self):
        for sid in self._subs:
            self.bus.signal_unsubscribe(sid)
        self._subs = []

    def start_discovery(self, adapter):
        """Scan while the panel is open. Failures are routine and silent."""
        if self._scanning == adapter:
            return
        self._scanning = adapter
        self._call_async(BLUEZ, adapter, I_ADAPTER, "StartDiscovery", None,
                         timeout=8000)

    def stop_discovery(self):
        if self._scanning is None:
            return
        adapter, self._scanning = self._scanning, None
        self._call_async(BLUEZ, adapter, I_ADAPTER, "StopDiscovery", None,
                         timeout=8000)

    def set_service(self, on, done):
        """Start or stop bluetooth.service, prompting through polkit.

        No timeout: the call is waiting on a human typing a password.
        """
        self._call_async(SYSTEMD, SYSTEMD_PATH, I_SYSTEMD_MGR,
                         "StartUnit" if on else "StopUnit",
                         GLib.Variant("(ss)", (BT_UNIT, "replace")), done,
                         timeout=GLib.MAXINT32,
                         flags=Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION)

    def set_powered(self, adapter, on, done=None):
        self._call_async(BLUEZ, adapter, I_PROPS, "Set",
                         GLib.Variant("(ssv)", (I_ADAPTER, "Powered",
                                                GLib.Variant("b", on))),
                         done, timeout=8000)

    def connect(self, dev, done=None):
        self._call_async(BLUEZ, dev, I_BTDEV, "Connect", None, done)

    def disconnect(self, dev, done=None):
        self._call_async(BLUEZ, dev, I_BTDEV, "Disconnect", None, done)

    def pair(self, dev, done=None):
        """Pair, trust, then connect: what clicking a new device means.

        Trusted is what lets the device come back on its own. An untrusted one
        has every incoming connection put to the agent, so headphones that
        reconnect when switched on would prompt each time.
        """
        def paired(err):
            if err:
                done(err)
                return
            self._call_async(BLUEZ, dev, I_PROPS, "Set",
                             GLib.Variant("(ssv)", (I_BTDEV, "Trusted",
                                                    GLib.Variant("b", True))),
                             lambda _e: self.connect(dev, done), timeout=8000)
        # Long, because the agent may be waiting on a passkey confirmation.
        self._call_async(BLUEZ, dev, I_BTDEV, "Pair", None, paired,
                         timeout=90000)

    def forget(self, adapter, dev, done=None):
        self._call_async(BLUEZ, adapter, I_ADAPTER, "RemoveDevice",
                         GLib.Variant("(o)", (dev,)), done)


# =============================================================================
#  Sound and brightness
# =============================================================================
class AsyncCommand:
    """Fire-and-forget command runner, latest wins per kind of action.

    ⚠ INHERITED FROM sway-quickpanel, WHICH THIS PANEL REPLACED, AND THE REASON
    IS MEASURED. The first version of that script called subprocess.run()
    straight from the slider's value-changed handler; on this box `wpctl
    set-volume` forks in ~27ms, so at one write per 50ms the GTK main loop was
    blocked over half the time, motion events queued, and the slider visibly
    lagged the cursor by seconds.

    At most one process is in flight. A request arriving while one is running
    REPLACES a queued request of the same kind, so a fast drag collapses to
    "whatever the value was when the last process exited" rather than queueing a
    backlog of stale writes that the user has already scrubbed past. Requests of
    different kinds run in the order they were last made.
    """

    def __init__(self):
        self.busy = False
        self.pending = {}   # kind -> argv

    def send(self, kind, argv):
        if self.busy:
            self.pending.pop(kind, None)
            self.pending[kind] = argv
            return
        self._spawn(argv)

    def _spawn(self, argv):
        self.busy = True
        try:
            proc = Gio.Subprocess.new(
                argv, Gio.SubprocessFlags.STDOUT_SILENCE
                | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.busy = False
            return
        proc.wait_async(None, self._on_done)

    def _on_done(self, proc, res):
        try:
            proc.wait_finish(res)
        except GLib.Error:
            pass
        self.busy = False
        if self.pending:
            self._spawn(self.pending.pop(next(iter(self.pending))))


def read_async(argv, done):
    """Run `argv` and hand its stdout to `done`, or None. Never blocks.

    Everything the audio section reads goes through here. `pw-dump` is 66 ms and
    `wpctl get-volume` is 26 ms on this box -- both are far too long to spend on
    the main loop while a panel is open and being scrubbed.
    """
    def _cb(proc, res):
        try:
            ok, out, _err = proc.communicate_utf8_finish(res)
            done(out if ok else None)
        except GLib.Error:
            done(None)
    try:
        proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE
                                  | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        done(None)
        return
    proc.communicate_utf8_async(None, None, _cb)


# Bounded, because one wpctl that never exits would block every later command.
WPCTL = ["timeout", "-s", "KILL", "2", "wpctl"]


class Audio:
    """Output devices and volume, over WirePlumber.

    ⚠ TWO TOOLS, AND THEY MUST NOT BE MIXED. The sink LIST and which one is
    default come from `pw-dump` (JSON, so no output parsing); the VOLUME and
    MUTE come from `wpctl`. That split is not tidiness -- pw-dump's node-level
    `channelVolumes` and `mute` do not reflect what you can hear. Measured on
    this box with the speaker at 41% and muted:

        pw-dump  node 98  channelVolumes [1.0, 1.0]  mute False
        wpctl get-volume 98                          0.41 [MUTED]

    because WirePlumber applies volume on the DEVICE route rather than the node,
    and pw-dump reports the node. Reading volume from pw-dump would leave the
    slider pinned at 100% on a muted machine. wpctl's get and set agree with
    each other, whatever internal scale it uses, so it owns the number.

    ⚠ `pactl` IS NOT INSTALLED HERE and must not be reached for -- this box has
    WirePlumber's tools only, no PulseAudio client utilities.
    """

    def __init__(self):
        self.sinks = []          # [{id, name, label, default}]
        self.volume = 0.0        # 0..1, wpctl's scale
        self.muted = False
        self.ok = False
        self._cmd = AsyncCommand()

    # -- reads ---------------------------------------------------------------
    def refresh_sinks(self, done):
        def _parse(out):
            if not out:
                done()
                return
            try:
                objs = json.loads(out)
            except ValueError:
                done()
                return
            sinks, default = [], None
            for obj in objs:
                kind = obj.get("type", "")
                if kind.endswith("Interface:Metadata"):
                    for entry in obj.get("metadata", []) or []:
                        if entry.get("key") == "default.audio.sink":
                            value = entry.get("value")
                            if isinstance(value, dict):
                                default = value.get("name")
                            else:
                                default = value
                elif kind.endswith("Interface:Node"):
                    props = obj.get("info", {}).get("props", {})
                    if props.get("media.class") != "Audio/Sink":
                        continue
                    sinks.append({
                        "id": obj.get("id"),
                        "name": props.get("node.name", ""),
                        # node.nick is the short form and it is exactly what is
                        # wanted: 'Speaker', 'HDMI / DisplayPort 1 Output',
                        # where node.description prefixes all four with the same
                        # 46 characters of controller name.
                        "label": (props.get("node.nick")
                                  or props.get("node.description")
                                  or props.get("node.name", "?")),
                    })
            for sink in sinks:
                sink["default"] = (default is not None
                                   and sink["name"] == default)
            sinks.sort(key=lambda s: (not s["default"], s["label"].lower()))
            self.sinks = sinks
            self.ok = True
            done()
        read_async(["pw-dump"], _parse)

    def refresh_volume(self, done):
        def _parse(out):
            # "Volume: 0.41 [MUTED]"
            if out and out.startswith("Volume:"):
                parts = out.split()
                try:
                    self.volume = float(parts[1])
                except (IndexError, ValueError):
                    pass
                self.muted = "[MUTED]" in out
                self.ok = True
            done()
        read_async([*WPCTL, "get-volume", "@DEFAULT_AUDIO_SINK@"], _parse)

    # -- writes --------------------------------------------------------------
    def set_volume(self, fraction):
        fraction = max(0.0, min(1.0, fraction))
        self.volume = fraction          # optimistic: the slider must not snap
        self._cmd.send("volume", [*WPCTL, "set-volume", "@DEFAULT_AUDIO_SINK@",
                                  "%d%%" % round(fraction * 100)])

    def toggle_mute(self):
        self.muted = not self.muted     # optimistic
        self._cmd.send("mute", [*WPCTL, "set-mute", "@DEFAULT_AUDIO_SINK@",
                                "1" if self.muted else "0"])

    def set_default_sink(self, sink):
        for other in self.sinks:
            other["default"] = other is sink
        self._cmd.send("output", [*WPCTL, "set-default", str(sink["id"])])


# ⚠ THE BRIGHTNESS FLOOR IS WRITTEN IN THREE PLACES AND THEY MUST MOVE TOGETHER:
# FLOOR in config/sway/sway-brightness, this constant, and
# widget-config.backlight.min in config/swaync/config.json. A floor rather than
# 0 because a fully dark panel is indistinguishable from the laptop being off,
# and there is no on-screen way back from it.
BRIGHTNESS_MIN = 5


class Backlight:
    """Brightness, written straight to sysfs.

    ⚠ WRITE sysfs, DO NOT FORK brightnessctl PER STEP. Measured on this box:
    the sysfs write is ~0.1ms and `brightnessctl set` forks in ~16ms, and a
    GtkScale emits value-changed on every pixel of a drag. systemd-logind's
    udev rules grant the active session's user write access to
    /sys/class/backlight/*/brightness, so this needs neither root nor a setuid
    helper; brightnessctl remains the fallback for where that is not true.
    """

    def __init__(self):
        devices = sorted(glob.glob("/sys/class/backlight/*"))
        self.path = devices[0] if devices else None
        self.max = None
        self._cmd = AsyncCommand()
        if self.path:
            try:
                with open(os.path.join(self.path, "max_brightness")) as f:
                    self.max = int(f.read().strip())
            except (OSError, ValueError):
                self.path = None

    @property
    def available(self):
        return self.path is not None and self.max

    def get(self):
        """Raw percentage 0-100, or None."""
        if not self.available:
            return None
        try:
            with open(os.path.join(self.path, "brightness")) as f:
                return round(int(f.read().strip()) * 100 / self.max)
        except (OSError, ValueError):
            return None

    def set(self, pct):
        pct = max(BRIGHTNESS_MIN, min(100, int(pct)))
        if self.available:
            try:
                with open(os.path.join(self.path, "brightness"), "w") as f:
                    f.write(str(round(pct * self.max / 100)))
                return
            except OSError:
                pass  # no udev grant here -- fall through
        self._cmd.send("brightness",
                       ["brightnessctl", "-q", "set", "%d%%" % pct])


def brightness_to_user(raw):
    """Rebase BRIGHTNESS_MIN..100 onto 0..100 for display.

    The panel can never go below the floor, so reporting the raw number would
    make the slider bottom out at 5% and read as broken. config/sway/sway-brightness
    applies the identical mapping to the keyboard keys, and swaync's backlight
    widget gets it for free by setting the adjustment's lower bound.
    """
    span = 100 - BRIGHTNESS_MIN
    if raw is None:
        return 0
    if raw <= BRIGHTNESS_MIN or span <= 0:
        return 0
    return round((raw - BRIGHTNESS_MIN) * 100 / span)


def friendly_error(message):
    """Strip the D-Bus decoration off an NM error.

    A raw one reads 'GDBus.Error:org.freedesktop.NetworkManager.Device.
    InvalidConnection: 802-11-wireless-security.psk: property is invalid',
    which is three quarters namespace. The footer has one line.
    """
    if not message:
        return None
    text = message.split(": ", 1)[-1].strip()
    text = text.replace("802-11-wireless-security.psk", "password")
    if len(text) > 78:
        text = text[:77] + "…"
    return text or "Failed"
