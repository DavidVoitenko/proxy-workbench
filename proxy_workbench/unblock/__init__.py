"""Reach the open internet from a restricted network.

The package is separate from the single-service node port (`vpn/clients/node_port.py`).
Here a person pastes the keys they already have, the application finds the one
that works on this network, and all traffic can go through it.

Modules share one contract, `model.Node`. Nothing here starts on its own: a
listener, a core process, a server change or a public list needs a command.
"""
