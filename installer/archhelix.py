#!/usr/bin/env python3
"""Network, account and disk selection adapted from the ArchHelix live installer."""
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import available_timezones

MIB = 1024 ** 2
GIB = 1024 ** 3
MIN_ROOT = 16 * GIB
ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
DATA_TYPES = {
    "0fc63daf-8483-4772-8e79-3d69d8477de4",  # Linux filesystem
    "4f68bce3-e8cd-4db1-96e7-fbcaf984b709",  # Linux x86-64 root
    "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7",  # Microsoft basic data
    "933ac7e1-2eb4-4f13-b844-0e14e2aef915",  # Linux home
}
MODES = ["Install alongside another OS", "Use a specific partition",
         "Use the whole disk", "Manual partitioning"]
GEO_MIRROR = "https://geo.mirror.pkgbuild.com/$repo/os/$arch"
DEVICE_COLS = ("NAME,PATH,TYPE,SIZE,MODEL,SERIAL,WWN,RO,LOG-SEC,PTTYPE,PTUUID,"
               "FSTYPE,PARTTYPE,PARTUUID,UUID,LABEL,MOUNTPOINTS,MAJ:MIN,DISK-SEQ")


class Problem(Exception):
    """A problem the user can act on."""


class Back(Exception):
    pass


def clean(value):
    return "".join(c if c.isprintable() else "?" for c in str(value))


def output(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=20,
                            env={**os.environ, "LC_ALL": "C"})
    if result.returncode:
        raise Problem(clean(result.stderr.strip()) or f"{args[0]} could not complete.")
    return result.stdout.strip()


def get_json(url, limit):
    request = Request(url, headers={"User-Agent": "GreakArch/2"})
    with urlopen(request, timeout=5) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Response too large")
    return json.loads(data)


def connected():
    # A captive portal's HTML is not a valid Arch mirror sync timestamp.
    for url in ("https://geo.mirror.pkgbuild.com/lastsync",
                "https://mirrors.kernel.org/archlinux/lastsync"):
        try:
            with urlopen(url, timeout=4) as response:
                if re.fullmatch(rb"[0-9]{10,11}", response.read(32).strip()):
                    return True
        except OSError:
            pass
    return False


def iwd_objects():
    data = json.loads(output("busctl", "--system", "--json=short", "call", "net.connman.iwd",
                             "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"))
    return data["data"][0]


def wifi(ui):
    output("systemctl", "start", "iwd.service")
    objects = iwd_objects()
    base = "net.connman.iwd."
    devices = [(path, props[base + "Device"]["Name"]["data"]) for path, props in objects.items()
               if base + "Station" in props and base + "Device" in props]
    if not devices:
        raise Problem("No Wi-Fi station found. Check the wireless switch or connect Ethernet and retry.")
    i = ui.menu("Wi-Fi adapter", "Select the adapter to scan.", [d[1] for d in devices]) if len(devices) > 1 else 0
    station, iface = devices[i]
    while True:
        ui.status("Wireless networks", f"Scanning with {iface}...")
        scan = subprocess.run(["iwctl", "station", iface, "scan"], capture_output=True, timeout=12)
        for _ in range(12):
            time.sleep(0.5)
            scanning = output("busctl", "--system", "get-property", "net.connman.iwd", station,
                              base + "Station", "Scanning")
            if scanning == "b false":
                break
        objects = iwd_objects()
        networks = []
        for props in objects.values():
            network = props.get(base + "Network")
            if network and network["Device"]["data"] == station:
                networks.append((network["Name"]["data"], network["Type"]["data"]))
        networks.sort()
        labels = [f"{name}  [{security}]" for name, security in networks]
        labels += ["Enter a hidden network name", "Scan again", "Check Ethernet / internet again"]
        body = "Choose a network. Secured networks prompt for credentials in iwctl."
        if not networks:
            body = "No networks found. Check Wi-Fi power, retry the scan, or use Ethernet."
            if scan.returncode:
                body += " The adapter could not start a scan."
        i = ui.menu("Wireless networks", body, labels)
        if i == len(networks) + 2:
            return
        if i == len(networks) + 1:
            continue
        hidden = i == len(networks)
        name = ui.field("Hidden Wi-Fi", "Enter the exact network name.") if hidden else networks[i][0]
        if not name:
            continue
        rc = ui.external(["iwctl", "--", "station", iface, "connect-hidden" if hidden else "connect", name])
        if rc == 0:
            return
        ui.notice("Connection failed", "Check the password and signal, then select a network again.")


