#!/usr/bin/env bash
set -euo pipefail

# Reset the Surface Go Type Cover touchpad:
# 1. Rebind intel-hid (INT33D5:00) to clear stuck SW_TABLET_MODE after sleep/hibernate.
# 2. Rebind USB HID touchpad interface (045e:09b5, interface 1.3) for hid-multitouch hangs.

VENDOR="045e"
PRODUCT="09b5"
USBHID_DIR="/sys/bus/usb/drivers/usbhid"
INTEL_HID_DIR="/sys/bus/platform/drivers/intel-hid"
INTEL_HID_DEV="INT33D5:00"

IF_ATTACHED_ONLY=false
if [[ "${1:-}" == "--if-attached" ]]; then
    IF_ATTACHED_ONLY=true
fi

rebind_driver() {
    local driver_dir="$1"
    local dev_id="$2"
    if [[ -e "$driver_dir/$dev_id" ]]; then
        echo -n "$dev_id" > "$driver_dir/unbind"
        sleep 0.2
    fi
    echo -n "$dev_id" > "$driver_dir/bind"
}

find_touchpad_iface() {
    for dev in /sys/bus/usb/devices/*; do
        [[ -f "$dev/idVendor" && -f "$dev/idProduct" ]] || continue
        if [[ "$(cat "$dev/idVendor")" == "$VENDOR" && "$(cat "$dev/idProduct")" == "$PRODUCT" ]]; then
            local iface
            iface="$(basename "$dev"):1.3"
            if [[ -d "/sys/bus/usb/devices/$iface" ]]; then
                echo "$iface"
                return 0
            fi
        fi
    done
    return 1
}

IFACE="$(find_touchpad_iface || true)"
if [[ -z "$IFACE" ]]; then
    if [[ "$IF_ATTACHED_ONLY" == true ]]; then
        exit 0
    fi
    echo "Surface Keyboard Touchpad (045e:09b5:1.3) not found." >&2
    exit 1
fi

if [[ "${EUID}" -ne 0 ]]; then
    exec sudo "$0" "$@"
fi

if [[ -d "/sys/bus/platform/devices/$INTEL_HID_DEV" && -d "$INTEL_HID_DIR" ]]; then
    rebind_driver "$INTEL_HID_DIR" "$INTEL_HID_DEV"
    echo "Rebound intel-hid ($INTEL_HID_DEV) successfully."
fi

rebind_driver "$USBHID_DIR" "$IFACE"
echo "Rebound Surface Touchpad ($IFACE) successfully."
