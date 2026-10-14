# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Clint and Liz DuBois. See LICENSE and NOTICE.md.
from studio_api import handle_signin
def main(req):
    return handle_signin(req)
