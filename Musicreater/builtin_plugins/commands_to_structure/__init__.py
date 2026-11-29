# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 Minecraft 指令结构生成插件
"""

"""
版权所有 © 2026 金羿、玉衡Alioth
Copyright © 2026 Eilles, YuhengAlioth

开源相关声明请见 仓库根目录下的 License.md
Terms & Conditions: License.md in the root directory
"""

# 睿乐组织 开发交流群 861684859
# Email TriM-Organization@hotmail.com
# 若需转载或借鉴 许可声明请查看仓库目录下的 License.md

from .mcstructure import McstructureExportConfig, NoteDataConvert2CommandPlugin
from .repeater import (
    MusicExportToMcstructureWithRepeaterPlayerPlugin,
    RepeaterMcstructureExportConfig,
)


__all__ = [
    "McstructureExportConfig",
    "NoteDataConvert2CommandPlugin",
    "MusicExportToMcstructureWithRepeaterPlayerPlugin",
    "RepeaterMcstructureExportConfig",
]