def setup_network(ui, preview):
    if preview:
        return
    while True:
        ui.status("Internet connection", "Checking access to Arch package mirrors...")
        if connected():
            return
        try:
            wifi(ui)
        except (Problem, OSError, subprocess.TimeoutExpired) as exc:
            ui.notice("Network setup", str(exc))
        ui.status("Internet connection", "Waiting for an address and checking the connection...")
        for _ in range(3):
            if connected():
                return
            time.sleep(1)
        ui.notice("Still offline", "An Arch package mirror must be reachable over HTTPS. Check Wi-Fi, Ethernet or captive portal access, then retry.")


def region_defaults(preview):
    if preview:
        return "Asia/Dhaka", {"Bangladesh": [GEO_MIRROR]}
    try:
        data = get_json("https://ipapi.co/json/", 65536)
        zone = data.get("timezone")
        zone = zone if zone in available_timezones() else "UTC"
        country = data.get("country_code")
    except (OSError, ValueError, AttributeError):
        return "UTC", {}
    try:
        rows = get_json("https://archlinux.org/mirrors/status/json/", 4_000_000)["urls"]
        regional = [m for m in rows if m.get("country_code") == country and m.get("country")
                    and m.get("active") and m.get("protocol") == "https"
                    and m.get("completion_pct") == 1 and m.get("score") is not None]
        mirrors = {}
        for m in sorted(regional, key=lambda m: m["score"])[:4]:
            base = m["url"]
            if urlsplit(base).scheme == "https" and not re.search(r"[\s$#]", base):
                mirrors.setdefault(m["country"], []).append(base.rstrip("/") + "/$repo/os/$arch")
        return zone, mirrors
    except (OSError, ValueError, KeyError, TypeError):
        return zone, {}


def account(ui, current):
    user, host, old_hash = current
    while True:
        user = ui.field("Your account", "Choose a login name using lowercase letters, digits, underscores or hyphens.", user)
        if re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", user):
            try:
                pwd.getpwnam(user)
            except KeyError:
                break
        ui.notice("Choose another name", "That name is reserved, already in use, or has an unsupported character.")
    while True:
        host = ui.field("Computer name", "This name identifies your PC on the network.", host)
        if re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", host):
            break
        ui.notice("Computer name", "Use 1 to 63 letters, digits or hyphens. Start and end with a letter or digit.")
    while True:
        password = ui.field("Login password", "This account can administer the PC with sudo." +
                            (" Leave blank to keep the password." if old_hash else ""), secret=True)
        if not password and old_hash:
            return user, host, old_hash
        if password and password == ui.field("Confirm password", "Enter the same login password again.", secret=True):
            result = subprocess.run(["openssl", "passwd", "-6", "-stdin"], input=password + "\n",
                                    text=True, capture_output=True, check=True)
            hashed = result.stdout.strip()
            if not re.fullmatch(r"\$6\$[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}", hashed):
                raise Problem("OpenSSL could not generate the login password hash.")
            return user, host, hashed
        ui.notice("Try the password again", "Enter a nonempty password and repeat it exactly.")


def edit_zone(ui, zone):
    zones = available_timezones()
    while True:
        query = ui.field("Time zone", "Enter a city or time zone. For example, Dhaka or America/New_York.", zone)
        if query in zones:
            return query
        matches = sorted(z for z in zones if query.lower() in z.lower())
        if matches:
            return matches[ui.menu("Choose a time zone", "Select your local time zone.", matches)]
        ui.notice("Time zone", "No match. Try a city name or UTC.")


def gib(size):
    return f"{size / GIB:.1f} GiB"


def demo_disk():
    path = "/dev/demo0"
    partitions = [
        {"path": path + "p1", "parttype": ESP, "fstype": "vfat", "label": "SYSTEM", "size": 256 * MIB},
        {"path": path + "p2", "parttype": "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7",
         "fstype": "ntfs", "label": "Windows", "size": 72 * GIB},
    ]
    return {"path": path, "model": "Example SSD", "size": 128 * GIB, "log-sec": 512,
            "pttype": "gpt", "serial": "PREVIEW", "children": partitions}


def eligible(disk):
    nodes = [disk, *disk.get("children", [])]
    return (disk.get("type") == "disk" and disk["size"] >= MIN_ROOT
            and all(n["type"] in ("disk", "part") and not n.get("ro")
                    and not any(n.get("mountpoints") or [])
                    and n.get("fstype") not in ("iso9660", "squashfs")
                    and not (n.get("type") == "part" and n.get("children"))
                    for n in nodes))


def disks(preview):
    if preview:
        return [demo_disk()]
    data = json.loads(output("lsblk", "--json", "--bytes", "--tree", "--output", DEVICE_COLS))
    return [d for d in data["blockdevices"] if eligible(d)]


