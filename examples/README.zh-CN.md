# 示例：分享之前，先把照片清理一遍

[English](README.md) | **简体中文**

这是一次用当前代码真实跑出来的终端会话。照片是合成的——用测试套件里的构造器（`tests/synth.py`）逐字节拼出来的，所以全程不需要任何真实照片。它带着 GPS 坐标、一个 XMP 包、Photoshop/IPTC 数据和一条注释，和刚从手机里导出的照片差不多。

造一个出来（在仓库根目录跑，这样 `tests` 能找到）：

```sh
python3 -c "import sys; sys.path.insert(0, 'tests'); from synth import build_jpeg; open('doorstep.jpg', 'wb').write(build_jpeg())"
```

## 1. 先看一眼

```console
$ photo-scrub check doorstep.jpg
doorstep.jpg: format=jpeg GPS=YES exif_tags=6 metadata=[EXIF, XMP, IPTC/Photoshop, comment]
GPS location data found in at least one file.

$ echo $?
1
```

关键就是 `GPS=YES`：这个文件知道自己是在哪儿拍的。只要发现 GPS，退出码就是 1，脚本可以在这里直接拦下来、不让分享。

## 2. 清理它

```console
$ photo-scrub scrub doorstep.jpg
doorstep.jpg -> doorstep.scrubbed.jpg: removed 4 metadata item(s), GPS location was present
Summary: 1 file(s) processed, 4 metadata item(s) removed, GPS found in 1 file(s), 0 skipped.
Note: EXIF removal also removes the orientation tag. Photos taken in portrait may appear rotated in some viewers; pass --keep-orientation to keep only that one tag.
```

原图 `doorstep.jpg` 没有被动过，清理后的副本就放在旁边，叫 `doorstep.scrubbed.jpg`。输出里那条 Note 是唯一需要知道的取舍——见 README 里的「One thing to know: orientation」一节。

## 3. 检查清理后的副本

```console
$ photo-scrub check doorstep.scrubbed.jpg
doorstep.scrubbed.jpg: format=jpeg GPS=no exif_tags=0 metadata=[none]
No GPS location data found.

$ echo $?
0
```

## 4. 确认画面本身没被动过

```console
$ photo-scrub verify doorstep.jpg doorstep.scrubbed.jpg
OK: doorstep.scrubbed.jpg has no GPS/EXIF metadata and its image data is identical to doorstep.jpg.
```

`verify` 只比图像数据——JPEG 比段和扫描数据，PNG 比 IDAT 内容，WebP 比 VP8 码流——所以这一步是真的在确认：去掉的只有元数据，别的一概没动。发出去的应该是这个文件。
