from openenv.core.env_server.interfaces import Environment

import backofficemac


def test_imports():
    assert backofficemac.__doc__
    assert {"reset", "step", "state"} <= set(dir(Environment))
