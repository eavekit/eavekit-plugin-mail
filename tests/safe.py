"""假的加密：站点给的能力 vault。单独放一个文件，检查规矩时才不会把它和邮件混在一起。"""
from eavekit import Plugin


class Safe(Plugin):
    """假的加密：站点给的能力 vault。"""

    name, protocol, provides = "safe", "0.1", ("vault",)

    def setup(self, kit):
        kit.provide("vault", self)

    def seal(self, use, text):
        return f"{use}|{text[::-1]}"

    def open(self, use, sealed):
        if not sealed.startswith(f"{use}|"):
            raise ValueError(use)
        return sealed.removeprefix(f"{use}|")[::-1]
