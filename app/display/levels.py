"""Brightness levels used by ordinary and held (trial) presentations."""

LEVELS = (1, 2, 3)

# An omitted level on an ordinary presentation, and any legacy shown record,
# counts as level 2.
DEFAULT_LEVEL = 2

# The published service-wide selection rule.  Every signed trial must satisfy
# it, and the response repeats it so a duty officer can read the rule in place.
POLICY = (
    '以两屏各自最新的实际画面档位为起点，各屏候选档位按提交顺序去重；'
    '签发后任一屏取任一签出档位时，对屏仍可取任一原签出档位且两屏档差至多一档；'
    '试调期间普通出画（省略档位按 2 档）还须与对屏当前档及对屏全部仍可兑现的档位相容。'
    '按此签出最大可行档位集合，落选档位逐一加回都会破坏保证；无组合可签时不签单。'
)


def shown_level(shown):
    """Effective level of a shown record; records without a level read as 2."""
    if shown is None:
        return DEFAULT_LEVEL
    level = getattr(shown, 'level', None)
    return DEFAULT_LEVEL if level is None else level
