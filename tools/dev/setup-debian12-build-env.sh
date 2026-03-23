#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    echo "Please run as root with sudo:"
    echo "  sudo bash tools/dev/setup-debian12-build-env.sh"
    exit 1
fi

apt-get update
apt-get install -y --no-install-recommends \
    build-essential \
    ccache \
    cmake \
    doxygen \
    git \
    libboost-date-time-dev \
    libboost-dev \
    libboost-filesystem-dev \
    libboost-graph-dev \
    libboost-iostreams-dev \
    libboost-program-options-dev \
    libboost-python-dev \
    libboost-regex-dev \
    libboost-serialization-dev \
    libboost-thread-dev \
    libcoin-dev \
    libeigen3-dev \
    libfmt-dev \
    libgtkglext1-dev \
    libkdtree++-dev \
    libkml-dev \
    libmedc-dev \
    libocct-data-exchange-dev \
    libocct-draw-dev \
    libocct-foundation-dev \
    libocct-modeling-algorithms-dev \
    libocct-modeling-data-dev \
    libocct-ocaf-dev \
    libocct-visualization-dev \
    libopencv-dev \
    libproj-dev \
    libpyside2-dev \
    libqt5svg5-dev \
    libshiboken2-dev \
    libvtk-dicom-dev \
    libvtk9-dev \
    libvtk9-qt-dev \
    libx11-dev \
    libxerces-c-dev \
    libxmu-dev \
    libxmuu-dev \
    libyaml-cpp-dev \
    libzipios++-dev \
    netgen \
    netgen-headers \
    ninja-build \
    pyside2-tools \
    python3-dev \
    python3-matplotlib \
    python3-pybind11 \
    python3-pivy \
    python3-ply \
    python3-pyside2.qtnetwork \
    python3-pyside2.qtsvg \
    python3-pyside2.qtuitools \
    qtchooser \
    qttools5-dev \
    pybind11-dev \
    shiboken2 \
    swig

echo
echo "Dependency install complete."
echo "Next:"
echo "  git submodule update --init --recursive"
echo "  cmake --preset release"
echo "  cmake --build --preset release -j\$(nproc)"
