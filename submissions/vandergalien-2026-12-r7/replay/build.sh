#!/bin/sh
set -eu
cd "$(dirname "$0")"
for tool in format prune repeat; do
    "${CXX:-c++}" -std=c++17 -O3 "$tool.cpp" -o "$tool"
done
for lib in deletion obligations; do
    "${CXX:-c++}" -std=c++17 -O3 -shared -fPIC "$lib.cpp" -o "$lib.so"
done
