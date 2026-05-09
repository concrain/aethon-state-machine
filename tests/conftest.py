"""
Extend the aethon namespace package to include aethon-circuit-breaker.

On this Mac the aethon.event-state package is installed editable with an
__init__.py that converts `aethon` from a namespace package to a regular
package. That blocks aethon.circuit_breaker from being found via normal
import resolution (DEV-147).

Workaround: extend aethon.__path__ with circuit-breaker's src/aethon dir.
This conftest.py is loaded by pytest before any test file imports, so the
path extension takes effect before any `from aethon.circuit_breaker import`
statement runs.

Remove this workaround when event-state's src/aethon/__init__.py is removed
and the namespace package conflict is resolved.
"""
import os
import sys

import aethon

_tests = os.path.dirname(os.path.abspath(__file__))
_repo_root = os.path.dirname(_tests)
_aethon_root = os.path.dirname(os.path.dirname(os.path.dirname(_repo_root)))

_cb_aethon_src = os.path.join(_aethon_root, "infra", "api", "circuit-breaker", "src", "aethon")
if os.path.isdir(_cb_aethon_src) and _cb_aethon_src not in list(aethon.__path__):
    aethon.__path__.append(_cb_aethon_src)

for _pkg_rel in (
    os.path.join("infra", "api", "rule-registry", "src"),
):
    _src = os.path.join(_aethon_root, _pkg_rel)
    if os.path.isdir(_src) and _src not in sys.path:
        sys.path.insert(0, _src)
