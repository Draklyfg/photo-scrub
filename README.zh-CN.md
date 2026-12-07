# photo-scrub

[English](README.md) | **简体中文**

[![CI](https://github.com/Draklyfg/photo-scrub/actions/workflows/ci.yml/badge.svg)](https://github.com/Draklyfg/photo-scrub/actions/workflows/ci.yml)

**在分享照片之前，移除其中隐藏的位置数据。**

## 为什么需要这个工具

用手机拍的每张照片，文件里都悄悄藏着额外的信息。它叫做 **EXIF
元数据**，其中可能包括：

- 照片拍摄地点的精确 **GPS 坐标**——往往就是你的家，
- 照片拍摄的日期和时间，
- 你的手机型号，在某些相机上还有设备序列号。

当你把照片发到网上、在聊天里发送，或者附在出售信息里时，这些信息
可能随之一起传出去。任何下载了照片的人，都可以用免费工具读出它们。
一张在家门口拍的待售物品照片，就可能暴露你的住址。

`photo-scrub` 会移除这些隐藏数据。它**完全在你自己的电脑上运行**：
不上传、不注册账号、不联网。你的照片永远不会离开这台机器。

## 安装

你需要 Python 3.11 或更新版本。在本目录下执行：

```sh
python3 -m venv .venv
.venv/bin/pip install .
```

这样你就有了一个 `photo-scrub` 命令（在 `.venv` 文件夹里；如果你把它
安装到平常使用的 Python 环境中，则可以在任何地方使用）。

## 使用方法

清理一张照片（原图会保留，清理后的副本会写在它旁边）：

```sh
photo-scrub scrub holiday.jpg
# writes holiday.scrubbed.jpg
```

清理整个文件夹，包括子文件夹：

```sh
photo-scrub scrub ~/Pictures/to-share/
```

只是看看照片里藏了什么，不做任何改动：

```sh
photo-scrub check holiday.jpg
# photo.jpg: format=jpeg GPS=YES exif_tags=7 metadata=[EXIF, XMP, comment]
```

当发现 GPS 数据时，`check` 会以状态码 1 退出，所以脚本可以把它当作
分享之前的一道关卡。

再确认一遍清理后的文件确实干净，而且画面本身没有被改动：

```sh
photo-scrub verify holiday.jpg holiday.scrubbed.jpg
# OK: ... has no GPS/EXIF metadata and its image data is identical ...
```

### 选项

- `--in-place`——直接覆盖原文件，而不是写出 `.scrubbed` 副本。默认
  关闭，所以你的原图是安全的。
- `--keep-orientation`——**只**保留方向标签（见下文）。

## 有一件事需要知道：方向

手机不会真的旋转像素，而是把"这张照片是横着拍的"存成一个叫做
*方向（orientation）*的 EXIF 标签。移除全部 EXIF 数据也会移除这个
标签，所以竖拍的照片在某些（多半是较旧的）查看器里可能显示为旋转
的状态。现在的手机、浏览器和聊天应用通常能处理常见情况，但如果你
想稳妥一些：

```sh
photo-scrub scrub --keep-orientation holiday.jpg
```

这样会移除一切——GPS、时间戳、设备信息——只保留那一个方向标签，
照片仍然能正着显示。

## 具体移除了什么

- **JPEG：** EXIF 和 XMP（APP1）、Photoshop/IPTC（APP13）以及注释
  （COM）段。
- **PNG：** `eXIf`、所有文本块（`tEXt`、`zTXt`、`iTXt`，XMP 就藏在
  这里），以及 `tIME` 时间戳块。
- **WebP：** `EXIF` 和 `XMP ` 块；`VP8X` 特性标志会同步更新，RIFF
  大小会重新计算。

其余的一切——真正的图像数据——都**逐字节**复制。`photo-scrub`
从不对照片重新编码，所以没有任何画质损失。

## 安全保证

- 除非你传入 `--in-place`，否则原图永远不会被改动。传入
  `--in-place` 时，符号链接会被跟随到真实照片：被清理的是链接指
  向的那个文件，链接本身保持不变。
- 每个清理后的文件都会先写入临时文件、完整地重新校验，之后才移到
  目标位置。清理后校验不通过的文件永远不会被写出。
- 不是受支持的图像、或已损坏的文件，会被跳过并给出明确提示——它
  永远不会中断其余文件的处理。
- 永远不联网。没有遥测，没有上传。

## 技术细节

JPEG 段解析器、PNG 块解析器、WebP/RIFF 解析器和 TIFF/EXIF 读取器
全部是用纯 Python 从零实现的——这个工具**零运行时依赖**。输入和
输出的校验会检查 JPEG 的 SOI/EOI 标记与段长度、PNG 的签名、块 CRC
和 IEND 块，以及 WebP 的 RIFF 头和块边界。

`verify` 比较的是图像数据，而不是整个文件：对 JPEG，比较所有非
元数据段加上扫描数据；对 PNG，比较拼接起来的 `IDAT` 载荷；对
WebP，比较 `VP8 `/`VP8L` 码流块。

### 局限

- 只支持 JPEG、PNG 和 WebP。不支持 HEIC/HEIF 和 TIFF 文件，它们会
  被跳过并给出提示。
- 藏在非常规位置的元数据（例如，写进可见像素里的位置信息，或上面
  未列出的某种 JPEG APP 段类型）不在处理范围内。
- 使用 `--keep-orientation` 时，清理后的文件仍包含一个只装着那一个
  标签的最小 EXIF 块，所以 `verify` 会报告它仍含有 EXIF。想要完全
  清空的结果，就不要加这个标志。

## 开发

```sh
.venv/bin/pip install -e . pytest
.venv/bin/python -m pytest -q
```

测试套件会逐字节构建它自己的、带 GPS 标签的合成 JPEG、PNG 和 WebP
文件，并检查 GPS 在清理前存在、清理后不存在，而且图像数据逐字节
一致。

## 许可证

MIT
