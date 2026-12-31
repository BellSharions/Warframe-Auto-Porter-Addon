from ..constants import special_reset_rules
from .helpers import strtobool


def assign_default(input_socket, value):
    current = input_socket.default_value
    if hasattr(current, "__len__"):
        try:
            if len(current) == len(value) and all(
                a == b for a, b in zip(current, value, strict=True)
            ):
                return
        except TypeError:
            pass
    elif current == value:
        return
    input_socket.default_value = value


def set_modifier_input(mod, identifier, value):
    if hasattr(mod, "properties"):
        getattr(mod.properties.inputs, identifier).value = value
    else:
        mod[identifier] = value


def set_default(input_socket, value):
    if input_socket.type == "VECTOR":
        assign_default(input_socket, tuple(value[:3]))
    elif input_socket.type == "BOOLEAN":
        assign_default(input_socket, bool(strtobool(value)))
    elif input_socket.type == "COLOR":
        assign_default(input_socket, tuple(value[:3]))
    elif input_socket.type == "RGBA":
        assign_default(input_socket, tuple(value[:4]))
    elif input_socket.type == "VALUE":
        assign_default(input_socket, float(value))
    elif input_socket.type == "INT":
        assign_default(input_socket, int(value))


def reset_default(input_socket):
    socket_name = input_socket.name
    if socket_name in special_reset_rules:
        assign_default(input_socket, special_reset_rules[socket_name])
        return
    socket_type = input_socket.type
    if socket_type == "VECTOR":
        assign_default(input_socket, (0, 0, 0))
    elif socket_type == "BOOLEAN":
        assign_default(input_socket, False)
    elif socket_type == "COLOR":
        assign_default(input_socket, (0.5, 0.5, 0.5))
    elif socket_type == "RGBA":
        assign_default(input_socket, (0.5, 0.5, 0.5, 1))
    elif socket_type == "VALUE":
        assign_default(input_socket, float(0))
    elif socket_type == "INT":
        assign_default(input_socket, 0)
