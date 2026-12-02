# -*- coding: utf-8 -*-
"""阶段二 P1 验证：manifest 校验与插件发现（6.1/6.2）。"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.plugins import discovery  # noqa: E402


def make(base: Path, dirname: str, data: dict | None, entry=True,
         icon: bool = False):
    folder = base / dirname
    folder.mkdir(parents=True)
    if entry:
        (folder / "main.py").write_text("def register(ctx):\n    pass\n",
                                        encoding="utf-8")
    if icon:
        (folder / "icon.png").write_bytes(b"")
    if data is not None:
        (folder / "manifest.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )
    return folder


def mf(name, **kw):
    data = {
        "name": name, "version": "1.0.0", "entry": "main.py",
        "display_name": name, "sdk_version": "1.0",
    }
    data.update(kw)
    return data


lines = []
ok = True


def check(label, cond, detail=""):
    global ok
    ok &= bool(cond)
    lines.append(f"[{'PASS' if cond else 'FAIL'}] {label} {detail}")


base = Path(tempfile.mkdtemp(prefix="pfwb_plugins_"))
make(base, "a_good", mf("alpha"))
make(base, "b_no_manifest", None)
make(base, "c_bad_json", None)
(base / "c_bad_json" / "manifest.json").write_text("{bad", encoding="utf-8")
make(base, "d_missing_entry", mf("delta"), entry=False)
make(base, "e1", mf("dup"))
make(base, "e2", mf("dup"))
make(base, "f_sdk", mf("future", sdk_version="999.0"))
make(base, "g_app", mf("appv", min_app_version="99.0"))
make(base, "h_icon", mf("iconless", icon="nope.png"))
make(base, "中文插件", mf("中文名"))
make(base, "z_requires", mf("req", requires=["numpy>=1.20", {"pandas": ">=2"}]))
(base / "loose.txt").write_text("x", encoding="utf-8")
# 越界 entry 必须被拒绝
make(base, "i_escape", mf("escape", entry="../a_good/main.py"), entry=False)

found = {item.folder.name: item for item in discovery.scan(base)}
names = [item.folder.name for item in discovery.scan(base)]

check("仅扫描一层且只认 manifest 子文件夹",
      set(found) == {"a_good", "c_bad_json", "d_missing_entry", "e1", "e2",
                     "f_sdk", "g_app", "h_icon", "中文插件", "z_requires",
                     "i_escape"},
      f"实际 {sorted(found)}")
check("目录名字母序", names == sorted(names, key=str.casefold), f"{names}")
check("合法插件通过", found["a_good"].ok)
check("无 manifest 被跳过", "b_no_manifest" not in found)
check("JSON 错误被拒", "格式错误" in found["c_bad_json"].error,
      found["c_bad_json"].error)
check("入口缺失被拒", "入口文件不存在" in found["d_missing_entry"].error,
      found["d_missing_entry"].error)
check("同名冲突双方被拒",
      not found["e1"].ok and not found["e2"].ok
      and "重复" in found["e1"].error and "重复" in found["e2"].error,
      found["e1"].error)
check("SDK 版本过高被拒", "需要 SDK 999.0" in found["f_sdk"].error,
      found["f_sdk"].error)
check("最低软件版本过高被拒", "需要软件版本 99.0" in found["g_app"].error,
      found["g_app"].error)
check("图标缺失被拒", "图标文件不存在" in found["h_icon"].error,
      found["h_icon"].error)
check("中文目录/中文名正常", found["中文插件"].ok
      and found["中文插件"].manifest.display_name == "中文名")
req = found["z_requires"].manifest
check("requires 两种写法解析",
      req.requires == ["numpy>=1.20", "pandas>=2"]
      and req.required_packages() == ["numpy", "pandas"],
      f"{req.requires} / {req.required_packages()}")
check("entry 越界被拒", "不能指向插件目录之外" in found["i_escape"].error,
      found["i_escape"].error)
check("不存在的目录返回空", discovery.scan(base / "nope") == [])

import shutil  # noqa: E402
shutil.rmtree(base, ignore_errors=True)

print("\n".join(lines))
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
