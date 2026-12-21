# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 红石中继器结构生成插件
"""

"""
版权所有 © 2026 金羿
Copyright © 2026 Eilles

开源相关声明请见 仓库根目录下的 License.md
Terms & Conditions: License.md in the root directory
"""

# 睿乐组织 开发交流群 861684859
# Email TriM-Organization@hotmail.com
# 若需转载或借鉴 许可声明请查看仓库根目录下的 License.md

from .main import (
    RedstoneRepeaterChainExportConfig,
    MusicExportToMcstructureWithRedstoneDelayPlugin,
    MusicExportToMcpackWithRedstoneDelayPlugin,
)

from .redstone_chain import (
    adjust_delay,
    measure_chain,
    lay_chain,
    make_axis_frame,
    ChainAxisFrame,
)

from .addon import (
    iter_structure_slices,
    write_addon,
)

__all__ = [
    # 插件配置类
    "RedstoneRepeaterChainExportConfig",
    # 插件主类
    "MusicExportToMcstructureWithRedstoneDelayPlugin",
    "MusicExportToMcpackWithRedstoneDelayPlugin",
    # 红石链计算与铺设方法
    "adjust_delay",
    "measure_chain",
    "lay_chain",
    # 轴向框架
    "make_axis_frame",
    "ChainAxisFrame",
    # 附加包打包与自动加载
    "iter_structure_slices",
    "write_addon",
]
