#!/usr/bin/env bash
# Run from a clean directory on Ubuntu 24.04 with gcc-mingw-w64-x86-64 and nasm.
set -euo pipefail
src=ffmpeg-8.1.4
curl --retry 3 -fsSL "https://ffmpeg.org/releases/$src.tar.xz" -o "$src.tar.xz"
echo "8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac  $src.tar.xz" | sha256sum -c -
tar -xf "$src.tar.xz"
mkdir -p media
cd "$src"
./configure --target-os=mingw32 --arch=x86_64 --enable-cross-compile \
  --cross-prefix=x86_64-w64-mingw32- --disable-autodetect --disable-doc \
  --disable-debug --disable-network --disable-ffplay --disable-everything \
  --enable-ffmpeg --enable-ffprobe --enable-protocol=file,pipe \
  --enable-demuxer=mov,matroska,mpegts,aac,ogg,mp3,flac,wav \
  --enable-muxer=mp4,ipod,matroska,webm,ogg,mp3,null \
  --enable-parser=h264,hevc,av1,vp9,vp8,aac,opus,vorbis,mpegaudio,ac3,flac \
  --enable-decoder=h264,hevc,av1,vp9,vp8,aac,opus,vorbis,mp3,ac3,eac3,flac,pcm_s16le \
  --enable-bsf=aac_adtstoasc,extract_extradata,av1_frame_merge,vp9_superframe
make -j"$(nproc)" ffmpeg.exe ffprobe.exe
cp ffmpeg.exe ffprobe.exe COPYING.LGPLv2.1 ../media/
