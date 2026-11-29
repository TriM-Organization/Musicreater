# -*- coding: utf-8 -*-
"""
音·创 v3 内置的中继器播放器 MCSTRUCTURE 生成插件。
"""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Iterator, List, Literal, Tuple

from TrimMCStruct import Structure

from Musicreater import SingleMusic
from Musicreater.plugins import (
    MusicOutputPluginBase,
    PluginConfig,
    PluginMetaInformation,
    PluginTypes,
    music_output_plugin,
)
from Musicreater.builtin_plugins.to_commands import NoteDataConvert2CommandPlugin
from Musicreater.builtin_plugins.mcstructure_common.constants import (
    COMPABILITY_VERSION_117,
    COMPABILITY_VERSION_119,
)
from Musicreater.builtin_plugins.mcstructure_common.structure import (
    commands_to_redstone_delay_structure,
    split_commands_to_redstone_segments,
    split_music_to_redstone_segments,
)


@dataclass
class RepeaterMcstructureExportConfig(PluginConfig):
    """中继器播放器结构导出配置。"""

    music_deviation: float = 0
    """全曲音调偏移，单位为 MIDI Pitch。"""

    minimum_volume: float = 0.01
    """playsound 指令的最小音量。"""

    player_selector: str = "@a"
    """接收声音的玩家选择器。"""

    base_block: str = "concrete"
    """中继器下方的基底方块。"""

    axis_: Literal["z+", "z-", "x+", "x-"] = "z+"
    """红石链的传播方向。"""

    max_segment_length: int = 64
    """沿传播轴切分的单段最大长度（<=64，0 表示不切分）。"""

    spatial_tracks: bool = False
    """是否按音轨相对坐标空间错位解构（各轨独立链、平行水平轨道、水平切段）。"""

    start_button: bool = True
    """空间解构时是否生成横跨全部轨道的启动母线与总启动按钮。"""

    enable_old_execute_format: bool = False
    """是否使用旧版 execute 指令格式。"""

    @property
    def execute_command_head(self) -> str:
        return (
            "execute {} ~ ~ ~ "
            if self.enable_old_execute_format
            else "execute as {} at @s positioned ~ ~ ~ run "
        )


@music_output_plugin("music_to_mcstructure_in_repeater_plugin")
class MusicExportToMcstructureWithRepeaterPlayerPlugin(MusicOutputPluginBase):
    """将整曲导出为纯指令方块的中继器红石链结构（可分段）。"""

    metainfo = PluginMetaInformation(
        name="导出全曲至结构（mcstructure结构、中继器播放器）",
        author="金羿、玉衡Alioth",
        description=(
            "将音·创 v3 的整首音乐数据，以中继器红石链驱动指令方块的播放形式，"
            "导出为基岩版 MCSTRUCTURE 结构；长链自动切分为多段以便结构方块导入"
        ),
        version=(0, 0, 2),
        type=PluginTypes.FUNCTION_MUSIC_EXPORT,
        license="Same as Musicreater",
        dependencies=("mcstructure_common_lib", "notedata_to_command_plugin"),
    )

    supported_formats = ("MCSTRUCTURE",)

    @staticmethod
    def _commands(data: SingleMusic, config: RepeaterMcstructureExportConfig):
        return NoteDataConvert2CommandPlugin.to_command_list_in_delay(
            music=data,
            music_deviation=config.music_deviation,
            minimum_volume=config.minimum_volume,
            player_selector=config.player_selector,
            execute_command_head=config.execute_command_head,
        )

    @staticmethod
    def _compability(config: RepeaterMcstructureExportConfig) -> int:
        return (
            COMPABILITY_VERSION_117
            if config.enable_old_execute_format
            else COMPABILITY_VERSION_119
        )

    @classmethod
    def _go_convertion(
        cls, data: SingleMusic, config: RepeaterMcstructureExportConfig
    ) -> Tuple[Structure, Tuple[int, int, int], Tuple[int, int, int]]:
        commands, delay_length, max_multicmd_length = cls._commands(data, config)
        return commands_to_redstone_delay_structure(
            commands,
            delay_length,
            max_multicmd_length,
            base_block=config.base_block,
            axis_=config.axis_,
            compability_version_=cls._compability(config),
        )

    @classmethod
    def _go_segments(
        cls, data: SingleMusic, config: RepeaterMcstructureExportConfig
    ) -> List[dict]:
        commands, _delay, _max = cls._commands(data, config)
        return split_commands_to_redstone_segments(
            commands,
            max_segment_length=config.max_segment_length,
            base_block=config.base_block,
            axis_=config.axis_,
            compability_version_=cls._compability(config),
        )

    @classmethod
    def _go_spatial_segments(
        cls, data: SingleMusic, config: RepeaterMcstructureExportConfig
    ) -> List[dict]:
        return split_music_to_redstone_segments(
            data,
            max_segment_length=config.max_segment_length or 64,
            base_block=config.base_block,
            axis_=config.axis_,
            start_button=config.start_button,
            compability_version_=cls._compability(config),
        )

    def dump(
        self,
        data: SingleMusic,
        file_path: Path,
        config: RepeaterMcstructureExportConfig,
    ):
        file_path.parent.mkdir(parents=True, exist_ok=True)
        if config.spatial_tracks:
            segments = self._go_spatial_segments(data, config)
        elif config.max_segment_length > 0:
            segments = self._go_segments(data, config)
        else:
            segments = None
        if segments is not None:
            for index, seg in enumerate(segments):
                part_path = file_path.with_name(
                    f"{file_path.stem}_part_{index + 1:03d}{file_path.suffix}"
                )
                with part_path.open("wb") as output:
                    seg["structure"].dump(output)
        else:
            struct, _size, _end = self._go_convertion(data, config)
            with file_path.open("wb") as output:
                struct.dump(output)

    def stream_dump(
        self, data: SingleMusic, config: RepeaterMcstructureExportConfig
    ) -> Iterator[bytes]:
        struct, _size, _end = self._go_convertion(data, config)
        output = BytesIO()
        struct.dump(output)
        output.seek(0)
        yield from output