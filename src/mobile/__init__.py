"""Android / mobile runtime layer for Call of Acaristan.

Loaded lazily or queried via lightweight flags so desktop PC runs incur zero
behavioural or visual changes when ``ACA_PLATFORM`` is unset (default: PC).
"""
from __future__ import annotations

from .platform import (
    MOBILE_HP_SCALE,
    acquire_multicast_lock,
    android_display_size,
    apply_mobile_strings,
    classify_gpu,
    cpu_cores,
    data_dir,
    device_model,
    device_profile,
    device_ram_mb,
    is_android,
    is_low_ram,
    is_mobile,
    is_mobile_preview,
    mobile_cap_width,
    platform_name,
    preview_window_size,
    ram_bucket,
    recommended_mobile_tier,
    release_multicast_lock,
    scale_campaign_hp,
)
from . import aim_assist
from . import diagnostics
from .touch_overlay import TouchOverlay, overlay

__all__ = [
    "MOBILE_HP_SCALE",
    "TouchOverlay",
    "acquire_multicast_lock",
    "aim_assist",
    "android_display_size",
    "apply_mobile_strings",
    "classify_gpu",
    "cpu_cores",
    "data_dir",
    "device_model",
    "device_profile",
    "device_ram_mb",
    "diagnostics",
    "is_android",
    "is_low_ram",
    "is_mobile",
    "is_mobile_preview",
    "mobile_cap_width",
    "overlay",
    "platform_name",
    "preview_window_size",
    "ram_bucket",
    "recommended_mobile_tier",
    "release_multicast_lock",
    "scale_campaign_hp",
]
