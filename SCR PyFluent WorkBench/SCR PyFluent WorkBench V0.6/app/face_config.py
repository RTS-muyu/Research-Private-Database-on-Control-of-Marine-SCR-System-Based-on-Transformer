# -*- coding: utf-8 -*-
"""面活动配置模型（设计文档 7.3）。

面 ID 即 Fluent 边界面 ID（如 velocity-inlet-5），不是后处理 surface。
列表项显示的面类型与返回值契约完全来自 Fluent 工程（7.3.3）。
"""
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal

# Fluent 边界类型 → 中文显示名（未列出的类型回退为原始键名）
TYPE_LABELS = {
    "velocity_inlet": "速度入口",
    "pressure_inlet": "压力入口",
    "mass_flow_inlet": "质量流量入口",
    "pressure_outlet": "压力出口",
    "mass_flow_outlet": "质量流量出口",
    "outflow": "自由出流",
    "wall": "壁面",
    "symmetry": "对称面",
    "periodic": "周期性边界",
    "interior": "内部面",
    "fan": "风扇",
    "porous_jump": "多孔跳变",
    "radiator": "散热器",
    "interface": "交界面",
    "inlet_vent": "进风口",
    "intake_fan": "进气风扇",
    "exhaust_fan": "排气风扇",
}

# 返回值契约（7.3.3 / 7.3.5）：软件据此确定框1 返回字典的合法键名
CONTRACTS = {
    "velocity_inlet": ["velocity", "pressure", "temperature", "species"],
    "pressure_inlet": ["pressure", "temperature", "species"],
    "mass_flow_inlet": ["mass_flow", "temperature", "species"],
    "pressure_outlet": ["pressure", "temperature", "species"],
    "mass_flow_outlet": ["mass_flow", "temperature", "species"],
    "outflow": ["flow_rate"],
    "wall": ["temperature", "heat_flux"],
}
DEFAULT_CONTRACT = ["velocity", "pressure", "temperature", "species"]

CONTRACT_LABELS = {
    "velocity": "入口速度",
    "pressure": "表压",
    "temperature": "温度",
    "species": "各物种质量分数",
    "mass_flow": "质量流量",
    "flow_rate": "出流比例",
    "heat_flux": "热流密度",
}


def type_label(type_key: str) -> str:
    return TYPE_LABELS.get(type_key, type_key or "未知类型")


def contract_keys(type_key: str) -> list:
    return list(CONTRACTS.get(type_key, DEFAULT_CONTRACT))


def contract_text(type_key: str) -> str:
    return "、".join(CONTRACT_LABELS.get(k, k) for k in contract_keys(type_key))


@dataclass
class FaceConfig:
    face_id: str
    type_key: str = ""
    write_script: str = ""
    read_script: str = ""
    write_enabled: bool = False
    read_enabled: bool = False
    zone_id: int = 0

    @property
    def key(self):
        """稳定身份：优先整数 zone ID，旧配置回退到面名称。"""
        return self.zone_id if self.zone_id else self.face_id

    @property
    def type_label(self) -> str:
        return type_label(self.type_key)

    @property
    def contract(self) -> list:
        return contract_keys(self.type_key)

    @property
    def contract_text(self) -> str:
        return contract_text(self.type_key)

    def enabled(self) -> bool:
        return bool(self.write_enabled or self.read_enabled)

    def to_dict(self) -> dict:
        return {
            "face_id": self.face_id,
            "zone_id": int(self.zone_id or 0),
            "type_key": self.type_key,
            "write_script": self.write_script,
            "read_script": self.read_script,
            "write_enabled": self.write_enabled,
            "read_enabled": self.read_enabled,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FaceConfig":
        try:
            zone_id = int(data.get("zone_id") or 0)
        except (TypeError, ValueError):
            zone_id = 0
        return cls(
            face_id=str(data.get("face_id", "")),
            type_key=str(data.get("type_key", "")),
            write_script=str(data.get("write_script", "")),
            read_script=str(data.get("read_script", "")),
            write_enabled=bool(data.get("write_enabled", False)),
            read_enabled=bool(data.get("read_enabled", False)),
            zone_id=zone_id,
        )


class FaceStore(QObject):
    """面配置集合：页面切页不丢（5.12），工程文件读写走 to_list/load（7.4）。

    有 zone_id 的配置按整数 ID 寻址，面被重命名后仍能对上；旧工程按名称回退。
    """

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[FaceConfig] = []

    @staticmethod
    def _matches(item: FaceConfig, key) -> bool:
        if isinstance(key, int):
            return bool(item.zone_id) and item.zone_id == key
        if item.zone_id and str(key) == str(item.zone_id):
            return True
        return item.face_id == key

    def items(self) -> list:
        return list(self._items)

    def get(self, key):
        for item in self._items:
            if self._matches(item, key):
                return item
        return None

    def add(self, config: FaceConfig) -> bool:
        if self.get(config.key) is not None:
            return False
        self._items.append(config)
        self.changed.emit()
        return True

    def remove(self, key):
        before = len(self._items)
        self._items = [i for i in self._items if not self._matches(i, key)]
        if len(self._items) != before:
            self.changed.emit()

    def update(self, config: FaceConfig, old_key=""):
        key = old_key if old_key != "" else config.key
        for index, item in enumerate(self._items):
            if self._matches(item, key):
                self._items[index] = config
                self.changed.emit()
                return

    def to_list(self) -> list:
        return [item.to_dict() for item in self._items]

    def load(self, data: list):
        self._items = [
            FaceConfig.from_dict(item) for item in data or []
            if isinstance(item, dict) and item.get("face_id")
        ]
        self.changed.emit()

    def clear(self):
        self._items = []
        self.changed.emit()
