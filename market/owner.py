"""Issue a single-use owner invitation from a trusted server terminal."""

import os
from contextlib import closing
from .access import invite_owner
from .service import connect, DATA


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        with closing(connect()) as db, db:
            code = invite_owner(db)
    except ValueError as e:
        raise SystemExit(str(e))
    print(
        "Open this private link on the same server within 24 hours. It replaces any earlier invitation."
    )
    print(os.getenv("PT_ORIGIN", "http://127.0.0.1:3000") + "/#owner=" + code)


if __name__ == "__main__":
    main()
