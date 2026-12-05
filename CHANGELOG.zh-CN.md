# 更新日志

[English](CHANGELOG.md) | **简体中文**

本文件记录这个项目所有值得注意的变更。格式参考 [Keep a
Changelog](https://keepachangelog.com/en/1.1.0/)，版本号遵循[语义化
版本](https://semver.org/spec/v2.0.0.html)。

## [0.1.0] - 2026-12-05

首个版本。

### 新增

- `scrub` 命令，清除 JPEG、PNG 和 WebP 照片里的元数据：JPEG 的
  EXIF 和 XMP（APP1）、Photoshop/IPTC（APP13）和注释段；PNG 的
  `eXIf`、文本块（`tEXt`/`zTXt`/`iTXt`）和 `tIME` 块；WebP 的
  `EXIF` 和 `XMP ` 块，同时修正 VP8X 特征标志并重算 RIFF 大小。
  清理后的文件写为 `<文件名>.scrubbed.<扩展名>`；只有显式传
  `--in-place` 时才会覆盖原图。
- `check` 命令，报告一张照片是否带 GPS 数据、有多少个 EXIF 标签、
  都有哪些种类的元数据。发现 GPS 时退出码为 1，可以拿它在分享或
  上传之前当一道关卡。
- `verify` 命令，确认清理后的文件不再剩 GPS/EXIF 元数据，并且图
  像数据与原图逐字节一致——图片本身从不重新编码。
- `--keep-orientation` 选项，只保留 EXIF 方向标签（一个只含这一
  项的最小 EXIF 块），这样靠这个标签判断方向的查看器里，竖拍照片
  仍然是正的。
- 目录会递归处理。不支持的图片、或者已损坏的文件会被跳过并给
  出明确提示，不会中断整批处理。
- 格式解析器全部用纯 Python 从零实现：JPEG 段、带 CRC 校验的
  PNG 块、WebP RIFF 块，以及一个 TIFF/EXIF 读取器。零运行时依
  赖，也不访问任何网络。
- 安全行为：每个清理后的文件先写到临时文件，完整地重新校验一遍
  （JPEG 的 SOI/EOI 和段长度、PNG 的签名、块 CRC 和 IEND、WebP
  的 RIFF 边界），通过后才移动到目标位置——清理后校验不过的文件
  永远不会落盘。清理后的副本保留原文件的权限位。
