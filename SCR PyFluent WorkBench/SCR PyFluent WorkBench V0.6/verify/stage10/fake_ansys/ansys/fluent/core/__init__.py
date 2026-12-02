# -*- coding: utf-8 -*-
"""验证用假 PyFluent：提供 Solver.from_connection 与可读写的边界面数据。"""


class Leaf:
    def __init__(self, value):
        self.value = value

    def get_state(self):
        return self.value


class Group:
    def __init__(self, **children):
        self.__dict__["_children"] = children

    def __getattr__(self, name):
        children = self.__dict__.get("_children", {})
        if name in children:
            return children[name]
        raise AttributeError(name)

    def __setattr__(self, name, value):
        children = self.__dict__.get("_children", {})
        child = children.get(name)
        if isinstance(child, Leaf):
            child.value = value
            return
        self.__dict__[name] = value


class Named:
    def __init__(self, mapping):
        self._mapping = mapping

    def get_object_names(self):
        return list(self._mapping)

    def __getitem__(self, name):
        return self._mapping[name]


class BoundaryConditions:
    def __init__(self, nodes):
        self._nodes = nodes
        self.child_names = ["velocity_inlet", "wall"]

    def __getattr__(self, name):
        if name == "velocity_inlet":
            return Named({
                "velocity-inlet-5": self._nodes["velocity-inlet-5"],
                "velocity-inlet-6": self._nodes["velocity-inlet-6"],
            })
        if name == "wall":
            return Named({"wall-3": self._nodes["wall-3"]})
        raise AttributeError(name)

    def __getitem__(self, name):
        return self._nodes[name]


def _inlet(velocity=2.0, pressure=1.0, temperature=280.0):
    return Group(
        momentum=Group(
            velocity_magnitude=Leaf(velocity),
            gauge_pressure=Leaf(pressure),
        ),
        thermal=Group(temperature=Leaf(temperature)),
        species=Group(
            species_mass_fraction=Named({
                "o2": Group(value=Leaf(0.23)),
                "n2": Group(value=Leaf(0.77)),
            })
        ),
    )


class FakeZone:
    def __init__(self, zone_id, name):
        self.zone_id = zone_id
        self.name = name


class FakeZonesInfo:
    def __init__(self, names):
        self._names = names

    @property
    def zone_names(self):
        return list(self._names.values())

    def __getitem__(self, name):
        for zone_id, zone_name in self._names.items():
            if zone_name == name:
                return FakeZone(zone_id, zone_name)
        raise KeyError(name)


class FakeSession:
    def __init__(self):
        self.zone_names = {
            5: "velocity-inlet-5", 6: "velocity-inlet-6", 3: "wall-3",
        }
        self.settings = Group(
            setup=Group(
                boundary_conditions=BoundaryConditions({
                    "velocity-inlet-5": _inlet(),
                    "velocity-inlet-6": _inlet(velocity=1.0),
                    "wall-3": Group(
                        thermal=Group(
                            temperature=Leaf(350.0), heat_flux=Leaf(0.0)
                        )
                    ),
                })
            )
        )
        self.fields = Group(
            solution_variable_info=Group(
                get_zones_info=lambda: FakeZonesInfo(self.zone_names)
            )
        )

    def is_active(self):
        return True

    def exit(self):
        pass


class Solver:
    @classmethod
    def from_connection(cls, ip=None, port=None, password=None,
                        cleanup_on_exit=False, **kwargs):
        return FakeSession()