def partition_table(disk, preview):
    sector = disk["log-sec"]
    if preview:
        start, entries = MIB // sector, []
        for part in disk["children"]:
            length = part["size"] // sector
            entries.append({"node": part["path"], "start": start, "size": length, "type": part["parttype"]})
            start += length
        return {"firstlba": 34, "lastlba": disk["size"] // sector - 34, "partitions": entries}
    path = disk["path"]
    output("sfdisk", "--verify", path)
    table = json.loads(output("sfdisk", "--json", path))["partitiontable"]
    if (table["label"] != "gpt" or table["unit"] != "sectors" or table["device"] != path
            or table["sectorsize"] != sector or table["lastlba"] >= disk["size"] // sector):
        raise Problem("Disk geometry could not be verified. Rescan or use manual partitioning.")
    parts = {p["node"]: p for p in table.get("partitions", [])}
    children = {p["path"]: p for p in disk.get("children", [])}
    if parts.keys() != children.keys():
        raise Problem("The partition table and kernel disagree. Restart the live USB before installing.")
    for path, p in parts.items():
        child = children[path]
        if (p["size"] * sector != child["size"] or p["type"].lower() != child["parttype"].lower()
                or p["uuid"].lower() != child["partuuid"].lower()):
            raise Problem("A partition changed during inspection. Rescan the disks.")
    return table


def gaps(table, sector):
    # Work in native sectors throughout, with half-open intervals.
    step = MIB // sector
    first, end = table["firstlba"], table["lastlba"] + 1
    if not 0 < first < end:
        raise Problem("Invalid usable sector range in GPT.")
    ranges = []
    cursor = first
    for p in sorted(table.get("partitions", []), key=lambda p: p["start"]):
        start, size = p["start"], p["size"]
        if start < cursor or size <= 0 or start + size > end:
            raise Problem("The GPT has overlapping or invalid partitions. Inspect it before installing.")
        ranges.append((cursor, start))
        cursor = start + size
    ranges.append((cursor, end))
    aligned = [(((lo + step - 1) // step) * step, hi // step * step) for lo, hi in ranges]
    return [(a, b) for a, b in aligned if b > a]


def part_spec(sector, start, length, mount, fs, flags=(), status="create", path=None):
    def size(n):
        return {"value": n, "unit": "sectors", "sector_size": {"value": sector, "unit": "B"}}
    return {"obj_id": str(uuid.uuid4()), "status": status, "type": "primary",
            "dev_path": path, "start": size(start), "size": size(length),
            "mountpoint": mount, "fs_type": fs, "flags": list(flags), "mount_options": [], "btrfs": []}


@dataclass
class Storage:
    description: str
    boot: str
    config: dict | None = None
    disk: dict | None = None
    table: dict | None = None
    shared_esp: str | None = None


def disk_label(d):
    return "  ".join(str(v).strip() for v in (d["path"], gib(d["size"]), d.get("model"), d.get("serial")) if v)


def boot_and_root(sector, start, end, uefi):
    boot_length = GIB // sector
    if (end - start - boot_length) * sector < MIN_ROOT:
        raise Problem("This layout needs 1 GiB for boot and at least 16 GiB for the Arch system.")
    boot = part_spec(sector, start, boot_length, "/boot", "fat32" if uefi else "ext4",
                     ("boot", "esp") if uefi else ("boot",))
    root = part_spec(sector, start + boot_length, end - start - boot_length, "/", "ext4")
    return [boot, root]


def check_shared_esp(device):
    # Check the exact destinations used by archinstall's non-removable GRUB install.
    directory = Path(tempfile.mkdtemp(prefix="grekarch-efi-", dir="/run"))
    try:
        output("mount", "-t", "vfat", "-o", "ro,nodev,nosuid,noexec", device, str(directory))
        try:
            if any((directory / name).exists() for name in ("EFI/GRUB", "grub")):
                raise Problem("This EFI partition already contains GRUB files Arch would replace. Use manual partitioning or install alongside in unallocated space.")
            if shutil.disk_usage(directory).free < 48 * MIB:
                raise Problem("The shared EFI partition has too little free space for GRUB. Choose another EFI partition or manual partitioning.")
        finally:
            output("umount", str(directory))
    finally:
        # Never recursively remove a mount point, including if unmount failed.
        if not directory.is_mount():
            directory.rmdir()


def storage(ui, preview, uefi):
    while True:
        mode = ui.menu("Storage layout", "Choose where Arch Linux should live.", MODES)
        try:
            return plan_storage(ui, preview, uefi, mode)
        except Back:
            continue


def plan_storage(ui, preview, uefi, mode):
    boot = "Systemd-boot" if uefi else "Grub"
    if mode == 3:
        return Storage("Manual layout. In archinstall select Disk configuration, then Manual partitioning.", boot)
    if mode in (0, 1) and not uefi:
        raise Problem("Guided alongside and partition installs use UEFI and GPT. Boot the USB in UEFI mode, or choose Manual partitioning for a BIOS layout.")
    choices = disks(preview)
    if mode in (0, 1):
        choices = [d for d in choices if d.get("pttype") == "gpt" and d.get("children")]
    if not choices:
        raise Problem("No eligible target disk. Guided storage needs an unmounted writable disk. Alongside and specific-partition installs also need an existing GPT layout.")
    disk = choices[ui.menu("Target drive", MODES[mode] + ". Check the device name, capacity and model.",
                           [disk_label(d) for d in choices])]
    path, sector = disk["path"], disk["log-sec"]
    if sector <= 0 or MIB % sector:
        raise Problem("Unsupported logical sector size. Use manual partitioning.")
    table = None
    shared = None
    if mode == 2:
        end = (disk["size"] // MIB - 1) * (MIB // sector)
        parts = boot_and_root(sector, MIB // sector, end, uefi)
        action = f"Erase ALL partitions on {path}. Create a 1 GiB boot partition and an ext4 system."
    else:
        table = partition_table(disk, preview)
        free = gaps(table, sector)
        if mode == 0:
            free = [(a, b) for a, b in free if (b - a) * sector >= MIN_ROOT + GIB]
            if not free:
                raise Problem("Alongside needs 17 GiB of contiguous unallocated space. Shrink a volume from its current OS first (Windows: Disk Management), leave the space unallocated, then return here.")
            i = ui.menu("Unallocated space", "Choose an empty region. Arch gets its own EFI boot files. Use your firmware boot menu to switch operating systems.",
                        [f"{gib((b-a)*sector)} free at {gib(a*sector)}" for a, b in free])
            a, b = free[i]
            limit = (b - a) * sector // GIB
            while True:
                amount = ui.field("Space for Arch", f"Enter 17 to {limit} GiB, or keep 'all' to use this entire free region.", "all")
                if amount == "all":
                    break
                if amount.isascii() and amount.isdigit() and 17 <= int(amount) <= limit:
                    b = a + int(amount) * GIB // sector
                    break
                ui.notice("Space for Arch", f"Choose a whole number from 17 to {limit}, or enter all.")
            parts = boot_and_root(sector, a, b, True)
            action = f"Create EFI boot and ext4 partitions in {gib((b-a)*sector)} of free space on {path}, starting at sector {a}. Keep existing partitions."
        else:
            children = disk["children"]
            roots = [p for p in children if (p.get("parttype") or "").lower() in DATA_TYPES and p["size"] >= MIN_ROOT]
            esps = [p for p in children if (p.get("parttype") or "").lower() == ESP and p.get("fstype") == "vfat"]
            if not roots or not esps:
                raise Problem("This option needs a data partition of at least 16 GiB and a FAT EFI system partition on this drive. Use the manual editor for other layouts.")
            def label(p):
                return "  ".join(str(x) for x in (p["path"], gib(p["size"]), p.get("fstype"), p.get("label")) if x)
            root = roots[ui.menu("Partition to erase", "All files on the selected partition will be replaced with Arch Linux.", [label(p) for p in roots])]
            efi = esps[ui.menu("EFI system partition", "Arch will add GRUB boot files here and preserve the filesystem.", [label(p) for p in esps])]
            shared = efi["path"]
            if not preview:
                check_shared_esp(shared)
            entries = {p["node"]: p for p in table["partitions"]}
            root_entry, efi_entry = entries[root["path"]], entries[shared]
            parts = [part_spec(sector, root_entry["start"], root_entry["size"], "/", "ext4",
                               status="modify", path=root["path"]),
                     part_spec(sector, efi_entry["start"], efi_entry["size"], "/efi", "fat32",
                               ("boot", "esp"), "existing", shared)]
            action = f"Erase {root['path']} ({gib(root['size'])}) for Arch. Add GRUB files to {shared} without formatting it."
            boot = "Grub"
    config = {"config_type": "default_layout" if mode == 2 else "manual_partitioning",
              "device_modifications": [{"device": path, "wipe": mode == 2, "partitions": parts}]}
    return Storage(action, boot, config, disk, table, shared)


def validate_selection(plan):
    if plan.disk is None:
        return
    disk = next((d for d in disks(False) if d["path"] == plan.disk["path"]), None)
    if disk != plan.disk or (plan.table is not None and partition_table(disk, False) != plan.table):
        raise Problem("The target device or partition table changed. Select Storage again before continuing.")
    if plan.shared_esp:
        check_shared_esp(plan.shared_esp)
