# The official Xyce 7.10.0 release, built from source. About an hour on 3 cores. Used to cross-check the everyday image.
FROM debian:trixie-slim AS build
RUN apt-get -o Acquire::ForceIPv4=true update && apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends \
    g++ gfortran cmake ninja-build bison flex libfl-dev libfftw3-dev libsuitesparse-dev libblas-dev liblapack-dev curl ca-certificates
WORKDIR /src
RUN curl -4 -fsSL --retry 5 https://github.com/Xyce/Xyce/archive/refs/tags/Release-7.10.0.tar.gz | tar xz
RUN curl -4 -fsSL --retry 5 https://github.com/trilinos/Trilinos/archive/refs/tags/trilinos-release-14-4-0.tar.gz | tar xz
RUN cmake -G Ninja -C Xyce-Release-7.10.0/cmake/trilinos/trilinos-base.cmake -D CMAKE_BUILD_TYPE=Release -D CMAKE_CXX_FLAGS="-include cstdint" \
      -D AMD_INCLUDE_DIRS=/usr/include/suitesparse -D CMAKE_INSTALL_PREFIX=/opt/trilinos -S Trilinos-trilinos-release-14-4-0 -B tb && cmake --build tb -j 3 -t install && rm -rf tb
RUN cmake -G Ninja -D CMAKE_BUILD_TYPE=Release -D CMAKE_INSTALL_PREFIX=/opt/xyce710 -D Trilinos_ROOT=/opt/trilinos -S Xyce-Release-7.10.0 -B xb && cmake --build xb -j 3 -t install

FROM circuit-builder-sim
RUN apt-get -o Acquire::ForceIPv4=true update && apt-get -o Acquire::ForceIPv4=true install -y --no-install-recommends libfftw3-double3 libamd3 libblas3 liblapack3 libgfortran5 && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/xyce710 /opt/xyce710
RUN ln -sf /opt/xyce710/bin/Xyce /usr/local/bin/Xyce && Xyce -v
