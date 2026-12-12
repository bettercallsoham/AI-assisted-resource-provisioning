import math
RESOURCES = ["cpu_mhz", "memory_kb", "network_kb_s"]

def capacity_decision(forecasts, config, current=None):
    """Required installed capacity = peak forecast / usable fraction.

    Inventory and operating reserve are configured assumptions. Demand units
    are actual MHz, KB, KB/s. No target VM count is invented or learned.
    """
    usable = float(config.get("usable_fraction", .85))
    if not .1 <= usable <= 1:
        raise ValueError("Usable fraction must be between 0.1 and 1")
    resources = {}
    missing = []
    for r in RESOURCES:
        peak = max(float(p[r]) for p in forecasts)
        measured = float(current[r]) if current is not None else 0.
        assessed = max(peak, measured)
        installed = config.get("capacity", {}).get(r)
        required = assessed / usable
        if installed is None:
            missing.append(r)
            resources[r] = dict(forecast=peak, required_installed=required, installed=None,
                                shortage=None, pressure=None, level="unconfigured", current=measured,
                                reason="current" if measured>peak else "forecast")
            continue
        installed = float(installed)
        if not math.isfinite(installed) or installed <= 0:
            raise ValueError(f"{r}: capacity must be positive and finite")
        pressure = assessed / (installed * usable)
        shortage = max(0., required-installed)
        resources[r] = dict(forecast=peak, required_installed=required, installed=installed,
                            shortage=shortage, pressure=pressure, current=measured,
                            reason="current" if measured>peak else "forecast",
                            level="critical" if shortage > 1e-8 else "warning" if pressure >= .9 else "normal")
    configured = [r for r in RESOURCES if resources[r]["installed"] is not None]
    bottleneck = max(configured, key=lambda r: resources[r]["pressure"]) if configured else None
    level = ("critical" if any(resources[r]["level"] == "critical" for r in configured) else
             "unconfigured" if missing else
             "warning" if any(resources[r]["level"] == "warning" for r in configured) else "normal")
    current_overload=any(resources[r]["current"]>resources[r]["installed"]*usable for r in configured)
    return dict(level=level, resources=resources, bottleneck=bottleneck, current_overload=current_overload,
                missing_capacity=missing, usable_fraction=usable,
                title={"normal": "Enough capacity for the forecast", "warning": "Headroom is getting tight",
                       "critical": "Current capacity is insufficient" if current_overload else "Plan additional capacity", "unconfigured": "Complete your capacity settings"}[level],
                scope="Resource sufficiency forecast; not an application latency or SLA guarantee")
