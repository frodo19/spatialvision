"""The box's fast cores, for what makes pictures: on its slow ones the same work takes more than twice as long."""

import os


def keep_to():
    """Have this process stay on them, or this thread of it and those it begins, if some are slower."""
    try:
        speeds = {}
        for core in os.sched_getaffinity(0):
            with open("/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq" % core) as file:
                speeds[core] = int(file.read())
        os.sched_setaffinity(0, {core for core, speed in speeds.items() if speed == max(speeds.values())})
    except (AttributeError, OSError, ValueError):
        pass  # it goes without
