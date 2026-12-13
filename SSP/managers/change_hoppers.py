# managers/change_hoppers.py
#
# Whether change comes out of the hoppers. Two facts decide it:
#   fitted: the kiosk has hoppers at all (CHANGE_HOPPERS in .env, a hardware fact)
#   switched off: an operator turned them off in Kiosk Admin (`change_hoppers_off`
#     setting), e.g. while one is jammed, or to try the no-hopper behaviour
# In use = fitted and not switched off. Kiosk Admin can only switch fitted hoppers
# off and on again; it can never make the kiosk drive hoppers that .env says aren't there.

from config import get_config
from managers.admin_actions import ACTION_SETTING_PREFIX, record_action

SETTING_OFF = 'change_hoppers_off'
ACTION = ACTION_SETTING_PREFIX + SETTING_OFF


def hoppers_fitted() -> bool:
    return get_config().change_hoppers


def switched_off(db) -> bool:
    return bool(db.get_setting(SETTING_OFF, 0))


def hoppers_in_use(db) -> bool:
    """True when change is paid out in coins; False means all change is a Voucher."""
    return hoppers_fitted() and not switched_off(db)


def set_switched_off(db, off: bool, *, actor, where, ip=None):
    """Switch fitted hoppers off (all change becomes a Voucher) or back on, and
    record it in admin_actions."""
    old = int(switched_off(db))
    db.update_setting(SETTING_OFF, int(off))
    record_action(db, ACTION, old, int(off), actor=actor, where=where, ip=ip)
